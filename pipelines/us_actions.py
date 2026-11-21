# pipelines/us_actions.py —— B099 US 拆股 actions 补录（D136）
# 背景：B098 US_EQ 2y 回填跳变抽检 13 案中 2 案拆股形态（NFLX 2025-11-17 ÷10.08 /
#   BKNG 2026-04-06 ÷23.8——2y 窗预存非 B098 引入）；US corporate_actions 零行
#   （B099 恢复检查单实证）⇒ gate/deep_scan 除权对照面对 US 拆股跳变全盲（跨拆股日
#   持仓假崩盘语义——kernel SPLIT 面无数据可施）。
# 源 = ak.stock_us_daily(symbol, adjust="qfq") vs 库内未复权 close（sina 安全域 ⛔ 东财
#   push2 限流域——K013 同日五连挡第十次实证；库内 raw = B098 同端点写入——同源自洽）。
# 推导：因子 = raw/qfq（sina 前复权累计因子）；日间因子商 |factor_prev/factor_cur - 1|
#   > 15% ⇒ 拆股日，扩张倍数 = factor_prev/factor_cur（D79/B052 口径）。
#   C1 侦察实测：NFLX 因子 10.0→1.0（10:1 精确）；BKNG 25.1258→1.0048（商 25.0058——
#   qfq 4 位舍入噪声 0.023% ⇒ 整数吸附 25，容差 0.5% 文档化）；BKNG 拆后因子 1.0048
#   尾差 = 小额分红调整因子痕迹（US DIVIDEND 面补录另立候选 ⛔ 本刀范围）。
# **C3 全 50 扫第三案（HON）⇒ bars 面一致性护栏定形**：US.HON 2026-06-29 因子 0.5007→
#   1.0031（商 0.4992）但 raw 面全历史零 >10% 跳变（232.21→227.80 连续）——源端 qfq/raw
#   口径分歧（疑回溯重述；因子前段 <1 与 NFLX/BKNG 前复权惯例反向）。bars 面（游戏面）
#   无跳变 ⇒ ⛔ 补录（kernel 会对连续面假腰斩持仓）；护栏 = |raw 阶跃 × 扩张倍数 - 1| ≤
#   25%（真拆股实测偏差：NFLX 0.8% / BKNG 4.9% / HON 51% ✗ 拦截——如实落账 rejected）。
# 映射（K016 纪律）：date/close 列名现读钉（与 ingest_us_eq.fetch_sina 同端点）⛔ 位置索引。
# 窗口 [2024-11-04, yesterday]（US_EQ 2y 锚——B098/D135 对齐；K011 ⛔ 今日盘中）。
# 纯函数 _detect_split_days/_snap_ratio 为证人面（tests/data/test_d136_us_actions.py）。
# ⛔ 进 pytest（真网络只在 pipelines/——B084 先例）；审计 probes/b099-us-splits/report.json。
import datetime as dt
import json
import sys
import time
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from store import Store  # noqa: E402

DATA = ROOT / "data"
US_START = "2024-11-04"   # US_EQ 2y 窗口锚（B098/D135 对齐）
FACTOR_JUMP = 0.15         # 因子日间跳变阈值（拆股检测下限；<1.15:1 拆股 ⛔ 覆盖——注记）
SNAP_TOL = 0.005           # 整数吸附容差（qfq 因子 4 位舍入噪声尺度——C1 实测 0.023%）
BARS_CONSISTENCY_TOL = 0.25  # bars 面自洽容差：|raw_cur/raw_prev × 扩张倍数 - 1| ≤ 25%
BARS_STEP_FLOOR_FRAC = 0.5   # raw 阶跃下限系数：|raw 阶跃| ≥ |1/倍数 - 1| × 50%（D138）
# B099 C3 实证护栏（HON 假阳性——50 全扫第三案）：qfq 因子跳变而 raw 面（bars/游戏面）
#   连续（232.21→227.80 零阶跃）⇒ 源端 qfq/raw 口径分歧（疑回溯重述，因子前段 <1 与
#   NFLX/BKNG 前复权惯例反向）——bars 面无跳变 ⛔ 补录（kernel 会对连续面假调整持仓）。
#   真拆股 raw 阶跃与 1/扩张倍数自洽：NFLX 偏差 0.8% / BKNG 4.9% / HON 51% ✗ 拦截。
# **B102 D138 盲区补强（B101 PFE 2026-05-07 13.3% qfq 断层贴阈驱动——HON 同款家族
#   第二例，差 1.65ppm 即入检测面）**：单条件 |raw 阶跃 × 倍数 - 1| ≤ 25% 在「15%–25%
#   qfq 断层 + raw 平」形态会放行（raw 平 ⇒ raw_ratio≈1，×1.16 ⇒ |1.16-1|=16% ≤ 25% ✗）；
#   条件② raw 面必须真有拆股级阶跃：|raw 阶跃| ≥ |1/倍数 - 1| × 50%（真拆股理论阶跃
#   半程——市场波动余量；实测真拆股阶跃与理论几乎精确：NFLX 90.08% vs 90%、BKNG
#   95.8% vs 96%；PFE 假想 16% 断层 raw 平 0.19% < 6.9% ✗ 拦截；HON 双条件双拦）。


