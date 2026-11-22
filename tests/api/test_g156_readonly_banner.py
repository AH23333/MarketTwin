# tests/api/test_g156_readonly_banner.py —— G156（B254/T-06）：赛季只读横幅 + 只读三面同源。
# 判据（卷 24 T-06 判据吸收：L-02/L-03/R-01 同挂共用状态源 + 卷 25 雷④ 单源 + 卷 24 成品句）：
#   ① 横幅 DOM + main 接线源锚：index.html #readonly-banner 挂点 + styles.css 视觉
#     （--warn 边框）+ main.ts paintReadonlyBanner 双形态（settled_at 缺 ⇒ 诚实无日期
#     ⛭ seasonQuarterEnd 季末假充放榜日）+ MT_SEASON_STATUS 事件驱动重画 +
#     boot/⟳ 双刷 syncSeasonStatus 接线（先接线后首刷 ⛔ 漏事件窗口）；
#   ② 共用状态源单源（卷 25 雷④ 兑现）：panels-core syncSeasonStatus 单源
#     （api.seasonStatus(SEASON) 唯一 fetch 点）+ 三导出（SEASON_STATUS/
#     SEASON_SETTLED/SEASON_SETTLED_LABEL）+ 事件派发；三消费面（总览 R-01/
#     持仓 L-03/终榜雷④）均 await syncSeasonStatus ⛔ 第二套现读；
#     panels-admin 本地 fetch 退场负锚；
#   ③ L-02 闸门文案翻译（卷 24 成品句逐字）：copy.ts errText 内 stripLedger 后、
#     switch 前 /交易闸门/ 臂——服务端 400「season ⛔ SETTLED——交易闸门（D172）」
#     工程词上屏翻译（SETTLED/ARCHIVED 同译；⛔ 改服务端契约）；
#   ④ L-03 持仓只读态源锚：renderAccount 表头「可卖」列注记
#     （赛季已放榜——持仓仅供回看）+ 可卖格灰化门（opacity 0.55）+ ro = SEASON_SETTLED
#     共用单源消费；
#   ⑤ e2e 只读契约真跑（g155 同款 fixture 族）：隐式 RUNNING（D172 ②）⇒ 交易可成 ⇒
#     settle ⇒ status SETTLED + settled_at 日期面（横幅/终榜输入）⇒ trade 400
#     交易闸门（真实拒绝——横幅诚实性的服务端前提）⇒ /season/{sid}/account/{pid}
#     持仓仍可读 + avail_qty 在位（B226 additive——回看数据完整性）。
# 变异候选：copy.ts /交易闸门/ → /交易闸门X/ ⇒ ③红；panels-me const ro = SEASON_SETTLED
#   → false ⇒ ④红；main.ts paintReadonlyBanner settled 门 if (!SEASON_SETTLED) →
#   if (false) ⇒ ①红；panels-core dispatchEvent 删 ⇒ ①②红（事件驱动断链）。
import datetime as dt
import json
import re
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B253"
SRC = Path(__file__).resolve().parents[2] / "apps" / "web"


# ---------------- 源锚臂（DOM/样式/接线 + 单源 + 翻译 + 只读态） ----------------

