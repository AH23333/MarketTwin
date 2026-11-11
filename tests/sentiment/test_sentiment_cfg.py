# tests/sentiment/test_sentiment_cfg.py —— D101 设置驱动证人（B073 新形态首跑）。
# 判据：配置缺失缺省 False（现状语义零破坏——D89 延续）+ {"enabled": true} → True + 显式
# false → False + 解析失败/形态非 bool raise（⛔ 静默照收——K016 家族）+ blind 门控读配置
# （开启态实测——B061 false-only 下机制本体直测——D101 开关开后 abstract 层真实路径）。
# ⛔ 联网：纯函数单元（config_path 参数 tmp 注入 ⛔ 全局副作用）。
import json

import pytest

from sentiment import sentiment_enabled
from sentiment.blind import abstract_for_blind

SM = {"symbols": {"600519": "B8D4D07AB"}, "dates": {"2026-01-05": "B-0001"}}
SIGS = [{"symbol": "600519", "day": "2026-01-05", "direction": 1}]


def _write(tmp_path, obj):
    p = tmp_path / "sentiment_config.json"
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def test_cfg_missing_defaults_false(tmp_path):
    assert sentiment_enabled("S2026Q1", config_path=tmp_path / "no.json") is False  # 缺省 False


def test_cfg_enabled_true(tmp_path):
    p = _write(tmp_path, {"enabled": True})
    assert sentiment_enabled("S2026Q1", config_path=p) is True


def test_cfg_disabled_explicit_false(tmp_path):
    p = _write(tmp_path, {"enabled": False})
    assert sentiment_enabled("S2026Q1", config_path=p) is False


def test_cfg_invalid_json_raises(tmp_path):
    p = tmp_path / "sentiment_config.json"
    p.write_text("{残缺", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        sentiment_enabled("S2026Q1", config_path=p)   # ⛔ 静默照收——K016 家族


def test_cfg_non_bool_raises(tmp_path):
    p = _write(tmp_path, {"enabled": "yes"})
    with pytest.raises(ValueError, match="形态"):
        sentiment_enabled("S2026Q1", config_path=p)   # 形态钉 ⛔ 静默


def test_blind_gate_reads_cfg_true(tmp_path):
    """开启态实测（D101——B061 false-only 下机制本体直测——开关开后 abstract 层真实路径）。"""
    p = _write(tmp_path, {"enabled": True})
    out = abstract_for_blind(SIGS, SM, "S2026Q1", config_path=p)
    assert out == [{"rand_id": "B8D4D07AB", "rel_idx": "B-0001", "direction": 1}]


def test_blind_gate_reads_cfg_false(tmp_path):
    p = _write(tmp_path, {"enabled": False})
    assert abstract_for_blind(SIGS, SM, "S2026Q1", config_path=p) == []

# ---------- D107：按季差异化（季文件覆盖 + 全局缺省——用户拍板「季文件覆盖 + 全局缺省」） ----------


def _write_season(tmp_path, sid, obj):
    p = tmp_path / f"sentiment_config_{sid}.json"
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def test_season_override_true(tmp_path):
    """季文件存在 ⇒ 覆盖全局（全局 false + 季 true ⇒ True——D107 优先级链）。"""
    _write(tmp_path, {"enabled": False})
    _write_season(tmp_path, "S2026Q1", {"enabled": True})
    assert sentiment_enabled(
        "S2026Q1", config_path=tmp_path / "sentiment_config.json") is True


def test_season_override_false_over_global_true(tmp_path):
    _write(tmp_path, {"enabled": True})
    _write_season(tmp_path, "S2026Q1", {"enabled": False})
    assert sentiment_enabled(
        "S2026Q1", config_path=tmp_path / "sentiment_config.json") is False


def test_season_fallback_to_global(tmp_path):
    """季文件不存在 ⇒ 回退全局（D101 形态延续——零破坏——D107 优先级链）。"""
    p = _write(tmp_path, {"enabled": True})
    assert sentiment_enabled("S2026Q1", config_path=p) is True   # 无季文件 → 全局


def test_season_other_season_isolated(tmp_path):
    """季文件按季隔离（S2026Q2 文件不影响 S2026Q1——按季差异化语义实证）。"""
    _write(tmp_path, {"enabled": False})
    _write_season(tmp_path, "S2026Q2", {"enabled": True})
    cfg = tmp_path / "sentiment_config.json"
    assert sentiment_enabled("S2026Q1", config_path=cfg) is False   # Q1 回退全局 false
    assert sentiment_enabled("S2026Q2", config_path=cfg) is True    # Q2 季覆盖 true


def test_season_file_broken_raises(tmp_path):
    sp = tmp_path / "sentiment_config_S2026Q1.json"
    sp.write_text("{残缺", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        sentiment_enabled("S2026Q1", config_path=tmp_path / "sentiment_config.json")


def test_season_file_not_bool_raises(tmp_path):
    _write_season(tmp_path, "S2026Q1", {"enabled": "yes"})
    with pytest.raises(ValueError, match="形态"):
        sentiment_enabled("S2026Q1", config_path=tmp_path / "sentiment_config.json")


def test_season_id_bad_format_raises():
    """season_id 形态校验（⛔ 路径穿越——季文件名注入防线——server.py SEASON_RE 同款）。"""
    with pytest.raises(ValueError, match="season_id"):
        sentiment_enabled("../evil")


def test_season_default_false_when_no_files(tmp_path):
    """两级都不存在 ⇒ False（D89 缺省延续——D107 优先级链末端）。"""
    assert sentiment_enabled("S2026Q1", config_path=tmp_path / "no.json") is False