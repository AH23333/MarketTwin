# tests/api/test_g170_b270_p2_quartet.py —— G170
# B270 P2 四刀棘轮（B267 走查发现池 P2×4——04 队列区 B268 建队条序三）：
# ① 任务 1 两态拆分——「尚未注册」与「已注册未入季」evidence 分立（B267 走查
#   实锤：合并串「尚未注册或尚未入季」对刚注册者不可区分——入季引导无从跟进）；
#   修法 = quest_status registered/joined 两事实分传 + 三态 evidence；passed
#   合取语义不变（D191 游客 ⛔ 冒充）。
# ② SETTLED 季死路轨——定版季回看仍亮任务 1「注册并入季」+ 去做 CTA（join 闸 =
#   RUNNING——D172 ⇒ 死路）+ 登录态 guest toast「用演示账户」错上下文；修法 =
#   refreshGuide 先行闸（状态源 syncSeasonStatus 单源）⇒ 封存轨（看排行榜 CTA
#   ⛔ 死路）+ toast 上下文修正。
# ③ 生成器说明书 RUNNING 季揭示面闸——S2026Q4 进行中生成器家族/五基准/Oracle
#   上界全显 vs「赛季结束后揭示」承诺；已授权裁决：SETTLED 后全显（ARCHIVED 同
#   归定版全显）；修法 = renderManual api 模式先行闸 + 锁定卡。
# ④ /seasons 入季数与名单/排行不同口径——console 入季数 8 vs 名单/排行 7 差一
#   （原裸 COUNT(account_states) 把 mvp-player 演示行计入）；修法 = players ⋈
#   account_states 内连（名单/排行/定版同口径）。
# 变异候选：MA registered 并回 joined（两态合并回潮）⇒ ①红；MB 撤先行闸（SETTLED
#   季任务轨复辟）⇒ ②红；MC 撤 renderManual 闸（揭示面提前暴露）⇒ ③红；MD 还原
#   裸 COUNT（mvp-player 计入回潮）⇒ ④红。
# 白盒源码/产物锚（G158④ js 产物 local 臂——skip-if-missing ⛔ 假红）+ ④ 行为 e2e。
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"
API = ROOT / "packages" / "api"


def test_g170_1_join_two_state_split():
    """① 任务 1 两态拆分源码锚：quest_status 两事实分参签名 + 三态 evidence 字面
    + passed 合取 + 合并串负锚（teaching/server 双面清零）+ server 接线分传锚。"""
    t = (API / "teaching.py").read_text(encoding="utf-8")
    assert "registered: bool, joined: bool" in t, "两事实分参签名（B270/P2①）"
    assert "已注册并入季" in t, "态三 evidence"
    assert "已注册，尚未入季（到「我的·账号」或「游戏主控台」点入季——初始资金 100 万到账）" in t, \
        "态二 evidence（本刀核心——刚注册者入季引导）"
    assert "尚未注册（到「我的·账号」注册保留战绩——游客演示账户的操作不计入）" in t, "态一 evidence"
    assert '"join": registered and joined' in t, "passed 合取语义不变（D191）"
    assert "B270/P2①" in t, "批注锚"
    # 负锚：合并串回潮（teaching 面 + server 接线面双清零）
    s = (API / "server.py").read_text(encoding="utf-8")
    for src in (t, s):
        assert "尚未注册或尚未入季" not in src, "合并串回潮 ⛔（B270/P2①）"
    assert "qs = quest_status(registered=_reg," in s, "server 接线两事实分传"


def test_g170_2_settled_guide_rail():
    """② SETTLED 季封存轨源码锚：renderSettledGuide 函数 + 封存文案 + 排行榜
    CTA + refreshGuide 先行闸（状态源单源 await 现读 + SETTLED 分支接管）+
    guest toast 上下文修正 + js 产物 local 臂。"""
    m = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "function renderSettledGuide(rail: HTMLElement): void" in m, "封存轨函数（B270/P2②）"
    assert "本季已结算（回看模式）——${SEASON} 任务链已封存" in m, "封存轨文案"
    assert 'rail.append(guideGoBtn("看排行榜 →", "p-leaderboard"));' in m, \
        "有用 CTA（本季战绩可查 ⛔ 死路）"
    # 先行闸：状态源单源 await 现读 + SETTLED 分支接管（join 类任务轨 ⛔ 渲染）
    assert "await syncSeasonStatus();\n  if (seq !== guideSeq) return;\n  if (SEASON_SETTLED) { spotlightClear(); renderSettledGuide(rail); return; }" in m, \
        "refreshGuide 先行闸（B270/P2②）"
    # guest toast 上下文修正（已登录 ⛔「用演示账户」话术；B295：per-session 游客
    # 账户——已登录臂直进 + 游客臂签发后 toast）
    assert 'if (getAuthToken()) {' in m and 'toast("已进入", "info")' in m, \
        "guest toast 上下文修正（B270/P2②；B295 结构随动）"
    # js 产物 local 臂（缺场 skip ⛔ 假红）
    p = WEB / "main.js"
    if p.exists():
        j = p.read_text(encoding="utf-8")
        assert "本季已结算（回看模式）" in j, "js 产物：封存轨文案"
        assert 'toast("已进入", "info")' in j, "js 产物：已登录直进 toast"


