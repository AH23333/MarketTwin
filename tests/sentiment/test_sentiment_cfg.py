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