"""G103（B201）：对照批棘轮——双代理走查 C3/C1/C24 收口（产品灵魂上屏第一刀）。

四臂：
  ① 落地默认页：api 模式 curTab = p-trade（游客落地见可玩面 ⛔ 961 个不可交易盲盘表）；
  ② 对照一眼卡：「对照一眼」+ blindEqualWeight（首尾收盘等权——展示派生标注）+
    fillTwinBlind 双态（数据不可得 ⇒ 如实降级 ⛔ 假数据）+ tradeReceipt events
    （D184 揭晓键上屏——「市场事件」行 + toast + 无事发生判据含 events）；
  ③ 双写常量：INITIAL_CASH_FRONTEND（注记义务族——漂移对照卡失真 ⛔ 静默）+
    TradeEventView 投影形（event_id/name/description/factor/symbols）；
  ④ 样式：.twin-body/.twin-num/.twin-gap 在位（三数卡布局）。
"""

from __future__ import annotations
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"


def _panels_family() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (SRC / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def test_g103_1_default_tab() -> None:
    """① api 模式落地 = 赛季总览（B213/D220——C3 演进）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'let curTab = SRC === "api" ? "p-overview" : "p-market";' in main, \
        "api 模式落地=赛季总览；file 模式维持行情快照面"


def test_g103_2_twin_card() -> None:
    """② 对照一眼卡 + events 回执（C1/C24）。"""
    panels = _panels_family()
    assert "对照一眼——你的成绩 vs 盲盘市场平均（展示派生）" in panels, "卡头在位（展示派生标注）"
    assert "function blindEqualWeight" in panels, "等权计算在位"
    assert "async function fillTwinBlind" in panels, "异步填充在位"
    assert "快照未生成" in panels, "不可得如实降级（⛔ 假数据）"
    assert "排名只认它" in panels, "盲盘语义一句话"
    assert "⚡ 市场事件：" in panels, "D184 揭晓键上屏（C24）"
    assert "!r.events?.length" in panels, "无事发生判据含 events（有事件 ⛔ 说无事）"
    assert "本机记住" in panels, "playerBadge 卡头 C13 残留清"


def test_g103_3_types_const() -> None:
    """③ TradeEventView 投影形 + 初始资金双写常量。"""
    types = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "export interface TradeEventView" in types
    seg = types.split("export interface TradeEventView", 1)[1].split("}", 1)[0]
    for key in ("event_id", "name", "description", "factor", "symbols"):
        assert key in seg, f"投影键 {key}"
    assert "events?: TradeEventView[]" in types, "TradeResult additive events 键"
    ui = (SRC / "ui.ts").read_text(encoding="utf-8")
    assert "export const INITIAL_CASH_FRONTEND = 1000000" in ui, "双写常量在位"
    assert "对照卡盈亏率失真" in ui, "注记义务（D100/D106 族）"


def test_g103_4_styles() -> None:
    """④ 三数卡样式在位。"""
    text = (WEB / "styles.css").read_text(encoding="utf-8")
    for cls in (".twin-body", ".twin-block", ".twin-num", ".twin-gap", ".twin-k"):
        assert cls in text, f"{cls} 在位"
