# tests/api/test_g173_b273_advance_attribution.py —— G173
# B273/D277（GP-05 归因面扩展）四臂：advance 成交响应即弃收口——advance_fills
# 新持久面（D267/B261 回执保留语义零改：advance 成交 ⛔ 写 trade_receipts，
# 独立新表并源）+ _attribution_view 双源组装（orders order_id 去重——同 oid
# 即时+advance 双源恰一面，重条目 = behavior traded 双计）+ scope 改值
# （receipted_trades → receipted_trades+advance_fills）+ FE 口径脚注随动 +
# FE-16 freeze 死绑定处置（api.ts freeze()/types.ts FreezeResult 删——UI 零
# 调用 + models 表读面生产零消费者；服务端 /freeze 端点 + G045/test_api 服务
# 侧测试全保留——GP-02 a/c 落地时随动重接线）。
# ① e2e：纯挂单（NO_TRIGGER 回执零 fill）→ advance 成交 → 归因面 trades/
#    window/waterfall by_bar/turnover_annual 手算对拍 + 双源 oid 去重对拍
#    （同 oid 即时+advance 恰计一次）+ 同日 advance no-op 零写 + sqlite 直读
#    （trade_receipts 恰 2 行 / advance_fills side·symbol 快照）。
# ② server 源码锚：advance_fills DDL + 写面（INSERT OR IGNORE）+ 撮合前 side
#    快照 + 读面并源 + orders 去重 + trades 恰计一次 + scope 新值 + D267
#    回执写面恰一处（advance ⛔ 回执）+ 服务端 /freeze 路由保留（FE-16 仅删
#    FE 绑定）。
# ③ FE 源码锚：panels-me 新口径脚注（旧「暂未计入」⛔ 回潮）+ api.ts
#    freeze()/types.ts FreezeResult 删除（FE-16）。
# ④ js 产物 local 臂（缺场 skip ⛔ 假红）。
# 变异候选：MA server 撤 advance_fills 写面（INSERT 块）⇒ ①红；MB server 撤
# 读面并源（adv_rows 块）⇒ ①红；MC server 撤 orders 去重（双源同 oid 双条目）
# ⇒ ①红（turnover 双计咬）；MD FE 复旧脚注 ⇒ ③红；ME FE freeze 绑定回潮
# ⇒ ③红。
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"
API = ROOT / "packages" / "api"

