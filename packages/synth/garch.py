# L2 参数化生成器（G028/G029 深化；D50；docs/05 §一 L2 档）。
# GJR-GARCH(1,1) 因子层：σ²_t = ω + α·ε²_{t-1} + γ·max(-ε_{t-1},0)² + β·σ²_{t-1}
#（杠杆项显式——F4 机制存在，信号可测性 ⛔ 本刀兑现：2026-11-09 诊断实测杠杆相关
#   理论量级低于抽样噪声，兑现需杠杆机制重设计——开放项）。
# 参数校准 = **闭环校准**（D50 落地定形，B023 证人首跑咬出「因子层校准目标与组合层
#   脱节」后重构）：网格上生成**完整 L2 批**（含 idio/β 结构/volume），选组合层 F2 最
#   接近锚点组合层 F2 的参数组——idio 稀释在管道与校准两侧同样发生 ⇒ 抵消。
#   ⛔ 称为 MLE（教学级网格）；⛔ 因子层脱节校准（首跑咬出：网格 α≤0.20 的纯 GARCH
#   |r| ACF 上限 ~0.35 不可达锚点组合层 0.47 ⇒ err 超阈）。
import hashlib

import numpy as np

from .facts import acf1, facts_report
from .generate import rows_sha

FAMILY = "l2_garch"


def _seed_rng(seed) -> np.random.Generator:
    if isinstance(seed, str):
        seed = int(hashlib.sha256(seed.encode()).hexdigest()[:16], 16)
    return np.random.default_rng(int(seed))


def simulate_gjr(omega: float, alpha: float, gamma: float, beta: float,
                 n: int, rng, *, nu: float = 5.0, cap: float = 4e-2) -> np.ndarray:
    """GJR-GARCH(1,1) 路径（t(nu) 标准化 z——厚尾 F1）。⛔ 稳态参数约束由调用方保证。
    cap = σ² 防爆上限（B025 修复：⛔ 硬编码 1e-1 为锚点 4e-2 的 2.5 倍 ⇒ t(5) 极端值
    + 高上限 ⇒ 巨幅收益 ⇒ rows_to_RV NaN 传播（10 批 8 nan 实测）⇒ 对齐锚点 4e-2；
    z 尾部截断 ±4 + NaN 防线同步加。"""
    denom = 1.0 - alpha - gamma / 2.0 - beta
    sig2 = omega / denom if denom > 0 else 1e-4
    if np.isnan(sig2) or sig2 <= 0:
        sig2 = 1e-4                                # NaN/负值防线（⛔ 传播）
    eps = np.zeros(n)
    for t in range(n):
        zt = rng.standard_t(nu) / np.sqrt(nu / 3.0)
        zt = np.clip(zt, -4.0, 4.0)                # t(5) 尾部截断（⛔ 极端值驱动 σ² 爆）
        eps[t] = np.sqrt(sig2) * zt
        sig2 = omega + alpha * eps[t] ** 2 + gamma * max(-eps[t], 0.0) ** 2 + beta * sig2
        sig2 = min(sig2, cap)                      # σ² 上限（对齐锚点 4e-2）
        if np.isnan(sig2) or sig2 <= 0:
            sig2 = 1e-4                            # NaN/负值防线（⛔ 传播）
    return eps


def _estimate_betas_idio(anchor_R, r_m):
    """β_i = cov(R_i, r_m)/var(r_m)；idio σ = std(R_i − β_i·r_m)。"""
    r_mc = r_m - r_m.mean()
    var_m = float(np.dot(r_mc, r_mc))
    N = anchor_R.shape[1]
    betas = np.zeros(N)
    idio_sd = np.zeros(N)
    for j in range(N):
        rj = anchor_R[:, j]
        b = float(np.dot(rj - rj.mean(), r_mc)) / max(var_m, 1e-12)
        betas[j] = b
        idio_sd[j] = max(float(np.std(rj - b * r_m)), 1e-4)
    return betas, idio_sd


def _simulate_l2_batch(omega, alpha, gamma, beta, anchor_R, anchor_V,
                       n_days, rng):
    """给定 GARCH 参数生成完整 L2 批 ⇒ (Rn, Vn)（因子 GARCH + β·f + idio + volume）。"""
    T, N = anchor_R.shape
    r_m = anchor_R.mean(axis=1)
    betas, idio_sd = _estimate_betas_idio(anchor_R, r_m)
    f = simulate_gjr(omega, alpha, gamma, beta, n_days, rng)
    Rn = np.zeros((n_days, N))
    for t in range(n_days):
        for j in range(N):
            Rn[t, j] = betas[j] * f[t] + rng.normal(0.0, idio_sd[j])
    Vn = (anchor_V.mean(axis=0)[None, :]
          * (1.0 + 3.0 * np.abs(Rn)) * rng.lognormal(0.0, 0.25, size=Rn.shape))
    return Rn, Vn


