# tests/api/test_g155_rank_ceremony.py —— G155（B253/T-07+N-04）：放榜仪式三刀 + 称号阶梯。
# 判据（卷 22 R-02/R-03 实跑立行 + 卷 17 N-04/素材 F + 卷 25 弹药包成品代码）：
#   ① 刀一副标题分态：settled 判定 = api.seasonStatus 服务端权威（卷 25 雷②
#     fallback 现读落地：main.ts 无 SEASON_STATUS 现成符号——顶栏「季末已过」
#     纯日历派生 ⛔ 状态源；⛔ URL 劈分第二套现读）；RUNNING 原文逐字保留
#     （⛔ 仪式泄漏实时赛季）；状态不可得 ⇒ RUNNING 缺省（诚实缺省 ⛔ 假终榜）；
#     放榜日 = settled_at 日期面（服务端定版时刻——slice(0,10) 展示派生）；
#   ② 刀二终榜横幅：「🏆 {sid} · 放榜」+「人入季」+「季末」+「本榜为最终名次」
#     + settled 门（实时赛季零仪式——「放榜」一词只在放榜时出现，术语双轨纪律）；
#     季末 = seasonQuarterEnd 日历派生（B253 自 main.ts 迁居 panels-core 单实现
#     ——G123 锚随动，两导入 ⛔ 第二套派生）；
#   ③ 刀三 MVP 首行卡：「👑 本季 MVP」+ rank===1 + settled 门 + entries>0 门
#     + titleFor 接线 + 权益展示 + 称号空 ⇒ 诚实缺省文案（⛔ 假称号）；
#   ④ N-04 称号阶梯（素材 F 逐字）：常客（3 枚奖牌）＞连登台（2 枚奖牌）＞
#     初登场（first_trade）；GET /player 公开端点现读派生 ⛔ 新库表新端点（素材 F
#     注记）；素材 F 后两档（面具学者/三盘哲学家）条件含教学面——B178 纪律
#     （教学零库表零会话，进度客户端 localStorage 自治）⇒ 他人教学面服务端不可
#     派生，本榜诚实不授（⛔ 假称号）；
#   ⑤ 仪式数据契约 e2e（双季真跑）：隐式 RUNNING 前提（无行 = RUNNING 视图
#     D172 ②）⇒ SETTLED + settled_at（刀一/刀二输入——DB 对拍）+ leaderboard
#     rank-1（刀三输入）+ /player 跨季奖牌留档累积 + first_trade（titleFor 输入）
#     + 阶梯 witness 镜像（素材 F 映射独立复算：初登场 → 连登台升档）+
#     无 first_trade 奖牌主 ⛒ 初登场（诚实缺省负臂）。
# 变异候选：副标题 settled 分支删除 ⇒ ①红；横幅/MVP 卡 settled 门拆 ⇒ ②③红；
#   阶梯删 first_trade 臂（初登场永空）⇒ ④红 + ⑤初登场镜像臂红；medals 过滤
#   漏值/计数口径漂移 ⇒ 连登台臂红；status 源改 URL 劈分 ⇒ ①⑤红。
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

SECRET = "witness-secret-B253"
SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


# ---------------- 源锚臂（panels-admin.ts 三刀 + 阶梯） ----------------

def _admin_src() -> str:
    return (SRC / "panels-admin.ts").read_text(encoding="utf-8")


def test_g155_1_subtitle_split_state() -> None:
    """① 刀一副标题分态：服务端权威状态源 + RUNNING 原文逐字 + 诚实缺省。
    （B254/T-06 随动·卷 25 雷④ 兑现：状态源迁 panels-core syncSeasonStatus 单源
    ——本面板消费 SEASON_SETTLED/SEASON_SETTLED_LABEL，⛔ 第二套 fetch。）"""
    pa = _admin_src()
    assert "await syncSeasonStatus()" in pa, "settled 状态源 = panels-core syncSeasonStatus 单源（卷 25 雷④）"
    assert "const settled = SEASON_SETTLED;" in pa, "settled 消费共用单源（⛔ 本面板第二套 fetch）"
    assert "api.seasonStatus(SEASON)" not in pa, "本地 fetch 退场（只读横幅同源）"
    pc = (SRC / "panels-core.ts").read_text(encoding="utf-8")
    assert "await api.seasonStatus(SEASON)" in pc, "服务端权威现读单源落 panels-core"
    assert 'st.status !== "RUNNING"' in pc, "settled 判定（ARCHIVED 同归终榜）"
    assert "状态不可得——RUNNING 缺省" in pc, "状态不可得 ⇒ RUNNING 缺省（诚实缺省 ⛔ 假终榜）"
    assert "st.settled_at.slice(0, 10)" in pc, "放榜日 = settled_at 日期面（展示派生）"
    assert "终榜 · 已定格——名次不再随交易变动" in pa, "SETTLED 分支文案（卷 25 刀一）"
    assert "赛季放榜于 " in pa, "放榜日插值"
    assert "入季玩家与 AI 对手同池——名次实时计算（每手交易后点 ⟳ 刷新）" in pa, \
        "RUNNING 分支原文逐字保留（⛔ 仪式泄漏实时赛季）"


