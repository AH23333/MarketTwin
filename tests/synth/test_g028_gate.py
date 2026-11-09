# G028 证人：风格化闸门 8 项（D36/D9；docs/05 §3）。
# 正件：L1 合法批（generate 产出）经同构 CI 判定 8/8 全过（合成与锚点经同一管道在统计上
# 不可区分——同构 CI 口径见 gate.py，B017 证人三轮咬出）。
# 变异臂：漂移坏批（管道批 + φ 动量）⇒ F3 FAIL ⇒ verdict=VOID（⛔ 差一点就放行）。
from conftest import rows_to_RV
from synth.facts import facts_report
from synth.gate import anchor_gate_band, gate_verdict
from synth.generate import generate

T_ANCHOR_IDX = 365


def test_g028_good_batch_passes_all_eight(anchor_rows):
    rows, ts_list = anchor_rows
    t_anchor = ts_list[T_ANCHOR_IDX]
    rep = stylized(rows, t_anchor, seed="g028-ok")
    assert rep["verdict"] == "OK", f"⛔ 正件批被作废：{rep['items']}"
    assert len(rep["items"]) == 8 and all(i["passed"] for i in rep["items"].values())


def test_g028_mutation_arm_drift_batch_void(anchor_rows):
    # 漂移坏批（同管道块采样 246 行 + φ 动量变形）⇒ F3 显著自相关 ⇒ FAIL ⇒ 整批 VOID（D9）
    rows, ts_list = anchor_rows
    t_anchor = ts_list[T_ANCHOR_IDX]
    band = anchor_gate_band(rows, t_anchor=t_anchor, seed=0)
    Rd, Vd = _drifted_batch(rows, t_anchor)
    rep = gate_verdict(facts_report(Rd, Vd), band)
    assert rep["verdict"] == "VOID"
    assert rep["items"]["F3_ret_acf"]["passed"] is False


def stylized(rows, t_anchor, seed):
    from synth.gate import stylized_facts_gate
    return stylized_facts_gate(rows, t_anchor=t_anchor, seed=seed)


def _drifted_batch(rows, t_anchor, phi=0.3):
    """同管道采样形状（246 行块重采样）+ 动量变形（唯一差异 = 变形本身）。返回 (Rd, Vd)。"""
    import numpy as np
    R, V = rows_to_RV([r for r in rows if str(r["ts"]) <= str(t_anchor)])
    rng = np.random.default_rng(11)
    idx = []
    while len(idx) < 246:
        s = int(rng.integers(0, len(R) - 30 + 1))
        idx.extend(range(s, min(s + 30, len(R))))
    idx = np.asarray(idx[:246])
    Rd = R[idx].copy()
    Rd[1:] += phi * R[idx][:-1]
    return Rd, V[idx]