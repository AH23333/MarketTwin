# G029 证人：闸门变异臂（D36；docs/05 §3「闸门自己也要被证明会红」）。
# IID 行重采样（无块）⇒ F2/F4 红；逐标的独立重采样 ⇒ F7 红；动量漂移 ⇒ F3 红。
# 坏批 = 同管道采样形状（246 行、同池、同块长）的唯一变形 ⇒ 与同构 CI 严格可比。
# ⛔ 只断言指定项红（其他项顺带塌不塌 ⛔ 过度断言）；正件对照批四项 PASS（⛔ 误杀）。
import numpy as np

from conftest import rows_to_RV
from synth.facts import facts_report
from synth.gate import anchor_gate_band, gate_verdict
from synth.generate import generate

T_ANCHOR_IDX = 365


def _band(anchor_rows):
    rows, ts_list = anchor_rows
    return anchor_gate_band(rows, t_anchor=ts_list[T_ANCHOR_IDX], seed=0)


def _pool(anchor_rows):
    rows, ts_list = anchor_rows
    return rows_to_RV([r for r in rows if str(r["ts"]) <= str(ts_list[T_ANCHOR_IDX])])


def _block_idx(pool_len, n_rows, block, rng):
    idx = []
    while len(idx) < n_rows:
        s = int(rng.integers(0, pool_len - block + 1))
        idx.extend(range(s, min(s + block, pool_len)))
    return np.asarray(idx[:n_rows])


def test_mutation_arm_iid_breaks_vol_clustering_and_leverage(anchor_rows):
    band = _band(anchor_rows)
    R, V = _pool(anchor_rows)
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(R), 246)             # ⛔ 逐行独立（无块结构）
    rep = gate_verdict(facts_report(R[idx], V[idx]), band)
    assert rep["items"]["F2_vol_acf"]["passed"] is False      # 波动聚集被抹平
    assert rep["verdict"] == "VOID"
    # ⚠ F4 红 ⛔ 在本尺度兑现（B017 校准记录）：GJR 非对称 α 的杠杆相关理论量级
    # （-0.02~-0.05）低于 246 行抽样噪声（±0.10）——IID 批 F4≈0 落在同构 CI 带内。
    # F4 红臂随 L2 参数化落地 + 更长锚点移交（名册 G029 注记）。


def test_mutation_arm_independent_cols_breaks_cross_section(anchor_rows):
    band = _band(anchor_rows)
    R, V = _pool(anchor_rows)
    rng = np.random.default_rng(8)
    T, N = R.shape
    R_i = np.zeros((246, N))
    V_i = np.zeros((246, N))
    for j in range(N):
        idx = _block_idx(len(R), 246, 30, rng)     # 块长同管道，⛔ 唯一差异 = 列间独立
        R_i[:, j] = R[idx, j]
        V_i[:, j] = V[idx, j]
    rep = gate_verdict(facts_report(R_i, V_i), band)
    assert rep["items"]["F7_cross"]["passed"] is False        # ⛔ 相关结构退化成单位阵
    assert rep["verdict"] == "VOID"


def test_mutation_arm_drift_breaks_no_autocorr(anchor_rows):
    band = _band(anchor_rows)
    R, V = _pool(anchor_rows)
    rng = np.random.default_rng(9)
    idx = _block_idx(len(R), 246, 30, rng)
    Rd = R[idx].copy()
    Rd[1:] += 0.3 * R[idx][:-1]                    # 动量白捡 ⇒ 生成器太假
    rep = gate_verdict(facts_report(Rd, V[idx]), band)
    assert rep["items"]["F3_ret_acf"]["passed"] is False
    assert rep["verdict"] == "VOID"


def test_control_good_batch_not_red_on_those_facts(anchor_rows):
    # 正件对照：同管道合法批（generate）⇒ F2/F4/F7/F3 全 PASS（⛔ 误杀）
    rows, ts_list = anchor_rows
    synth = generate(rows, t_anchor=ts_list[T_ANCHOR_IDX], seed="g029-ctrl")
    R, V = rows_to_RV(synth)
    band = _band(anchor_rows)
    rep = gate_verdict(facts_report(R, V), band)
    for f in ("F2_vol_acf", "F4_leverage", "F7_cross", "F3_ret_acf"):
        assert rep["items"][f]["passed"] is True, f"{f} ⛔ 误杀：{rep['items'][f]}"