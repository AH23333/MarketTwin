# tests/kernel/test_fees.py —— G011–G014 费用表证人 + 变异臂（work/08 §3：先跑变异臂确认会红）
# golden 值主人 = work/01 §6.1 + work/08 §6（⛔ 凭记忆改 golden）。
# 本文件内 mutant = 仪器假实现（G010 grep 口径：生产代码 packages/apps ⛔ 第二实现；tests 变异臂合法）。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import Side, compute_costs
from profiles.cn_a import cn_a_profile


def _buy(p, n=D("100000")):
    return compute_costs(n, int(n / D("100")), Side.BUY, p)


def _sell(p, n=D("100000")):
    return compute_costs(n, int(n / D("100")), Side.SELL, p)


# ---------------- G011 费用表逐条 ----------------
def witness_g011(buyer, seller):
    p = cn_a_profile()
    b, s = buyer(p), seller(p)
    assert (b.commission, b.stamp_tax, b.transfer_fee, b.total) == (
        D("25.00"), D("0.00"), D("1.00"), D("26.00"))
    assert (s.commission, s.stamp_tax, s.transfer_fee, s.total) == (
        D("25.00"), D("50.00"), D("1.00"), D("76.00"))
    assert b.total + s.total == D("102.00")          # 往返 10.2bp（docs/06 §2.3）


def test_g011_positive():
    witness_g011(_buy, _sell)


def test_g011_mutation_stamp_both_sides():
    """变异臂：印花税双边 ⇒ G011 红（且红在费用表那一维）。"""
    def both_sides(p, n=D("100000")):
        c = _buy(p, n)
        return replace(c, stamp_tax=(n * p.fees.stamp_tax_rate).quantize(D("0.01")))
    with pytest.raises(AssertionError):
        witness_g011(both_sides, _sell)


# ---------------- G012 最低佣金 ----------------
def witness_g012(impl):
    p = cn_a_profile()
    c = impl(D("1000"), 10, Side.BUY, p)
    assert c.commission == D("5.00")                 # ⛔ 0.25


def test_g012_positive():
    witness_g012(compute_costs)


def test_g012_mutation_no_minimum():
    def no_min(n, q, s, p):
        c = compute_costs(n, q, s, p)
        return replace(c, commission=(n * p.fees.commission_rate).quantize(D("0.01")))
    with pytest.raises(AssertionError):
        witness_g012(no_min)


# ---------------- G013 印花税方向 ----------------
def witness_g013(impl):
    p = cn_a_profile()
    assert impl(D("100000"), 1000, Side.BUY, p).stamp_tax == D("0.00")
    assert impl(D("100000"), 1000, Side.SELL, p).stamp_tax > 0


def test_g013_positive():
    witness_g013(compute_costs)


def test_g013_mutation_stamp_on_buy():
    def stamp_buy(n, q, s, p):
        c = compute_costs(n, q, s, p)
        if s == Side.BUY:
            return replace(c, stamp_tax=(n * p.fees.stamp_tax_rate).quantize(D("0.01")))
        return c
    with pytest.raises(AssertionError):
        witness_g013(stamp_buy)


# ---------------- G014 含规费开关 ----------------
def witness_g014(impl):
    p_incl = cn_a_profile()
    p_excl = cn_a_profile(commission_includes_regulatory_fees=False)
    c_incl = impl(D("100000"), 1000, Side.SELL, p_incl)
    c_excl = impl(D("100000"), 1000, Side.SELL, p_excl)
    # True ⇒ ⛔ 另收经手/证管
    assert c_incl.handling_fee == D("0.00") and c_incl.regulatory_fee == D("0.00")
    # False ⇒ 三项分列：0.0341‰=3.41、0.02‰=2.00，合计更大
    assert c_excl.handling_fee == D("3.41") and c_excl.regulatory_fee == D("2.00")
    assert c_excl.total == D("81.41") > c_incl.total


def test_g014_positive():
    witness_g014(compute_costs)


def test_g014_mutation_double_count():
    """变异臂：含规费=True 仍重复计经手/证管 ⇒ 红。"""
    def double_count(n, q, s, p):
        c = compute_costs(n, q, s, p)
        if p.commission_includes_regulatory_fees:
            return replace(c,
                           handling_fee=(n * p.fees.handling_rate).quantize(D("0.01")),
                           regulatory_fee=(n * p.fees.regulatory_rate).quantize(D("0.01")))
        return c
    with pytest.raises(AssertionError):
        witness_g014(double_count)
