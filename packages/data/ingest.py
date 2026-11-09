# Ingestion：cache-first → 配额 → 能力匹配 → 故障转移 → 质量闸门 → 落库（docs/04 §2/§5/§7）。
# G023 转移 / G024 新鲜度 / G026 复权跳变 / G027 质量闸门 的判据落点。
from __future__ import annotations

import datetime as dt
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

@dataclass
class QualityReport:
    accepted: list[RawBar] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)   # (symbol@ts, reason)
    suspect: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)                   # 源缺失（⛔ 停牌混淆）


def gate_bars(rows: list[RawBar], actions_dates: set[tuple[str, str]] | None = None,
              expected_trading_days: list[str] | None = None) -> QualityReport:
    """actions_dates: {(symbol_id, ts)} 公司行动除权日集（G026：adj 跳变须有记录）。"""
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

    def bars(self, board: str, symbols: tuple[str, ...], start: str, end: str,
             last_expected_trading_date: str, now_iso: str) -> IngestResult:
        cached = self._cache_hit(board, symbols, start, end)
        if cached is not None:
            as_of = max(str(r["ts"]) for r in cached)
            fr = classify_freshness(FeedKind.EOD, as_of, last_expected_trading_date)
            return IngestResult(rows=[], freshness=fr, source_id="cache",
                                degraded=False,
                                transfer_log=["cache-first 命中，⛔ 外部请求"])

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
            rep = gate_bars(raw, actions_dates=adates)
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
