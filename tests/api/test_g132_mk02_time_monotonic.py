# tests/api/test_g132_mk02_time_monotonic.py —— G132 MK-02 撮合时间单调钳制（B230/D236）
# 判据：账户游戏日（last_trade_date）只进不退——历史重放前视套利封死。
# 服务面：旧信号日（exec bar 早于游戏日）⫌ 400 人话拒 + 账户零漂移；同 bar 续单
# 200 放行（多单同信号日既有语义零漂移）；推进日早于游戏日 ⫌ 400（GTC 挂单择
# 已知低价日触发 = 同族重放面）。
# 内核面：旧 bar step ⛔ 倒拨时钟（单调锁）+ ⛔ 提前解锁 T+1（解锁仅新日触发）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from kernel import AccountState, Bar, OrderIntent, OrderType, Side, Tif, step
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D236"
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g132.db",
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


# ---------------- 内核面（单调锁 + T+1 解锁仅新日） ----------------
def _kbar(ts):
    return Bar(symbol_id="600000", ts=ts, open=D("10.00"), high=D("10.50"),
               low=D("9.80"), close=D("10.20"), volume=10_000, halted=False,
               limit_up=False, limit_down=False, adj_factor=D("1"))


def _buy(oid, qty=100):
    return OrderIntent(order_id=oid, symbol_id="600000", side=Side.BUY,
                       type=OrderType.MARKET, qty=qty, tif=Tif.DAY,
                       limit_price=None, stop_price=None)


def test_g132_kernel_clock_never_rewinds():
    """单调锁：step 至 01-07 后再 step 旧 bar（01-05）⇒ last_trade_date 不倒拨。"""
    st0 = AccountState(account_id="A", season_id="S1", cash=D("1000000"))
    r1 = step(st0, _kbar("2026-01-07"), (_buy("B1"),), P)
    assert r1.new_state.last_trade_date == "2026-01-07"
    r2 = step(r1.new_state, _kbar("2026-01-05"), (), P)
    assert r2.new_state.last_trade_date == "2026-01-07"   # ⛔ 倒拨


def test_g132_kernel_old_bar_no_early_t1_unlock():
    """T+1 解锁仅新日触发：买入锁仓后旧 bar step ⛔ 提前解锁；新日才解锁。"""
    st0 = AccountState(account_id="A", season_id="S1", cash=D("1000000"))
    r1 = step(st0, _kbar("2026-01-07"), (_buy("B1"),), P)
    pos = r1.new_state.positions[0]
    assert pos.bought_today == 100 and pos.avail_qty == 0
    r2 = step(r1.new_state, _kbar("2026-01-05"), (), P)   # 旧 bar（原 `≠` 会误解锁）
    pos = r2.new_state.positions[0]
    assert pos.avail_qty == 0 and pos.bought_today == 100   # ⛔ 提前解锁
    r3 = step(r2.new_state, _kbar("2026-01-08"), (), P)   # 新日 ⇒ 解锁
    pos = r3.new_state.positions[0]
    assert pos.avail_qty == 100 and pos.bought_today == 0


# ---------------- 服务面（trade/advance 双端点历史重放闸） ----------------
def test_g132_trade_replay_before_game_day_400(srv):
    """买入（exec 01-06 ⇒ 游戏日 01-06）后旧信号日（exec 01-05 < 游戏日）
    ⇒ 400 历史重放拒 + 账户现金零漂移（前视套利攻击链封死）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert D(obj["cash"]) == D("998894.99")            # exec 01-06 @11.0（G055 同款锚）
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-03"})    # exec = 01-05 @10.0（已知低价）
    assert code == 400 and "历史重放" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("998894.99")   # 账户零漂移


def test_g132_trade_same_exec_bar_ok(srv):
    """同 bar 续单放行：同信号日二单（exec 同 01-06 == 游戏日）⇒ 200——
    多单同信号日既有语义零漂移（闸判 exec bar 而非信号日代理）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200 and len(o2["fills"]) == 1       # 加仓同价续作 ⫌ 拒
    assert D(o2["cash"]) < D(o1["cash"])               # 真成交（非空过）


def test_g132_advance_before_game_day_400(srv):
    """推进重放闸：买入后推进日早于游戏日（01-05 < 01-06）⇒ 400；
    推进日 == 游戏日（同日重复推进）⇒ 200 幂等放行。"""
    code, _ = _post(srv + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-05"})
    assert code == 200
    code, obj = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-05"})
    assert code == 400 and "历史重放" in obj["error"]
    code, obj = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-06"})
    assert code == 200                                 # 同日推进幂等放行
    # B234/MK-05（V-01 同日臂升级——原只断 200 状态码 = 断言过窄：把非幂等效果
    # 钉成「幂等」证人）：效果断言——同日推进 no-op（0 成交 + 现金零漂移）。
    assert obj["fills"] == []                          # ⛔ 同日重撮合
    assert D(obj["cash"]) == D("998894.99")            # 效果零漂移
