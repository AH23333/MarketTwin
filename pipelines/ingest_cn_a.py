# pipelines/ingest_cn_a.py —— 首次真实 ingestion：LIVE CN_A 真水回填（B011）
# 用法：D:\Python\python.exe pipelines/ingest_cn_a.py pilot|full|again
#   pilot  = 固定 10 只板别代表（冒烟口径，⛔ 当宇宙）
#   full   = 宇宙 v1：akshare 全市场列表 code 序前 300，universe_vintage=运行日（⛔ 假装点时成分）
#   again  = 复跑 full 的同宇宙 ⇒ 验证 cache-first 零外呼（G024 真水行为）
# ⛔ 进 pytest（真网络只在 pipelines/）；⛔ 真实行情进版本库（data/ 已锚定 ignore；
#    小报告 JSON 落 probes/b011-ingestion/）。
# 已知口径（诚实标注）：adj_factor 本批恒 1（akshare hist 路径未带因子、⛔ 编造；
#   baostock 因子链与 G026 三套复权推导、跨源交叉校验 ⇒ 下一批）。
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from data import (AkshareProvider, BaostockProvider, Capabilities, FeedKind,  # noqa: E402
                  IngestPipeline, QuotaLedger, gate_bars)
from store import Store  # noqa: E402

NEED = Capabilities(bars_eod=True, feed_kind=FeedKind.EOD)   # 本批只索 bars_eod（adj 缺标在报告）
START, END = "2025-11-03", "2026-11-07"   # 1y 窗口（B011 试点现读：480bar/只≈13.4s ⇒
#   2y×300 只 ≈67min 太长；本刀 1y≈246bar/只，全历史 2y 回填列 M1 后续批 EOD 任务）
PILOT = ["600519", "600000", "601318", "000001", "000651",
         "300750", "300059", "688981", "688111", "002415"]   # 沪主/深主/创业/科创代表（口径=冒烟清单）

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)


def last_expected_trading_day(store: Store, market: str) -> str:
    """settled 口径（B011 真水发现#2，K011）：期望数据只到 **上一已完成交易日**（d < today）。
    今日 bar 属盘中快照（akshare EOD 端点在交易时段会返回未终值），⛔ 当终态入库/期望。"""
    r = store.con.execute(
        "SELECT max(d) FROM trade_dates WHERE market=? AND is_trading AND d < ?",
        [market, dt.date.today()]).fetchone()
    return str(r[0])


def calendar_needs_refresh(max_d, today: dt.date) -> bool:
    """B241/EM-04：日历尾覆盖不足即需补拉——max_d None（空表首拉）或日历尾落后于今天
    （一次性快照耗尽——原 count>0 短路死面：2027 起缺口补取体系期望基准全死）。
    尾恰盖今天（max_d == today）不需要刷新——今天在历内即覆盖完整。"""
    return max_d is None or str(max_d) < today.isoformat()


def ensure_calendar(store: Store, day: str) -> dict:
    """交易日历入规范存储（E018 实测端点 ak.tool_trade_date_hist_sina）。
    B241/EM-04：count>0 短路废弃——「一次性快照永不刷新」是缺口补取体系基准死亡根因
    （last_expected/coverage_gap/backfill want_days 全依赖本历）；改缺尾补拉：
    日历尾 < 今天即重拉全量 upsert（幂等——PK (market, d) INSERT OR REPLACE 去重）。"""
    max_d = store.con.execute(
        "SELECT max(d) FROM trade_dates WHERE market='CN_A'").fetchone()[0]
    if not calendar_needs_refresh(max_d, dt.date.today()):
        return {"cal_rows": "already-present", "cal_max": str(max_d)}
    import akshare as ak
    df = ak.tool_trade_date_hist_sina()
    rows = [(dt.date.fromisoformat(str(x)), True) for x in df["trade_date"]]
    n = store.upsert_trade_dates("CN_A", rows, "akshare-sina")
    new_max = str(store.con.execute(
        "SELECT max(d) FROM trade_dates WHERE market='CN_A'").fetchone()[0])
    return {"cal_rows": n, "cal_max": new_max}


