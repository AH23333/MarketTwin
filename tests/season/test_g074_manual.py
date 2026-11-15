# G074 证人：生成器说明书内核（D163 赛季运营闭环一期）——基准分布五件套/Oracle 上界/红利 verdict/I6 guard。
# 手算锚：等权 sharpe = mean/sd×√len ⛔ 年化（<1.0）；oracle 逐日 argmax 平局 ⇒ 字典序首。
# 前视检验坑：只 ×2 单 symbol 末 bar 收盘——全 symbol 统一 ×2 是单调变换 argmax 不变 ⇒ 假红。
import math
import statistics
from decimal import Decimal

import numpy as np
import pytest

from season.manual import (BASELINE_NAMES, REBALANCE_PERIOD,
                           baseline_suite, build_generator_manual,
                           daily_returns, generator_dividend_verdict,
                           oracle_upper_bound)


def _bars(returns_by_sym):
    """{sym: [逐 bar 收益]} → bars（基价 100.0 + sorted 序 j——收益与起始价解耦）。"""
    bars = []
    for j, sym in enumerate(sorted(returns_by_sym)):
        px = 100.0 + j
        bars.append({"symbol_id": sym, "ts": "T-0000", "close": px})
        for i, r in enumerate(returns_by_sym[sym]):
            px = px * (1.0 + r)
            bars.append({"symbol_id": sym, "ts": f"T-{i + 1:04d}", "close": px})
    return bars


def _trending_bars():
    rets = {}
    for i in range(5):
        rets[f"R{i}"] = [0.01] * 42          # 5 升者 +1%/bar
    for i in range(2):
        rets[f"F{i}"] = [-0.02] * 42         # 2 降者 −2%/bar
    return _bars(rets)


def test_price_matrix_gap_raises():
    bars = [b for b in _bars({"A": [0.01, 0.01], "B": [0.01, 0.01]})
            if not (b["symbol_id"] == "B" and b["ts"] == "T-0002")]
    with pytest.raises(ValueError):
        daily_returns(bars, "equal_weight_rebalance", season_id="S1")   # 缺格 ⛔（同构 D71 前提）


def test_single_ts_raises():
    bars = [{"symbol_id": "A", "ts": "T-0000", "close": 100.0},
            {"symbol_id": "B", "ts": "T-0000", "close": 101.0}]
    with pytest.raises(ValueError):
        daily_returns(bars, "equal_weight_rebalance", season_id="S1")   # <2 ts ⛔ 收益序列空


def test_equal_weight_hand_computed_not_annualized():
    bars = _bars({"A": [0.10, -0.05, 0.10], "B": [-0.10, 0.04, -0.05]})
    rows = daily_returns(bars, "equal_weight_rebalance", season_id="S1")
    np.testing.assert_allclose(rows, [0.0, -0.005, 0.025], atol=1e-12)
    # 手算（statistics/math 独立路径 ⛔ 复用被测 numpy 实现）：
    r = [0.0, -0.005, 0.025]
    expected = statistics.mean(r) / statistics.pstdev(r) * math.sqrt(len(r))
    assert expected < 1.0                                   # ⛔ 年化（×√252 ≈ 14 方案必红）
    m = baseline_suite(bars, season_id="S1")["equal_weight_rebalance"]
    assert m["sharpe"] == Decimal(str(round(expected, 6)))
    assert m["cum_ret"] == Decimal("0.019875")              # 1×0.995×1.025 − 1
    assert m["max_dd"] == Decimal("-0.005")                 # 净值谷 0.995


def test_constant_returns_sd_zero_metrics():
    m = baseline_suite(_bars({"A": [0.01, 0.01]}), season_id="S1")["equal_weight_rebalance"]
    assert m["sharpe"] == Decimal("0")                      # sd=0 ⇒ 0（D71 同款缺省）
    assert m["cum_ret"] == Decimal("0.0201")                # 1.01² − 1
    assert m["max_dd"] == Decimal("0")


