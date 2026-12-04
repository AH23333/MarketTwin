# tests/api/test_g188_b289_frontier_default.py —— G188 行情前沿缺省信号日回退（B289/游戏性）
# 背景（scratch 走查实锤）：公共演示账户游标 2026-11-13 = LIVE 数据前沿 ⇒ 原缺省
# 「信号日 = 游标当日」的次日无 bar——游客首单必 400「次日无行情」，开局承诺
# 「买第一单」首步断链。判据：
#   ① 回退逻辑：next_trade_day 缺/None（前沿）⇒ 缺省信号日 = 游标前一个有 bar
#      交易日（日轴 liveDayAxis 现读——成交日 = 游标当日，B230 同日续单语义）。
#   ② 前沿提示在位（为什么日期不是游戏日——玩家可见）。
#   ③ 推进按钮前沿禁用（⛔ 空转同日报成功——诚实禁用）。
#   ④ 正常路径零漂移：next_trade_day 在场 ⇒ 仍走游标同日缺省（B275 语义）。
# 变异候选：删回退 ⇒ ①红（游客首单 400 复辟）；删禁用 ⇒ ③红。
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_TRADE = (_ROOT / "apps" / "web" / "src" / "panels-trade.ts").read_text(encoding="utf-8")


def test_g188_1_frontier_fallback_to_prev_day():
    """① 前沿回退：next_trade_day 缺 ⇒ liveDayAxis 取游标前一日。"""
    assert 'else if (!/^\\d{4}-\\d{2}-\\d{2}$/.test(S.acct.next_trade_day ?? ""))' in _TRADE
    assert "await liveDayAxis()" in _TRADE
    assert "axis.filter((d) => d < progress).pop()" in _TRADE
    assert "if (prev) sigDefault = prev" in _TRADE


def test_g188_2_frontier_hint_visible():
    """② 前沿提示：信号日回退原因 + 出路（行情更新/新赛季）。"""
    assert "已在行情前沿——信号日默认回退到上一交易日" in _TRADE
    assert "继续推进需行情更新或新赛季" in _TRADE


def test_g188_3_advance_disabled_at_frontier():
    """③ 推进按钮 + 日期输入前沿禁用（⛔ 空转假成功）。"""
    assert 'advBtn.title = "游戏日已在行情前沿——行情更新后可继续推进"' in _TRADE
    assert "advDay.disabled = true" in _TRADE


def test_g188_4_normal_path_unchanged():
    """④ 正常路径：next_trade_day 在场 ⇒ 推进缺省仍用服务端权威日（B275 语义）。"""
    assert "let sigDefault = progress || recentTradeDate()" in _TRADE
    assert "const advNext = S.acct.next_trade_day" in _TRADE
    assert "advDefaultStr = advNext" in _TRADE
