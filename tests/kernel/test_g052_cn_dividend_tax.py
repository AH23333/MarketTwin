# tests/kernel/test_g052_cn_dividend_tax.py —— G052 A股差别化红利税（D148）
# 判据：三档税率按持股期限（≤30 日 20% / 31–365 日 10% / >365 日 0%）——FIFO 台账
# 逐 lot 定档；旧账户（lots 空）回退 10%；tiered OFF + withholding 通道 ⛔ 变；
# 台账经 BUY/SELL/SPLIT 全链维护（matching 同日合并 + FIFO 弹出）。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import (AccountState, Bar, CorporateAction, OrderIntent, OrderType,
                    Position, Side, Tif, apply_action, step)
from profiles.cn_a import cn_a_profile
from profiles.us_eq import us_eq_profile

P = cn_a_profile()


def _st(lots, qty=1000, cash="500000"):
    return AccountState(account_id="A", season_id="S", cash=D(cash),
                        positions=(Position("600000", qty, qty, 0, D("10.00"),
                                            lots=lots),),
                        last_price=(("600000", D("10.00")),))


def _div(ts, per_share="0.50"):
    return CorporateAction("DIVIDEND", "600000", ts, per_share_cash=D(per_share))


def witness_g052(impl):
    # ≤30 日 → 20%：2025-12-08 买入 → 2026-01-07 除息 = 30 日（边界含）
    st = _st((("2025-12-08", 1000),))
    assert impl(st, _div("2026-01-07"), P).cash == st.cash + D("400.00")
    # 31 日 → 10%（边界不含）
    st = _st((("2025-12-07", 1000),))
    assert impl(st, _div("2026-01-07"), P).cash == st.cash + D("450.00")
    # 365 日 → 10%（边界含）
    st = _st((("2025-01-07", 1000),))
    assert impl(st, _div("2026-01-07"), P).cash == st.cash + D("450.00")
    # 366 日 → 0%（赛季 8 周窗口内天然不可达——档位完整钉住）
    st = _st((("2025-01-06", 1000),))
    assert impl(st, _div("2026-01-07"), P).cash == st.cash + D("500.00")
    # 旧账户（lots 空）→ 回退 10%
    st = _st(())
    assert impl(st, _div("2026-01-07"), P).cash == st.cash + D("450.00")
    # US 通道 ⛔ 变：NRA 平 30%
    st = _st((("2025-12-08", 1000),))
    assert impl(st, _div("2026-01-07"), us_eq_profile()).cash == st.cash + D("350.00")


def test_g052_positive():
    witness_g052(apply_action)


def test_g052_mutation_tier_flattened_red():
    """变异臂：短持档被压平回退档 10% ⇒ 红（三档差异钉住——防「恒 10%」退化实现）。"""
    def bad(state, action, profile):
        return apply_action(replace(state, positions=tuple(
            replace(p, lots=()) for p in state.positions)), action, profile)
    with pytest.raises(AssertionError):
        witness_g052(bad)


def test_g052_multi_lot_blended():
    """多 lot 混档：400 股 20% + 600 股 10% ⇒ 税 40+30 = 70（逐 lot 四舍五入再加总）。"""
    st = _st((("2025-12-08", 400), ("2025-06-07", 600)))
    s = apply_action(st, _div("2026-01-07"), P)
    assert s.cash == st.cash + D("430.00")            # 500 − 70


def test_g052_tiered_off_legacy_d23_zero_tax():
    """tiered OFF + withholding 0（D23 原语义）：零税全额到账（非 CN 画像缺省路径）。"""
    st = _st((("2025-12-08", 1000),))
    s = apply_action(st, _div("2026-01-07"),
                     cn_a_profile(dividend_tax_tiered=False))
    assert s.cash == st.cash + D("500.00")


def test_g052_split_scales_lots_dates_kept():
    st = _st((("2025-06-04", 600), ("2025-08-15", 400)))
    s = apply_action(st, CorporateAction("SPLIT", "600000", "2026-01-08",
                                         split_ratio=D("1.5")), P)
    assert s.positions[0].lots == (("2025-06-04", 900), ("2025-08-15", 600))
    assert s.positions[0].qty == 1500


def test_g052_fifo_lots_via_step():
    """台账全链维护：BUY 落账（同 bar 多单同日合并）→ SELL FIFO 弹出。"""
    def _bar(ts, px="10.00", vol=100000):
        return Bar(symbol_id="600000", ts=ts, open=D(px), high=D(px), low=D(px),
                   close=D(px), volume=vol)

    def _buy(qty, oid):
        return OrderIntent(order_id=oid, symbol_id="600000", side=Side.BUY,
                           type=OrderType.MARKET, qty=qty)

    def _sell(qty, oid):
        return OrderIntent(order_id=oid, symbol_id="600000", side=Side.SELL,
                           type=OrderType.MARKET, qty=qty)

    st = AccountState(account_id="A", season_id="S")
    # 01-05：两笔 BUY 同 bar ⇒ 同日合并一段（主板整手 100——两单 200+100）
    st = step(st, _bar("2026-01-05"), (_buy(200, "b1"), _buy(100, "b2")),
              P, "main").new_state
    assert st.pos("600000").lots == (("2026-01-05", 300),)
    # 01-06：解锁后 SELL 100 ⇒ FIFO 弹出前段
    st = step(st, _bar("2026-01-06"), (_sell(100, "s1"),), P, "main").new_state
    assert st.pos("600000").lots == (("2026-01-05", 200),)
    assert st.pos("600000").qty == 200
    # 01-06 同 bar 再买 100 ⇒ 独立当日段（异日 ⛔ 合并）
    st = step(st, _bar("2026-01-06"), (_buy(100, "b3"),), P, "main").new_state
    assert st.pos("600000").lots == (("2026-01-05", 200), ("2026-01-06", 100),)
