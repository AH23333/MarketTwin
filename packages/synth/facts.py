# 风格化事实统计量（docs/05 §3 表；D36）。⛔ 阈值——判据由锚点 bootstrap CI 标定（gate.py），
# 本模块只算读数。数值层用 numpy（D35：数值密集层；I2 只限 kernel）。
import numpy as np


def acf1(x) -> float:
    """lag-1 自相关。"""
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    den = float(np.dot(x, x))
    if den == 0:
        return 0.0
    return float(np.dot(x[:-1], x[1:]) / den)


def hill_tail(r, q: float = 0.95) -> float:
    """Hill 尾指数 γ̂（肥尾度量；F1）。总峰度口径的替代——对上 q 分位之上的平均超额对数。"""
    x = np.abs(np.asarray(r, dtype=float))
    x = x[x > 0]
    if len(x) < 20:
        return float("nan")
    u = float(np.quantile(x, q))
    tail = x[x > u]
    if len(tail) < 5:
        return float("nan")
    return float(np.mean(np.log(tail / u)))


def leverage(r) -> float:
    """杠杆效应 corr(r_t, |r_{t+1}|)（F4）。"""
    r = np.asarray(r, dtype=float)
    if len(r) < 3:
        return float("nan")
    a = r[:-1]
    b = np.abs(r[1:])
    a = a - a.mean()
    b = b - b.mean()
    den = sqrt_safe(float(np.dot(a, a)) * float(np.dot(b, b)))
    if den == 0:
        return 0.0
    return float(np.dot(a, b) / den)


def agg_kurt(r, k: int = 5) -> float:
    """聚合 k 天收益（非重叠和）的总峰度（F5；Normal⇒3）。"""
    r = np.asarray(r, dtype=float)
    n = (len(r) // k) * k
    if n < 2 * k:
        return float("nan")
    agg = r[:n].reshape(-1, k).sum(axis=1)
    z = agg - agg.mean()
    v = float(np.dot(z, z) / len(z))
    if v == 0:
        return 3.0
    m4 = float(np.mean(z ** 4))
    return m4 / (v ** 2)


def volume_price_corr(abs_r, volume) -> float:
    """量价 corr(|r_t|, volume_t)（F6）。"""
    a = np.asarray(abs_r, dtype=float)
    v = np.asarray(volume, dtype=float)
    a = a - a.mean()
    v = v - v.mean()
    den = sqrt_safe(float(np.dot(a, a)) * float(np.dot(v, v)))
    if den == 0:
        return 0.0
    return float(np.dot(a, v) / den)


def cross_section_stats(R) -> tuple[float, float]:
    """横截面（F7）：(平均绝对两两相关, λ1/N)。⛔ 退化成单位阵的检测面。"""
    R = np.asarray(R, dtype=float)
    T, N = R.shape
    if T < 3 or N < 2:
        return float("nan"), float("nan")
    Z = R - R.mean(axis=0)
    C = (Z.T @ Z) / T
    d = np.sqrt(np.diag(C))
    d[d == 0] = 1.0
    C = C / np.outer(d, d)
    off = C[~np.eye(N, dtype=bool)]
    mac = float(np.mean(np.abs(off)))
    lam = np.linalg.eigvalsh(C)
    return mac, float(lam[-1] / N)


def updown_share(r) -> float:
    """上涨日占比（F8 MVP 代理；regime 完整形态随 L2，D36）。"""
    r = np.asarray(r, dtype=float)
    pos = r > 0
    return float(np.mean(pos))


def facts_report(R, V) -> dict:
    """一次算全 8 项（R/V 形状 (T,N)：收益矩阵/成交量矩阵）。"""
    R = np.asarray(R, dtype=float)
    V = np.asarray(V, dtype=float)
    r = R.mean(axis=1)                     # 等权组合日收益（F1–F5/F8 在组合层）
    v = V.mean(axis=1)
    mac, lam1 = cross_section_stats(R)
    return {
        "F1_tail": hill_tail(r),
        "F2_vol_acf": acf1(np.abs(r)),
        "F3_ret_acf": acf1(r),
        "F4_leverage": leverage(r),
        "F5_agg_kurt": agg_kurt(r, 5),
        "F6_volume": volume_price_corr(np.abs(r), v),
        "F7_cross": mac,
        "F7_lam1_ratio": lam1,
        "F8_regime": updown_share(r),
    }


def sqrt_safe(x: float) -> float:
    return x ** 0.5 if x > 0 else 0.0