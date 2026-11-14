# tests/kernel/test_g064_cross_margin.py —— G064 跨 symbol 保证金合并（D157）
# 判据：融券保证金账户级净额——req = Σ 全 symbol 空头 entry × 各自画像 ratio
# （short_margin_used 单源）+ 本单增量 notional × ratio；step profile_for 注入
# （盘层 = server._profile_for——CN 0.80 / US 0.50 跨市场混合）；未注入 ⇒ 退化
# 本 symbol 画像（D154 旧 per-symbol 口径单 symbol 恒等——存量证人零漂移）；
# 恰边界（== req）放行（严格 <）；ratio=0 检查 OFF；COVER 侧 ⛔ margin 误伤。
# 变异候选：matching 退回 per-symbol（丢 Σ 存量）⇒ 跨 symbol 判拒面放行红；
# profile_for 接线漏（fallback 单画像）⇒ 跨市场 req 高估 16,800 ≠ 10,800 红臂。
from decimal import Decimal as D

from kernel import (AccountState, Bar, OrderIntent, OrderType, RejectReason,
                    ShortPosition, Side, Tif, step)
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()
PU = us_eq_profile()


def bar(ts="2026-01-06", o="10.00", vol=10_000, sym="600300"):
    return Bar(symbol_id=sym, ts=ts, open=D(o), high=D(o), low=D(o),
               close=D(o), volume=vol, halted=False)   # flat ⇒ σ_P=0 ⇒ 滑点零


def short(oid="S1", qty=100, sym="600300", ts="2026-01-06"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=Side.SHORT,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


def cover(oid="C1", qty=100, sym="600300"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=Side.COVER,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


def state(cash="1000000", shorts=(), positions=()):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D(cash),
                        shorts=tuple(shorts), positions=tuple(positions))


def sh(sym="600000", qty=100, avg="10.00", fee="0", fl="2026-01-05"):
    return ShortPosition(symbol_id=sym, qty=qty, avg_entry_price=D(avg),
                         fee_paid=D(fee), fee_last_date=fl)


def _pf(sym):
    """盘层路由复刻（server._profile_for 形态语义）：字母码 ⇒ US。"""
    return PU if not sym.isdigit() else P


def test_g064_cross_symbol_merged_reject():
    """跨 symbol 合并判拒：存量 600000 entry 10,000（CN 0.80 ⇒ 8,000）+ 本单
    600300 100 股 @10（增量 800）⇒ 账户级 req 8,800 > cash+notional−costs
    1,094.49 ⇒ INSUFFICIENT_MARGIN（D154 旧 per-symbol 口径 req 800 放行——
    判拒面差异实证——状态不动）。"""
    st = state(cash="100", shorts=(sh(sym="600000", qty=1000),))
    r = step(st, bar(), (short(),), P, profile_for=_pf)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_MARGIN
    assert r.fills == ()
    assert r.new_state.shorts[0].qty == 1000
    assert str(r.new_state.cash) == "100"


def test_g064_cross_market_boundary_pass():
    """跨市场 ratio 混合恰边界放行：存量 US.L1 entry 10,000（0.50 ⇒ 5,000）+
    本单 CN 600300 1,000 × 0.80 = 800 ⇒ req 5,800；cash 4,805.51 ⇒
    cash+notional−costs = 5,800.00 == req（严格 < ⇒ 放行）——成交后现金
    恰等 requirement（5,800.00 双锚）。"""
    st = state(cash="4805.51",
               shorts=(sh(sym="US.L1", qty=100, avg="100.00"),))
    r = step(st, bar(), (short(),), P, profile_for=_pf)
    assert r.rejects == ()
    assert str(r.fills[0].costs.total) == "5.51"
    assert str(r.new_state.cash) == "5800.00"       # == req（恰边界自洽）


def test_g064_profile_for_injection_discriminates():
    """注入判别力：存量 US.L1 entry 20,000——注入 _pf（0.50）req = 10,000+800
    = 10,800 ⇒ cash 9,805.51 恰边界放行；profile_for=None fallback 单画像
    （CN 0.80）高估 req = 16,000+800 = 16,800 ⇒ 同状态判拒——接线漏即红臂。"""
    st = state(cash="9805.51",
               shorts=(sh(sym="US.L1", qty=200, avg="100.00"),))
    r = step(st, bar(), (short(),), P, profile_for=_pf)
    assert r.rejects == () and len(r.fills) == 1
    r2 = step(st, bar(), (short(oid="S2"),), P)      # fallback：恒 P 高估
    assert r2.rejects[0].reason == RejectReason.INSUFFICIENT_MARGIN
    assert r2.fills == ()


def test_g064_ratio_zero_check_off():
    """ratio=0 检查 OFF（本单画像闸门）：cn_a short_margin_ratio=0 ⇒ 存量跨
    symbol 空头（US entry 20,000）也不查——cash 0 仍放行（SHORT ⛔ 现金约束）。"""
    p0 = cn_a_profile(short_margin_ratio=D("0"))
    st = state(cash="0", shorts=(sh(sym="US.L1", qty=200, avg="100.00"),))
    r = step(st, bar(), (short(),), p0, profile_for=_pf)
    assert r.rejects == () and len(r.fills) == 1
    assert str(r.new_state.cash) == "994.49"         # +1000 − 5.51


def test_g064_single_symbol_fallback_identity():
    """fallback 恒等旧口径（G059 数锚复用）：单 symbol 存量 entry 1,000 ⇒
    req = 800 + 800 = 1,600；cash 100 ⇒ 1,094.49 < 1,600 拒；cash 700 ⇒
    1,694.49 ≥ 1,600 放行——profile_for 未注入与注入同画像双跑同判。"""
    st_rej = state(cash="100", shorts=(sh(sym="600300", qty=100),))
    r = step(st_rej, bar(), (short(),), P)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_MARGIN
    st_ok = state(cash="700", shorts=(sh(sym="600300", qty=100),))
    r2 = step(st_ok, bar(), (short(),), P)
    assert r2.rejects == () and str(r2.new_state.cash) == "1694.49"
    r3 = step(st_ok, bar(), (short(),), P, profile_for=_pf)
    assert r3.rejects == () and str(r3.new_state.cash) == "1694.49"


def test_g064_cover_side_not_margin_checked():
    """COVER 侧 ⛔ margin 误伤：存量空头 + cash 0 买券还券 ⇒ INSUFFICIENT_CASH
    （现金约束先到）而非 INSUFFICIENT_MARGIN——margin 分支 side 闸门实证。"""
    st = state(cash="0", shorts=(sh(sym="600300", qty=100),))
    r = step(st, bar(), (cover(),), P, profile_for=_pf)
    assert r.rejects[0].reason == RejectReason.INSUFFICIENT_CASH
    assert r.fills == ()
