# tests/api/test_g093_tutorial_quests.py —— G093 第一局任务链端到端（B181/D190 真实流程引导）
# 判据：GET /teaching/quest/<sid>/<pid> 公开面（⛔ secret）——完成态 = 真实库派生
#   ⛔ localStorage 打卡 ⛔ 预设文案假触发：Q1 join = 注册 ∧ 入季（players +
#   account_states 双行——D191/B183 游客成交 ⛔ 冒充完成）；Q2
#   first_fill = achievements first_trade 落账（成交口径——拒单也是课：LIMIT
#   不可成交拒单臂 Q2 保持未完成）；Q3 loan = loan_principal > 0（严格 > ⇒ noop
#   玩家 0 ⛔ 过；B195/E3 转选修——optional 键 ⛔ 拦毕业）；Q4 毕业关 = 前两必做
#   合取派生（join ∧ first_fill——⛔ 独立事实源：单过 Q1 ⛔ 毕业 / 零借款也毕业）；
#   未注册玩家 200 全未完成事实如实（⛔ 400——引导面要的就是「先去做」状态）；
#   跨季隔离（S2026Q1 完成 ⛔ S2026Q2 泄漏——三谓词全 season 域）；坏 sid/pid
#   400 格式闸；知识角端点零动（/teaching/levels 同源不漂移——D188 降级选修 ⛔ 破坏）。
# fixture：G087 同款 _live_store（3000001 g079 10/11/12 + 3000002 非封板中间
#   bar 20/21.5/25 volume 500000——市价 100 股次日 open 全额成交；LIMIT 20 <
#   exec 21.5 ⇒ 拒单臂零成交）。
# 变异候选：quest_status joined 改恒真 ⇒ 未注册臂红；first_fill 改 fills 响应
#   口径（⛔ 库现读）⇒ 拒单臂红；毕业关改独立打卡 ⇒ 合取臂红；loan 谓词 >= 0 ⇒
#   noop 0 本金臂红；route 丢 SEASON_RE/PLAYER_RE 闸 ⇒ 坏参臂红；levels 面
#   被顺手重构 ⇒ 知识角零动臂红。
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
    """LIVE 盘只读数据源（G087 同款）：3000001（10/11/12）+ 3000002 非封板
    中间 bar（20/21.5/25）——市价臂全额成交 / LIMIT 20 拒单臂零成交。"""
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
    db = tmp_path / "g093.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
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


def _quest(url, pid, sid="S2026Q1"):
    return _get(url + f"/teaching/quest/{sid}/{pid}")


def _flags(st):
    return [q["passed"] for q in st["quests"]]


def _evidence(st):
    return [q["evidence"] for q in st["quests"]]


def _register_join(url, pid, name, sid="S2026Q1"):
    assert _post(url + "/player/register",
                 {"player_id": pid, "display_name": name})[0] == 200
    assert _post(url + f"/season/{sid}/join", {"player_id": pid})[0] == 200


def test_g093_quest_chain_happy_path(srv):
    """主线四关真完成链：未注册全 F（证据如实）→ 入季 Q1 → 市价成交 Q2
    （毕业即亮——B195/E3 前两必做合取）→ 借款 Q3（选修补完）→ Q4 全程已派生；
    载荷形状（no 1-4 / key / target 跳转面 / optional 键 / 服务端事实
    evidence）；知识角 levels 端点零动（同源对拍）。"""
    url = srv
    code, st = _quest(url, "alice")                          # 未注册——事实如实
    assert code == 200                                        # 公开面 ⛔ secret
    assert _flags(st) == [False, False, False, False]
    # B270/P2① 随动：两态拆分后未注册态 evidence（原合并串「尚未注册或尚未入季」退场）
    assert _evidence(st) == ["尚未注册（到「我的·账号」注册保留战绩——游客演示账户的操作不计入）",
                             "成就「赛季首笔交易」未落账（成交口径——游客演示账户的成交不计入）",
                             "当前借款本金 0",
                             "必做任务（注册并入季、第一笔成交）尚未全部完成"]
    assert [q["no"] for q in st["quests"]] == [1, 2, 3, 4]
    assert [q["key"] for q in st["quests"]] == ["join", "first_fill",
                                                "loan", "graduation"]
    assert [q["target"] for q in st["quests"]] == ["p-auth", "p-trade",
                                                   "p-loan", ""]
    assert [q.get("optional", False) for q in st["quests"]] == [False, False,
                                                                True, False]   # B195/E3：Q3 选修键
    for q in st["quests"]:                                    # 载荷完备（引导文案面）
        assert all(q[k] for k in ("title", "task", "hint"))
    _register_join(url, "alice", "Alice")
    code, st = _quest(url, "alice")
    assert code == 200 and _flags(st) == [True, False, False, False]
    assert _evidence(st)[0] == "已注册并入季"
    code, obj = _post(url + "/season/S2026Q1/trade/buy",      # 市价 100 股——次日 open 11.0 成交
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "alice"})
    assert code == 200 and obj["fills"]
    code, st = _quest(url, "alice")
    assert _flags(st) == [True, True, False, True]            # 毕业关 = 前两必做合取派生（B195/E3：成交即毕业）
    assert _evidence(st)[1] == "成就「赛季首笔交易」已落账"
    assert _evidence(st)[3] == "必做任务（注册并入季、第一笔成交）已完成"
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 200000, "player_id": "alice"})[0] == 200
    code, st = _quest(url, "alice")
    assert _flags(st) == [True, True, True, True]             # 选修补完——毕业态维持（loan ⛔ 拦毕业）
    assert _evidence(st)[2] == "当前借款本金 200000"
    assert _evidence(st)[3] == "必做任务（注册并入季、第一笔成交）已完成"
    assert st["season_id"] == "S2026Q1" and st["player_id"] == "alice"
    code, lv = _get(url + "/teaching/levels")                 # 知识角端点零动
    assert code == 200
    from api.teaching import list_levels
    assert lv["levels"] == list_levels()
    assert len(lv["levels"]) >= 13                            # 15 关链健在（D188 降级 ⛔ 破坏）


