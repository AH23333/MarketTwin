# tests/api/test_g079_player_system.py —— G079 玩家系统内核（B152/D173 一期刀二）
# 判据：register 幂等注册（同 id 同 display_name ⇒ 200 idempotent + created_at 稳定；
# 同 id 异 display_name ⇒ 400 冲突 ⛔ 静默改写；⛔ 保留字 mvp-player；坏格式 400）；
# join 初始资金发放（cash 100 万 = AccountState 默认同源 D102 + account_id
# f"acct-{sid}:{pid}" + DB 复合 PK 行对拍）+ 幂等防双发（重复 join ⇒ cash 恒 100 万）；
# player_id 贯穿（trade/borrow/advance/GET account/loan 四端点路径与 body 形——
# 显式玩家账户与缺省 MVP 账户互不串）；未入季显式玩家交易 400（入籍闸门 _joined）；
# MVP 向后兼容（无 player_id 缺省路径零破坏——G078 建仓对拍 998894.99 同款）；
# 旧形表 rebuild 迁移白盒臂（D102 单列 PK 表 + 预置行 ⇒ 首请求 _ensure_schema 后
# 复合 PK + player_id='mvp-player' + cash 逐字无损 + legacy 表已 drop）。
# 拒面：401（缺 secret——register/join）、400（未注册 join/坏 pid/缺 body 键）。
# 变异候选：register 幂等改写 display_name ⇒ 冲突臂红；join 重复发放 ⇒ 双发臂红；
# trade 丢 pid 贯穿（恒 MVP）⇒ alice 独立账户臂红；_joined 旁路 ⇒ 未入季臂红；
# 迁移丢数据搬运（DROP 先于 SELECT）⇒ 白盒臂 cash 红。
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

SECRET = "witness-secret-D173"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（齐格——建仓/推进臂）。"""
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
    good = root / "b152-player-system"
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
    """独立复算 settle claim（等权组合两日收益——G078 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g079.db"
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


def test_g079_register_idempotent(srv):
    """register 幂等（created_at 稳定 + display_name 冲突 400 ⛔ 静默改写）+
    保留字/坏格式/缺键/401 拒面 + GET /player 档案。"""
    url, _ = srv
    code, obj = _post(url + "/player/register",
                      {"player_id": "alice", "display_name": "Alice"})
    assert code == 200 and obj["player_id"] == "alice"
    assert obj["display_name"] == "Alice" and obj["idempotent"] is False
    assert obj["created_at"]
    code, obj2 = _post(url + "/player/register",
                       {"player_id": "alice", "display_name": "Alice"})
    assert code == 200 and obj2["idempotent"] is True
    assert obj2["created_at"] == obj["created_at"]       # ⛔ 注册时间漂移
    code, obj3 = _post(url + "/player/register",
                       {"player_id": "alice", "display_name": "改写"})
    assert code == 400 and "冲突" in obj3["error"]        # ⛔ 静默改写
    code, obj4 = _post(url + "/player/register",
                       {"player_id": "mvp-player", "display_name": "劫持"})
    assert code == 400 and "保留字" in obj4["error"]      # 劫持缺省玩家防线
    assert _post(url + "/player/register",
                 {"player_id": "坏 id!", "display_name": "x"})[0] == 400
    assert _post(url + "/player/register",
                 {"player_id": "bob"})[0] == 400          # 缺 display_name
    assert _post(url + "/player/register",
                 {"player_id": "bob", "display_name": "Bob"},
                 secret=None)[0] == 401
    code, prof = _get(url + "/player/alice")
    assert code == 200 and prof["display_name"] == "Alice"
    assert prof["created_at"] == obj["created_at"] and prof["seasons"] == []
    assert _get(url + "/player/nobody")[0] == 404
    assert _get(url + "/player/bad@pid")[0] == 400


