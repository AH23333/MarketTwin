# tests/api/test_g145_mk04_loan_interest_window.py —— G145 MK-04 贷款利息
# 窗口计提（B243/D249）。判据：卷 11 MK-04 实锤（borrow 50 万 → advance 跨
# 4 交易日 ⇒ loan_interest_accrued="0"——赛季内免息：利息仅 settle flat 一日
# 〔D98/D102 旧形〕且与持有窗无关）。修法（D249）：计息游标
# loan_interest_last_date（shorts.fee_last_date 先例镜像）+ accrue_interest_days
# 自然日窗口计提（单利只对本金——D97 维持）——advance/settle 双 checkpoint
# （_accrue_loan_interest 单源）+ borrow 游标锚（as_of=游戏日——旧窗先收再置
# 游标 ⛔ 加借后旧窗超收；游标单调 ⛔ 陈游戏日回退双收）+ settle flat 一日
# 旧形退场（重结算同窗 no-op——NC-02 重结算幂等同族；无窗锚〔快照空/
# live_store 未注入/盲 ts 非日期形 B158〕⇒ ⛔ 计息诚实缺省）。
# ① kernel 白盒：窗口数学/幂等/无游标 ⛔ 假窗/零本金/单利/游标单调。
# ② 源码锚：schema（DDL 列 + ALTER 迁移）+ load/save 接线 + advance/settle
# checkpoint + borrow as_of 接线 + settle flat 旧形退场。
# ③ e2e advance 窗口（MK-04 复现）：borrow 后跨窗推进 ⇒ 利息非零
# （500000 × 3 自然日 × 0.0005 = 750）+ 同窗重推进幂等 + 续窗累加。
# ④ e2e settle 窗口 + 重结算幂等（日期形盲 ts fixture——end_ts 窗锚）。
# ⑤ 迁移白盒：旧形表（无 loan_interest_last_date 列）⇒ _ensure_schema ALTER
# 加列 + 旧行 '' 游标加载 + save 往返持久化。
# ⑥ borrow 游标锚 e2e：新借置游标（游戏日）+ 游标已前 ⇒ 陈 as_of ⛔ 回退
# 双收（advance 无成交不推游戏日实锤面）。
# 变异候选：advance checkpoint 退场 ⇒ ③红；游标不持久化（save 漏列）⇒ ③⑤红；
# flat 旧形回潮 ⇒ ④红（双计）；borrow 置游标退场 ⇒ ③⑥红；days ≤ 0 判倒 ⇒ ①红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

import api.server as srv_mod
from api.server import make_server

SECRET = "witness-secret-D249"
SRC = Path(srv_mod.__file__).read_text(encoding="utf-8")
K_LOAN = Path(__import__("kernel.loan", fromlist=["loan"]).__file__).read_text(
    encoding="utf-8")
K_TYPES = Path(__import__("kernel.types", fromlist=["types"]).__file__).read_text(
    encoding="utf-8")


def _seg(start_marker: str, end_marker: str) -> str:
    """源码段截取（G144 源码锚同族）。"""
    i = SRC.index(start_marker)
    return SRC[i:SRC.index(end_marker, i)]


def _has_code(seg: str, needle: str) -> bool:
    """代码行含串判（注释行 ⛔ 计——G144 文本锚教训）。"""
    return any(needle in ln and not ln.strip().startswith("#")
               for ln in seg.splitlines())


def _code_index(seg: str, needle: str) -> int:
    """代码行含串首现偏移（全段无 ⇒ -1）。"""
    off = 0
    for ln in seg.splitlines():
        if needle in ln and not ln.strip().startswith("#"):
            return off + ln.index(needle)
        off += len(ln) + 1
    return -1


def _live_store(tmp_path):
    """LIVE 盘只读数据源（G144 同款）：3000001/3000002 × 3 ts。"""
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
    """BLIND 快照（settle 服务端重算面——日期形 ts = end_ts 窗锚）+ 干净 audit。"""
    good = root / "b243-loan-interest-window"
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
    db = tmp_path / "g145.db"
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


def _get(url, secret=SECRET):
    req = urllib.request.Request(url)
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


def _acct(loan_principal="500000", cursor="2026-01-06",
          interest="0"):
    from kernel.types import AccountState
    return AccountState(account_id="acct-T", season_id="S2026Q1",
                        cash=D("1000000"),
                        loan_principal=D(loan_principal),
                        loan_interest_accrued=D(interest),
                        loan_interest_last_date=cursor)


