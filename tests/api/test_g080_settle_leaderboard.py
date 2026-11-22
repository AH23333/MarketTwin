# tests/api/test_g080_settle_leaderboard.py —— G080 settle 按玩家 + rank 真玩家池
# （B153/D174 一期刀三——缺口 b 收尾）。
# 判据：settle 混合形态（question 三拍板②）——body 带 player_id = 单结算指定玩家
# （PLAYER_RE/_joined 闸 + ⛔ 状态转移——RUNNING 维持——其余玩家续结算）；
# body 不带 = 批量全员（该季 account_states 全行含 MVP 逐账户完整管线——
# 行动/融券费/计息/强平 _settle_account 单源 + 尾部 RUNNING→SETTLED D172 维持）；
# 顶层字段 = 主账户结果（批量 = MVP 缺省账户——既有证人零破坏；单结算 = 指定玩家）；
# players 键 additive 按 player_id 分组；重复结算利息幂等（D249/MK-04：窗口
# 游标计提——单结算后批量再结算同窗 no-op；D98/D102 flat 一日双计旧形废止——
# NC-02 重结算幂等同族；双发防线 = D172 闸兜底维持）。
# leaderboard：GET /season/{sid}/leaderboard 真玩家池排行（D171 ② rank 面升级——
# 现 /rank 演示池口径 ⛔ 不动 additive 双语义并行）；池 = players ⋈ account_states
# 内连（仅显式注册玩家——隐式 mvp-player 无 players 行 ⛔ 列）；度量 = equity =
# nav() − 负债（live_store 现读最新收盘定价——无行情 symbol nav() 成本估兜底）；
# 排序 equity 降序 + 平局 player_id 字典序（I2）；读面 ⛔ 闸（SETTLED 后仍可读
# ——最终名次语义）；无 live_store 503 诚实。
# 拒面：400（坏 pid 格式/未入季/非 str pid/坏 sid）、401（缺 secret）、503（无 live_store）。
# 变异候选：单结算落 SETTLED（状态转移越权）⇒ RUNNING 维持臂红；批量只结算 MVP
# （丢行遍历）⇒ players 分组臂红；顶层取错主账户（恒 MVP）⇒ 单结算顶层臂红；
# leaderboard 池含 mvp-player（内连丢 players 闸）⇒ 池口径臂红；equity 忘减负债
# ⇒ 杠杆玩家臂红；平局乱序（⇒ 字典序臂红）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D174"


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
    good = root / "b153-settle-leaderboard"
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
    db = tmp_path / "g080.db"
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


def test_g080_settle_single_player_no_transition(srv):
    """单结算：body 带 player_id = 指定玩家账户管线（顶层 = 该玩家 +
    players 单键分组）+ ⛔ 状态转移（RUNNING 维持——后续交易续跑）+
    未入季/坏格式/非 str 拒面 + mvp-player 单结算（隐式免检 noop）。"""
    url, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/player/register",
                 {"player_id": "bob", "display_name": "Bob"})[0] == 200  # 注册未入季
    assert _post(url + "/season/S2026Q1/trade/buy",   # D249/MK-04：游戏日 01-06（borrow 计息游标锚）
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    code, _b = _post(url + "/season/S2026Q1/loan/borrow",
                     {"amount": 1000, "player_id": "alice"})
    assert code == 200                                    # alice 负债 1000（游标 = 游戏日 01-06）
    code, obj = _post(url + "/season/S2026Q1/settle",
                      {"player_id": "alice",
                       "client_claim": _expected_metrics()})
    assert code == 200
    assert set(obj["players"].keys()) == {"alice"}         # players 单键分组
    assert D(obj["loan"]["loan_principal"]) == D("1000")   # 顶层 = alice（非 MVP）
    assert D(obj["loan"]["interest_accrued"]) == D("0.5")  # D249/MK-04 窗口计提（游标 01-06→窗末 01-07 = 1 日 × 1000 × 0.0005）
    assert obj["players"]["alice"]["loan"] == obj["loan"]  # 分组与顶层同源
    code, st1 = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st1["status"] == "RUNNING"      # ⛔ 状态转移
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert code == 200 and D(loan["interest_accrued"]) == D("0.5")
    code, _t = _post(url + "/season/S2026Q1/trade/buy",    # RUNNING 维持——续跑
                     {"symbol_id": "3000002", "qty": 100,
                      "trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 200
    code, rej = _post(url + "/season/S2026Q1/settle",
                      {"player_id": "bob",
                       "client_claim": _expected_metrics()})
    assert code == 400 and "未入季" in rej["error"]         # 注册 ≠ 入季
    assert _post(url + "/season/S2026Q1/settle",
                 {"player_id": "bad@pid",
                  "client_claim": _expected_metrics()})[0] == 400   # 坏格式
    assert _post(url + "/season/S2026Q1/settle",
                 {"player_id": 123,
                  "client_claim": _expected_metrics()})[0] == 400   # 非 str
    code, mvp = _post(url + "/season/S2026Q1/settle",
                      {"player_id": "mvp-player",
                       "client_claim": _expected_metrics()})
    assert code == 200                                    # 隐式免检（无行 noop）
    assert mvp["players"]["mvp-player"]["loan"] is None
    code, st2 = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st2["status"] == "RUNNING"      # mvp 单结算亦 ⛔ 转移


def test_g080_settle_batch_all_players_settled(srv):
    """批量结算：body 不带 player_id = 全员逐账户管线（players 三键分组 +
    顶层 = MVP 缺省账户——既有证人零破坏）+ 尾部 SETTLED（D172 维持）+
    SETTLED 后交易闸 400 + 缺 secret 401。"""
    url, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + "/season/S2026Q1/trade/buy",   # D249/MK-04：游戏日 01-06（三账户计息游标锚）
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "bob"})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05"})[0] == 200   # mvp 隐式（缺省玩家）
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 2000, "player_id": "bob"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 500})[0] == 200                # 缺省 = MVP 账户
    code, obj = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200
    assert set(obj["players"].keys()) == {"mvp-player", "alice", "bob"}
    assert D(obj["loan"]["loan_principal"]) == D("500")    # 顶层 = MVP 缺省账户
    assert D(obj["players"]["alice"]["loan"]["loan_principal"]) == D("1000")
    assert D(obj["players"]["bob"]["loan"]["loan_principal"]) == D("2000")
    assert D(obj["players"]["alice"]["loan"]["interest_accrued"]) == D("0.5")   # D249/MK-04 窗口 1 日
    assert D(obj["players"]["bob"]["loan"]["interest_accrued"]) == D("1.0")
    assert D(obj["players"]["mvp-player"]["loan"]["interest_accrued"]) == D("0.25")
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED"       # 尾部转移（D172 维持）
    assert st["settled_at"]
    code, rej = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-06"})
    assert code == 400 and "交易闸门" in rej["error"]        # SETTLED 交易闸
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()},
                 secret=None)[0] == 401                     # 缺 secret