def test_g170_3_manual_reveal_gate():
    """③ 生成器说明书 RUNNING 季揭示面闸源码锚：renderManual api 模式先行闸 +
    锁定卡文案（「赛季结束后揭示」承诺兑现）+ js 产物 local 臂。"""
    lab = (SRC / "panels-lab.ts").read_text(encoding="utf-8")
    assert 'if (SRC === "api") {\n    await syncSeasonStatus();\n    if (!SEASON_SETTLED) {' in lab, \
        "RUNNING 先行闸（状态源单源——api 模式）"
    assert "本季进行中——揭示面未开放" in lab, "锁定卡标题（B270/P2③）"
    assert ("生成器家族、噪声底、基准分布与完美前视上界将在本季结算后揭示"
            "——进行中的赛季不提前透露。") in lab, "锁定卡文案（G097 禁词闸咬后改写 ⛔ ⛔ 记号）"
    assert "B270/P2③" in lab, "批注锚"
    p = WEB / "panels-lab.js"
    if p.exists():
        j = p.read_text(encoding="utf-8")
        assert "本季进行中——揭示面未开放" in j, "js 产物：锁定卡"
        assert "本季结算后揭示" in j, "js 产物：承诺文案"


def test_g170_4_seasons_count_consistency(tmp_path):
    """④ /seasons 入季数与名单同口径（行为 e2e）：alice 注册+入季 + mvp-player
    演示行（account_states 直插——游客成交同构形态：account_states 有行、players
    无行）⇒ player_count == 名单长 == 1（原裸 COUNT(account_states) 计入演示行
    差一根除）+ 内连子查询源码锚。"""
    import json
    import sqlite3
    import threading
    import urllib.error
    import urllib.request

    from api.server import make_server

    SECRET = "witness-secret-D274"
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g170.db",
                       secret=SECRET, live_store=None)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    url = f"http://127.0.0.1:{srv_.server_address[1]}"
    try:
        def _post(path, body):
            req = urllib.request.Request(
                url + path, data=json.dumps(body).encode(), method="POST",
                headers={"Content-Type": "application/json",
                         "X-Server-Secret": SECRET})
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        def _get(path):
            try:
                with urllib.request.urlopen(url + path, timeout=5) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())

        assert _post("/season/S2026Q1/open", {})[0] == 200
        assert _post("/player/register",
                     {"player_id": "alice", "display_name": "Alice"})[0] == 200
        assert _post("/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
        # mvp-player 演示行（游客成交同构——players 无行）
        con = sqlite3.connect(str(tmp_path / "g170.db"))
        con.execute(
            "INSERT INTO account_states (season_id, player_id, account_id, cash,"
            " positions, loan_principal, loan_interest_accrued, updated_at)"
            " VALUES ('S2026Q1','mvp-player','mvp','1000000','','0','0',"
            "'2026-01-01T00:00:00')")
        con.commit()
        raw = con.execute(
            "SELECT COUNT(*) FROM account_states WHERE season_id='S2026Q1'"
        ).fetchone()[0]
        con.close()
        assert raw == 2, "fixture 形态：account_states 2 行（alice + mvp-player 演示行）"
        code, obj = _get("/seasons")
        assert code == 200 and obj["count"] == 1
        s1 = obj["seasons"][0]
        # B270/P2④：入季数 == 名单长（原伤：console 8 vs 名单/排行 7 差一）
        assert s1["player_count"] == 1, "入季数与名单同口径（mvp-player 演示行 ⛔ 计入）"
        code, pl = _get("/season/S2026Q1/players")
        assert code == 200 and len(pl["players"]) == 1
        assert pl["players"][0]["player_id"] == "alice"
        assert s1["player_count"] == len(pl["players"]), "入季数 == 名单长（同口径不变式）"
    finally:
        srv_.shutdown()
    # 源码锚：players ⋈ account_states 内连子查询（裸 COUNT 回潮即咬）
    s = (API / "server.py").read_text(encoding="utf-8")
    assert '" (SELECT COUNT(*) FROM account_states a"' in s
    assert '"  JOIN players p ON p.player_id = a.player_id"' in s, \
        "入季数子查询内连锚（B270/P2④）"

