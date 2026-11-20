"""G119（B216/D223）：推进世界变化感棘轮——W10 面进阶（推进 = 全场回合的世界可见化）。

四臂（零服务端改动——G088 open body events_enabled 与 D181 advance bots 键服务端已有，
本批纯前端解锁消费）：
  ① 投影形：BotTurnView（bot_id/strategy/fills/cash/nav）+ TradeResult.bots? additive；
  ② 回执面：🤖 AI 对手动向行（bot 行动只读展示——⛔ 前端复算 bot 账户）+ 无事发生判据
    含 r.bots?.length（对手动了 ⛔ 说无事）；
  ③ 开赛事件开关：#open-events checkbox + for label + openSeason opts 条件体
    （events_enabled: true 仅勾选时发送——opt-in 闸服务端权威 G088）；
  ④ api 面：openSeason(sid, opts?) additive 签名。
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


def test_g119_1_types() -> None:
    """① BotTurnView 投影形 + TradeResult.bots? additive。"""
    types = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "export interface BotTurnView" in types
    seg = types.split("export interface BotTurnView", 1)[1].split("}", 1)[0]
    for key in ("bot_id", "strategy", "fills", "cash", "nav"):
        assert key in seg, f"投影键 {key}"
    assert "bots?: BotTurnView[]" in types, "TradeResult additive bots 键"


def test_g119_2_receipt_bots() -> None:
    """② 回执 AI 对手动向 + 无事发生判据。"""
    panels = _panels_family()
    assert "🤖 ${b.bot_id}（${b.strategy}）" in panels, "bot 行动行在位"
    assert "r.bots?.length" in panels
    assert "!r.bots?.length" in panels, "无事发生判据含 bots（对手动了 ⛔ 说无事）"
    assert "fill-bot" in panels or '"fill-bot"' in panels, "样式类挂点"


def test_g119_3_open_events_toggle() -> None:
    """③ 开赛卡事件开关。"""
    panels = _panels_family()
    assert 'id: "open-events"' in panels, "checkbox 挂点"
    assert 'for: "open-events"' in panels, "label for 关联"
    assert "启用市场事件" in panels, "开关人话标签"
    assert "api.openSeason(curSid(), { eventsEnabled: evChk.checked })" in panels, \
        "开赛体条件发送（仅勾选时 events_enabled: true——opt-in 闸 G088）"


def test_g119_4_api_signature() -> None:
    """④ api openSeason additive 签名。"""
    api_ts = (SRC / "api.ts").read_text(encoding="utf-8")
    assert "openSeason(sid: string, opts?: { eventsEnabled?: boolean })" in api_ts
    assert "events_enabled: true" in api_ts, "服务端 open body 键名（G088 契约）"