def test_g155_2_settled_banner() -> None:
    """② 刀二终榜横幅：放榜仪式第一层 + settled 门 + 季末单源派生。"""
    pa = _admin_src()
    assert "if (settled) {" in pa, "横幅 settled 门（实时赛季零仪式）"
    assert "· 放榜`" in pa and "🏆 ${SEASON} · 放榜" in pa, "横幅标题（卷 17 N-04 术语双轨——「放榜」只在放榜时出现）"
    assert "本榜为最终名次" in pa, "终榜定版文案"
    assert "人入季" in pa, "入季计数随榜"
    assert "季末 ${qEnd}" in pa, "季末标签插值"
    assert "seasonQuarterEnd(SEASON)" in pa, "季末 = seasonQuarterEnd 单源派生（panels-core 迁居后同源）"


def test_g155_3_mvp_card() -> None:
    """③ 刀三 MVP 首行卡：置顶展示位 + 双门（settled ∧ entries>0）+ titleFor 接线。"""
    pa = _admin_src()
    # B274/D278 随动（GP-06 备选「bot 影子名次」）：MVP 双门随 report 定版面
    # （settled ∧ 定版有人）——rep 在 ⇒ 定版 entries 门；降级臂回实时 entries。
    assert "if (settled && (rep ? rep.entries.length > 0 : r.entries.length > 0)) {" in pa, \
        "MVP 卡双门（settled ∧ 有入季者——B274 定版面优先/降级实时）"
    assert "👑 本季 MVP · ${mvp.display_name || mvp.player_id}" in pa, "MVP 卡标题（卷 25 刀三）"
    assert "e.rank === 1" in pa, "MVP = rank 1（定版名次单源）"
    assert "border-color:var(--warn)" in pa, "MVP 卡视觉隔离"
    assert "await titleFor(mvp)" in pa, "称号阶梯接线（N-04）"
    assert "权益 ${mvp.equity} ——${title}" in pa, "权益 + 称号展示"
    assert "称号暂缺——诚实缺省" in pa, "称号空 ⇒ 诚实缺省文案（⛔ 假称号）"


def test_g155_4_title_ladder() -> None:
    """④ N-04 称号阶梯（素材 F 逐字）：GET /player 派生 + 教学面两档诚实不授。"""
    pa = _admin_src()
    assert "async function titleFor" in pa, "阶梯函数在位"
    body = pa.split("async function titleFor", 1)[1].split("\n}", 1)[0]
    assert "api.player(mvp.player_id)" in body, "GET /player 公开端点现读（⛔ 新库表新端点——素材 F 注记）"
    assert "first_trade" in body, "初登场条件 = 首笔成交（素材 F 逐字）"
    for rung in ("常客", "连登台", "初登场"):
        assert rung in body, f"阶梯档位缺 {rung}（素材 F 逐字）"
    assert "medals >= 3" in body and "medals === 2" in body, "连登台（2 奖牌）/常客（3 奖牌）计数条件（素材 F 逐字）"
    for m in ("GOLD", "SILVER", "BRONZE"):
        assert f's.medal === "{m}"' in body, f"奖牌过滤缺 {m}（D176 ③ 全牌型计数）"
    assert "诚实不授" in pa, "教学面两档（面具学者/三盘哲学家）诚实不授注记（B178 零库表零会话）"
    assert "面具学者" not in body and "三盘哲学家" not in body, \
        "阶梯授予面 ⛒ 教学面两档（他人教学进度服务端不可派生 ⛔ 假称号）"


# ---------------- e2e 仪式数据契约（双季真跑——g087 同款 fixture 族） ----------------

