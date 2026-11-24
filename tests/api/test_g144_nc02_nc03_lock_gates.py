# tests/api/test_g144_nc02_nc03_lock_gates.py —— G144 NC-02/NC-03 锁面双刀
# （B242/D248）。判据：① NC-02 批量源码锚——批量结算持全锁序（ExitStack 按
# player_id 字典序一次抢占 ⛔ 死锁）+ settle/定版写全程锁内 commit 后放锁；
# 旧「逐玩家取放锁 + 尾部锁外 commit」形退场（并发 trade 读旧值覆写已结算行
# ——计息/强平回退）。② NC-02 单结算源码锚——commit 移入玩家锁内（top= 前）。
# ③ NC-02 e2e 行为臂——批量结算 2 玩家 + bot ⇒ SETTLED/定版即时可见 +
# 后继 trade 400 交易闸门。④ NC-03 源码锚——_bots_turn 锁内 claim 式幂等闸
# （UPDATE ... WHERE last_act_date<? + rowcount != 1——写串行化于 sqlite 单写者）
# + 旧「锁外陈读闸 + 尾部重复 UPDATE」形退场。⑤ NC-03 竞态模拟臂——陈读代理
# 注入 stale rows（并发窗确定性模拟）⇒ 同日已行动 bot 再入回合 = claim
# rowcount=0 ⇒ 零行动零扣款。⑥ NC-03 claim SQL 白盒（rowcount 1→0）+
# 同日 advance no-op 回归。
# 变异候选：批量退回逐玩家锁 + 锁外 commit ⇒ ①红；单结算 commit 移回锁外 ⇒
# ②红；claim 闸退场（回锁外陈读）⇒ ④⑤红；rowcount 判倒 ⇒ ⑥红。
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

SECRET = "witness-secret-D248"
SRC = Path(srv_mod.__file__).read_text(encoding="utf-8")


def _seg(start_marker: str, end_marker: str) -> str:
    """源码段截取（G141 源码锚同族——start_marker 起 end_marker 止）。"""
    i = SRC.index(start_marker)
    return SRC[i:SRC.index(end_marker, i)]


def _has_code(seg: str, needle: str) -> bool:
    """代码行含串判（注释行 ⛔ 计——文本锚命中注释 = 假阳性变异逃逸面）。"""
    return any(needle in ln and not ln.strip().startswith("#")
               for ln in seg.splitlines())


def _code_index(seg: str, needle: str) -> int:
    """代码行含串首现偏移（全段无 ⇒ -1——注释行 ⛔ 计）。"""
    off = 0
    for ln in seg.splitlines():
        if needle in ln and not ln.strip().startswith("#"):
            return off + ln.index(needle)
        off += len(ln) + 1
    return -1


def _code_line(seg: str, needle: str) -> str:
    """代码行含串首现行（无 ⇒ AssertionError——注释行 ⛔ 计）。"""
    for ln in seg.splitlines():
        if needle in ln and not ln.strip().startswith("#"):
            return ln
    raise AssertionError(f"代码行锚缺失：{needle!r}")


def _indent(line: str) -> int:
    """行缩进宽（块内性判——commit 须深于 with 行 = 在锁块内）。"""
    return len(line) - len(line.lstrip())


