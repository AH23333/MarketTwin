# tests/backtest/test_g035_parity.py
# G035（M2）：回测与实盘同信号 ⇒ 逐分相同成交成本（D25 双路径运行时证据）；
# 变异臂：按 close 全额成交的"简化撮合" ⇒ 与 runner 真值必偏离（红在预期维度）。
# ⛔ 联网（夹具内存构造）。
from decimal import Decimal as D

import pytest

from backtest import run
from backtest.strategies import buy_and_hold
from kernel import AccountState, Bar, OrderIntent, OrderType, Side, Tif, step
from profiles.cn_a import cn_a_profile

P = cn_a_profile()
SYM = "000001"
CLOSES = [10.0, 10.2, 10.1, 9.9, 10.3, 10.8, 11.0, 10.6, 10.9, 11.2]
Q2 = D("0.01")


def mk_bars(closes):
    out = []
    for i, c in enumerate(closes):
        c = D(str(c))
        out.append(Bar(symbol_id=SYM, ts=f"2026-01-{i+1:02d}",
                       open=(c * D("0.995")).quantize(Q2), high=c * D("1.01"),
                       low=c * D("0.99"), close=c, volume=200_000,
                       adj_factor=D("1"), halted=False, limit_up=False,
                       limit_down=False, source_id="fixture", freshness="DELAYED"))
    return out


def test_g035_positive_parity_kernel_vs_runner():
    """"实盘"手搭路径（同一 kernel step）与 runner 在完全相同信号/订单下逐分一致。"""
    bars = mk_bars(CLOSES)
    order = (OrderIntent("BH1", SYM, Side.BUY, OrderType.MARKET, 100, tif=Tif.GTC),)
    # 路径 A：runner
    ra = run(buy_and_hold(SYM, 100), bars, P,
             universe_vintage="2026-01-01", survivorship_flag=True)
    # 路径 B：手搭（模拟 LIVE 服务端收到同信号订单后逐根喂 kernel）
    st = AccountState(account_id="BT", season_id="BACKTEST")
    fills_b = []
    navs_b = []
    for i, b in enumerate(bars):
        r = step(st, b, order if i == 1 else (), P)
        st = r.new_state
        fills_b.extend(r.fills)
        navs_b.append(r.nav)
    fa = ra.fills[0][1]        # (bar_ts, Fill)
    fb = fills_b[0]            # 手搭是纯 Fill
    assert (fa.order_id, fa.qty, fa.price, fa.fill_ratio) == (fb.order_id, fb.qty, fb.price, fb.fill_ratio)
    # 真 golden 计算（不是记忆）：100×10.15=1015 元 ⇒ 佣金 max(0.25375,5)=5.00【最低佣金生效】
    # + 过户 1015×0.00001=0.010150→0.01 ⇒ 5.01；10 万场景的 26.00 是另一码事（G012/B011 golden）。
    # D149 随动：ranged bar ⇒ 滑点/冲击双线加成（E102 标定 cn_a spread_frac=0.01/
    # impact_coef=1——σ_P/参与率独立复算 ⛔ import 实现）；显性层 5.01 不变。
    from decimal import ROUND_HALF_UP
    b1 = bars[1]
    ln_hl = (b1.high / b1.low).ln()
    sigma = (ln_hl * ln_hl / (D(4) * D(2).ln())).sqrt()
    q = D("0.01")
    spread = (D("1015") * D("0.01") * sigma).quantize(q, rounding=ROUND_HALF_UP)
    impact = (D("1015") * sigma * (D(100) / D(b1.volume)).sqrt()).quantize(
        q, rounding=ROUND_HALF_UP)
    assert fa.costs.total == fb.costs.total == D("5.01") + spread + impact
    assert ra.track[-1][1] == navs_b[-1]


def test_g035_mutation_close_fill():
    """变异臂：泄漏简化撮合（用信号根 close 当成交价）与 runner 真值必不同 ⇒ 证人咬得住。"""
    bars = mk_bars(CLOSES)
    ra = run(buy_and_hold(SYM, 100), bars, P,
             universe_vintage="v", survivorship_flag=True)
    true_price = ra.fills[0][1].price
    naive = bars[0].close                                  # "既信号又成交"的泄漏价
    assert true_price == bars[1].open                      # 前视防线正件：成交价=下一根 open
    assert true_price != naive                             # 简化撮合在此维必错


def test_g035_d26_field_gate():
    """D26：缺 universe_vintage/survivorship_flag ⇒ 拒绝出具正式成绩（构造 raise）。"""
    bars = mk_bars(CLOSES)
    with pytest.raises(ValueError):
        run(buy_and_hold(SYM), bars, P, universe_vintage=None, survivorship_flag=True)
    with pytest.raises(ValueError):
        run(buy_and_hold(SYM), bars, P, universe_vintage="v", survivorship_flag=None)
    ok = run(buy_and_hold(SYM), bars, P, universe_vintage="v", survivorship_flag=True)
    assert ok.universe_vintage == "v" and ok.survivorship_flag is True
