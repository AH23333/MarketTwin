# Ingestion：cache-first → 配额 → 能力匹配 → 故障转移 → 质量闸门 → 落库（docs/04 §2/§5/§7）。
# G023 转移 / G024 新鲜度 / G026 复权跳变 / G027 质量闸门 的判据落点。
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal

from .capabilities import Capabilities, FeedKind
from .provider import RawBar
from .quota import QuotaLedger


# ---------------- 新鲜度（I5 / D10） ----------------

def classify_freshness(feed_kind: FeedKind, as_of_date: str,
                       last_expected_trading_date: str) -> str:
    """EOD/DELAYED 源永远 ⛔ FRESH（声明即延迟）；超过预期更新日 ⇒ STALE。"""
    if as_of_date < last_expected_trading_date:
        return "STALE"
    if feed_kind in (FeedKind.EOD, FeedKind.DELAYED):
        return "DELAYED"
    return "FRESH"


# ---------------- 质量闸门（docs/04 §7） ----------------

# 涨跌停物理约束段位（D82 主板 + D84 创业板/科创板扩展 + D114 北交所一期 + D129 深中小板补模式）：
# 段位→阈值映射——主板（沪 60x / 深 000/001/002/003——002 深中小板已并主板、003 深主板新编码段，
# B091 盲区发现：universe.py 板别判定含 002/003→深主而段位表漏同段）±10%；
# 创业板（300/301/302——含 302 新编码段）/科创板（688/689）±20%；
# 容差 0.5pt 覆盖涨停价四舍五入偏差（低价股最甚）；ST ±5% 更严不误伤；
# 北交所（8xx/4xx/920xxx）±30% + 0.5pt 容差（D114 一期——规则先行——数据拉取留二期——
# ⛔ ±30% 为公开常识口径——实施前需现读北交所《交易规则》原文核实——B007 时效教训；
# 上市首日不设限——suspect 待审语义天然兼容不误伤）。
_LIMIT_BY_BOARD = (
    (re.compile(r"^(60|000|001|002|003)"), 0.105),
    (re.compile(r"^(300|301|302|688|689)"), 0.205),
    (re.compile(r"^(8|4|92)"), 0.305),    # D114 北交所（83x/87x/88x/4xx/920xxx——±30% + 0.5pt 容差）
)

# D161：ST 段位审计扩展（D155 ⑦「ST 感知 physical_limit 深检留续刀」+ ⑩ 二期注记
# 兑现——E013/E104）：施行日 2026-07-06 前主板风险警示 ±5% 旧规（D155 定案时间线）
# ⇒ 审计阈值 0.055 = 0.05 + 0.5pt 同构容差；施行日（含）起主板 ST 统一 ±10%（段位
# 阈 0.105——无级差）；创/科 ST 同板位 ±20% 无 ST 分支；北交所无风险警示机制。
# 主板判别 = _LIMIT_BY_BOARD 首位模式（⛔ 第二份正则——K015 多声明点教训）。
# ⚠ 双实现对照纪律（D85）：deep_scan._ST_* 同口径独立定义（⛔ import 同错）——
# 漂移由 G071 对拍钉死；profiles/cn_a D155 常量同源注记。
_ST_MAIN_LIMIT_OLD = 0.05          # 主板 ST 旧幅率（施行日前——profiles/cn_a 同源）
_ST_MAIN_THRESHOLD = 0.055         # 主板 ST 审计阈（0.05 + 0.5pt 容差同构）
_ST_UNIFY_DATE = "2026-07-06"      # 2026 修订施行日（主板 ST 统一 10%）

@dataclass
class QualityReport:
    accepted: list[RawBar] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)   # (symbol@ts, reason)
    suspect: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)                   # 源缺失（⛔ 停牌混淆）


