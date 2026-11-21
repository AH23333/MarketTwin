# 公司行动通道（D23：独立纯函数，⛔ 塞进 step 的 bar 隐式通道）
# 判据：work/05 G021（分红进现金、拆股调数量、净值 ⛔ 跳变）+ G052（A股差别化
# 红利税三档——D148）。
from __future__ import annotations

import datetime as dt
from dataclasses import replace
from decimal import Decimal

from .types import AccountState, CorporateAction, MarketProfile, money

ZERO = Decimal("0")
# D148 三档税率（天数制简化——真实规则按自然月/年且转让日归集，赛季 8 周窗口
# 下 >365 日档赛季内不可达，档位保留完整）。
_TIER_SHORT = Decimal("0.20")    # 持股 ≤30 日：20%
_TIER_MID = Decimal("0.10")      # 31–365 日：10%（亦 = 旧账户回退档——买入日不可考）
_TIER_LONG = ZERO                # >365 日：免税


def _tier_rate(hold_days: int) -> Decimal:
    if hold_days <= 30:
        return _TIER_SHORT
    if hold_days <= 365:
        return _TIER_MID
    return _TIER_LONG


def apply_action(state: AccountState, action: CorporateAction,
                 profile: MarketProfile) -> AccountState:
    st = state
    pos = st.pos(action.symbol_id)
    short = st.short(action.symbol_id)               # D154：空头双面
    if pos.qty == 0 and short.qty == 0:
        return st

    if action.type == "DIVIDEND":
        # B236/DS-03（D242）：值域未知行动 = 信息面（ST_HAT 同族）——per_share_cash
        # None ⇒ no-op 现金零变动 ⛔ Decimal(None) TypeError（原崩溃路径 500——
        # AP-03 兜底收口后本体修复）。
        if action.per_share_cash is None:
            return st
        if pos.qty > 0:
            gross = money(Decimal(pos.qty) * Decimal(action.per_share_cash))
            if profile.dividend_tax_tiered:
                # D148：A股差别化红利税——逐 lot 按持股期限定档（除息日 − 买入日），
                # 逐 lot 计税四舍五入再加总；台账空（旧持久化账户）⇒ 回退中间档 10%
                # （买入日不可考 ⇒ 不优待不顶格）。
                ex_day = dt.date.fromisoformat(action.ts)
                if pos.lots:
                    tax = ZERO
                    for buy_day, lot_qty in pos.lots:
                        hold = (ex_day - dt.date.fromisoformat(buy_day)).days
                        tax += money(Decimal(lot_qty) * Decimal(action.per_share_cash)
                                     * _tier_rate(hold))
                else:
                    tax = money(gross * _TIER_MID)
            else:
                tax = money(gross * profile.dividend_withholding)   # 开关默认 OFF ⇒ 0（D23）
            st = replace(st, cash=st.cash + gross - tax)            # 现金进账户（⛔ 只调 adj_factor）
        if short.qty > 0:
            # D154：空头分红补偿出借人 = per_share_cash × qty（税前全额——
            # ⛔ tiered/NRA——空头非分红所得；出借人 entitlement 全额让渡）。
            comp = money(Decimal(short.qty) * Decimal(action.per_share_cash))
            st = replace(st, cash=st.cash - comp)

    elif action.type == "SPLIT":
        # B236/DS-03（D242）：baostock SPLIT 落库 split_ratio=None（比例语义 M2
        # 精化前「先记事件」）⇒ 信息面 no-op：持仓/净值零变动 ⛔ Decimal(None)
        # TypeError（真拆股 ratio 在场照常应用——G138 ③ 误杀臂）。
        if action.split_ratio is None:
            return st
        r = Decimal(action.split_ratio)
        # int 截断：股数为整数面（D148——送转零碎股舍去简化注记）；⛔ 裸乘 ——
        # int × Decimal = Decimal 会污染序列化（死线期从未到账故未暴露——接线后实锤）。
        if pos.qty > 0:
            st = st.with_pos(replace(pos,
                                     qty=int(pos.qty * action.split_ratio),
                                     avail_qty=int(pos.avail_qty * action.split_ratio),
                                     bought_today=int(pos.bought_today * action.split_ratio),
                                     cost_basis=money(pos.cost_basis / r),
                                     lots=tuple((d, int(q * action.split_ratio))
                                                for d, q in pos.lots)))  # D148：台账随拆缩放（日期保真）
        if short.qty > 0:
            # D154：空头拆股 qty ×ratio + avg_entry_price ÷ratio（entry notional
            # 近似守恒——int 截断同多仓注记）。
            st = st.with_short(replace(short,
                                       qty=int(short.qty * action.split_ratio),
                                       avg_entry_price=money(short.avg_entry_price / r)))
        lp = st.price_of(action.symbol_id)
        if lp is not None:                                  # 估值同步 ⇒ 净值 ⛔ 跳变
            st = st.with_price(action.symbol_id, money(lp / r))
    elif action.type in ("ST_HAT_ON", "ST_HAT_OFF"):
        # D160：戴帽/摘帽信息性事件——账户面零变动（真实机制不涉资金/股本——
        # per_share_cash/split_ratio 恒 NULL——entitlement 语义 = 信息面；
        # 可见性 = server actions_applied：玩家持有期跨转换日 ⇒ 事件流可见）。
        return st
    else:
        raise ValueError(f"unknown corporate action type: {action.type}")
    return st


# D160：戴帽/摘帽转换事件派生（corporate_actions 新 type——st_status → 事件）。
def derive_hat_events(trading_days, st_days):
    """D160：ST 戴帽/摘帽转换事件派生（st_status 正行 × 交易日轴 → 事件列）。
    trading_days = 该 symbol 交易日轴（升序——LIVE bars ts 序：实际可交易轴，
    停牌日不在轴 ⇒ 停牌跨转换不产事件）；st_days = ST 正行日集（缺日 ⇒ 非 ST
    ——D155 正行语义复用）。逐相邻轴日对 (d_prev, d)：非 ST→ST ⇒ ST_HAT_ON @d
    （戴帽）；ST→非 ST ⇒ ST_HAT_OFF @d（摘帽）。轴首无前态不产事件（左删失——
    ⛔ 追溯 D147 同族语义——窗前已戴帽符号不补发）；轴尾仍 ST ⇒ 无 OFF（右删失）。
    返回升序 [(ts, type)]（ts/type 两元——upsert_actions 行面由调用方补齐）。"""
    st_set = set(st_days)
    out = []
    for d_prev, d in zip(trading_days, trading_days[1:]):
        was, cur = d_prev in st_set, d in st_set
        if not was and cur:
            out.append((d, "ST_HAT_ON"))
        elif was and not cur:
            out.append((d, "ST_HAT_OFF"))
    return out
