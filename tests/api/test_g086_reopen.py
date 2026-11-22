# tests/api/test_g086_reopen.py —— G086 赛季一键续开（B171/D182 游戏系统续期序二）。
# 判据：① POST /season/{sid}/reopen（secret 闸 + SEASON_RE）：老季 sid → 新季
# sid 季度自动推导（_next_season_id——S2026Q1→S2026Q2；Q4→次年 Q1）+ 新季 open
# （opened_at 服务端权威 I4——open 端点同族）+ 真玩家批量 join 承接（carry_over_
# players 缺省 True——初始资金新发 cash 100 万 join 同源 ⛔ 双发幂等闸）。
# ② 老季闸 = 仅 SETTLED/ARCHIVED 可续开（RUNNING/无行隐式 RUNNING 拒 400——
# 未收口季 ⛔ 续开）；新季闸 = 新季已 SETTLED/ARCHIVED 拒 400（跳跃两季 ⛔——
# 逐季 reopen）。
# ③ 系统 bot 不承接（bots.is_system_bot 单源——bots 表 per-season 新季无行
# ⛔ 回合行动；玩家可再 spawn bot_id 续号幂等 D181）；隐式 mvp-player ⛔ players
# 行天然不列。
# 拒面：400（坏 sid/老季 RUNNING/跳跃两季/carry_over_players 非布尔）、401（缺
# secret）。
# 变异候选：老季未 settle 即可续开 ⇒ 闸臂红；新季跳跃两季放行 ⇒ 跳跃闸臂红；
# reopen 双发初始资金 ⇒ 幂等臂红；bot 混入 carried_over ⇒ bot 排除臂红；
# Q4→S2026Q5（⛔ 存在）⇒ 推导臂红。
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

SECRET = "witness-secret-D182"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（定价面——settle/
    新季 join 承接后交易面可用性证人）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 23.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=10000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _write_probes(root: Path):
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（G081/G085 同款）。"""
    good = root / "b171-reopen"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-06", "close": "10.0"},
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-07", "close": "11.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-06", "close": "20.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-07", "close": "22.0"},
        ],
        "reveal_schedule": [["2026-01-06", 1]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "brute_force_guard_clean": True}),
                                      encoding="utf-8")


def _expected_metrics():
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g086.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db, tmp_path, st
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _register_join(url, pid, name, sid="S2026Q1"):
    assert _post(url + "/player/register",
                 {"player_id": pid, "display_name": name})[0] == 200
    assert _post(url + f"/season/{sid}/join", {"player_id": pid})[0] == 200


def _set_settled(db, sid):
    """手插 SETTLED 状态（闸只读状态面——跳过全 settle 管线的轻量臂）。"""
    con = sqlite3.connect(str(db))
    con.execute("UPDATE seasons SET status='SETTLED', settled_at=?"
                " WHERE season_id=?",
                (dt.datetime.now(dt.timezone.utc).isoformat(), sid))
    con.commit()
    con.close()


def test_g086_reopen_main_carry_over(srv):
    """主臂：settle 收口 → reopen ⇒ 新季 S2026Q2 自动推导 + RUNNING + 真玩家
    批量 join 承接（初始资金新发 cash 100 万）+ 老季 SETTLED 不变 + 承接后
    join 幂等。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200   # 批量收口
    code, obj = _post(url + "/season/S2026Q1/reopen", {})
    assert code == 200 and obj["idempotent"] is False
    assert obj["old_season_id"] == "S2026Q1"
    assert obj["new_season_id"] == "S2026Q2"                # 季度自动推导
    assert obj["status"] == "RUNNING" and obj["opened_at"]
    assert obj["carried_over"] == ["alice", "bob"]          # 真玩家批量承接
    con = sqlite3.connect(str(db))
    old = con.execute("SELECT status FROM seasons"
                      " WHERE season_id='S2026Q1'").fetchone()[0]
    rows = con.execute("SELECT player_id, cash FROM account_states"
                       " WHERE season_id='S2026Q2' ORDER BY player_id").fetchall()
    con.close()
    assert old == "SETTLED"                                 # 老季状态不变
    assert [(r[0], D(r[1])) for r in rows] == [
        ("alice", D("1000000")), ("bob", D("1000000"))]     # 初始资金新发
    code, j = _post(url + "/season/S2026Q2/join", {"player_id": "alice"})
    assert code == 200 and j["idempotent"] is True          # 承接后 join 幂等


