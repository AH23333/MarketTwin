# tests/store/test_d126_schema_split_ratio.py —— D126 split_ratio DDL 源收敛证人
# （B090——schema.py split_ratio INTEGER→DECIMAL(18,6)：B052 只 ALTER 生产库漏改
#   DDL 源——CREATE IF NOT EXISTS 不回灌 ⇒ 新库/测试库建出 INTEGER 与生产漂移
#   ——G007 schema 唯一出处纪律）。库内实底 DECIMAL(18,6)（B089 现读钉）。
from decimal import Decimal as D

from store import Store


def test_d126_schema_split_ratio_decimal_type(tmp_path):
    """fresh store DDL 落 DECIMAL(18,6)（修复前 INTEGER——漂移证人红）。"""
    st = Store(tmp_path / "t.duckdb")
    rows = st.con.execute(
        "SELECT column_name, data_type FROM duckdb_columns() "
        "WHERE table_name='corporate_actions' AND column_name IN "
        "('split_ratio', 'per_share_cash') ORDER BY column_name").fetchall()
    assert rows == [("per_share_cash", "DECIMAL(18,6)"),
                    ("split_ratio", "DECIMAL(18,6)")]
    st.close()


def test_d126_schema_split_ratio_roundtrip(tmp_path):
    """小数扩张倍数精确往返（INTEGER 列吞小数 1.4→1——DECIMAL 收敛后保真）。"""
    st = Store(tmp_path / "t.duckdb")
    st.upsert_actions([
        dict(board="LIVE", symbol_id="000403", ts="2025-06-04", type="SPLIT",
             per_share_cash=None, split_ratio="1.400000", source_id="akshare")])
    v = st.con.execute(
        "SELECT split_ratio FROM corporate_actions WHERE symbol_id='000403'"
    ).fetchone()[0]
    assert v == D("1.400000")
    st.close()