def test_g145_01_kernel_window_math_and_cursor_guards():
    """① kernel 白盒：accrue_interest_days 窗口数学（自然日 × 本金 × 0.0005）
    + 幂等（as_of ≤ 游标）+ 无游标/零本金 ⛔ 假窗 + 单利（D97）+ apply_borrow
    游标锚（as_of 置游标/陈 as_of ⛔回退/无 as_of 兼容）。"""
    from kernel.loan import accrue_interest_days, apply_borrow
    # 窗口数学：500000 × 3 自然日 × 0.0005 = 750（游标推进）
    s = accrue_interest_days(_acct(), "2026-01-09")
    assert s.loan_interest_accrued == D("750.00")
    assert s.loan_interest_last_date == "2026-01-09"
    # 幂等：as_of == 游标 ⇒ 直返（同窗重复 ⛔ 双计）
    s2 = accrue_interest_days(s, "2026-01-09")
    assert s2.loan_interest_accrued == D("750.00")
    assert s2.loan_interest_last_date == "2026-01-09"
    # 回退：as_of < 游标 ⇒ 直返
    s3 = accrue_interest_days(s, "2026-01-07")
    assert s3.loan_interest_accrued == D("750.00")
    assert s3.loan_interest_last_date == "2026-01-09"     # 游标 ⛔ 回退
    # 无游标 ⇒ ⛔ 假窗（窗未起计息窗不可知）
    s4 = accrue_interest_days(_acct(cursor=""), "2026-01-09")
    assert s4.loan_interest_accrued == D("0")
    assert s4.loan_interest_last_date == ""                # 游标 ⛔ 惰性置位（kernel 层纯窗——起算在 server checkpoint）
    # 零本金 ⇒ 直返
    s5 = accrue_interest_days(_acct(loan_principal="0"), "2026-01-09")
    assert s5.loan_interest_accrued == D("0")
    # 单利（D97）：两窗 3+3 日全基于本金 50 万（⛔ 复利）
    s6 = accrue_interest_days(accrue_interest_days(_acct(), "2026-01-09"),
                              "2026-01-12")
    assert s6.loan_interest_accrued == D("1500.00")
    # apply_borrow 游标锚：as_of 先收旧窗再置游标（旧本金窗 ⛔ 加借后超收）
    b = apply_borrow(_acct(loan_principal="1000", cursor="2026-01-06"),
                     "1000", as_of="2026-01-08")
    assert b.loan_interest_accrued == D("1.00")           # 1000 × 2 日 × 0.0005
    assert b.loan_principal == D("2000")
    assert b.loan_interest_last_date == "2026-01-08"
    # 陈 as_of（< 游标）⇒ ⛔ 回退双收（游标单调）
    b2 = apply_borrow(b, "1000", as_of="2026-01-06")
    assert b2.loan_interest_last_date == "2026-01-08"     # 游标已前 ⇒ 不动
    assert b2.loan_interest_accrued == D("1.00")          # 窗已收 ⛔ 重收
    assert b2.loan_principal == D("3000")
    # 无 as_of（kernel 兼容签名）⇒ 游标不动
    b3 = apply_borrow(_acct(loan_principal="1000", cursor="2026-01-06"),
                      "1000")
    assert b3.loan_interest_last_date == "2026-01-06"
    assert b3.loan_interest_accrued == D("0")             # ⛔ 假窗计提


