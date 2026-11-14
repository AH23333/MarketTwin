# tests/kernel/test_g059_short_semantics.py —— G059 融券做空内核语义（D154）
# 判据：独立 ShortPosition 台账（⛔ 负 qty 污染多仓）；SHORT/COVER 四边撮合
# （执行序/整手/star 200/尾差还清例外）；保证金 per-symbol 检查（0.80/0.50）；
# 融券费计提（含起不含止/幂等/计提即扣）；企业行动空头面（分红补偿出借人
# 税前全额/拆股 qty×ratio + avg÷ratio）；nav 空头扣减。
# 变异候选：负 qty 台账 ⇒ FIFO/T1/税档污染红；SHORT 混入 SELL 卖出多仓
# ⇒ INSUFFICIENT_POSITION 误拒红；计提重置游标 ⇒ 重复计提红（0.50 锚钉）。
from decimal import Decimal as D

from kernel import (AccountState, Bar, CorporateAction, OrderIntent, OrderType,
                    Position, RejectReason, ShortPosition, Side, Tif, step,
                    accrue_short_fee)
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()
PU = us_eq_profile()


def bar(ts="2026-01-06", o="10.00", vol=10_000, sym="600000"):
    return Bar(symbol_id=sym, ts=ts, open=D(o), high=D(o), low=D(o),
               close=D(o), volume=vol, halted=False)   # flat ⇒ σ_P=0 ⇒ 滑点零


