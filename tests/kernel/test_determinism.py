# tests/kernel/test_determinism.py —— G009 内核纯函数确定性（I2）+ 变异臂
# 判据：同输入 ⇒ 同输出；无 I/O/时钟；变异臂 = 注入全局 RNG ⇒ 输出漂移必须被证人抓到。
import random

from dataclasses import replace
from decimal import Decimal as D

import pytest
from hypothesis import given, settings, strategies as st

from kernel import (AccountState, Bar, OrderIntent, OrderType, Side, Tif, step)
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def _state():
    return AccountState(account_id="A", season_id="S1", cash=D("1000000"))


def _bar(ts, o, h, l, c, vol=10_000):
    return Bar(symbol_id="600000", ts=ts, open=D(o), high=D(h), low=D(l),
               close=D(c), volume=vol)


def _orders():
    return (
        OrderIntent("B1", "600000", Side.BUY, OrderType.MARKET, 1000, tif=Tif.GTC),
        OrderIntent("L1", "600000", Side.BUY, OrderType.LIMIT, 1000,
                    limit_price=D("9.90"), tif=Tif.DAY),
    )


def witness_g009(impl):
    """同输入跑两遍 ⇒ 完整 StepResult 逐字段相等（dataclass 元组序固定 ⇒ 可比）。"""
    b = _bar("2026-01-06", "10.00", "10.50", "9.80", "10.20")
    r1 = impl(_state(), b, _orders(), P)
    r2 = impl(_state(), b, _orders(), P)
    assert r1.fills == r2.fills
    assert r1.rejects == r2.rejects
    assert r1.costs == r2.costs
    assert r1.new_state == r2.new_state
    assert r1.nav == r2.nav


def test_g009_positive():
    witness_g009(step)


def test_g009_mutation_global_rng():
    """变异臂：成交掺全局 RNG ⇒ 同输入两跑漂移 ⇒ 证人必须抓到（红）。"""
    def rny_impl(state, bar, orders, profile, segment="main"):
        r = step(state, bar, orders, profile, segment)
        # 注入随机性：fill 数量抖动（模拟"用了全局 RNG 的封单概率"）
        fills = tuple(replace(f, qty=f.qty + random.randint(0, 10)) for f in r.fills)
        return replace(r, fills=fills)
    # 先证变异体确实会漂（⛔ 假变异臂：红不了说明注入无效）
    b = _bar("2026-01-06", "10.00", "10.50", "9.80", "10.20")
    random.seed(1)
    x = rny_impl(_state(), b, _orders(), P)
    random.seed(2)
    y = rny_impl(_state(), b, _orders(), P)
    assert x.fills != y.fills, "RNG 注入失效，变异臂假绿"
    with pytest.raises(AssertionError):
        witness_g009(rny_impl)


# ---------- property-based：随机输入仍确定（work/08 §4） ----------
@settings(max_examples=80, deadline=None)
@given(
    seed=st.integers(0, 2**32 - 1),
    qty=st.integers(100, 5000).map(lambda q: q - q % 100),
    price=st.decimals(min_value="1.00", max_value="999.00", places=2, allow_nan=False,
                      allow_infinity=False),
    vol=st.integers(1, 1_000_000),
    halted=st.booleans(),
    lu=st.booleans(),
)
def test_g009_property_determinism(seed, qty, price, vol, halted, lu):
    o = price * D("1.05"); l = price * D("0.95")
    b = Bar(symbol_id="600000", ts="2026-01-06", open=price, high=o, low=l,
            close=price, volume=vol, halted=halted, limit_up=lu)
    orders = (OrderIntent(f"B{seed}", "600000", Side.BUY, OrderType.MARKET, qty,
                          tif=Tif.GTC),)
    s = AccountState(account_id="A", season_id="S", cash=D("10000000"))
    assert step(s, b, orders, P) == step(s, b, orders, P)