def test_g093_quest_join_two_state(srv):
    """B270/P2①：任务 1 两态拆分——「尚未注册」与「已注册未入季」evidence 分立
    （B267 走查实锤：合并串「尚未注册或尚未入季」对刚注册者不可区分——入季引导
    无从跟进）；passed 语义不变（registered ∧ joined 合取——D191 游客 ⛔ 冒充）；
    三态递进：未注册 → 仅注册 → 注册并入季。"""
    url = srv
    code, st = _quest(url, "grace")                            # 态一：未注册
    assert code == 200 and _flags(st) == [False, False, False, False]
    assert _evidence(st)[0] == "尚未注册（到「我的·账号」注册保留战绩——游客演示账户的操作不计入）"
    assert _post(url + "/player/register",
                 {"player_id": "grace", "display_name": "Grace"})[0] == 200
    code, st = _quest(url, "grace")                            # 态二：已注册未入季（本刀核心）
    assert code == 200 and _flags(st) == [False, False, False, False]
    assert _evidence(st)[0] == "已注册，尚未入季（到「我的·账号」或「游戏主控台」点入季——初始资金 100 万到账）"
    assert _post(url + "/season/S2026Q1/join", {"player_id": "grace"})[0] == 200
    code, st = _quest(url, "grace")                            # 态三：已注册并入季
    assert code == 200 and _flags(st) == [True, False, False, False]
    assert _evidence(st)[0] == "已注册并入季"


def test_g093_quest_reject_is_a_lesson(srv):
    """拒单也是课：LIMIT 20 < exec open 21.5 ⇒ 零成交拒单——Q2 保持未完成
    （first_fill = 成交口径落账 ⛔ 下单口径）；随后市价成交才过 Q2。"""
    url = srv
    _register_join(url, "bob", "Bob")
    code, rej = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000002", "qty": 100,
                       "type": "LIMIT", "limit_price": "20",
                       "tif": "DAY",
                       "trade_date": "2026-01-05", "player_id": "bob"})
    assert code == 200 and rej["fills"] == [] and rej["rejects"]
    code, st = _quest(url, "bob")
    assert code == 200 and _flags(st) == [True, False, False, False]
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "player_id": "bob"})
    assert code == 200 and obj["fills"]
    code, st = _quest(url, "bob")
    assert _flags(st) == [True, True, False, True]           # B195/E3：前两必做即毕业（loan 选修 ⛔ 拦）


def test_g093_quest_graduation_is_conjunction(srv):
    """毕业关 = 前两必做合取派生（B195/E3）：①只过 Q1+Q3（入季+借款、零成交）
    ⇒ Q4 仍 F（⛔ 单过即毕业 ⛔ 独立打卡）；②过 Q1+Q2 零借款 ⇒ Q4 已 T
    （借钱关转选修 ⛔ 拦毕业——零借款毕业臂，E3 核心判据）。"""
    url = srv
    _register_join(url, "carol", "Carol")
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 2000, "player_id": "carol"})[0] == 200
    code, st = _quest(url, "carol")
    assert code == 200 and _flags(st) == [True, False, True, False]
    assert _evidence(st)[3] == "必做任务（注册并入季、第一笔成交）尚未全部完成"
    _register_join(url, "fred", "Fred")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "fred"})[0] == 200
    code, st = _quest(url, "fred")
    assert code == 200 and _flags(st) == [True, True, False, True]
    assert _evidence(st)[3] == "必做任务（注册并入季、第一笔成交）已完成"


def test_g093_quest_noop_player_zero_loan(srv):
    """noop 玩家（入季零动作）：loan_principal = 0 严格 > 边界 ⇒ Q3 F
    （>= 0 变异臂红——0 ⛔ 过）；证据串如实回显 0。"""
    url = srv
    _register_join(url, "dave", "Dave")
    code, st = _quest(url, "dave")
    assert code == 200 and _flags(st) == [True, False, False, False]
    assert _evidence(st)[2] == "当前借款本金 0"


def test_g093_quest_season_isolation(srv):
    """跨季隔离：S2026Q1 全链完成 ⇒ S2026Q2 全 F（三谓词全 season 域——
    account_states/achievements/loan 均复合 season 键 ⛔ 跨季泄漏）。"""
    url = srv
    _register_join(url, "erin", "Erin")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "erin"})[0] == 200
    assert _post(url + "/season/S2026Q1/loan/borrow",
                 {"amount": 2000, "player_id": "erin"})[0] == 200
    code, st1 = _quest(url, "erin", sid="S2026Q1")
    assert code == 200 and _flags(st1) == [True, True, True, True]
    code, st2 = _quest(url, "erin", sid="S2026Q2")
    assert code == 200 and _flags(st2) == [False, False, False, False]
    assert st2["season_id"] == "S2026Q2"


def test_g093_quest_bad_params(srv):
    """坏参格式闸：season_id ⛔ SYYYYQN ⇒ 400；player_id ⛔ 1-32 位字母数字_- ⇒ 400
    （引导面参数校验 ⛔ 越过格式闸直查库）。"""
    url = srv
    code, _ = _get(url + "/teaching/quest/2026Q1/alice")
    assert code == 400
    code, _ = _get(url + "/teaching/quest/S2026Q1/bad%20id!")
    assert code == 400