def test_momentum_trending_beats_reversion():
    bars = _trending_bars()
    mom = daily_returns(bars, "momentum", season_id="S1")
    rev = daily_returns(bars, "mean_reversion", season_id="S1")
    # t=21 信号：momentum top-5 = 5 升者（+0.01/行）；reversion bottom-5 = 2 降 + 3 升（−0.002/行）
    np.testing.assert_allclose(mom[21:], [0.01] * 21, atol=1e-9)
    np.testing.assert_allclose(rev[21:], [-0.002] * 21, atol=1e-9)
    s = baseline_suite(bars, season_id="S1")
    assert s["momentum"]["cum_ret"] > 0 > s["mean_reversion"]["cum_ret"]
    assert s["momentum"]["sharpe"] > 0 > s["mean_reversion"]["sharpe"]


def test_momentum_warmup_is_equal_weight():
    bars = _trending_bars()
    mom = daily_returns(bars, "momentum", season_id="S1")
    ew = daily_returns(bars, "equal_weight_rebalance", season_id="S1")
    assert REBALANCE_PERIOD == 21 and len(mom) == 42
    np.testing.assert_allclose(mom[:21], ew[:21], atol=1e-15)    # warmup = 等权持有（⛔ 空仓）
    assert not np.array_equal(mom[21:], ew[21:])                 # 信号期分岔


def test_oracle_hand_computed_tie_break():
    bars = _bars({"XA": [0.10, 0.02, 0.12, 0.01, 0.09, 0.03],
                  "XB": [0.02, 0.10, 0.12, 0.12, 0.03, 0.09]})
    m = oracle_upper_bound(bars)
    assert m["picked"] == ["XA", "XB", "XA", "XB", "XA", "XB"]   # 行 2 平局 ⇒ 字典序首 XA
    assert m["cum_ret"] == Decimal("0.803327")   # 1.1×1.1×1.12×1.12×1.09×1.09 − 1
    assert m["max_dd"] == Decimal("0")           # 逐行最优 ⇒ 净值单调升
    r = [0.10, 0.10, 0.12, 0.12, 0.09, 0.09]     # 逐日 max 收益
    expected = statistics.mean(r) / statistics.pstdev(r) * math.sqrt(6)
    assert m["sharpe"] == Decimal(str(round(expected, 6)))


def test_oracle_cum_dominates_all_baselines():
    bars = _bars({"XA": [0.10, 0.02, 0.12, 0.01, 0.09, 0.03],
                  "XB": [0.02, 0.10, 0.12, 0.12, 0.03, 0.09]})
    o = oracle_upper_bound(bars)["cum_ret"]
    s = baseline_suite(bars, season_id="S1")
    for name in BASELINE_NAMES:
        assert o > s[name]["cum_ret"]    # 逐行 max ≥ 任凸组合 ⇒ 累积支配（本例严格）
    # sharpe 支配 ⛔ 普遍成立（sd 效应）——⛔ 验（说明书只承诺 cum 上界）


def test_no_lookahead_last_bar_perturbation():
    rets = {}
    for i in range(4):
        rets[f"M{i}"] = [0.001 * (i + 1)] * 41 + [0.010 - 0.001 * i]   # 末行各异：M0 最大
    rets["F0"] = [0.002] * 41 + [0.004]
    rets["F1"] = [0.001] * 41 + [0.003]
    bars = _bars(rets)
    bars2 = [dict(b) for b in bars]
    for b in bars2:
        if b["symbol_id"] == "F1" and b["ts"] == "T-0042":
            b["close"] *= 2.0    # 只 ×2 单 symbol 末 bar（全 symbol 统一 ×2 = 单调变换 ⇒ 假红）
    before = {n: daily_returns(bars, n, season_id="S2026Q1") for n in BASELINE_NAMES}
    after = {n: daily_returns(bars2, n, season_id="S2026Q1") for n in BASELINE_NAMES}
    for n in BASELINE_NAMES:
        assert np.array_equal(before[n][:-1], after[n][:-1])    # 末 bar ⛔ 漏入历史行
    po = oracle_upper_bound(bars)["picked"]
    pa = oracle_upper_bound(bars2)["picked"]
    assert po[-1] == "M0" and pa[-1] == "F1"                    # oracle 末位确实吃到末 bar
    assert po[:-1] == pa[:-1]


