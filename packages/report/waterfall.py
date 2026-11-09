# 成本瀑布数据组装（D40；B012 costs_by_bar 消费端）。
# 七层成本从 fills 的 CostBreakdown 逐项聚合（Decimal 精确值）+ 逐 bar 序列透传。
# 口径（D40 落地）：Σby_bar == result.costs_total **逐位**成立（runner 累加即这些值）；
# 七层聚合（精确）与 total 的 quantize 残差（kernel money() ROUND_HALF_UP 累积）**显式列出** ⛔ 藏着。
# ⛔ 发明成本项 ⛔ float。
from decimal import Decimal

from backtest.runner import BacktestResult

COST_LAYERS = ("stamp_tax", "commission", "transfer_fee", "handling_fee",
               "regulatory_fee", "sec_fee", "finra_taf", "spread_cost", "impact_cost")


def cost_waterfall(result: BacktestResult) -> dict:
    agg = {k: Decimal("0") for k in COST_LAYERS}
    for _, fill in result.fills:
        for k in COST_LAYERS:
            agg[k] += Decimal(str(getattr(fill.costs, k)))
    # 逐 bar 序列对账（D40 逐位）：Σby_bar == costs_total（runner 累加即这些值）
    by_bar_sum = sum((v for _, v in result.costs_by_bar), Decimal("0"))
    if by_bar_sum != result.costs_total:
        raise ValueError(
            f"瀑布对账 ⛔：Σcosts_by_bar {by_bar_sum} ≠ costs_total {result.costs_total}（D40）")
    layers_sum = sum(agg.values(), Decimal("0"))
    residual = result.costs_total - layers_sum   # kernel money() quantize 累积残差（显式 ⛔ 藏）
    return {"layers": agg, "layers_sum": layers_sum,
            "by_bar": list(result.costs_by_bar), "total": result.costs_total,
            "rounding_residual": residual}