def test_g156_1_banner_dom_and_wiring() -> None:
    """① 横幅挂点 + 视觉 + main 接线（事件驱动重画 + boot/⟳ 双刷）。"""
    html = (SRC / "index.html").read_text(encoding="utf-8")
    assert 'id="readonly-banner"' in html, "横幅 DOM 挂点（subtabs 后全局条）"
    css = (SRC / "styles.css").read_text(encoding="utf-8")
    assert ".readonly-banner" in css, "横幅样式在位"
    assert "var(--warn)" in css.split(".readonly-banner", 1)[1].split("}", 1)[0], \
        "横幅视觉 = --warn 边框（警戒色语义）"
    main = (SRC / "src" / "main.ts").read_text(encoding="utf-8")
    assert "function paintReadonlyBanner" in main, "横幅绘制函数（main 接线）"
    paint = main.split("function paintReadonlyBanner", 1)[1].split("\n}", 1)[0]
    assert "if (!SEASON_SETTLED)" in paint, "settled 门（RUNNING 态零横幅——回看词只在回看时出现）"
    assert "回看模式 · ${SEASON} · 已于 ${SEASON_SETTLED_LABEL} 放榜" in main, \
        "双形态主形（卷 24 成品句逐字——放榜日 = settled_at 服务端定版时刻）"
    assert "回看模式 · ${SEASON} · 本季已放榜" in main, \
        "settled_at 缺 ⇒ 诚实无日期形（⛔ 季末假充放榜日）"
    assert "window.addEventListener(MT_SEASON_STATUS, paintReadonlyBanner)" in main, \
        "事件驱动重画（状态源变更全界面跟随）"
    body = main.split("async function boot", 1)[1].split("\n}", 1)[0]
    assert "seasonStatusWire();" in body, "boot 先接线后首刷（⛔ 漏事件窗口）"
    assert body.index("seasonStatusWire();") < body.index("void syncSeasonStatus();"), \
        "接线先于首刷（⛔ 首刷事件漏接）"
    assert "void syncSeasonStatus();" in body, "boot 状态源首刷"
    refresh = main.split("btn-refresh", 1)[1]
    assert "void syncSeasonStatus();" in refresh.split("\n})", 1)[0], "⟳ 刷新同刷状态源"


def test_g156_2_shared_season_status_source() -> None:
    """② 共用状态源单源（卷 25 雷④）：panels-core 唯一 fetch + 三消费面 + 负锚。"""
    pc = (SRC / "src" / "panels-core.ts").read_text(encoding="utf-8")
    assert 'export let SEASON_STATUS = ""' in pc, "状态导出（live binding）"
    assert "export let SEASON_SETTLED = false" in pc, "只读判定导出（SETTLED/ARCHIVED 同归）"
    assert 'export let SEASON_SETTLED_LABEL = ""' in pc, "放榜日导出"
    assert 'export const MT_SEASON_STATUS = "mt:season-status"' in pc, "事件名单源常量"
    assert "export async function syncSeasonStatus" in pc, "单源函数（唯一 fetch 点）"
    body = pc.split("export async function syncSeasonStatus", 1)[1].split("\n}", 1)[0]
    assert "await api.seasonStatus(SEASON)" in body, "服务端权威现读（跟随 ?season=）"
    assert "st.settled_at.slice(0, 10)" in body, "放榜日 = settled_at 日期面（展示派生）"
    assert "window.dispatchEvent(new CustomEvent(MT_SEASON_STATUS))" in body, \
        "完成即广播（事件驱动重画）"
    assert "RUNNING 缺省" in body, "状态不可得 ⇒ RUNNING 缺省（诚实缺省 ⛔ 假回看态）"
    po = (SRC / "src" / "panels-overview.ts").read_text(encoding="utf-8")
    assert "await syncSeasonStatus()" in po and "SEASON_STATUS" in po, \
        "R-01 消费面：总览赛季卡跟随 ?season=（共用单源）"
    assert "api.seasonDefault()" not in po, "R-01 负锚：seasonDefault 第二套现读退场"
    pm = (SRC / "src" / "panels-me.ts").read_text(encoding="utf-8")
    assert "await syncSeasonStatus()" in pm and "const ro = SEASON_SETTLED;" in pm, \
        "L-03 消费面：持仓只读态（共用单源）"
    pa = (SRC / "src" / "panels-admin.ts").read_text(encoding="utf-8")
    assert "await syncSeasonStatus()" in pa, "雷④ 消费面：终榜副标题（本地 fetch 迁单源）"
    assert "api.seasonStatus(SEASON)" not in pa, "负锚：admin 本地 fetch 退场（⛔ 第二套现读）"


