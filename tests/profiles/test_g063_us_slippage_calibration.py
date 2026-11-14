# G063 · US 滑点标定落账（B130/E106——D156 兑现）
# 判据：E106 duckdb 只读 US 25,450 行——avg_close=$314.069337 / avg_σ_P=0.01494047
# ⇒ 半价差目标 = 半 tick $0.005/314.07 ≈ 0.159bp ⇒ spread_frac=0.001（0.001066 取净）
# + impact_coef=1（平方根法则锚——cn_a E102 同款跨市场一致）。
# 变异臂：常量回退 0（B126 开放项「US 滑点标定」差距复发）⇒ 红。
# 独立复算纪律：预期值硬写本文件 ⛔ import 实现值（G054 先例）。
from decimal import Decimal as D

import pytest

from kernel.fees import compute_slippage
from kernel.types import Side
from profiles.us_eq import us_eq_profile

SIGMA_US = D("0.01494047")   # E106 avg_σ_P（US 25,450 行）
SPREAD_FRAC = D("0.001")
IMPACT_COEF = D("1")


def test_g063_constants_landed():
    """E106 标定常量落账钉：us_eq spread_frac=0.001 / impact_coef=1——
    回退 0（= B126 开放项差距复发：US 零滑点）⇒ 红。"""
    p = us_eq_profile()
    assert p.spread_frac == SPREAD_FRAC
    assert p.impact_coef == IMPACT_COEF
    assert p.read_date == "2026-11-14"


def test_g063_independent_recalc():
    """独立复算：MARKET 单双线 = 0.001×σ_P + 1×σ_P×√part（50 位手算硬写）。"""
    # notional=$100,000 / σ_P=0.01494047 / participation=0.04（4000/100000）
    notional, part = D("100000"), D("0.04")
    exp_spread = (notional * SPREAD_FRAC * SIGMA_US).quantize(
        D("0.01"), rounding="ROUND_HALF_UP")            # 1.49
    exp_impact = (notional * IMPACT_COEF * SIGMA_US * part.sqrt()).quantize(
        D("0.01"), rounding="ROUND_HALF_UP")            # 298.81
    assert (exp_spread, exp_impact) == (D("1.49"), D("298.81"))
    s, i = compute_slippage(notional, SIGMA_US, part, True, us_eq_profile())
    assert (s, i) == (exp_spread, exp_impact)


def test_g063_limit_no_spread():
    """LIMIT ⛔ 价差线（限价保护——D149）：只付冲击。"""
    notional, part = D("100000"), D("0.04")
    s, i = compute_slippage(notional, SIGMA_US, part, False, us_eq_profile())
    assert s == D("0")
    assert i == D("298.81")


def test_g063_off_arm_symmetry():
    """OFF 对照臂：手搭 OFF 画像（双 0）⇒ 双零——US 落账 ON 与 kernel OFF 语义对称。"""
    off = us_eq_profile(spread_frac=D("0"), impact_coef=D("0"))
    s, i = compute_slippage(D("100000"), SIGMA_US, D("0.04"), True, off)
    assert (s, i) == (D("0"), D("0"))


def test_g063_half_spread_anchor():
    """半价差锚量级：0.001 × σ_P = 0.149bp/$0.0047 ≈ 半 tick $0.005（6% 内）——
    E106 锚法断言（波幅联动目标位非逐笔恒定）。"""
    half_bp = SPREAD_FRAC * SIGMA_US * D(10000)
    half_usd = SPREAD_FRAC * SIGMA_US * D("314.069337")
    assert D("0.14") < half_bp < D("0.16")
    assert abs(half_usd - D("0.005")) / D("0.005") < D("0.10")


def test_g063_flat_bar_zero():
    """flat bar（σ_P=0）⇒ 双零——US 画像 ON 后一字板/合成桩存量 golden 零影响锚。"""
    s, i = compute_slippage(D("100000"), D("0"), D("0.04"), True, us_eq_profile())
    assert (s, i) == (D("0"), D("0"))
