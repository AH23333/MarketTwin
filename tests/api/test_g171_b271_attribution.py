# tests/api/test_g171_b271_attribution.py —— G171
# B271/D275（GP-01 归因上桌第一刀）四臂：08 发现#1「report 三模块全实现全测试
# 过但零生产消费方」根除——waterfall/behavior 两模块首接生产数据源
# （trade_receipts → 真 BacktestResult 组装 → cost_waterfall/behavior_metrics 单源）。
# ① e2e：注册+入季+买卖+做空 → GET /season/{sid}/attribution——瀑布九层对账
#    （by_bar==total 逐位 + residual 单列）+ PGR/换手手算对拍 + spot scope 断言
#    （short ⛔ 处置效应面——MD 变异咬点）+ 空面诚实（零回执 empty ⛔ 假零指标）。
# ② 组装单源源码锚：trade_receipts 读面 + report 模块恰一次消费（⛔ API 层
#    二套指标）+ fill_ratio additive + 旧行缺键兜底 + trading_days_since 年化
#    分母单源 + short/cover ⛔ orders 锚 + gap ⛔ 本端点（三盘 α 数据结构性缺席）。
# ③ FE 源码锚：api.ts attribution() + types.ts AttributionView + panels-me
#    行为诊断卡（九层表 + E017 对照人话 + 空态 + 口径脚注）+ panels-overview
#    落差卡尾归因入口。
# ④ js 产物 local 臂（缺场 skip ⛔ 假红）。
# 变异候选：MA server 撤 behavior_metrics 消费（inline 二套）⇒ ②红；MB FE 撤
# 行为诊断卡 ⇒ ③红；MC 空态改假（empty 恒 False）⇒ ①红；MD orders scope 破
# （short 入 orders）⇒ ①红（realized_gains 1→2 手算对拍咬）。
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"
API = ROOT / "packages" / "api"

