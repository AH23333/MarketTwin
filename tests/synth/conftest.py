# tests/synth 共享夹具：固定种子 GJR-GARCH 型模拟锚点（D36——统计性质可控 ⇒ 变异臂确定性红）。
# 波动聚集（F2）/杠杆（F4）/厚尾（F1，t 分布因子）/横截面相关（F7，共同因子）/量价（F6）全有。
# ⛔ 真实锚点标定 = 赛季生成 pipeline 层；证人不读 data/（外部状态），只咬闸门/生成器形状。
import numpy as np
import pytest

N_DAYS = 750
N_SYM = 8


def _garch_anchor(seed=42):
    rng = np.random.default_rng(seed)
    beta = rng.uniform(0.7, 1.3, N_SYM)            # 因子载荷（横截面相关源，F7）
    omega, a_pos, a_neg, beta_g = 1e-6, 0.15, 0.40, 0.78   # 非对称 α 加强（F4 杠杆信号 > 246 行抽样噪声）
    sig2 = 2e-4
    R = np.zeros((N_DAYS, N_SYM))
    V = np.zeros((N_DAYS, N_SYM))
    f_prev = 0.0
    for t in range(N_DAYS):
        sig2 = omega + (a_neg if f_prev < 0 else a_pos) * f_prev ** 2 + beta_g * sig2
        sig2 = min(sig2, 4e-2)                     # 防爆上限
        z = rng.standard_t(5) / np.sqrt(5.0 / 3.0)  # 厚尾标准化（F1）
        f = float(np.sqrt(sig2) * z)
        R[t] = beta * f + rng.normal(0, 0.015, N_SYM)
        V[t] = 1e6 * (1.0 + 3.0 * abs(f)) * rng.lognormal(0.0, 0.25)   # 量价正相关（F6）
        f_prev = f
    return R, V


def _ts_list():
    import datetime as dt
    base = dt.date(2024, 1, 1)
    return [(base + dt.timedelta(days=i)).isoformat() for i in range(N_DAYS)]


def _rows_from(R, V, ts_list, symbols):
    close = 100.0 * np.cumprod(1.0 + R, axis=0)
    rows = []
    for i, t in enumerate(ts_list):
        for j, s in enumerate(symbols):
            rows.append({"ts": t, "symbol_id": s, "close": float(close[i, j]),
                         "volume": float(V[i, j])})
    return rows


def rows_to_RV(rows):
    """dict 行 → (收益矩阵 R, 成交量矩阵 V)——产品层实现 re-export（⛔ 测试私有双份漂移）。"""
    from synth.generate import rows_to_RV as _impl
    return _impl(rows)


@pytest.fixture(scope="module")
def anchor_RV():
    return _garch_anchor(42)


@pytest.fixture(scope="module")
def anchor_rows():
    R, V = _garch_anchor(42)
    ts_list = _ts_list()
    symbols = sorted(f"SYM{j:02d}" for j in range(N_SYM))
    return _rows_from(R, V, ts_list, symbols), ts_list