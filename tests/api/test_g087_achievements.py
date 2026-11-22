# tests/api/test_g087_achievements.py —— G087 成就系统端到端（B172/D183 三检测点接线）
# 判据：first_trade（trade fills 非空 ⇒ achievements 落行 + achieved_at 留档；
#   无成交拒单 ⛔ 授；同季幂等 INSERT OR IGNORE ⛔ 重复行；隐式 mvp-player
#   ⛔ 授——players 无行防线）；first_profit（advance 尾 equity = nav − 负债
#   > 初始资金 100 万 ⇒ 授——_leaderboard_equity 同源口径 ⛔ 第二套 equity；
#   noop 玩家 equity 恰 100 万 ⛔ 授（严格 > 边界）；重复推进幂等）；
#   settle 定版三成就（批量结算尾定版循环：survivor 定版参与者全员 +
#   medalist rank≤3 + tier_legend LEGEND 段位——season_results 定版镜像
#   rank/tier/medal 交叉对拍同源；rank 4 无奖牌 ⛔ 人人有奖；隐式 mvp-player
#   ⛔ 定版授——池 = players ⋈ account_states 内连）；GET /player achievements
#   档案面（跨季全集现读 achieved_at DESC 倒序——名称 = api.achievements 注册表
#   单源；无成就玩家空数组）。
# fixture：3000002 中间 bar 21.5 < 涨停价 22.00（⛔ 封板配额 volume//m ≤ 1000
#   截断重仓——非封板 bar 全额成交 45000 股 ⇒ +15.7% LEGEND 段位锚）。
# 变异候选：_grant_achievement 丢 players 闸 ⇒ MVP 臂红；INSERT OR IGNORE 改
#   INSERT ⇒ 幂等臂红；fills 判据改恒真 ⇒ 拒单臂红；first_profit > 改 >= ⇒
#   noop 边界臂红；settle 丢 rank≤3 闸 ⇒ dave medalist 臂红；tier 阈值漂移 ⇒
#   LEGEND 臂红；档案面丢注册表现读 ⇒ 名称臂红。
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

SECRET = "witness-secret-D183"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 g079 同款（10/11/12）+
    3000002 非封板中间 bar（20/21.5/25——21.5 < 涨停 22.00 ⇒ 重仓全额成交）；
    volume 500000 ⇒ 参与率 cap = 0.10×500000 = 50000 ≥ 重仓 45000（⛔ 1000
    股截断——cap_qty = participation_cap × volume 内核参与上限）+ 封板配额
    quota = volume/m 线性放大（g079 同形 100 股买入仍全额）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 21.5, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=500000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _write_probes(root: Path):
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（leak_clean）。"""
    good = root / "b172-achievements"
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
    """独立复算 settle claim（等权组合两日收益——G078/G079 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g087.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db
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


def _ach(db, pid):
    """DB 白盒现读（achievement_id, season_id, achieved_at）——achieved_at 升序。"""
    con = sqlite3.connect(str(db))
    rows = con.execute(
        "SELECT achievement_id, season_id, achieved_at FROM achievements"
        " WHERE player_id=? ORDER BY achieved_at, achievement_id",
        (pid,)).fetchall()
    con.close()
    return rows


