# tests/sentiment/test_sentiment_switch.py —— 舆情开关证人（B061 一期骨架 + B071 三期场景 + B073
# 设置驱动随动改造 + B079/D107 按季差异化随动改造）。判据：**缺省 False**（无配置文件——D89 现状
# 语义零破坏——D101 设置驱动演进：用户设置 data/sentiment_config.json {"enabled": bool}；D107
# season_id 形态校验 ^S\d{4}Q[1-4]$（⛔ 路径穿越——"X-INVALID" 从静默 False 改为显式 raise——
# B073 旧证人随动先例：语义变更用例随动——逻辑不动））；快照形状契约含 sentiment_enabled 布尔键
# （B048 一期定义——快照/账本记录开关状态）。
# ⛔ 联网：纯函数单元。
import pytest

from sentiment import sentiment_enabled


def test_sentiment_disabled_by_default():
    assert sentiment_enabled("S2026Q1") is False          # D101 缺省 False（无配置文件——现状零破坏）


def test_sentiment_any_season_disabled():
    assert all(sentiment_enabled(s) is False
               for s in ("S2026Q1", "S2026Q2", "S2099Q4"))   # D107：合法形态季均缺省 False（无配置环境）


def test_sentiment_invalid_season_raises():
    """D107：season_id 形态校验（⛔ 路径穿越——季文件名注入防线——server.py SEASON_RE 同款）——
    "X-INVALID" 从 B061 静默 False 改为显式 raise（语义演进——旧证人随动改造——B073 先例）。"""
    with pytest.raises(ValueError, match="season_id"):
        sentiment_enabled("X-INVALID")


def test_snapshot_shape_records_switch():
    """快照形状契约（D89 一期——blind_snapshot 接线消费面：加键向后兼容——消费方
    server._load_snapshot/apps-web 渲染均只读既有键——B055 产物结构变更教训静态审查）。"""
    snap = {"blind_bars": [], "season_id": "S2026Q1", "reveal_schedule": [],
            "sentiment_enabled": sentiment_enabled("S2026Q1")}
    assert isinstance(snap["sentiment_enabled"], bool)    # 布尔键（契约——⛔ 缺键/None）
    assert snap["sentiment_enabled"] is False