def test_g086_reopen_idempotent_no_double_cash(srv):
    """幂等臂：重复 reopen ⇒ idempotent True + opened_at ⛔ 重写漂移 +
    carried_over 空（已承接跳过——account_states 单行 ⛔ 初始资金双发）。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    _, first = _post(url + "/season/S2026Q1/reopen", {})
    code, second = _post(url + "/season/S2026Q1/reopen", {})
    assert code == 200 and second["idempotent"] is True
    assert second["opened_at"] == first["opened_at"]        # ⛔ 重写漂移
    assert second["carried_over"] == []                     # 已承接跳过
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id, cash FROM account_states"
                       " WHERE season_id='S2026Q2' AND player_id='alice'"
                       ).fetchall()
    con.close()
    assert len(rows) == 1 and D(rows[0][1]) == D("1000000")   # ⛔ 双发


def test_g086_reopen_bot_not_carried(srv):
    """bot 排除臂：系统 bot ⛔ carried_over（bots 表 per-season——新季无行
    ⛔ 回合行动）+ 真玩家照常承接。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "momentum", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    code, obj = _post(url + "/season/S2026Q1/reopen", {})
    assert code == 200
    assert obj["carried_over"] == ["alice"]                 # bot 排除
    con = sqlite3.connect(str(db))
    bot_rows = con.execute(
        "SELECT COUNT(*) FROM account_states WHERE season_id='S2026Q2'"
        " AND player_id='bot-momentum-01'").fetchone()[0]
    con.close()
    assert bot_rows == 0                                    # 新季无 bot 行


def test_g086_reopen_q4_boundary(srv):
    """Q4 边界臂：S2026Q4 → S2027Q1（Q4→次年 Q1 推导——⛔ S2026Q5 虚构季）。"""
    url, _, _, _st = srv
    assert _post(url + "/season/S2026Q4/open", {})[0] == 200
    code, obj = _post(url + "/season/S2026Q4/reopen", {})
    assert code == 400                                      # RUNNING ⛔ 续开（先收口）
    db = srv[1]
    _set_settled(db, "S2026Q4")
    code, obj = _post(url + "/season/S2026Q4/reopen", {})
    assert code == 200 and obj["new_season_id"] == "S2027Q1"   # 次年 Q1
    assert obj["carried_over"] == []                        # 无玩家季


def test_g086_reopen_gates(srv, tmp_path):
    """拒面臂：401（缺 secret）/ 400（坏 sid/老季 RUNNING（显式+无行隐式）/跳跃
    两季/carry_over_players 非布尔）。"""
    url, db, _, _st = srv
    assert _post(url + "/season/S2026Q1/reopen", {}, secret=None)[0] == 401
    assert _post(url + "/season/bad/reopen", {})[0] == 400
    code, e = _post(url + "/season/S2026Q1/reopen", {})
    assert code == 400 and "RUNNING" in e["error"] and "续开闸门" in e["error"]
    assert _post(url + "/season/S2029Q1/open", {})[0] == 200   # 无行隐式 RUNNING 季
    code, e = _post(url + "/season/S2029Q1/reopen", {})
    assert code == 400 and "RUNNING" in e["error"]
    code, e = _post(url + "/season/S2026Q1/reopen",
                    {"carry_over_players": "yes"})
    assert code == 400 and "carry_over_players" in e["error"]
    # 跳跃两季：老季 S2026Q1 SETTLED + 新季 S2026Q2 已 SETTLED ⇒ 逐季闸拒
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    assert _post(url + "/season/S2026Q2/open", {})[0] == 200
    _set_settled(db, "S2026Q2")
    code, e = _post(url + "/season/S2026Q1/reopen", {})
    assert code == 400 and "跳跃闸门" in e["error"]