def gate_bars(rows: list[RawBar], actions_dates: set[tuple[str, str]] | None = None,
              expected_trading_days: list[str] | None = None,
              st_days: set[tuple[str, str]] | None = None) -> QualityReport:
    """actions_dates: {(symbol_id, ts)} 公司行动除权日集（G026：adj 跳变须有记录）。
    st_days: {(symbol_id, ts)} 正行 ST 日集（D161——st_status 表口径 E104；
    None = 无感知面，段位阈值现状语义零漂移）。"""
    rep = QualityReport()
    by_symbol: dict[str, list[RawBar]] = {}
    for b in rows:
        # schema 必填非空（⛔ 用 0 填充缺失 ⇒ 缺失即拒收该 bar，G027 变异臂钉）
        if b.open is None or b.high is None or b.low is None or b.close is None \
                or b.volume is None:
            rep.rejected.append((f"{b.symbol_id}@{b.ts}", "MISSING_REQUIRED"))
            continue
        # OHLC 自洽
        if not (b.low <= min(b.open, b.close) and max(b.open, b.close) <= b.high
                and b.low <= b.high and b.volume >= 0):
            rep.suspect.append((f"{b.symbol_id}@{b.ts}", "OHLC_INCONSISTENT"))
            rep.accepted.append(b)          # 可疑但入库带标记（判据：标记，⛔ 静默）
            by_symbol.setdefault(b.symbol_id, []).append(b)
            continue
        rep.accepted.append(b)
        by_symbol.setdefault(b.symbol_id, []).append(b)

    # 复权因子跳变须有公司行动记录（G026）
    if actions_dates is not None:
        for sym, lst in by_symbol.items():
            lst_sorted = sorted(lst, key=lambda x: x.ts)
            for prev, cur in zip(lst_sorted, lst_sorted[1:]):
                if prev.adj_factor != cur.adj_factor:
                    if (sym, cur.ts) not in actions_dates:
                        rep.warnings.append(
                            f"ADJ_JUMP_NO_ACTION {sym}@{cur.ts} "
                            f"{prev.adj_factor}->{cur.adj_factor}")

    # 涨跌停物理约束（D82 主板 + D84 创业板/科创板扩展）：段位相邻 close 涨跌幅超限 ⇒
    # suspect 待审非拒绝——真实特殊交易日（复牌/重新上市等涨跌停不适用情形，如
    # 600165@2025-12-11 -26.24% 东财/新浪独立实锤）与源错误超限行都落审计面
    # （K016 家族对策：⛔ 静默入库）；只标记 ⛔ 判定数据错误（special-case 由人工审计放行）。
    # D125 gate 除权感知：公司行动除权日（(symbol_id, ts) ∈ actions_dates）缺口不受涨跌幅
    # 约束（B054 已知假阳面——B088 北交所实证 14/16 suspect = 送转除权日）⇒ 豁免标记；
    # actions_dates=None ⇒ 无感知面，保持全标（现状语义——bjb_expand 接线后由库内 actions 驱动）。
    # D161 ST 感知审计：主板段位 ∧ 施行日前 ∧ (symbol_id, ts) ∈ st_days ⇒ 逐日阈值
    # 0.055（旧规 ±5% + 容差）替代段位阈 0.105——施行日前 ST 股 (5.5%, 10.5%] 超限
    # 行从漏报面落审计面（D155 ⑦「零误报面」注记的盲区补全——suspect 语义不变）；
    # 施行日起新规统一 10% ⇒ 段位阈照用（无级差——ST/*ST 同幅率 D161 定案）。
    main_pat = _LIMIT_BY_BOARD[0][0]        # 主板段位模式（首位即主板——ST 旧规判别面）
    for sym, lst in by_symbol.items():
        limit = next((t for pat, t in _LIMIT_BY_BOARD if pat.match(sym)), None)
        if limit is None:
            continue
        lst_sorted = sorted(lst, key=lambda x: x.ts)
        for prev, cur in zip(lst_sorted, lst_sorted[1:]):
            if actions_dates is not None and (sym, cur.ts) in actions_dates:
                continue   # D125：除权日豁免（⛔ 整段豁免——仅命中日；豁免序在 ST 阈前）
            day_limit = limit
            if (st_days is not None and main_pat.match(sym)
                    and cur.ts < _ST_UNIFY_DATE and (sym, cur.ts) in st_days):
                day_limit = _ST_MAIN_THRESHOLD
            pc = float(prev.close)
            if pc > 0 and abs(float(cur.close) / pc - 1.0) > day_limit:
                rep.suspect.append((f"{sym}@{cur.ts}", "PHYSICAL_LIMIT_EXCEEDED"))

    # 缺口检测：日历应有而 rows 缺席 ⇒ 源缺失 gaps（停牌 bar 应已在 rows 带 halted）
    if expected_trading_days is not None:
        for sym, lst in by_symbol.items():
            have = {b.ts for b in lst}
            for d in expected_trading_days:
                if d not in have:
                    rep.gaps.append(f"{sym}@{d}")
    return rep


# ---------------- 管道 ----------------

@dataclass
class IngestResult:
    rows: list[RawBar]
    freshness: str
    source_id: str | None
    degraded: bool                  # True = 全部源挂，吃缓存（⛔ 白屏，⛔ 假装实时）
    transfer_log: list[str] = field(default_factory=list)
    quality: QualityReport | None = None


