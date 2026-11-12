# tests/data/test_d125_bjb_actions.py —— D125 北交所送转/分红 actions 补录映射证人
# （B089——pipelines/bjb_actions.py 纯函数面；cninfo 列形 = B089 侦察⑤现读钉：
#   920009「10转增4股派5元」除权日 2026-05-13 / 920375 六期含 2025-06-11 纯转增）。
# ⛔ 联网：纯映射单元（importlib 加载 pipelines/bjb_actions——deep_scan 先例——
#   akshare 惰性导入 ⇒ 模块加载安全）。
import importlib.util
from decimal import Decimal as D
from pathlib import Path

import pytest


def _load_bjb_actions():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "bjb_actions_mod", root / "pipelines" / "bjb_actions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_NAN = float("nan")


def test_d125_cninfo_combined_cash_and_split():
    """同日现金+转增 ⇒ DIVIDEND+SPLIT 两行（PK 含 type 容纳）——
    每股现金 = 每10股/10（税前）；扩张倍数 = 1 + 每10股合计/10（D79/B052 口径）。"""
    m = _load_bjb_actions()
    row = {"实施方案公告日期": "2026-04-30", "分红类型": "年度分红",
           "送股比例": _NAN, "转增比例": 4.0, "派息比例": 5.0,
           "股权登记日": "2026-05-12", "除权日": "2026-05-13",
           "派息日": "2026-05-13", "股份到账日": "2026-05-13",
           "实施方案分红说明": "10转增4股派5元(含税)", "报告时间": "2025年报"}
    acts = m._cninfo_row_to_actions("920009", row)
    assert len(acts) == 2
    dv = next(a for a in acts if a["type"] == "DIVIDEND")
    sp = next(a for a in acts if a["type"] == "SPLIT")
    assert dv["per_share_cash"] == D("0.500000")    # 10派5 → 每股 0.5 税前
    assert sp["split_ratio"] == D("1.400000")       # 10转增4 → 扩张倍数 1.4
    assert all(a["ts"] == "2026-05-13" for a in acts)
    assert all(a["board"] == "LIVE" and a["source_id"] == "akshare" for a in acts)


def test_d125_cninfo_pure_transfer_split_only():
    """纯转增行（派息 NaT）⇒ 仅 SPLIT（920375@2025-06-11「10转增3股」真实形态）。"""
    m = _load_bjb_actions()
    row = {"送股比例": _NAN, "转增比例": 3.0, "派息比例": _NAN,
           "除权日": "2025-06-11", "派息日": None, "实施方案分红说明": "10转增3股"}
    acts = m._cninfo_row_to_actions("920375", row)
    assert len(acts) == 1 and acts[0]["type"] == "SPLIT"
    assert acts[0]["split_ratio"] == D("1.300000")
    assert acts[0]["per_share_cash"] is None


def test_d125_cninfo_bonus_plus_transfer_summed():
    """送股+转增并存 ⇒ 合计入扩张倍数（10送2转增3 ⇒ 1.5）。"""
    m = _load_bjb_actions()
    row = {"送股比例": 2.0, "转增比例": 3.0, "派息比例": _NAN, "除权日": "2026-06-30"}
    sp = m._cninfo_row_to_actions("920833", row)[0]
    assert sp["split_ratio"] == D("1.500000")


def test_d125_cninfo_no_exdate_skipped():
    """除权日 NaT/None ⇒ 空列表（⛔ 半解析行混入库）。"""
    m = _load_bjb_actions()
    for bad in (None, "NaT", "", "nan"):
        assert m._cninfo_row_to_actions("920375", {"转增比例": 3.0, "除权日": bad}) == []


def test_d125_mutation_wrong_ratio_scale():
    """变异臂：扩张倍数若写成每 10 股原始比例（4.0 而非 1.4）⇒ 证人红
    （口径反钉——D79 扩张倍数 vs cninfo 每 10 股比例 ⛔ 混淆）。"""
    m = _load_bjb_actions()
    row = {"送股比例": _NAN, "转增比例": 4.0, "派息比例": _NAN, "除权日": "2026-05-13"}
    sp = m._cninfo_row_to_actions("920009", row)[0]
    with pytest.raises(AssertionError):
        assert sp["split_ratio"] == D("4.000000")   # 错口径 ⇒ 红（正确值 1.4）
