# packages/kernel —— 撮合与费用内核（I1/I2）
# 纯函数、无 I/O、无时钟、确定性；依赖上限 = 标准库（本包实际 ⛔ 用 numpy/float 算钱，D20）。
# 规范主人 = work/01 §3/§4/§6；理由与证人判据 = docs/06 §8；测试策略 = work/08。
from .types import (
    Bar, OrderIntent, Fill, Reject, CostBreakdown, Position, ShortPosition,
    AccountState, StepResult, CorporateAction, MarketProfile, FeeTable,
    Side, OrderType, Tif, RejectReason, money,
)
from .fees import compute_costs, compute_slippage
from .matching import step, expire_day_orders, parkinson_sigma, seal_quota
from .actions import apply_action
from .shorts import (SHORT_MAINTENANCE_RATIO, ShortLiquidation,
                     accrue_short_fee, liquidate_shorts, short_margin_used,
                     short_maintenance_ratio)

__all__ = [
    "Bar", "OrderIntent", "Fill", "Reject", "CostBreakdown", "Position",
    "ShortPosition", "AccountState", "StepResult", "CorporateAction",
    "MarketProfile", "FeeTable",
    "Side", "OrderType", "Tif", "RejectReason", "money",
    "compute_costs", "compute_slippage", "step", "expire_day_orders",
    "parkinson_sigma", "seal_quota", "apply_action",
    "accrue_short_fee", "short_margin_used",
    "SHORT_MAINTENANCE_RATIO", "ShortLiquidation",
    "short_maintenance_ratio", "liquidate_shorts",
]
