# tests/api/test_g174_b274_shadow_rank.py —— G174
# B274/D278（GP-06 备选「bot 影子名次」——放榜面 UX 收口）：用户方向令
# 「专注用户交互和产品设计，而不是死磕过程正确性」——本闸随行轻量化
# （变异矩阵记录在案 ⛔ 本轮全跑；全量单跑）。
# 判据四臂：
#   ① e2e：alice + 2×buyhold bot 同池 → leaderboard is_bot 旗标（alice False /
#      bot True——bots.is_system_bot 单源）→ 批量结算定版 → report 恰 alice
#      （GP-06 定版池排除 bot——rank 1）→ leaderboard 运行时榜含 bot 语义不变
#      （D174/D182——is_bot 旗标仍稳定在位）。
#   ② server 源码锚：leaderboard handler is_bot 接线（写点 _bots.is_system_bot
#      + wire 出点 e["is_bot"]）+ settle 定版池排除锚（GP-06 B272 在位 ⛔ 回潮）。
#   ③ FE 源码锚：panels-admin 放榜面（settled 双取 report + repRank 定版名次 +
#      「影」行 lb-shadow + AI 旗标 lb-ai + 「不计名次」文案面 + 降级诚实臂 +
#      G155 三字面保留〔终榜前缀/本榜为最终名次/MVP 模板〕）+ types.ts is_bot +
#      styles.css .lb-shadow/.lb-ai。
#   ④ js 产物 local 臂（缺场 skip ⛔ 假红）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA server 撤 is_bot
#   旗标（e["is_bot"] 出点删）⇒ ①红；MB FE 撤 repRank 定版名次（回实时名次）
#   ⇒ ③红；MC FE 撤 lb-shadow/「影」⇒ ③红；MD server settle 撤 bot 排除 ⇒
#   ①红（report 含 bot）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B274"
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
WEB = ROOT / "apps" / "web"
API = ROOT / "packages" / "api"


# ---------------- 源码锚臂 ----------------

def test_g174_2_server_anchors() -> None:
    """② server：leaderboard is_bot 接线双点 + settle 定版池排除（GP-06 在位）。"""
    sv = (API / "server.py").read_text(encoding="utf-8")
    seg = sv.split('parts[2] == "leaderboard"', 1)[1].split('parts[2] == "report"', 1)[0]
    assert "B274/D278（GP-06 备选「bot 影子名次」）" in seg, "leaderboard B274 注释锚"
    assert "from api import bots as _bots" in seg, "bots 单源导入（handler 内）"
    assert '"is_bot": _bots.is_system_bot(r[0])' in seg, "is_bot 写点（bots.is_system_bot 单源判别）"
    assert '"is_bot": e["is_bot"]' in seg, "is_bot wire 出点（响应字典）"
    st_seg = sv.split('parts[2] == "settle"', 1)[1]
    assert "if not _bots.is_system_bot(row[0])" in st_seg, \
        "GP-06 定版池排除 bot 在位（B272——⛔ 回潮 ⇒ report 含 bot）"
    assert "and not _is_guest(row[0])]" in st_seg, \
        "B295：定版池同时排除 guest- 游客（⛔ 回潮 ⇒ report 含游客）"


def test_g174_3_fe_anchors() -> None:
    """③ FE：放榜面定版名次 + AI 影子行 + 降级诚实臂 + G155 三字面保留。"""
    pa = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    seg = pa.split("export async function renderLeaderboard", 1)[1].split("\nexport ", 1)[0] \
        if "\nexport " in pa.split("export async function renderLeaderboard", 1)[1] \
        else pa.split("export async function renderLeaderboard", 1)[1]
    assert "let rep: ReportView | null = null;" in seg, "settled 双取 report（定版名次权威面）"
    assert "await api.report(SEASON)" in seg, "report 取数点"
    assert "repRank.set(e.player_id, e.rank)" in seg, "定版名次索引（GP-06 定版池——人类名次）"
    assert 'rankText = e.is_bot ? "影"' in seg, "AI 影子行名次列（「影」标记）"
    assert 'tr.className = "lb-shadow"' in seg, "影子行样式类（dimmed——不计名次）"
    assert '"lb-ai"' in seg, "AI 旗标（RUNNING 同显）"
    assert seg.count("不计名次") >= 4, "「不计名次」文案面（副标题/名次卡/横幅/图例）"
    assert "名次按人类玩家定版，AI 对手以影子行对照（不计名次）" in seg, "settled 副标题影子语义"
    assert "（定版成绩单不可得——按实时口径显示）" in seg, "降级诚实臂（⛔ 假定版名次）"
    assert "「影」= AI 对手影子行——按权益穿插对照，不计入定版名次/段位/奖牌（GP-06 定版池排除 bot）" in seg, \
        "表下图例（影子行语义单点解释）"
    # G155 三字面保留（放榜仪式不回潮）
    assert "终榜 · 已定格——名次不再随交易变动" in seg, "G155 ① 终榜前缀保留"
    assert "本榜为最终名次" in seg, "G155 ② 终榜定版文案保留"
    assert "👑 本季 MVP · ${mvp.display_name || mvp.player_id}" in seg, "G155 ③ MVP 卡标题模板保留"
    # G127 三分支诚实缺省保留
    assert "已登录但未入季" in seg and "游客走公共演示账户" in seg, "G127 我的名次三分支保留"
    ty = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "is_bot: boolean;" in ty, "types.ts is_bot 旗标"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".tbl-wrap tr.lb-shadow" in css, "影子行样式（dimmed）"
    assert ".lb-ai {" in css, "AI 旗标样式"


