# kernel/shorts.py —— 融券费计提 + 维保强平（D154/D158——D96 分期路线图二期
# 融券做空兑现件）。纯函数、无 I/O、无时钟、确定性（I1/I2 同款纪律）；⛔ Decimal
# 原生（D39 语义）。
# 费率/开关/保证金比例 = MarketProfile 画像字段（D154：CN 0.00025/日 + 0.80 /
# US 0.0001/日 + 0.50）——逐 symbol 画像路由由盘层注入（server._profile_for）。
# 计提时机 = 盘层 checkpoint（trade 四动作 / advance / settle——_accrue_short_fees
# 单源）；计提即扣现金（fee_paid 累计仪表）；含起不含止（开仓日 fee_last_date =
# 成交日）；as_of ≤ 游标 ⇒ 幂等不动。
# D158：维保比例 < 1.30 自动强平空头（advance 唯一 checkpoint——全平字典序；
# 费用 COVER 买边；现金透支如实——强平 ⛔ 现金约束）。
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, replace
from decimal import Decimal

from .fees import compute_costs
from .types import AccountState, MarketProfile, Side, money

ZERO = Decimal("0")


def accrue_short_fee(state: AccountState, symbol_id: str, as_of: str,
                     profile: MarketProfile) -> AccountState:
    """D154：单 symbol 融券费计提（fee = avg_entry_price × qty × 自然日数 ×
    short_borrow_daily_rate，money HALF_UP）；游标 fee_last_date = as_of；
    qty/avg 取计提时点值（checkpoint 先于成交处理——窗口内拆股/追加按计提时点
    口径，注记简化）。"""
    sh = state.short(symbol_id)
    if sh.qty <= 0 or not sh.fee_last_date:
        return state
    days = (dt.date.fromisoformat(as_of)
            - dt.date.fromisoformat(sh.fee_last_date)).days
    if days <= 0:
        return state                                    # 幂等（as_of ≤ 游标 ⛔ 回退/重复）
    fee = money(Decimal(sh.avg_entry_price) * Decimal(sh.qty) * Decimal(days)
                * profile.short_borrow_daily_rate)
    sh = replace(sh, fee_paid=sh.fee_paid + fee, fee_last_date=as_of)
    return replace(state, cash=state.cash - fee).with_short(sh)


def short_margin_used(state: AccountState, profile_for) -> Decimal:
    """D154：账户级融券保证金占用仪表（Σ entry notional × 画像 margin ratio——
    profile_for 可注入（盘层 = server._profile_for 逐 short 路由；kernel 证人 =
    lambda 恒画像）。D157：口径统一——本函数即账户级保证金 requirement 单源
    （matching SHORT 分支合并消费：Σ 存量 + 本单增量 × ratio；D154「仪表 vs
    step per-symbol 检查口径差异」注记废止）。"""
    total = ZERO
    for s in state.shorts:
        if s.qty > 0:
            total += Decimal(s.avg_entry_price) * Decimal(s.qty) \
                * profile_for(s.symbol_id).short_margin_ratio
    return money(total)


SHORT_MAINTENANCE_RATIO = Decimal("1.30")   # D158：维保比例平仓线（CN 两融 130% 经典口径教学简化）


@dataclass(frozen=True)
class ShortLiquidation:
    """D158：自动强平空头事件（强平 = 账户清算行为非市场撮合——loan 完整强平
    先例；响应 view 由盘层手构 dict（actions_applied/_shorts_view 先例）——
    ⛔ contracts 双轨（非 WIRE_MODEL 成员）。"""
    symbol_id: str
    qty: int
    price: Decimal            # 清算价（= 检查时点最近收盘——money 两位）
    costs_total: Decimal      # COVER 买边费用合计（money 两位）


def short_maintenance_ratio(state: AccountState, price_for) -> Decimal | None:
    """D158：账户维保比例 = (cash + Σ 多头 mv)/(Σ 空头 qty × 价)；空头 0 ⇒
    None 不触发（loan.margin_ratio 负债零 None 语义对称）。价 = price_for(sym)
    统一注入（盘层 = LIVE 最近收盘 ≤ as_of；kernel 证人 = dict/lambda）；
    money 两位（比较面同舍入口径）。"""
    liab = ZERO
    for s in state.shorts:
        if s.qty > 0:
            liab += Decimal(s.qty) * price_for(s.symbol_id)
    if liab <= 0:
        return None
    assets = state.cash
    for p in state.positions:
        if p.qty > 0:
            assets += Decimal(p.qty) * price_for(p.symbol_id)
    return money(assets / liab)


def liquidate_shorts(state: AccountState, price_for, profile_for) \
        -> tuple[AccountState, tuple[ShortLiquidation, ...]]:
    """D158：维保比例 < SHORT_MAINTENANCE_RATIO（恰等不触发——loan.
    check_margin_call < 0.30 边界对称）⇒ 全平空头（逐 symbol_id 字典序——
    确定性；全平 ⛔ 部分恢复 130% 复杂度——教学简化）。清算价 = price_for
    （强平 = 清算行为非市场撮合——loan 先例）；费用 = compute_costs COVER
    买边（无 bar σ_P 上下文 ⇒ 滑点双零——D149 简化注记）；⛔ 现金约束（清算
    语义——现金透支如实暴露）；多仓/挂单不动（仅空头清算面——教学简化注记）。
    返回 (new_state, events)。"""
    ratio = short_maintenance_ratio(state, price_for)
    if ratio is None or ratio >= SHORT_MAINTENANCE_RATIO:
        return state, ()
    events: list[ShortLiquidation] = []
    st = state
    for s in sorted((x for x in st.shorts if x.qty > 0),
                    key=lambda x: x.symbol_id):
        price = money(price_for(s.symbol_id))
        notional = money(price * Decimal(s.qty))
        costs = compute_costs(notional, s.qty, Side.COVER,
                              profile_for(s.symbol_id))
        st = st.without_short(s.symbol_id)
        st = replace(st, cash=st.cash - notional - costs.total)
        events.append(ShortLiquidation(symbol_id=s.symbol_id, qty=s.qty,
                                       price=price, costs_total=costs.total))
    return st, tuple(events)