def test_g087_first_trade_on_fill(srv):
    """first_trade：成交 ⇒ 落行留档；无成交拒单 ⛔ 授；同季幂等 ⛔ 重复行；
    隐式 mvp-player ⛔ 授（players 无行防线）；GET /player 档案面（注册表单源
    名称 + 无成就玩家空数组）。"""
    url, db = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    code, rej = _post(url + "/season/S2026Q1/trade/buy",   # DAY 限价不可成交拒单臂
                      {"symbol_id": "3000002", "qty": 100,     # （限价 20 < exec
                       "type": "LIMIT", "limit_price": "20",   # open 21.5 ⇒ 日内
                       "tif": "DAY",                            # 无触发 ⇒ NO_TRIGGER
                       "trade_date": "2026-01-05",              # 零成交拒单 ⛔ 挂起）
                       "player_id": "bob"})
    assert code == 200 and rej["fills"] == [] and rej["rejects"]
    assert _ach(db, "bob") == []                           # 无成交 ⛔ first_trade
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200 and obj["fills"]                    # 首笔成交
    rows = _ach(db, "alice")
    assert [(r[0], r[1]) for r in rows] == [("first_trade", "S2026Q1")]
    assert rows[0][2]                                      # achieved_at 留档
    code, _obj2 = _post(url + "/season/S2026Q1/trade/buy",  # 第二笔成交——幂等
                        {"symbol_id": "3000002", "qty": 100,
                         "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200 and _obj2["fills"]
    assert [(r[0], r[1]) for r in _ach(db, "alice")] == [("first_trade", "S2026Q1")]
    code, _mvp = _post(url + "/season/S2026Q1/trade/buy",  # 隐式缺省路径成交
                       {"symbol_id": "3000001", "qty": 100,
                        "trade_date": "2026-01-05"})
    assert code == 200 and _mvp["fills"]
    assert _ach(db, "mvp-player") == []                    # 无主成就 ⛔ 落行
    code, prof = _get(url + "/player/alice")               # 档案成就面
    assert code == 200
    assert prof["achievements"] == [
        {"achievement_id": "first_trade", "name": "赛季首笔交易",
         "season_id": "S2026Q1", "achieved_at": rows[0][2]}]
    code, prof_bob = _get(url + "/player/bob")             # 无成就玩家空数组
    assert code == 200 and prof_bob["achievements"] == []


def test_g087_first_profit_on_advance(srv):
    """first_profit：advance 尾 equity > 100 万 ⇒ 授（trade 时点 ⛔ 提前授）；
    noop 玩家 equity 恰 100 万 ⛔ 授（严格 > 边界）；重复推进幂等。"""
    url, db = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + "/season/S2026Q1/trade/buy",        # 建仓（exec 11.0）
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert [(r[0], r[1]) for r in _ach(db, "alice")] == [("first_trade", "S2026Q1")]
    code, _adv_bob = _post(url + "/season/S2026Q1/trade/advance",
                           {"trade_date": "2026-01-07", "player_id": "bob"})
    assert code == 200
    assert _ach(db, "bob") == []                           # equity 恰 100 万 ⛔ 授
    code, _adv_alice = _post(url + "/season/S2026Q1/trade/advance",
                             {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200                                     # equity 1000094.99 > 100 万
    got = {(r[0], r[1]) for r in _ach(db, "alice")}
    assert got == {("first_trade", "S2026Q1"), ("first_profit", "S2026Q1")}
    assert len(_ach(db, "alice")) == 2                     # ⛔ 重复行
    code, _again = _post(url + "/season/S2026Q1/trade/advance",  # 重复推进幂等
                         {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200
    assert len(_ach(db, "alice")) == 2                     # PK 幂等（⛔ 双落）


def test_g087_settle_definitive_achievements(srv):
    """settle 定版三成就：survivor 定版参与者全员 + medalist rank≤3（rank 4
    ⛔ 人人有奖）+ tier_legend LEGEND 段位（+15.7% ≥ +10%）；season_results
    定版镜像 rank/tier/medal 交叉对拍；隐式 mvp-player ⛔ 定版授（池内连
    排除）；档案面名称 = 注册表单源 + achieved_at DESC 倒序（first_trade 最早
    ⇒ 末位）。"""
    url, db = srv
    _register_join(url, "alice", "Alice")                  # LEGEND + 金
    _register_join(url, "bob", "Bob")                      # 100 万 noop + 银
    _register_join(url, "carol", "Carol")                  # 100 万 noop + 铜（平局字典序）
    _register_join(url, "dave", "Dave")                    # 借款零计息（D249/MK-04：无游标）⇒ 100 万三平局 + rank 4 无牌
    code, obj = _post(url + "/season/S2026Q1/trade/buy",   # 重仓 45000 股（非封板
                      {"symbol_id": "3000002", "qty": 45000,   # bar 21.5 ⇒ 全额成交）
                       "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200 and obj["fills"]
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 2000, "player_id": "dave"})[0] == 200
    code, _s = _post(url + "/season/S2026Q1/settle",
                     {"client_claim": _expected_metrics()})
    assert code == 200                                     # 批量定版（RUNNING→SETTLED）
    got = {pid: {r[0] for r in _ach(db, pid)}
           for pid in ("alice", "bob", "carol", "dave", "mvp-player")}
    assert got["alice"] == {"first_trade", "survivor", "medalist", "tier_legend"}
    assert got["bob"] == {"survivor", "medalist"}
    assert got["carol"] == {"survivor", "medalist"}
    assert got["dave"] == {"survivor"}                     # rank 4 ⛔ medalist
    assert got["mvp-player"] == set()                      # 隐式无主 ⛔ 定版授
    con = sqlite3.connect(str(db))                         # 定版镜像交叉对拍
    res = {r[0]: (r[1], r[2], r[3]) for r in con.execute(
        "SELECT player_id, final_rank, tier, medal FROM season_results"
        " WHERE season_id='S2026Q1'").fetchall()}
    con.close()
    assert res["alice"] == (1, "LEGEND", "GOLD")
    assert res["bob"] == (2, "STAR", "SILVER")
    assert res["carol"] == (3, "STAR", "BRONZE")
    assert res["dave"] == (4, "STAR", None)                # 1000000 恰 0 含（D249 零计息随动）
    code, prof = _get(url + "/player/alice")               # 档案面（跨季全集）
    assert code == 200
    assert {(a["achievement_id"], a["name"], a["season_id"])
            for a in prof["achievements"]} == {
        ("first_trade", "赛季首笔交易", "S2026Q1"),
        ("survivor", "赛季完成", "S2026Q1"),
        ("medalist", "奖牌得主", "S2026Q1"),
        ("tier_legend", "传奇段位", "S2026Q1")}
    assert prof["achievements"][-1]["achievement_id"] == "first_trade"   # DESC 末位
    code, prof_dave = _get(url + "/player/dave")
    assert code == 200
    assert [a["achievement_id"] for a in prof_dave["achievements"]] == ["survivor"]