def test_g174_4_js_product_local() -> None:
    """④ js 产物 local 臂（缺场 skip ⛔ 假红——tsc emit 产物锚）。"""
    js = WEB / "panels-admin.js"
    if not js.exists():
        pytest.skip("panels-admin.js 缺场（tsc emit 未跑）——local 臂跳过")
    c = js.read_text(encoding="utf-8")
    assert "lb-shadow" in c, "js：影子行类"
    assert "lb-ai" in c, "js：AI 旗标类"
    assert "不计名次" in c, "js：影子行文案"
    assert "repRank" in c, "js：定版名次索引"


# ---------------- e2e（g156 fixture 族 + bots spawn/advance） ----------------

def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：g156 同款（3000001 10/11/12 + 3000002
    20/21.5/25；volume 500000——买入全额成交）。"""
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


def _write_probes(root: Path):
    """BLIND 快照（S2026Q1）+ 干净 audit——g156 同款形。"""
    good = root / "b274-q1"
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
    """独立复算 settle claim（等权组合两日收益——G078/G079/G156 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g174.db"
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
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g174_1_shadow_rank_e2e(srv):
    """① e2e：同池（alice + 2 bot）→ is_bot 旗标 → 批量结算定版 → report
    恰人类（GP-06）→ leaderboard 运行时榜含 bot 语义不变。"""
    url, db = srv
    # ---- 同池前提：alice 入季交易 + 种 2×buyhold bot + 推进（bot 回合挂 advance 尾）----
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
    code, bots = _post(url + "/season/S2026Q1/bots",
                       {"strategy": "buyhold", "count": 2})
    assert code == 200, f"bot spawn ⛔ {bots}"
    spawned = {b["bot_id"] for b in bots["bots"]} if isinstance(bots.get("bots"), list) else set()
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-06"})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-07"})[0] == 200
    # ---- is_bot 旗标（RUNNING 运行时榜——含 bot 语义 D174/D182 不变）----
    code, lb = _get(url + "/season/S2026Q1/leaderboard")
    assert code == 200, f"leaderboard ⛔ {lb}"
    emap = {e["player_id"]: e for e in lb["entries"]}
    assert "alice" in emap, "alice 在榜"
    assert emap["alice"]["is_bot"] is False, "alice is_bot=False（人类）"
    bot_ids = [p for p in emap if p.startswith("bot-")]
    assert len(bot_ids) == 2, f"恰 2 系统 bot 在榜（实得 {sorted(emap)}）"
    for b in bot_ids:
        assert emap[b]["is_bot"] is True, f"{b} is_bot=True（bots.is_system_bot 单源）"
    if spawned:
        assert spawned <= set(bot_ids), "spawn 回执 id 与榜单一致"
    # ---- 批量结算定版（GP-06：定版池排除 bot）----
    code, s = _post(url + "/season/S2026Q1/settle",
                    {"client_claim": _expected_metrics()})
    assert code == 200, f"批量结算 ⛔ {s}"
    # ---- report：定版面恰人类（bot 退出定版池——B272/D276）----
    code, rep = _get(url + "/season/S2026Q1/report")
    assert code == 200, f"report ⛔ {rep}"
    rmap = {e["player_id"]: e for e in rep["entries"]}
    assert set(rmap) == {"alice"}, f"定版面恰 alice（GP-06 排除 bot——实得 {sorted(rmap)}）"
    assert rmap["alice"]["rank"] == 1, "alice 定版名次 1（人类池内）"
    # ---- leaderboard：定版后运行时榜仍含 bot + is_bot 旗标稳定（两语义并行）----
    code, lb2 = _get(url + "/season/S2026Q1/leaderboard")
    assert code == 200
    emap2 = {e["player_id"]: e for e in lb2["entries"]}
    assert set(emap2) == set(emap), "运行时榜成员不变（含 bot——D174 语义）"
    for b in bot_ids:
        assert emap2[b]["is_bot"] is True, f"定版后 {b} is_bot 旗标仍稳定（影子行数据前提）"
