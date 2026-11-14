# tests/kernel/test_g054_slippage.py —— G054 滑点/冲击成本线标定（D149）
# 判据：成本线承载（成交价 ⛔ 变——D22 接口形状兑现）；σ_P bar 派生（flat ⇒ 双零
# ——存量 flat-bar golden 零影响锚）；市价化（MARKET/STOP）付价差、限价化 ⛔（限价保护）；
# 冲击 √参与率 单调；独立复算对拍（⛔ import compute_slippage 复制漂移——公式独立重写）。
# 变异臂：σ 恒常数化（flat bar 也收滑点）⇒ 存量锚证人红。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import (AccountState, Bar, FeeTable, MarketProfile, OrderIntent,
                    OrderType, Side, Tif, step)
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def bar(ts="2026-01-06", o="10.00", h="10.50", l="9.80", c="10.20", vol=100_000):
    return Bar(symbol_id="600000", ts=ts, open=D(o), high=D(h), low=D(l),
               close=D(c), volume=vol)


def order(oid="O1", side=Side.BUY, qty=10_000, type=OrderType.MARKET,
          limit=None, stop=None, tif=Tif.DAY):
    return OrderIntent(order_id=oid, symbol_id="600000", side=side, type=type,
                       qty=qty, limit_price=D(limit) if limit else None,
                       stop_price=D(stop) if stop else None, tif=tif)


def fresh_state(cash="1000000"):
    return AccountState(account_id="A", season_id="S1", cash=D(cash))


def sigma_p(b: Bar) -> D:
    """独立复算：Parkinson σ_P（⛔ import kernel 实现——公式独立重写对拍）。"""
    r = (b.high / b.low).ln()
    return (r * r / (D(4) * D(2).ln())).sqrt()


def expected_slippage(b: Bar, filled: int, market_priced: bool, notional: D):
    """独立复算：spread/impact（E102 标定值硬写——cn_a spread_frac=0.01/impact_coef=1；
    HALF_UP 同 D20 money 语义）。"""
    from decimal import ROUND_HALF_UP
    s = sigma_p(b)
    q = D("0.01")
    spread = (notional * D("0.01") * s).quantize(q, rounding=ROUND_HALF_UP) \
        if market_priced else D("0")
    impact = (notional * s * (D(filled) / D(b.volume)).sqrt()).quantize(
        q, rounding=ROUND_HALF_UP)
    return spread, impact


# ---------------- 正件 ----------------
def witness_g054_flat_anchor(impl):
    """flat bar（一字板/合成桩）⇒ σ_P=0 ⇒ 双零——存量 flat-bar golden
    （api 9/G053 3/G052 6）零影响锚。"""
    b = bar(o="11.00", h="11.00", l="11.00", c="11.00")
    r = impl(fresh_state(), b, (order(qty=100),), P)
    assert len(r.fills) == 1
    assert r.fills[0].costs.spread_cost == 0 and r.fills[0].costs.impact_cost == 0
    assert r.fills[0].estimated_costs is False
    assert r.new_state.cash == D("998894.99")          # 100 万 − 1100 − 5.01（存量锚不动）


def test_g054_flat_bar_zero_slippage_legacy_anchor():
    witness_g054_flat_anchor(step)


def test_g054_mutation_sigma_constant_charges_flat():
    """变异臂：σ 恒常数化（flat bar 换 ranged 面也收滑点）⇒ 存量锚证人红。"""
    def sigma_const(state, b, orders, profile, segment="main"):
        return step(state, replace(b, high=D("10.50"), low=D("9.80")),
                    orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g054_flat_anchor(sigma_const)


def test_g054_market_pays_spread_and_impact():
    """市价单：价差 + 冲击双线 + estimated 标记；成交价 ⛔ 变（成本线承载）。"""
    b = bar()
    r = step(fresh_state(), b, (order(qty=10_000),), P)
    f = r.fills[0]
    notional = D("100000.00")                           # 10.00 × 10000
    spread, impact = expected_slippage(b, 10_000, True, notional)
    assert spread > 0 and impact > 0
    assert f.costs.spread_cost == spread and f.costs.impact_cost == impact
    assert f.price == D("10.00")                        # 成交价 ⛔ 变
    assert f.estimated_costs is True
    assert r.costs.spread_cost == spread and r.costs.impact_cost == impact
    # 现金扣滑点：100 万 − 100000 − 显性 26.00（G020 注记口径）− spread − impact
    assert r.new_state.cash == D("1000000") - notional - D("26.00") - spread - impact


def test_g054_limit_fill_no_spread():
    """限价买单成交（low 9.80 < lp 9.90 ⇒ @9.90）：⛔ 价差（限价保护——D22
    排队语义已有 cap 保守）+ 冲击照付 + estimated True。"""
    b = bar()
    r = step(fresh_state(), b, (order(qty=10_000, type=OrderType.LIMIT,
                                      limit="9.90"),), P)
    f = r.fills[0]
    assert f.price == D("9.90")
    notional = D("99000.00")
    spread, impact = expected_slippage(b, 10_000, False, notional)
    assert spread == 0
    assert f.costs.spread_cost == 0 and f.costs.impact_cost == impact and impact > 0
    assert f.estimated_costs is True


def test_g054_stop_pays_spread():
    """止损单：触发后市价化 ⇒ 付价差（吃单方）——MARKET/STOP 市价化族二分法。"""
    b = bar()
    r = step(fresh_state(), b, (order(qty=10_000, type=OrderType.STOP,
                                      stop="9.90"),), P)
    f = r.fills[0]
    assert f.price == D("10.00")                        # max(open 10.00, sp 9.90)
    notional = D("100000.00")
    spread, impact = expected_slippage(b, 10_000, True, notional)
    assert f.costs.spread_cost == spread and spread > 0
    assert f.costs.impact_cost == impact


def test_g054_impact_monotone_in_participation():
    """冲击 √参与率 单调：同 bar 下大单冲击 > 小单冲击（part 0.1 vs 0.001）。"""
    b = bar()
    r_small = step(fresh_state(), b, (order("S", qty=100),), P)
    r_big = step(fresh_state(), b, (order("B", qty=10_000),), P)
    assert r_big.fills[0].costs.impact_cost > r_small.fills[0].costs.impact_cost > 0


def test_g054_off_profile_zero():
    """OFF 画像（spread_frac=0/impact_coef=0）⇒ ranged bar 双零（开关语义）；
    MarketProfile 默认（手搭画像）天然 OFF。"""
    p_off = replace(P, spread_frac=D("0"), impact_coef=D("0"))
    r = step(fresh_state(), bar(), (order(qty=10_000),), p_off)
    assert r.fills[0].costs.spread_cost == 0 and r.fills[0].costs.impact_cost == 0
    assert r.fills[0].estimated_costs is False
    p_bare = MarketProfile(market="CN_A", fees=FeeTable())
    r2 = step(fresh_state(), bar(), (order(qty=10_000),), p_bare)
    assert r2.fills[0].costs.spread_cost == 0 and r2.fills[0].costs.impact_cost == 0