def short(oid="S1", qty=100, sym="600000", ts="2026-01-06"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=Side.SHORT,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


def cover(oid="C1", qty=100, sym="600000"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=Side.COVER,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


def state(cash="1000000", shorts=(), positions=()):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D(cash),
                        shorts=tuple(shorts), positions=tuple(positions))


def sh(sym="600000", qty=100, avg="10.00", fee="0", fl="2026-01-05"):
    return ShortPosition(symbol_id=sym, qty=qty, avg_entry_price=D(avg),
                         fee_paid=D(fee), fee_last_date=fl)


def test_g059_short_opens_ledger_cash_anchor():
    """开仓台账锚：flat 10.00 bar SHORT 100 ⇒ 卖边费用 5.51（佣金 5.00 下限
    + 印花 0.50 + 过户 0.01）⇒ cash +994.49；空头台账 fee_last_date = 成交日；
    nav = cash − 空头 mv（999,994.49）。"""
    r = step(state(), bar(), (short(),), P)
    assert r.rejects == ()
    f = r.fills[0]
    assert (f.qty, str(f.price), str(f.costs.total)) == (100, "10.00", "5.51")
    assert str(r.new_state.cash) == "1000994.49"
    assert str(r.nav) == "999994.49"
    assert r.new_state.shorts == (ShortPosition(
        symbol_id="600000", qty=100, avg_entry_price=D("10.00"),
        fee_paid=D("0"), fee_last_date="2026-01-06"),)
    assert r.new_state.positions == ()      # ⛔ 污染多仓


def test_g059_short_lot_size_rejects():
    """整手同买入：主板 150 股 LOT_SIZE；科创板（star）<200 LOT_SIZE。"""
    r = step(state(), bar(), (short(qty=150),), P)
    assert r.rejects[0].reason == RejectReason.LOT_SIZE
    assert r.fills == ()
    r2 = step(state(), bar(sym="688100"), (short(qty=100, sym="688100"),), P,
              segment="star")
    assert r2.rejects[0].reason == RejectReason.LOT_SIZE


def test_g059_shorting_disabled_reject():
    """画像闸门：shorting_enabled=False ⇒ SHORTING_DISABLED（COVER 不受限——
    已有空头仍可平）。"""
    p = cn_a_profile(shorting_enabled=False)
    r = step(state(), bar(), (short(),), p)
    assert r.rejects[0].reason == RejectReason.SHORTING_DISABLED
    r2 = step(state(shorts=(sh(),)), bar(), (cover(),), p)
    assert r2.rejects == ()                 # 平仓闸门 ⛔ disabled 误伤


def test_g059_short_margin_reject():
    """保证金 per-symbol 合并口径：存量 entry 10,000 + 本单 1,000 ⇒ req 8,800
    > cash_after 1,094.49 ⇒ INSUFFICIENT_MARGIN（全拒——部分成交缩减 ⛔）。"""
    st = state(cash="100", shorts=(sh(qty=1000),))
    r = step(st, bar(), (short(),), P)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_MARGIN
    assert r.fills == ()
    assert r.new_state.shorts[0].qty == 1000        # 状态不动
    assert str(r.new_state.cash) == "100"


def test_g059_short_merge_avg_price():
    """追加开仓合并均价：(10×100 + 12×100)/200 = 11.00；计提游标 ⛔ 重置
    （fee_last_date 保留 01-05——已计提区间 ⛔ 重复计提）。"""
    st = state(shorts=(sh(qty=100, avg="10.00", fl="2026-01-05"),))
    r = step(st, bar(o="12.00"), (short(),), P)
    assert r.rejects == ()
    s = r.new_state.shorts[0]
    assert (s.qty, str(s.avg_entry_price)) == (200, "11.00")
    assert s.fee_last_date == "2026-01-05"
    assert str(r.new_state.cash) == "1001194.39"    # +1200 − 5.61（@12 卖边）


def test_g059_cover_partial_and_clear():
    """买券还券：部分（整手）qty 递减、均价不变（entry 锚定）；清仓移除台账。"""
    st = state(shorts=(sh(qty=200, fl="2026-01-05"),))
    r = step(st, bar(), (cover(qty=100),), P)
    assert r.rejects == ()
    assert r.new_state.shorts[0].qty == 100
    assert str(r.new_state.shorts[0].avg_entry_price) == "10.00"
    assert str(r.new_state.cash) == "998994.99"      # −1000 − 5.01（买边无印花）
    r2 = step(r.new_state, bar(ts="2026-01-07"), (cover(qty=100),), P)
    assert r2.rejects == ()
    assert r2.new_state.shorts == ()                 # 清仓移除
    assert str(r2.new_state.cash) == "997989.98"


def test_g059_cover_insufficient_short():
    """还券超空头持仓 ⇒ INSUFFICIENT_SHORT（无空头亦同——qty 0 < order qty）。"""
    r = step(state(), bar(), (cover(),), P)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_SHORT
    r2 = step(state(shorts=(sh(qty=100, fl="2026-01-05"),)), bar(),
              (cover(qty=150),), P)
    assert r2.rejects[0].reason == RejectReason.INSUFFICIENT_SHORT


def test_g059_cover_odd_lot_close_all_allowed():
    """尾差还清例外：37 股空头 COVER 37 放行（还清口径 ⛔ 死锁）；零股部分
    还券（20 ≠ 37）⇒ LOT_SIZE。"""
    st = state(shorts=(sh(qty=37, fl="2026-01-05"),))
    r = step(st, bar(), (cover(qty=37),), P)
    assert r.rejects == ()
    assert r.fills[0].qty == 37
    assert r.new_state.shorts == ()
    r2 = step(state(shorts=(sh(qty=37, fl="2026-01-05"),)), bar(),
              (cover(qty=20),), P)
    assert r2.rejects[0].reason == RejectReason.LOT_SIZE


def test_g059_short_sell_side_fee_us_anchor():
    """US short 卖边费用锚：SEC §31 卖出单边 2000×20.60/1e6 = 0.04
    （TAF 10×0.000195=0.00195 < 分位 ⇒ 0.00）。"""
    r = step(state(), bar(o="200.00", vol=100_000, sym="US.FEE"),
             (short(qty=10, sym="US.FEE"),), PU)
    assert r.rejects == ()
    f = r.fills[0]
    assert (f.qty, str(f.costs.total)) == (10, "0.04")
    assert str(r.new_state.cash) == "1001999.96"
    assert str(r.new_state.shorts[0].avg_entry_price) == "200.00"


def test_g059_dividend_compensates_lender():
    """空头分红补偿出借人：per_share × qty 税前全额（⛔ tiered/NRA——
    空头非分红所得）：100 × 1.00 = 100.00 现金扣减。"""
    act = CorporateAction(type="DIVIDEND", symbol_id="600000", ts="2026-01-07",
                          per_share_cash=D("1.000000"))
    from kernel import apply_action
    st2 = apply_action(state(shorts=(sh(qty=100, fl="2026-01-05"),)), act, P)
    assert str(st2.cash) == "999900.00"
    assert st2.shorts[0].qty == 100      # 台账不动（现金面让渡）


def test_g059_split_scales_short():
    """空头拆股：qty=int(qty×ratio) + avg=money(avg/ratio)（entry notional
    近似守恒——int 截断同多仓 D148 注记）。"""
    act = CorporateAction(type="SPLIT", symbol_id="600000", ts="2026-01-07",
                          split_ratio=D("2.000000"))
    from kernel import apply_action
    st2 = apply_action(state(shorts=(sh(qty=100, avg="10.00",
                                        fl="2026-01-05"),)), act, P)
    s = st2.shorts[0]
    assert (s.qty, str(s.avg_entry_price)) == (200, "5.00")
    assert str(st2.cash) == "1000000"    # 现金不动


def test_g059_hedged_long_short_dividend_both_faces():
    """多空对冲同 symbol：多仓 lot（01-05 买入）除息 01-07 ≤30 日档 20% 税
    ⇒ +80.00；空头补偿 −100.00 ⇒ 净 −20.00（双面独立无耦合）。"""
    act = CorporateAction(type="DIVIDEND", symbol_id="600000", ts="2026-01-07",
                          per_share_cash=D("1.000000"))
    from kernel import apply_action
    st = state(shorts=(sh(qty=100, fl="2026-01-05"),),
               positions=(Position(symbol_id="600000", qty=100, avail_qty=100,
                                   cost_basis=D("10.00"),
                                   lots=(("2026-01-05", 100),)),))
    st2 = apply_action(st, act, P)
    assert str(st2.cash) == "999980.00"
    assert st2.shorts[0].qty == 100
    assert st2.positions[0].qty == 100


def test_g059_accrue_short_fee_anchor():
    """融券费计提锚：fee = 10.00×100×自然日×0.00025 ⇒ 01-06→01-08 两日 0.50；
    计提即扣现金 + fee_paid 累计；幂等（as_of ≤ 游标不动）+ 游标推进。"""
    st = state(shorts=(sh(qty=100, fl="2026-01-06"),))
    st2 = accrue_short_fee(st, "600000", "2026-01-08", P)
    s = st2.shorts[0]
    assert (str(s.fee_paid), s.fee_last_date) == ("0.50", "2026-01-08")
    assert str(st2.cash) == "999999.50"
    st3 = accrue_short_fee(st2, "600000", "2026-01-08", P)      # 幂等
    assert str(st3.cash) == "999999.50"
    st4 = accrue_short_fee(st3, "600000", "2026-01-07", P)      # ⛔ 游标回退
    assert str(st4.cash) == "999999.50"
    st5 = accrue_short_fee(st4, "600000", "2026-01-09", P)      # 再推一日 +0.25
    assert (str(st5.shorts[0].fee_paid), str(st5.cash)) == ("0.75", "999999.25")
