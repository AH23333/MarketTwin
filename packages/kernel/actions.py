# 公司行动通道（D23：独立纯函数，⛔ 塞进 step 的 bar 隐式通道）
# 判据：work/05 G021（分红进现金、拆股调数量、净值 ⛔ 跳变）。
from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from .types import AccountState, CorporateAction, MarketProfile, money

ZERO = Decimal("0")


def apply_action(state: AccountState, action: CorporateAction,
                 profile: MarketProfile) -> AccountState:
    st = state
    pos = st.pos(action.symbol_id)
    if pos.qty == 0:
        return st

    if action.type == "DIVIDEND":
        gross = money(Decimal(pos.qty) * Decimal(action.per_share_cash))
        tax = money(gross * profile.dividend_withholding)   # 开关默认 OFF ⇒ 0（D23）
        st = replace(st, cash=st.cash + gross - tax)        # 现金进账户（⛔ 只调 adj_factor）

    elif action.type == "SPLIT":
        r = Decimal(action.split_ratio)
        new_pos = replace(pos,
                          qty=pos.qty * action.split_ratio,
                          avail_qty=pos.avail_qty * action.split_ratio,
                          bought_today=pos.bought_today * action.split_ratio,
                          cost_basis=money(pos.cost_basis / r))
        st = st.with_pos(new_pos)
        lp = st.price_of(action.symbol_id)
        if lp is not None:                                  # 估值同步 ⇒ 净值 ⛔ 跳变
            st = st.with_price(action.symbol_id, money(lp / r))
    else:
        raise ValueError(f"unknown corporate action type: {action.type}")
    return st
