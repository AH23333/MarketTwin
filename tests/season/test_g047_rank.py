# G047 证人：排名口径（D47）——主分 = BLIND 盲测百分位；SYNTH/LIVE α ⛔ 计正式。
# 正件：official = {value: percentile, source: "BLIND"} + diagnostics 含 synth/live。
# 变异臂：假实现 official.source="SYNTH" / 缺 source / 缺 value / percentile 越界 ⇒ 各自 raise。
from decimal import Decimal

import pytest

from season.rank import assert_rank_purity, official_rank


def test_official_shape():
    r = official_rank(Decimal("0.75"), 0.0123, -0.0045)
    assert set(r) == {"official", "diagnostics"}
    assert r["official"] == {"value": Decimal("0.75"), "source": "BLIND"}
    assert r["diagnostics"]["synth_alpha"] == Decimal("0.0123")
    assert r["diagnostics"]["live_alpha"] == Decimal("-0.0045")


def test_official_value_decimal_from_string():
    # float 0.5 → Decimal("0.5")（str 强转——⛔ 二进制浮点尾巴进正式面）
    r = official_rank(0.5, 0, 0)
    assert isinstance(r["official"]["value"], Decimal)
    assert r["official"]["value"] == Decimal("0.5")


def test_purity_passes_on_official_rank_result():
    assert_rank_purity(official_rank(Decimal("1"), 0.1, 0.2)) is None    # 上边界 1 合法
    assert_rank_purity(official_rank(Decimal("0"), 0.1, 0.2)) is None    # 下边界 0 合法


def test_mutation_arm_fake_synth_source():
    with pytest.raises(ValueError):
        assert_rank_purity({"official": {"value": Decimal("0.9"), "source": "SYNTH"},
                            "diagnostics": {}})          # 假实现：SYNTH α 计正式


def test_mutation_arm_missing_source():
    with pytest.raises(ValueError):
        assert_rank_purity({"official": {"value": Decimal("0.9")}})      # 缺 source


def test_mutation_arm_missing_value():
    with pytest.raises(ValueError):
        assert_rank_purity({"official": {"source": "BLIND"}})            # 缺 value


def test_mutation_arm_percentile_out_of_range():
    with pytest.raises(ValueError):
        official_rank(Decimal("1.0001"), 0.0, 0.0)       # 越 [0,1] 上界
    with pytest.raises(ValueError):
        official_rank(Decimal("-0.0001"), 0.0, 0.0)      # 越下界