def test_g156_3_gate_copy_translation() -> None:
    """③ L-02 闸门文案翻译（卷 24 成品句逐字 + 翻译层位置纪律）。"""
    cp = (SRC / "src" / "copy.ts").read_text(encoding="utf-8")
    body = cp.split("export function errText", 1)[1].split("\n}", 1)[0]
    assert "if (/交易闸门/.test(msg))" in body, "闸门翻译臂（正则锚服务端 D172 工程词）"
    assert "本赛季已放榜，交易通道已关闭——想开新战局请切到进行中的赛季（顶栏可点）" in body, \
        "成品句逐字（卷 24——调用方前缀「下单失败：」合成完整句）"
    assert body.index("stripLedger(msg)") < body.index("/交易闸门/") < body.index("switch (code)"), \
        "翻译层位置：stripLedger 后、code switch 前（⛔ 400 通用兜底截胡）"


def test_g156_4_positions_readonly_face() -> None:
    """④ L-03 持仓只读态：表头注记 + 灰化门 + 共用单源消费。"""
    pm = (SRC / "src" / "panels-me.ts").read_text(encoding="utf-8")
    seg = pm.split("export async function renderAccount", 1)[1]
    assert "await syncSeasonStatus();" in seg.split("const tbody", 1)[0], \
        "只读判定先行现读（共用单源）"
    assert "const ro = SEASON_SETTLED;" in seg.split("const tbody", 1)[0], \
        "只读门 = 共用单源消费（⛔ 本地面板第二套判定）"
    assert "可卖（赛季已放榜——持仓仅供回看）" in seg, "表头注记（卷 24 成品——列名随态）"
    assert 'style: ro ? "opacity:0.55" : ""' in seg, "可卖格灰化门（数字在但卖不了）"


# ---------------- e2e 只读契约（g155 同款 fixture 族） ----------------

def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：g155 同款（3000001 10/11/12 + 3000002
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
    """BLIND 快照双季（S2026Q1 + S2026Q2 同盲池）+ 干净 audit（leak_clean）。"""
    for tag, sid in (("b256-q1", "S2026Q1"), ("b256-q2", "S2026Q2")):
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
    db = tmp_path / "g156.db"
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


def test_g156_5_readonly_contract_e2e(srv):
    """⑤ 只读契约 e2e：RUNNING 可交易 → settle → SETTLED + 日期面 → 闸门 400 →
    持仓仍可读（avail_qty 在位）——横幅/灰化/翻译三面的服务端前提真跑。"""
    url, db = srv
    # ---- 隐式 RUNNING 前提（无行 = RUNNING 视图——D172 ②）：横幅零出现态 ----
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "RUNNING" and st["settled_at"] is None
    # ---- RUNNING 态交易可成（闸门前置真跑——⛔ 只验放榜后拒绝面）----
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100,
                  "trade_date": "2026-01-05", "player_id": "alice"})[0] == 200
    # ---- 放榜：SETTLED + settled_at 日期面（横幅/终榜/灰化输入源）----
    assert _post(url + "/season/S2026Q1/settle",
                 {"client_claim": _expected_metrics()})[0] == 200
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED" and st["settled_at"]
    assert re.match(r"^\d{4}-\d{2}-\d{2}", st["settled_at"]), \
        "settled_at ISO 形（FE slice(0,10) 日期面输入）"
    # ---- 闸门真实拒绝：trade 400 交易闸门（L-02 翻译的服务端工程词）----
    code, r = _post(url + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 400 and "交易闸门" in r["error"], \
        "SETTLED 态交易闸门（D172——横幅诚实性的服务端前提）"
    # ---- 回看数据完整性：持仓仍可读 + avail_qty 在位（B226 additive）----
    code, acct = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200 and acct["player_id"] == "alice"
    pos = [p for p in acct["positions"] if p["symbol_id"] == "3000001"]
    assert pos and pos[0]["qty"] == 100, "放榜后持仓仍可读（回看数据完整性）"
    assert "avail_qty" in pos[0], "avail_qty 在位（L-03 灰化列的数据前提）"
