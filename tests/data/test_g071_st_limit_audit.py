# tests/data/test_g071_st_limit_audit.py —— G071 gate/deep_scan ST 段位审计扩展（D161）
# 判据：D155 定案时间线——施行日 2026-07-06 前主板风险警示 ±5% 旧规 ⇒ 审计阈值
# 0.055（0.05 + 0.5pt 同构容差——涨停四舍五入偏差不误伤）；施行日（含）起新规统一
# ±10%（段位阈 0.105——无级差）；创/科 ST 同板位无 ST 分支；北交所无风险警示机制；
# st_days=None ⇒ 无感知面保持段位阈值（现状语义零漂移）；除权豁免序在 ST 阈前（D125）。
# 双实现对拍：gate ingest._ST_* vs deep_scan._ST_*（⛔ import 同错——测试对拍恰是
# 防漂移正确形态——D114/D129 对拍先例）。
# 变异候选：施行日比较翻转（< 改 <=）⇒ 施行日当天红；容差丢失（0.055 改 0.05）
# ⇒ ST 涨停四舍五入日红；ST 分支误挂创/科板 ⇒ 段位阈日误标红。
from decimal import Decimal as D

from data import RawBar, gate_bars


def _bar(sym, ts, c):
    c = D(str(c))
    return RawBar(sym, ts, c, c, c, c, 1000, None, D("1"), False)


def _load_deep_scan():
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "deep_scan_audit", root / "pipelines" / "deep_scan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _scan_row(sym, ts, c):
    return {"symbol_id": sym, "ts": ts, "open": c, "high": c, "low": c,
            "close": c, "volume": 1000}


ST = {("600165", "2025-12-11")}          # 施行日前主板 ST 正行日（E104 形态）


# ---------- gate 面（D161 审计扩展） ----------

def test_g071_gate_st_none_keeps_board_threshold():
    """st_days=None ⇒ 现状语义零漂移：施行日前 ST +6% ⛔ 标（0.105 段位阈下——
    D155 ⑦「零误报面」现状锚——感知面接入后由 st_days 判别）。"""
    rep = gate_bars([_bar("600165", "2025-12-10", "10.00"),
                     _bar("600165", "2025-12-11", "10.60")])
    assert rep.suspect == []


def test_g071_gate_st_pre_unify_over_st_threshold():
    """施行日前主板 ST +6% > 0.055 ⇒ PHYSICAL_LIMIT_EXCEEDED（D161 审计盲区补全
    ——(5.5%, 10.5%] 超限行从漏报面落审计面）。"""
    rep = gate_bars([_bar("600165", "2025-12-10", "10.00"),
                     _bar("600165", "2025-12-11", "10.60")],
                    st_days=ST)
    assert ("600165@2025-12-11", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_g071_gate_st_pre_unify_within_tolerance():
    """ST +5.2% ≤ 0.055 ⇒ ⛔ 标（容差内——涨停价四舍五入偏差不误伤——0.105 同构）。"""
    rep = gate_bars([_bar("600165", "2025-12-10", "10.00"),
                     _bar("600165", "2025-12-11", "10.52")],
                    st_days=ST)
    assert rep.suspect == []


def test_g071_gate_st_unify_day_uses_new_rule():
    """施行日当天（2026-07-06）新规统一 ±10% ⇒ ST +6% ⛔ 标（ts < 施行日严格比较
    ——施行日在新规侧；变异臂：< 改 <= ⇒ 本测试红）。"""
    rep = gate_bars([_bar("600165", "2026-07-03", "10.00"),
                     _bar("600165", "2026-07-06", "10.60")],
                    st_days={("600165", "2026-07-06")})
    assert rep.suspect == []


def test_g071_gate_st_post_unify_new_rule():
    """施行日后主板 ST +8% ⛔ 标（新规统一 10% ⇒ 0.105 段位阈——E013）。"""
    rep = gate_bars([_bar("600165", "2026-08-10", "10.00"),
                     _bar("600165", "2026-08-11", "10.80")],
                    st_days={("600165", "2026-08-11")})
    assert rep.suspect == []


def test_g071_gate_non_st_same_move_not_flagged():
    """判别面：同涨幅非 ST ⛔ 标（st_days 集合精确命中——ST 审计不外溢普通股）。"""
    rep = gate_bars([_bar("600519", "2025-12-10", "10.00"),
                     _bar("600519", "2025-12-11", "10.60")],
                    st_days=ST)
    assert rep.suspect == []


def test_g071_gate_chinext_st_no_st_branch():
    """创/科 ST 同板位 ±20%（0.205 段位阈）——ST 旧规分支误挂创板 ⇒ 本测试红。"""
    rep = gate_bars([_bar("300750", "2025-12-10", "10.00"),
                     _bar("300750", "2025-12-11", "10.60")],
                    st_days={("300750", "2025-12-11")})
    assert rep.suspect == []


def test_g071_gate_st_downside_symmetric():
    """下行对称：ST −6% ⇒ 标（abs——跌停面同构）。"""
    rep = gate_bars([_bar("600165", "2025-12-10", "10.00"),
                     _bar("600165", "2025-12-11", "9.40")],
                    st_days=ST)
    assert ("600165@2025-12-11", "PHYSICAL_LIMIT_EXCEEDED") in rep.suspect


def test_g071_gate_action_day_exemption_precedence():
    """D125 除权豁免序在 ST 阈前：ST 日 ∧ 除权日 ⇒ 豁免（豁免先判——⛔ 整段豁免）。"""
    rep = gate_bars([_bar("600165", "2025-12-10", "10.00"),
                     _bar("600165", "2025-12-11", "13.00")],
                    actions_dates={("600165", "2025-12-11")}, st_days=ST)
    assert all(x[1] != "PHYSICAL_LIMIT_EXCEEDED" for x in rep.suspect)


# ---------- deep_scan 面（D161 深检扩展 + pl_st 计数） ----------

def test_g071_scan_st_pre_unify_pl_counted():
    """深检面：施行日前主板 ST +6% ⇒ physical_limit/pl_off_action/pl_st 三计
    （pl_st 单列——审计可见性）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("600165", "2025-12-10", "10.00"),
                          _scan_row("600165", "2025-12-11", "10.60")],
                         set(), is_us=False, st_days=ST)
    assert st["physical_limit"] == 1
    assert st["pl_off_action"] == 1
    assert st["pl_st"] == 1


def test_g071_scan_st_none_keeps_board_threshold():
    """st_days=None ⇒ 现状语义零漂移（深检面同构）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("600165", "2025-12-10", "10.00"),
                          _scan_row("600165", "2025-12-11", "10.60")],
                         set(), is_us=False)
    assert st["physical_limit"] == 0 and st["pl_st"] == 0