def test_g145_02_source_anchors_schema_and_checkpoints():
    """② 源码锚：schema（DDL 列 + ALTER 迁移 + load/save 接线）+ advance/
    settle checkpoint 顺序 + borrow as_of 接线 + settle flat 一日旧形退场。"""
    # DDL 列在场
    assert _has_code(_seg('CREATE TABLE IF NOT EXISTS account_states',
                          'CREATE TABLE IF NOT EXISTS seasons'),
                     "loan_interest_last_date TEXT NOT NULL DEFAULT ''")
    # ALTER 迁移在场（旧表加列）
    assert _has_code(_seg("def _ensure_schema", "def _joined"),
                     ' loan_interest_last_date TEXT NOT NULL DEFAULT')
    # load/save 接线（游标持久化——save 漏列 = advance 后 settle 重读旧窗双计）
    assert _has_code(SRC, "loan_interest_last_date=row[5] or")
    assert _has_code(SRC, "str(st.loan_interest_accrued), st.loan_interest_last_date,")
    # advance checkpoint：融券费后、撮合前（shorts 先例——计息先于成交）
    adv = _seg("# D104 二期：时间推进端点",
               'if len(parts) == 3 and parts[0] == "season" and parts[2] == "backtest":')
    assert _has_code(adv, "_accrue_loan_interest(st, adv_day.isoformat())")
    k_short = _code_index(adv, "_accrue_short_fees(st, adv_day.isoformat())")
    k_loan = _code_index(adv, "_accrue_loan_interest(st, adv_day.isoformat())")
    # B265/NC-12 随动：撮合循环锚收窄（锁外预读循环同前缀 `for sym in sorted(`
    # ——peek 面 _st_peek.pending_orders；撮合面 = 权威 st.pending_orders）。
    k_match = _code_index(adv, "for sym in sorted({o.symbol_id for o in st.pending_orders})")
    assert -1 not in (k_short, k_loan, k_match)
    assert k_short < k_loan < k_match                      # 计息先于撮合
    # settle：flat 一日旧形退场 + 窗口计提在场
    stl = _seg("def _settle_account", "def _tier_for")
    assert not _has_code(stl, "st2 = accrue_interest(st)")   # D98/D102 flat 旧形退场
    assert _has_code(stl, "st2 = _accrue_loan_interest(st, end_ts)")
    # borrow 接线：as_of = 游戏日（游标锚）
    lon = _seg('and parts[3] in ("borrow", "repay")',
               'and parts[3] in ("buy", "sell", "short", "cover"):')
    assert _has_code(lon, "as_of=st.last_trade_date")
    # server 单源 helper 在场（advance/settle ⛔ 两处漂移）
    assert _has_code(SRC, "def _accrue_loan_interest(st, as_of: str):")
    # kernel 源锚：窗口函数 + 无游标/零本金防线 + 幂等判
    assert "def accrue_interest_days(" in K_LOAN
    assert "if state.loan_principal <= 0 or not state.loan_interest_last_date:" \
        in K_LOAN
    assert "if days <= 0:" in K_LOAN
    # types 源锚：游标字段
    assert "loan_interest_last_date: str = \"\"" in K_TYPES


def test_g145_03_advance_window_e2e_mk04_repro(srv):
    """③ e2e advance 窗口（MK-04 复现）：borrow 50 万（游戏日锚）→ 跨窗推进
    ⇒ 利息非零（500000 × 3 自然日 × 0.0005 = 750—— MK-04「=0」实锤修复）+
    debt/equity 联动 + 同窗重推进幂等 + 续窗累加。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/trade/buy",     # 游戏日 01-06（exec 次日）
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    code, b = _post(url + "/season/S2026Q1/loan/borrow",
                    {"amount": "500000", "player_id": "alice"})
    assert code == 200                                    # 游标 = 游戏日 2026-01-06
    # MK-04 复现：跨 3 自然日推进 ⇒ 750（旧形 = 0——赛季内免息）
    # B257/V-02（D263）：advance 禁跳日 ⇒ 逐日走格（01-06→01-07→01-09 =
    # 1 日 + 2 日窗，合计 3 自然日 × 500000 × 0.0005 = 750——原单跳窗同值）。
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-07", "player_id": "alice"})[0] == 200
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-09", "player_id": "alice"})
    assert code == 200
    assert D(adv["debt"]) == D("500750.00")               # 本金 50 万 + 窗口利息 750（NC-04 debt 联动）
    code, acct = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200
    assert D(acct["loan_interest_accrued"]) == D("750.00")   # MK-04 修复面
    con = sqlite3.connect(str(db))
    cur = con.execute("SELECT loan_interest_last_date FROM account_states"
                      " WHERE season_id='S2026Q1' AND player_id='alice'"
                      ).fetchone()[0]
    con.close()
    assert cur == "2026-01-09"                              # 游标持久化（advance 后落库）
    # 同窗重推进 ⇒ 幂等（游标已 01-09 ⛔ 双计）
    code, adv2 = _post(url + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-09", "player_id": "alice"})
    assert code == 200
    assert D(adv2["debt"]) == D("500750.00")
    # 续窗累加：01-09 → 01-12 = 3 自然日 × 50 万 ⇒ 750 + 750 = 1500
    code, adv3 = _post(url + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-12", "player_id": "alice"})
    assert code == 200
    assert D(adv3["debt"]) == D("501500.00")
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert D(loan["interest_accrued"]) == D("1500.00")


def test_g145_04_settle_window_and_resettle_idempotent(srv):
    """④ e2e settle 窗口 + 重结算幂等（日期形盲 ts——end_ts=01-07 窗锚）：
    settle 计提 [游标 01-06 → 窗末 01-07] = 1 日；批量重结算同窗 no-op
    （D98/D102 flat 一日双计旧形废止——NC-02 重结算幂等同族）。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/trade/buy",     # 游戏日 01-06（游标锚）
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "alice"})[0] == 200
    code, s1 = _post(url + "/season/S2026Q1/settle",
                     {"player_id": "alice",
                      "client_claim": _expected_metrics()})
    assert code == 200                                    # 单结算（RUNNING 维持）
    assert D(s1["loan"]["interest_accrued"]) == D("0.50")   # 窗口 1 日 × 1000 × 0.0005
    code, s2 = _post(url + "/season/S2026Q1/settle",
                     {"client_claim": _expected_metrics()})
    assert code == 200                                    # 批量收口（重结算）
    assert D(s2["players"]["alice"]["loan"]["interest_accrued"]) == D("0.50")   # 同窗 no-op ⛔ 双计
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert D(loan["interest_accrued"]) == D("0.50")       # 落库唯一值
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED"      # 批量尾部转移维持


