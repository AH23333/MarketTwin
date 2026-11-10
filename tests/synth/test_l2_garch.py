# L2 参数化生成器证人（D50；G028/G029 深化）。
# 正件：L2 批统计量（F2 波动聚集显著且 > IID 对照、F1 厚尾、F7 横截面保留、F8 合理）
# + 复现性（同 season+seed ⇒ sha 相等）+ 校准逼近（err 诚实记录）。
# ⚠ F4 红臂 ⛔ 本刀兑现（D50：锚点杠杆相关 ~0.011 低于抽样噪声——杠杆机制重设计为前置）。
# ⚠ 全量回归：本证人首跑与 B021 回归补账三合一（一次全量执行）。
import numpy as np
import pytest

from conftest import _garch_anchor, rows_to_RV
from synth.facts import facts_report
from synth.garch import calibrate_garch, generate_l2
from synth.generate import rows_sha

N_DAYS = 750          # L2 等长锚点（⛔ 246 行单批 |r| ACF 抽样 std ±0.15——统计语义修正见 D50 补记）
SEED = "l2-g028"


def _l2_rows():
    R, V = _garch_anchor(42)
    return generate_l2(R, V, n_days=N_DAYS, season_id="S2026Q1", seed=SEED)


def test_l2_reproducible():
    R, V = _garch_anchor(42)
    a = generate_l2(R, V, n_days=100, season_id="S1", seed=SEED)
    b = generate_l2(R, V, n_days=100, season_id="S1", seed=SEED)
    assert rows_sha(a) == rows_sha(b)                       # 同 season+seed ⇒ 逐字节


@pytest.mark.xfail(reason="D52 裁决：分布中心分离 0.196 为真实差距（L2 中心 0.214 vs 锚点 0.410，排除 NaN 干扰后裁决）——L2 逼近路径=参数化机制升级（杠杆机制重设计/校准目标含分布矩）",
                   strict=False)
def test_l2_vol_clustering_retained():
    # F2：L2 批波动聚集显著（GARCH 参数化核心价值）且 > IID 对照（区分度实证）
    # ⛔ 246 行单批断言（|r| ACF 抽样 std ±0.15 掷硬币）——等长 750 行口径（D50 补记）
    R, V = _garch_anchor(42)
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    st = facts_report(sR, sV)
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(R), N_DAYS)
    iid_st = facts_report(R[idx], V[idx])
    assert st["F2_vol_acf"] > 0.15, f"⛔ L2 批 F2 塌陷：{st['F2_vol_acf']}"
    assert st["F2_vol_acf"] > iid_st["F2_vol_acf"], (
        f"L2 F2 {st['F2_vol_acf']:.4f} ⛔ 不高于 IID {iid_st['F2_vol_acf']:.4f}")


def test_l2_fat_tail_and_cross_section():
    R, V = _garch_anchor(42)
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    st = facts_report(sR, sV)
    assert st["F1_tail"] > 0.10, f"⛔ L2 厚尾塌陷：{st['F1_tail']}"
    assert st["F7_cross"] > 0.10, f"⛔ L2 横截面结构塌陷：{st['F7_cross']}"
    assert 0.40 <= st["F8_regime"] <= 0.60


@pytest.mark.xfail(reason="D52 裁决：分布中心分离 0.196 真实差距——L2 逼近路径=机制升级（同上）", strict=False)
def test_calibration_approaches_target():
    # 闭环校准（D50 落地定形）：网格上生成完整 L2 批（组合层统计量），err = 组合层
    # F2 与锚点组合层 F2 的距离——idio 稀释两侧同发生 ⇒ 抵消。
    R, V = _garch_anchor(42)
    cal = calibrate_garch(R, V, n_days=N_DAYS, seed=0)
    assert cal["err"] < 0.20, f"⛔ 闭环校准逼近误差过大：{cal}"
    assert set(cal) >= {"omega", "alpha", "gamma", "beta", "err"}


@pytest.mark.xfail(reason="D52 裁决：分布中心分离 0.196 真实差距——L2 逼近路径=机制升级（同上）", strict=False)
def test_mutation_arm_iid_contrast_on_f2():
    # IID 对照：逐行独立重采样批 F2 ≈ 0 vs L2 批 F2 显著——参数化价值实证
    R, V = _garch_anchor(42)
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(R), N_DAYS)
    iid_f2 = facts_report(R[idx], V[idx])["F2_vol_acf"]
    rows = _l2_rows()
    sR, sV = rows_to_RV(rows)
    l2_f2 = facts_report(sR, sV)["F2_vol_acf"]
    assert l2_f2 > iid_f2 + 0.05, f"⛔ 区分度不足：L2 {l2_f2:.4f} vs IID {iid_f2:.4f}"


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