def test_g071_scan_st_unify_day_new_rule():
    """施行日当天新规 ⇒ ⛔ 计（严格比较——gate 同刀）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("600165", "2026-07-03", "10.00"),
                          _scan_row("600165", "2026-07-06", "10.60")],
                         set(), is_us=False, st_days={("600165", "2026-07-06")})
    assert st["physical_limit"] == 0 and st["pl_st"] == 0


def test_g071_scan_chinext_st_no_st_branch():
    """创板 ST 无 ST 分支（深检面同构——0.205 段位阈）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("300750", "2025-12-10", "10.00"),
                          _scan_row("300750", "2025-12-11", "10.60")],
                         set(), is_us=False, st_days={("300750", "2025-12-11")})
    assert st["physical_limit"] == 0 and st["pl_st"] == 0


def test_g071_scan_st_on_action_exemption():
    """除权日 ST 超限 ⇒ pl_on_action 计（D125 语义在深检面同构——豁免序在 ST 阈前）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("600165", "2025-12-10", "10.00"),
                          _scan_row("600165", "2025-12-11", "13.00")],
                         {("600165", "2025-12-11")}, is_us=False, st_days=ST)
    assert st["physical_limit"] == 1
    assert st["pl_on_action"] == 1
    assert st["pl_st"] == 1


def test_g071_scan_bjb_st_no_face():
    """北交所无风险警示机制：8/4/92 段 ⛔ ST 分支误挂（0.305 段位阈照用）。"""
    mod = _load_deep_scan()
    st = mod.scan_symbol([_scan_row("920001", "2025-12-10", "10.00"),
                          _scan_row("920001", "2025-12-11", "10.60")],
                         set(), is_us=False, st_days={("920001", "2025-12-11")})
    assert st["physical_limit"] == 0 and st["pl_st"] == 0


# ---------- 双实现对拍（D161——防漂移证人 ⛔ import 同错） ----------

def test_g071_st_constants_mirror_gate():
    """gate 与 deep_scan ST 三常量同口径对拍（_ST_MAIN_LIMIT_OLD/_ST_MAIN_THRESHOLD/
    _ST_UNIFY_DATE——段位表对拍由 test_d114_dlimits_mirror_gate 覆盖）。"""
    from data import ingest
    mod = _load_deep_scan()
    assert (ingest._ST_MAIN_LIMIT_OLD, ingest._ST_MAIN_THRESHOLD,
            ingest._ST_UNIFY_DATE) == (
        mod._ST_MAIN_LIMIT_OLD, mod._ST_MAIN_THRESHOLD, mod._ST_UNIFY_DATE)
    assert ingest._ST_MAIN_THRESHOLD == ingest._ST_MAIN_LIMIT_OLD + 0.005