SECRET = "witness-secret-D277"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（2 syms × 5 ts，含回撤——advance 触发面 fixture）：
    3000001 [10/11/10.2/11/10.5]（01-05..01-09——纯挂单 10.5 于 01-07 回撤日
    触发；10.5 于 01-09 再触发）；3000002 温和（20/20.5/21/21.5/22）。"""
    import datetime as dt

    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 10.2, 11.0, 10.5],
          "3000002": [20.0, 20.5, 21.0, 21.5, 22.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g173.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    return srv_, f"http://127.0.0.1:{srv_.server_address[1]}", tmp_path / "g173.db"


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


def test_g173_1_advance_fills_attribution_e2e(tmp_path):
    """① e2e：纯挂单 advance 成交归因 + 双源 oid 去重 + 手算对拍 + sqlite 直读。"""
    srv_, url, db = _mk_server(tmp_path)
    try:
        assert _post(url + "/season/S2026Q1/open", {})[0] == 200
        assert _post(url + "/player/register",
                     {"player_id": "bob", "display_name": "Bob"})[0] == 200
        assert _post(url + "/season/S2026Q1/join", {"player_id": "bob"})[0] == 200
        # 空面诚实 + scope 新值（B273 并源口径）
        code, at0 = _get(url + "/season/S2026Q1/attribution/bob")
        assert code == 200 and at0["empty"] is True
        assert at0["scope"] == "receipted_trades+advance_fills"
        # —— 相 A：纯挂单（NO_TRIGGER 回执零 fill——G136 教训：limit < 即时
        # exec 价才不即时成交）→ advance 回撤日成交 ——
        r1 = _post(url + "/season/S2026Q1/trade/buy",
                   {"player_id": "bob", "symbol_id": "3000001", "qty": 100,
                    "trade_date": "2026-01-05", "order_id": "g1",
                    "type": "LIMIT", "tif": "GTC", "limit_price": "10.5"})
        assert r1[0] == 200, f"挂单失败：{r1}"
        assert r1[1]["fills"] == [] and len(r1[1]["pending"]) == 1, "纯挂单（零 fill）"
        # 同日 advance（cursor == 01-06）no-op——零写（G136 语义 + advance_fills 零行）
        a6 = _post(url + "/season/S2026Q1/trade/advance",
                   {"player_id": "bob", "trade_date": "2026-01-06"})
        assert a6[0] == 200 and a6[1]["fills"] == [], "同日 advance no-op"
        # 01-07 回撤日（10.2 ≤ 10.5）→ advance 成交
        a7 = _post(url + "/season/S2026Q1/trade/advance",
                   {"player_id": "bob", "trade_date": "2026-01-07"})
        assert a7[0] == 200 and len(a7[1]["fills"]) == 1, "advance 成交恰一笔"
        f1 = a7[1]["fills"][0]
        assert f1["order_id"] == "g1" and D(f1["price"]) == D("10.5") \
            and f1["qty"] == 100, "挂单限价成交（kernel 语义：fill = limit_price）"
        assert f1["symbol_id"] == "3000001", "advance fills symbol additive（B206）"
        assert a7[1]["pending"] == [], "挂单全成交清空"
        # 归因现读：trades==1 + window 01-07 + 瀑布 by_bar==total 逐位
        code, at1 = _get(url + "/season/S2026Q1/attribution/bob")
        assert code == 200 and at1["empty"] is False
        assert at1["scope"] == "receipted_trades+advance_fills"
        assert at1["behavior_scope"] == "spot"
        assert at1["trades"] == 1, "advance order_id 恰计一次"
        assert at1["window"] == {"first": "2026-01-07", "last": "2026-01-07"}
        assert at1["n_bars"] == 3                     # 01-07..01-09（首笔以来）
        wf1 = at1["waterfall"]
        assert D(wf1["total"]) == D(f1["costs_total"])
        assert dict(wf1["by_bar"])["2026-01-07"] == f1["costs_total"]
        assert D(wf1["layers_sum"]) + D(wf1["rounding_residual"]) == D(wf1["total"])
        bh1 = at1["behavior"]
        assert bh1 is not None and bh1["pgr"] is None and D(bh1["plr"]) == 0
        # —— 相 B：双源 oid（marketable limit 即时部分成交 + advance 余量）——
        r2 = _post(url + "/season/S2026Q1/trade/buy",
                   {"player_id": "bob", "symbol_id": "3000001", "qty": 3000,
                    "trade_date": "2026-01-07", "order_id": "g2",
                    "type": "LIMIT", "tif": "GTC", "limit_price": "11"})
        assert r2[0] == 200, f"双源单失败：{r2}"
        assert len(r2[1]["fills"]) == 1, "marketable limit 即时部分成交（cap 参与率）"
        f2 = r2[1]["fills"][0]
        assert f2["order_id"] == "g2" and D(f2["price"]) == D("11"), \
            "即时限价成交（fill = limit_price）"
        assert len(r2[1]["pending"]) == 1, "余量挂单保留（GTC）"
        # 同日 advance（cursor == 01-08）no-op 零写
        a8 = _post(url + "/season/S2026Q1/trade/advance",
                   {"player_id": "bob", "trade_date": "2026-01-08"})
        assert a8[0] == 200 and a8[1]["fills"] == [], "同日 advance no-op（余量不撮合）"
        # 01-09（10.5 ≤ 11）→ advance 余量成交
        a9 = _post(url + "/season/S2026Q1/trade/advance",
                   {"player_id": "bob", "trade_date": "2026-01-09"})
        assert a9[0] == 200 and len(a9[1]["fills"]) == 1, "advance 余量成交"
        f3 = a9[1]["fills"][0]
        assert f3["order_id"] == "g2" and D(f3["price"]) == D("11"), \
            "余量限价成交（fill = limit_price）"
        # 归因现读：双源并窗 + 双源 oid 去重 + 手算对拍
        code, at2 = _get(url + "/season/S2026Q1/attribution/bob")
        assert code == 200 and at2["empty"] is False
        assert at2["trades"] == 2, "同 oid 双源恰计一次（g1+g2——⛔ 双计）"
        assert at2["window"] == {"first": "2026-01-07", "last": "2026-01-09"}
        assert at2["n_bars"] == 3
        wf2 = at2["waterfall"]
        by_bar = dict(wf2["by_bar"])
        assert by_bar["2026-01-07"] == f1["costs_total"]
        assert by_bar["2026-01-08"] == f2["costs_total"]
        assert by_bar["2026-01-09"] == f3["costs_total"]
        assert D(wf2["total"]) == D(f1["costs_total"]) + D(f2["costs_total"]) \
            + D(f3["costs_total"])
        assert sum((D(v) for _, v in wf2["by_bar"]), D(0)) == D(wf2["total"])
        assert D(wf2["layers_sum"]) + D(wf2["rounding_residual"]) == D(wf2["total"])
        # 换手手算：traded = Σ全 fill notional（双源恰一次）——去重变异咬点
        bh2 = at2["behavior"]
        traded = D(f1["qty"]) * D(f1["price"]) + D(f2["qty"]) * D(f2["price"]) \
            + D(f3["qty"]) * D(f3["price"])
        assert D(bh2["turnover_annual"]) == \
            traded / D(a9[1]["nav"]) * D(250) / D(3), "traded 双源恰计一次"
        # 幂等读：重读不增面
        _, at3 = _get(url + "/season/S2026Q1/attribution/bob")
        assert at3["trades"] == 2 and D(at3["waterfall"]["total"]) == D(wf2["total"])
        # —— sqlite 直读：D267 回执语义（恰 2 行回执——advance ⛔ 回执）+
        # advance_fills 新面（恰 2 行 + side/symbol 快照）——
        con = sqlite3.connect(str(db))
        try:
            rr = con.execute(
                "SELECT COUNT(*) FROM trade_receipts"
                " WHERE player_id='bob'").fetchone()[0]
            assert rr == 2, f"回执恰 2 行（g1+g2——advance 成交 ⛔ 回执）：{rr}"
            ar = con.execute(
                "SELECT order_id, adv_day, symbol_id, side, qty, price"
                " FROM advance_fills WHERE player_id='bob'"
                " ORDER BY adv_day, order_id").fetchall()
            assert len(ar) == 2, f"advance_fills 恰 2 行：{ar}"
            assert ar[0][:5] == ("g1", "2026-01-07", "3000001", "BUY", 100) \
                and D(ar[0][5]) == D("10.5"), f"g1 快照：{ar[0]}"
            assert ar[1][:5] == ("g2", "2026-01-09", "3000001", "BUY", int(f3["qty"])) \
                and D(ar[1][5]) == D("11"), f"g2 快照：{ar[1]}"
        finally:
            con.close()
    finally:
        srv_.shutdown()


def test_g173_2_server_source_anchors():
    """② server 源码锚：DDL + 写面 + side 快照 + 读面并源 + 去重 + scope +
    D267 回执写面恰一处 + 服务端 /freeze 路由保留（FE-16 仅删 FE 绑定）。"""
    s = (API / "server.py").read_text(encoding="utf-8")
    # advance_fills 新持久面（DDL additive）
    assert "CREATE TABLE IF NOT EXISTS advance_fills" in s, "advance_fills DDL"
    assert "estimated_costs INTEGER NOT NULL" in s, "九费层 + 估计标记持久列"
    # 写面：同事务持久 + 撮合前 side 快照（Fill ⛔ side——order_id 关联补齐）
    assert "INSERT OR IGNORE INTO advance_fills VALUES" in s, "advance 成交持久写面"
    assert "_sides = {o.order_id: o.side.value" in s, "撮合前挂单 side 快照"
    # D267 回执保留语义：回执写面恰一处（advance ⛔ 写 trade_receipts）
    assert s.count("INSERT OR IGNORE INTO trade_receipts") == 1, \
        "回执写面恰一处（advance 成交 ⛔ 回执）"
    assert "回执保留语义零改" in s, "D267 语义注释锚（写面）"
    # 读面：_attribution_view 并源 + orders order_id 去重 + trades 恰计一次
    assert "FROM advance_fills" in s, "归因读面 advance_fills 并源"
    assert "orders_by_oid" in s, "orders order_id 去重（双源恰一面）"
    assert "非重复 advance order_id" in s, "trades 双源恰计一次"
    assert "receipted_trades+advance_fills" in s, "scope 新值（并源口径）"
    # FE-16：服务端 /freeze 端点保留（仅删 FE 死绑定——GP-02 落地时随动）
    assert 'parts[2] == "freeze"' in s, "服务端 /freeze 路由保留"


def test_g173_3_fe_source_anchors():
    """③ FE 源码锚：新口径脚注（旧句 ⛔ 回潮）+ FE-16 freeze 死绑定删除。"""
    m = (SRC / "panels-me.ts").read_text(encoding="utf-8")
    assert "市价即时成交 + 挂单到期成交" in m, "口径脚注（回执+advance 并源 B273）"
    assert "暂未计入" not in m, "旧口径脚注 ⛔回潮"
    a = (SRC / "api.ts").read_text(encoding="utf-8")
    assert "freeze(" not in a and "/freeze" not in a, "FE-16：api.ts freeze() 死绑定删"
    t = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "FreezeResult" not in t, "FE-16：types.ts FreezeResult 死绑定删"


def test_g173_4_js_artifacts_local():
    """④ js 产物 local 臂（缺场 skip ⛔ 假红）：新脚注编译在场 + freeze 绑定
    编译缺场。"""
    pm = WEB / "panels-me.js"
    if pm.exists():
        assert "市价即时成交 + 挂单到期成交" in pm.read_text(encoding="utf-8"), \
            "panels-me.js 新口径脚注缺锚"
    aj = WEB / "api.js"
    if aj.exists():
        assert "/freeze" not in aj.read_text(encoding="utf-8"), \
            "api.js freeze 绑定 ⛔回潮"