def test_g079_join_initial_capital_idempotent(srv):
    """join 初始资金发放（cash 100 万同源 D102 + account_id f"acct-{sid}:{pid}" +
    DB 复合 PK 行对拍）+ 幂等防双发（重复 join cash 恒 100 万）+ 入季名单 +
    未注册玩家 join 400。"""
    url, db = srv
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/player/register",
                 {"player_id": "bob", "display_name": "Bob"})[0] == 200
    code, obj = _post(url + "/season/S2026Q1/join", {"player_id": "alice"})
    assert code == 200 and obj["idempotent"] is False
    assert obj["account_id"] == "acct-S2026Q1:alice"
    assert D(obj["cash"]) == D("1000000")                # 初始资金同源 D102
    code, obj2 = _post(url + "/season/S2026Q1/join", {"player_id": "alice"})
    assert code == 200 and obj2["idempotent"] is True    # ⛔ 初始资金双发
    con = sqlite3.connect(str(db))                       # DB 复合 PK 行对拍
    row = con.execute("SELECT player_id, account_id, cash FROM account_states"
                      " WHERE season_id='S2026Q1' AND player_id='alice'"
                      ).fetchone()
    con.close()
    assert row is not None and row[0] == "alice"
    assert row[1] == "acct-S2026Q1:alice" and D(row[2]) == D("1000000")
    code, obj3 = _post(url + "/season/S2026Q1/join", {"player_id": "carol"})
    assert code == 400 and "未注册" in obj3["error"]      # 前置注册闸
    code, ls = _get(url + "/season/S2026Q1/players")     # 入季名单 = 已 join 玩家
    assert code == 200 and ls["players"] == [{"player_id": "alice",
                                              "display_name": "Alice"}]
    code, prof = _get(url + "/player/alice")             # 档案跨端联动（seasons 面）
    # D175 随动（B154 二期）：seasons 面 additive 扩键（status 无行 = RUNNING
    # D172 ② + results_frozen 未定版 False 如实——K019 证人随动——意图不变：
    # 档案 + 入季赛季列表）。
    assert code == 200 and prof["seasons"] == [
        {"season_id": "S2026Q1", "account_id": "acct-S2026Q1:alice",
         "status": "RUNNING", "results_frozen": False}]


def test_g079_player_threading_independent_accounts(srv):
    """player_id 贯穿：alice trade/borrow/advance 独立账户（与缺省 MVP 互不串）+
    GET account/loan 路径形 + 未入季显式玩家交易 400（入籍闸门）。"""
    url, _ = srv
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/player/register",
                 {"player_id": "bob", "display_name": "Bob"})[0] == 200
    assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200
    assert D(obj["cash"]) == D("998894.99")              # 100 万 − 1100 − 5.01（独立账户）
    code, acc = _get(url + "/season/S2026Q1/account/alice")   # GET 路径形
    assert code == 200 and acc["player_id"] == "alice"
    assert acc["account_id"] == "acct-S2026Q1:alice"
    assert D(acc["cash"]) == D("998894.99")
    code, mvp = _get(url + "/season/S2026Q1/account")    # 缺省 MVP 账户 ⛔ 串户
    assert code == 200 and D(mvp["cash"]) == D("1000000")
    assert mvp["account_id"] == "acct-S2026Q1"           # len==3 向后兼容形态
    code, _lj = _post(url + "/season/S2026Q1/loan/borrow",
                      {"amount": 1000, "player_id": "alice"})
    assert code == 200                                    # borrow 贯穿
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert code == 200 and loan["player_id"] == "alice"
    assert D(loan["loan_principal"]) == D("1000")
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200 and adv["fills"] == []             # advance 贯穿（无挂单 noop）
    code, acc2 = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200 and D(acc2["loan_principal"]) == D("1000")
    code, rej = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "bob"})
    assert code == 400 and "未入季" in rej["error"]        # 入籍闸门（注册 ≠ 入季）


def test_g079_mvp_backcompat_default_path(srv):
    """MVP 向后兼容：无 player_id 缺省路径零破坏（G078 建仓对拍 998894.99 同款）+
    显式玩家账户 ⛔ 波及。"""
    url, _ = srv
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200 and D(obj["cash"]) == D("998894.99")   # 缺省 = MVP 账户
    code, acc = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200 and D(acc["cash"]) == D("1000000")     # alice ⛔ 波及