def _snap_ratio(derived: D) -> D:
    """扩张倍数整数吸附：|derived - round(derived)| / derived ≤ 0.5% ⇒ 吸附整数
    （qfq 因子 4 位舍入噪声尺度——C1 实测：BKNG 25.0058 → 25，噪声 0.023%）；
    超容差保留原值（1.5:1 类真实非整数拆股 ⛔ 误吸）。"""
    r = derived.quantize(D("1"), rounding="ROUND_HALF_UP")
    if derived != 0 and abs(derived - r) / abs(derived) <= D(str(SNAP_TOL)):
        return r
    return derived


def _detect_split_days(days, raw_close, qfq_close, threshold=FACTOR_JUMP,
                       bars_tol=BARS_CONSISTENCY_TOL,
                       step_floor_frac=BARS_STEP_FLOOR_FRAC):
    """(days, raw_close, qfq_close) 对齐序列 → [(ts, 扩张倍数 Decimal, bars 面自洽 bool)]
    （纯函数——证人面）。因子 = raw/qfq；日间扩张倍数偏离 1 超 threshold ⇒ 拆股候选；
    bars 面自洽双条件（D138）：① raw 阶跃与扩张倍数一致（|raw_cur/raw_prev × 倍数 - 1|
    ≤ bars_tol）+ ② raw 面真有拆股级阶跃（|raw 阶跃| ≥ |1/倍数 - 1| × step_floor_frac——
    盲区闭合：qfq 断层 raw 平 ⛔ 放行；HON 假阳性护栏：qfq 跳变而 raw 连续 ⇒ False
    ⛔ 补录）。
    零值/缺失防护：任一侧价格为 0 ⇒ 该对跳过（⛔ 除零）。"""
    out = []
    for i in range(1, len(days)):
        if not (raw_close[i - 1] and raw_close[i] and qfq_close[i - 1] and qfq_close[i]):
            continue
        f_prev = D(str(raw_close[i - 1])) / D(str(qfq_close[i - 1]))
        f_cur = D(str(raw_close[i])) / D(str(qfq_close[i]))
        ratio = f_prev / f_cur
        if abs(ratio - D("1")) > D(str(threshold)):
            snapped = _snap_ratio(ratio.quantize(D("0.000001")))
            raw_ratio = D(str(raw_close[i])) / D(str(raw_close[i - 1]))
            consistent = abs(raw_ratio * snapped - D("1")) <= D(str(bars_tol))
            expected_step = abs(D("1") / snapped - D("1"))
            has_step = abs(raw_ratio - D("1")) >= expected_step * D(str(step_floor_frac))
            out.append((days[i], snapped, consistent and has_step))
    return out


