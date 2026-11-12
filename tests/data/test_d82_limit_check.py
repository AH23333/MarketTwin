# tests/data/test_d82_limit_check.py —— D82 主板 + D84 创业板/科创板扩展 涨跌停物理约束
# suspect 检查（B054/B056 形态）。判据：主板（沪 60x / 深 000/001）相邻 close 超限 ±10.5% +
# 创业板（300/301/302）/科创板（688/689）超限 ±20.5%（含 round 容差）⇒ suspect 待审非拒绝；
# 段位外（美股/北交所）/容差内不标。
# ⛔ 联网：纯 gate_bars 单元（直接构造 RawBar）。
from decimal import Decimal as D

from data import RawBar, gate_bars


def _bar(sym, ts, c):
    c = D(str(c))
    return RawBar(sym, ts, c, c, c, c, 1000, None, D("1"), False)


def test_d82_main_board_over_limit_marks_suspect():
    rep = gate_bars([_bar("600519", "2026-01-05", "3.98"),
                     _bar("600519", "2026-01-06", "2.98")])
    assert ("600519@2026-01-06", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect
    assert len([x for x in rep.suspect if x[1] == "PHYSICAL_LIMIT_EXCEEDED"]) == 1


def test_d82_within_limit_and_tolerance_not_flagged():
    rep = gate_bars([_bar("600519", "2026-01-05", "3.98"),
                     _bar("600519", "2026-01-06", "4.38")])   # +10.05% 涨停（容差内）
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d84_chinext_over_limit_marks_suspect():
    # D84：创业板 300/301/302 段位扩展——-30% 超 ±20.5% ⇒ 标（B054 版「段位外不标」随动翻转）
    rep = gate_bars([_bar("300750", "2026-01-05", "100"),
                     _bar("300750", "2026-01-06", "70")])     # -30%
    assert ("300750@2026-01-06", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_d84_chinext_within_tolerance_not_flagged():
    rep = gate_bars([_bar("300750", "2026-01-05", "100"),
                     _bar("300750", "2026-01-06", "120.05")])  # +20.05% 涨停（容差内）
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d84_star_over_limit_marks_suspect():
    rep = gate_bars([_bar("688001", "2026-01-05", "200"),
                     _bar("688001", "2026-01-06", "150")])    # -25% 科创板段位
    assert ("688001@2026-01-06", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_d82_us_symbol_not_flagged():
    rep = gate_bars([_bar("AAPL", "2026-01-05", "200"),
                     _bar("AAPL", "2026-01-06", "140")])      # 美股无涨跌停
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d82_deep_drop_real_case_600165():
    # 600165@2025-12-11 真实特殊交易日形态（东财/新浪独立实锤——D82a）：标 suspect 待审
    rep = gate_bars([_bar("600165", "2025-12-09", "4.04"),
                     _bar("600165", "2025-12-11", "2.98")])
    assert ("600165@2025-12-11", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect

# ---------- D114：北交所 bjb 段位（±30% + 0.5pt 容差——规则一期——数据拉取留二期） ----------


def test_d114_bjb_within_limit_green():
    """北交所 ±30% 段位内 ⇒ 不标 suspect（83x 段——D114 一期规则先行）。"""
    rep = gate_bars([_bar("830001", "2025-12-09", "10.00"),
                     _bar("830001", "2025-12-10", "12.90")])   # +29% ≤ 30.5% 容差内
    assert rep.suspect == []


def test_d114_bjb_over_limit_suspect():
    rep = gate_bars([_bar("920001", "2025-12-09", "10.00"),
                     _bar("920001", "2025-12-10", "13.10")])   # +31% > 30.5% ⇒ suspect
    assert ("920001@2025-12-10", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_d114_bjb_negative_side():
    rep = gate_bars([_bar("430047", "2025-12-09", "10.00"),
                     _bar("430047", "2025-12-10", "6.90")])    # -31% ⇒ suspect（4xx 段）
    assert ("430047@2025-12-10", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_d114_dlimits_mirror_gate():
    """deep_scan._DLIMITS 与 gate._LIMIT_BY_BOARD 同口径对拍（D85 漂移风险注记的防漂移证人——
    ⛔ deep_scan import gate 同错的对偶：测试 import 两者对拍恰是防漂移正确形态）。"""
    import importlib.util
    from pathlib import Path
    from data import ingest
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "deep_scan_audit", root / "pipelines" / "deep_scan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    g = {(p.pattern, t) for p, t in ingest._LIMIT_BY_BOARD}
    d = {(p.pattern, t) for p, t in mod._DLIMITS}
    assert g == d


# ---------- D125：gate 除权感知（B054 假阳面对策——公司行动除权日 ⛔ PHYSICAL_LIMIT 标记） ----------


def test_d125_action_date_exempt_from_physical_limit():
    """除权日命中 actions_dates ⇒ 送转除权缺口（-35%）⛔ 标 suspect
    （B088 北交所实证 14/16 suspect = 送转除权日——920768@2026-05-26 真实形态）。"""
    rows = [_bar("920768", "2026-05-25", "10.00"), _bar("920768", "2026-05-26", "6.50")]
    rep = gate_bars(rows, actions_dates={("920768", "2026-05-26")})
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d125_mutation_no_actions_dates_still_flagged():
    """变异臂：不给 actions_dates ⇒ 同款缺口照标 suspect（感知面 ⛔ 静默吞真实超限——
    无记录的复牌/源错误行仍落审计面）。"""
    rows = [_bar("920768", "2026-05-25", "10.00"), _bar("920768", "2026-05-26", "6.50")]
    rep = gate_bars(rows)
    assert ("920768@2026-05-26", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_d125_non_action_date_not_exempt():
    """非命中日超限 ⇒ 照标（豁免只对 (symbol, ts) 精确命中——⛔ 整段豁免）。"""
    rows = [_bar("920768", "2026-05-25", "10.00"), _bar("920768", "2026-05-26", "6.50")]
    rep = gate_bars(rows, actions_dates={("920768", "2026-05-25")})   # 日期不命中
    assert ("920768@2026-05-26", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect