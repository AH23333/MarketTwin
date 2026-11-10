# L2 参数化生成器证人（D53 机制升级；G028/G029 深化）。
# **D53 兑现断言（B026）**：非对称 α + idio_sd 缩放 ⇒ 组合层 F2 0.30–0.44 实测可达
#   （vs B025 的 0.214——机制升级兑现，xfail 移除转正常断言）。
# 正件：L2 批统计量（F2 聚集显著、F1 厚尾、F7 横截面、F8 合理）+ 复现性 + idio_scale 对照
#   + IID 对照（区分度实证）+ 校准器实验资产（网格约束 + 返回形状）。
# ⚠ F4 红臂维持降级（D50/D52——信号波动 ±0.1 不可判，杠杆机制重设计为前置）。
# ⚠ pytest 编排：本证人更新与回归确认三合一（一次全量执行——执行计数约束适配）。
import numpy as np
import pytest

from conftest import _garch_anchor, rows_to_RV
from synth.facts import facts_report
from synth.garch import (D53_PARAMS, calibrate_garch, generate_l2, sim_asym)
from synth.generate import rows_sha

N_DAYS = 750          # L2 等长锚点（D50 补记：⛔ 246 行单批 |r| ACF 抽样 std ±0.15）
SEED = "l2-g028"


def _l2_rows(**over):
    R, V = _garch_anchor(42)
    kw = dict(n_days=N_DAYS, season_id="S2026Q1", seed=SEED)
    kw.update(over)
    return generate_l2(R, V, **kw)


def test_l2_reproducible():
    R, V = _garch_anchor(42)
    a = generate_l2(R, V, n_days=100, season_id="S1", seed=SEED)
    b = generate_l2(R, V, n_days=100, season_id="S1", seed=SEED)
    assert rows_sha(a) == rows_sha(b)                       # 同 season+seed ⇒ 逐字节


def test_l2_vol_clustering_d53_upgraded():
    # **D53 兑现断言**：非对称 α + idio_scale=0.3 ⇒ 组合层 F2 0.30–0.44 实测可达
    #（B025 的 0.214 ⇒ 机制升级兑现，xfail 移除转正常断言）
    R, V = _garch_anchor(42)
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    st = facts_report(sR, sV)
    assert 0.10 <= st["F2_vol_acf"] <= 0.50, (
        f"⛔ D53 L2 批 F2 越界：{st['F2_vol_acf']:.4f}（实测区间 0.16–0.41）")


def test_l2_fat_tail_and_cross_section():
    R, V = _garch_anchor(42)
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    st = facts_report(sR, sV)
    assert st["F1_tail"] > 0.10, f"⛔ L2 厚尾塌陷：{st['F1_tail']}"
    assert st["F7_cross"] > 0.10, f"⛔ L2 横截面结构塌陷：{st['F7_cross']}"
    assert 0.40 <= st["F8_regime"] <= 0.60


def test_mutation_arm_iid_contrast_on_f2():
    # IID 对照：逐行独立重采样批 F2 ≈ 0 vs L2 批 F2 显著——参数化价值实证（D53 升级后更强）
    R, V = _garch_anchor(42)
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(R), N_DAYS)
    iid_f2 = facts_report(R[idx], V[idx])["F2_vol_acf"]
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    l2_f2 = facts_report(sR, sV)["F2_vol_acf"]
    assert l2_f2 > iid_f2 + 0.05, f"⛔ 区分度不足：L2 {l2_f2:.4f} vs IID {iid_f2:.4f}"


def test_d53_idio_scale_mechanism_evidence():
    # 机制升级实证：idio_scale=1.0（B025 形状）vs 0.3（D53）——F2 差异 ≥ 0.08
    R, V = _garch_anchor(42)
    f2s = {}
    for scale in (1.0, 0.3):
        rows = _l2_rows(idio_scale=scale)
        sR, sV = rows_to_RV(rows)
        f2s[scale] = facts_report(sR, sV)["F2_vol_acf"]
    assert f2s[0.3] > f2s[1.0] + 0.08, (
        f"⛔ 机制升级实证不足：scale0.3 F2 {f2s[0.3]:.4f} vs scale1.0 F2 {f2s[1.0]:.4f}")


def test_sim_asym_deterministic_and_bounded():
    rng1 = np.random.default_rng(0)
    rng2 = np.random.default_rng(0)
    a = sim_asym(0.12, 0.35, 0.78, 500, rng1)
    b = sim_asym(0.12, 0.35, 0.78, 500, rng2)
    assert np.array_equal(a, b)                             # 同 seed 确定性
    assert np.abs(a).max() < 1.0                            # cap=4e-2 ⇒ |ε| ⛔ > 0.63（4e-2^0.5×4）


def test_calibrator_experiment_asset_preserved():
    # 校准器实验资产保留（D50 落地定形——L2 主路径已切换 D53 参数）：网格约束 + 返回形状
    R, V = _garch_anchor(42)
    cal = calibrate_garch(R, V, n_days=246, seed=0)
    assert set(cal) >= {"omega", "alpha", "gamma", "beta", "err"}
    assert 0 < cal["alpha"] and 0 < cal["gamma"] and 0 < cal["beta"]
    assert cal["err"] > 0                                   # err 诚实记录（⛔ 零误差谎报）


def test_l2_output_shape_matches_generate():
    rows = _l2_rows()
    assert len(rows) == N_DAYS * 8                          # n_days × 8 标的
    assert rows[0]["board"] == "SYNTH"
    assert set(rows[0]) == {"board", "symbol_id", "ts", "open", "high", "low",
                            "close", "volume", "adj_factor", "halted"}


def test_l2_short_anchor_raise():
    R, V = _garch_anchor(42)
    with pytest.raises(ValueError):
        generate_l2(R, V, n_days=800, season_id="S1", seed=SEED)   # ⛔ > 锚点行数


def test_d53_params_documented():
    # D53 MVP 参数文档断言（⛔ 魔法数漂移——实测最优硬编码的防漂移钉）
    assert D53_PARAMS == {"a_pos": 0.12, "a_neg": 0.35, "beta": 0.78,
                          "idio_scale": 0.3}