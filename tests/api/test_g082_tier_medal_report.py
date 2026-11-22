# tests/api/test_g082_tier_medal_report.py —— G082 段位 + 奖牌 + 成绩单
# （B155/D176 三期刀一——缺口 d 一刀同批：question 三拍板②③）。
# 判据：① 段位表（拍板②——绝对收益四档）：_tier_for 白盒边界（恰 +10% LEGEND/
# +10% 下探 STAR/恰 0 STAR/0 下探 STEADY/恰 −10% STEADY/−10% 下探 APPRENTICE
# 兜底）+ e2e 定版落表（结算时定段——alice STAR/bob STAR/carol STEADY +
# mvp-player ⛔ 列 + created_at = settled_at 维持）；阈值定版语义（后改 ⛔ 改
# 历史段位——tier 落表存档非现算）。
# ② 奖牌（拍板③——相对竞技面）：_medal_for 白盒（1/2/3 金银铜/4 无牌）+
# e2e 四玩家（rank1 GOLD/rank2 SILVER/rank3 BRONZE/rank4 ⛔ 牌）+ 平局
# 字典序进 rank/medal（carol/dave 同 equity ⇒ carol 3 dave 4）。
# ③ GET /season/{sid}/report 成绩单（⛔ secret——leaderboard/status 同款公开
# 语义）：SETTLED 200 全口径（entries 按 rank 排序 + rank/tier/medal/equity/
# return/display_name + tiers 分布计数 + return = equity/初始资金 − 1 Decimal
# str D20）+ ARCHIVED 后仍 200（读面 ⛾ 闸——历史可查）+ RUNNING/无行隐式
# RUNNING/坏 sid 拒 400 成绩单闸门（单结算 ⛔ 定版 D175 ③ 同族 ⛔ 假成绩单）。
# ④ GET /player 档案 additive：定版条目 tier/medal 键（D171 ③ 奖牌留档累积）
# + 未定版条目无 tier/medal 键 + 无牌玩家（rank 4）有 tier 无 medal。
# ⑤ B155 前 NULL 行容忍：旧定版行（tier/medal NULL——B154 形态直插）档案/
# report 如实缺键 ⛔ 补评（阈值定版语义）+ 单结算 ⛔ 定版维持（season_results
# 零行）+ settle 响应形状零漂移（players 条目 ⛔ tier/medal——响应面 ⛔ 本刀
# 扩展）。
# 拒面：400（坏 sid/RUNNING/无行——成绩单闸门）。
# 变异候选：_TIERS 阈值漂移（0.10→0.05）⇒ 白盒边界臂红；tier 现算非落表
# （report 现算 _tier_for(equity)）⇒ NULL 行容忍臂红（旧行 ⛔ 补评）；medal
# 人人有奖（rank>3 也发）⇒ rank4 无牌臂红；medal 错序（1→BRONZE）⇒ 金银铜
# 臂红；report RUNNING 可读（漏闸门）⇒ 成绩单闸门臂红；report 依赖 secret
# ⇒ 公开语义臂红；tiers 恒空/现算（⛔ 落表计数）⇒ 分布臂红；平局字典序丢失
# （dave 3 carol 4）⇒ 字典序臂红；档案未定版条目虚报 tier ⇒ 未定版臂红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import _medal_for, _tier_for, make_server

SECRET = "witness-secret-D176"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（齐格——建仓/定价臂）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]}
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
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（leak_clean）。"""
    good = root / "b155-tier-medal"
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
    """独立复算 settle claim（等权组合两日收益——G078/G079/G080/G081 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g082.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db, tmp_path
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


