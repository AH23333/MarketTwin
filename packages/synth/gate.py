# 风格化事实闸门（G028/G029；D36；D9：不达标 ⛔ 开盘；docs/05 §3）。
# **同构 CI（B017 证人三轮咬出的口径定形）**：锚点容差带 = 锚点经**与生成器完全相同的
# L1 管道**（generate：块行重采样 + 价格链 + 成交量行级噪声）n_boot 批的统计量分布——
# L1 固有保真度损失（块重采样截断长记忆）在正件与 CI 两边同样发生 ⇒ 抵消；
# ⛔ 矩阵层直接重采样标定（与生成管道异构 ⇒ 正件批 F5/F6/F7 系统性掉出，B017 实测）。
# 任一 FAIL ⇒ 整批作废（verdict='VOID'，⛔ 差一点就放行）。
# F5 MVP=5d 峰度单点；F8 MVP=涨跌日占比（完整形态随 L2）；F7 主判据=平均绝对两两相关。
import numpy as np

from .facts import facts_report
from .generate import generate, rows_to_RV

FACTS = ("F1_tail", "F2_vol_acf", "F3_ret_acf", "F4_leverage",
         "F5_agg_kurt", "F6_volume", "F7_cross", "F8_regime")


def anchor_gate_band(anchor_rows, *, t_anchor, n_days: int = 246, block: int = 30,
                     n_boot: int = 200, seed: int = 0) -> dict:
    """锚点经同一 L1 管道 n_boot 批的统计量 CI（{fact: (lo, hi)}）。
    每批 seed 独立（ci-{seed}-{i}）⇒ 批间独立；R/V 同管道同长度 ⇒ 与正件批同分布。
    容差带 = [q0.5, q99.5]（99%）：⛔ 90% 区间对合法批单次误杀 ~10%/项、8 项联合 ~40%
    （B017 证人三轮咬出——每轮不同项撞界）；闸门语义「统计上不可区分」。"""
    samples = []
    for i in range(n_boot):
        rows = generate(anchor_rows, t_anchor=t_anchor, n_days=n_days, block=block,
                        seed=f"ci-{seed}-{i}")
        R, V = rows_to_RV(rows)
        samples.append(facts_report(R, V))
    out = {}
    for f in FACTS:
        vals = np.array([s[f] for s in samples], dtype=float)
        vals = vals[~np.isnan(vals)]
        if len(vals) == 0:
            out[f] = (float("nan"), float("nan"))
        else:
            out[f] = (float(np.quantile(vals, 0.005)), float(np.quantile(vals, 0.995)))
    return out


def gate_verdict(stats: dict, band: dict) -> dict:
    """判定（D9）：合成批 8 项逐项 ∈ 同构 CI ⇒ OK；任一 FAIL ⇒ VOID（整批作废）。"""
    items = {}
    ok = True
    for f in FACTS:
        lo, hi = band[f]
        v = float(stats[f])
        passed = (not np.isnan(v)) and (not np.isnan(lo)) and lo <= v <= hi
        items[f] = {"value": None if np.isnan(v) else round(v, 6),
                    "ci": [None if np.isnan(lo) else round(lo, 6),
                           None if np.isnan(hi) else round(hi, 6)],
                    "passed": bool(passed)}
        ok = ok and passed
    return {"verdict": "OK" if ok else "VOID", "items": items,
            "F7_lam1_ratio": stats["F7_lam1_ratio"]}


def stylized_facts_gate(anchor_rows, *, t_anchor, seed, n_days: int = 246,
                        block: int = 30, n_boot: int = 200, gate_seed: int = 0) -> dict:
    """便捷入口：正件批 = generate(anchor_rows, seed=seed)；CI = 同管道 anchor_gate_band。
    返回 {verdict, items}（⛔ 差一点就放行——任一 FAIL 即 VOID）。"""
    rows = generate(anchor_rows, t_anchor=t_anchor, n_days=n_days, block=block,
                    seed=seed)
    R, V = rows_to_RV(rows)
    stats = facts_report(R, V)
    band = anchor_gate_band(anchor_rows, t_anchor=t_anchor, n_days=n_days,
                            block=block, n_boot=n_boot, seed=gate_seed)
    return gate_verdict(stats, band)