SECRET = "witness-secret-D275"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（2 syms × 4 ts，无行动行——归因面 fixture）：
    3000001 主板温和价（10/11/12/12.5）；3000002 创业板（20/20.5/21/21.5）。"""
    import datetime as dt

    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0, 12.5], "3000002": [20.0, 20.5, 21.0, 21.5]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]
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


def _mk_server(tmp_path):
    from api.server import make_server
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g171.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    return srv_, f"http://127.0.0.1:{srv_.server_address[1]}"


def _post(url, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": SECRET})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(path):
    try:
        with urllib.request.urlopen(path, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g171_1_attribution_e2e(tmp_path):
    """① e2e：四单回执（买/买/卖/空）→ 归因面瀑布对账 + 行为手算对拍 +
    spot scope + 空面诚实 + 缺省 pid + 格式闸。"""
    srv_, url = _mk_server(tmp_path)
    try:
        assert _post(url + "/season/S2026Q1/open", {})[0] == 200
        assert _post(url + "/player/register",
                     {"player_id": "alice", "display_name": "Alice"})[0] == 200
        assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
        # 空面诚实：零回执 ⇒ empty True + 两模块 null（⛔ 假零指标）
        code, at = _get(url + "/season/S2026Q1/attribution/alice")
        assert code == 200
        assert at["empty"] is True and at["waterfall"] is None and at["behavior"] is None
        assert at["trades"] == 0 and at["window"] is None
        # 四单：买 3000001（exec 01-06 @11）+ 买 3000002（exec 01-06 @20.5）+
        # 卖 3000001（exec 01-07 @12）+ 空 3000002（exec 01-07 @21）
        t1 = _post(url + "/season/S2026Q1/trade/buy",
                   {"player_id": "alice", "symbol_id": "3000001", "qty": 100,
                    "trade_date": "2026-01-05", "order_id": "w1"})
        t2 = _post(url + "/season/S2026Q1/trade/buy",
                   {"player_id": "alice", "symbol_id": "3000002", "qty": 100,
                    "trade_date": "2026-01-05", "order_id": "w2"})
        t3 = _post(url + "/season/S2026Q1/trade/sell",
                   {"player_id": "alice", "symbol_id": "3000001", "qty": 100,
                    "trade_date": "2026-01-06", "order_id": "w3"})
        t4 = _post(url + "/season/S2026Q1/trade/short",
                   {"player_id": "alice", "symbol_id": "3000002", "qty": 100,
                    "trade_date": "2026-01-06", "order_id": "w4"})
        for t in (t1, t2, t3, t4):
            assert t[0] == 200, f"成交失败：{t}"
        # fill_ratio additive 在回执面（B271/D275）
        for t in (t1, t2, t3, t4):
            for f in t[1]["fills"]:
                assert "fill_ratio" in f, "回执 fills fill_ratio additive 缺失"
        # —— 四单后归因现读（做空前现货手算稳定窗 + short scope 咬点）——
        code, at3 = _get(url + "/season/S2026Q1/attribution/alice")
        assert code == 200 and at3["empty"] is False
        assert at3["scope"] == "receipted_trades+advance_fills" and at3["behavior_scope"] == "spot"
        assert at3["trades"] == 4 and at3["n_bars"] == 3      # 01-06..01-08（首笔以来）
        assert at3["window"] == {"first": "2026-01-06", "last": "2026-01-07"}
        # 瀑布：by_bar==total 逐位 + residual 单列 + total==Σ回执 costs_total
        wf = at3["waterfall"]
        c = [D(f["costs_total"]) for t in (t1, t2, t3, t4) for f in t[1]["fills"]]
        assert D(wf["total"]) == sum(c, D(0))
        assert dict(wf["by_bar"])["2026-01-06"] == str(c[0] + c[1])
        assert dict(wf["by_bar"])["2026-01-07"] == str(c[2] + c[3])
        assert sum((D(v) for _, v in wf["by_bar"]), D(0)) == D(wf["total"])
        assert D(wf["layers_sum"]) + D(wf["rounding_residual"]) == D(wf["total"])
        assert set(wf["layers"]) == {"stamp_tax", "commission", "transfer_fee",
                                     "handling_fee", "regulatory_fee", "sec_fee",
                                     "finra_taf", "spread_cost", "impact_cost"}
        # 行为：卖 12>11 = 1 盈利实现（手算）；PGR 比式自洽对拍（分子手算 +
        # 分母 served 计数）；换手手算对拍 = 现货 traded 4350 / nav（/account
        # 单源现读）× 250 / n_bars 3
        bh = at3["behavior"]
        assert bh["realized_gains"] == 1 and bh["realized_losses"] == 0
        assert D(bh["pgr"]) == D(1) / D(1 + bh["paper_gains"]), "PGR 比式自洽（分子手算）"
        assert bh["plr"] is None                                  # 亏损实现 0
        code, acc = _get(url + "/season/S2026Q1/account/alice")
        assert code == 200
        exp_to = D(1100 + 2050 + 1200) / D(acc["nav"]) * D(250) / D(3)
        assert D(bh["turnover_annual"]) == exp_to, "换手手算对拍（traded/mv×250/n_bars）"
        assert bh["flags"]["pgr_above_odean"] is True            # pgr > 0.148
        assert bh["flags"]["over_bno_turnover"] is False         # ~36% < 75%
        # spot scope 咬点：short ⛔ 处置效应面（MD 变异 short 入 orders ⇒ 卖
        # 21>20.5 计盈利实现 realized_gains 1→2——上行断言咬）
        assert bh["realized_gains"] == 1, "spot scope：做空 ⛔ 处置效应面"
        # 缺省 pid（len==3 = MVP 缺省账户——account 先例向后兼容）
        code, at_mvp = _get(url + "/season/S2026Q1/attribution")
        assert code == 200 and at_mvp["player_id"] == "mvp-player"
        assert at_mvp["empty"] is True
        # 格式闸
        assert _get(url + "/season/S2026Q1/attribution/bad!id")[0] == 400
        assert _get(url + "/season/badSid/attribution")[0] == 400
        # 回执幂等重放面 ⛔ 归因重复计入（同 oid 重放拿首笔回执——trades 不变）
        code, replay = _post(url + "/season/S2026Q1/trade/buy",
                             {"player_id": "alice", "symbol_id": "3000001",
                              "qty": 100, "trade_date": "2026-01-05", "order_id": "w1"})
        assert code == 200
        code, at_r = _get(url + "/season/S2026Q1/attribution/alice")
        assert at_r["trades"] == 4, "同 oid 重放 ⛔ 归因重复计入"
    finally:
        srv_.shutdown()


def test_g171_2_assembly_single_source():
    """② 组装单源源码锚：report 模块恰一次消费 + trade_receipts 读面 +
    fill_ratio additive/兜底 + trading_days_since 年化分母 + short ⛔ orders +
    gap ⛔ 本端点。"""
    s = (API / "server.py").read_text(encoding="utf-8")
    v = "_attribution_view"
    assert f"def {v}(con: sqlite3.Connection, live_store, sid: str, pid: str)" in s, \
        "组装函数签名锚"
    assert "from report.waterfall import cost_waterfall" in s, "waterfall 单源 import"
    assert "from report.behavior import behavior_metrics" in s, "behavior 单源 import"
    assert s.count("cost_waterfall(result)") == 1, "恰一次消费（⛔ 二套瀑布）"
    assert s.count("behavior_metrics(result)") == 1, "恰一次消费（⛔ 二套行为指标）"
    assert "SELECT order_id, response FROM trade_receipts" in s, "归因读面 SELECT 锚"
    assert '"fill_ratio": str(f.fill_ratio)' in s, "fill_ratio additive 落回执"
    assert 'f.get("fill_ratio", "1")' in s, "旧行缺键兜底 1"
    assert 'trading_days_since("LIVE"' in s, "年化分母交易日单源"
    assert 'if p.get("action") in ("buy", "sell"):' in s, "orders 面 = buy/sell 现货单（short/cover ⛔ 入）"
    assert "from report.gap import" not in s, "gap 三盘归因 ⛔ 本端点（α 数据结构性缺席）"
    assert 'and parts[2] == "attribution"' in s, "GET 路由锚"
    db = (ROOT / "packages" / "store" / "db.py").read_text(encoding="utf-8")
    assert "def trading_days_since(self, board: str, start: str)" in db, \
        "Store.trading_days_since 单源方法"
    assert "SELECT DISTINCT CAST(ts AS VARCHAR) FROM bars" in db, \
        "DISTINCT 交易日查询锚"


def test_g171_3_fe_source_anchors():
    """③ FE 源码锚：api.ts 端点 + types.ts 类型 + 行为诊断卡（空态/对照人话/
    口径脚注）+ 落差卡归因入口。"""
    a = (SRC / "api.ts").read_text(encoding="utf-8")
    assert "attribution(pid: string = getPlayerId()): Promise<AttributionView>" in a, \
        "api.attribution 端点词汇"
    assert "/season/${SEASON}/attribution" in a, "D173 路径形 + 缺省形"
    t = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "export interface AttributionView" in t
    assert "export interface WaterfallView" in t
    assert "export interface BehaviorView" in t
    m = (SRC / "panels-me.ts").read_text(encoding="utf-8")
    assert "async function renderDiagnosis(host: HTMLElement): Promise<void>" in m, \
        "行为诊断卡函数"
    assert "行为诊断" in m, "卡标题"
    assert "本季还没有成交——下第一单后" in m, "空态人话（⛔ 假零指标）"
    assert "Odean（1998）样本约 14.8%" in m, "E017 对照人话"
    assert "挂单到期成交" in m, "口径脚注（数据面诚实——回执+advance 并源 B273）"
    assert "await renderDiagnosis(host);" in m, "renderAccount 尾接线"
    o = (SRC / "panels-overview.ts").read_text(encoding="utf-8")
    assert "归因详情 → 我的账户" in o, "落差卡尾入口行"
    assert 'gapBtn.addEventListener("click", () => goto("p-account"));' in o, \
        "入口跳转我的账户"


def test_g171_4_js_artifacts_local():
    """④ js 产物 local 臂（缺场 skip ⛔ 假红）：行为诊断卡文案 + 归因入口
    + attribution 端点词汇编译产物在场。"""
    for rel, needle in [
        ("panels-me.js", "行为诊断"),
        ("panels-me.js", "Odean（1998）样本约 14.8%"),
        ("panels-overview.js", "归因详情 → 我的账户"),
        ("api.js", "attribution"),
    ]:
        p = WEB / rel
        if not p.exists():
            continue
        assert needle in p.read_text(encoding="utf-8"), f"{rel} 产物缺锚：{needle}"