def _random_bars():
    rets = {f"S{j:02d}": [0.0001 * (j + 1) + 0.00001 * t for t in range(43)]
            for j in range(30)}
    return _bars(rets)


def test_random_deterministic_same_season():
    bars = _random_bars()
    a = daily_returns(bars, "random", season_id="S2026Q1")
    b = daily_returns(bars, "random", season_id="S2026Q1")
    assert np.array_equal(a, b)               # sha256(season_id) 公开派生 ⇒ 同季必同


def test_random_differs_across_seasons():
    bars = _random_bars()
    a = daily_returns(bars, "random", season_id="S2026Q1")
    b = daily_returns(bars, "random", season_id="S2026Q2")
    assert not np.array_equal(a, b)           # 跨季换股（赛季可复现散列）


def test_unknown_baseline_name_raises():
    with pytest.raises(ValueError):
        daily_returns(_bars({"A": [0.01]}), "oracle", season_id="S1")   # ⛔ 五基准之外


def test_verdict_ok_median_hand_computed():
    v = generator_dividend_verdict([0.01, -0.02, 0.005], threshold=0.10)
    assert v["n_players"] == 3
    assert v["median"] == Decimal("0.005")    # sorted [−0.02, 0.005, 0.01] ⇒ 中位
    assert v["threshold"] == Decimal("0.1")
    assert v["verdict"] == "OK" and v["suggestion"] == []


def test_verdict_boundary_equal_threshold_ok():
    v = generator_dividend_verdict([0.10], threshold=0.10)
    assert v["verdict"] == "OK"               # 严格 > 才升档（== 边界 ⇒ OK）


def test_verdict_raise_difficulty_even_median():
    v = generator_dividend_verdict([0.20, 0.30], threshold=0.10)
    assert v["median"] == Decimal("0.25")     # 偶数 ⇒ 两中位均值
    assert v["verdict"] == "RAISE_DIFFICULTY"
    assert len(v["suggestion"]) == 3          # 升档/噪声底/换家族


def test_verdict_invalid_inputs_raise():
    with pytest.raises(TypeError):
        generator_dividend_verdict([0.01])                    # threshold 显式必传（缺 ⇒ 签名层）
    with pytest.raises(ValueError):
        generator_dividend_verdict([0.01], threshold=None)    # ⛔ 魔法数默认
    with pytest.raises(ValueError):
        generator_dividend_verdict([], threshold=0.10)        # 空输入 ⛔ verdict 无意义


def test_i6_guard_forbidden_keys_raise():
    bars = _bars({"A": [0.01, 0.01], "B": [-0.01, 0.02]})
    kw = dict(season_id="S2026Q1", generator_family="L1", noise_floor=None,
              dividends=[0.01], threshold=0.10)
    for leak in ({"seed": 42}, {"server_secret": "x"}, {"hmac_key": "y"}):
        with pytest.raises(ValueError):
            build_generator_manual(bars, gate_readings=leak, **kw)    # I6 公开面禁区


def test_manual_assembly_shape():
    bars = _bars({"A": [0.01, 0.01, -0.02], "B": [-0.01, 0.02, 0.01],
                  "C": [0.005, 0.0, 0.01]})
    gates = {"F1_alpha_scan": -1.246501, "F8_settle_sharpe": -0.951639}
    manual = build_generator_manual(bars, season_id="S2026Q1",
                                    generator_family="L1-bootstrap+L2-GARCH(MS)",
                                    noise_floor=None, dividends=[-0.294862],
                                    threshold=0.10, gate_readings=gates)
    assert set(manual) == {"season_id", "generator_family", "noise_floor",
                           "baseline_suite", "oracle_upper_bound",
                           "generator_dividend", "gate_readings"}
    assert manual["noise_floor"] is None                  # L1/L2 无显式 ε ⇒ None 诚实（⛔ 假装测过）
    assert manual["gate_readings"] == gates
    assert set(manual["baseline_suite"]) == set(BASELINE_NAMES)
    assert "picked" in manual["oracle_upper_bound"]
    assert manual["generator_dividend"]["verdict"] == "OK"    # −0.294862 < 0.10
