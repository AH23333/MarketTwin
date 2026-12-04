# tests/api/test_g193_b295_guest_session.py —— G193 per-session 游客账户（B295/D295）
# 判据（B194 开放项②兑现）：
#   ① 签发：公开本地 POST /guest/session ⇒ 游客 pid（guest-<12hex>）+ token + players
#      行（owner NULL）+ RUNNING 季 100 万账户；同 X-Guest-Token 重取幂等（同 pid/
#      token + reused，⛔ 初始资金双发）；坏 season_id 400；guest- 前缀 ⛔ 注册（400）。
#   ② 鉴权与隔离：X-Guest-Token 只放行本人 pid 写面（trade 成交）；无 token/跨游客/
#      伪造/过期 token ⇒ 401；过期会话惰性清退。
#   ③ 榜单隔离：/players、/leaderboard、/seasons 入季计数、定版池/成就面全排除
#      guest-（注册玩家照常入榜/定版；游客账户结算后仍在但不定版）。
#   ④ 重开/清理：过期会话重签发 = 换新 pid + 旧玩家/账户/回执清理（⛔ 幽灵行）。
#   ⑤ 源码锚 + js 产物 local 臂：服务端第三路鉴权/隔离 SQL、前端 ensureGuestContext/
#      X-Guest-Token/游客话术（缺产物 skip ⛔ 假红）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA 撤 _auth_write 游客臂
# ⇒ ②红；MB leaderboard 撤 NOT LIKE 过滤 ⇒ ③红；MC 重取不幂等（每次新 pid）⇒
# ①红；MD 清理撤 players/account_states 删除 ⇒ ④红；ME panels-core 游客分支撤
# ⇒ ⑤红。
import datetime as dt
import json
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B295"
SID = "S2026Q1"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 × 3 ts（首单成交臂）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0]}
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
    """BLIND 快照 + 干净 audit（settle 服务端重算面——G079 同款最小形）。"""
    good = root / "b295-guest-session"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": SID,
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-06", "close": "10.0"},
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-07", "close": "11.0"},
        ],
        "reveal_schedule": [["2026-01-06", 1]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "brute_force_guard_clean": True}),
                                      encoding="utf-8")