def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：g087 同款（3000001 10/11/12 + 3000002
    20/21.5/25；volume 500000——100 股买入全额成交）。"""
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
    """BLIND 快照双季（S2026Q1 + S2026Q2 同盲池——_load_snapshot 按 season_id
    扫描多目录）+ 干净 audit（leak_clean）。"""
    for tag, sid in (("b253-q1", "S2026Q1"), ("b253-q2", "S2026Q2")):
        good = root / tag
        good.mkdir(parents=True)
        (good / "snapshot.json").write_text(json.dumps({
            "season_id": sid,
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
    """独立复算 settle claim（等权组合两日收益——G078/G079/G087 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g155.db"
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


def _ladder(prof):
    """素材 F 阶梯 witness 镜像（titleFor TS 实现的独立复算）：常客（3 奖牌）＞
    连登台（2 奖牌）＞初登场（first_trade）；教学面两档服务端不可派生 ⇒ 永不授予
    （与 ④ 诚实不授注记对拍）；两条件皆无 ⇒ 空串（称号诚实缺省）。"""
    medals = sum(1 for s in prof["seasons"]
                 if s.get("medal") in ("GOLD", "SILVER", "BRONZE"))
    first_trade = any(a["achievement_id"] == "first_trade"
                      for a in prof["achievements"])
    if medals >= 3:
        return "常客"
    if medals == 2:
        return "连登台"
    if first_trade:
        return "初登场"
    return ""


def test_g155_5_ceremony_data_contract(srv):
    """⑤ 仪式数据契约 e2e：双季真跑——刀一/二/三 + titleFor 的全部服务端输入
    现读对拍（status/settled_at/leaderboard rank-1/跨季奖牌/first_trade）。"""
    url, db = srv
    # ---- 刀一/二/三零仪式前提：隐式 RUNNING（无行 = RUNNING 视图——D172 ②）----
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "RUNNING" and st["settled_at"] is None
    _register_join(url, "alice", "Alice")
    _register_join(url, "bob", "Bob")
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    # ---- 刀一/刀二输入：SETTLED + settled_at（服务端权威状态源——DB 对拍）----
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED" and st["settled_at"]
    con = sqlite3.connect(str(db))
    db_settled = con.execute("SELECT settled_at FROM seasons"
                             " WHERE season_id='S2026Q1'").fetchone()[0]
    con.close()
    assert st["settled_at"] == db_settled, "settled_at 端点 = DB 同源（放榜日单源）"
    # ---- 刀三输入：leaderboard rank-1（MVP = alice）----
    code, lb = _get(url + "/season/S2026Q1/leaderboard")
    assert code == 200 and lb["count"] == 2
    mvp = lb["entries"][0]
    assert mvp["rank"] == 1 and mvp["player_id"] == "alice"
    # ---- titleFor 输入：/player 奖牌 + first_trade（单季 ⇒ 初登场）----
    code, prof = _get(url + "/player/alice")
    assert code == 200
    s1 = next(s for s in prof["seasons"] if s["season_id"] == "S2026Q1")
    assert s1["medal"] == "GOLD", "MVP 定版金牌（D176 ③）"
    assert any(a["achievement_id"] == "first_trade"
               for a in prof["achievements"]), "初登场条件（首笔成交）"
    assert _ladder(prof) == "初登场", "阶梯 witness 镜像（素材 F 映射独立复算）"
    # ---- 诚实缺省负臂：奖牌主无 first_trade ⇒ ⛒ 初登场（⛔ 假称号）----
    code, prof_bob = _get(url + "/player/bob")
    assert code == 200
    sb = next(s for s in prof_bob["seasons"] if s["season_id"] == "S2026Q1")
    assert sb["medal"] == "SILVER"
    assert not any(a["achievement_id"] == "first_trade"
                   for a in prof_bob["achievements"]), "bob 全程零成交"
    assert _ladder(prof_bob) == "", "无 first_trade ⇒ 空串（称号诚实缺省）"
    # ---- 双季：奖牌跨季留档累积（D171 ③）⇒ 连登台升档 ----
    _register_join(url, "alice", "Alice", sid="S2026Q2")
    _register_join(url, "bob", "Bob", sid="S2026Q2")
    assert _post(url + "/season/S2026Q2/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q2/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    code, st2 = _get(url + "/season/S2026Q2/status")
    assert code == 200 and st2["status"] == "SETTLED" and st2["settled_at"]
    code, prof2 = _get(url + "/player/alice")
    assert code == 200
    medals = [s.get("medal") for s in prof2["seasons"] if s.get("medal")]
    assert medals == ["GOLD", "GOLD"], "跨季奖牌留档累积（连登台计数输入）"
    assert _ladder(prof2) == "连登台", "2 奖牌升档（素材 F 连登台臂）"
