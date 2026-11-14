# kernel/shorts.py —— 融券费计提（D154——D96 分期路线图二期融券做空兑现件）。
# 纯函数、无 I/O、无时钟、确定性（I1/I2 同款纪律）；⛔ Decimal 原生（D39 语义）。
# 费率/开关/保证金比例 = MarketProfile 画像字段（D154：CN 0.00025/日 + 0.80 /
# US 0.0001/日 + 0.50）——逐 symbol 画像路由由盘层注入（server._profile_for）。
# 计提时机 = 盘层 checkpoint（trade 四动作 / advance / settle——_accrue_short_fees
# 单源）；计提即扣现金（fee_paid 累计仪表）；含起不含止（开仓日 fee_last_date =
# 成交日）；as_of ≤ 游标 ⇒ 幂等不动。
from __future__ import annotations

import datetime as dt
from dataclasses import replace
from decimal import Decimal

from .types import AccountState, MarketProfile, money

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
