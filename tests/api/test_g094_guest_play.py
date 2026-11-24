# tests/api/test_g094_guest_play.py —— G094 先玩后注册游客臂端到端（B183/D191 恢复先玩后注册）
# 判据：路人零凭证（无 secret 无 token）首单即成交——欢迎语承诺 = 真路：
#   ① 游客买（pid 缺省 = MVP_ACCOUNT_ID）无头 200 成交——mvp 隐式在籍（D173）
#     + 默认初始资金 100 万（D102）+ 游客臂免鉴权（D191 _auth_write 置顶臂）；
#   ② 游客借贷无头 200（loan 面 _auth_write 同族——完整游客循环交易+借贷）；
#   ③ 游客成就 ⛔ 落账（_grant_achievement players 无行 ⇒ False——「注册才算数」
#     语义自洽：游客成交不领成就）；档案面 404（无主成就 ⛔ 可见）；
#   ④ 教学任务链诚实（D191 quest joined = 注册 ∧ 入季双事实）：游客成交后
#     Q1 仍 F（mvp account_states 有行但 players 永无行——保留字 ⛔ 注册），
#     Q2 仍 F（成就 ⛔ 落账）——游客成交 ⛔ 冒充任务完成；
#   ⑤ 管理面不受游客臂影响：无头 open/settle/archive 401（_check_secret 独立闸
#     ⛔ _auth_write 游客臂沾光）；
#   ⑥ 游客臂 = mvp 专属：显式玩家无头 401；注册劫持 mvp-player 400 保留字
#     （secret 在手同拒——防线零漂移）；join mvp-player 400 未注册（隐式在籍
#     ⛔ join 双发初始资金）。
# fixture：G093 同款 _live_store（3000001 10/11/12 + 3000002 20/21.5/25——
#   市价 100 股次日 open 全额成交）。
# 变异候选：游客臂删（_auth_write pid==MVP 置顶 return True 去除）⇒ 无头买臂红
#   （401）；游客臂误全局化（return True 无 pid 判）⇒ alice 无头臂红；quest
#   joined 谓词漏注册闸（只查 account_states）⇒ 游客 Q1 诚实臂红；register
#   保留字闸丢 ⇒ 劫持臂红；_grant_achievement 放开 players 闸 ⇒ 游客成就臂红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D183"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（G093 同款）：3000001（10/11/12）+ 3000002（20/21.5/25）。"""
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


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    db = tmp_path / "g094.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _req(url, body=None, secret=None, method=None):
    """零凭证缺省请求器（游客臂判据的本体——headers 全空直发）。"""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"),
                                 headers={"Content-Type": "application/json"}
                                 if data else {})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g094_guest_first_trade_and_loan_zero_credentials(srv):
    """游客主循环：无头买 200 成交（默认初始资金扣款）→ 无头借 200；
    账户面回读 = 持仓 100 股 + loan_principal 200000（游客写面真落库）。"""
    url = srv
    code, obj = _req(url + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})          # 无 player_id ⇒ mvp 缺省
    assert code == 200, obj
    assert obj["fills"] and obj["fills"][0]["qty"] == 100
    assert obj["exec_date"] == "2026-01-06"                  # 次日 open 11.0 成交
    code, acct = _req(url + "/season/S2026Q1/account")       # pid 缺省 = mvp
    assert code == 200
    assert D(acct["cash"]) < D("1000000")                    # 初始资金真扣款（默认态非摆设）
    pos = [p for p in acct["positions"] if p["symbol_id"] == "3000001"]
    assert pos and pos[0]["qty"] == 100
    code, loan = _req(url + "/season/S2026Q1/loan/borrow",
                      {"amount": 200000})                    # 无头借贷——同 _auth_write 族
    assert code == 200, loan
    assert D(loan["loan_principal"]) == D("200000")
    code, acct2 = _req(url + "/season/S2026Q1/account")
    assert D(acct2["loan_principal"]) == D("200000")


def test_g094_guest_no_achievement_and_quest_honest(srv):
    """游客成交 ⛔ 成就 ⛔ 冒充任务：achievements 无行（_grant_achievement
    players 闸）；档案 404；教学链 Q1/Q2 全 F（evidence 如实——注册才算数）。"""
    url = srv
    assert _req(url + "/season/S2026Q1/trade/buy",
                {"symbol_id": "3000001", "qty": 100,
                 "trade_date": "2026-01-05"})[0] == 200
    code, st = _req(url + "/teaching/quest/S2026Q1/mvp-player")
    assert code == 200                                        # 公开面 ⛔ secret
    assert [q["passed"] for q in st["quests"]] == [False, False, False, False]
    assert st["quests"][0]["evidence"] == "尚未注册（到「我的·账号」注册保留战绩——游客演示账户的操作不计入）"   # B270/P2① 两态拆分随动（意图不变：游客如实未注册）
    assert st["quests"][1]["evidence"] == "成就「赛季首笔交易」未落账（成交口径——游客演示账户的成交不计入）"
    assert _req(url + "/player/mvp-player")[0] == 404         # 无主档案/成就面不可见


def test_g094_admin_faces_still_secret_gated(srv):
    """管理面游客臂零沾光：无头 open/settle/archive 全 401（_check_secret 独立闸）。"""
    url = srv
    for path, body in [("/season/S2026Q1/open", {}),
                       ("/season/S2026Q1/settle", {}),
                       ("/season/S2026Q1/archive", {})]:
        code, obj = _req(url + path, body)
        assert code == 401, (path, code, obj)


def test_g094_guest_arm_is_mvp_only_and_hijack_blocked(srv):
    """游客臂 = mvp 专属：显式玩家无头 401（alice 不沾光）；劫持 mvp-player
    注册 400 保留字（secret 在手同拒）；join mvp-player 400 未注册（隐式在籍
    ⛔ join 双发初始资金）。"""
    url = srv
    code, obj = _req(url + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 401, (code, obj)                           # 游客臂 ⛔ 全局化
    code, obj = _req(url + "/player/register",
                     {"player_id": "mvp-player", "display_name": "劫持"},
                     secret=SECRET)
    assert code == 400 and "保留字" in obj["error"]
    code, obj = _req(url + "/season/S2026Q1/join",
                     {"player_id": "mvp-player"}, secret=SECRET)
    assert code == 400 and "未注册" in obj["error"]
