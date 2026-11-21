# pipelines/backfill_cn_a.py —— B036 CN_A 增量回补：库内缺口窗口 baostock 批量拉取（D63/E025）
# 背景：ingest_cn_a.py 走 cache-first（G024——库内有数据即零外呼），拉不到新增交易日；
#   本管道 = 差集补取同款（D31/B015 实测路径）：settled_max+1 → yesterday 的交易日缺口，
#   BaostockProvider 批量窗口拉取 → gate → upsert（幂等）。
# ⛔ 今日盘中 bar（K011 CN_A 防线——end 钉死 yesterday，⛔ 当终值引用今日）；
#   宇宙 = 库内 distinct 实物（⛔ 重产宇宙——vintage 纪律）；⛔ 进 pytest（真网络只在 pipelines/）；
#   审计 probes/b036-backfill/report.json（摘要口径——⛔ 真数据进版本库）。
# 分批 50 只 × N 批（逐批心跳——B011「5 分钟无现场 0B 日志 = 无声崩」教训）。
# **B042 参数化（D69）**：argv [start] [end] [out_name]——显式窗口覆盖（缺省 = B036 增量语义
#   settled_max+1→yesterday ⛔ 破坏复现性）；2y 回填跑 `python backfill_cn_a.py 2024-11-04 2025-11-02 b042-backfill-2y`。
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from data import BaostockProvider, gate_bars  # noqa: E402
from store import Store  # noqa: E402

# B241/EM-04：want_days 全依赖 trade_dates——日历尾耗尽即「永报 NO-GAP」死面；
# ensure_calendar 缺尾补拉（ingest_cn_a 单源 ⛔ 复制第二套）先于 want_days 执行。
sys.path.insert(0, str(ROOT / "pipelines"))
from ingest_cn_a import ensure_calendar  # noqa: E402

DATA = ROOT / "data"
BATCH = 50


def run(start=None, end=None, out_name="b036-backfill", lo=0, hi=None) -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t_start = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t_start.isoformat(), "steps": [], "totals": {}}

    settled_max = str(store.con.execute(
        "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id NOT LIKE 'US.%'"
        " AND symbol_id NOT LIKE '%.%'").fetchone()[0])
    rep["cal"] = ensure_calendar(store, None)   # B241/EM-04：日历缺尾补拉先于 want_days
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or (dt.date.fromisoformat(settled_max) + dt.timedelta(days=1)).isoformat()
    w1 = end or yesterday
    rep["window"] = {"settled_max": settled_max, "want": [w0, w1],
                     "explicit": bool(start and end)}
    print(f"[0] window: settled_max={settled_max} want=[{w0},{w1}]", flush=True)

    if w0 > w1:
        rep["totals"]["verdict"] = "NO-GAP（窗口无缺——零回补）"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print("[0] no gap, done", flush=True)
        store.close()
        return rep

    want_days = [str(r[0]) for r in store.con.execute(
        "SELECT d FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN ? AND ?",
        [w0, w1]).fetchall()]
    rep["window"]["want_trading_days"] = want_days
    print(f"[0] want trading days: {want_days}", flush=True)

    syms_all = sorted(str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%'"
        " AND symbol_id NOT GLOB '92*'").fetchall())  # B244/EM-05：剔北交所 920xxx（baostock 无 BJB——裸码入选 = 每批无效请求 + empty_want_days 噪声）
    _hi = hi if hi is not None else len(syms_all)
    syms = syms_all[lo:_hi]
    rep["universe_n"] = len(syms)
    rep["slice"] = [lo, _hi]
    print(f"[0] universe = {len(syms)} symbols（切片 [{lo}:{_hi}]/{len(syms_all)}——库内实物 ⛔ 重产宇宙）", flush=True)

    prov = BaostockProvider()
    agg = {"batches": 0, "fetched": 0, "gate_rejected": 0, "gate_suspect": 0,
           "upserted": 0, "errors": 0, "empty_days": set()}
    for bi in range(0, len(syms), BATCH):
        chunk = syms[bi:bi + BATCH]
        try:
            raw = prov.fetch_bars(tuple(chunk), w0, w1)
            agg["fetched"] += len(raw)
            rg = gate_bars(raw)
            agg["gate_rejected"] += len(rg.rejected)
            agg["gate_suspect"] += len(rg.suspect)
            ing = dt.datetime.now(dt.timezone.utc)
            n = store.upsert_bars([
                dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                     open=x.open, high=x.high, low=x.low, close=x.close,
                     volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                     halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                     source_id="baostock", as_of=None, ingested_at=ing,
                     freshness="DELAYED") for x in rg.accepted])
            agg["upserted"] += n
            have = {str(b.ts) for b in raw}
            for d in want_days:
                if not any(str(b.ts) == d for b in raw):
                    agg["empty_days"].add(d)
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("batch_errors", []).append(
                {"batch": bi // BATCH, "err": str(e)[:160]})
        agg["batches"] += 1
        print(f"[{bi // BATCH + 1}] {bi + len(chunk)}/{len(syms)} syms "
              f"fetched={agg['fetched']} upserted={agg['upserted']} "
              f"err={agg['errors']} t={(dt.datetime.now(dt.timezone.utc) - t_start).total_seconds():.1f}s",
              flush=True)

    empty_want = sorted(agg.pop("empty_days"))
    rep["totals"] = {k: v for k, v in agg.items() if not isinstance(v, set)}
    rep["totals"]["empty_want_days"] = empty_want
    new_max = str(store.con.execute(
        "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id NOT LIKE 'US.%'"
        " AND symbol_id NOT LIKE '%.%'").fetchone()[0])
    rep["settled_max_after"] = new_max
    rep["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t_start).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] new_max={new_max} bars_total={rep['store_bars_total']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    # B042/D69：argv [start] [end] [out_name] [lo] [hi]——缺省 = B036 增量语义（⛔ 破坏复现性）
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b036-backfill"
    _lo = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    _hi = int(sys.argv[5]) if len(sys.argv) > 5 else None
    run(start=_s, end=_e, out_name=_o, lo=_lo, hi=_hi)