class IngestPipeline:
    def __init__(self, providers, store, ledger: QuotaLedger,
                 need: Capabilities, day: str):
        self.providers = list(providers)
        self.store = store
        self.ledger = ledger
        self.need = need
        self.day = day

    # ---------- cache-first ----------
    def _cache_hit(self, board: str, symbols: tuple[str, ...], start: str, end: str):
        got = []
        for s in symbols:
            rows = self.store.read_bars(board, s, start, end)
            if not rows:
                return None
            got.extend(rows)
        return got

    def _coverage_of_cached(self, cached_rows, symbols, expected_trading_days) -> QualityReport:
        """cache 命中的覆盖检查（D31/K014：gaps=0 是「没测」非「没有」——终结口径）。"""
        rep = QualityReport()
        if expected_trading_days is None:
            rep.warnings.append(
                "COVERAGE_NOT_CHECKED expected_trading_days 未传（cache 命中，⛔ 当作无缺口）")
            return rep
        have: dict[str, set[str]] = {}
        for r in cached_rows:
            have.setdefault(str(r["symbol_id"]), set()).add(str(r["ts"]))
        for s in symbols:
            for d in expected_trading_days:
                if d not in have.get(s, set()):
                    rep.gaps.append(f"{s}@{d}")
        return rep

    def _recover_gaps(self, board: str, start: str, end: str, gaps: set[tuple[str, str]],
                      last_expected_trading_date: str, now_iso: str,
                      log: list[str]):
        """差集补取（D31）：缺口 (symbol, ts) → gap_recoverable 源 → gate →
        只 upsert 缺口行（净变化=缺口数，K014 8,610 全行 vs 净增 345 教训）→ 复检残差。
        归因 log 由调用方传入并全程追加（失败路径也带回，⛔ 静默）。
        无可用源/全失败 ⇒ None（调用方回到 cache 分支如实保留缺口）。"""
        gap_syms = tuple(sorted({s for s, _ in gaps}))
        log.append(f"cache 缺口 {len(gaps)} 行/{len(gap_syms)} 只 ⇒ gap_recoverable 补取")
        for p in self.providers:
            caps = p.capabilities()
            if not caps.gap_recoverable or not caps.covers(self.need):
                log.append(f"skip {p.id}: gap_recoverable={caps.gap_recoverable} 或 capability 不覆盖")
                continue
            if self.ledger.state_of(p.id, self.day, now_iso) != "OK":
                log.append(f"skip {p.id}: 冷却中")
                continue
            if not self.ledger.try_consume(p.id, self.day):
                log.append(f"skip {p.id}: 配额耗尽")
                continue
            try:
                raw = p.fetch_bars(gap_syms, start, end)
            except Exception as e:
                self.ledger.mark_unhealthy(p.id, self.day, now_iso)
                log.append(f"failover from {p.id}: {str(e)[:80]}")
                continue
            rep = gate_bars(raw)
            delta = [b for b in rep.accepted if (b.symbol_id, b.ts) in gaps]  # 差集（D31）
            ingested = dt.datetime.now(dt.timezone.utc)
            as_of = max((b.ts for b in delta), default=start)
            fr = classify_freshness(caps.feed_kind, as_of, last_expected_trading_date)
            self.store.upsert_bars([
                dict(board=board, season_id=None, symbol_id=b.symbol_id, ts=b.ts,
                     open=b.open, high=b.high, low=b.low, close=b.close,
                     volume=b.volume, amount=b.amount, adj_factor=b.adj_factor,
                     halted=b.halted, limit_up=b.limit_up, limit_down=b.limit_down,
                     source_id=p.id, as_of=None, ingested_at=ingested, freshness=fr)
                for b in delta])
            have: dict[str, set[str]] = {}
            for s in gap_syms:
                for r in self.store.read_bars(board, s, start, end):
                    have.setdefault(str(r["symbol_id"]), set()).add(str(r["ts"]))
            residual = [f"{s}@{d}" for (s, d) in sorted(gaps) if d not in have.get(s, set())]
            log.append(f"补取落库 {len(delta)} 行（差集），闭合 {len(gaps) - len(residual)}，"
                       f"残留 {len(residual)}")
            return IngestResult(rows=delta, freshness=fr,
                                source_id=f"{p.id}(gap-recover)", degraded=False,
                                quality=QualityReport(gaps=residual, warnings=rep.warnings),
                                transfer_log=log)
        log.append("⛔ 无可用 gap_recoverable 源——缺口保留")
        return None

    def bars(self, board: str, symbols: tuple[str, ...], start: str, end: str,
             last_expected_trading_date: str, now_iso: str,
             expected_trading_days: list[str] | None = None) -> IngestResult:
        cached = self._cache_hit(board, symbols, start, end)
        if cached is not None:
            as_of = max(str(r["ts"]) for r in cached)
            fr = classify_freshness(FeedKind.EOD, as_of, last_expected_trading_date)
            # D31/K014：cache 命中也跑覆盖检查（⛔ 拿「没测」当「没有」）
            quality = self._coverage_of_cached(cached, symbols, expected_trading_days)
            gap_set = {(g.split("@", 1)[0], g.split("@", 1)[1]) for g in quality.gaps}
            if gap_set:
                rec_log: list[str] = []
                rec = self._recover_gaps(board, start, end, gap_set,
                                         last_expected_trading_date, now_iso, rec_log)
                if rec is not None:
                    return rec
                log = (["cache-first 命中，⛔ 外部请求"] + rec_log
                       + [f"⛔ 缺口保留 {len(gap_set)} 行：无可用 gap_recoverable 源（D31）"])
                return IngestResult(rows=[], freshness=fr, source_id="cache",
                                    degraded=False, quality=quality, transfer_log=log)
            log = ["cache-first 命中，⛔ 外部请求"]
            return IngestResult(rows=[], freshness=fr, source_id="cache",
                                degraded=False, quality=quality, transfer_log=log)

        transfer_log = []
        for p in self.providers:
            caps = p.capabilities()
            if not caps.covers(self.need):
                transfer_log.append(f"skip {p.id}: capability 不覆盖")
                continue
            state = self.ledger.state_of(p.id, self.day, now_iso)
            if state != "OK":
                transfer_log.append(f"skip {p.id}: {state}（冷却中）")
                continue
            if not self.ledger.try_consume(p.id, self.day):
                transfer_log.append(f"skip {p.id}: 配额耗尽")
                continue
            try:
                raw = p.fetch_bars(symbols, start, end)
            except Exception as e:
                self.ledger.mark_unhealthy(p.id, self.day, now_iso)  # 冷却 30 分钟（默认）
                transfer_log.append(f"failover from {p.id}: {str(e)[:80]}")
                continue
            # 公司行动索引（G026）——容错：dividends 不在 need 时端点失败 ⛔ 打断整只
            # （B011 真水发现：akshare cninfo 科创无分红例内部 KeyError，属端点边角 bug）
            try:
                actions = p.fetch_corporate_actions(symbols, start, end)
            except Exception as e_a:
                actions = []
                transfer_log.append(f"{p.id} 公司行动端点降级（need 不要求）：{str(e_a)[:80]}")
            adates = {(a.symbol_id, a.ts) for a in actions}
            # D161：ST 正行日集（st_status 表——E104；batch symbols 窗读）——
            # 空表/US 面 ⇒ 空集零影响（st_days=None 现状语义）。
            st_days = set()
            for s in symbols:
                st_days.update((str(r["symbol_id"]), str(r["ts"]))
                               for r in self.store.read_st_status(board, s, start, end))
            rep = gate_bars(raw, actions_dates=adates, st_days=st_days)
            if rep.warnings:
                transfer_log.append(f"{p.id} 质量告警: {rep.warnings}")
            # 落库（accepted；可疑 bar 带标记入库——suspect 列表在 quality 里）
            ingested = dt.datetime.now(dt.timezone.utc)
            as_of = max((b.ts for b in rep.accepted), default=None)
            fr = classify_freshness(caps.feed_kind, as_of or start,
                                    last_expected_trading_date)
            self.store.upsert_bars([
                dict(board=board, season_id=None, symbol_id=b.symbol_id, ts=b.ts,
                     open=b.open, high=b.high, low=b.low, close=b.close,
                     volume=b.volume, amount=b.amount, adj_factor=b.adj_factor,
                     halted=b.halted, limit_up=b.limit_up, limit_down=b.limit_down,
                     source_id=p.id, as_of=None, ingested_at=ingested, freshness=fr)
                for b in rep.accepted])
            self.store.upsert_actions([
                dict(board=board, symbol_id=a.symbol_id, ts=a.ts, type=a.type,
                     per_share_cash=a.per_share_cash, split_ratio=a.split_ratio,
                     source_id=p.id, ingested_at=ingested) for a in actions])
            return IngestResult(rows=rep.accepted, freshness=fr, source_id=p.id,
                                degraded=False, transfer_log=transfer_log, quality=rep)

        # 全部源挂 ⇒ 缓存 EOD + STALE（G023 出口：⛔ 白屏）
        fallback = []
        for s in symbols:
            fallback.extend(self.store.read_bars(board, s, start, end))
        return IngestResult(rows=[], freshness="STALE", source_id=None,
                            degraded=True, transfer_log=transfer_log + ["ALL_DOWN→缓存 STALE"])
