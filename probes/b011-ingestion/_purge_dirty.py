# 一次性：清除 B011 试点列错位脏行（source_id='akshare'，4023 行）。日历/画像不动。
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
from store import Store  # noqa: E402

st = Store(str(Path(__file__).resolve().parents[2] / "data" / "market.duckdb"))
before = st.con.execute("SELECT count(*) FROM bars").fetchone()[0]
st.con.execute("DELETE FROM bars WHERE source_id='akshare'")
after = st.con.execute("SELECT count(*) FROM bars").fetchone()[0]
print(f"bars before={before} after={after} deleted={before - after}")
st.close()
