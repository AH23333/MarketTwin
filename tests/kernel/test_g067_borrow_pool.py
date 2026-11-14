# tests/kernel/test_g067_borrow_pool.py —— G067 融券池容量/可借券上限内核（D159）
# 判据：每标的可借券容量 = 画像 short_borrow_pool（0 = OFF 不设限——
# short_margin_ratio 0 = OFF 同款安全缺省）；占用 = 空头 qty 派生（台账单源
# ——COVER 还券/SPLIT 扩股/强平清仓自动随动，零新状态零迁移）；o.qty >
# available ⇒ INSUFFICIENT_BORROW 整单拒（COVER INSUFFICIENT_SHORT 镜像
# ——order-level）；恰边界 == available 放行（INSUFFICIENT_MARGIN 恰边界
# 同款）；先于保证金检查（制度闸门序：SHORTING_DISABLED → LOT → 池 → …
# → MARGIN）。
# 变异候选：检查移到 MARGIN 后 ⇒ 先例臂 reason 红（BORROW → MARGIN）；
# 占用改快照（⛔ 台账派生）⇒ 同 bar 累计/COVER 释放臂红；边界改 ≥ ⇒
# 恰边界臂红；池字段回退 0 ⇒ 真实画像锚红（池约束全线失效）。
from decimal import Decimal as D

from kernel import (AccountState, Bar, OrderIntent, OrderType, RejectReason,
                    ShortPosition, Side, Tif, step)
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()                                # 真实画像（pool 1,000,000）
PU = us_eq_profile()                              # 真实画像（pool 1,000,000）
PP = cn_a_profile(short_borrow_pool=1000)         # 小池边界工作台（教学缩小）


def bar(ts="2026-01-06", o="10.00", vol=10_000, sym="600300"):
    return Bar(symbol_id=sym, ts=ts, open=D(o), high=D(o), low=D(o),
               close=D(o), volume=vol, halted=False)   # flat ⇒ σ_P=0 ⇒ 滑点零


def short(oid="S1", qty=100, sym="600300"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=Side.SHORT,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


def state(cash="1000000", shorts=(), positions=()):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D(cash),
                        shorts=tuple(shorts), positions=tuple(positions))


def sh(sym="600300", qty=100, avg="10.00"):
    return ShortPosition(symbol_id=sym, qty=qty, avg_entry_price=D(avg),
                         fee_paid=D("0"), fee_last_date="2026-01-05")


def test_g067_pool_zero_check_off():
    """pool=0 ⇒ 检查 OFF（安全缺省语义）：SHORT 5,000 股（vol 10 万——参与率
    cap 1 万全额）⇒ 放行——池字段缺省零漂移（存量合成画像证人面）。"""
    p0 = cn_a_profile(short_borrow_pool=0)
    r = step(state(), bar(vol=100_000), (short(qty=5000),), p0)
    assert r.rejects == () and len(r.fills) == 1
    assert str(r.new_state.cash) == "1049962.00"    # +50,000 − 38.00（佣 12.50 + 印花 25.00 + 过户 0.50）


def test_g067_over_pool_reject_state_unchanged():
    """超池整单拒：pool 1,000 + SHORT 1,100 ⇒ available 1,000 < 1,100 ⇒
    INSUFFICIENT_BORROW；状态不动（cash/shorts 零漂移——order-level 整单拒）。"""
    r = step(state(), bar(), (short(qty=1100),), PP)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_BORROW
    assert r.rejects[0].attempted_qty == 1100
    assert r.fills == ()
    assert r.new_state.shorts == ()
    assert str(r.new_state.cash) == "1000000"


def test_g067_boundary_exact_available_passes():
    """恰边界 == available 放行：pool 1,000 + SHORT 1,000（available 恰等）⇒
    全额成交（严格 > 判拒——INSUFFICIENT_MARGIN 恰边界 == 放行同款）。"""
    r = step(state(), bar(), (short(qty=1000),), PP)
    assert r.rejects == () and len(r.fills) == 1
    assert r.new_state.shorts[0].qty == 1000
    assert str(r.new_state.cash) == "1009989.90"    # +10,000 − 10.10（佣 5.00 下限 + 印花 5.00 + 过户 0.10）


