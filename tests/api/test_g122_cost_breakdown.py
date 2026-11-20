# tests/api/test_g122_cost_breakdown.py —— G122 费用全分项棘轮（B220/C17）
# 判据（zcode-found C17「七层成本未上屏——kernel Fill.costs 有 7 费层 + 价差/冲击
#   两层，API 只回 costs_total（B206 只透传 commission/stamp_tax/transfer_fee 三键）」
#   → B220 全分项 additive——教学关 5「半价差吃掉佣金」真实对位防线）：
#   ① trade 实跑臂：MARKET 买入 fills[0] 九费键 + estimated_costs 全在场且
#     Σ9 层 = costs_total（Decimal 恒等——分项 ⛔ 第二套成本口径）；波动 bar
#     （σ_P > 0）⇒ spread_cost/impact_cost 真实非零 + estimated_costs True
#     （D149 标定面 + D22 估计标记）；CN 买入臂结构锚（stamp 0 / 含规费双 0）；
#   ② advance 实跑臂：STOP GTC 挂单 → 推进触发成交 fills[0] 同九键 + 估计标记
#     （与 trade 臂对称——单边序列化断裂防线）；
#   ③ server.py 源对称：trade/advance 两处序列化六新键 ×2 + estimated_costs ×2；
#   ④ types.ts FillView additive：余六键 + estimated_costs?: boolean；
#   ⑤ panels-trade.ts 全分项消费：九层标签（价差成本/冲击成本在场）+ 估计口径
#     标注 + B206 三键降级链 + costs_total 单行降级保留（⛔ 假分项防线）。
# 变异候选：任一新键单边序列化删 ⇒ ③红（count 断）；Σ 恒等破（分项与合计
#   不同源）⇒ ①②红；estimated_costs 删 ⇒ ①③④红；前端九层标签/标注删 ⇒ ⑤红。
from __future__ import annotations

import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D220"
ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "packages" / "api" / "server.py"
TYPES = ROOT / "apps" / "web" / "src" / "types.ts"
PANELS_TRADE = ROOT / "apps" / "web" / "src" / "panels-trade.ts"

# bars：CN 主板 600000（纯数字码 ⇒ cn_a 画像——D153 路由）。01-06 低波不触发
# STOP 10.5（挂单臂）；01-07 高波（H/L = 10.9/10.1 ⇒ σ_P > 0）触发且滑点双非零。
PX = {
    "600000": {"2026-01-05": (10.00, 10.10, 9.90, 10.00),
               "2026-01-06": (10.00, 10.10, 9.90, 10.05),
               "2026-01-07": (10.20, 10.90, 10.10, 10.80)},
}
VOL = 100_000

# 九费键（Kernel CostBreakdown 全透传面——Σ = costs_total 恒等检查用）
FEE_KEYS = ("commission", "stamp_tax", "transfer_fee", "handling_fee",
            "regulatory_fee", "sec_fee", "finra_taf", "spread_cost", "impact_cost")


def _live_store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym, bars_ in sorted(PX.items()):
        for ts, (o, h, l, c) in sorted(bars_.items()):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(o), high=D(h), low=D(l), close=D(c),
                             volume=VOL, amount=None, adj_factor=D("1"),
                             halted=False, limit_up=D("0"), limit_down=D("0"),
                             source_id="witness", as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g122.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _assert_full_breakdown(fill: dict) -> None:
    """①②共用：九费键 + 估计标记在场 + Σ9 = costs_total（Decimal 恒等）+ 滑点双非零。"""
    for k in FEE_KEYS:
        assert k in fill, f"fills 缺费用键 {k}（B220/C17 全分项）"
        D(str(fill[k]))                                  # Decimal 串可解析
    assert fill["estimated_costs"] is True, "D22 估计标记（σ>0 ⇒ spread/impact 非零必标）"
    total = sum(D(str(fill[k])) for k in FEE_KEYS)
    assert total == D(str(fill["costs_total"])), \
        f"Σ9 层 {total} ≠ costs_total {fill['costs_total']}（分项/合计不同源红线）"
    assert D(str(fill["spread_cost"])) > 0, "价差成本非零（D149 标定——教学关 5 对位）"
    assert D(str(fill["impact_cost"])) > 0, "冲击成本非零（D149 标定）"


