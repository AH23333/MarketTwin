# tests/api/test_g194_b297_account_pricing.py —— G194 账户游戏日盯市棘轮（B297/D297）
# 背景（B285 观察项①）：/account 净值原沿用 last_price（上次成交/推进价），
# 前端却标注「按游戏日定价」——持仓当日无动作时是旧价。修法：GET account 对
# 全部多/空持仓取 ≤ last_action_date 的最近收盘（事件季 es 同源），并回传
# pricing_basis（GAME_DAY_CLOSE / LAST_KNOWN）+ pricing_as_of 诚实标注。
# 判据：① 游标推进到 01-07 而 last_price 仍 11 时，账户按 12 盯市（⛔ 旧价）；
# ② 游标为空 ⇒ LAST_KNOWN + 持久账价（⛔ 假称当日收盘）；③ 源码/前端锚在场。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B297"
SID = "S2026Q1"


def _live_store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, (ts, close) in enumerate([("2026-01-05", 10.0), ("2026-01-06", 11.0),
                                    ("2026-01-07", 12.0)]):
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001", ts=ts,
                         open=D(str(close)), high=D(str(close)), low=D(str(close)),
                         close=D(str(close)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False, limit_up=D("0"),
                         limit_down=D("0"), source_id="witness", as_of=None,
                         ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    db = tmp_path / "g194.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db, secret=SECRET,
                       live_store=_live_store(tmp_path))
    threading.Thread(target=srv_.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _alice_with_position(url):
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + f"/season/{SID}/join", {"player_id": "alice"})[0] == 200
    code, obj = _post(url + f"/season/{SID}/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200, obj
    return obj


def test_g194_1_game_day_close_marks_all_positions(srv):
    """① 游标 01-07、持久 last_price=11 ⇒ 按 01-07 收盘 12 估值。"""
    url, db = srv
    _alice_with_position(url)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE account_states SET last_action_date='2026-01-07'"
                " WHERE season_id=? AND player_id='alice'", (SID,))
    con.commit()
    con.close()
    code, acc = _get(url + f"/season/{SID}/account/alice")
    assert code == 200
    assert acc["pricing_basis"] == "GAME_DAY_CLOSE"
    assert acc["pricing_as_of"] == "2026-01-07"
    # 现金 998894.99 + 100 × 12（修前 last_price=11 ⇒ 999994.99）
    assert D(acc["equity"]) == D("1000094.99")
    assert D(acc["nav"]) == D("1000094.99")


def test_g194_2_empty_cursor_last_known_honest(srv):
    """② 游标为空 ⇒ LAST_KNOWN + 不刷新价格（⛔ 假称 GAME_DAY_CLOSE）。"""
    url, db = srv
    _alice_with_position(url)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE account_states SET last_action_date=''"
                " WHERE season_id=? AND player_id='alice'", (SID,))
    con.commit()
    con.close()
    code, acc = _get(url + f"/season/{SID}/account/alice")
    assert code == 200
    assert acc["pricing_basis"] == "LAST_KNOWN"
    assert acc["pricing_as_of"] is None
    assert D(acc["equity"]) == D("999994.99")


def test_g194_3_frontend_honest_basis_anchor():
    """③ 前端按 pricing_basis 分岔文案 + 类型键在场（旧假标注负锚）。"""
    root = Path(__file__).resolve().parents[2]
    ov = (root / "apps" / "web" / "src" / "panels-overview.ts").read_text(encoding="utf-8")
    types = (root / "apps" / "web" / "src" / "types.ts").read_text(encoding="utf-8")
    assert 'acctNow.pricing_basis === "GAME_DAY_CLOSE"' in ov
    assert "收盘盯市" in ov and "按最近已知价格估值" in ov
    assert 'pricing_basis?: "GAME_DAY_CLOSE" | "LAST_KNOWN"' in types
    assert "按游戏日 ${acctNow.last_action_date} 定价" not in ov
