# tests/sentiment/test_blind_abstract.py —— D93 舆情四期 BLIND 抽象化证人（B065 新形态首跑）。
# 判据：_map_signals 映射核心（身份映射正确 + ⛔ 输出无泄漏（原始 symbol/日期子串）+
# 未知 symbol/日期 raise——⛔ 静默丢弃）+ abstract_for_blind 门控（false-only ⇒ []）+
# 纯函数（⛔ 输入不变）。
# ⛔ 联网：纯函数单元。I6 泄漏检查 = 输出序列化 ⛔ 含原始身份子串（leak_scan 家族精神）。
import json

import pytest

from sentiment.blind import _map_signals, abstract_for_blind

SM = {"symbols": {"600519": "B8D4D07AB", "000615": "A1B2C3D4E"},
      "dates": {"2026-01-05": "B-0001", "2026-01-06": "B-0002"}}
SIGNALS = [{"symbol": "600519", "day": "2026-01-05", "direction": 1},
           {"symbol": "000615", "day": "2026-01-06", "direction": -1}]


def test_map_signals_identity():
    out = _map_signals(SIGNALS, SM)
    assert out == [{"rand_id": "B8D4D07AB", "rel_idx": "B-0001", "direction": 1},
                   {"rand_id": "A1B2C3D4E", "rel_idx": "B-0002", "direction": -1}]


def test_map_signals_output_no_leak():
    """I6 泄漏检查（leak_scan 家族精神——字段级）：输出序列化 ⛔ 含原始 symbol/日期。"""
    out = _map_signals(SIGNALS, SM)
    payload = json.dumps(out, ensure_ascii=False)
    for raw in ("600519", "000615", "2026-01-05", "2026-01-06"):
        assert raw not in payload                     # ⛔ 原始身份泄漏
    assert "secret_map" not in payload                # ⛔ 映射表本体出输出


def test_map_signals_unknown_symbol_raises():
    with pytest.raises(ValueError, match="symbol"):
        _map_signals([{"symbol": "999999", "day": "2026-01-05", "direction": 1}], SM)


def test_map_signals_unknown_day_raises():
    with pytest.raises(ValueError, match="日期"):
        _map_signals([{"symbol": "600519", "day": "2030-12-31", "direction": 1}], SM)


def test_map_signals_missing_key_raises():
    with pytest.raises(ValueError, match="缺键"):
        _map_signals([{"symbol": "600519", "day": "2026-01-05"}], SM)   # ⛔ 缺 direction


def test_map_signals_pure():
    snap = [dict(n) for n in SIGNALS]
    _map_signals(SIGNALS, SM)
    assert SIGNALS == snap                            # ⛔ 输入不变（纯函数）


def test_abstract_for_blind_gated_empty(tmp_path):
    """D93 门控关态：配置缺失 ⇒ sentiment_enabled=False ⇒ []（缺省 False 语义）。
    B087 隔离改造：原用例直读生产 DEFAULT_CONFIG_PATH——B084 用户开启季文件后必红
    （HEAD 干净 worktree 全绿实锤 = 用户态相关而非码回归）——证人判据与用户真配置
    无关，改 tmp 注入（test_sentiment_cfg._write 同款手法）。"""
    gated = abstract_for_blind(SIGNALS, SM, "S2026Q1",
                               config_path=tmp_path / "absent.json")
    assert gated == []                                  # 关态：恒空信号（⛔ 空转映射）


def test_abstract_for_blind_gate_open_passes(tmp_path):
    """B087 补双态对照：门开（季/全局配置 true 注入）⇒ 信号真实映射进输出——
    原文件只有 ⛔ 开态正例（D107 时代生产开启实锤落在 blind_snapshot 管道面），
    单元面补齐后两分支不再是单臂证明。"""
    import json as _json
    p = tmp_path / "sentiment_config.json"
    p.write_text(_json.dumps({"enabled": True}), encoding="utf-8")
    opened = abstract_for_blind(SIGNALS, SM, "S2026Q1", config_path=p)
    assert opened == [{"rand_id": "B8D4D07AB", "rel_idx": "B-0001", "direction": 1},
                      {"rand_id": "A1B2C3D4E", "rel_idx": "B-0002", "direction": -1}]