def test_g067_occupancy_accumulates_same_bar():
    """同 bar 占用累计：S1 600 成交（占用 600）⇒ S2 500 available 400 < 500 ⇒
    INSUFFICIENT_BORROW（占用 = 台账派生——同 bar 后单见前单落账）。"""
    r = step(state(), bar(), (short(oid="S1", qty=600), short(oid="S2", qty=500)),
             PP)
    assert len(r.fills) == 1 and r.fills[0].order_id == "S1"
    assert r.rejects[0].order_id == "S2"
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_BORROW
    assert r.rejects[0].attempted_qty == 500
    assert r.new_state.shorts[0].qty == 600
    assert str(r.new_state.cash) == "1005991.94"    # +6,000 − 8.06（佣 5.00 下限 + 印花 3.00 + 过户 0.06）


def test_g067_cover_releases_capacity():
    """COVER 还券释放容量：SHORT 600（占 600）→ COVER 200（占 400）→
    SHORT 500 available 600 ≥ 500 放行（占 900）——释放臂（占用冻结即红）。"""
    st = state()
    r1 = step(st, bar(ts="2026-01-06"), (short(qty=600),), PP)
    assert r1.rejects == () and r1.new_state.shorts[0].qty == 600
    r2 = step(r1.new_state, bar(ts="2026-01-07"),
              (OrderIntent(order_id="C1", symbol_id="600300", side=Side.COVER,
                           type=OrderType.MARKET, qty=200, tif=Tif.DAY),), PP)
    assert r2.rejects == () and r2.new_state.shorts[0].qty == 400
    r3 = step(r2.new_state, bar(ts="2026-01-08"), (short(qty=500),), PP)
    assert r3.rejects == () and len(r3.fills) == 1
    assert r3.new_state.shorts[0].qty == 900
    assert str(r3.new_state.cash) == "1008979.37"   # 1,005,991.94 − 2,005.02 + 5,000 − 7.55


def test_g067_pool_precedes_margin():
    """检查序先于保证金：池满（available 0）∧ 保证金亦不足 ⇒ reason =
    INSUFFICIENT_BORROW（⛔ INSUFFICIENT_MARGIN——制度闸门序红臂：池在
    MARGIN 前——SHORTING_DISABLED → LOT → 池 → … → MARGIN）。"""
    st = state(cash="100", shorts=(sh(qty=1000),))   # 池满（占用 1,000 == pool）
    r = step(st, bar(), (short(qty=200),), PP)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_BORROW
    assert r.fills == ()


def test_g067_per_symbol_independence():
    """每标的独立池：600300 占满 1,000 ⇒ 600400 同额 1,000 仍放行（池
    per-symbol——账户级合并面 ⛔ 误伤）。"""
    r1 = step(state(), bar(), (short(qty=1000),), PP)
    assert r1.rejects == () and r1.new_state.shorts[0].qty == 1000
    r2 = step(r1.new_state, bar(sym="600400"),
              (short(qty=1000, sym="600400"),), PP)
    assert r2.rejects == () and len(r2.fills) == 1
    assert r2.new_state.shorts[1].qty == 1000
    assert str(r2.new_state.cash) == "1019979.80"   # 两次 +10,000 − 10.10


def test_g067_real_profiles_pool_frozen_anchor():
    """真实画像冻结锚现读钉住：CN/US short_borrow_pool == 1,000,000（教学
    统一值——回退 0 ⇒ 池约束全线失效红臂）；行为面：真实 CN 画像 SHORT
    1,100,000（vol 1 亿——cap 1,000 万不拦）⇒ INSUFFICIENT_BORROW 端到端。"""
    assert P.short_borrow_pool == 1_000_000
    assert PU.short_borrow_pool == 1_000_000
    r = step(state(), bar(vol=100_000_000), (short(qty=1_100_000),), P)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_BORROW
    assert r.rejects[0].attempted_qty == 1_100_000
    assert r.fills == ()
