# tests/kernel/test_g056_seal_quota.py —— G056 涨停封单配额（D152——G016 二值封锁升级）
# 判据：封单比 m = 10^(1+3u) 对数均匀 [10,10^4)（u = sha256(season|symbol|ts) 前 8
# 字节/2^64——⛔ 全局 RNG）；quota = ⌊volume/m⌋；冻结锚钉公式漂移；bar 内封板侧
# 共享配额（确定性执行序先到先得）；一字板/缩量（quota=0）⇒ 全拒落账；
# TIF 面：FOK 全或无 / IOC 剩余取消 / GTC 剩余续挂 / DAY 剩余封板侧 reason。
# 变异候选：quota hash 域漏 season_id ⇒ 跨季同配额红（冻结锚钉住）。
from decimal import Decimal as D

import pytest

from kernel import (AccountState, Bar, OrderIntent, OrderType, RejectReason, Side,
                    Tif, seal_quota, step)
from profiles.cn_a import cn_a_profile

P = cn_a_profile()


def _quota_of(season_id, symbol_id, ts, volume):
    """独立复算（⛔ import 实现——G054 先例）：同公式独立写一遍。"""
    import hashlib
    d = hashlib.sha256(f"{season_id}|{symbol_id}|{ts}".encode()).digest()
    u = D(int.from_bytes(d[:8], "big")) / D(2 ** 64)
    return int(D(volume) / (D(10) ** (D(1) + D(3) * u)))


def bar(ts="2026-01-06", o="10.00", h="10.50", l="9.80", c="10.20",
        vol=10_000, lu=False, ld=False, sym="600000"):
    return Bar(symbol_id=sym, ts=ts, open=D(o), high=D(h), low=D(l),
               close=D(c), volume=vol, halted=False, limit_up=lu, limit_down=ld)


def order(oid="O1", side=Side.BUY, qty=1000, type=OrderType.MARKET,
          limit=None, stop=None, tif=Tif.DAY, sym="600000"):
    return OrderIntent(order_id=oid, symbol_id=sym, side=side, type=type,
                       qty=qty, limit_price=D(limit) if limit else None,
                       stop_price=D(stop) if stop else None, tif=tif)


def fresh_state(cash="1000000", season="S1"):
    return AccountState(account_id="A", season_id=season, cash=D(cash))


def test_g056_quota_frozen_anchors():
    """冻结锚（公式漂移防线——改 hash 域/指数/字节序 ⇒ 任一锚红）。"""
    anchors = {
        ("S1", "600000", "2026-01-06", 10_000): 136,
        ("S1", "600000", "2026-01-07", 10_000): 31,
        ("S2026Q1", "600100", "2026-01-06", 10_000): 80,
        ("S2026Q1", "300100", "2026-01-06", 10_000): 36,
        ("S2026Q1", "920100", "2026-01-06", 10_000): 54,
        ("S2026Q1", "688100", "2026-01-06", 10_000): 18,
        ("S2026Q1", "600300", "2026-01-07", 10_000): 451,
        ("S2026Q1", "600500", "2026-01-05", 10_000): 12,
        ("S2026Q2", "600100", "2026-01-06", 10_000): 118,
        ("S2026Q3", "600100", "2026-01-06", 10_000): 678,
        ("S1", "600000", "2026-01-06", 5): 0,          # 一字板/缩量 ⇒ 0（m ≥ 10）
    }
    for k, v in anchors.items():
        assert seal_quota(*k) == v


def test_g056_quota_matches_independent_recompute():
    """正件：实现 vs 内嵌独立公式逐点相等（多维域——season/板位/量级/极小量）。"""
    grid = [
        ("S1", "600000", "2026-01-06", 10_000),
        ("S2026Q4", "300750", "2026-11-13", 1_000_000),
        ("S2026Q1", "920001", "2026-03-31", 50_000),
        ("S2026Q2", "688001", "2026-05-20", 3),
        ("S2026Q3", "600100", "2026-01-06", 10_000),
    ]
    for a in grid:
        assert seal_quota(*a) == _quota_of(*a)


def test_g056_quota_bounds_log_uniform():
    """m ∈ [10, 10^4) ⇒ volume//10^4 ≤ quota ≤ volume//10（对数均匀量级带）。"""
    for a in [("S1", "600000", "2026-01-06", 10_000),
              ("S2026Q4", "300750", "2026-11-13", 1_000_000),
              ("S2026Q1", "920001", "2026-03-31", 50_000),
              ("S1", "600000", "2026-01-06", 5)]:
        q = seal_quota(*a)
        assert a[3] // 10_000 <= q <= a[3] // 10
    assert seal_quota("S1", "600000", "2026-01-06", 10_000) > 0  # m < 10^4 ⇒ ≥ 1