def _live_store(tmp_path):
    """LIVE 盘只读数据源（G085 同款）：3000001/3000002 × 3 ts。"""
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
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（G085 同款）。"""
    good = root / "b242-lock-gates"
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
    db = tmp_path / "g144.db"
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


def test_g144_01_nc02_batch_all_locks_commit_in_stack():
    """① NC-02 批量源码锚：ExitStack 全锁序（字典序抢占 ⛔ 死锁）+ 锁内
    commit；旧逐玩家锁形退场。"""
    seg = _seg("# 批量全员 + 赛季收口", "# 单结算指定玩家")
    assert _has_code(seg, "with _cl.ExitStack() as _locks:")
    assert _has_code(seg, "_locks.enter_context(_player_lock(sid, p_))")
    assert not _has_code(seg, "with _player_lock(sid, p_):")   # 旧逐玩家锁形退场
    k_enter = _code_index(seg, "_locks.enter_context(_player_lock(sid, p_))")
    k_commit = _code_index(seg, "con.commit()   # NC-02：锁内提交")
    assert k_enter != -1 and k_commit != -1 and k_enter < k_commit   # commit 在全锁序内
    _with = _code_line(seg, "with _cl.ExitStack() as _locks:")
    assert _indent(_code_line(seg, "con.commit()   # NC-02：锁内提交")) \
        > _indent(_with)                                  # commit 在 ExitStack 块内


def test_g144_02_nc02_single_commit_inside_lock():
    """② NC-02 单结算源码锚：commit 在玩家锁内（_settle_account 后、top=
    前）——放锁后 ⛔ 未提交窗。"""
    seg = _seg("# 单结算指定玩家", "top = players_out.get(")
    assert _has_code(seg, "with _player_lock(sid, pid):")
    k_settle = _code_index(seg, "_settle_account(")
    k_commit = _code_index(seg, "con.commit()")          # 段内 settle 后首个 commit
    assert k_settle != -1 and k_commit != -1 and k_settle < k_commit   # 锁内（top= 边界前）
    _with = _code_line(seg, "with _player_lock(sid, pid):")
    assert _indent(_code_line(seg, "con.commit()")) > _indent(_with)   # 在锁块内


def test_g144_03_nc02_batch_settle_e2e_settled_visible(srv):
    """③ NC-02 e2e 行为臂：批量结算（2 真玩家 + bot）⇒ SETTLED/定版即时
    可见（锁内 commit）+ 后继 trade 400 交易闸门。"""
    url, db, _, _ = srv
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "buyhold", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-06", "player_id": "alice"})[0] == 200
    code, obj = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200
    con = sqlite3.connect(str(db))
    status = con.execute(
        "SELECT status FROM seasons WHERE season_id='S2026Q1'").fetchone()
    results = con.execute(
        "SELECT player_id FROM season_results"
        " WHERE season_id='S2026Q1'").fetchall()
    con.close()
    assert status is not None and status[0] == "SETTLED"   # 锁内提交即时定版
    # B272/D276（GP-06）随动：定版池排除系统 bot（season_results 仅真玩家）
    assert {r[0] for r in results} == {"alice", "bob"}
    code, e = _post(url + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-06"})
    assert code == 400 and "交易闸门" in e["error"]        # SETTLED 后 trade 全闸拒


def test_g144_04_nc03_claim_gate_anchors():
    """④ NC-03 源码锚：锁内 claim 式幂等闸（UPDATE ... WHERE last_act_date<?
    + rowcount != 1）在场 + claim 在 per-bot 锁内 + 旧尾部重复 UPDATE 退场。"""
    seg = _seg("def _bots_turn", "def _shorts_view")
    assert _has_code(seg, '"UPDATE bots SET last_act_date=? WHERE season_id=?"')
    assert _has_code(seg, '" AND bot_id=? AND last_act_date<?"')
    assert _has_code(seg, ".rowcount != 1")
    # 旧尾部 UPDATE 形退场（claim 已置位——重复写退场）
    assert not _has_code(
        seg, 'con.execute("UPDATE bots SET last_act_date=? WHERE season_id=?'
             ' AND bot_id=?",')
    k_lock = _code_index(seg, "_player_lock(sid, bot_id)")
    k_claim = _code_index(seg, '"UPDATE bots SET last_act_date=? WHERE season_id=?"')
    assert k_lock != -1 and k_claim != -1 and k_lock < k_claim     # claim 在锁内


def test_g144_05_nc03_stale_rows_claim_blocks_double_action(srv):
    """⑤ NC-03 竞态模拟臂：陈读代理注入 stale rows（入口 SELECT 返回陈旧
    last_act=''——并发窗确定性模拟）⇒ 同日已行动 bot 再入回合：claim
    rowcount=0 ⇒ 零行动零扣款（旧形锁外陈读闸 ⇒ 双行动双扣款——本臂红）。"""
    url, db, tmp, st = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "momentum", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-06", "player_id": "alice"})[0] == 200
    con = sqlite3.connect(str(db))
    bot_id, strategy, universe_s, last_act = con.execute(
        "SELECT bot_id, strategy, universe, last_act_date FROM bots"
        " WHERE season_id='S2026Q1'").fetchone()
    cash_before = con.execute(
        "SELECT cash FROM account_states WHERE player_id=?", (bot_id,)
    ).fetchone()[0]
    assert last_act == "2026-01-06"                       # 首回合已占日（已提交）

    class _StaleBotsRows:                                 # 陈读代理（NC-03 注入面）
        def __init__(self, con_, stale_rows):
            self._con = con_
            self._stale = stale_rows

        def execute(self, sql, params=()):
            if sql.startswith(
                    "SELECT bot_id, strategy, universe, last_act_date"):
                class _Cur:
                    def __init__(self, rows):
                        self._rows = rows

                    def fetchall(self):
                        return self._rows
                return _Cur(self._stale)
            return self._con.execute(sql, params)

    out = srv_mod._bots_turn(_StaleBotsRows(con, [(bot_id, strategy,
                                                   universe_s, "")]),
                             st, "S2026Q1", dt.date(2026, 1, 6))
    cash_after = con.execute(
        "SELECT cash FROM account_states WHERE player_id=?", (bot_id,)
    ).fetchone()[0]
    con.close()
    assert out == []                                      # claim ⇒ ⛔ 二次行动
    assert cash_before == cash_after                      # 零扣款


def test_g144_06_nc03_claim_sql_rowcount_and_sameday_noop(srv):
    """⑥ NC-03 claim SQL 白盒（占日 rowcount=1 → 重复占日 rowcount=0）+
    同日 advance no-op 回归（bots 空——⛔ 双行动）。"""
    url, db, _, _ = srv
    _register_join(url, "alice", "Alice")
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "buyhold", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 200 and len(adv["bots"]) == 1          # bot 回合行动一次
    con = sqlite3.connect(str(db))
    bot_id = con.execute(
        "SELECT bot_id FROM bots WHERE season_id='S2026Q1'").fetchone()[0]
    cur = con.execute(
        "UPDATE bots SET last_act_date=? WHERE season_id=?"
        " AND bot_id=? AND last_act_date<?",
        ("2026-01-07", "S2026Q1", bot_id, "2026-01-07"))
    assert cur.rowcount == 1                              # claim 占日成功
    con.commit()
    cur = con.execute(
        "UPDATE bots SET last_act_date=? WHERE season_id=?"
        " AND bot_id=? AND last_act_date<?",
        ("2026-01-07", "S2026Q1", bot_id, "2026-01-07"))
    assert cur.rowcount == 0                              # 重复占日 ⇒ 0
    con.commit()
    con.close()
    code, adv2 = _post(url + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 200 and adv2["bots"] == []             # 同日 no-op
