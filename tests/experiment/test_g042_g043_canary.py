# G042/G043 证人：金丝雀（D34；docs/07 §6.2）。
# G042：用金丝雀 ⇒ VOID（作废）；⛔ 用 ⇒ OK（⛔ 误杀即红）。
# G043：构造与当前可见列相关 ≈0（闸门）；每季换构造；双射确定性（同季重跑逐位相等）。
# 变异臂：可见列里塞金丝雀本身 ⇒ 闸门必 raise。
import random

import pytest

from experiment.canary import _pearson, build_canary, canary_gate, canary_verdict

N = 1000
SEED = 20261109


def _market():
    """固定种子模拟市：next_close 与 close_t 有真实自相关（闸门的真实考验面）。"""
    rng = random.Random(SEED)
    px = 100.0
    nxt, cur, vol = [], [], []
    for _ in range(N):
        ret = rng.gauss(0, 0.02)
        px *= (1 + ret)
        nxt.append(px)
        cur.append(px / (1 + ret))
        vol.append(1e6 * (1 + rng.gauss(0, 0.1)))
    return nxt, {"close_t": cur, "volume": vol}


def test_g43_canary_gate_passes_on_real_corr_structure():
    nxt, visible = _market()
    canary = build_canary(nxt, "S2026Q1")
    rhos = canary_gate(canary, visible, threshold=0.1)     # ⛔ raise 才算过
    assert all(abs(r) <= 0.1 for r in rhos.values())


def test_g43_season_changes_construction():
    nxt, _ = _market()
    a = build_canary(nxt, "S2026Q1")
    b = build_canary(nxt, "S2026Q2")
    assert a != b                                          # 每季换构造（G043）


def test_g43_bijection_deterministic_and_full_range():
    nxt, _ = _market()
    a1 = build_canary(nxt, "S2026Q1")
    a2 = build_canary(nxt, "S2026Q1")
    assert a1 == a2                                        # 同季确定性
    assert sorted(a1) == [i / N for i in range(N)]         # 双射：秩全覆盖 ⛔ 重号


def test_g43_mutation_arm_gate_catches_self():
    nxt, _ = _market()
    canary = build_canary(nxt, "S2026Q1")
    with pytest.raises(ValueError):
        canary_gate(canary, {"canary_itself": canary}, threshold=0.1)


def test_g042_verdict_void_when_used():
    rng = random.Random(SEED)
    nxt, _ = _market()
    canary = build_canary(nxt, "S2026Q1")
    base = [rng.gauss(0, 1) for _ in range(N)]
    pred_used = [0.8 * c + 0.2 * b for c, b in zip(canary, base)]
    assert canary_verdict(pred_used, canary) == "VOID"     # 用了未来信息 ⇒ 作废


def test_g042_mutation_arm_no_false_kill():
    rng = random.Random(SEED + 1)
    nxt, _ = _market()
    canary = build_canary(nxt, "S2026Q1")
    base = [rng.gauss(0, 1) for _ in range(N)]
    rho = abs(_pearson(base, canary))
    assert rho <= 0.1                                      # 前置：独立噪声确实不相关
    assert canary_verdict(base, canary) == "OK"            # ⛔ 用却作废（误杀）⇒ 红


def test_min_samples_rejected():
    with pytest.raises(ValueError):
        build_canary([1, 2, 3, 4, 5], "S1")                # ⛔ 统计无意义的小样本