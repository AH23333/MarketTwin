# G037 证人：DSR/PBO 与 M0-P3 参考实现/论文印刷逐位一致（D27；docs/07 §4.2/§5）。
# golden = 论文印刷 4 位（0.1132 / 0.9004 / 0.9505×2；G003 已校核参考实现逐位，probes/m0-p3-dsrpbo/）。
# 变异臂：改系数（EMC 换 0.5 / 峰度项 (γ̂₄−1)/4 换成 γ̂₄/4——excess/total 混淆典型错形）⇒ golden 全破
# ⇒ 证人会红（系数 ⛔ 顺手优化）。
import math

import pytest
from hypothesis import given, settings, strategies as st

import experiment.dsr as dsr_mod
from experiment.dsr import dsr, sr0
from experiment.pbo import n_combinations, pbo


def test_golden_sr0_n100():
    assert round(sr0(0.5, 100), 4) == 0.1132


def test_golden_dsr_examples():
    d, s0, sr = dsr(2.5, 0.5, 100, 1250, -3.0, 10.0)
    assert (round(d, 4), round(s0, 4), round(sr, 6)) == (0.9004, 0.1132, 0.158114)
    assert round(dsr(2.5, 0.5, 46, 1250, -3.0, 10.0)[0], 4) == 0.9505
    assert round(dsr(2.5, 0.5, 88, 1250, 0.0, 3.0)[0], 4) == 0.9505


def test_mutation_arm_emc_change_breaks_golden(monkeypatch):
    monkeypatch.setattr(dsr_mod, "EMC", 0.5)
    with pytest.raises(AssertionError):
        assert round(dsr_mod.dsr(2.5, 0.5, 100, 1250, -3.0, 10.0)[0], 4) == 0.9004


def test_mutation_arm_kurtosis_term_breaks_golden():
    sr = 2.5 / math.sqrt(250.0)
    wrong_denom = math.sqrt(1.0 - (-3.0) * sr + (10.0 / 4.0) * sr * sr)
    z = (sr - sr0(0.5, 100)) * math.sqrt(1249) / wrong_denom
    wrong = 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))
    with pytest.raises(AssertionError):
        assert round(wrong, 4) == 0.9004


@settings(max_examples=200, deadline=None)
@given(n=st.integers(min_value=2, max_value=500),
       v=st.floats(min_value=0.01, max_value=5.0),
       t=st.integers(min_value=2, max_value=5000),
       g3=st.floats(min_value=-5, max_value=5),
       g4=st.floats(min_value=1.2, max_value=50),
       sr_a=st.floats(min_value=-3, max_value=6))
def test_property_dsr_in_unit_interval(n, v, t, g3, g4, sr_a):
    try:
        d = dsr(sr_a, v, n, t, g3, g4)[0]
    except ValueError:
        return  # 分母平方 ≤0 的组合无效（实现 raise）；property 只咬有效域
    assert 0.0 <= d <= 1.0


def test_property_dsr_monotone_decreasing_in_n():
    seq = [dsr(2.5, 0.5, n, 1250, -3.0, 10.0)[0] for n in (2, 5, 10, 46, 100, 1000)]
    assert all(a >= b for a, b in zip(seq, seq[1:]))


def test_pbo_hand_examples_zero_and_one():
    m_win = [[0.01, 0.02]] * 4
    assert pbo(m_win, 4) == 0.0
    m_flip = [[0.01, 0.02], [0.01, 0.02], [0.02, 0.01], [0.02, 0.01]]
    assert pbo(m_flip, 4) == 1.0


def test_pbo_combination_counts():
    assert n_combinations(4) == 6
    assert n_combinations(16) == 12870
    with pytest.raises(ValueError):
        n_combinations(5)


def test_pbo_random_matrix_near_choice_probability():
    # iid 随机矩阵：冠军 OOS 排名与 IS 独立 ⇒ 均匀 ⇒ P(λ<0) = floor(N/2)/N
    # （N=5 ⇒ 2/5=0.4；N=4 ⇒ 0.5。实测锚：0.3786 / 0.4843，2026-11-09 诊断现跑）
    import random
    rng = random.Random(20261109)
    vals5 = [pbo([[rng.gauss(0, 1) for _ in range(5)] for _ in range(40)], 8)
             for _ in range(40)]
    assert abs(sum(vals5) / len(vals5) - 0.4) < 0.05
    vals4 = [pbo([[rng.gauss(0, 1) for _ in range(4)] for _ in range(40)], 8)
             for _ in range(40)]
    assert abs(sum(vals4) / len(vals4) - 0.5) < 0.05


def test_pbo_true_champion_near_zero():
    import random
    rng = random.Random(20261109)
    m = [[rng.gauss(0.05, 0.01), rng.gauss(0.0, 0.01)] for _ in range(60)]
    assert pbo(m, 6) <= 0.1


@settings(max_examples=50, deadline=None)
@given(rows=st.integers(min_value=4, max_value=30),
       cols=st.integers(min_value=2, max_value=6))
def test_property_pbo_in_unit_interval(rows, cols):
    import random
    rng = random.Random(rows * 100 + cols)
    m = [[rng.gauss(0, 1) for _ in range(cols)] for _ in range(rows)]
    assert 0.0 <= pbo(m, 4) <= 1.0