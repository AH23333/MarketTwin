# DSR（Bailey & López de Prado, The Deflated Sharpe Ratio；M0-P3 逐字转录定形 docs/07 §4.2，
# E015/G003 已校核参考实现 4 例逐位，探针 results.json 现读）。
# EMC=0.5772156649（Snippet 1 逐字）；⛔ 改系数——变异即破 G037 逐位一致（tests/experiment 反臂咬住）。
# Z/Z⁻¹ 用 stdlib statistics.NormalDist（D27：零新产品依赖，scipy ⛔ 入产品）。
import math
from statistics import NormalDist

EMC = 0.5772156649
_ND = NormalDist()


def max_expected_z(n_trials: int) -> float:
    """跨试验期望最大 Z：((1−γ)·Z⁻¹[1−1/N] + γ·Z⁻¹[1−1/(N·e)])。N ⛔ <2（Z⁻¹[0] 无界）。"""
    if n_trials < 2:
        raise ValueError(f"n_trials={n_trials} ⛔ <2")
    n = n_trials
    return ((1.0 - EMC) * _ND.inv_cdf(1.0 - 1.0 / n)
            + EMC * _ND.inv_cdf(1.0 - 1.0 / (n * math.e)))


def sr0(var_sr: float, n_trials: int, obs_per_year: float = 250.0) -> float:
    """SR̂₀ = √(V[{ŝR_n}]/obs_per_year) · maxZ(N)。var_sr = 跨试验 Sharpe 估计方差。"""
    if var_sr < 0:
        raise ValueError(f"var_sr={var_sr} ⛔ 负数")
    return math.sqrt(var_sr / obs_per_year) * max_expected_z(n_trials)


def dsr(sr_annual: float, var_sr: float, n_trials: int, t_obs: int,
        skew: float, kurt: float, obs_per_year: float = 250.0) -> tuple:
    """DSR = Z[((ŝR−SR̂₀)·√(T−1)) / √(1−γ̂₃·ŝR + ((γ̂₄−1)/4)·ŝR²)]。
    sr_annual=年化 Sharpe；skew/kurt=日收益偏度/**总峰度**（Normal⇒(0,3)，⛔ excess）。
    返回 (dsr, sr0, sr_daily)。"""
    if t_obs < 2:
        raise ValueError(f"t_obs={t_obs} ⛔ <2")
    sr = sr_annual / math.sqrt(obs_per_year)
    s0 = sr0(var_sr, n_trials, obs_per_year)
    denom_sq = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr * sr
    if denom_sq <= 0:
        raise ValueError("分母平方 ⛔ ≤0（γ̂₃/γ̂₄/ŝR 组合无效）")
    z = (sr - s0) * math.sqrt(t_obs - 1) / math.sqrt(denom_sq)
    return _ND.cdf(z), s0, sr