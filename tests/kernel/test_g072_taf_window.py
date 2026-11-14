# tests/kernel/test_g072_taf_window.py —— G072 TAF 暂停窗征收开关（D162——E012）
# 判据：SR-FINRA-2026-021 即时生效 2026-10-01~12-31——窗内 US 卖出/融券卖出边 TAF
# 免征；窗外名义 min(qty×0.000195, 9.79)（HALF_UP 到分）；ts=None ⇒ 名义征收
# （向后兼容——存量调用点零漂移）；窗两端含（10-01/12-31 恰界免征）；CN 画像
# 无窗恒零；SHORT 卖边同 SELL 面（D154）；matching step 传 bar.ts 端到端。
# 变异候选：窗比较丢端（<= 改 <）⇒ 边界日红；接漏（step 不传 ts）⇒ 窗内误征红；
# 窗字段回退空串 ⇒ 差距复发红（E012 现读钉）。
from decimal import Decimal as D

from kernel import (AccountState, Bar, OrderIntent, OrderType, Position, Side,
                    Tif, step)
from kernel.fees import compute_costs
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()
PU = us_eq_profile()


def _bar(ts, o="100", vol=100_000, sym="US.FEE"):
    return Bar(symbol_id=sym, ts=ts, open=D(o), high=D(o), low=D(o),
               close=D(o), volume=vol, halted=False)   # flat ⇒ σ_P=0 ⇒ 滑点零


def _state(cash="1000000"):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D(cash),
                        positions=(Position(symbol_id="US.FEE", qty=100,
                                            avail_qty=100),))


def _sell(qty=100, sym="US.FEE"):
    return OrderIntent(order_id="o1", symbol_id=sym, side=Side.SELL,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY)


# ---------- compute_costs 单元面 ----------

def test_g072_window_start_inclusive_suspended():
    """窗首日 2026-10-01 恰界免征（两端含）：SEC 0.41 照收 + TAF 0.00。"""
    costs = compute_costs(D("20000"), 100, Side.SELL, PU, ts="2026-10-01")
    assert costs.finra_taf == D("0.00")
    assert costs.sec_fee == D("0.41")


def test_g072_window_end_inclusive_suspended():
    """窗末日 2026-12-31 恰界免征。"""
    costs = compute_costs(D("20000"), 100, Side.SELL, PU, ts="2026-12-31")
    assert costs.finra_taf == D("0.00")


def test_g072_before_window_nominal():
    """窗前 2026-09-30 名义征收：100 × 0.000195 = 0.0195 → 0.02（HALF_UP）。"""
    costs = compute_costs(D("20000"), 100, Side.SELL, PU, ts="2026-09-30")
    assert costs.finra_taf == D("0.02")


def test_g072_after_window_nominal():
    """窗后 2027-01-01 恢复征收。"""
    costs = compute_costs(D("20000"), 100, Side.SELL, PU, ts="2027-01-01")
    assert costs.finra_taf == D("0.02")


def test_g072_none_ts_nominal_backcompat():
    """ts=None ⇒ 名义征收（向后兼容——无日期上下文调用面零漂移）。"""
    costs = compute_costs(D("20000"), 100, Side.SELL, PU)
    assert costs.finra_taf == D("0.02")


def test_g072_short_side_same_face():
    """SHORT = 融券卖出边（D154）：窗内同免征。"""
    costs = compute_costs(D("20000"), 100, Side.SHORT, PU, ts="2026-11-02")
    assert costs.finra_taf == D("0.00")


def test_g072_buy_side_never_taf():
    """买入边恒零（TAF/SEC 均卖出单边——D153）。"""
    costs = compute_costs(D("20000"), 100, Side.BUY, PU, ts="2026-11-02")
    assert costs.finra_taf == D("0.00") and costs.sec_fee == D("0.00")


def test_g072_cn_profile_no_window():
    """CN 画像窗字段空串 = 无窗恒征语义 + TAF 恒 0（CN 无此费项）。"""
    assert P.fees.taf_suspension_start == "" and P.fees.taf_suspension_end == ""
    costs = compute_costs(D("20000"), 100, Side.SELL, P, ts="2026-11-02")
    assert costs.finra_taf == D("0.00")


def test_g072_profile_window_fields_pinned():
    """E012 现读钉：us_eq 窗字段回退空串/漂移 ⇒ 差距复发红臂。"""
    assert PU.fees.taf_suspension_start == "2026-10-01"
    assert PU.fees.taf_suspension_end == "2026-12-31"


# ---------- matching 端到端（step 传 bar.ts） ----------

def test_g072_step_in_window_taf_zero():
    """窗内 US 卖出端到端：step 传 bar.ts ⇒ fill costs TAF 0.00
    （SEC 10000×20.6/1e6=0.206→0.21——接漏 ⇒ 窗内误征 0.02 红）。"""
    r = step(_state(), _bar("2026-10-05"), (_sell(),), PU)
    assert r.rejects == ()
    f = r.fills[0]
    assert (f.qty, str(f.price)) == (100, "100.00")
    assert f.costs.finra_taf == D("0.00")
    assert str(f.costs.total) == "0.21"


def test_g072_step_outside_window_taf_charged():
    """窗外 US 卖出端到端：TAF 0.0195→0.02 + SEC 0.21 ⇒ costs 0.23。"""
    r = step(_state(), _bar("2026-09-30"), (_sell(),), PU)
    assert r.rejects == ()
    f = r.fills[0]
    assert f.costs.finra_taf == D("0.02")
    assert str(f.costs.total) == "0.23"
