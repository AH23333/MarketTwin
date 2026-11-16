# G084 证人：metrics_from_returns 直接单测（B168——B164 差距④「依次全部」序三；
# D168/D164 物理单源 packages/experiment/metrics.py——52 模块中唯一零直接引用者（B164 差距自检））。
# 正件：sharpe = mean/sd×√len（population sd；⛔ 年化）/sd=0 ⇒ 0（D71 同款缺省）/
# cum_ret = ∏(1+r)−1/max_dd = min((eq−peak)/peak)（eq = cumprod）/Decimal round 6 出账（D39 ⛔ float 污染）/空序列 raise。
# 变异臂（三重排他——len=4 ⇒ √len=2）：① 年化变体（mean/sd×√252 ≈ 3.175）与样本 sd 变体
# （ddof=1 ⇒ mean/0.011547×2 ≈ 3.464）均 ⛔ 现值 4.0 ② float 污染变体 ⛔ 现值（Decimal 类型证人）
# ③ NaN 缺省变体 ⛔ 现值（空序列 raise 证人——诚实缺省 ⛔ NaN，D164）。
from decimal import Decimal

import pytest

from experiment.metrics import metrics_from_returns


def test_sharpe_population_sd_not_annualized():
    # [0.01, 0.03, 0.01, 0.03]: mean=0.02 / population sd=0.01 / √4=2 ⇒ sharpe=4.0
    # （年化变体 ≈ 3.175 ⛔ / 样本 sd 变体 ≈ 3.464 ⛔——D164 口径 ⛔ 年化直接证人）。
    m = metrics_from_returns([0.01, 0.03, 0.01, 0.03])
    assert m["sharpe"] == Decimal("4")


def test_zero_sd_defaults_to_zero():
    # D71 同款缺省：恒定收益 sd=0 ⇒ sharpe=0（⛔ ZeroDivisionError ⛔ NaN——诚实缺省）。
    m = metrics_from_returns([0.01, 0.01, 0.01])
    assert m["sharpe"] == Decimal("0")


def test_cum_ret_and_max_dd_known_values():
    m = metrics_from_returns([0.01, 0.03, 0.01, 0.03])
    assert m["cum_ret"] == Decimal("0.082224")   # 1.0403² − 1 = 0.08222409 → round 6
    assert m["max_dd"] == Decimal("0")           # 单调上行 ⇒ 峰=现值 无回撤
    d = metrics_from_returns([0.10, -0.50, 0.10])
    assert d["max_dd"] == Decimal("-0.5")        # eq 1.1 → 0.55（峰 1.1）⇒ −50%


def test_decimal_type_and_round_six():
    # D39：出账 Decimal ⛔ float 污染；round 6 证人（0.12345678|9 → 0.123457）。
    m = metrics_from_returns([0.123456789, 0.0])
    assert all(isinstance(v, Decimal) for v in m.values())
    assert m["cum_ret"] == Decimal("0.123457")


def test_empty_sequence_raises():
    # metrics 前提：空序列 raise（诚实缺省 ⛔ NaN——D164）。
    with pytest.raises(ValueError):
        metrics_from_returns([])