def test_g122_1_trade_fills_full_breakdown(srv):
    """① trade 实跑臂：MARKET 买入 @01-05 → exec 01-06 波动 bar ⇒ 九键全分项 +
    Σ 恒等 + 滑点双非零 + estimated_costs True + CN 买入结构锚（stamp/经手/证管 0）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "600000", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 200 and obj["fills"], "MARKET 买入应成交（01-06 bar 在库）"
    f = obj["fills"][0]
    _assert_full_breakdown(f)
    assert D(str(f["commission"])) >= D("5"), "CN 佣金 5 元下限（G012）"
    assert D(str(f["stamp_tax"])) == 0, "CN 印花税卖出单边（G013——买入臂 0）"
    assert D(str(f["handling_fee"])) == 0 and D(str(f["regulatory_fee"])) == 0, \
        "含规费开关（G014——零售默认）"
    assert D(str(f["sec_fee"])) == 0 and D(str(f["finra_taf"])) == 0, \
        "CN 画像美股项恒 0（D153）"


def test_g122_2_advance_fills_full_breakdown(srv):
    """② advance 实跑臂：STOP GTC 10.5 @01-05 → 01-06 high 10.1 未触发（挂单）→
    推进 01-07 high 10.9 触发成交 ⇒ fills[0] 同九键 + Σ 恒等 + 滑点双非零（对称臂）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "600000", "qty": 100, "trade_date": "2026-01-05",
                       "type": "STOP", "tif": "GTC", "stop_price": "10.50"})
    assert code == 200 and obj["fills"] == [], "01-06 high 10.1 < 10.5 未触发（挂单臂）"
    code, adv = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07"})
    assert code == 200 and adv["fills"], "01-07 high 10.9 ≥ 10.5 触发成交"
    assert adv["fills"][0]["price"] == "10.50", "STOP 触发价 max(open 10.2, stop 10.5)"
    _assert_full_breakdown(adv["fills"][0])


def test_g122_3_server_serialization_symmetric():
    """③ 源对称臂：trade/advance 两处序列化六新键 ×2 + estimated_costs ×2
    （单边断裂防线——B206 三键已由 G109② count×2 守门）。"""
    server = SERVER.read_text(encoding="utf-8")
    for key in ("handling_fee", "regulatory_fee", "sec_fee", "finra_taf",
                "spread_cost", "impact_cost"):
        n = server.count(f'"{key}": str(f.costs.{key})')
        assert n == 2, f"server.py 两处 fills 序列化应含 {key}：{n}"
    assert server.count('"estimated_costs": f.estimated_costs') == 2, \
        "估计标记两处序列化"


def test_g122_4_types_fillview_additive():
    """④ types.ts FillView additive：余六键 + estimated_costs（旧响应缺键 ⇒
    optional 降级链语义——九键全在场才全分项行）。"""
    types = TYPES.read_text(encoding="utf-8")
    assert "handling_fee?: string; regulatory_fee?: string; sec_fee?: string;" in types
    assert "finra_taf?: string; spread_cost?: string; impact_cost?: string;" in types
    assert "estimated_costs?: boolean;" in types


def test_g122_5_panels_full_tier_consumption():
    """⑤ 前端消费臂：九层标签（价差/冲击在场）+ 估计口径标注 + 全分项拼接行 +
    B206 三键层 + costs_total 单行降级全保留（三层降级链 ⛔ 假分项）。"""
    panels = PANELS_TRADE.read_text(encoding="utf-8")
    assert '["佣金", "commission"]' in panels and '["印花税", "stamp_tax"]' in panels \
        and '["过户费", "transfer_fee"]' in panels, "显性费层标签"
    assert '["经手费", "handling_fee"]' in panels and '["证管费", "regulatory_fee"]' in panels \
        and '["SEC 费", "sec_fee"]' in panels and '["交易活动费", "finra_taf"]' in panels, \
        "余费层标签"
    assert '["价差成本", "spread_cost"]' in panels and '["冲击成本", "impact_cost"]' in panels, \
        "滑点两层标签（教学关 5 对位）"
    assert "价差/冲击为估计口径" in panels, "D22 估计口径标注"
    assert 'text: `费用分项：${parts.join(" · ")}（合计 ' in panels, "全分项拼接行"
    assert "费用合计：${fmt.money(total.toFixed(2))}" in panels, "单行降级保留（旧响应）"
    assert "费用分项：佣金" in panels, "B206 三键层保留（降级链中段）"