def test_g082_tier_table_and_frozen_tiers(srv):
    """段位主臂：_tier_for 白盒四档边界（恰阈值含/下探排）+ e2e 定版落表
    tier（结算时定段）+ mvp ⛔ 列 + created_at = settled_at 维持。"""
    url, db, _ = srv
    assert _tier_for(D("1100000")) == "LEGEND"                  # 恰 +10%（含）
    assert _tier_for(D("1099999.99")) == "STAR"                 # +10% 下探
    assert _tier_for(D("1000000")) == "STAR"                    # 恰 0（含）
    assert _tier_for(D("999999.99")) == "STEADY"                # 0 下探
    assert _tier_for(D("900000")) == "STEADY"                   # 恰 −10%（含）
    assert _tier_for(D("899999.99")) == "APPRENTICE"            # −10% 下探
    assert _tier_for(D("0")) == "APPRENTICE"                    # 破产兜底档
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    _register_join(url, "carol", "Carol")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "carol"})[0] == 200   # 杠杆玩家
    assert _post(url + "/season/S2026Q1/trade/buy",               # MVP 建仓（⛔ 段位证）
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05"})[0] == 200
    code, _obj = _post(url + "/season/S2026Q1/settle",
                       {"client_claim": _expected_metrics()})
    assert code == 200                                          # 批量收口 → SETTLED
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id, final_rank, equity, tier, created_at"
                       " FROM season_results WHERE season_id='S2026Q1'"
                       " ORDER BY final_rank").fetchall()
    settled_at = con.execute("SELECT settled_at FROM seasons"
                             " WHERE season_id='S2026Q1'").fetchone()[0]
    con.close()
    assert len(rows) == 3
    assert rows[0][0] == "alice" and rows[0][3] == "STAR"       # 1000094.99 → +0.00095
    assert rows[1][0] == "bob" and rows[1][3] == "STAR"         # 1000000 → 恰 0（含）
    assert rows[2][0] == "carol" and rows[2][3] == "STAR"       # 1000000 → 恰 0（含）——D249/MK-04：borrow 无游戏日 ⇒ 零计息（bob 平局字典序后）
    assert "mvp-player" not in [r[0] for r in rows]             # 池口径（D171 ②）
    assert all(r[4] == settled_at for r in rows)                # created_at = settled_at（I4）


def test_g082_medals_gold_silver_bronze(srv):
    """奖牌主臂：_medal_for 白盒（1/2/3 金银铜/4 无牌）+ e2e 四玩家奖牌落表
    （rank1 GOLD/rank2 SILVER/rank3 BRONZE/rank4 ⛔ 牌）+ 平局字典序进
    rank/medal（carol/dave 同 equity ⇒ carol 3 dave 4）+ 无牌玩家档案有
    tier 无 medal。"""
    url, db, _ = srv
    assert _medal_for(1) == "GOLD"
    assert _medal_for(2) == "SILVER"
    assert _medal_for(3) == "BRONZE"
    assert _medal_for(4) is None                                # ⛔ 人人有奖
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    _register_join(url, "carol", "Carol")
    _register_join(url, "dave", "Dave")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "carol"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "dave"})[0] == 200
    code, _obj = _post(url + "/season/S2026Q1/settle",
                       {"client_claim": _expected_metrics()})
    assert code == 200
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id, final_rank, equity, medal"
                       " FROM season_results WHERE season_id='S2026Q1'"
                       " ORDER BY final_rank").fetchall()
    con.close()
    assert [(r[0], r[1]) for r in rows] == [
        ("alice", 1), ("bob", 2), ("carol", 3), ("dave", 4)]    # 平局字典序 c < d
    assert D(rows[2][2]) == D(rows[3][2]) == D("1000000")  # carol/dave 同 equity（D249/MK-04：无游标零计息——bob 三平局字典序 b < c < d）
    assert rows[0][3] == "GOLD" and rows[1][3] == "SILVER"
    assert rows[2][3] == "BRONZE" and rows[3][3] is None        # rank4 ⛔ 牌
    code, pl = _get(url + "/player/dave")                       # 无牌玩家档案
    assert code == 200
    assert pl["seasons"][0]["tier"] == "STAR"                   # tier 仍在（恰 0 含 STAR）
    assert "medal" not in pl["seasons"][0]                      # medal 键省略


def test_g082_report_endpoint(srv):
    """成绩单端点全口径：SETTLED 200（entries 排序/全键/tiers 分布/return
    Decimal 对拍）+ ARCHIVED 后仍 200 + RUNNING/无行/坏 sid 拒 400 成绩单
    闸门 + ⛔ secret（GET 公开语义）。"""
    url, _db, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    _register_join(url, "carol", "Carol")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "carol"})[0] == 200
    code, rej = _get(url + "/season/bad/report")                # 坏 sid
    assert code == 400 and "格式" in rej["error"]
    code, rej = _get(url + "/season/S2026Q1/report")            # 无行隐式 RUNNING
    assert code == 400 and "成绩单闸门" in rej["error"]
    code, rej = _get(url + "/season/S2026Q3/report")            # 无行季
    assert code == 400 and "成绩单闸门" in rej["error"]
    code, _obj = _post(url + "/season/S2026Q1/settle",
                       {"client_claim": _expected_metrics()})
    assert code == 200                                          # 批量收口 → SETTLED
    code, rep = _get(url + "/season/S2026Q1/report")            # ⛔ secret——公开
    assert code == 200
    assert rep["season_id"] == "S2026Q1" and rep["status"] == "SETTLED"
    assert rep["settled_at"] and rep["archived_at"] is None
    assert rep["count"] == 3
    assert rep["tiers"] == {"STAR": 3}                          # 段位分布计数（D249：carol 零计息 1000000 恰 0 → STAR）
    assert [e["rank"] for e in rep["entries"]] == [1, 2, 3]     # 按 final_rank 排序
    e1, e2, e3 = rep["entries"]
    assert e1["player_id"] == "alice" and e1["display_name"] == "Alice"
    assert e1["tier"] == "STAR" and e1["medal"] == "GOLD"
    assert D(e1["equity"]) == D("1000094.99")
    assert D(e1["return"]) == D("0.00009499")                   # equity/100 万 − 1
    assert e2["player_id"] == "bob" and e2["tier"] == "STAR"
    assert e2["medal"] == "SILVER" and D(e2["return"]) == D("0")
    assert e3["player_id"] == "carol" and e3["tier"] == "STAR"
    assert e3["medal"] == "BRONZE"
    assert D(e3["return"]) == D("0")                            # 零计息 ⇒ 恰 0（D249 随动）
    assert _post(url + "/season/S2026Q1/archive", {})[0] == 200
    code, rep2 = _get(url + "/season/S2026Q1/report")           # ARCHIVED 后仍可读
    assert code == 200 and rep2["status"] == "ARCHIVED"
    assert rep2["archived_at"] and rep2["count"] == 3


