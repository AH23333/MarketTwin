# tests/api/test_g085_bots.py —— G085 AI 机器人玩家（B170/D181 游戏系统续期序一）。
# 判据：① spawn 端点 POST /season/{sid}/bots（secret + strategy/count/symbols
# 校验）：bot = players 普通行（bot-{strategy}-{nn} 前缀约定 ⛔ 新列零迁移）+
# join 同源初始资金（cash 100 万 D102/D173）+ bots 表行（universe/last_act_date
# 幂等闸）；缺省 universe = live_store LIVE 盘字典序前 8（list_symbols B170 新
# 读面）。
# ② 回合行动挂 advance 尾（_bots_turn——请求驱动回合 I4/I2 ⛔ 后台自动推进）：
# 人类推进 = 全场回合；信号面 ≤ adv_day-1（G019/D103 次日 open 同款——advance
# 日 bar 撮合 = 信号日次日成交）；last_act_date 逐 bot 幂等闸（同日重复推进
# ⛔ 双行动双扣款）。
# ③ 真玩家池自动兼容：leaderboard/rank/settle 含 bot（D171 ②「rank 面升级真
# 玩家池」延伸——单玩家也有对手）。
# 拒面：400（坏 sid/坏 strategy/count 0/9/坏 symbols/空 universe/非 RUNNING）、
# 401（缺 secret）、503（live_store None）。
# 变异候选：spawn 双发初始资金 ⇒ 幂等臂红；回合同日双行动 ⇒ 幂等闸臂红；bot
# 用信号日当根 bar 成交 ⇒ 前视臂红（G019）；random 无 seed ⇒ 确定性臂红（I2）；
# bot ⛔ 入 leaderboard/settle 池 ⇒ 真玩家池臂红。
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

SECRET = "witness-secret-D181"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（齐格——建仓/
    回合/定价臂；3000002 涨势强 = momentum top 证人）。"""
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
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（G081 同款）。"""
    good = root / "b170-bots"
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
    db = tmp_path / "g085.db"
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


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _register_join(url, pid, name, sid="S2026Q1"):
    assert _post(url + "/player/register",
                 {"player_id": pid, "display_name": name})[0] == 200
    assert _post(url + f"/season/{sid}/join", {"player_id": pid})[0] == 200


def test_g085_spawn_and_turn_momentum(srv):
    """spawn + 回合主臂：momentum bot 首回合买入 top（3000002 涨势强——信号面
    ≤ adv_day-1 的 5 根内收益最高）+ advance 日 bar open 成交（次日 open 语义
    G019 同款）+ 人类推进 = 全场回合 + 响应 bots 摘要。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    code, obj = _post(url + "/season/S2026Q1/bots",
                      {"strategy": "momentum", "count": 1,
                       "symbols": ["3000001", "3000002"]})
    assert code == 200 and obj["idempotent"] is False
    assert obj["universe"] == ["3000001", "3000002"]
    b = obj["bots"][0]
    assert b["bot_id"] == "bot-momentum-01" and b["strategy"] == "momentum"
    con = sqlite3.connect(str(db))
    row = con.execute("SELECT cash FROM account_states"
                      " WHERE season_id='S2026Q1' AND player_id='bot-momentum-01'"
                      ).fetchone()
    con.close()
    assert row is not None and D(row[0]) == D("1000000")   # join 同源初始资金
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200
    assert len(adv["bots"]) == 1
    bot = adv["bots"][0]
    assert bot["bot_id"] == "bot-momentum-01" and bot["fills"]
    f = bot["fills"][0]
    assert f["symbol_id"] == "3000002"                    # momentum top（2 日涨势 15% > 10%）
    assert f["price"] == "25.00"                          # 2026-01-07 bar open（money 2dp）
    assert int(f["qty"]) == 1000                          # participation_cap 0.10×volume 部分成交
    assert D(bot["cash"]) < D("1000000")                  # 建仓扣款实锤


def test_g085_spawn_idempotent_no_double_cash(srv):
    """spawn 幂等臂：重复 spawn 同参 ⇒ idempotent True + 初始资金 ⛔ 双发
    （account_states 单行 cash 不变）+ bots 表单行。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    body = {"strategy": "buyhold", "count": 1,
            "symbols": ["3000001", "3000002"]}
    assert _post(url + "/season/S2026Q1/bots", body)[0] == 200
    code, obj = _post(url + "/season/S2026Q1/bots", body)   # 重复 spawn
    assert code == 200 and obj["idempotent"] is True
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id, cash FROM account_states"
                       " WHERE player_id='bot-buyhold-01'").fetchall()
    bots_rows = con.execute("SELECT COUNT(*) FROM bots").fetchone()[0]
    con.close()
    assert len(rows) == 1 and D(rows[0][1]) == D("1000000")   # ⛔ 双发
    assert bots_rows == 1                                     # bots 单行