def test_g145_05_migration_old_table_alter_and_roundtrip(tmp_path):
    """⑤ 迁移白盒：旧形表（无 loan_interest_last_date 列）⇒ _ensure_schema
    ALTER 加列 + 旧行 '' 游标加载（窗未起 ⛔ 假窗）+ save 往返持久化。"""
    db = tmp_path / "legacy-g145.db"
    con = sqlite3.connect(str(db))                        # B243 前夜形态（有 player_id）
    con.executescript("""
CREATE TABLE account_states (
  season_id TEXT NOT NULL, player_id TEXT NOT NULL,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL, shorts TEXT NOT NULL DEFAULT '',
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  last_trade_date TEXT NOT NULL DEFAULT '',
  last_price TEXT NOT NULL DEFAULT '',
  pending_orders TEXT NOT NULL DEFAULT '',
  last_action_date TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  PRIMARY KEY (season_id, player_id)
);
""")
    con.execute("INSERT INTO account_states VALUES ('S2026Q1', 'alice',"
                " 'acct-S2026Q1', '700000', '[]', '', '500000', '120.00',"
                " '2026-01-06', '', '', '', 'x')")
    con.commit()
    srv_mod._ensure_schema(con)
    cols = [r[1] for r in con.execute(
        "PRAGMA table_info(account_states)").fetchall()]
    assert "loan_interest_last_date" in cols              # ALTER 加列
    st = srv_mod._load_account(con, "S2026Q1", "alice")
    assert st.loan_interest_last_date == ""               # 旧行 '' 游标（窗未起 ⛔ 假窗）
    assert st.loan_interest_accrued == D("120.00")        # 既有应计不动
    # save 往返：游标持久化
    from dataclasses import replace as _replace
    srv_mod._save_account(con, "S2026Q1",
                          _replace(st, loan_interest_last_date="2026-01-09"),
                          "alice")
    con.commit()
    st2 = srv_mod._load_account(con, "S2026Q1", "alice")
    assert st2.loan_interest_last_date == "2026-01-09"    # 列往返
    con.close()


def test_g145_06_borrow_cursor_anchor_and_stale_asof_guard(srv):
    """⑥ borrow 游标锚 e2e：新借置游标（游戏日）+ 游标已前 ⇒ 陈 as_of
    ⛔ 回退双收（advance 无成交不推游戏日实锤——1 日窗 on 1000 + 续窗 on
    2000，两窗各按各本金 ⛔ 重叠重收）。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/trade/buy",     # 游戏日 01-06
                 {"symbol_id": "3000002", "qty": 10,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "alice"})[0] == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 逐日走格（01-06→01-07→01-08 =
    # 1 日 + 1 日窗，合计 2 自然日 × 1000 × 0.0005 = 1.00——原单跳窗同值）。
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-07", "player_id": "alice"})[0] == 200
    code, _a1 = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-08", "player_id": "alice"})
    assert code == 200
    code, loan = _get(url + "/season/S2026Q1/loan/alice")
    assert D(loan["interest_accrued"]) == D("1.00")       # 1000 × 2 日 × 0.0005（游标 01-06→01-08）
    # 再借（游戏日仍 01-06——advance 无成交不推 last_trade_date ⇒ 陈 as_of）
    code, b2 = _post(url + "/season/S2026Q1/loan/borrow",
                     {"amount": "1000", "player_id": "alice"})
    assert code == 200 and b2["loan_principal"] == "2000"
    con = sqlite3.connect(str(db))
    cur = con.execute("SELECT loan_interest_last_date FROM account_states"
                      " WHERE season_id='S2026Q1' AND player_id='alice'"
                      ).fetchone()[0]
    con.close()
    assert cur == "2026-01-08"                            # 游标已前 ⇒ 陈 as_of（01-06）⛔ 回退
    code, _a2 = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-10", "player_id": "alice"})
    assert code == 200
    code, loan2 = _get(url + "/season/S2026Q1/loan/alice")
    assert D(loan2["interest_accrued"]) == D("3.00")      # 1.00 + 2000 × 2 日 × 0.0005（⛔ 5.00 重叠重收）
