# L2 参数化生成器（G028/G029 深化；D50/D51/D52/D53/D59；docs/05 §一 L2 档）。
# **D53 机制升级（B026）**：非对称 α 路径 sim_asym（a_neg=2.5~3×a_pos 匹配锚点强非对称形状）
#   + idio_sd 缩放为 L2 合成世界自由参数（合成世界的个股特异性波动水平为参数选择 ⛔ 编造）。
# **D59 参数提升（B032/D58 根因兑现）**：α 对齐锚点 (0.12, 0.35)→(0.15, 0.40)（D58 裁决：因子层
#   ACF 0.37 vs 锚点 0.478 的真差距 = α 偏弱；20 批实验因子层 0.404→0.467≈锚点 0.478——
#   ⛔ α 超锚点无 F2 增益且 F7 退化 0.97+）+ idio_scale 0.3→0.4（α 提升推高 σ² 稳态贴顶 ⇒
#   var_f 增大 ⇒ F7 被动升高 0.915——scale 0.4 对冲回锚点水平 0.867≈0.847）。
#   新参数 20 批读数：因子层 0.467 / 组合层 0.435 / F7 0.867 / F4 -0.011（锚点 0.478/0.468/0.847/0.011）。
# 历史：D50 闭环校准/D51 F2 逼近撤回/D52 分布对分布+数值稳定性/D53 机制升级/D54 scale=0.3/
#   D57 因子层分解/D58 idio_scale 通道否证（组合层 F2 对 scale 平坦——等权 mean 抵消 idio）
#   ——校准器保留为实验资产。
import hashlib

import numpy as np

from .facts import acf1, facts_report
from .generate import rows_sha

FAMILY = "l2_garch"

# D59 参数（B032 实测裁决——锚点 α 对齐 + F7 对冲 scale；⛔ 网格校准复杂化，实测最优硬编码）
D53_PARAMS = {"a_pos": 0.15, "a_neg": 0.40, "beta": 0.78, "idio_scale": 0.4}


def _seed_rng(seed) -> np.random.Generator:
    if isinstance(seed, str):
        seed = int(hashlib.sha256(seed.encode()).hexdigest()[:16], 16)
    return np.random.default_rng(int(seed))


def sim_asym(a_pos: float, a_neg: float, beta: float, n: int, rng, *,
             sig2_init: float = 2e-4, cap: float = 4e-2, nu: float = 5.0) -> np.ndarray:
    """非对称 α GJR 路径（D53）：a_neg = 强负冲击响应（锚点形状匹配）。
    σ²_t = 1e-6 + a_{dir}·ε²_{t-1} + β·σ²_{t-1}；z 尾部截断 ±4 + NaN/负值防线（B025 修复保持）。"""
    sig2 = sig2_init
    eps = np.zeros(n)
    for t in range(n):
        zt = rng.standard_t(nu) / np.sqrt(nu / 3.0)
        zt = np.clip(zt, -4.0, 4.0)                # t(5) 尾部截断
        eps[t] = np.sqrt(sig2) * zt
        sig2 = 1e-6 + (a_neg if eps[t] < 0 else a_pos) * eps[t] ** 2 + beta * sig2
        sig2 = min(sig2, cap)                      # σ² 上限（对齐锚点 4e-2）
        if np.isnan(sig2) or sig2 <= 0:
            sig2 = sig2_init                       # NaN/负值防线（⛔ 传播）
    return eps


def simulate_gjr(omega: float, alpha: float, gamma: float, beta: float,
                 n: int, rng, *, nu: float = 5.0, cap: float = 4e-2) -> np.ndarray:
    """GJR-GARCH(1,1) 路径（实验资产保留——B025 数值稳定性修复版：cap 参数化 + z 截断 + NaN 防线）。"""
    denom = 1.0 - alpha - gamma / 2.0 - beta
    sig2 = omega / denom if denom > 0 else 1e-4
    if np.isnan(sig2) or sig2 <= 0:
        sig2 = 1e-4
    eps = np.zeros(n)
    for t in range(n):
        zt = np.clip(rng.standard_t(nu) / np.sqrt(nu / 3.0), -4.0, 4.0)
        eps[t] = np.sqrt(sig2) * zt
        sig2 = omega + alpha * eps[t] ** 2 + gamma * max(-eps[t], 0.0) ** 2 + beta * sig2
        sig2 = min(sig2, cap)
        if np.isnan(sig2) or sig2 <= 0:
            sig2 = 1e-4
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


def _simulate_l2_batch(a_pos, a_neg, beta, idio_scale, anchor_R, anchor_V,
                       n_days, rng):
    """D53 非对称 α 机制：因子 GARCH 路径 + β·f + idio（×idio_scale——合成世界自由参数）
    + volume |r| 正相关 ⇒ (Rn, Vn)。"""
    T, N = anchor_R.shape
    r_m = anchor_R.mean(axis=1)
    betas, idio_sd = _estimate_betas_idio(anchor_R, r_m)
    f = sim_asym(a_pos, a_neg, beta, n_days, rng)
    Rn = np.zeros((n_days, N))
    for t in range(n_days):
        for j in range(N):
            Rn[t, j] = betas[j] * f[t] + rng.normal(0.0, idio_sd[j] * idio_scale)
    Vn = (anchor_V.mean(axis=0)[None, :]
          * (1.0 + 3.0 * np.abs(Rn)) * rng.lognormal(0.0, 0.25, size=Rn.shape))
    return Rn, Vn


def calibrate_garch(anchor_R, anchor_V, *, n_days: int = 246, trials: int = 2,
                    seed: int = 0) -> dict:
    """闭环校准（实验资产保留——D50 落地定形；L2 主路径已切换 D53 参数，⛔ 删除）。"""
    anchor_R = np.asarray(anchor_R, dtype=float)
    anchor_V = np.asarray(anchor_V, dtype=float)
    r_m = anchor_R.mean(axis=1)
    target = float(acf1(np.abs(r_m)))
    best, best_err = None, None
    for alpha in (0.08, 0.12, 0.16, 0.20):
        gamma = 1.0 * alpha
        for beta in (0.58, 0.68, 0.78, 0.85):
            if 1.5 * alpha + beta >= 1.0:
                continue
            omega = 2e-4 * (1.0 - 1.5 * alpha - beta)
            rng = np.random.default_rng(seed)
            errs = []
            for _ in range(trials):
                Rn, Vn = _simulate_l2_batch(omega, gamma, alpha + gamma, 1.0,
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
                seed="l2-default", idio_scale: float | None = None) -> list:
    """L2 参数化生成（D53 机制升级）：非对称 α 因子层 + idio_sd 缩放。
    idio_scale：合成世界自由参数（D53——None ⇒ D53_PARAMS 默认 0.3）。"""
    anchor_R = np.asarray(anchor_R, dtype=float)
    anchor_V = np.asarray(anchor_V, dtype=float)
    T, N = anchor_R.shape
    if n_days > T:
        raise ValueError(f"n_days={n_days} ⛔ > 锚点行数 {T}（L2 参数从全锚点估计）")
    scale = float(idio_scale) if idio_scale is not None else D53_PARAMS["idio_scale"]
    rng = _seed_rng(seed)
    Rn, Vn = _simulate_l2_batch(D53_PARAMS["a_pos"], D53_PARAMS["a_neg"],
                                D53_PARAMS["beta"], scale,
                                anchor_R, anchor_V, n_days, rng)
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