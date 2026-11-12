# tests/sentiment/test_sentiment_switch.py —— 舆情开关证人（B061 一期骨架 + B071 三期场景 + B073
# 设置驱动随动改造 + B079/D107 按季差异化随动改造 + B087 证人环境隔离改造）。判据：**缺省 False**
# （无配置文件——D89 现状语义零破坏——D101 设置驱动演进：用户设置 data/sentiment_config.json
# {"enabled": bool}；D107 season_id 形态校验 ^S\d{4}Q[1-4]$（⛔ 路径穿越——"X-INVALID" 从静默
# False 改为显式 raise——B073 旧证人随动先例：语义变更用例随动——逻辑不动））；快照形状契约含
# sentiment_enabled 布尔键（B048 一期定义——快照/账本记录开关状态）。
# **B087 隔离裁决**：本文件原三用例直读生产 DEFAULT_CONFIG_PATH——B084 用户开启 S2026Q1=true 后
# "缺省 False" 断言在真实工作区必红（HEAD 干净 worktree 复跑 43 全绿实锤=用户态相关而非码回归）
# ——证人判据"缺配置 ⇒ False"与用户真配置无关，改 config_path 指向 tmp 空目录（D101 可测性参数
# 证人 tmp 注入 ⛔ 全局副作用先例——隔离后测试不再依赖 data/ 内容）。
# ⛔ 联网：纯函数单元。
import pytest

from sentiment import sentiment_enabled


def test_sentiment_disabled_by_default(tmp_path):
    # D101 缺省 False——无配置文件环境（tmp 隔离 ⛔ 真实 data/——B087）
    assert sentiment_enabled("S2026Q1", config_path=tmp_path / "absent.json") is False


def test_sentiment_any_season_disabled(tmp_path):
    # D107：合法形态季均缺省 False（无配置环境——两级都不存在 ⇒ False——B087 tmp 隔离）
    assert all(sentiment_enabled(s, config_path=tmp_path / "absent.json") is False
               for s in ("S2026Q1", "S2026Q2", "S2099Q4"))


def test_sentiment_invalid_season_raises():
    """D107：season_id 形态校验（⛔ 路径穿越——季文件名注入防线——server.py SEASON_RE 同款）——
    "X-INVALID" 从 B061 静默 False 改为显式 raise（语义演进——旧证人随动改造——B073 先例）。
    形态校验先于文件读取（raise 不触配置面——无需隔离注入）。"""
    with pytest.raises(ValueError, match="season_id"):
        sentiment_enabled("X-INVALID")


def test_snapshot_shape_records_switch(tmp_path):
    """快照形状契约（D89 一期——blind_snapshot 接线消费面：加键向后兼容——消费方
    server._load_snapshot/apps-web 渲染均只读既有键——B055 产物结构变更教训静态审查）。
    B087：布尔键判据与真值无关——tmp 注入固定 False 态（⛔ 随用户 data/ 值漂移）。"""
    snap = {"blind_bars": [], "season_id": "S2026Q1", "reveal_schedule": [],
            "sentiment_enabled": sentiment_enabled("S2026Q1", config_path=tmp_path / "absent.json")}
    assert isinstance(snap["sentiment_enabled"], bool)    # 布尔键（契约——⛔ 缺键/None）
    assert snap["sentiment_enabled"] is False             # 无配置环境 ⇒ 缺省 False（D89）