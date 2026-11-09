# 成本瀑布证人（D40；B012 costs_by_bar 消费端）。
# 正件：七层聚合逐位 + Σby_bar == costs_total 逐位 + quantize 残差显式。
# 变异臂：篡改 costs_total（Σby_bar 失配）⇒ raise（D40 逐位对账咬住）。
from decimal import Decimal

import pytest

from backtest.runner import BacktestResult
from report.waterfall import cost_waterfall
from kernel.types import CostBreakdown, Fill


def _fill(price="10", qty=100, stamp="0.5", commission="25", oid="o1"):
    costs = CostBreakdown(stamp_tax=Decimal(stamp), commission=Decimal(commission))
    f = Fill(order_id=oid, ts="2026-01-05", qty=qty, price=Decimal(price),
             fill_ratio=Decimal("1"), costs=costs)
    return ("2026-01-05", f)


def _result(costs_total, by_bar, fills):
    return BacktestResult(fills=fills, costs_by_bar=by_bar, costs_total=costs_total,
                          universe_vintage="v", survivorship_flag=False)


def test_waterfall_layers_aggregate_and_pass():
    fills = [_fill()]
    total = Decimal("25.50")            # money(stamp 0.5 + commission 25)
    r = _result(total, [("2026-01-05", total)], fills)
    wf = cost_waterfall(r)
    assert wf["layers"]["stamp_tax"] == Decimal("0.5")
    assert wf["layers"]["commission"] == Decimal("25")
    assert all(wf["layers"][k] == 0 for k in wf["layers"]
               if k not in ("stamp_tax", "commission"))
    assert sum((v for _, v in wf["by_bar"][-1:]), Decimal("0")) == wf["total"]  # 逐位对账
    assert wf["rounding_residual"] == 0                     # 单笔无 quantize 残差


def test_waterfall_by_bar_sum_identity():
    fills = [_fill(oid="o1"), ("2026-01-06", Fill(
        order_id="o2", ts="2026-01-06", qty=100, price=Decimal("12"),
        fill_ratio=Decimal("1"), costs=CostBreakdown(stamp_tax=Decimal("0.6"),
                                                     commission=Decimal("25"))))]
    b1 = Decimal("25.50")
    b2 = Decimal("25.60")   # money(0.6+25)
    total = b1 + b2
    r = _result(total, [("2026-01-05", b1), ("2026-01-06", b2)], fills)
    wf = cost_waterfall(r)
    assert sum((v for _, v in wf["by_bar"]), Decimal("0")) == wf["total"]
    assert wf["layers"]["stamp_tax"] == Decimal("1.1")


def test_mutation_arm_total_mismatch_raise():
    fills = [_fill()]
    with pytest.raises(ValueError):
        cost_waterfall(_result(Decimal("26.00"), [("2026-01-05", Decimal("25.50"))],
                               fills))                # Σby_bar 25.50 ≠ total 26.00


def test_mutation_arm_by_bar_missing_raise():
    fills = [_fill(), _fill(oid="o2")]
    with pytest.raises(ValueError):
        cost_waterfall(_result(Decimal("51.00"), [("2026-01-05", Decimal("25.50"))],
                               fills))                # 两笔 fill 只报一段 by_bar