# tests/api/test_g081_season_cycle.py —— G081 赛季循环 + 历史归档
# （B154/D175 二期刀一——缺口 c 一刀同批：question 三拍板①）。
# 判据：① 手动归档端点 POST /season/{sid}/archive（拍板②——显式操作无隐式
# 副作用 K016 族防线）：仅 SETTLED 可归档（RUNNING/无行隐式 RUNNING 拒 400
# 归档闸门）；ARCHIVED 幂等 200（archived_at ⛔ 重写漂移——open 幂等同族）；
# 归档后写面全闸拒（trade/advance/settle/open D172 族）+ 读面 ⛔ 闸
# （leaderboard/player 历史可查——D174 读面语义）。
# ② 战绩定版落表（拍板③）：settle 批量尾部 leaderboard 定版镜像（players ⋈
# account_states 内连——mvp-player ⛔ 列；equity 降序 + 平局 player_id 字典序
# I2 同构 D174）；created_at = settled_at 同刻（I4）；历史可查 ⛔ live_store
# 依赖（None ⇒ nav() 持久化价/成本估兜底——_leaderboard_equity D175 容忍）；
# 单结算 ⛔ 定版（无批量尾部无定版——拍板③「settle 批量尾部」语义）；
# leaderboard 运行时现算语义 D174 不变（两语义有意并行）。
# ③ GET /seasons 赛季列表（历史赛季可查）：seasons 全量 season_id 字典序 +
# 入季数/定版数计数；仅显式落行季（无行隐式 RUNNING D172 ② ⛔ 虚构行）；
# ⛔ secret（status 同款公开语义）。
# ④ GET /player/{pid} 战绩跨季累积：per-季状态（无行 = RUNNING D172 ②）+
# 定版战绩现读（rank int/equity Decimal str D20/results_frozen——未定版季
# False 如实 ⛔ 假名次）。
# 拒面：400（坏 sid/非 SETTLED 归档）、401（缺 secret）。
# 变异候选：archive 幂等重写 archived_at⇒幂等臂红；archive 越权 RUNNING 归档
# ⇒ 归档闸门臂红；定版丢批量尾部（单结算也定版）⇒ 单结算 ⛔ 定版臂红；定版
# 池含 mvp-player⇒池口径臂红；定版乱序（⇒ equity 降序/字典序臂红）；定版
# live_store 硬依赖（None ⇒ 漏定版/炸）⇒ 兜底臂红；seasons 列表虚构无行季
# ⇒ 隐式季臂红；player 战绩漏 frozen 分支（恒 False/恒 rank）⇒ 跨季臂红。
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

