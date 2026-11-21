# tests/api/test_g109_first_win_feedback.py —— G109 首胜反馈棘轮（B206/C4①+W15+W9）
# 判据（design_review_b199 C4「首胜时刻没有『赢』的感觉」+ W15「成交回执视觉过弱——
#   一行小灰字」+ report_b199 W9「入季可见反馈为零——点『当前玩家入季』屏幕零变化」）：
#   ① 回执卡在位：panels.ts #fill-receipt 容器 + tradeReceipt(receipt, status, r) 新签名
#     + 方向色块类 fill-receipt-buy/sell + 「成交回执」题；styles.css .fill-receipt 族
#     规则 ≥8（原 status-line 一行小灰字承载成交明细的形态根除防线）；
#   ② 费用分项 additive：server.py trade/advance 两处 fills 序列化均含
#     commission/stamp_tax/transfer_fee 三键（×2——Kernel CostBreakdown 逐层透传，
#     costs_total 权威合计不变）+ types.ts FillView 三键 + panels 消费（「费用分项：」
#     逐层 + 旧响应缺键 ⇒ 「费用合计：」单行如实降级 ⛔ 假分项）；
#   ③ W9 入季确认卡：panels.ts joinConfirm 模块态 + renderJoinCard 渲染（「✅ 入季成功」
#     + 初始资金「已到账」/幂等「未重复发放」双态 + 「去交易台开第一单」CTA 派
#     mt:goto-tab）+ main.ts 监听接 selectTab（跨模块切 tab 走事件——panels ⛔ import main）；
#   ④ 「去持仓看」锚链：#trade-positions 锚（renderSide 持仓表头）+ 回执卡链接
#     scrollIntoView 引用（锚改名即红——链接指空防线）；
#   ⑤ 首胜结构正锚：回执脚「现金 … → 净值 …」在卡内 + status-line 保留错误/预检通道
#     （「下单失败：」/「推进失败：」仍在 act/adv catch 面——成功路径不再走 status）。
# 变异候选：回执卡渲染删 ⇒ ①⑤红；费用键删任一序列化位 ⇒ ②红（单边分项断裂）；
#   入季卡删 ⇒ ③红；CTA 事件删 ⇒ ③红；锚改名 ⇒ ④红；status 回退承载成交 ⇒ ⑤红。
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SRC = ROOT / "apps" / "web" / "src"
MAIN = _SRC / "main.ts"
TYPES = _SRC / "types.ts"
STYLES = ROOT / "apps" / "web" / "styles.css"
SERVER = ROOT / "packages" / "api" / "server.py"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _panels() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (_SRC / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def test_g109_1_receipt_card_wiring() -> None:
    panels = _panels()
    styles = _read(STYLES)
    assert 'attrs: { id: "fill-receipt", hidden: "" }' in panels, "回执卡容器在位"
    assert "function tradeReceipt(receipt: HTMLElement, status: HTMLElement, r: TradeResult)" in panels, "新签名（卡+状态线分通道）"
    assert "fill-receipt-buy" in panels and "fill-receipt-sell" in panels, "方向色块类双臂"
    assert "fill-dir" in panels and "成交回执" in panels, "方向徽 + 卡题"
    rules = [".fill-receipt ", ".fill-receipt[hidden]", ".fill-receipt-buy", ".fill-receipt-sell",
             ".fill-receipt-head", ".fill-dir", ".fill-receipt-body", ".fill-receipt-foot",
             ".fill-goto", "@keyframes fill-receipt-in"]
    for r in rules:
        assert r in styles, f"样式缺 {r}"
    assert "@media (prefers-reduced-motion: reduce) { .fill-receipt { animation: none; } }" in styles, "动效可关闭"


def test_g109_2_fee_breakdown_additive() -> None:
    server = _read(SERVER)
    types = _read(TYPES)
    panels = _panels()
    for key in ("commission", "stamp_tax", "transfer_fee"):
        n = server.count(f'"{key}": str(f.costs.{key})')
        assert n == 2, f"server.py 两处 fills 序列化应含 {key}：{n}"
    assert "commission?: string; stamp_tax?: string; transfer_fee?: string;" in types, "FillView additive 三键"
    assert "费用分项：佣金" in panels and "印花税" in panels and "过户费" in panels, "逐层消费在位"
    assert "费用合计：${fmt.money(total.toFixed(2))}" in panels, "旧响应缺键如实降级（⛔ 假分项）"


def test_g109_3_join_confirm_visible() -> None:
    panels = _panels()
    main = _read(MAIN)
    assert "joinConfirm: null as { sid: string; pid: string; cash: string | null; idempotent: boolean } | null" in panels, \
        "确认态模块变量（B219/D225 拆分随动：迁 S hub 单点——panels-core S.joinConfirm）"
    assert panels.count("renderJoinCard()") >= 2, "渲染点 ≥2（join 手柄 + renderConsole 起手复渲——mt:joined 重建吞反馈防线）"
    assert "✅ 入季成功" in panels, "卡题在位"
    assert "已到账" in panels and "初始资金未重复发放" in panels, "到账/幂等双态文案"
    assert "去交易台开第一单" in panels and 'new CustomEvent("mt:goto-tab"' in panels, "CTA + 跨模块切 tab 事件"
    assert '"mt:goto-tab"' in main and "selectTab(panel)" in main, "main 监听接 selectTab"


def test_g109_4_positions_anchor() -> None:
    panels = _panels()
    assert 'attrs: { id: "trade-positions" }' in panels, "持仓表头锚在位"
    assert panels.count('"去持仓看 ↓"') == 1, "回执卡链接文案"
    assert 'document.getElementById("trade-positions")?.scrollIntoView' in panels, "锚引用（改名即红——链接指空防线）"


def test_g109_5_status_error_channel_kept() -> None:
    panels = _panels()
    assert "现金 ${fmt.money(r.cash)} → 净值 ${fmt.money(r.equity)}" in panels, "回执脚现金/净值在卡内（B240/D246 文案随 equity 口径漂移）"
    assert "下单失败：" in panels and "推进失败：" in panels, "status 错误通道保留"
    assert 'status.textContent = "";' in panels, "成功路径清忙碌面（错误/成功分通道）"