def test_g085_turn_same_day_idempotent_gate(srv):
    """回合幂等闸臂：同日重复 advance ⇒ bot ⛔ 二次行动（last_act_date 闸——
    响应 bots 空 + bot cash 零漂移）。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "momentum", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-06", "player_id": "alice"})[0] == 200
    con = sqlite3.connect(str(db))
    cash1 = con.execute("SELECT cash FROM account_states"
                        " WHERE player_id='bot-momentum-01'").fetchone()[0]
    con.close()
    code, adv2 = _post(url + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 200 and adv2["bots"] == []             # 同日 ⛔ 二次行动
    con = sqlite3.connect(str(db))
    cash2 = con.execute("SELECT cash FROM account_states"
                        " WHERE player_id='bot-momentum-01'").fetchone()[0]
    con.close()
    assert cash1 == cash2                                 # cash 零漂移


def test_g085_bots_in_leaderboard_and_settle_pool(srv):
    """真玩家池臂：leaderboard 含 bot（运行时现算——D171 ②语义不变）+ 批量
    settle 定版池 bot 排除（B272/D276 GP-06：系统 bot ⛔ season_results——
    固定策略 ⛔ 挤占人类名次/奖牌/成就；运行时榜含 bot / 定版池不含两语义
    有意并行——G172 ① 同源咬点）。"""
    url, db, _, _st = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "buyhold", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-06", "player_id": "alice"})[0] == 200
    code, lb = _get(url + "/season/S2026Q1/leaderboard")
    assert code == 200
    pids = [e["player_id"] for e in lb["entries"]]
    assert "bot-buyhold-01" in pids and "alice" in pids    # 运行时池含 bot
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200   # 批量收口
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id FROM season_results"
                       " WHERE season_id='S2026Q1' ORDER BY final_rank").fetchall()
    con.close()
    settled = {r[0] for r in rows}
    assert settled == {"alice"}, "GP-06：定版池排除系统 bot（运行时榜语义不变）"


def test_g085_spawn_gates(srv, tmp_path):
    """拒面臂：401（缺 secret）/ 400（坏 sid/坏 strategy/count 0/9/坏 symbols/
    非 RUNNING 季）/ 503（live_store None——universe 现读需要）。"""
    url, _, _, _st = srv
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "momentum"}, secret=None)[0] == 401
    assert _post(url + "/season/bad/bots", {"strategy": "momentum"})[0] == 400
    code, e = _post(url + "/season/S2026Q1/bots", {"strategy": "oracle"})
    assert code == 400 and "strategy ⛔ oracle" in e["error"]
    code, e = _post(url + "/season/S2026Q1/bots", {"count": 0})
    assert code == 400 and "count ⛔ 0" in e["error"]
    code, e = _post(url + "/season/S2026Q1/bots", {"count": 9})
    assert code == 400 and "count ⛔ 9" in e["error"]
    code, e = _post(url + "/season/S2026Q1/bots",
                    {"symbols": []})
    assert code == 400 and "symbols ⛔" in e["error"]
    code, e = _post(url + "/season/S2026Q1/bots",
                    {"symbols": ["3000001"] * 25})
    assert code == 400 and "symbols ⛔" in e["error"]
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200   # SETTLED
    code, e = _post(url + "/season/S2026Q1/bots", {"strategy": "momentum"})
    assert code == 400 and "SETTLED" in e["error"] and "入季闸门" in e["error"]
    srv2 = make_server(probes_root=tmp_path,
                       db_path=tmp_path / "g085-nols.db",
                       secret=SECRET, live_store=None)
    th = threading.Thread(target=srv2.serve_forever, daemon=True)
    th.start()
    url2 = f"http://127.0.0.1:{srv2.server_address[1]}"
    try:
        code, e = _post(url2 + "/season/S2026Q1/bots", {"strategy": "momentum"})
        assert code == 503 and "live_store" in e["error"]
    finally:
        srv2.shutdown()