SECRET = "witness-secret-D175"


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
    good = root / "b154-season-cycle"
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
    """独立复算 settle claim（等权组合两日收益——G078/G079/G080 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g081.db"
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


def test_g081_results_frozen_on_batch_settle(srv):
    """定版主臂：批量结算尾部 leaderboard 定版镜像（equity 降序 + 平局字典序
    + mvp ⛔ 列 + created_at = settled_at 同刻）+ DB 行对拍 + 运行时 leaderboard
    两语义一致对拍。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    _register_join(url, "carol", "Carol")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "carol"})[0] == 200   # 杠杆玩家
    assert _post(url + "/season/S2026Q1/trade/buy",               # MVP 建仓（⛔ 定版证）
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05"})[0] == 200
    code, _obj = _post(url + "/season/S2026Q1/settle",
                       {"client_claim": _expected_metrics()})
    assert code == 200                                          # 批量收口 → SETTLED
    con = sqlite3.connect(str(db))
    rows = con.execute("SELECT player_id, final_rank, equity, created_at"
                       " FROM season_results WHERE season_id='S2026Q1'"
                       " ORDER BY final_rank").fetchall()
    settled_at = con.execute("SELECT settled_at FROM seasons"
                             " WHERE season_id='S2026Q1'").fetchone()[0]
    con.close()
    assert len(rows) == 3
    assert rows[0][0] == "alice" and rows[0][1] == 1
    assert D(rows[0][2]) == D("1000094.99")                     # 998894.99 + 100×12.0
    assert rows[1][0] == "bob" and rows[1][1] == 2
    assert D(rows[1][2]) == D("1000000")                        # noop 玩家
    assert rows[2][0] == "carol" and rows[2][1] == 3
    assert D(rows[2][2]) == D("1000000")    # 1001000 − 1000 本金（D249/MK-04：borrow 无游戏日 ⇒ 无游标——settle 惰性起算零计息 ⛔ 假窗；bob 平局字典序后）
    assert "mvp-player" not in [r[0] for r in rows]             # 池口径（D171 ②）
    assert all(r[3] == settled_at for r in rows)                # created_at = settled_at（I4）
    code, lb = _get(url + "/season/S2026Q1/leaderboard")        # 运行时现算语义 D174 不变
    assert code == 200
    assert [e["rank"] for e in lb["entries"]] == [1, 2, 3]      # 两语义一致对拍


def test_g081_archive_manual_endpoint(srv):
    """手动归档端点（拍板②）：仅 SETTLED 可归档 + ARCHIVED 幂等（archived_at
    ⛔ 重写漂移）+ 归档后写面全闸拒/读面 ⛔ 闸（历史可查）+ RUNNING/无行隐式
    RUNNING 拒 400 归档闸门 + 401/坏 sid 拒面。"""
    url, _db, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200   # SETTLED
    assert _post(url + "/season/S2026Q1/archive", {}, secret=None)[0] == 401
    assert _post(url + "/season/bad/archive", {})[0] == 400
    code, obj = _post(url + "/season/S2026Q1/archive", {})
    assert code == 200 and obj["status"] == "ARCHIVED"
    assert obj["archived_at"] and obj["idempotent"] is False
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "ARCHIVED"
    code, obj2 = _post(url + "/season/S2026Q1/archive", {})     # 幂等重归档
    assert code == 200 and obj2["idempotent"] is True
    assert obj2["archived_at"] == obj["archived_at"]            # ⛔ 重写漂移
    code, rej = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-06"})
    assert code == 400 and "ARCHIVED" in rej["error"] and "交易闸门" in rej["error"]
    code, rej = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 400 and "ARCHIVED" in rej["error"] and "结算闸门" in rej["error"]
    code, rej = _post(url + "/season/S2026Q1/open", {})
    assert code == 400 and "重开" in rej["error"]               # 重开闸（D172）
    code, lb = _get(url + "/season/S2026Q1/leaderboard")        # 读面 ⛔ 闸（历史可查）
    assert code == 200 and lb["count"] == 1
    code, pl = _get(url + "/player/alice")                      # 定版战绩 ⛔ 归档影响
    assert code == 200 and pl["seasons"][0]["rank"] == 1
    assert _post(url + "/season/S2026Q2/open", {})[0] == 200    # 新季衔接：开新 sid
    code, rej = _post(url + "/season/S2026Q2/archive", {})      # RUNNING ⛔ 归档
    assert code == 400 and "RUNNING" in rej["error"] and "归档闸门" in rej["error"]
    code, rej = _post(url + "/season/S2026Q3/archive", {})      # 无行隐式 RUNNING 拒
    assert code == 400 and "RUNNING" in rej["error"] and "归档闸门" in rej["error"]


def test_g081_seasons_list_endpoint(srv):
    """GET /seasons 赛季列表：season_id 字典序 + 状态/时间戳/入季数/定版数计数
    + 仅显式落行季（无行隐式 RUNNING ⛔ 虚构行）+ ⛔ secret。"""
    url, _db, _ = srv
    code, empty = _get(url + "/seasons")                        # 空列表（零显式行）
    assert code == 200 and empty["count"] == 0 and empty["seasons"] == []
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200   # S2026Q1 SETTLED
    assert _post(url + "/season/S2026Q2/open", {})[0] == 200    # S2026Q2 RUNNING
    _register_join(url, "bob", "Bob", sid="S2026Q3")            # S2026Q3 隐式（无行）
    code, obj = _get(url + "/seasons")
    assert code == 200 and obj["count"] == 2                    # 隐式 S2026Q3 ⛔ 列
    ids = [s["season_id"] for s in obj["seasons"]]
    assert ids == ["S2026Q1", "S2026Q2"]                        # season_id 字典序
    s1, s2 = obj["seasons"]
    assert s1["status"] == "SETTLED" and s1["settled_at"]
    assert s1["archived_at"] is None
    assert s1["player_count"] == 1 and s1["results_count"] == 1   # alice 入季 + 定版
    assert s2["status"] == "RUNNING" and s2["opened_at"]
    assert s2["player_count"] == 0 and s2["results_count"] == 0


def test_g081_player_record_cross_season(srv):
    """战绩跨季累积：单结算 ⛔ 定版（无批量尾部）+ 批量定版后 rank/equity/
    results_frozen 现读 + 未定版季 False 如实 ⛔ 假名次 + 跨季档案（Q1 定版 +
    Q2 RUNNING）+ per-玩家季集独立（bob 无 Q2）。"""
    url, _db, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + f"/season/S2026Q2/join", {"player_id": "alice"})[0] == 200
    code, _s = _post(url + "/season/S2026Q1/settle",
                     {"player_id": "alice",
                      "client_claim": _expected_metrics()})
    assert code == 200                                          # 单结算（RUNNING 维持）
    code, pl = _get(url + "/player/alice")
    assert code == 200 and len(pl["seasons"]) == 2
    q1 = [s for s in pl["seasons"] if s["season_id"] == "S2026Q1"][0]
    assert q1["results_frozen"] is False and "rank" not in q1   # 单结算 ⛔ 定版
    code, _s2 = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})    # 批量收口 → 定版
    assert code == 200
    code, pl = _get(url + "/player/alice")
    q1, q2 = pl["seasons"]                                      # season_id 字典序
    assert q1["season_id"] == "S2026Q1" and q2["season_id"] == "S2026Q2"
    assert q1["status"] == "SETTLED" and q1["results_frozen"] is True
    assert q1["rank"] == 1 and D(q1["equity"]) == D("1000000")  # 平局字典序 alice 先
    assert q2["status"] == "RUNNING" and q2["results_frozen"] is False
    assert "rank" not in q2                                     # 未定版 ⛔ 假名次
    code, plb = _get(url + "/player/bob")
    assert code == 200 and [s["season_id"] for s in plb["seasons"]] == ["S2026Q1"]
    assert plb["seasons"][0]["rank"] == 2                       # bob 定版名次 2