def test_g079_legacy_migration_whitebox(tmp_path):
    """旧形表 rebuild 迁移白盒臂：D102 单列 PK 表 + 预置行 ⇒ 首请求
    _ensure_schema 后复合 PK + player_id='mvp-player' + cash 逐字无损 +
    legacy 表已 drop（api_models.db 实底 28KB 同款对象）。"""
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "legacy.db"
    con = sqlite3.connect(str(db))                       # D102 旧形（无 player_id）
    con.executescript("""
CREATE TABLE account_states (
  season_id TEXT NOT NULL PRIMARY KEY,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL, shorts TEXT NOT NULL DEFAULT '',
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  last_trade_date TEXT NOT NULL DEFAULT '',
  last_price TEXT NOT NULL DEFAULT '',
  pending_orders TEXT NOT NULL DEFAULT '',
  last_action_date TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL
);
""")
    con.execute("INSERT INTO account_states VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                ("S2026Q1", "acct-S2026Q1", "123456.78", "[]", "", "0", "0",
                 "", "", "", "", "2026-01-01T00:00:00+00:00"))
    con.commit()
    con.close()
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    url = f"http://127.0.0.1:{srv_.server_address[1]}"
    try:
        code, acc = _get(url + "/season/S2026Q1/account")   # 首请求触发迁移
        assert code == 200 and D(acc["cash"]) == D("123456.78")   # 数据无损
        con = sqlite3.connect(str(db))
        cols = {r[1]: r[5] for r in con.execute(
            "PRAGMA table_info(account_states)").fetchall()}
        assert "player_id" in cols                        # 新形列
        assert cols["season_id"] == 1 and cols["player_id"] == 2   # 复合 PK
        row = con.execute("SELECT player_id, account_id, cash FROM"
                          " account_states WHERE season_id='S2026Q1'"
                          ).fetchone()
        legacy = con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                             " AND name='account_states_legacy'").fetchone()
        con.close()
        assert row[0] == "mvp-player"                     # 旧行归缺省玩家
        assert row[1] == "acct-S2026Q1" and D(row[2]) == D("123456.78")
        assert legacy is None                             # legacy 已 drop
    finally:
        srv_.shutdown()


def test_g079_join_season_gate_settled(srv):
    """join 状态闸门：settle 后（SETTLED）新玩家 join 400（D172 状态机 ×
    D173 入季闸门联动）。"""
    url, _ = srv
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    code, _t = _post(url + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200                                    # RUNNING 基线
    code, _s = _post(url + "/season/S2026Q1/settle",
                     {"client_claim": _expected_metrics()})
    assert code == 200                                    # RUNNING → SETTLED
    code, obj = _post(url + "/season/S2026Q1/join", {"player_id": "alice"})
    assert code == 400 and "入季闸门" in obj["error"] and "SETTLED" in obj["error"]


def test_g079_settle_blind_ts_snapshot_no_crash(tmp_path):
    """B158 走查回归：盲盘快照 ts = 盲 id（B-xxxx 非日期形）+ 持仓玩家 settle
    ⛔ 500（end_ts 流入 read_actions fromisoformat——真实盲快照/日期形 fixture
    组合零覆盖）。盲 ts 无日历语义 ⇒ 行动/计息窗口整块跳过（_settle_account
    形态防御）。锚：settle 200 + report 200（定版闸门过）。"""
    st = _live_store(tmp_path)
    blind = tmp_path / "b158-blind-ts"
    blind.mkdir(parents=True)
    (blind / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "B-0001", "close": "10.0"},
            {"symbol_id": "B4A71EB8E", "ts": "B-0002", "close": "11.0"},
        ]}))
    (blind / "audit.json").write_text(json.dumps(      # B258：无审计 = 未检 ⛔ 服务
        {"leak_clean": True, "brute_force_guard_clean": True}), encoding="utf-8")
    db = tmp_path / "b158.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    url = f"http://127.0.0.1:{srv_.server_address[1]}"
    try:
        assert _post(url + "/player/register",
                     {"player_id": "alice", "display_name": "Alice"})[0] == 200
        assert _post(url + "/season/S2026Q1/join",
                     {"player_id": "alice"})[0] == 200
        code, _t = _post(url + "/season/S2026Q1/trade/buy",
                         {"symbol_id": "3000001", "qty": 100,
                          "trade_date": "2026-01-05", "player_id": "alice"})
        assert code == 200        # 建仓（last_action_date 落日期形 LIVE bar ts）
        code, _s = _post(url + "/season/S2026Q1/settle", {"client_claim": {}})
        assert code == 200        # ⛔ 500 回归锚（盲 ts end_ts 防御）
        code, _rep = _get(url + "/season/S2026Q1/report")
        assert code == 200        # 定版闸门过（D176）
    finally:
        srv_.shutdown()
