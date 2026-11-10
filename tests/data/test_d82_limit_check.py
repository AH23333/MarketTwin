# tests/data/test_d82_limit_check.py —— D82 涨跌停物理约束 suspect 检查（B054 新形态首跑）。
# 判据：主板段（沪 60x / 深 000/001）相邻 close 涨跌幅超 ±10.5%（含 round 容差）
# ⇒ suspect 待审非拒绝；创业板段位外/容差内/美股不标。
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


def test_d82_chinext_out_of_scope_not_flagged():
    rep = gate_bars([_bar("300750", "2026-01-05", "100"),
                     _bar("300750", "2026-01-06", "70")])     # -30% 创业板段位外（±20% 留后续）
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d82_us_symbol_not_flagged():
    rep = gate_bars([_bar("AAPL", "2026-01-05", "200"),
                     _bar("AAPL", "2026-01-06", "140")])      # 美股无涨跌停
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


def test_d82_deep_drop_real_case_600165():
    # 600165@2025-12-11 真实特殊交易日形态（东财/新浪独立实锤——D82a）：标 suspect 待审
    rep = gate_bars([_bar("600165", "2025-12-09", "4.04"),
                     _bar("600165", "2025-12-11", "2.98")])
    assert ("600165@2025-12-11", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect