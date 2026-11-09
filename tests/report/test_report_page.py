# 报告页组装证人（D42/D43）：三键独立数据源 + 两段分解条直连 G034 + experiment_N 门槛。
# 数据前提（D43）：result.orders（OrderIntent 签发序）。变异臂：交叉计入实现 ⇒ raise。
from decimal import Decimal

import pytest

from backtest.runner import BacktestResult
from kernel.types import (AccountState, CostBreakdown, Fill, OrderIntent,
                          OrderType, Side)
from report.gap import gap_decomposition
from report.page import assert_no_cross, build_report_page


def _fill(oid, sym, price, qty, stamp="0", ts="2026-01-05"):
    costs = CostBreakdown(stamp_tax=Decimal(stamp))
    f = Fill(order_id=oid, ts=ts, qty=qty, price=Decimal(price),
             fill_ratio=Decimal("1"), costs=costs)
    return (ts, f)


def _order(oid, sym, side, ts):
    return (ts, OrderIntent(order_id=oid, symbol_id=sym, side=side,
                            type=OrderType.MARKET, qty=100))


def _result():
    fills = [_fill("b1", "SYM1", "10", 100, ts="2026-01-05"),
             _fill("s1", "SYM1", "12", 100, stamp="0.6", ts="2026-01-06")]
    orders = [_order("b1", "SYM1", Side.BUY, "2026-01-05"),
              _order("s1", "SYM1", Side.SELL, "2026-01-06")]
    st = AccountState(account_id="A", season_id="S", cash=Decimal("10000"),
                      last_price=(("SYM1", Decimal("12")),))
    track = [(f"2026-01-0{d}", Decimal("10000")) for d in range(1, 5)]
    return BacktestResult(fills=fills, orders=orders,
                          costs_by_bar=[("2026-01-05", Decimal("0")),
                                        ("2026-01-06", Decimal("25.60"))],
                          costs_total=Decimal("25.60"), track=track, final_state=st,
                          universe_vintage="v", survivorship_flag=False)


def test_report_page_three_keys_built():
    page = build_report_page(_result(), alpha_syn=Decimal("0.2"),
                             alpha_blind=Decimal("0.1"), alpha_live=Decimal("-0.1"),
                             experiment_N=3)
    assert set(page) == {"waterfall", "behavior", "gap", "experiment_N"}
    assert page["experiment_N"] == 3
    # 瀑布键：成本数字
    assert page["waterfall"]["total"] == Decimal("25.60")
    # 行为键：指标 + 对照 flag（⛔ 成本字段——由 assert_no_cross 钉）
    assert "pgr" in page["behavior"] and "flags" in page["behavior"]
    # 分解条键：直连 G034 恒等式产出
    direct = gap_decomposition(Decimal("0.2"), Decimal("0.1"), Decimal("-0.1"))
    assert page["gap"] == direct
    assert page["gap"]["total"] == Decimal("0.3")
    assert page["gap"]["total"] == page["gap"]["seg1"] + page["gap"]["seg2"]


def test_mutation_arm_cross_implementation_raise():
    # 交叉计入实现：组装后 behavior 被塞入成本字段 ⇒ 分账检查器 raise（G048）
    page = build_report_page(_result(), alpha_syn=Decimal("0.2"),
                             alpha_blind=Decimal("0.1"), alpha_live=Decimal("-0.1"),
                             experiment_N=1)
    page["behavior"]["cost_total"] = page["waterfall"]["total"]     # ⛔ 双计
    with pytest.raises(ValueError):
        assert_no_cross(page)


def test_mutation_arm_unledgered_page_raise():
    with pytest.raises(ValueError):
        build_report_page(_result(), alpha_syn=Decimal("0.2"),
                          alpha_blind=Decimal("0.1"), alpha_live=Decimal("-0.1"),
                          experiment_N=0)