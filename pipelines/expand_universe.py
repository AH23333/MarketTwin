# pipelines/expand_universe.py —— B015 刀 C 真水：板别分层宇宙 v2 增量回补（E020 → E021）
# 宇宙 v2 = layered_universe（O8：沪主 150/深主 90/创业 40/科创 20，E020「创业板 0 只」真空终结）。
# 用法：D:\Python\python.exe pipelines/expand_universe.py plan|run
#   plan = 只拉全市场列表 + 分层 + 算增量清单（⛔ 不拉 bar，先审后跑）
#   run  = 增量逐只回补（akshare 主源 + K011 今日行 DELETE）⇒ 逐只 coverage ⇒
#          缺口走 baostock **差集补取**（D31：只落缺口 (sym,ts)，K014 8,610 全行 vs 净增 345 教训）
#          ⇒ 终审计（v2 全宇宙覆盖 + 板别构成 + 源分布）→ probes/b015-expand/。
# ⛔ 进 pytest（真网络只在 pipelines/）；报告 JSON 小文件落 probes/（⛔ 真数据进版本库，data/ ignore）。
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from data import (AkshareProvider, BaostockProvider, Capabilities, FeedKind,  # noqa: E402
                  IngestPipeline, QuotaLedger, gate_bars)
from data.universe import board_of, layered_universe  # noqa: E402
from store import Store  # noqa: E402

from ingest_cn_a import DATA, START, ensure_calendar, last_expected_trading_day  # noqa: E402

NEED = Capabilities(bars_eod=True, feed_kind=FeedKind.EOD)
EXPECTED_TOTAL = 300


def all_market_codes() -> tuple[list[str], str]:
    """全市场列表（⛔ 不截断——[:300] 截断正是 v1 偏科根源，E020）。akshare 主 / baostock 备。"""
    import time as _t
    last_err = None
    for attempt in range(1, 4):
        try:
            import akshare as ak
            lst = ak.stock_info_a_code_name()
            return sorted(lst["code"].astype(str).tolist()), dt.date.today().isoformat()
        except Exception as e:
            last_err = e
            _t.sleep(2 * attempt)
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
            codes = sorted(str(r[0]).split(".")[1]
                           for r in rows if str(r[0]).startswith(("sh.6", "sz.0", "sz.3")))
            return codes, str(day)
        day -= dt.timedelta(days=1)
    bs.logout()
    raise RuntimeError(f"全市场列表双源皆挂：akshare={last_err} / baostock=empty")


def missing_days(store: Store, sym: str, start: str, settled_end: str) -> list[str]:
    """窗口内库内缺口日期列表（D31 差集口径：按 (sym, ts) 记账）。"""
    have = {str(r["ts"]) for r in store.read_bars("LIVE", sym, start, settled_end)}
    exp = [str(r[0]) for r in store.con.execute(
        "SELECT d FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN ? AND ?",
        [start, settled_end]).fetchall()]
    return [d for d in exp if d not in have]


def rebuild_symbol(store: Store, pipe: IngestPipeline, sym: str,
                   start: str, settled_end: str) -> dict:
    """单符号全窗回补：akshare 主源 + K011 今日行 DELETE ⇒ 覆盖盘点 ⇒ 缺口走
    baostock 差集补取（D31）⇒ 残差复算。B247/EM-14 抽出：delta 新符号与 heal
    存量缺口符号共用本路径 ⛔ 两份回补逻辑漂移（K016 防线）。"""
    rec: dict = {"sym": sym, "board": board_of(sym)}
    fetch_end = dt.date.today().isoformat()
    pipe.bars("LIVE", (sym,), start, fetch_end, settled_end,
              dt.datetime.now(dt.timezone.utc).isoformat())
    store.con.execute("DELETE FROM bars WHERE board='LIVE' AND symbol_id=? AND ts >= ?",
                      [sym, fetch_end])                      # K011 防线
    rec["rows"] = len(store.read_bars("LIVE", sym, start, settled_end))
    missing = missing_days(store, sym, start, settled_end)
    if missing:
        rec["gap_before"] = len(missing)
        b = BaostockProvider()
        raw = b.fetch_bars((sym,), start, settled_end)
        rep_g = gate_bars(raw)
        gap_set = {(sym, d) for d in missing}
        delta = [x for x in rep_g.accepted if (x.symbol_id, x.ts) in gap_set]  # D31 差集
        ing = dt.datetime.now(dt.timezone.utc)
        rec["bs_delta"] = store.upsert_bars([
            dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                 open=x.open, high=x.high, low=x.low, close=x.close,
                 volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                 halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                 source_id="baostock", as_of=None, ingested_at=ing,
                 freshness="DELAYED") for x in delta])
        rec["residual"] = len(missing_days(store, sym, start, settled_end))
    return rec