def run(out_name="b099-us-splits") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = time.time()
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    rep: dict = {"started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
                 "source": "sina-qfq-factor(ak.stock_us_daily qfq vs 库内未复权)",
                 "window": [US_START, yesterday], "threshold": FACTOR_JUMP,
                 "snap_tol": SNAP_TOL}
    syms = sorted(str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id LIKE 'US.%'").fetchall())
    existing = store.read_action_dates("LIVE", syms, US_START, yesterday)
    # B246/EM-02：去重键类型感知——read_action_dates 返回 (sid, ts) 二元组无 type，
    # 同日已入库 DIVIDEND 行 ⇒ SPLIT 腿被误判 already 吞腿（raw bars 拆股跳变无校正
    # ⇒ 跨拆股日持仓假崩盘——D136 立刀背景复活；cn_actions.py 三元组口径对照）；
    # SPLIT 腿只对既有 SPLIT 行去重。
    existing_splits = {(str(r[0]), str(r[1])) for r in store.con.execute(
        "SELECT symbol_id, ts FROM corporate_actions "
        "WHERE board='LIVE' AND type='SPLIT' AND symbol_id LIKE 'US.%'").fetchall()}
    rep["syms_n"] = len(syms)
    rep["existing_us_action_dates"] = len(existing)
    print(f"[1] 库内 US 标的 {len(syms)} 只；window: [{US_START},{yesterday}]；"
          f"既有 US action 日 {len(existing)}", flush=True)

    import akshare as ak   # 惰性导入（⛔ 模块级——tests importlib 加载面安全——B089 先例）
    agg = {"scanned": 0, "no_bars": 0, "fetch_errors": 0,
           "splits": 0, "upserted": 0, "already": 0, "rejected_on_bars": 0}
    details: list = []
    rejected: list = []
    ing = dt.datetime.now(dt.timezone.utc)
    for idx, sid in enumerate(syms, 1):
        try:
            bars = store.read_bars("LIVE", sid, US_START, yesterday)
            if not bars:
                agg["no_bars"] += 1
                continue
            qfq = ak.stock_us_daily(symbol=sid.split(".", 1)[1], adjust="qfq")
            qd = {str(d)[:10]: float(c) for d, c in zip(qfq["date"], qfq["close"])}
            kept = [r for r in bars if str(r["ts"]) in qd]
            days = [str(r["ts"]) for r in kept]
            raw = [float(r["close"]) for r in kept]
            qfq_c = [qd[str(r["ts"])] for r in kept]
            agg["scanned"] += 1
            batch = []
            for ts, ratio, on_bars in _detect_split_days(days, raw, qfq_c):
                if not on_bars:
                    agg["rejected_on_bars"] += 1   # HON 形：qfq 跳变 raw 连续 ⛔ 补录（如实落账）
                    rejected.append({"symbol": sid, "ts": ts, "split_ratio": str(ratio),
                                     "reason": "qfq_factor_jump_but_bars_continuous"})
                    continue
                if (sid, ts) in existing_splits:   # B246/EM-02：SPLIT 腿类型感知去重（⛔ 无类型二元组吞腿）
                    agg["already"] += 1
                    continue
                batch.append(dict(board="LIVE", symbol_id=sid, ts=ts, type="SPLIT",
                                  per_share_cash=None, split_ratio=ratio,
                                  source_id="akshare", ingested_at=ing))
                details.append({"symbol": sid, "ts": ts, "split_ratio": str(ratio)})
                agg["splits"] += 1
            agg["upserted"] += store.upsert_actions(batch)
        except Exception as e:
            agg["fetch_errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{sid}: {str(e)[:150]}")
        print(f"[scan] {idx}/{len(syms)} {sid} splits={agg['splits']} "
              f"err={agg['fetch_errors']} t={time.time()-t0:.1f}s", flush=True)
    rep["totals"] = agg
    rep["split_detail"] = details
    rep["rejected_on_bars_detail"] = rejected

    # 收口读数（现读——⛔ 凭计数器）
    rep["us_actions_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id LIKE 'US.%'").fetchone()[0]
    rep["us_split_rows"] = [list(map(str, r)) for r in store.con.execute(
        "SELECT symbol_id, ts, split_ratio, source_id FROM corporate_actions "
        "WHERE symbol_id LIKE 'US.%' ORDER BY symbol_id, ts").fetchall()]
    rep["actions_total_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchone()[0]
    rep["elapsed_s"] = round(time.time() - t0, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] upserted={agg['upserted']} splits={agg['splits']} "
          f"errors={agg['fetch_errors']} us_actions={rep['us_actions_after']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _o = sys.argv[1] if len(sys.argv) > 1 else "b099-us-splits"
    run(out_name=_o)
