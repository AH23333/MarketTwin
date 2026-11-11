# G022 画像闸证人（D66；新目录首跑——执行计数约束：一次绿即收 ⛔ 反复重跑）。
# 正件：US_EQ/CN_A 画像全填 ⇒ 放行（G004 实测口径——E012 画像无 None）。
# 变异臂：fees 任一字段 None ⇒ raise / 顶层任一字段 None ⇒ raise / read_date 空 ⇒ raise。
# ⛔ 误杀防线：0/False/() 合法值放行（E012——commission_rate=0 是真实市场事实）。
import dataclasses
from decimal import Decimal

import pytest

from profiles.gate import assert_rank_allowed
from profiles.us_eq import us_eq_profile


def test_us_eq_profile_gate_passes():
    p = us_eq_profile()
    assert_rank_allowed(p)                          # G004 实测口径：画像无 None ⇒ 放行


def test_cn_a_profile_gate_passes():
    from profiles.cn_a import cn_a_profile
    p = cn_a_profile()
    assert_rank_allowed(p)


def test_gate_raises_on_none_fee():
    from dataclasses import replace
    from profiles.us_eq import US_EQ_FEES
    p = us_eq_profile(fees=replace(US_EQ_FEES, sec_fee_rate=None))   # 变异：留一个 None
    with pytest.raises(ValueError, match="G022 画像未填.*sec_fee_rate"):
        assert_rank_allowed(p)


def test_gate_raises_on_none_profile_field():
    p = us_eq_profile(settlement=None)
    with pytest.raises(ValueError, match="G022 画像未填.*settlement"):
        assert_rank_allowed(p)


def test_gate_raises_on_empty_read_date():
    p = us_eq_profile(read_date="")
    with pytest.raises(ValueError, match="read_date"):
        assert_rank_allowed(p)


def test_zero_and_false_are_legal_not_missing():
    p = us_eq_profile()                             # commission_rate=0 / odd_lot_sell_ok=True
    assert dataclasses.asdict(p)["fees"]["commission_rate"] == Decimal("0")
    assert_rank_allowed(p)                          # 0 值 ⛔ 误杀（E012 真实市场事实）


def test_gate_rejects_non_profile():
    with pytest.raises(ValueError, match="非 MarketProfile"):
        assert_rank_allowed({"market": "US_EQ"})    # ⛔ duck-typing 混入

def test_d114_bjb_segment_profile():
    """D114：cn_a_profile 北交所段位（limit 0.30 + lot 100——公开常识口径——
    实施前需现读北交所《交易规则》核实注记——B007 时效教训）。"""
    from decimal import Decimal
    from profiles.cn_a import CN_A_SEGMENT_LIMITS, CN_A_SEGMENT_LOTS, cn_a_profile
    p = cn_a_profile()
    assert p.lot("bjb") == 100
    assert ("bjb", Decimal("0.30")) in CN_A_SEGMENT_LIMITS
    assert ("bjb", 100) in CN_A_SEGMENT_LOTS