# tests/store/test_read_action_dates.py —— D125 Store.read_action_dates 批量读证人
# （B089 gate 除权感知接线面——{(symbol_id, ts)} 集合形态 + 窗口/空集语义）。
from store import Store


def test_d125_read_action_dates_roundtrip_and_window(tmp_path):
    st = Store(tmp_path / "t.duckdb")
    st.upsert_actions([
        dict(board="LIVE", symbol_id="920009", ts="2026-05-13", type="SPLIT",
             per_share_cash=None, split_ratio="1.4", source_id="akshare"),
        dict(board="LIVE", symbol_id="920768", ts="2026-05-26", type="DIVIDEND",
             per_share_cash="0.05", split_ratio=None, source_id="akshare"),
    ])
    got = st.read_action_dates("LIVE", ["920009", "920768"], "2024-11-04", "2026-11-11")
    assert got == {("920009", "2026-05-13"), ("920768", "2026-05-26")}
    st.close()


def test_d125_read_action_dates_window_excludes_outside(tmp_path):
    """窗口外行 ⛔ 返回（2y 窗口过滤——BJB_ACTIONS 管道同款口径）。"""
    st = Store(tmp_path / "t.duckdb")
    st.upsert_actions([
        dict(board="LIVE", symbol_id="920009", ts="2021-07-15", type="DIVIDEND",
             per_share_cash="0.118", split_ratio=None, source_id="akshare"),
    ])
    assert st.read_action_dates("LIVE", ["920009"], "2024-11-04", "2026-11-11") == set()
    assert st.read_action_dates("LIVE", ["920009"], "2021-01-01", "2021-12-31") == {
        ("920009", "2021-07-15")}
    st.close()


def test_d125_read_action_dates_empty_symbols(tmp_path):
    """空集入参 ⇒ 空集（⛔ 全表扫）。"""
    st = Store(tmp_path / "t.duckdb")
    st.upsert_actions([
        dict(board="LIVE", symbol_id="920009", ts="2026-05-13", type="SPLIT",
             per_share_cash=None, split_ratio="1.4", source_id="akshare"),
    ])
    assert st.read_action_dates("LIVE", [], "2024-11-04", "2026-11-11") == set()
    st.close()
