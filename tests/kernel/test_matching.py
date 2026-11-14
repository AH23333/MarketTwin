# tests/kernel/test_matching.py —— G015–G019 制度与撮合证人 + 变异臂
# 判据主人 = work/05；golden 场景 = work/08 §6；简化口径 = D22。
from dataclasses import replace
from decimal import Decimal as D

import pytest

from kernel import (AccountState, Bar, OrderIntent, OrderType, RejectReason, Side,
                    Tif, step)
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def bar(ts="2026-01-06", o="10.00", h="10.50", l="9.80", c="10.20",
        vol=10_000, halted=False, lu=False, ld=False, adj="1"):
    return Bar(symbol_id="600000", ts=ts, open=D(o), high=D(h), low=D(l),
               close=D(c), volume=vol, halted=halted, limit_up=lu, limit_down=ld,
               adj_factor=D(adj))


def order(oid="O1", side=Side.BUY, qty=1000, type=OrderType.MARKET,
          limit=None, stop=None, tif=Tif.DAY):
    return OrderIntent(order_id=oid, symbol_id="600000", side=side, type=type,
                       qty=qty, limit_price=D(limit) if limit else None,
                       stop_price=D(stop) if stop else None, tif=tif)


def fresh_state(cash="1000000"):
    return AccountState(account_id="A", season_id="S1", cash=D(cash))


# ---------------- G015 T+1 ----------------
def witness_g015(impl):
    st0 = fresh_state()
    r1 = impl(st0, bar(), (order("B1", Side.BUY, 1000),), P)
    assert len(r1.fills) == 1 and r1.new_state.positions[0].bought_today == 1000
    # 当日卖出 ⇒ 拒绝 T1_RESTRICT
    r2 = impl(r1.new_state, bar(), (order("S1", Side.SELL, 1000),), P)
    assert not r2.fills
    assert r2.rejects[0].reason == RejectReason.T1_RESTRICT
    # 次日 ⇒ 可卖
    r3 = impl(r2.new_state, bar(ts="2026-01-07"), (order("S2", Side.SELL, 1000),), P)
    assert len(r3.fills) == 1 and r3.fills[0].qty == 1000


def test_g015_positive():
    witness_g015(step)


