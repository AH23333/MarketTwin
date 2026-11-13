# G029 F4 杠杆红臂兑现（B115——名册 G029 注记「F4 红臂随 L2 参数化 + 更长锚点移交」收官）。
# 246 行生产形状 F4 不可判（B017 校准三轮实测：GJR 非对称 α 杠杆信号 -0.02~-0.05
#   < 同构带半宽 ±0.165（2.58/√246）⇒ IID 批 F4≈0 落带内——数学不可行 ⛔ 硬编码种子赌博）；
# L2 现参数（D53/D59：0.15/0.40/β0.78）组合层 F4=-0.011（garch.py 20 批注记）同不可判。
# 本臂口径 = 专用「杠杆加强锚点 + 1500 行批」（更长批兑现——G029 注记方向）：
#   a_pos=0.02/a_neg=0.60/β=0.55（30× 非对称——夹具为变异臂测试仪器 ⛔ 生产标定）
#   ⇒ 总体 F4≈-0.172/F2≈0.31（60k 行现读）⇒ 同构带 F4 [q0.5, q99.5]=[-0.2225, -0.0623]
#   （hi<0）⇒ IID 逐行重采样（块结构铲除 ⇒ 杠杆摧毁）F4 落带外红——
#   检测功效 ≈ P(z > 0.0623·√1500) ≈ 99%（seed=11 实测 margin 3.2σ）；
#   正件对照批 F4=-0.108 落带内（⛔ 误杀）。
# 生产 246 行口径零变更——生产形状 F4 不可判 = 统计事实诚实注记维持（⛔ 缺陷定性）。
# ⚠ 带构建 ~15-22s（n_boot=200 × 1500 行 × 8 标的）——module 级 fixture 一次构建 ⛔ 重复。
import datetime as dt

import numpy as np
import pytest

from synth.facts import facts_report
from synth.gate import anchor_gate_band, gate_verdict
from synth.generate import generate, rows_to_RV

N_DAYS = 1500                     # 更长批（246 行信号<噪声——本臂核心变量）
N_SYM = 8
A_POS, A_NEG, BETA = 0.02, 0.60, 0.55
OMEGA = (1.0 - (A_POS + A_NEG) / 2.0 - BETA) * 2e-4   # 无条件 var≈2e-4 对齐生产锚点


def _leverage_anchor(seed=43):
    """杠杆加强 GJR 锚点：与 conftest._garch_anchor 同形状，唯 α/β 加强（F4 判别专用）。"""
    rng = np.random.default_rng(seed)
    beta_load = rng.uniform(0.7, 1.3, N_SYM)       # 因子载荷（F7 横截面源——形状不变）
    R = np.zeros((N_DAYS, N_SYM))
    V = np.zeros((N_DAYS, N_SYM))
    sig2 = 2e-4
    f_prev = 0.0
    for t in range(N_DAYS):
        sig2 = OMEGA + (A_NEG if f_prev < 0 else A_POS) * f_prev ** 2 + BETA * sig2
        sig2 = min(sig2, 4e-2)                     # 防爆上限（对齐生产锚点）
        z = rng.standard_t(5) / np.sqrt(5.0 / 3.0)  # 厚尾标准化（F1）
        f = float(np.sqrt(sig2) * z)
        R[t] = beta_load * f + rng.normal(0, 0.015, N_SYM)
        V[t] = 1e6 * (1.0 + 3.0 * abs(f)) * rng.lognormal(0.0, 0.25)   # 量价（F6）
        f_prev = f
    return R, V


def _ts_list():
    base = dt.date(2024, 1, 1)
    return [(base + dt.timedelta(days=i)).isoformat() for i in range(N_DAYS)]


def _rows_from(R, V, ts_list):
    symbols = sorted(f"SYM{j:02d}" for j in range(N_SYM))
    close = 100.0 * np.cumprod(1.0 + R, axis=0)
    rows = []
    for i, t in enumerate(ts_list):
        for j, s in enumerate(symbols):
            rows.append({"ts": t, "symbol_id": s, "close": float(close[i, j]),
                         "volume": float(V[i, j])})
    return rows


@pytest.fixture(scope="module")
def leverage_pack():
    """(rows, ts_list)：锚点行集一次构建，带/变异/对照三用。"""
    R, V = _leverage_anchor(43)
    return _rows_from(R, V, _ts_list()), _ts_list()


@pytest.fixture(scope="module")
def leverage_band(leverage_pack):
    rows, ts_list = leverage_pack
    return anchor_gate_band(rows, t_anchor=ts_list[-1], n_days=N_DAYS,
                            block=30, n_boot=200, seed=0)


def test_mutation_arm_iid_breaks_leverage(leverage_pack, leverage_band):
    # 坏批 = 逐行独立重采样（同 G029 IID 臂形状——块结构铲除 ⇒ 杠杆摧毁）⇒ F4 红
    rows, ts_list = leverage_pack
    pool = [r for r in rows if str(r["ts"]) <= str(ts_list[-1])]
    R, V = rows_to_RV(pool)
    rng = np.random.default_rng(11)
    idx = rng.integers(0, len(R), N_DAYS)
    rep = gate_verdict(facts_report(R[idx], V[idx]), leverage_band)
    assert rep["items"]["F4_leverage"]["passed"] is False, (
        f"⛔ F4 红臂失灵（IID 批落带内）：{rep['items']['F4_leverage']}")
    assert rep["verdict"] == "VOID"


def test_control_leverage_batch_not_red(leverage_pack, leverage_band):
    # 正件对照：同管道合法批（generate——1500 行块重采样）⇒ F4 PASS（⛔ 误杀）
    rows, ts_list = leverage_pack
    ctrl = generate(rows, t_anchor=ts_list[-1], n_days=N_DAYS, block=30,
                    seed="f4-ctrl")
    R, V = rows_to_RV(ctrl)
    rep = gate_verdict(facts_report(R, V), leverage_band)
    assert rep["items"]["F4_leverage"]["passed"] is True, (
        f"⛔ F4 误杀：{rep['items']['F4_leverage']}")
