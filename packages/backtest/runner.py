# 回测 runner（D24 前视硬约束 + D25 parity + D26 报告卡字段）
# 走同一内核（I1）：⛔ 在回测里另写撮合/成本——本模块只做"喂 bar 序列 + 收集结果"。
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable, Sequence

from kernel import (AccountState, Bar, Fill, OrderIntent, Reject, StepResult,
                    step)

# 策略契约：收到"截至 t 的可见窗口"，返回将在 **下一根 bar** 成交的订单。
# ⛔ 策略没有未来视角（visible_upto 截断由 runner 强制，D24）。
StrategyFn = Callable[[AccountState, Sequence[Bar]], Sequence[OrderIntent]]


@dataclass
class BacktestResult:
    """字段语义 = 契约（tests/backtest 对拍此定义，⛔ 双处各自漂移——B012 首轮即因漂移翻车）。"""
    track: list = field(default_factory=list)               # [(ts, nav)] nav 口径=当根 close 估值
    fills: list = field(default_factory=list)               # (bar_ts, Fill)
    rejects: list = field(default_factory=list)             # (bar_ts, Reject)
    costs_total: Decimal = Decimal("0")
    costs_by_bar: list = field(default_factory=list)      # [(bar_ts, total)]（成本瀑布数据源）
    orders: list = field(default_factory=list)            # [(bar_ts, OrderIntent)] 签发序（D43：行为归因数据前提——Fill ⛔ symbol_id/side）
    universe_vintage: str = ""
    survivorship_flag: bool | None = None
    final_state: AccountState | None = None
    notes: list[str] = field(default_factory=list)


def run(strategy: StrategyFn, bars: Sequence[Bar], profile,
        state0: AccountState | None = None,
        universe_vintage: str | None = None,
        survivorship_flag: bool | None = None) -> BacktestResult:
    """逐 bar：t 收盘后问策略（只见 0..t）⇒ 订单随 t+1 根进 step（D24）。

    报告卡硬门槛（D26）：universe_vintage/survivorship_flag 缺失 ⇒ ⛔ 出正式成绩（raise）。
    """
    missing = []
    if universe_vintage is None:
        missing.append("universe_vintage")
    if survivorship_flag is None:
        missing.append("survivorship_flag")
    if missing:
        raise ValueError(f"报告卡缺必要字段 {missing} ⇒ ⛔ 拒绝出具正式成绩（D26/docs/04 §6）")

    st = state0 or AccountState(account_id="BT", season_id="BACKTEST")
    res = BacktestResult(track=[], universe_vintage=universe_vintage,
                         survivorship_flag=survivorship_flag)
    pending: tuple[OrderIntent, ...] = ()
    for t, bar in enumerate(bars):
        r = step(st, bar, pending, profile)
        st = r.new_state
        res.fills.extend((bar.ts, f) for f in r.fills)
        res.rejects.extend((bar.ts, x) for x in r.rejects)
        res.costs_total += r.costs.total
        res.costs_by_bar.append((bar.ts, r.costs.total))
        res.track.append((bar.ts, r.nav))
        if t + 1 < len(bars):
            try:
                issued = list(strategy(st, bars[:t + 1]))
            except Exception as e:
                res.notes.append(f"strategy error @bar{t+1}: {str(e)[:120]}（本步起 ⛔ 再问）")
                pending = tuple(o for o in st.pending_orders)
                continue
            res.orders.extend((bar.ts, o) for o in issued)   # D43：签发序（行为归因取 symbol/side）
            new_ids = {o.order_id for o in issued}
            pending = tuple(o for o in st.pending_orders if o.order_id not in new_ids) + tuple(issued)
    res.final_state = st
    return res
