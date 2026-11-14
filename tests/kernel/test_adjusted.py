# tests/kernel/test_adjusted.py —— G020 复权 ⛔ 混用 + 变异臂
# 规范：work/01 §4 存储口径（费用按未复权实际成交金额）；变异臂 = 用复权价算费 ⇒ 红。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import AccountState, Bar, OrderIntent, OrderType, Side, Tif, compute_costs, step
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def _bar(adj):
    return Bar(symbol_id="600000", ts="2026-01-06", open=D("10.00"), high=D("10.50"),
               low=D("9.80"), close=D("10.20"), volume=100_000, adj_factor=D(adj))


def _orders():
    return (OrderIntent("B1", "600000", Side.BUY, OrderType.MARKET, 10_000, tif=Tif.DAY),)


def witness_g020(impl):
    """adj_factor 变 ⇒ 成交价/费用 ⛔ 变（费用只认实际成交额）。
    D149 随动：ranged bar ⇒ 滑点/冲击双线加成（E102 标定 cn_a spread_frac=0.01/
    impact_coef=1——独立复算）；显性层 26.00 不变（万2.5 含规费：25+0+1）。"""
    from decimal import ROUND_HALF_UP
    s = AccountState(account_id="A", season_id="S", cash=D("1000000"))
    r1 = impl(s, _bar("1"), _orders(), P)
    r2 = impl(s, _bar("1.5"), _orders(), P)
    assert r1.fills == r2.fills and r1.costs.total == r2.costs.total
    assert r1.fills[0].price == D("10.00")            # 实际价，⛔ 复权价 15
    ln_hl = (D("10.50") / D("9.80")).ln()             # σ_P 独立复算（⛔ import 实现）
    sigma = (ln_hl * ln_hl / (D(4) * D(2).ln())).sqrt()
    q = D("0.01")
    spread = (D("100000") * D("0.01") * sigma).quantize(q, rounding=ROUND_HALF_UP)
    impact = (D("100000") * sigma * (D("10000") / D("100000")).sqrt()).quantize(
        q, rounding=ROUND_HALF_UP)
    assert r1.costs.spread_cost == spread and r1.costs.impact_cost == impact
    assert r1.costs.total == D("26.00") + spread + impact   # 显性 26 + 滑点双线


def test_g020_positive():
    witness_g020(step)


def test_g020_mutation_adjusted_price_fees():
    """变异臂：数据层把复权价喂进内核 ⇒ 费用随复权漂移 ⇒ 证人红。"""
    def adjusted_impl(state, bar, orders, profile, segment="main"):
        leaky = replace(bar, open=bar.open * bar.adj_factor,
                        high=bar.high * bar.adj_factor,
                        low=bar.low * bar.adj_factor,
                        close=bar.close * bar.adj_factor)
        return step(state, leaky, orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g020(adjusted_impl)


def test_g020_compute_costs_ignores_adj():
    """compute_costs 签名里 ⛔ adj_factor 参数（结构防线：想混用都没入口）。"""
    import inspect
    params = set(inspect.signature(compute_costs).parameters)
    assert "adj" not in params and "adj_factor" not in params