def _expected_claim():
    """独立复算 settle claim（单标的等权——G079 同构）。"""
    r = 11.0 / 10.0 - 1.0
    return {"sharpe": 0.0, "cum_ret": round(r, 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g193.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db
    srv_.shutdown()


def _req(url, body=None, secret=None, guest_token=None, method="POST"):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    if guest_token:
        req.add_header("X-Guest-Token", guest_token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _post(url, body, secret=None, guest_token=None):
    return _req(url, body, secret=secret, guest_token=guest_token)


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _open(url):
    code, obj = _post(url + f"/season/{SID}/open", {}, secret=SECRET)
    assert code == 200, obj


def _guest(url, body=None):
    code, obj = _post(url + "/guest/session", body if body is not None else {"season_id": SID})
    assert code == 200, obj
    return obj


def test_g193_1_create_reuse_and_register_reserved(srv):
    """① 签发/幂等重取/初始资金单发/坏季 400/guest- 前缀 ⛔ 注册。"""
    url, db = srv
    _open(url)
    code, bad = _post(url + "/guest/session", {"season_id": "bad"})
    assert code == 400 and "season_id" in bad["error"]
    g = _guest(url)
    assert re.fullmatch(r"guest-[0-9a-f]{12}", g["player_id"]), g
    assert g["display_name"].startswith("游客 ")
    assert g["season_id"] == SID and g["joined"] is True and g["reused"] is False
    assert g["guest_token"] and g["expires_at"]
    # 同 token 重取：同人同 token（⛔ 换人/⛔ 双发资金）
    code, again = _post(url + "/guest/session", {"season_id": SID},
                        guest_token=g["guest_token"])
    assert code == 200 and again["reused"] is True
    assert again["player_id"] == g["player_id"]
    assert again["guest_token"] == g["guest_token"]
    con = sqlite3.connect(str(db))
    prow = con.execute("SELECT display_name, owner_username FROM players"
                       " WHERE player_id=?", (g["player_id"],)).fetchone()
    arows = con.execute("SELECT account_id, cash FROM account_states"
                        " WHERE season_id=? AND player_id=?",
                        (SID, g["player_id"])).fetchall()
    con.close()
    assert prow is not None and prow[1] is None          # owner NULL——⛔ 档案认领
    assert len(arows) == 1
    assert arows[0][0] == f"acct-{SID}:{g['player_id']}"
    assert D(arows[0][1]) == D("1000000")                # 初始资金同源 D102
    # guest- 前缀 = 保留（注册面 ⛔ 占用/劫持判别前缀）
    code, rj = _post(url + "/player/register",
                     {"player_id": "guest-aaaaaaaaaaaa", "display_name": "x"},
                     secret=SECRET)
    assert code == 400 and "保留前缀" in rj["error"]


def test_g193_2_write_auth_third_path(srv):
    """② X-Guest-Token 只放行本人写面；无/跨/伪造/过期 ⇒ 401；过期惰性清退。"""
    url, db = srv
    _open(url)
    # CORS 预检必须放行 X-Guest-Token（漏放行 = 浏览器 fetch 拒发——G127⑦ 实锤）
    req = urllib.request.Request(url + "/guest/session", method="OPTIONS")
    with urllib.request.urlopen(req, timeout=10) as r:
        assert r.status == 204
        assert "X-Guest-Token" in r.headers["Access-Control-Allow-Headers"]
    ga = _guest(url)
    gb = _guest(url)
    trade = {"player_id": ga["player_id"], "symbol_id": "3000001",
             "qty": 100, "trade_date": "2026-01-05"}
    # 本人 token ⇒ 成交（100 万 − 1100 − 5.01 费）
    code, obj = _post(url + f"/season/{SID}/trade/buy", trade,
                      guest_token=ga["guest_token"])
    assert code == 200, obj
    assert D(obj["cash"]) == D("998894.99")
    # 无 token / 他人 token / 伪 token ⇒ 401（⛔ 公共演示账户臂沾光——pid 非 MVP）
    assert _post(url + f"/season/{SID}/trade/buy", trade)[0] == 401
    assert _post(url + f"/season/{SID}/trade/buy", trade,
                 guest_token=gb["guest_token"])[0] == 401
    assert _post(url + f"/season/{SID}/trade/buy", trade,
                 guest_token="forged-token")[0] == 401
    # 游客 A token ⛔ 写游客 B 的 pid
    cross = dict(trade, player_id=gb["player_id"])
    assert _post(url + f"/season/{SID}/trade/buy", cross,
                 guest_token=ga["guest_token"])[0] == 401
    # 过期会话 ⇒ 401 + 行惰性清退
    con = sqlite3.connect(str(db))
    con.execute("UPDATE guest_sessions SET expires_at=? WHERE token=?",
                ("2000-01-01T00:00:00+00:00", ga["guest_token"]))
    con.commit()
    con.close()
    assert _post(url + f"/season/{SID}/trade/buy", trade,
                 guest_token=ga["guest_token"])[0] == 401
    con = sqlite3.connect(str(db))
    n = con.execute("SELECT COUNT(*) FROM guest_sessions WHERE token=?",
                    (ga["guest_token"],)).fetchone()[0]
    con.close()
    assert n == 0


def test_g193_3_leaderboard_and_settle_isolation(srv):
    """③ 榜单/名单/计数/定版/成就全排除 guest-；注册玩家照常。"""
    url, db = srv
    _open(url)
    # 注册玩家 alice（入季）+ 游客 G
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"},
                 secret=SECRET)[0] == 200
    assert _post(url + f"/season/{SID}/join", {"player_id": "alice"},
                 secret=SECRET)[0] == 200
    g = _guest(url)
    code, ls = _get(url + f"/season/{SID}/players")
    assert code == 200
    assert [p["player_id"] for p in ls["players"]] == ["alice"]
    code, lb = _get(url + f"/season/{SID}/leaderboard")
    assert code == 200 and lb["count"] == 1
    assert [e["player_id"] for e in lb["entries"]] == ["alice"]
    code, ss = _get(url + "/seasons")
    assert code == 200
    row = [s for s in ss["seasons"] if s["season_id"] == SID][0]
    assert row["player_count"] == 1 and row["results_count"] == 0   # 游客 ⛔ 计入入季数
    # 批量结算：定版池/成就面 ⛔ 游客；游客账户行仍在（不参与定版）
    code, st = _post(url + f"/season/{SID}/settle",
                     {"client_claim": _expected_claim()}, secret=SECRET)
    assert code == 200, st
    con = sqlite3.connect(str(db))
    frozen = con.execute("SELECT player_id, final_rank FROM season_results"
                         " WHERE season_id=? ORDER BY final_rank", (SID,)).fetchall()
    ach = [r[0] for r in con.execute("SELECT player_id FROM achievements").fetchall()]
    guest_acc = con.execute("SELECT COUNT(*) FROM account_states"
                            " WHERE season_id=? AND player_id=?",
                            (SID, g["player_id"])).fetchone()[0]
    con.close()
    assert frozen == [("alice", 1)]                     # 游客 ⛔ 定版
    assert all(not p.startswith("guest-") for p in ach)  # 游客 ⛔ 成就
    assert guest_acc == 1
    code, rep = _get(url + f"/season/{SID}/report")
    assert code == 200 and [e["player_id"] for e in rep["entries"]] == ["alice"]
    code, lb2 = _get(url + f"/season/{SID}/leaderboard")
    assert code == 200 and [e["player_id"] for e in lb2["entries"]] == ["alice"]


def test_g193_4_expired_reissue_cleanup(srv):
    """④ 过期会话重签发 = 新 pid + 旧玩家/账户清理（⛔ 幽灵行）。"""
    url, db = srv
    _open(url)
    g = _guest(url)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE guest_sessions SET expires_at=? WHERE token=?",
                ("2000-01-01T00:00:00+00:00", g["guest_token"]))
    con.commit()
    con.close()
    code, g2 = _post(url + "/guest/session", {"season_id": SID},
                     guest_token=g["guest_token"])
    assert code == 200 and g2["reused"] is False
    assert g2["player_id"] != g["player_id"]
    assert g2["guest_token"] != g["guest_token"]
    con = sqlite3.connect(str(db))
    old_p = con.execute("SELECT COUNT(*) FROM players WHERE player_id=?",
                        (g["player_id"],)).fetchone()[0]
    old_a = con.execute("SELECT COUNT(*) FROM account_states WHERE player_id=?",
                        (g["player_id"],)).fetchone()[0]
    new_a = con.execute("SELECT COUNT(*) FROM account_states WHERE player_id=?",
                        (g2["player_id"],)).fetchone()[0]
    con.close()
    assert old_p == 0 and old_a == 0                     # 过期游客行清退
    assert new_a == 1                                    # 新会话账户就位


def test_g193_6_explicit_reset_revokes_old_token(srv):
    """⑥ B296：reset=true 显式重开——新 pid/token + 旧 token 写面立即 401；
    旧账户不随请求删除（保留至 TTL 清理），新账户 100 万。"""
    url, db = srv
    _open(url)
    g = _guest(url)
    code, g2 = _post(url + "/guest/session", {"season_id": SID, "reset": True},
                     guest_token=g["guest_token"])
    assert code == 200 and g2["reused"] is False
    assert g2["player_id"] != g["player_id"]
    assert g2["guest_token"] != g["guest_token"]
    trade = {"player_id": g["player_id"], "symbol_id": "3000001",
             "qty": 100, "trade_date": "2026-01-05"}
    assert _post(url + f"/season/{SID}/trade/buy", trade,
                 guest_token=g["guest_token"])[0] == 401
    con = sqlite3.connect(str(db))
    old_p = con.execute("SELECT COUNT(*) FROM players WHERE player_id=?",
                        (g["player_id"],)).fetchone()[0]
    new_cash = con.execute("SELECT cash FROM account_states WHERE player_id=?",
                           (g2["player_id"],)).fetchone()[0]
    con.close()
    assert old_p == 1                     # 旧账户留档至过期清理（⛔ 请求链内删账）
    assert D(new_cash) == D("1000000")


def test_g193_5_source_anchors_and_js_local_arm():
    """⑤ 源码锚：服务端第三路鉴权/隔离 SQL + 前端会话接线/游客话术。"""
    root = Path(__file__).resolve().parents[2]
    server = (root / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    for frag in ("guest_sessions", "X-Guest-Token", "_is_guest(",
                 "NOT LIKE 'guest-%'", "GUEST_SESSION_MAX"):
        assert frag in server, f"服务端锚在场：{frag}"
    api_ts = (root / "apps" / "web" / "src" / "api.ts").read_text(encoding="utf-8")
    assert "ensureGuestContext" in api_ts and "X-Guest-Token" in api_ts
    assert 'markettwin.guest.token' in api_ts
    main = (root / "apps" / "web" / "src" / "main.ts").read_text(encoding="utf-8")
    assert "ensureGuestContext" in main
    assert "游客直接玩（无需注册）" in main
    core = (root / "apps" / "web" / "src" / "panels-core.ts").read_text(encoding="utf-8")
    assert "isGuestPlayer()" in core and "游客账户（本次会话专属）" in core
    # B296：显式重开入口 + 二次确认 + reset 签发链
    assert "重开一局（新游客账户）" in core
    assert "ensureGuestContext(true)" in core
    assert 'body.reset = true' in api_ts
    ov = (root / "apps" / "web" / "src" / "panels-overview.ts").read_text(encoding="utf-8")
    assert "isGuestPlayer()" in ov and "本次会话专属账户" in ov
    adm = (root / "apps" / "web" / "src" / "panels-admin.ts").read_text(encoding="utf-8")
    assert "isGuestPlayer()" in adm
    js = root / "apps" / "web" / "main.js"
    if js.exists():
        j = js.read_text(encoding="utf-8")
        assert "游客直接玩（无需注册）" in j and "本次会话专属" in j
