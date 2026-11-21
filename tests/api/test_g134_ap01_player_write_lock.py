# tests/api/test_g134_ap01_player_write_lock.py —— G134 AP-01 per-player 写锁（B232/D238）
# 判据：ThreadingHTTPServer 下同玩家并发 RMW（load→mutate→save）串行化——
# ⛔ last-writer-wins 整行覆写吞交易（zcode-found S1 AP-01）。五臂：
# ① 同玩家并发异 order_id 双买 ⇒ 两笔全持久化（无锁 = 后写覆写前写吞一笔）
# ② 白盒锁注册表（trade 后 (sid,pid) 键在位 + 同键恒同 RLock 对象——拆锁变异红）
# ③ per-player 粒度（持异玩家锁 ⇒ MVP trade 照常 200——异玩家 ⛔ 互阻）
# ④ 持锁阻塞实锤（持 MVP 锁 ⇒ trade 阻塞；release 后完成 200——锁真接线）
# ⑤ loan 同锁面（持 MVP 锁 ⇒ borrow 阻塞；release 后完成——跨端点共享注册表）
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D238"
P = cn_a_profile()


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14（每日 o=h=l=c）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, day in enumerate(["2026-01-05", "2026-01-06", "2026-01-07",
                             "2026-01-08", "2026-01-09"]):
        c = 10.0 + i
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts=day, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g134.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# ---------------- 五臂（全服务面——per-player 写锁接线） ----------------
def test_g134_concurrent_distinct_buys_both_persisted(srv, tmp_path):
    """① 同玩家并发异 order_id 双买全持久化：双线程 Barrier 同时 POST——
    per-player 锁串行化 ⇒ 两笔独立成交落库（双扣款 + 持仓 200）；
    无锁 last-writer-wins = 整行覆写吞一笔（持仓 100——本臂即红）。
    终态断言走 DB 直读（持久化面——后写覆写前写正是落库层吞单）。"""
    import sqlite3
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    out = {}
    bar = threading.Barrier(2)

    def _fire(tag, oid):
        bar.wait()
        out[tag] = _post(srv + "/season/S2026Q1/trade/buy",
                         {"symbol_id": "3000001", "qty": 100,
                          "trade_date": "2026-01-05", "order_id": oid})

    ts = [threading.Thread(target=_fire, args=(1, "D1")),
          threading.Thread(target=_fire, args=(2, "D2"))]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)
    (c1, o1), (c2, o2) = out[1], out[2]
    assert c1 == 200 and c2 == 200
    assert len(o1["fills"]) == 1 and len(o2["fills"]) == 1   # 双成交（⛔ 吞单）
    assert {D(o1["cash"]), D(o2["cash"])} == \
        {D("998894.99"), D("997789.98")}    # 串行化：次者基于前者后状态续扣
    con = sqlite3.connect(str(tmp_path / "g134.db"))
    _ensure_schema(con)
    row = con.execute("SELECT cash, positions FROM account_states"
                      " WHERE season_id=? AND player_id=?",
                      ("S2026Q1", MVP_ACCOUNT_ID)).fetchone()
    con.close()
    assert row is not None
    assert D(row[0]) == D("997789.98")      # 两笔全持久化（G133 现金锚 ×2）
    assert sum(int(p["qty"]) for p in json.loads(row[1])) == 200   # 持仓 200（⛔ 100 吞单）


def test_g134_lock_registry_whitebox(srv):
    """② 白盒锁注册表：trade 后 (sid, MVP) 键在位 + _player_lock 同键恒同
    RLock 对象（注册表 = 跨端点锁接线锚——拆锁变异注册表空本臂红）。"""
    from api.server import MVP_ACCOUNT_ID, _PLAYER_LOCKS, _player_lock
    code, o = _post(srv + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-05"})
    assert code == 200 and len(o["fills"]) == 1
    assert ("S2026Q1", MVP_ACCOUNT_ID) in _PLAYER_LOCKS
    assert _player_lock("S2026Q1", MVP_ACCOUNT_ID) is \
        _PLAYER_LOCKS[("S2026Q1", MVP_ACCOUNT_ID)]   # 同键恒同锁对象


def test_g134_per_player_granularity(srv):
    """③ per-player 粒度：持异玩家 (S2026Q1, other-player) 锁 ⇒ MVP trade
    照常 200（玩家级锁——异玩家并发 ⛔ 互阻；全局锁变异本臂红——POST 阻塞
    5s 超时即爆）。"""
    from api.server import _player_lock
    lk = _player_lock("S2026Q1", "other-player")
    lk.acquire()
    try:
        code, o = _post(srv + "/season/S2026Q1/trade/buy",
                        {"symbol_id": "3000001", "qty": 100,
                         "trade_date": "2026-01-05"})
        assert code == 200 and len(o["fills"]) == 1   # 异玩家锁 ⛔ 互阻
    finally:
        lk.release()


def test_g134_held_lock_blocks_trade_until_release(srv):
    """④ 持锁阻塞实锤：持 MVP 锁 ⇒ trade POST 阻塞（1.5s 未完）；release ⇒
    完成 200（锁真接线——无锁变异本臂红：POST 即完 ⇒ is_alive 断言爆）。"""
    from api.server import MVP_ACCOUNT_ID, _player_lock
    lk = _player_lock("S2026Q1", MVP_ACCOUNT_ID)
    lk.acquire()
    out = []

    def _fire():
        out.append(_post(srv + "/season/S2026Q1/trade/buy",
                         {"symbol_id": "3000001", "qty": 100,
                          "trade_date": "2026-01-05"}))

    th = threading.Thread(target=_fire, daemon=True)
    th.start()
    th.join(timeout=1.5)
    assert th.is_alive()                     # 阻塞中（per-player 锁在位）
    lk.release()
    th.join(timeout=5)
    assert not th.is_alive() and out and out[0][0] == 200   # release 后完成
    assert len(out[0][1]["fills"]) == 1


def test_g134_loan_shares_player_lock(srv):
    """⑤ loan 同锁面：持 MVP 锁 ⇒ borrow 阻塞；release ⇒ 完成 200——
    跨端点共享注册表（trade/loan 同 (sid,pid) 锁——D238 五面单注册表）。"""
    from api.server import MVP_ACCOUNT_ID, _player_lock
    lk = _player_lock("S2026Q1", MVP_ACCOUNT_ID)
    lk.acquire()
    out = []

    def _fire():
        out.append(_post(srv + "/season/S2026Q1/loan/borrow",
                         {"amount": 10000}))

    th = threading.Thread(target=_fire, daemon=True)
    th.start()
    th.join(timeout=1.5)
    assert th.is_alive()                     # borrow 阻塞（loan 同锁面）
    lk.release()
    th.join(timeout=5)
    assert not th.is_alive() and out and out[0][0] == 200   # release 后完成
    assert D(out[0][1]["cash"]) == D("1010000")   # 借款 10000 到账