def test_g081_settle_without_livestore_freezes(srv, tmp_path):
    """定版兜底臂：live_store None 批量结算仍定版（nav() 持久化价/成本估兜底
    ——历史可查 ⛔ live_store 依赖）+ 运行时 leaderboard 503 语义不变（D174
    两语义并行：定版存档面可读 + 运行时现算面诚实拒）。"""
    srv2 = make_server(probes_root=tmp_path,                   # 探针已由 fixture 写入
                       db_path=tmp_path / "g081-nols.db",
                       secret=SECRET, live_store=None)
    th = threading.Thread(target=srv2.serve_forever, daemon=True)
    th.start()
    url2 = f"http://127.0.0.1:{srv2.server_address[1]}"
    try:
        _register_join(url2, "alice", "Alice")
        assert _post(url2 + "/season/S2026Q1/loan/borrow",
                     {"amount": 1000, "player_id": "alice"})[0] == 200
        code, _obj = _post(url2 + "/season/S2026Q1/settle",
                           {"client_claim": _expected_metrics()})
        assert code == 200                                      # 无 live_store 批量收口
        con = sqlite3.connect(str(tmp_path / "g081-nols.db"))
        rows = con.execute("SELECT player_id, final_rank, equity"
                           " FROM season_results WHERE season_id='S2026Q1'").fetchall()
        con.close()
        assert len(rows) == 1 and rows[0][0] == "alice" and rows[0][1] == 1
        assert D(rows[0][2]) == D("1000000")    # 1001000 − 1000 本金（D249/MK-04：live_store 未注入 ⇒ 无窗锚 ⛔ 计息——诚实缺省）
        code, pl = _get(url2 + "/player/alice")
        assert code == 200
        assert pl["seasons"][0]["results_frozen"] is True       # 定版战绩可查
        assert D(pl["seasons"][0]["equity"]) == D("1000000")
        code, err = _get(url2 + "/season/S2026Q1/leaderboard")  # 运行时现算 503 不变
        assert code == 503 and "live_store" in err["error"]
    finally:
        srv2.shutdown()
