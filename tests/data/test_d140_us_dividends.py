# tests/data/test_d140_us_dividends.py —— D140 US DIVIDEND 补录执行刀证人
# （B104——pipelines/us_dividends.py 纯函数面；实盘形态 = B103 16 次对拍现读钉：
#   BKNG 2026-06-05 derived 0.4179 vs SEC 0.42（-0.50%）/ HON 2026-08-14 0.7022 vs
#   0.70（+0.31% 精确）/ BKNG 2026-03-06 拆前等效 0.42×25 = 10.5 vs 10.2784（-2.11%）/
#   HON 2026-05-15 1.1911 vs 2.38（-49.95% 申报 ×2 异常——超带拒录面））。
# D141（B105）：季频链护栏行级放宽——_cadence_ok 整标的布尔闸 →
#   _chain_released_dates 链成员集（链窗 [84, 98]d = 真季 89-92d ± 3d 推导噪声 +
#   ⛔ 同星期几——季度 89-92d mod 7 ≠ 0 星期几漂移 ±3-4d 实证：IBM 94/92d、
#   TXN 89/95/87d、XOM 94d、BKNG 91/98d 全链 vs AVGO 72d 假对/185d 断链 ⛔ 链）。
# ⛔ 联网：纯推导单元（importlib 加载 pipelines/us_dividends——B089 先例——
#   akshare 惰性导入 ⇒ 模块加载安全）。
import datetime as dt
import importlib.util
from decimal import Decimal as D
from pathlib import Path

import pytest