def test_g056_season_domain_drives_quota():
    """season 入 hash 域：同 bar 跨季配额不同（Q1=80 / Q2=118 / Q3=678——变异臂
    候选钉住：quota 域漏 season_id ⇒ 跨季同配额红）。"""
    qs = {s: seal_quota(s, "600100", "2026-01-06", 10_000)
          for s in ("S2026Q1", "S2026Q2", "S2026Q3")}
    assert len(set(qs.values())) == 3
    for season, q in qs.items():
        r = step(fresh_state(season=season),
                 bar(lu=True, sym="600100", o="10.00", h="11.00", l="10.00",
                     c="11.00"),
                 (order("B1", Side.BUY, 1000, sym="600100"),), P)
        assert r.fills[0].qty == q


def test_g056_tiny_volume_hard_seal():
    """一字板/缩量：quota=0（hash 无关——m ≥ 10 恒成立）⇒ 全拒落账，现金不动。"""
    r = step(fresh_state(), bar(vol=5, lu=True), (order("B1", Side.BUY, 1000),), P)
    assert not r.fills
    assert r.rejects[0].reason == RejectReason.LIMIT_UP_NO_FILL
    assert r.rejects[0].attempted_qty == 1000
    assert r.new_state.cash == D("1000000")
    assert not r.new_state.pending_orders


def test_g056_shared_quota_within_bar():
    """bar 内封板侧共享：两单先到先得——总成交 = quota；配额耗尽 ⇒ 后单全拒。"""
    q = seal_quota("S1", "600000", "2026-01-06", 10_000)      # 136
    r = step(fresh_state(), bar(lu=True),
             (order("B1", Side.BUY, 100), order("B2", Side.BUY, 100)), P)
    assert sum(f.qty for f in r.fills) == q                   # 100 + 36
    assert r.fills[0].order_id == "B1" and r.fills[0].qty == 100
    assert r.fills[1].order_id == "B2" and r.fills[1].qty == q - 100
    assert r.rejects[-1].reason == RejectReason.LIMIT_UP_NO_FILL
    # 配额耗尽：第二单全拒（filled=0）
    r2 = step(fresh_state(), bar(lu=True),
              (order("B1", Side.BUY, 1000), order("B2", Side.BUY, 1000)), P)
    assert r2.fills[0].qty == q
    assert r2.rejects[-1].attempted_qty == 1000 and r2.rejects[-1].filled_qty == 0


def test_g056_fok_all_or_none_on_seal():
    """FOK：配额 136 < 2000 ⇒ NOT_FOK 全单取消（⛔ 部分成交）。"""
    r = step(fresh_state(), bar(lu=True), (order("F1", Side.BUY, 2000, tif=Tif.FOK),), P)
    assert not r.fills and r.new_state.cash == D("1000000")
    assert r.rejects[0].reason == RejectReason.NOT_FOK


def test_g056_ioc_partial_on_seal():
    """IOC：配额内立即成交 + 剩余取消（NOT_IOC_REMAINDER——attempted/filled 落账）。"""
    q = seal_quota("S1", "600000", "2026-01-06", 10_000)
    r = step(fresh_state(), bar(lu=True), (order("I1", Side.BUY, 2000, tif=Tif.IOC),), P)
    assert r.fills[0].qty == q
    assert r.rejects[0].reason == RejectReason.NOT_IOC_REMAINDER
    assert r.rejects[0].attempted_qty == 2000 - q and r.rejects[0].filled_qty == q


def test_g056_gtc_remainder_requeues_and_fills_next_bar():
    """GTC：配额成交 + 剩余续挂 → 次日开板 bar 剩余全额成交（挂单跨 bar 存活；
    卖侧 odd_lot_sell_ok ⇒ 非整手剩余 969 可卖——制度面 ⛔ 拦）。"""
    q = seal_quota("S1", "600000", "2026-01-07", 10_000)      # 31（ld bar）
    st0 = step(fresh_state(), bar(), (order("B0", Side.BUY, 1000),), P).new_state
    r = step(st0, bar(ts="2026-01-07", ld=True),
             (order("S1", Side.SELL, 1000, tif=Tif.GTC),), P)
    assert r.fills[0].qty == q
    assert r.fills[0].price == D("10.20")               # 封板成交价 = close
    assert r.new_state.pending_orders[0].qty == 1000 - q     # 969 续挂
    r2 = step(r.new_state, bar(ts="2026-01-08", o="10.10", h="10.40", l="9.90",
                               c="10.20", vol=100_000), (), P)
    assert len(r2.fills) == 1 and r2.fills[0].qty == 1000 - q
    assert r2.fills[0].price == D("10.10")              # 次日 open
    assert not r2.new_state.pending_orders


def test_g056_day_remainder_seal_reason():
    """DAY：剩余落封板侧 reason（LIMIT_UP_NO_FILL——「剩余因封单未成交」直读语义
    ⛔ EXPIRED_DAY 含混）；⛔ 续挂。"""
    q = seal_quota("S1", "600000", "2026-01-06", 10_000)
    r = step(fresh_state(), bar(lu=True), (order("D1", Side.BUY, 1000),), P)
    assert r.fills[0].qty == q
    assert r.rejects[0].reason == RejectReason.LIMIT_UP_NO_FILL
    assert r.rejects[0].attempted_qty == 1000 - q and r.rejects[0].filled_qty == q
    assert not r.new_state.pending_orders
