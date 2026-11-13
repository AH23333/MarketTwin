# tests/data/test_d136_us_actions.py —— D136 US 拆股 qfq 因子推导补录映射证人
# （B099——pipelines/us_actions.py 纯函数面；实盘形态 = B099 C1/C3 现读钉：
#   NFLX 因子 10.0→1.0（10:1 精确）/ BKNG 25.1258→1.0048（商 25.0058——qfq 4 位
#   舍入噪声 0.023% ⇒ 整数吸附 25）/ HON 0.5007→1.0031（商 0.4992——qfq 跳变而
#   raw 连续 = 源端口径分歧 ⇒ bars 面自洽护栏拦截 ⛔ 补录）。
# ⛔ 联网：纯推导单元（importlib 加载 pipelines/us_actions——B089 先例——
#   akshare 惰性导入 ⇒ 模块加载安全）。
import importlib.util
from decimal import Decimal as D
from pathlib import Path

import pytest


def _load_us_actions():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "us_actions_mod", root / "pipelines" / "us_actions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_d136_detect_nflx_exact_10_on_bars():
    """NFLX 2025-11-17 实盘形态：因子 10.0→1.0 ⇒ 10:1 精确检出；raw 阶跃
    1112.17→110.29 与 1/10 自洽（偏差 0.8% ≤ 25% 容差）⇒ on_bars=True。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2025-11-14", "2025-11-17", "2025-11-18"],
        [1112.17, 110.29, 109.00],
        [111.217, 110.29, 109.00])
    assert det == [("2025-11-17", D("10"), True)]


def test_d136_detect_bkng_snap_25_on_bars():
    """BKNG 2026-04-06 实盘形态：因子 25.1258→1.0048（商 25.0058——qfq 4 位舍入
    噪声 0.023% ≤ 0.5% 容差）⇒ 整数吸附 25；raw 阶跃 4194.31→176.19 与 1/25
    自洽（偏差 4.9% ≤ 25%）⇒ on_bars=True。"""
    m = _load_us_actions()
    qfq_prev = 4194.3101 / 25.1258   # sina qfq 4 位舍入实盘值还原
    qfq_cur = 176.19 / 1.0048
    det = m._detect_split_days(
        ["2026-04-03", "2026-04-06"], [4194.3101, 176.19], [qfq_prev, qfq_cur])
    assert det == [("2026-04-06", D("25"), True)]


def test_d136_hon_false_positive_blocked_on_bars():
    """HON 2026-06-29 C3 实盘形态（50 全扫第三案）：qfq 阶跃 ÷2（463.72→227.10）
    而 raw 面连续（232.21→227.80，全历史零 >10% 跳变）——源端 qfq/raw 口径分歧
    ⇒ bars 面自洽 False ⇒ ⛔ 补录（护栏拦截面——假腰斩持仓防线）。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-06-26", "2026-06-29"], [232.21, 227.80], [463.72, 227.10])
    assert det == [("2026-06-29", D("0.499216"), False)]


def test_d136_no_jump_flat():
    """因子恒定 ⇒ 空检出。"""
    m = _load_us_actions()
    assert m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [100.0, 101.0], [50.0, 50.5]) == []


def test_d136_below_threshold_undetected():
    """10% 因子商偏离（< 15% 阈值）⇒ 不检出（阈值下限注记面的口径反钉）。"""
    m = _load_us_actions()
    assert m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [100.0, 90.0], [100.0, 100.0]) == []


