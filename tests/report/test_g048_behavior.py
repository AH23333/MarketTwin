# G048 证人：行为 ⛔ 重复计（D41/D43/D42；E017 阈值对照：B&O 年换手 75%、Odean 1998 Table I 聚合口径 PGR 0.148/PLR 0.098——B265/NC-08/D271 对齐）。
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
    assert m["paper_gains"] == 0 and m["paper_losses"] == 1
    assert m["pgr"] == Decimal("1.0")                     # Odean RG/(RG+PG)：1/(1+0)——场景无账面收益持仓
    assert m["plr"] == Decimal("0.5")                     # 1 亏损卖出 + 1 账面亏损持仓


def test_flags_against_e017_benchmarks():
    m = behavior_metrics(_result())
    assert m["flags"]["pgr_above_odean"] is True          # 1.0 > 0.148（Table I 聚合口径——B265/NC-08）
    assert m["flags"]["plr_above_odean"] is True          # 0.5 > 0.098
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


# ---------------- B262/NC-09（D268/G164）：同 oid 多 fill ⛔ 末笔折叠 ----------------
def test_multi_fill_order_counts_all_fills_vwap():
    """NC-09 正件：同 oid 双 fill（买 10×100+12×100 / 卖 13×100+11×100）——
    traded = Σ全 fill 4600（末笔折叠旧码 2300）⇒ turnover 28.75（旧 14.375）；
    买卖判定 = 订单 VWAP（买 11 / 卖 12）⇒ gains=1/losses=0（旧末笔折叠：均价 12
    vs 末笔 11 ⇒ losses=1——判定翻转）；pgr=1.0 > Odean Table I 0.148 flag 真。"""
    fills = [_fill("b1", "SYM1", "10", 100, ts="2026-01-05"),
             _fill("b1", "SYM1", "12", 100, ts="2026-01-05"),
             _fill("s1", "SYM1", "13", 100, stamp="0.6", ts="2026-01-06"),
             _fill("s1", "SYM1", "11", 100, stamp="0.6", ts="2026-01-06")]
    orders = [_order("b1", "SYM1", Side.BUY, "2026-01-05"),
              _order("s1", "SYM1", Side.SELL, "2026-01-06")]
    st = AccountState(account_id="A", season_id="S", cash=Decimal("10000"),
                      positions=(), last_price=())
    track = [(f"2026-01-0{d}", Decimal("10000")) for d in range(1, 5)]
    m = behavior_metrics(BacktestResult(fills=fills, orders=orders, track=track,
                                        final_state=st, universe_vintage="v",
                                        survivorship_flag=False))
    assert m["realized_gains"] == 1 and m["realized_losses"] == 0   # VWAP 判定翻转
    assert m["pgr"] == Decimal("1.0")
    assert m["turnover_annual"] == Decimal("28.75")                 # 4600 全计
    assert m["flags"]["pgr_above_odean"] is True


def test_multi_fill_cross_bar_neutral_vwap_boundary():
    """NC-09 跨 bar 续成交：买 b1 双 fill（01-05 10×50 + 01-06 12×50——限价
    部分成交跨 bar）+ 卖单 fill 01-07 11×100——traded = 2200（旧末笔折叠 1700）
    ⇒ turnover 11.0（旧 8.5）；买 VWAP 11 = 卖价 11 ⇒ 中性边界（⛔ gain ⛔ loss
    ——n_realized=0 ⇒ 零分母 pgr/plr None 诚实）。"""
    fills = [_fill("b1", "SYM1", "10", 50, ts="2026-01-05"),
             _fill("b1", "SYM1", "12", 50, ts="2026-01-06"),
             _fill("s1", "SYM1", "11", 100, stamp="0.6", ts="2026-01-07")]
    orders = [_order("b1", "SYM1", Side.BUY, "2026-01-05"),
              _order("s1", "SYM1", Side.SELL, "2026-01-07")]
    st = AccountState(account_id="A", season_id="S", cash=Decimal("10000"),
                      positions=(), last_price=())
    track = [(f"2026-01-0{d}", Decimal("10000")) for d in range(1, 6)]
    m = behavior_metrics(BacktestResult(fills=fills, orders=orders, track=track,
                                        final_state=st, universe_vintage="v",
                                        survivorship_flag=False))
    assert m["turnover_annual"] == Decimal("11.0")                  # 2200 全计
    assert m["realized_gains"] == 0 and m["realized_losses"] == 0
    assert m["pgr"] is None and m["plr"] is None                    # 中性边界诚实