def universe_full() -> tuple[list[str], str]:
    """全市场列表：akshare 东财端点（B005 实测 5579 只）主，baostock query_all_stock 备
    （B011 真水：东财列表端点会瞬断 ⇒ 重试退避 + 第二源，管道容错设计兑现）。"""
    import time as _t
    last_err = None
    for attempt in range(1, 4):
        try:
            import akshare as ak
            lst = ak.stock_info_a_code_name()
            codes = sorted(lst["code"].astype(str).tolist())[:300]
            return codes, dt.date.today().isoformat()
        except Exception as e:
            last_err = e
            _t.sleep(2 * attempt)
    # 备源：baostock 上一交易日全市场（E006 实测 6695 行/1 请求）
    import baostock as bs
    lg = bs.login()
    assert lg.error_code == "0", f"baostock login fail: {lg.error_msg}"
    day = dt.date.today() - dt.timedelta(days=1)
    for _ in range(10):
        rs = bs.query_all_stock(day=day.isoformat())
        rows = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        if rows:
            bs.logout()
            # 真行形现读（B011）：fields=[code, tradeStatus, code_name]，
            # code 带前缀 sh./sz. 且含指数；只留 A 股段：sh.6（主板/科创）sz.0（主板）sz.3（创业）
            codes = sorted(str(r[0]).split(".")[1]
                           for r in rows if str(r[0]).startswith(("sh.6", "sz.0", "sz.3"))
                           )[:300]
            return codes, str(day)
        day -= dt.timedelta(days=1)
    bs.logout()
    raise RuntimeError(f"universe 双源皆挂：akshare={last_err} / baostock=empty")


def coverage_gap(store: Store, sym: str, settled_end: str) -> int:
    """窗口内实际行数 vs 日历应有交易日数（000777 案：akshare 仅 9/246 = 源缺失）。"""
    n = store.con.execute(
        "SELECT count(*) FROM bars WHERE board='LIVE' AND symbol_id=? AND ts BETWEEN ? AND ?",
        [sym, dt.date.fromisoformat(START), dt.date.fromisoformat(settled_end)]).fetchone()[0]
    exp = store.con.execute(
        "SELECT count(*) FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN ? AND ?",
        [dt.date.fromisoformat(START), dt.date.fromisoformat(settled_end)]).fetchone()[0]
    return exp - n