def _load_us_dividends():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "us_dividends_mod", root / "pipelines" / "us_dividends.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _series(days_n, raw_val, f_prev, f_cur, step_at):
    """构造 raw 平价 + 因子阶跃序列：days_n 交易日，raw 恒 raw_val，
    因子 step_at 前 = f_prev、后 = f_cur（qfq = raw/F）。"""
    days = [(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}") for i in range(days_n)]
    raw = [raw_val] * days_n
    qfq = [raw_val / (f_prev if i < step_at else f_cur) for i in range(days_n)]
    return days, raw, qfq


# ---- 阶段 1 证人：_find_candidates（ex-date 推导 + 阶跃驻留检验）----


def test_d140_find_candidates_real_step():
    """真除息阶跃形态（HON 2026-08-14 实盘骨架——实盘 3001ppm → derived 0.7022 vs
    SEC 0.70 精确；本件合成 3009ppm 同量级）：因子 1.0→0.997 驻留 ⇒ 检出 ex-date
    + derived = dev × raw_prev（B103 算术反钉）。"""
    m = _load_us_dividends()
    days, raw, qfq = _series(30, 233.99, 1.0, 0.997, 15)
    det = m._find_candidates(days, raw, qfq)
    assert len(det) == 1
    ts, ppm, derived = det[0]
    assert ts == days[15]
    assert ppm == 3009
    assert abs(derived - D("0.7041")) < D("0.0005")   # 0.0030090... × 233.99


def test_d140_find_candidates_flat_none():
    """因子恒定 ⇒ 空检出（零除息面）。"""
    m = _load_us_dividends()
    days, raw, qfq = _series(20, 100.0, 1.0, 1.0, 10)
    assert m._find_candidates(days, raw, qfq) == []


def test_d140_find_candidates_below_floor_excluded():
    """dev 400ppm < 500ppm 下限（B101 信号下限 5e-4）⇒ 不检出。"""
    m = _load_us_dividends()
    days, raw, qfq = _series(20, 100.0, 1.0, 1.0004, 10)   # 因子上跳 400ppm（负 dev）
    assert m._find_candidates(days, raw, qfq) == []
    days, raw, qfq = _series(20, 100.0, 1.0004, 1.0, 10)   # 下跳 400ppm < 下限
    assert m._find_candidates(days, raw, qfq) == []


def test_d140_find_candidates_over_cap_excluded():
    """dev 6%（> 5% 上限——拆股/灾变/源端断层带，B101 分桶）⇒ 不检出
    （BKNG 2026-04-06 拆股日 24006% 同带排除口径）。"""
    m = _load_us_dividends()
    days, raw, qfq = _series(20, 100.0, 1.06, 1.0, 10)
    assert m._find_candidates(days, raw, qfq) == []


def test_d140_find_candidates_wander_rejected():
    """阶跃驻留检验：单日因子下跳后回归（游走/断层余波形态——均值回归）
    ⇒ post 均值偏离 > 50% 阶跃 ⇒ 不检出（PFE 式噪声面防线）。"""
    m = _load_us_dividends()
    days_n = 22
    days = [(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}") for i in range(days_n)]
    raw = [100.0] * days_n
    f = [1.0] * days_n
    f[11] = 0.995          # 单日下跳 5000ppm
    # f[12] 起回归 1.0 ⇒ post 均值 ≈ 1.0 偏离 0.995 达 5000ppm > 50%×5000ppm
    qfq = [raw[i] / f[i] for i in range(days_n)]
    assert m._find_candidates(days, raw, qfq) == []


def test_d140_find_candidates_zero_guard():
    """零价防护：任一侧 0 ⇒ 该对跳过（⛔ 除零）。"""
    m = _load_us_dividends()
    det = m._find_candidates(["2026-01-02", "2026-01-03"], [0.0, 100.0], [0.0, 100.0])
    assert det == []


# ---- 阶段 2 证人：_eligible_facts / _split_scale / _best_sec_match（SEC 对拍面）----


def _fact(start, end, val, filed="2026-05-01", form="10-Q"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form}


def test_d140_eligible_facts_window():
    """覆盖窗：ex ∈ [start-45d, end+45d]；期外排除（期长/承载面过滤移
    _select_rate_facts——B104 返工后 _eligible_facts 纯窗面）。"""
    m = _load_us_dividends()
    facts = [
        _fact("2026-01-01", "2026-03-31", "0.42"),                      # 窗内 ✓
        _fact("2025-01-01", "2025-12-31", "1.68"),                      # 期外 ✗
        _fact("2026-07-01", "2026-09-30", "0.42", filed="2026-10-01"),  # 期外 ✗
    ]
    got = m._eligible_facts(facts, "2026-03-06")
    assert len(got) == 1 and got[0]["start"] == "2026-01-01"


def test_d140_eligible_facts_margin_edge():
    """±45d 余量边界：ex = end + 45d 恰命中；ex = end + 46d 不命中。"""
    m = _load_us_dividends()
    facts = [_fact("2025-10-01", "2025-12-31", "1.13", filed="2026-02-17", form="10-K")]
    assert len(m._eligible_facts(facts, "2026-02-14")) == 1   # end+45d
    assert len(m._eligible_facts(facts, "2026-02-15")) == 0   # end+46d


# ---- 阶段 2b 证人：_select_rate_facts（facts 承载面选择——B104 返工修正）----


def test_d140_select_rate_facts_same_period_earliest_filed():
    """规则①：同期重述去重——BKNG 2025Q1 9.6 原始（filed 2025-04-29）vs 0.38
    拆后重述（filed 2026-04-28）⇒ 取最早 filed 9.6（原始申报 = 市场定价基准面
    ——run 2 误配 0.38×25 = 9.5 反钉）；跨 concept（CashPaid）同期面 ⛔ 去重。"""
    m = _load_us_dividends()
    facts = [
        _fact("2025-01-01", "2025-03-31", "9.6", filed="2025-04-29"),
        _fact("2025-01-01", "2025-03-31", "0.38", filed="2026-04-28"),
        {"start": "2025-01-01", "end": "2025-03-31", "val": "0.9",
         "filed": "2026-04-28", "form": "10-Q", "concept": "CashPaid"},
    ]
    got = m._select_rate_facts(facts)
    assert len(got) == 2
    assert sorted(D(f["val"]) for f in got) == [D("0.9"), D("9.6")]


def test_d140_select_rate_facts_bkng_ytd_rate_carrier():
    """规则③ + 对拍集成：BKNG 季率 YTD 期标注惯例——Q1 89d 锚 + H1/9M/FY 同值
    8.75 承载面入选 ⇒ ex 2024-12-06（Q4 除息）经 FY/9M fact 窗内命中 V_eff 8.75
    +3.40% 带内（run 2 期长直滤误杀 8.75 承载面 ⇒ 0.38×25 = 9.5 误配反钉）。"""
    m = _load_us_dividends()
    facts = [
        _fact("2024-01-01", "2024-03-31", "8.75", filed="2024-04-30"),
        _fact("2024-01-01", "2024-06-30", "8.75", filed="2024-07-30"),
        _fact("2024-01-01", "2024-09-30", "8.75", filed="2024-10-29"),
        _fact("2024-01-01", "2024-12-31", "8.75", filed="2025-02-20", form="10-K"),
        _fact("2025-01-01", "2025-03-31", "9.6", filed="2025-04-29"),
        _fact("2025-01-01", "2025-03-31", "0.38", filed="2026-04-28"),
    ]
    best = m._best_sec_match(D("9.0477"), facts, [], "2024-12-06")
    assert best is not None
    v_eff, diff = best
    assert v_eff == D("8.75")
    assert abs(diff - D("0.0340")) < D("0.0001")


def test_d140_select_rate_facts_hon_cumulative_excluded():
    """规则③负向：HON 累计式 YTD 递增族（1.13→2.26→3.39）⇒ H1/9M 值 ≠ 组内
    最短（Q1 89d）锚值 ⇒ 排除（⛔ 累计值冒充季率——run 2 期长直滤同款效果）。"""
    m = _load_us_dividends()
    facts = [
        _fact("2025-01-01", "2025-03-31", "1.13", filed="2025-04-29"),
        _fact("2025-01-01", "2025-06-30", "2.26", filed="2025-07-22"),
        _fact("2025-01-01", "2025-09-30", "3.39", filed="2025-10-28"),
    ]
    got = m._select_rate_facts(facts)
    assert len(got) == 1 and got[0]["end"] == "2025-03-31"


def test_d140_select_rate_facts_ytd_only_group_excluded():
    """规则③负向：YTD-only 组（组内最短 181d > 100d 无季频锚——年/半年频申报者）
    ⇒ 全排除（DIS 式半年/年频面 ⛔ 季频承载）。"""
    m = _load_us_dividends()
    facts = [
        _fact("2025-01-01", "2025-06-30", "1.68", filed="2025-07-30"),
        _fact("2025-01-01", "2025-12-31", "1.68", filed="2026-02-17", form="10-K"),
    ]
    assert m._select_rate_facts(facts) == []


def test_d140_split_scale_bkng_case():
    """拆口换算（B103 手工换算机械化）：BKNG ex 2026-03-06 先于拆 2026-04-06，
    fact filed 2026-05-01（拆后申报口径）⇒ 系数 ×25；ex 2026-06-05（拆后）⇒ ×1；
    filed 2026-03-15（拆前）⇒ ×1。"""
    m = _load_us_dividends()
    splits = [("2026-04-06", D("25"))]
    assert m._split_scale(splits, "2026-03-06", "2026-05-01") == D("25")
    assert m._split_scale(splits, "2026-06-05", "2026-08-01") == D("1")
    assert m._split_scale(splits, "2026-03-06", "2026-03-15") == D("1")


def test_d140_best_sec_match_bkng_2026_03_06():
    """BKNG 2026-03-06 实盘对拍钉：derived 10.2784（拆前口径）vs SEC Q1 0.42
    （拆后申报）× 25 = 10.5 ⇒ -2.11% 带内命中（B103 行 7 反钉）。"""
    m = _load_us_dividends()
    facts = [_fact("2026-01-01", "2026-03-31", "0.42", filed="2026-05-01")]
    splits = [("2026-04-06", D("25"))]
    best = m._best_sec_match(D("10.2784"), facts, splits, "2026-03-06")
    assert best is not None
    v_eff, diff = best
    assert v_eff == D("10.500")
    assert abs(diff - D("-0.0211")) < D("0.0001")


def test_d140_best_sec_match_hon_2026_08_14():
    """HON 2026-08-14 实盘对拍钉：derived 0.7022 vs SEC Q3 0.70 ⇒ +0.31% 精确
    （B103 行 16 反钉）。"""
    m = _load_us_dividends()
    facts = [_fact("2026-07-01", "2026-09-30", "0.70", filed="2026-10-22")]
    best = m._best_sec_match(D("0.7022"), facts, [], "2026-08-14")
    assert best is not None
    v_eff, diff = best
    assert v_eff == D("0.70")
    assert abs(diff - D("0.0031")) < D("0.0001")


def test_d140_best_sec_match_out_of_band_none():
    """超带拒录（D139 护栏）：HON 2026-05-15 derived 1.1911 vs SEC 2.38（申报 ×2
    异常）⇒ -49.95% 超带 ⇒ None（⛔ 入库——B043 假数据 > 缺数据教训）。"""
    m = _load_us_dividends()
    facts = [_fact("2026-04-01", "2026-06-30", "2.38", filed="2026-07-23")]
    assert m._best_sec_match(D("1.1911"), facts, [], "2026-05-15") is None


def test_d140_best_sec_match_min_diff_picks_quarterly():
    """多 fact 取最小差：YTD 年频 fact 被期长排除，季频 fact 命中
    （HON 2025-08-15 derived 1.1303 vs Q3 1.13 ⇒ +0.02%）。"""
    m = _load_us_dividends()
    facts = [
        _fact("2025-01-01", "2025-12-31", "4.52", filed="2026-02-17", form="10-K"),
        _fact("2025-07-01", "2025-09-30", "1.13", filed="2025-10-23"),
    ]
    best = m._best_sec_match(D("1.1303"), facts, [], "2025-08-15")
    assert best is not None and best[0] == D("1.13")


def test_d140_best_sec_match_band_edge():
    """带边界：|diff| 恰 5% 命中、5.01% 拒（HON 2025-02-28 +5.21% 超带同款口径）。"""
    m = _load_us_dividends()
    facts = [_fact("2025-01-01", "2025-03-31", "1.13", filed="2025-04-29")]
    assert m._best_sec_match(D("1.1865"), facts, [], "2025-02-28") is not None   # +5.0%
    assert m._best_sec_match(D("1.1877"), facts, [], "2025-02-28") is None       # +5.1%


# ---- 阶段 3 证人：_chain_released_dates（季频链护栏——D141 行级链成员放行）----


def test_d141_txn_two_chains_all_released():
    """TXN 实盘（B104 held 现读）：2025-01-31→04-30（89d）+ 2026-01-30→05-05
    （95d）→07-31（87d）双链 5 日全放；星期几漂移（周五→周三/周二→周五——
    季度 89-92d mod 7 ≠ 0）D141 拆除同星期几硬闸。"""
    m = _load_us_dividends()
    released = m._chain_released_dates(
        ["2025-01-31", "2025-04-30", "2026-01-30", "2026-05-05", "2026-07-31"])
    assert released == {dt.date(2025, 1, 31), dt.date(2025, 4, 30),
                        dt.date(2026, 1, 30), dt.date(2026, 5, 5),
                        dt.date(2026, 7, 31)}


def test_d141_ibm_isolated_artifact_rows_excluded():
    """IBM 实盘：2026 三连链（05-08→08-10 = 94d→11-10 = 92d）全放；
    2025-01-30（财报日巨阳 raw +12.964% artifact——HON/D138 家族）/02-10（11d
    假对）/2024-11-12（79d 出窗）孤立行 ⛔ 放。"""
    m = _load_us_dividends()
    released = m._chain_released_dates(
        ["2024-11-12", "2025-01-30", "2025-02-10", "2026-05-08",
         "2026-08-10", "2026-11-10"])
    assert released == {dt.date(2026, 5, 8), dt.date(2026, 8, 10),
                        dt.date(2026, 11, 10)}


def test_d141_avgo_fake_pair_broken_chain_excluded():
    """AVGO 实盘：72d 假对（2025-04-09 关税暂停日巨阳 raw +18.663% artifact →
    06-20）/185d 断链（06-20→12-22）/182d（12-22→2026-06-22）全 ⛔ 链 ⇒ 空
    （72d < 84d 下界排除假对——[60,120] 旧闸内假对 D141 收紧实证）。"""
    m = _load_us_dividends()
    assert m._chain_released_dates(
        ["2025-04-09", "2025-06-20", "2025-12-22", "2026-06-22"]) == set()


def test_d141_xom_quarterly_pair_released():
    """XOM 实盘：2026-05-15→08-17 = 94d 真季对双放（2025-08-15 273d 断链
    孤立 ⛔ 放）。"""
    m = _load_us_dividends()
    released = m._chain_released_dates(
        ["2025-08-15", "2026-05-15", "2026-08-17"])
    assert released == {dt.date(2026, 5, 15), dt.date(2026, 8, 17)}


def test_d141_chain_window_boundaries():
    """链窗 [84, 98]d 边界：84d（01-01→03-26）/98d（01-01→04-09）链含；
    83d（→03-25）/99d（→04-10）孤立 ⛔。"""
    m = _load_us_dividends()
    assert m._chain_released_dates(["2026-01-01", "2026-03-26"]) == {
        dt.date(2026, 1, 1), dt.date(2026, 3, 26)}
    assert m._chain_released_dates(["2026-01-01", "2026-04-09"]) == {
        dt.date(2026, 1, 1), dt.date(2026, 4, 9)}
    assert m._chain_released_dates(["2026-01-01", "2026-03-25"]) == set()
    assert m._chain_released_dates(["2026-01-01", "2026-04-10"]) == set()


def test_d141_long_chain_consecutive_links():
    """长链连通语义：间距 91/98/89/92d（BKNG 98d 边界 + 真季 89-92d 家族混合）
    相邻连链 ⇒ 5 日全放（链 = 排序后相邻间距逐对判，非全局同距）。"""
    m = _load_us_dividends()
    base = dt.date(2025, 6, 6)
    dates = [base]
    for gap in (91, 98, 89, 92):
        dates.append(dates[-1] + dt.timedelta(days=gap))
    released = m._chain_released_dates([d.isoformat() for d in dates])
    assert released == set(dates)


def test_d141_partial_chain_tail_held():
    """部分链语义（HON 实盘）：2025-05-16→08-15→11-14（91/91d）链放；
    2026-02-27（105d 出窗——Q4 财报季漂移）链尾孤立 ⛔ 不回拖入链。"""
    m = _load_us_dividends()
    released = m._chain_released_dates(
        ["2025-05-16", "2025-08-15", "2025-11-14", "2026-02-27"])
    assert released == {dt.date(2025, 5, 16), dt.date(2025, 8, 15),
                        dt.date(2025, 11, 14)}


def test_d141_weekday_drift_chain_released():
    """星期几漂移链放（D141 核心拆除面）：IBM 2026-05-08（周五）→08-10
    （周一）94d——同星期几硬闸下拒（结构性缺陷）、链语义下放。"""
    m = _load_us_dividends()
    assert m._chain_released_dates(["2026-05-08", "2026-08-10"]) == {
        dt.date(2026, 5, 8), dt.date(2026, 8, 10)}


def test_d141_single_date_not_released():
    """单日期（链 ≥2 成员门槛）⇒ 空（单发 ⛔ 放行——假阳性终闸）。"""
    m = _load_us_dividends()
    assert m._chain_released_dates(["2026-06-05"]) == set()


def test_d141_semiannual_gap_not_released():
    """半年度/年度断链出窗：182d（半年付 DIS 式 v1 范围外）/175d（CRM 实盘
    断链）⇒ 空。"""
    m = _load_us_dividends()
    assert m._chain_released_dates(["2025-12-05", "2026-06-05"]) == set()
    assert m._chain_released_dates(["2025-12-18", "2026-06-11"]) == set()


# ---- 变异臂（护栏缺失 ⇒ 红）----


def test_d140_mutation_band_unguarded_would_upsert():
    """变异臂：若 ±5% 带缺失（HON ×2 申报异常 2.38 被误配 1.1911）⇒ 证人红
    （申报面异常直接入库 ⛔——D139 超带拒录护栏反钉）。"""
    m = _load_us_dividends()
    facts = [_fact("2026-04-01", "2026-06-30", "2.38", filed="2026-07-23")]
    with pytest.raises(AssertionError):
        assert m._best_sec_match(D("1.1911"), facts, [], "2026-05-15") == (
            D("2.38"), D("0"))   # 带缺失 ⇒ 红（正确值 None）


def test_d141_mutation_chain_unguarded_would_upsert():
    """变异臂：若季频链护栏缺失（孤立单发放行入库）⇒ 证人红
    （孤立过带行 = 噪声巧合面直接入库 ⛔——假阳性终闸反钉）。"""
    m = _load_us_dividends()
    with pytest.raises(AssertionError):
        assert m._chain_released_dates(["2026-06-05"]) == {
            dt.date(2026, 6, 5)}   # 护栏缺失 ⇒ 红（正确值 set()）