def test_d136_noninteger_split_kept():
    """1.5:1 类真实非整数拆股：距整数 33% 超容差 ⇒ ⛔ 误吸，保留 1.5；
    raw 阶跃 150→100 与 1/1.5 自洽 ⇒ on_bars=True。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [150.0, 100.0], [100.0, 100.0])
    assert det == [("2026-01-03", D("1.5"), True)]


def test_d136_zero_price_guard():
    """零价防护：任一侧 0 ⇒ 该对跳过（⛔ 除零）。"""
    m = _load_us_actions()
    assert m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [0.0, 100.0], [0.0, 100.0]) == []


def test_d136_snap_unit():
    """_snap_ratio 单元：噪声吸附整数 / 已整数不变 / 非整数保留。"""
    m = _load_us_actions()
    assert m._snap_ratio(D("25.005800")) == D("25")
    assert m._snap_ratio(D("10.000000")) == D("10")
    assert m._snap_ratio(D("1.050000")) == D("1.05")   # 距 1 达 4.8% 超容差 ⇒ 保留


def test_d136_mutation_noisy_ratio_unsnapped():
    """变异臂：若吸附缺失（25.0058 原样保留）⇒ 证人红（噪声假精度入
    split_ratio ⛔——库内扩张倍数应为董事会宣告整数比）。"""
    m = _load_us_actions()
    with pytest.raises(AssertionError):
        assert m._snap_ratio(D("25.005800")) == D("25.005800")   # 缺吸附 ⇒ 红（正确值 25）


def test_d136_mutation_hon_unguarded_would_upsert():
    """变异臂：若护栏缺失（HON 案 on_bars 误判 True）⇒ 证人红（连续 bars 面
    假 SPLIT 行 = kernel 对连续面假腰斩持仓——C3 实证拦截面反钉）。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-06-26", "2026-06-29"], [232.21, 227.80], [463.72, 227.10])
    with pytest.raises(AssertionError):
        assert det == [("2026-06-29", D("0.499216"), True)]   # 护栏缺失 ⇒ 红（正确值 False）


# ---- D138（B102）：护栏双条件盲区闭合证人（B101 PFE 13.3% qfq 断层贴阈注记转正刀）----


def test_d138_pfe_form_gap16_flat_raw_blocked():
    """B102 核心盲区闭合：qfq 断层 16%（恰过 15% 检测阈）+ raw 平（-0.2%）——
    单条件 |raw 阶跃 × 倍数 - 1| = |0.998×1.16-1| = 15.8% ≤ 25% 会放行（B101
    PFE 2026-05-07 13.3% 断层差 1.65ppm 即入此形态）；条件② raw 阶跃 0.2% <
    |1/1.16-1|×50% = 6.9% ⇒ False ⛔ 补录（盲区闭合）。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-05-06", "2026-05-07"], [100.0, 99.8], [86.2069, 99.8])
    assert det == [("2026-05-07", D("1.160000"), False)]


def test_d138_real_split_gap16_stepped_raw_passes():
    """同 16% 断层但 raw 面真有对应阶跃（116→100，-13.8% = 1/1.16）⇒ 双条件
    双过 True——⭐ 护栏不误伤真拆股（断层匹配阶跃放行——与上件对照成对）。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [116.0, 100.0], [100.0, 100.0])
    assert det == [("2026-01-03", D("1.16"), True)]


def test_d138_min_detectable_integer_split_step_floor():
    """检出面下限整数拆股 2:1（15% 阈上最小整数比）：raw 阶跃 -50% = 1/2 精确
    ⇒ 条件② |−0.5| ≥ |0.5|×0.5 = 0.25 过；条件① |0.5×2-1| = 0 过 ⇒ True。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-01-02", "2026-01-03"], [200.0, 100.0], [100.0, 100.0])
    assert det == [("2026-01-03", D("2"), True)]


def test_d138_mutation_pfe_form_unguarded_would_upsert():
    """变异臂：若条件②缺失（PFE 形态 on_bars 误判 True——单条件放行盲区）⇒
    证人红（qfq 断层 raw 平 = 源端口径分歧假 SPLIT 行——B101 B102 盲区反钉）。"""
    m = _load_us_actions()
    det = m._detect_split_days(
        ["2026-05-06", "2026-05-07"], [100.0, 99.8], [86.2069, 99.8])
    with pytest.raises(AssertionError):
        assert det == [("2026-05-07", D("1.160000"), True)]   # 条件②缺失 ⇒ 红（正确值 False）
