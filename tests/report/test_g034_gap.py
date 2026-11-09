# G034 证人：落差恒等式（D39；docs/02 §1.1）。
# 正件：Decimal 随机三盘 α ⇒ gap_decomposition 恒等式逐位 + verify_identity True；
# excess_alpha 简单超额口径正件。
# 变异臂：漏段实现（缺 seg2）⇒ raise；float 污染实现 ⇒ verify_identity False（⛔ float）。
import random
from decimal import Decimal

import pytest

from report.gap import excess_alpha, gap_decomposition, verify_identity


def _rand_alphas():
    rng = random.Random(20261109)
    return tuple(Decimal(str(round(rng.uniform(-1.0, 2.0), 6))) for _ in range(3))


def test_identity_holds_bitwise():
    s, b, l = _rand_alphas()
    d = gap_decomposition(s, b, l)
    assert d["total"] == d["seg1"] + d["seg2"]            # Decimal 逐位
    assert verify_identity(d) is True
    assert d["seg1"] == s - b and d["seg2"] == b - l


def test_excess_alpha_simple_excess():
    # bench = 等权 B&H：α = nav 增幅 − bench 增幅
    a = excess_alpha(1100, 1000, 1050, 1000)
    assert a == Decimal("1100") / Decimal("1000") - Decimal("1050") / Decimal("1000")
    assert a == Decimal("0.05")


def test_mutation_arm_missing_segment_raises():
    s, b, l = _rand_alphas()
    broken = {"total": s - l, "seg1": s - b}              # ⛔ 漏 seg2
    with pytest.raises(ValueError):
        verify_identity(broken)


def test_mutation_arm_float_pollution_rejected():
    # ⛔ float（D39）：verify_identity 拒收非 Decimal 输入——Decimal(str(x)) 往返会把
    # float 污染「洗白」成精确比较（B018 证人首跑咬出）；float 域恒等式本就不可靠：
    assert (0.1 + 0.2 - 0.3) != 0.0               # float 域演示：舍入残差 ≠ 0
    broken_float = {"total": 0.1 - 0.3, "seg1": 0.1 - 0.2, "seg2": 0.2 - 0.3}
    with pytest.raises(ValueError):
        verify_identity(broken_float)


def test_mutation_arm_nonpositive_base_raises():
    with pytest.raises(ValueError):
        excess_alpha(1100, 0, 1050, 1000)