def test_g080_settle_single_then_batch_interest_idempotent(srv):
    """单结算 ⛔ 转移后批量收口：alice 利息窗口幂等（D249/MK-04——游标已推进
    至窗末 ⇒ 批量再结算同窗 no-op；D98/D102 flat 一日双计旧形废止——NC-02
    重结算幂等同族）+ 批量尾部 SETTLED。"""
    url, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/trade/buy",   # D249/MK-04：游戏日 01-06（计息游标锚）
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "alice"})[0] == 200
    code, _s1 = _post(url + "/season/S2026Q1/settle",
                      {"player_id": "alice",
                       "client_claim": _expected_metrics()})
    assert code == 200                                    # 单结算（RUNNING 维持）
    code, _s2 = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})   # 批量收口
    assert code == 200
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert code == 200
    assert D(loan["interest_accrued"]) == D("0.5")         # 重结算同窗 no-op（双计旧形 D249 废止）
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED"       # 批量尾部转移


def test_g080_leaderboard_ranking_pool(srv):
    """leaderboard 真玩家池：equity = nav − 负债降序 + 平局 player_id 字典序 +
    MVP 隐式账户 ⛔ 列（池 = players ⋈ account_states 内连）+ live_store 现读
    定价（alice 持仓 100×12.0 最新收盘）+ 杠杆玩家 equity 减负债。"""
    url, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    _register_join(url, "carol", "Carol")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 1000, "player_id": "carol"})[0] == 200   # 杠杆玩家
    assert _post(url + "/season/S2026Q1/trade/buy",       # MVP 建仓（⛔ 列证）
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05"})[0] == 200
    code, obj = _get(url + "/season/S2026Q1/leaderboard")
    assert code == 200 and obj["count"] == 3
    ids = [e["player_id"] for e in obj["entries"]]
    assert ids == ["alice", "bob", "carol"]               # equity 降序 + 平局字典序
    alice, bob, carol = obj["entries"]
    assert alice["rank"] == 1 and bob["rank"] == 2 and carol["rank"] == 3
    assert "mvp-player" not in ids                         # 隐式账户 ⛔ 列（D171 ②）
    assert alice["display_name"] == "Alice"
    assert D(alice["nav"]) == D("1000094.99")              # 998894.99 + 100×12.0
    assert D(alice["equity"]) == D("1000094.99")           # 无负债 equity = nav
    assert D(bob["equity"]) == D("1000000")                # noop 玩家
    assert D(carol["nav"]) == D("1001000")                 # 100 万 + 借款 1000
    assert D(carol["debt"]) == D("1000")
    assert D(carol["equity"]) == D("1000000")              # 杠杆减负债（⛔ 裸 nav）


def test_g080_leaderboard_readface_gates(srv, tmp_path):
    """leaderboard 读面闸：空池 200（count 0 ⛔ 404——读面宽松）+ 坏 sid 400 +
    无 live_store 503 + SETTLED 后仍可读（最终名次语义——D172 读面 ⛔ 闸）。"""
    url, _ = srv
    code, obj = _get(url + "/season/S2026Q1/leaderboard")  # 空池（无注册玩家）
    assert code == 200 and obj["count"] == 0 and obj["entries"] == []
    assert _get(url + "/season/bad-sid/leaderboard")[0] == 400   # ASCII 坏 sid（G079 同款防线）
    code, _s = _post(url + "/season/S2026Q1/settle",
                     {"client_claim": _expected_metrics()})   # 空季批量收口 → SETTLED
    assert code == 200
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED"
    code, obj2 = _get(url + "/season/S2026Q1/leaderboard")  # SETTLED 后仍可读
    assert code == 200 and obj2["count"] == 0               # 最终名次语义
    srv2 = make_server(probes_root=tmp_path,               # 探针已由 fixture 写入
                       db_path=tmp_path / "g080-nols.db",
                       secret=SECRET, live_store=None)
    th = threading.Thread(target=srv2.serve_forever, daemon=True)
    th.start()
    url2 = f"http://127.0.0.1:{srv2.server_address[1]}"
    try:
        code, err = _get(url2 + "/season/S2026Q1/leaderboard")
        assert code == 503 and "live_store" in err["error"]  # 现读定价需要——诚实
    finally:
        srv2.shutdown()