def run(mode: str) -> dict:
    store = Store(DATA / "market.duckdb")
    ledger = QuotaLedger(str(DATA / "quota.sqlite"))
    t0 = time.time()
    rep = {"mode": mode, "range": [START, END], "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
           "cal": None, "universe": None, "results": [], "totals": None}
    rep["cal"] = ensure_calendar(store, mode)
    last_exp = last_expected_trading_day(store, "CN_A")
    rep["last_expected_trading_day"] = last_exp

    if mode == "pilot":
        syms = PILOT
        rep["universe"] = {"kind": "pilot-10", "vintage": None}
    elif mode in ("again",) or mode.startswith("full"):
        syms, vintage = universe_full()
        lo = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        hi = int(sys.argv[3]) if len(sys.argv) > 3 else len(syms)
        syms = syms[lo:hi]
        rep["universe"] = {"kind": f"code-order[{lo}:{hi}]（宇宙 v1 分段，非点时成分，survivorship_flag=True 由报告层负责）",
                           "vintage": vintage, "slice": [lo, hi]}

    pipe = IngestPipeline([AkshareProvider(), BaostockProvider()], store, ledger, NEED, day=dt.date.today().isoformat())
    agg = {"fills": 0, "rows_ingested": 0, "rejected": {}, "suspect": 0,
           "warnings_adj": 0, "gaps": 0, "errors": 0, "no_cache_calls": 0}
    for i, sym in enumerate(syms, 1):
        rec = {"sym": sym}
        try:
            # 口径分离（B011 真水教训）：fetch 区间到今天（端点会把今日盘中 bar 带回来）；
            # freshness 期望 = settled（上一已完成日）；入库后删今日未终态 bar。
            fetch_end = dt.date.today().isoformat()
            r = pipe.bars("LIVE", (sym,), START, fetch_end, last_exp,
                          dt.datetime.now(dt.timezone.utc).isoformat())
            store.con.execute("DELETE FROM bars WHERE board='LIVE' AND symbol_id=? AND ts >= ?",
                              [sym, fetch_end])                      # 移除盘中未终态行
            got = store.read_bars("LIVE", sym, START, last_exp)
            rec.update(rows=len(got), freshness=r.freshness, source=r.source_id,
                       degraded=r.degraded, cache_hit=(r.source_id == "cache"))
            agg["rows_ingested"] += len(got)
            if r.quality is not None:
                for _, reason in r.quality.rejected:
                    agg["rejected"][reason] = agg["rejected"].get(reason, 0) + 1
                agg["suspect"] += len(r.quality.suspect)
                agg["warnings_adj"] += len(r.quality.warnings)
                agg["gaps"] += len(r.quality.gaps)
            if mode == "again":
                if r.source_id != "cache":
                    agg["no_cache_calls"] += 1
        except Exception as e:
            rec["error"] = str(e)[:200]
            agg["errors"] += 1
        # 覆盖缺口 ⇒ baostock 补取（000777 实锤：akshare 9/246=源缺失，baostock 全 246）
        # 编排层预演；"管道内 cache 命中仍验覆盖⇒能力转移"归 M2（开放项入册）
        if not rec.get("error"):
            gap = coverage_gap(store, sym, last_exp)
            if gap > 0:
                rec["gap_before"] = gap
                try:
                    b = BaostockProvider()
                    bsyms = b.fetch_bars((sym,), START, last_exp)
                    rep_g = gate_bars(bsyms)
                    ing = dt.datetime.now(dt.timezone.utc)
                    n = store.upsert_bars([
                        dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                             open=x.open, high=x.high, low=x.low, close=x.close,
                             volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                             halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                             source_id="baostock", as_of=None, ingested_at=ing,
                             freshness="DELAYED")
                        for x in rep_g.accepted])
                    rec["bs_backfill"] = n
                    agg["bs_backfilled"] = agg.get("bs_backfilled", 0) + n
                    for _, reason in rep_g.rejected:   # B244/EM-13：补取拒收并账（⛔ 计数丢弃回潮——与主路径 :154 同键形）
                        agg["rejected"][reason] = agg["rejected"].get(reason, 0) + 1
                    agg["suspect"] += len(rep_g.suspect)
                    rec["gap_after"] = coverage_gap(store, sym, last_exp)   # B244/EM-13：补后复算 residual（⛔ 补了不检查——expand_universe :137 同族）
                except Exception as e2:
                    rec["bs_error"] = str(e2)[:160]
        rep["results"].append(rec)
        # 逐只心跳（B011：5 分钟无现场 0B 日志 = 无声崩，必须每只落一行 flush）
        print(f"[{mode}] {i}/{len(syms)} sym={sym} rows={rec.get('rows')} "
              f"cache={rec.get('cache_hit')} err={bool(rec.get('error'))} "
              f"t={time.time()-t0:.1f}s", flush=True)

    # 配额账快照 + 库内存量
    rep["totals"] = agg
    rep["quota_snapshot"] = [dict(source=s, day=d, used=u, state=st) for (s, d, u, st) in
                             ledger.con.execute("SELECT source, day, used, state FROM quota").fetchall()]
    rep["store_bars_count"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    rep["elapsed_s"] = round(time.time() - t0, 1)
    store.close()
    ledger.close()
    return rep


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    r = run(mode)
    out = ROOT / "probes" / "b011-ingestion"
    out.mkdir(exist_ok=True)
    suffix = f"_{sys.argv[2]}_{sys.argv[3]}" if mode.startswith("full") and len(sys.argv) > 3 else ""
    with open(out / f"report_{mode}{suffix}.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: v for k, v in r.items() if k != "results"}, ensure_ascii=False, default=str)[:900])
    print(f"[first5] {json.dumps(r['results'][:5], ensure_ascii=False, default=str)[:800]}")
    print("done mode=" + mode)
