# 一次性：清除今日（2026-11-09）未终态 bar（akshare EOD 端点盘中快照混入，B011 真水发现#2）。
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
from store import Store  # noqa: E402

st = Store(str(Path(__file__).resolve().parents[2] / "data" / "market.duckdb"))
before = st.con.execute("SELECT count(*) FROM bars").fetchone()[0]
n_today = st.con.execute("SELECT count(*) FROM bars WHERE ts = date '2026-11-09'").fetchone()[0]
st.con.execute("DELETE FROM bars WHERE ts = date '2026-11-09'")
after = st.con.execute("SELECT count(*) FROM bars WHERE ts = date '2026-11-09'").fetchone()[0]
mx = st.con.execute("SELECT max(ts) FROM bars").fetchone()[0]
print(f"today bars purged={n_today} remaining={after}; total {before}->{before - n_today}; new max_ts={mx}")
st.close()