def test_g015_mutation_t0_allowed():
    """变异臂：允许 T+0（强制解锁）⇒ 当日卖出成交 ⇒ 证人红。"""
    def t0_impl(state, b, orders, profile, segment="main"):
        st = replace(state, last_trade_date="")     # 每次 step 都解锁
        return step(st, b, orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g015(t0_impl)


# ---------------- G016 涨停封单配额（D152 升级：封板 ⛔ 二值全拒） ----------------
def _seal_quota_of(season_id, symbol_id, ts, volume):
    """独立复算封单配额（⛔ import 实现——G054 先例）：u = sha256 前 8 字节/2^64；
    m = 10^(1+3u) 对数均匀 [10, 10^4)；quota = ⌊volume/m⌋。"""
    import hashlib
    d = hashlib.sha256(f"{season_id}|{symbol_id}|{ts}".encode()).digest()
    u = D(int.from_bytes(d[:8], "big")) / D(2 ** 64)
    return int(D(volume) / (D(10) ** (D(1) + D(3) * u)))


def witness_g016(impl):
    st0 = fresh_state()
    q = _seal_quota_of("S1", "600000", "2026-01-06", 10_000)   # 冻结锚 = 136（m ≈ 73.46）
    r = impl(st0, bar(lu=True), (order("B1", Side.BUY, 1000),), P)
    assert len(r.fills) == 1 and r.fills[0].qty == q    # 封单配额内成交（136 < 1000）
    assert r.fills[0].price == D("10.20")               # 封板成交价 = close ⛔ open(10.00)
    assert r.rejects[0].reason == RejectReason.LIMIT_UP_NO_FILL   # 剩余因封单落账
    assert r.rejects[0].attempted_qty == 1000 - q and r.rejects[0].filled_qty == q
    assert r.new_state.cash == st0.cash - D("10.20") * q - r.fills[0].costs.total
    # 对称：跌停卖单（配额语义对称——卖出量同受封单配额约束）
    q2 = _seal_quota_of("S1", "600000", "2026-01-07", 10_000)   # 冻结锚 = 31
    st = impl(st0, bar(), (order("B0", Side.BUY, 1000),), P).new_state
    r2 = impl(replace(st, last_trade_date=""), bar(ts="2026-01-07", ld=True),
              (order("S1", Side.SELL, 1000),), P)
    assert len(r2.fills) == 1 and r2.fills[0].qty == q2
    assert r2.fills[0].price == D("10.20")              # 封板成交价 = close
    assert r2.rejects[0].reason == RejectReason.LIMIT_DOWN_NO_FILL
    assert r2.rejects[0].attempted_qty == 1000 - q2 and r2.rejects[0].filled_qty == q2


def test_g016_positive():
    witness_g016(step)


def test_g016_mutation_limit_up_fills_full():
    """变异臂：涨停也全额成交 ⇒ 红（qty 1000 ≠ 配额 136 + 价 open ≠ 封板价双锁）。"""
    def naive(state, b, orders, profile, segment="main"):
        return step(state, replace(b, limit_up=False, limit_down=False), orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g016(naive)


# ---------------- G017 停牌 ----------------
def witness_g017(impl):
    st0 = fresh_state()
    r = impl(st0, bar(halted=True), (order("B1", Side.BUY, 1000, tif=Tif.DAY),
                                     order("B2", Side.BUY, 1000, tif=Tif.GTC)), P)
    assert not r.fills                                # ⛔ 用前值成交
    assert r.new_state.cash == st0.cash
    assert len(r.new_state.pending_orders) == 1       # GTC 挂起
    assert r.new_state.pending_orders[0].order_id == "B2"
    reasons = {x.reason for x in r.rejects}
    assert reasons == {RejectReason.HALTED_PENDING}   # DAY 落账拒绝


def test_g017_positive():
    witness_g017(step)


def test_g017_mutation_halt_ignored():
    """变异臂：停牌照常成交 ⇒ 红。"""
    def naive(state, b, orders, profile, segment="main"):
        return step(state, replace(b, halted=False), orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g017(naive)


# ---------------- G018 参与率上限 + TIF ----------------
def witness_g018(impl):
    # volume 10000、cap 0.10 ⇒ 单 bar 最多 1000 股
    st0 = fresh_state()
    r = impl(st0, bar(vol=10_000), (order("B1", Side.BUY, 5000, tif=Tif.DAY),), P)
    assert len(r.fills) == 1 and r.fills[0].qty == 1000
    assert r.fills[0].fill_ratio == D("0.20")
    assert any(x.reason == RejectReason.EXPIRED_DAY and x.attempted_qty == 4000
               for x in r.rejects)
    # GTC：剩余续挂
    r2 = impl(st0, bar(vol=10_000), (order("B2", Side.BUY, 5000, tif=Tif.GTC),), P)
    assert r2.new_state.pending_orders and r2.new_state.pending_orders[0].qty == 4000


def test_g018_positive():
    witness_g018(step)


def test_g018_mutation_no_cap():
    """变异臂：cap=1（无参与率上限）⇒ 全额成交 ⇒ 红。"""
    p_nocap = cn_a_profile(participation_cap=D("1"))
    def nocap(state, b, orders, profile, segment="main"):
        return step(state, b, orders, p_nocap, segment)
    with pytest.raises(AssertionError):
        witness_g018(nocap)


# ---------------- G019 成交时点 ⛔ 前视 ----------------
def witness_g019(impl):
    """信号 bar t（close=20）产生的市价单 ⇒ 必须随 bar t+1（open=19.5）成交于 19.50。
    ⛔ 既信号又成交（按 bar t close 成交的简化撮合 = 回测泄漏头号来源）。"""
    signal_bar = bar(ts="2026-01-06", o="19.00", h="20.50", l="18.80", c="20.00")
    trade_bar = bar(ts="2026-01-07", o="19.50", h="19.80", l="19.20", c="19.60")
    r = impl(fresh_state(), trade_bar, (order("B1", Side.BUY, 1000),), P)
    assert len(r.fills) == 1
    assert r.fills[0].price == D("19.50")             # = 成交 bar 的 open，⛔ 信号 bar close(20.00)
    # 限价：未触发 ⇒ DAY 落账 NO_TRIGGER / GTC 续挂
    r2 = impl(fresh_state(), trade_bar, (order("L1", Side.BUY, 1000, type=OrderType.LIMIT,
                                               limit="19.00", tif=Tif.DAY),), P)
    assert not r2.fills and r2.rejects[0].reason == RejectReason.NO_TRIGGER


def test_g019_positive():
    witness_g019(step)


def test_g019_mutation_close_fill():
    """变异臂：按'信号 bar close 全额成交'的简化撮合 ⇒ 红在成交时点那一维。"""
    def close_fill(state, b, orders, profile, segment="main"):
        # 假实现：把成交 bar 换成信号 bar（open=close=20.00 ⇒ 泄漏价）
        leaky = bar(ts=b.ts, o="20.00", h="20.00", l="20.00", c="20.00", vol=b.volume)
        return step(state, leaky, orders, profile, segment)
    with pytest.raises(AssertionError):
        witness_g019(close_fill)
