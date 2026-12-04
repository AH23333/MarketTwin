# tests/api/test_g186_b287_game_loop.py —— G186 总览游戏回合面（B287/游戏性）
# 背景：用户令「项目是网页游戏，但完全不像游戏」——核心循环（游戏日/推进）此前只
# 藏在交易台下单表单底部，总览首屏看不到「今天该做什么」。判据：
#   ① 总览主行动在位：本季行情窗 + 游戏进度 k/N + 「▶ 推进一天 → 服务端目标日」/
#      「▶ 从行情窗起点开始」/「已到行情前沿」三态文案（源码锚）。
#   ② 推进目标 = /account next_trade_day 权威（⛔ 前端日历猜测——B275 同族）。
#   ③ 未入季闸：注册未入季 ⇒ 只出「先入季」CTA（advance 服务端必 400——⛔ 死按钮）。
#   ④ HUD 游戏日：main.ts 顶栏读 last_action_date（与行情前沿区分）。
#   ⑤ 推进后随动：mtAcctChanged + 全量重绘 + 成就现读（序列守卫 ovRenderSeq）。
# 变异候选：删未入季闸 ⇒ ③红（死按钮）；推进目标改日历派生 ⇒ ②红；删 mtAcctChanged
#   ⇒ ⑤红。
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_WEB = _ROOT / "apps" / "web" / "src"


def _overview() -> str:
    return (_WEB / "panels-overview.ts").read_text(encoding="utf-8")


def _main() -> str:
    return (_WEB / "main.ts").read_text(encoding="utf-8")


def test_g186_1_game_loop_actions_in_place():
    """① 行情窗 + 游戏进度 + 三态主行动文案。"""
    src = _overview()
    assert "本季行情窗" in src
    assert "游戏进度 ${k}/${gameTotal} 天" in src
    assert "▶ 推进一天 → ${nextDay}" in src
    assert "▶ 从行情窗起点开始（${start}）" in src
    assert "已到行情前沿（${cursor}）" in src


def test_g186_2_target_is_server_authoritative():
    """② 推进目标 = /account next_trade_day（⛔ 日历猜测）。"""
    src = _overview()
    assert "acctNow?.next_trade_day" in src
    assert "advanceOneDay(nextDay" in src
    seg = src.split("async function advanceOneDay", 1)[1].split("\n// B215", 1)[0]
    assert "api.advance(target)" in seg


def test_g186_3_unjoined_gate_no_dead_button():
    """③ 未入季 ⇒ 先入季 CTA（advance 必 400——⛔ 死按钮）。"""
    src = _overview()
    assert 'if (!joined)' in src
    assert "先入季（领 100 万初始资金）" in src
    assert 'goto("p-account")' in src


def test_g186_4_hud_game_day():
    """④ 顶栏 HUD 游戏日（玩家游标——与行情前沿区分）。"""
    src = _main()
    assert 'seg("游戏日 ", a.last_action_date)' in src


def test_g186_5_advance_followup_wiring():
    """⑤ 推进后随动：成就现读 + 账户事件 + 序列守卫全量重绘 + 音效。"""
    src = _overview()
    seg = src.split("async function advanceOneDay", 1)[1].split("\n// B215", 1)[0]
    assert "void checkAchievements()" in seg
    assert "mtAcctChanged()" in seg
    assert "seq === ovRenderSeq" in seg
    assert "await renderOverview(host)" in seg
    assert 'sfx("fill")' in seg
