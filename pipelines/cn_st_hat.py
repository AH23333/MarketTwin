# pipelines/cn_st_hat.py —— B134/D160 戴帽/摘帽事件行动化：st_status → corporate_actions 派生
# 背景：D155 ⑩ 二期注记兑现——st_status 正行（B128）已有逐日状态，但戴帽/摘帽
#   「转换事件」未行动化：corporate_actions 新 type ST_HAT_ON/ST_HAT_OFF +
#   entitlement/事件流面接线（kernel.actions.apply_action no-op 分支 +
#   server _apply_due_actions 自动流过——actions_applied 可见）。
# 零网络：纯库内派生（st_status × LIVE bars 交易日轴——轴 = 实际可交易轴，
#   停牌日不在轴 ⇒ 停牌跨转换不产事件）；转换检测 = kernel.actions.derive_hat_events
#   纯函数（相邻轴日对 0→1 戴帽 / 1→0 摘帽；轴首左删失 ⛔ 追溯；轴尾右删失）。
# 宇宙 = st_status DISTINCT symbol_id（有转换潜力面——49 syms ⛔ 554 全扫）；
# upsert_actions 幂等（PK (board,symbol_id,ts,type) REPLACE——重跑零漂移）；
# report.json → probes/b134-st-hat/（逐 symbol 事件名册 [ts, type]——审计摘要）。
# ⛔ 进 pytest（真数据只在 pipelines/）；⛔ 触碰 bars/st_status（纯派生 +
#   corporate_actions additive 面零变更）。
# argv [start] [out_name]——缺省窗起点 = 2024-11-04（库窗锚 D135/B128 同窗）。
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from kernel.actions import derive_hat_events  # noqa: E402
from store import Store  # noqa: E402

DATA = ROOT / "data"
DEFAULT_START = "2024-11-04"          # 库窗起点锚（D135——B128 st_status 同窗）


def run(start=None, out_name="b134-st-hat") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    w0 = start or DEFAULT_START
    actions_before = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchone()[0]
    syms = [str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM st_status WHERE board='LIVE' "
        "ORDER BY 1").fetchall()]
    rep: dict = {"started_iso": t0.isoformat(), "window_start": w0,
                 "universe_n": len(syms), "actions_before": actions_before,
                 "events": {}, "totals": {}}
    print(f"[0] window_start={w0} universe={len(syms)} st syms"
          f"（st_status DISTINCT——转换潜力面 ⛔ 全库扫）", flush=True)

    rows = []
    per_sym: dict[str, list] = {}
    for sym in syms:
        axis = [str(r[0]) for r in store.con.execute(
            "SELECT ts FROM bars WHERE board='LIVE' AND symbol_id=? "
            "AND ts >= ? ORDER BY ts",
            [sym, dt.date.fromisoformat(w0)]).fetchall()]
        st_days = [str(r["ts"]) for r in store.read_st_status(
            "LIVE", sym, w0, "9999-12-31")]
        for d, typ in derive_hat_events(axis, st_days):
            rows.append(dict(board="LIVE", symbol_id=sym, ts=d, type=typ,
                             per_share_cash=None, split_ratio=None,
                             source_id="derived:st_status"))
            per_sym.setdefault(sym, []).append([d, typ])

    n_on = sum(1 for r in rows if r["type"] == "ST_HAT_ON")
    upserted = store.upsert_actions(rows)
    rep["events"] = per_sym
    rep["syms_with_events"] = len(per_sym)
    rep["totals"] = {"derived": len(rows), "ST_HAT_ON": n_on,
                     "ST_HAT_OFF": len(rows) - n_on, "upserted": upserted}
    rep["actions_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchone()[0]
    rep["elapsed_s"] = round(
        (dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")
    print(f"[done] derived={len(rows)}（ST_HAT_ON {n_on}/ST_HAT_OFF "
          f"{len(rows) - n_on}）syms_with_events={len(per_sym)} "
          f"upserted={upserted} actions {actions_before}→{rep['actions_after']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _o = sys.argv[2] if len(sys.argv) > 2 else "b134-st-hat"
    run(start=_s, out_name=_o)