def calibrate_garch(anchor_R, anchor_V, *, n_days: int = 246, trials: int = 2,
                    seed: int = 0) -> dict:
    """闭环校准（D50 落地定形）：网格上生成**完整 L2 批**（组合层统计量含 idio/β/
    volume 同管道），选 F2 最接近锚点组合层 F2 的参数组——idio 稀释两侧同发生 ⇒ 抵消。
    ⛔ 因子层脱节校准（首跑咬出：网格 α≤0.20 纯 GARCH |r| ACF 上限 ~0.35 不可达
    锚点组合层 0.47 ⇒ err 超阈）。
    ⛔ γ=2.5α 网格（二轮咬出：持久性 2.25α+β 全超 1 被砍 ⇒ 最大持久性 0.94 聚集
    不足 ⇒ L2 批 F2 负值）——γ=1.0α 标准 GJR + β 下移，高持久性 0.98 可达。"""
    anchor_R = np.asarray(anchor_R, dtype=float)
    anchor_V = np.asarray(anchor_V, dtype=float)
    r_m = anchor_R.mean(axis=1)
    target = float(acf1(np.abs(r_m)))
    best, best_err = None, None
    for alpha in (0.08, 0.12, 0.16, 0.20):
        gamma = 1.0 * alpha                      # 标准 GJR（⛔ 2.5α 网格持久性全灭）
        for beta in (0.58, 0.68, 0.78, 0.85):
            if 1.5 * alpha + beta >= 1.0:
                continue
            omega = 2e-4 * (1.0 - 1.5 * alpha - beta)
            rng = np.random.default_rng(seed)
            errs = []
            for _ in range(trials):
                Rn, Vn = _simulate_l2_batch(omega, alpha, gamma, beta,
                                            anchor_R, anchor_V, n_days, rng)
                errs.append(abs(float(acf1(np.abs(Rn.mean(axis=1)))) - target))
            err = float(np.mean(errs))
            if best_err is None or err < best_err:
                best = {"omega": omega, "alpha": alpha, "gamma": gamma,
                        "beta": beta, "err": err}
                best_err = err
    if best is None:
        raise ValueError("校准网格 ⛔ 无可行参数（1.5α+β < 1 约束）")
    return best


def generate_l2(anchor_R, anchor_V, *, n_days: int = 246, season_id: str = "S1",
                seed="l2-default") -> list:
    """L2 参数化生成（D50）：内部闭环校准 ⇒ 因子 GARCH 路径 + β·f + idio + volume。
    返回 rows（与 generate 同形状）。"""
    anchor_R = np.asarray(anchor_R, dtype=float)
    anchor_V = np.asarray(anchor_V, dtype=float)
    T, N = anchor_R.shape
    if n_days > T:
        raise ValueError(f"n_days={n_days} ⛔ > 锚点行数 {T}（L2 参数从全锚点估计）")
    cal = calibrate_garch(anchor_R, anchor_V, n_days=n_days,
                          seed=abs(hash(season_id)) % (2**31))
    rng = _seed_rng(seed)
    Rn, Vn = _simulate_l2_batch(cal["omega"], cal["alpha"], cal["gamma"],
                                cal["beta"], anchor_R, anchor_V, n_days, rng)
    px = np.full(N, 100.0)
    rows = []
    for t in range(n_days):
        ts = f"SYNTH-{t + 1:04d}"
        for j in range(N):
            prev = float(px[j])
            r = float(Rn[t, j])
            close = prev * (1.0 + r)
            o = prev
            hi = max(o, close) * (1.0 + abs(r) / 2.0)
            lo = min(o, close) * (1.0 - abs(r) / 2.0)
            rows.append({"board": "SYNTH", "symbol_id": f"SYM{j:02d}", "ts": ts,
                         "open": round(o, 4), "high": round(hi, 4),
                         "low": round(lo, 4), "close": round(close, 4),
                         "volume": int(max(1, float(Vn[t, j]))),
                         "adj_factor": 1.0, "halted": False})
            px[j] = close
    return rows