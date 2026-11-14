# tests/store/test_g061_st_status.py —— G061 ST 风险警示状态存储读面（D155）
# 判据：st_status 正行存储（is_st=1 行 only——ST 稀疏）；缺行 ⇒ 非 ST（is_st False
# 保守缺省——空表/缺日/缺 symbol 三面）；(board,symbol_id,ts) 主键幂等（重跑零漂移）；
# read_st_status 窗过滤；is_st 单日点查（_derive_seal 消费面）。
# 变异候选：正行改负行全量存储 ⇒ 缺行语义崩（is_st 空表恒 False 红）。
import datetime as dt

import pytest

from store import Store


def _rows(sym, days, board="LIVE"):
    return [dict(board=board, symbol_id=sym, ts=d, is_st=True,
                 source_id="witness", ingested_at=dt.datetime.now(dt.timezone.utc))
            for d in days]


@pytest.fixture()
def st(tmp_path):
    s = Store(tmp_path / "g061.duckdb")
    yield s
    s.close()


def test_g061_upsert_read_roundtrip(st):
    """正行 upsert → read_st_status 回读（键齐全 + 窗内排序）。"""
    n = st.upsert_st_status(_rows("600165", ["2025-12-01", "2025-12-02"]))
    assert n == 2
    got = st.read_st_status("LIVE", "600165", "2024-11-04", "2026-11-13")
    assert [str(r["ts"]) for r in got] == ["2025-12-01", "2025-12-02"]
    assert all(r["is_st"] is True and r["board"] == "LIVE"
               and r["symbol_id"] == "600165" for r in got)


def test_g061_is_st_point_lookup(st):
    """is_st 单日点查：正行 True / 缺日 False（同 symbol）/ 缺 symbol False。"""
    st.upsert_st_status(_rows("600165", ["2025-12-02"]))
    assert st.is_st("LIVE", "600165", "2025-12-02") is True
    assert st.is_st("LIVE", "600165", "2025-12-01") is False   # 缺日 ⇒ 非 ST
    assert st.is_st("LIVE", "000691", "2025-12-02") is False   # 缺 symbol ⇒ 非 ST


def test_g061_empty_table_defaults_false(st):
    """空表保守缺省：is_st 恒 False（D155——零误封——init_schema 即建表）。"""
    assert st.is_st("LIVE", "600165", "2025-12-02") is False
    assert st.read_st_status("LIVE", "600165", "2024-11-04", "2026-11-13") == []


def test_g061_upsert_idempotent(st):
    """主键幂等：同批重跑 upsert ⇒ 行数不变（管道重跑零漂移）。"""
    rows = _rows("600165", ["2025-12-01", "2025-12-02"])
    st.upsert_st_status(rows)
    st.upsert_st_status(rows)                                   # 重跑
    n = st.con.execute("SELECT count(*) FROM st_status").fetchone()[0]
    assert n == 2


def test_g061_read_window_filter(st):
    """read_st_status 窗过滤：窗内 only（窗外行 ⛔ 回读）。"""
    st.upsert_st_status(_rows("600165", ["2025-11-28", "2025-12-01", "2025-12-02"]))
    got = st.read_st_status("LIVE", "600165", "2025-12-01", "2025-12-02")
    assert [str(r["ts"]) for r in got] == ["2025-12-01", "2025-12-02"]


def test_g061_schema_in_init(tmp_path):
    """存量库兼容：init_schema 建表（CREATE IF NOT EXISTS）——先建后查零异常。"""
    s = Store(tmp_path / "legacy.duckdb")
    try:
        n = s.con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE table_name='st_status'"
        ).fetchone()[0]
        assert n == 1
        assert s.is_st("LIVE", "600165", "2025-12-02") is False
    finally:
        s.close()
