# pipelines/cn_st_status.py —— B128/D155 ST 动态段位：st_status 表回填（baostock isST 正行）
# 背景：2026 修订 2026-07-06 施行（E013）——施行日前主板风险警示 ±5%（旧规），
#   _derive_seal 需逐日 ST 状态分界（D155）；数据源 = query_history_k_data_plus
#   isST 字段（E006/E018 同 API——逐 symbol 逐日 0/1）。
# 正行存储：is_st=1 行 only（ST 稀疏；缺行 ⇒ 非 ST——保守缺省零误封）。
# ⛔ 进 pytest（真网络只在 pipelines/）；宇宙 = 库内 LIVE 沪深实物（digit 且前缀
#   6/0/3——⛔ 重产宇宙 vintage 纪律；⛔ 北交所 8/4/92 前缀——无风险警示机制面）；
#   upsert 幂等（重跑零漂移）；审计 probes/b128-st-status/report.json（摘要口径）。
# 分批 50 只 × N 批（逐批心跳——B011 教训）；baostock 无 K013 限流面（B042 先例）。
# argv [start] [end] [out_name] [lo] [hi]——缺省窗 = [2024-11-04, yesterday]（库窗锚）。
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from data import BaostockProvider  # noqa: E402
from store import Store  # noqa: E402

DATA = ROOT / "data"
BATCH = 50
DEFAULT_START = "2024-11-04"          # 库窗起点锚（2y 对齐——D135）


def run(start=None, end=None, out_name="b128-st-status", lo=0, hi=None) -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t_start = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t_start.isoformat(), "steps": [], "totals": {}}

    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or DEFAULT_START
    w1 = end or yesterday
    rep["window"] = {"want": [w0, w1], "explicit": bool(start and end)}
    print(f"[0] window: want=[{w0},{w1}]", flush=True)

    syms_all = sorted(str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE '%.%'").fetchall())
    syms_all = [s for s in syms_all if s.startswith(("6", "0", "3"))]  # 沪深 ⛔ 北交
    _hi = hi if hi is not None else len(syms_all)
    syms = syms_all[lo:_hi]
    rep["universe_n"] = len(syms)
    rep["slice"] = [lo, _hi]
    print(f"[0] universe = {len(syms)} symbols（沪深——切片 [{lo}:{_hi}]/{len(syms_all)}"
          f"——库内实物 ⛔ 重产宇宙）", flush=True)

    prov = BaostockProvider()
    agg = {"batches": 0, "fetched_pos": 0, "upserted": 0, "errors": 0}
    st_days: dict[str, int] = {}
    for bi in range(0, len(syms), BATCH):
        chunk = syms[bi:bi + BATCH]
        try:
            pos = prov.fetch_st_status(tuple(chunk), w0, w1)
            agg["fetched_pos"] += len(pos)
            ing = dt.datetime.now(dt.timezone.utc)
            n = store.upsert_st_status([
                dict(board="LIVE", symbol_id=sym, ts=d, is_st=True,
                     source_id="baostock", ingested_at=ing)
                for sym, d in pos])
            agg["upserted"] += n
            for sym, d in pos:
                st_days[sym] = st_days.get(sym, 0) + 1
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("batch_errors", []).append(
                {"batch": bi // BATCH, "err": str(e)[:160]})
        agg["batches"] += 1
        print(f"[{bi // BATCH + 1}] {bi + len(chunk)}/{len(syms)} syms "
              f"pos={agg['fetched_pos']} upserted={agg['upserted']} "
              f"err={agg['errors']} t={(dt.datetime.now(dt.timezone.utc) - t_start).total_seconds():.1f}s",
              flush=True)

    rep["totals"] = dict(agg)
    rep["st_symbols"] = {s: n for s, n in sorted(st_days.items())}  # ST 名册（审计摘要）
    rep["st_symbols_n"] = len(st_days)
    rep["store_st_total"] = store.con.execute(
        "SELECT count(*) FROM st_status").fetchone()[0]
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t_start).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] st_symbols={rep['st_symbols_n']} st_total={rep['store_st_total']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b128-st-status"
    _lo = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    _hi = int(sys.argv[5]) if len(sys.argv) > 5 else None
    run(start=_s, end=_e, out_name=_o, lo=_lo, hi=_hi)