def run(mode: str) -> dict:
    store = Store(DATA / "market.duckdb")
    ledger = QuotaLedger(str(DATA / "quota.sqlite"))
    t0 = time.time()
    rep: dict = {"mode": mode, "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
                 "universe": None, "delta": None, "results": [], "audit": None}
    rep["cal"] = ensure_calendar(store, mode)
    last_exp = last_expected_trading_day(store, "CN_A")
    rep["last_expected_trading_day"] = last_exp

    all_codes, vintage = all_market_codes()
    u = layered_universe(all_codes, EXPECTED_TOTAL)
    syms = u["universe"]
    rep["universe"] = {"kind": "layered-v2（O8 沪150/深90/创40/科20，E020 真空终结）",
                       "vintage": vintage, "market_codes": len(all_codes),
                       "by_board": {b: len(v) for b, v in u["by_board"].items()},
                       "unknown_codes": u["unknown_codes"][:20],
                       "total": len(syms)}
    print(f"[universe] v2 total={len(syms)} by_board={rep['universe']['by_board']} "
          f"unknown={len(u['unknown_codes'])}", flush=True)

    # B247/EM-14：覆盖计数前置——窗内「1 根即算已有」的存量部分覆盖缺口显式化
    # （原形：delta 只回补新符号、终审计 gap_symbols 只报不修 ⇒ 部分覆盖永不愈合）。
    exp_days = int(store.con.execute(
        "SELECT count(*) FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN ? AND ?",
        [START, last_exp]).fetchone()[0])
    row_counts = {str(r[0]): int(r[1]) for r in store.con.execute(
        "SELECT symbol_id, count(*) FROM bars WHERE board='LIVE' AND ts BETWEEN ? AND ? "
        "GROUP BY symbol_id", [START, last_exp]).fetchall()}
    new_syms = [s for s in syms if row_counts.get(s, 0) == 0]
    heal_syms = [s for s in syms if 0 < row_counts.get(s, 0) < exp_days]
    rep["delta"] = {"existing_in_universe": len(syms) - len(new_syms),
                    "new_symbols": new_syms, "new_count": len(new_syms),
                    "heal_symbols": heal_syms, "heal_count": len(heal_syms)}  # B247/EM-14
    print(f"[delta] existing={rep['delta']['existing_in_universe']} "
          f"new={len(new_syms)} heal={len(heal_syms)}", flush=True)
    if mode == "plan":
        rep["elapsed_s"] = round(time.time() - t0, 1)
        store.close()
        ledger.close()
        return rep

    pipe = IngestPipeline([AkshareProvider(), BaostockProvider()], store, ledger,
                          NEED, day=dt.date.today().isoformat())
    agg = {"rows": 0, "errors": 0, "gap_syms": 0, "bs_delta_rows": 0, "residual_gaps": 0}
    for i, sym in enumerate(new_syms, 1):
        try:
            rec = rebuild_symbol(store, pipe, sym, START, last_exp)
        except Exception as e:
            rec = {"sym": sym, "board": board_of(sym), "error": str(e)[:200]}
            agg["errors"] += 1
        agg["rows"] += rec.get("rows", 0)
        if "gap_before" in rec:
            agg["gap_syms"] += 1
            agg["bs_delta_rows"] += rec.get("bs_delta", 0)
            agg["residual_gaps"] += rec.get("residual", 0)
        rep["results"].append(rec)
        print(f"[expand] {i}/{len(new_syms)} sym={sym} board={rec.get('board')} "
              f"rows={rec.get('rows')} gap={rec.get('gap_before')} bs={rec.get('bs_delta')} "
              f"err={bool(rec.get('error'))} t={time.time()-t0:.1f}s", flush=True)

    # B247/EM-14 heal 段：存量部分覆盖符号走同款回补（delta 与 heal 共用
    # rebuild_symbol——D31 差集口径/残差复算零漂移）；独立 heal_totals 口径
    #（⛔ 与 delta agg 混计——rows 语义不同：delta 新符号 = 全窗行数，heal = 缺口修复面）。
    heal_agg = {"syms": len(heal_syms), "gap_days_before": 0, "bs_delta_rows": 0,
                "residual_gaps": 0, "errors": 0}
    rep["heal_results"] = []
    rep["heal_totals"] = heal_agg
    for i, sym in enumerate(heal_syms, 1):
        try:
            rec = rebuild_symbol(store, pipe, sym, START, last_exp)
        except Exception as e:
            rec = {"sym": sym, "board": board_of(sym), "error": str(e)[:200]}
            heal_agg["errors"] += 1
        heal_agg["gap_days_before"] += rec.get("gap_before", 0)
        heal_agg["bs_delta_rows"] += rec.get("bs_delta", 0)
        heal_agg["residual_gaps"] += rec.get("residual", 0)
        rep["heal_results"].append(rec)
        print(f"[heal] {i}/{len(heal_syms)} sym={sym} board={rec.get('board')} "
              f"gap={rec.get('gap_before')} bs={rec.get('bs_delta')} "
              f"residual={rec.get('residual')} err={bool(rec.get('error'))} "
              f"t={time.time()-t0:.1f}s", flush=True)

    # 终审计：v2 全宇宙覆盖 + 板别构成 + 源分布（exp_days 已前置 B247/EM-14——
    # delta/heal 判定与终审计同一期望基准 ⛔ 两处计算漂移）。
    audit: dict = {"expected_days": exp_days, "symbols_total": len(syms),
                    "full_symbols": 0, "gap_symbols": [], "by_board": {}}
    for sym in syms:
        n = len(store.read_bars("LIVE", sym, START, last_exp))
        bd = board_of(sym)
        audit["by_board"][bd] = audit["by_board"].get(bd, 0) + 1
        if n == exp_days:
            audit["full_symbols"] += 1
        else:
            audit["gap_symbols"].append({"sym": sym, "rows": n, "board": bd})
    audit["source_dist"] = {str(r[0]): int(r[1]) for r in store.con.execute(
        "SELECT source_id, count(*) FROM bars WHERE board='LIVE' AND ts BETWEEN ? AND ? "
        "GROUP BY source_id", [START, last_exp]).fetchall()}
    audit["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    audit["totals"] = agg
    rep["audit"] = audit
    rep["quota_snapshot"] = [dict(source=s, day=d, used=u2, state=st) for (s, d, u2, st) in
                             ledger.con.execute("SELECT source, day, used, state FROM quota").fetchall()]
    rep["elapsed_s"] = round(time.time() - t0, 1)
    store.close()
    ledger.close()
    return rep


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "plan"
    r = run(mode)
    out = ROOT / "probes" / "b015-expand"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"report_{mode}.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1, default=str)
    brief = {k: v for k, v in r.items() if k != "results"}
    print(json.dumps(brief, ensure_ascii=False, default=str)[:1200])
    print(f"done mode={mode}")