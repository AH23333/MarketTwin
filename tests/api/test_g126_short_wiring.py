# tests/api/test_g126_short_wiring.py —— G126 做空前端接线棘轮（B224/D230 = B223 审计缺口 P2）
# 判据（B223 五面审计实锤：服务端 G059–G068 做空全链路已实现、web 零消费——
# additive 多出键 /account +player_id/shorts/short_margin_used 三键无人读）：
#   ① api 双端点词汇：api.ts 含 trade/short + trade/cover 两 postJSON 路径（api.short/api.cover）；
#   ② types 契约：ShortPositionView 五键（server _shorts_view 键形——D154）+ AccountStateView
#     三 additive 键（player_id?/shorts?/short_margin_used?——旧响应无键可选降级）；
#   ③ 四动作入口：panels-trade 「融券做空」「买券还券」按钮字面 + act 分派四臂
#     （api.short/api.cover 消费 currentBody()——body 形与 buy/sell 同构）；
#   ④ 空头台账：表头字面组「开仓均价/融券费已计/最近计费日」+ short_margin_used 仪表消费
#     + shorts 空态诚实行（空数组 ⇒ emptyRow ⛔ 隐藏区块）；
#   ⑤ 回执方向：tradeReceipt 四动作方向文案（「融券做空」「买券还券」）+ 色块映射
#     （short = 卖出方向绿、cover = 买入方向红——A 股惯例同源）；
#   ⑥ 诚实空值：空头现价 null ⇒ "—" 分支（行情不可得 ⛔ 假价——G107 ④ 同族）+
#     fee_last_date null ⇒ "—"（未计费诚实缺省）；
#   ⑦ js 产物本臂（G125③ 同款 local 判）：emit 产物在场 ⇒ panels-trade.js 含做空字面
#     （emit 过期防线；缺场 ⇒ 本臂不判 ⛔ 假红）。
# 变异候选：删 api.short ⇒ ①红；ShortPositionView 删键 ⇒ ②红；按钮撤 ⇒ ③红；
#   台账删 ⇒ ④红；方向文案回退 ⇒ ⑤红；null 分支改 0 ⇒ ⑥红；改 src 忘 emit ⇒ ⑦红。
from __future__ import annotations

from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"
_WEB = Path(__file__).resolve().parents[2] / "apps" / "web"


def _api_src() -> str:
    return (_SRC_DIR / "api.ts").read_text(encoding="utf-8")


def _types_src() -> str:
    return (_SRC_DIR / "types.ts").read_text(encoding="utf-8")


def _trade_src() -> str:
    return (_SRC_DIR / "panels-trade.ts").read_text(encoding="utf-8")


def test_g126_1_api_endpoint_vocabulary() -> None:
    s = _api_src()
    assert "/trade/short" in s, "api.ts 缺 trade/short 端点词汇"
    assert "/trade/cover" in s, "api.ts 缺 trade/cover 端点词汇"
    assert "short(body: Record<string, string>): Promise<TradeResult>" in s
    assert "cover(body: Record<string, string>): Promise<TradeResult>" in s


def test_g126_2_types_contract() -> None:
    s = _types_src()
    assert "export interface ShortPositionView" in s
    for k in ("symbol_id", "qty", "avg_entry_price", "fee_paid", "fee_last_date"):
        assert k in s, f"ShortPositionView 缺键 {k}（server _shorts_view 键形——D154）"
    assert "shorts?: ShortPositionView[]" in s, "AccountStateView 缺 additive shorts?"
    assert "short_margin_used?: string" in s, "AccountStateView 缺 additive short_margin_used?"
    assert "player_id?: string" in s, "AccountStateView 缺 additive player_id?"


def test_g126_3_four_action_entry() -> None:
    s = _trade_src()
    assert "融券做空" in s, "「融券做空」按钮缺位"
    assert "买券还券" in s, "「买券还券」按钮缺位"
    assert "act(kind: \"buy\" | \"sell\" | \"short\" | \"cover\")" in s, "act 四动作分派缺位"
    # B237/G139 随动：act() 改消费单一 body（currentBody() + order_id 幂等键——
    # V-03 接线）——证人锚随重构（api.short/api.cover 消费面不变）。
    assert "api.short(body)" in s
    assert "api.cover(body)" in s


def test_g126_4_shorts_ledger() -> None:
    s = _trade_src()
    for col in ('"开仓均价"', '"融券费已计"', '"最近计费日"'):
        assert col in s, f"空头台账表头缺列 {col}"
    assert "S.acct.short_margin_used" in s, "short_margin_used 仪表零消费"
    assert "当前无融券空头" in s, "空台账诚实空态行缺位"
    assert "S.acct.shorts" in s, "shorts 键零消费"


def test_g126_5_receipt_direction() -> None:
    s = _trade_src()
    assert 'r.action === "short" ? "融券做空"' in s, "回执 short 方向文案缺位"
    assert 'r.action === "cover" ? "买券还券"' in s, "回执 cover 方向文案缺位"
    # 色块映射：short = 卖出方向、cover = 买入方向（A 股惯例同源）
    assert 'r.action === "buy" || r.action === "cover" ? " fill-receipt-buy"' in s
    assert 'r.action === "sell" || r.action === "short" ? " fill-receipt-sell"' in s


def test_g126_6_null_honest_branches() -> None:
    s = _trade_src()
    assert 'sp === null ? "—"' in s, "空头现价 null 分支缺位（行情不可得 ⛔ 假价）"
    assert 'sv.fee_last_date ?? "—"' in s, "fee_last_date null 诚实缺省缺位"


def test_g126_7_js_products_local() -> None:
    """⑦ emit 产物在场 ⇒ 做空字面已 emit（改 src 忘 tsc -p ⇒ 本臂红）。"""
    js = _WEB / "panels-trade.js"
    if not js.exists():
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红——G125③ 同款）
    t = js.read_text(encoding="utf-8")
    assert "融券做空" in t, "panels-trade.js 缺做空字面——src 已改 emit 未随（跑 tsc -p apps/web）"
