# G048 证人：行为 ⛔ 重复计（D41/D43/D42；E017 阈值对照：B&O 年换手 75%、Odean PGR 0.57/PLR 0.36）。
# 数据前提（D43）：result.orders（OrderIntent 签发序——Fill ⛔ symbol_id/side）与 fills 按 order_id 关联。
# 正件：PGR/PLR/turnover 从场景（盈利/亏损卖出 + 账面亏损持仓）精确计算；对照 flag bool。
# 变异臂：交叉计入实现（behavior 塞成本字段 / waterfall 塞行为字段）⇒ assert_no_cross raise。
from decimal import Decimal

import pytest

from backtest.runner import BacktestResult
from kernel.types import (AccountState, CostBreakdown, Fill, OrderIntent,
                          OrderType, Position, Side)
from report.behavior import behavior_metrics
from report.page import assert_no_cross


def _fill(oid, sym, price, qty, stamp="0", ts="2026-01-05"):
    costs = CostBreakdown(stamp_tax=Decimal(stamp))
    f = Fill(order_id=oid, ts=ts, qty=qty, price=Decimal(price),
             fill_ratio=Decimal("1"), costs=costs)
    return (ts, f)


def _order(oid, sym, side, ts):
    return (ts, OrderIntent(order_id=oid, symbol_id=sym, side=side,
                            type=OrderType.MARKET, qty=100))


def _result():
    # 场景：SYM1 买10卖12（盈利卖出）；SYM2 买20卖18（亏损卖出）；SYM3 持仓账面亏损（20→15）
    fills = [_fill("b1", "SYM1", "10", 100, stamp="0", ts="2026-01-05"),
             _fill("b2", "SYM2", "20", 100, stamp="0", ts="2026-01-05"),
             _fill("s1", "SYM1", "12", 100, stamp="0.6", ts="2026-01-06"),
             _fill("s2", "SYM2", "18", 100, stamp="0.6", ts="2026-01-06")]
    orders = [_order("b1", "SYM1", Side.BUY, "2026-01-05"),
              _order("b2", "SYM2", Side.BUY, "2026-01-05"),
              _order("s1", "SYM1", Side.SELL, "2026-01-06"),
              _order("s2", "SYM2", Side.SELL, "2026-01-06")]
    st = AccountState(account_id="A", season_id="S", cash=Decimal("10000"),
                      positions=(Position(symbol_id="SYM3", qty=100,
                                          cost_basis=Decimal("20")),),
                      last_price=(("SYM3", Decimal("15")),))
    track = [(f"2026-01-0{d}", Decimal("10000")) for d in range(1, 5)]
    return BacktestResult(fills=fills, orders=orders, track=track, final_state=st,
                          universe_vintage="v", survivorship_flag=False)


def test_pgr_plr_precise():
    m = behavior_metrics(_result())
    assert m["realized_gains"] == 1 and m["realized_losses"] == 1
    assert m["pgr"] == Decimal("0.5")
    assert m["plr"] == Decimal("0.5")                     # 1 亏损卖出 + 1 账面亏损持仓


def test_flags_against_e017_benchmarks():
    m = behavior_metrics(_result())
    assert m["flags"]["pgr_above_odean"] is False         # 0.5 < 0.57
    assert m["flags"]["plr_above_odean"] is True          # 0.5 > 0.36
    assert isinstance(m["flags"]["over_bno_turnover"], bool)


def test_mutation_arm_cross_cost_into_behavior_raise():
    page = {"behavior": {"turnover_annual": Decimal("1"), "pgr": Decimal("0.5"),
                         "cost_total": Decimal("25.50")},   # ⛔ 成本字段混入行为键
            "waterfall": {"layers": {}, "total": Decimal("25.50")}}
    with pytest.raises(ValueError):
        assert_no_cross(page)


def test_mutation_arm_cross_behavior_into_waterfall_raise():
    page = {"behavior": {"turnover_annual": Decimal("1"), "pgr": Decimal("0.5")},
            "waterfall": {"layers": {}, "total": Decimal("25.50"),
                          "turnover_annual": Decimal("1")}}   # ⛔ 行为字段混入成本键
    with pytest.raises(ValueError):
        assert_no_cross(page)


def test_separated_keys_pass():
    page = {"behavior": {"turnover_annual": Decimal("1"), "pgr": Decimal("0.5"),
                         "flags": {"over_bno_turnover": True}},
            "waterfall": {"layers": {}, "total": Decimal("25.50")}}
    assert_no_cross(page)                                  # ⛔ raise 才算分账干净