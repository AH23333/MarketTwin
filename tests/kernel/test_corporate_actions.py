# tests/kernel/test_corporate_actions.py —— G021 公司行动 + 变异臂
# 判据：分红进现金（⛔ 只调 adj_factor）；拆股调数量、净值 ⛔ 跳变（work/08 §6 / docs/06 §8.1）。
# D148 随动：CN_A 画像转差别化红利税——证人 lots 台账化（217 日中间档 10%）。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import (AccountState, Bar, CorporateAction, OrderIntent, OrderType,
                    Position, Side, Tif, apply_action, step)
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def _state_with_pos(qty=1000, cost="100.00", price="100.00", lots=None):
    st = AccountState(account_id="A", season_id="S", cash=D("500000"),
                      positions=(Position("600000", qty, qty, 0, D(cost),
                                          lots=lots or ()),),
                      last_price=(("600000", D(price)),))
    return st


def witness_g021(impl):
    # 分红：每股 0.5 元 ⇒ 现金 +450（1000 股 × 0.5 × (1−10%)——D148 差别化
    # 红利税：lots 2025-06-04 买入 → 除息 2026-01-07 持股 217 日 = 中间档），
    # 持仓/价格不动（⛔ 只调因子）
    st = _state_with_pos(lots=(("2025-06-04", 1000),))
    nav0 = st.nav()
    s1 = impl(st, CorporateAction("DIVIDEND", "600000", "2026-01-07",
                                  per_share_cash=D("0.50")), P)
    assert s1.cash == st.cash + D("450.00")
    assert s1.positions[0].qty == 1000
    assert s1.nav() == nav0 + D("450.00")             # 分红进现金 ⇒ 净值同步抬升（除息在价格侧由 bar 体现）

    # 拆股 10 拆 1：qty×10、cost÷10、估值价÷10 ⇒ 净值 ⛔ 跳变
    st2 = _state_with_pos(lots=(("2025-01-01", 1000),))
    nav_before = st2.nav()
    s2 = impl(st2, CorporateAction("SPLIT", "600000", "2026-01-08",
                                   split_ratio=10), P)
    p = s2.positions[0]
    assert (p.qty, p.avail_qty, p.cost_basis) == (10000, 10000, D("10.00"))
    assert p.lots == (("2025-01-01", 10000),)         # D148：台账随拆缩放（买入日保真）
    assert s2.price_of("600000") == D("10.00")
    assert s2.nav() == nav_before                     # 净值连续


def test_g021_positive():
    witness_g021(apply_action)


def test_g021_mutation_split_price_only():
    """变异臂：拆股只调价格不调数量 ⇒ 净值 10× 缩水 ⇒ 红。"""
    def bad(state, action, profile):
        if action.type == "SPLIT":
            st = state.with_price(action.symbol_id,
                                  state.price_of(action.symbol_id) / D(action.split_ratio))
            return st                                   # ⛔ 漏了 qty/cost 调整
        return apply_action(state, action, profile)
    with pytest.raises(AssertionError):
        witness_g021(bad)


def test_g021_mutation_dividend_no_cash():
    """变异臂：分红只调因子不进现金 ⇒ 红。"""
    def bad(state, action, profile):
        return state                                    # 什么都没做
    with pytest.raises(AssertionError):
        witness_g021(bad)
