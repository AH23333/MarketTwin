# pipelines/bank_expand.py —— B067 银行板块扩容：板块成分差集 baostock 2y 拉取入库（D95/E046）
# 宇宙 = ak.stock_board_industry_cons_em('银行') 成分 − 库内已有（D75d 实物为准——全量成分口径；
#   成分接口现读 ⛔ 假设——K013 失败注记路径）。
# 拉取/gate/upsert 惯例照抄 backfill_cn_a.py（B042 模式——分批心跳 + gate_bars + source_id='baostock'）。
# ⛔ 今日盘中 bar（K011——end 钉死 yesterday，⛔ 当终值引用今日）；⛔ 进 pytest（真网络只在 pipelines/）；
#   审计 probes/b067-bank-expand/report.json（摘要口径——⛔ 真数据进版本库）。
# ⛔ BLIND 快照重产（D95 裁决：已结算赛季 ⛔ 重算——新银行股只影响未来赛季生成——D75c 现状）。
# ⛔ gate 过闸 suspect 率审计（K016 对策——真水首跑 >1% 事故级处置）。
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

import akshare as ak  # noqa: E402

from data import BaostockProvider, gate_bars  # noqa: E402
from store import Store  # noqa: E402

DATA = ROOT / "data"
BATCH = 50
CN_START = "2024-11-04"     # 2y 窗口起点（与库内 CN_A 口径一致——B042 先例）


def run(start=None, end=None, out_name="b067-bank-expand") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(), "steps": [], "totals": {}}

    # ① 板块成分现读（K013——失败注记路径；列名现读 ⛔ 假设）
    df = ak.stock_board_industry_cons_em(symbol="银行")
    cons = sorted(df["代码"].astype(str).tolist())
    rep["cons_n"] = len(cons)
    print(f"[1] 银行板块成分: {len(cons)} 只", flush=True)

    # ② 库内已有（CN_A distinct 实物）→ 差集
    have = {str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%'").fetchall()}
    syms = [c for c in cons if c not in have]
    rep["already_in_lib"] = sorted(set(cons) & have)
    rep["expand_n"] = len(syms)
    rep["expand_syms"] = syms
    print(f"[2] 差集: 库内已有 {len(set(cons) & have)} → 待扩容 {len(syms)} 只", flush=True)
    if not syms:
        rep["totals"]["verdict"] = "NO-EXPAND（成分全在库——零扩容）"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        store.close()
        return rep

    # ③ 窗口（K011——end 钉 yesterday；start = 2y 起点与库内口径一致）
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or CN_START
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    print(f"[3] window: [{w0},{w1}]", flush=True)

    # ④ 批量拉取 → gate → upsert（照抄 backfill_cn_a 惯例）
    prov = BaostockProvider()
    agg = {"fetched": 0, "gate_rejected": 0, "gate_suspect": 0, "upserted": 0, "errors": 0}
    try:
        raw = prov.fetch_bars(tuple(syms), w0, w1)
        agg["fetched"] = len(raw)
        rg = gate_bars(raw)
        agg["gate_rejected"] = len(rg.rejected)
        agg["gate_suspect"] = len(rg.suspect)
        rate = agg["gate_suspect"] / max(agg["fetched"], 1)   # B244/EM-07：K016 报警接 gate_suspect（⛔ gate_rejected 键接错——事故级信号对 suspect 永不触发）；bjb_expand 同族键形
        agg["suspect_rate"] = round(rate, 6)
        if rate > 0.01:
            agg["suspect_rate_alarm"] = True   # K016 对策：真水首跑 suspect 率 >1% 事故级处置
        ing = dt.datetime.now(dt.timezone.utc)
        agg["upserted"] = store.upsert_bars([
            dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                 open=x.open, high=x.high, low=x.low, close=x.close,
                 volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                 halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                 source_id="baostock", as_of=None, ingested_at=ing,
                 freshness="DELAYED") for x in rg.accepted])
    except Exception as e:
        agg["errors"] += 1
        rep.setdefault("errors_detail", []).append(str(e)[:200])
    rep["totals"] = agg
    print(f"[4] fetched={agg['fetched']} rejected={agg['gate_rejected']} "
          f"suspect={agg['gate_suspect']} upserted={agg['upserted']} "
          f"err={agg['errors']} t={(dt.datetime.now(dt.timezone.utc) - t0).total_seconds():.1f}s",
          flush=True)

    # ⑤ 收口读数
    inlib = store.con.execute(
        "SELECT COUNT(DISTINCT symbol_id) FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%'").fetchone()[0]
    rep["cn_a_distinct_after"] = inlib
    rep["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    per_sym = store.con.execute(
        "SELECT symbol_id, COUNT(*) FROM bars WHERE board='LIVE' AND symbol_id IN (%s)"
        " GROUP BY symbol_id ORDER BY symbol_id" % ",".join("'%s'" % c for c in syms)
    ).fetchall() if syms else []
    rep["new_syms_bars"] = {str(r[0]): r[1] for r in per_sym}
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] CN_A={inlib} bars_total={rep['store_bars_total']} elapsed={rep['elapsed_s']}s",
          flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b067-bank-expand"
    run(start=_s, end=_e, out_name=_o)