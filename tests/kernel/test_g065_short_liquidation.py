# tests/kernel/test_g065_short_liquidation.py —— G065 自动强平空头内核（D158）
# 判据：维保比例 = (cash + Σ 多头 mv)/(Σ 空头 qty × 价)（空头 0 ⇒ None——
# loan.margin_ratio 负债零语义对称）；触发 ⇔ ratio < 1.30（恰等不触发——
# loan.check_margin_call < 0.30 边界对称）；全平字典序确定性；清算价 =
# price_for（mark-to-market 现价 ⛔ 均价）；费用 = compute_costs COVER 买边
# （印花买边免）；现金透支如实（强平 ⛔ 现金约束）。
# 变异候选：触发改 > 恰等 ⇒ 边界臂红；字典序改插入序 ⇒ 多 symbol 序红；
# 现金约束误加 ⇒ 透支臂红（强平 ⛔ 拒绝）；均价代现价 ⇒ mark-to-market 臂红。
from decimal import Decimal as D

from kernel import (SHORT_MAINTENANCE_RATIO, AccountState, Position,
                    ShortLiquidation, ShortPosition, liquidate_shorts,
                    short_maintenance_ratio)
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()
PU = us_eq_profile()


def state(cash="1000000", shorts=(), positions=()):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D(cash),
                        shorts=tuple(shorts), positions=tuple(positions))


def sh(sym="600000", qty=100, avg="10.00", fl="2026-01-06"):
    return ShortPosition(symbol_id=sym, qty=qty, avg_entry_price=D(avg),
                         fee_paid=D("0"), fee_last_date=fl)


def test_g065_ratio_none_without_shorts():
    """空头 0 ⇒ ratio None（loan.margin_ratio 负债零 None 对称）+ 不触发。"""
    st = state()
    assert short_maintenance_ratio(st, lambda s: D("10")) is None
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert st2 is st and ev == ()


def test_g065_healthy_ratio_no_trigger():
    """健康不触发：cash 2000/空头 1000 ⇒ ratio 2.00 ≥ 1.30 ⇒ 状态原样。"""
    st = state(cash="2000", shorts=(sh(),))
    assert str(short_maintenance_ratio(st, lambda s: D("10"))) == "2.00"
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert st2 is st and ev == ()


def test_g065_boundary_exact_threshold_no_trigger():
    """恰 1.30 边界：不触发（< 严格——loan.check_margin_call < 0.30 对称）。"""
    st = state(cash="1300", shorts=(sh(),))
    assert SHORT_MAINTENANCE_RATIO == D("1.30")       # 冻结锚现读钉住
    assert str(short_maintenance_ratio(st, lambda s: D("10"))) == "1.30"
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert st2 is st and ev == ()


def test_g065_trigger_full_liquidation_golden():
    """触发全平 golden：cash 0/空头 100@10 ⇒ ratio 0.00 < 1.30 ⇒ 全平
    @10.00 COVER 买边费 5.01（佣 5.00 下限 + 过户 0.01——印花买边免）⇒
    cash −1005.01（透支如实）；事件 (600000, 100, 10.00, 5.01)。"""
    st = state(cash="0", shorts=(sh(),))
    assert str(short_maintenance_ratio(st, lambda s: D("10"))) == "0.00"
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert ev == (ShortLiquidation(symbol_id="600000", qty=100,
                                   price=D("10.00"), costs_total=D("5.01")),)
    assert st2.shorts == ()
    assert str(st2.cash) == "-1005.01"


def test_g065_long_mv_counts_in_assets():
    """多头 mv 计入资产（对冲面）：cash 350 + 多头 1000 vs 空头 1000 ⇒
    1.35 ≥ 1.30 不触发。"""
    st = state(cash="350", shorts=(sh(sym="600000"),),
               positions=(Position(symbol_id="600300", qty=100,
                                   avail_qty=100, cost_basis=D("10.00")),))
    assert str(short_maintenance_ratio(st, lambda s: D("10"))) == "1.35"
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert st2 is st and ev == ()


def test_g065_mark_to_market_price_trigger():
    """mark-to-market：空头 100@10（均价）现价 25 ⇒ 负债 2500 ⇒ ratio
    money(2600/2500) = 1.04 触发；清算价 = 现价 25.00（⛔ 均价）；费用
    5.03（佣 5.00 下限 + 过户 0.03）⇒ cash 94.97。"""
    st = state(cash="2600", shorts=(sh(avg="10.00"),))
    st2, ev = liquidate_shorts(st, lambda s: D("25"), lambda s: P)
    assert ev == (ShortLiquidation(symbol_id="600000", qty=100,
                                   price=D("25.00"), costs_total=D("5.03")),)
    assert st2.shorts == ()
    assert str(st2.cash) == "94.97"


def test_g065_multi_symbol_deterministic_order():
    """字典序确定性：插入序 (600400, 600300) ⇒ 事件序 [600300, 600400]；
    费用分锚 5.01/5.02（佣下限 5.00 + 过户 0.01/0.02）⇒ cash −3010.03。"""
    st = state(cash="0", shorts=(sh(sym="600400", qty=200),
                                  sh(sym="600300", qty=100)))
    st2, ev = liquidate_shorts(st, lambda s: D("10"), lambda s: P)
    assert [e.symbol_id for e in ev] == ["600300", "600400"]
    assert [(e.qty, str(e.price), str(e.costs_total)) for e in ev] \
        == [(100, "10.00", "5.01"), (200, "10.00", "5.02")]
    assert st2.shorts == ()
    assert str(st2.cash) == "-3010.03"


def test_g065_us_cover_costs_zero():
    """US 画像 COVER 买边费用零（佣金 0/SEC 买边 0/TAF 卖边单边）：
    7@200 ⇒ costs 0.00 ⇒ cash −1400.00（画像路由实证）。"""
    st = state(cash="0", shorts=(sh(sym="US.LQ", qty=7, avg="200.00"),))
    st2, ev = liquidate_shorts(st, lambda s: D("200"), lambda s: PU)
    assert ev == (ShortLiquidation(symbol_id="US.LQ", qty=7,
                                   price=D("200.00"), costs_total=D("0.00")),)
    assert st2.shorts == ()
    assert str(st2.cash) == "-1400.00"
