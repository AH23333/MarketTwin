# tests/data/test_d126_cn_actions.py —— D126 CN_A actions 覆盖审计 + 补录证人
# （B090——pipelines/cn_actions.py：符号域 scope / 去重 / 排除锚 / 映射复用纯面）。
# ⛔ 联网：纯单元（importlib 加载 pipelines/cn_actions——B089 同款先例——
#   akshare 惰性导入 ⇒ 模块加载安全）。
import datetime as dt
import importlib.util
from decimal import Decimal as D
from pathlib import Path


def _load_cn_actions():
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "cn_actions_mod", root / "pipelines" / "cn_actions.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bar(board, sym):
    return dict(board=board, season_id="S1" if board != "LIVE" else None,
                symbol_id=sym, ts=dt.date(2026, 1, 6),
                open=D("10"), high=D("11"), low=D("9"), close=D("10.5"),
                volume=1000, amount=D("10200"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="fake", as_of=None,
                ingested_at=dt.datetime(2026, 1, 6, tzinfo=dt.timezone.utc),
                freshness="DELAYED")


def test_d126_cn_syms_scope(tmp_path):
    """补录面 = 库内 LIVE 北美前缀/北交所段位全剔——554 只口径（B086 库内面纪律）。"""
    from store import Store
    m = _load_cn_actions()
    st = Store(tmp_path / "t.duckdb")
    st.upsert_bars([_bar("LIVE", "000001"), _bar("LIVE", "600000"),
                    _bar("LIVE", "830799"),           # 北交所段位 ⇒ 剔
                    _bar("LIVE", "US.AAPL"),          # 北美前缀 ⇒ 剔
                    _bar("SYNTH", "600519")])         # 非 LIVE ⇒ 剔
    assert m._cn_syms_in_lib(st) == ["000001", "600000"]
    st.close()


def test_d126_dedupe_backfills_only_missing_leg():
    """同日现金+送转：现金腿已存 ⇒ 只补 SPLIT 腿（B051 现金腿保真——
    (symbol_id, ts, type) 任意 source 去重——B050 六符号缺腿形态）。"""
    m = _load_cn_actions()
    existing = {("000403", "2025-06-04", "DIVIDEND")}
    acts = [dict(board="LIVE", symbol_id="000403", ts="2025-06-04", type="DIVIDEND",
                 per_share_cash=D("0.350000"), split_ratio=None, source_id="akshare"),
            dict(board="LIVE", symbol_id="000403", ts="2025-06-04", type="SPLIT",
                 per_share_cash=None, split_ratio=D("1.300000"), source_id="akshare")]
    new, n_sk = m._filter_new_actions(acts, existing)
    assert n_sk == 1
    assert [a["type"] for a in new] == ["SPLIT"]
    assert new[0]["split_ratio"] == D("1.300000")


def test_d126_dedupe_all_new_kept():
    """零覆盖标的（239 只之一）⇒ 全腿保留。"""
    m = _load_cn_actions()
    acts = [dict(board="LIVE", symbol_id="000001", ts="2025-06-12", type="DIVIDEND",
                 per_share_cash=D("0.362000"), split_ratio=None, source_id="akshare")]
    new, n_sk = m._filter_new_actions(acts, set())
    assert n_sk == 0 and len(new) == 1


def test_d126_exclusion_600165_d108():
    """D108 锚：600165 重整转增特殊除权公式 ⛔ D79 普通映射（audit-only——
    B090 侦察实证 cninfo「10转增13.593股」普通映射面 2.3593 ⛔）。"""
    m = _load_cn_actions()
    assert "600165" in m._EXCLUDE


def test_d126_mapping_reused_from_bjb_actions():
    """K016 单一映射出处：cninfo 行映射复用 bjb_actions（from import——
    ⛔ 第二份映射逻辑——B089 已测函数不在本文件重测）。"""
    m = _load_cn_actions()
    assert m._cninfo_row_to_actions.__module__ == "bjb_actions"