def test_g082_player_profile_tier_medal(srv):
    """档案 additive 臂：定版条目 tier/medal 键（D171 ③ 奖牌留档累积）+
    未定版条目无 tier/medal 键（⛔ 虚报）+ 定版前后对拍。"""
    url, _db, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    code, pl = _get(url + "/player/alice")                      # 未定版（未结算）
    assert code == 200
    q1 = pl["seasons"][0]
    assert q1["results_frozen"] is False
    assert "rank" not in q1 and "tier" not in q1 and "medal" not in q1
    code, _obj = _post(url + "/season/S2026Q1/settle",
                       {"client_claim": _expected_metrics()})
    assert code == 200                                          # 批量收口 → 定版
    code, pl = _get(url + "/player/alice")
    q1 = pl["seasons"][0]
    assert q1["results_frozen"] is True
    assert q1["rank"] == 1 and D(q1["equity"]) == D("1000000")
    assert q1["tier"] == "STAR" and q1["medal"] == "GOLD"       # 平局字典序 alice 1
    code, plb = _get(url + "/player/bob")
    q1b = plb["seasons"][0]
    assert q1b["rank"] == 2 and q1b["tier"] == "STAR"
    assert q1b["medal"] == "SILVER"


def test_g082_single_settle_no_freeze_and_old_null_rows(srv):
    """单结算 ⛔ 定版维持（season_results 零行）+ B155 前 NULL 定版行容忍
    （档案/report 如实缺 tier/medal 键 ⛔ 补评——阈值定版语义）+ settle 响应
    形状零漂移（players 条目 ⛔ tier/medal——响应面 ⛔ 本刀扩展）。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    code, s = _post(url + "/season/S2026Q1/settle",
                    {"player_id": "alice",
                     "client_claim": _expected_metrics()})
    assert code == 200                                          # 单结算（RUNNING 维持）
    assert "players" in s and "alice" in s["players"]           # 响应形状零漂移
    assert "tier" not in s["players"]["alice"]
    assert "medal" not in s["players"]["alice"]
    con = sqlite3.connect(str(db))
    assert con.execute("SELECT COUNT(*) FROM season_results").fetchone()[0] == 0
    # B155 前定版行直插（B154 形态——tier/medal NULL 如实）
    con.execute("INSERT OR REPLACE INTO seasons"
                " (season_id, status, opened_at, settled_at, archived_at)"
                " VALUES ('S2026Q1','SETTLED',NULL,'2026-01-07T00:00:00+00:00',NULL)")
    con.execute("INSERT OR REPLACE INTO season_results"
                " (season_id, player_id, final_rank, equity, created_at)"
                " VALUES ('S2026Q1','bob',1,'1000000','2026-01-07T00:00:00+00:00')")
    con.commit()
    con.close()
    code, pl = _get(url + "/player/bob")                        # 档案 NULL 容忍
    assert code == 200
    q1 = pl["seasons"][0]
    assert q1["results_frozen"] is True and q1["rank"] == 1
    assert "tier" not in q1 and "medal" not in q1               # ⛔ 补评
    code, rep = _get(url + "/season/S2026Q1/report")            # report NULL 容忍
    assert code == 200 and rep["count"] == 1
    e = rep["entries"][0]
    assert e["player_id"] == "bob" and e["rank"] == 1
    assert D(e["return"]) == D("0")
    assert "tier" not in e and "medal" not in e                 # ⛔ 补评
    assert rep["tiers"] == {}                                   # 空分布如实
