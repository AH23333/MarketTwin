# 一次性：freshness 语义取证——库内真 max ts、last_exp 真值、classify 真调用
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
import datetime as dt
from store import Store
from data import FeedKind, classify_freshness
from data.ingest import IngestPipeline  # noqa

ROOT = Path(__file__).resolve().parents[2]
st = Store(str(ROOT / "data" / "market.duckdb"))
r = st.con.execute("SELECT max(ts), count(*), count(distinct symbol_id) FROM bars").fetchone()
print("bars max_ts/rows/symbols:", r)
le = st.con.execute("SELECT max(d) FROM trade_dates WHERE market='CN_A' AND is_trading AND d<=?",
                    [dt.date.today()]).fetchone()
print("today:", dt.date.today(), "last_expected:", le)
# cache-hit 分支实际走的路径：复算 as_of
row = st.read_bars("LIVE", "600519", "2025-11-03", str(le[0]))
as_of = max(str(x["ts"]) for x in row)
print("600519 as_of:", as_of)
print("classify(EOD, as_of, le) =", classify_freshness(FeedKind.EOD, as_of, str(le[0])))
# 再看 report 里那条 DELAYED 是哪条分支打的
import json
rep = json.load(open(ROOT / "probes" / "b011-ingestion" / "report again.json" if False else ROOT / "probes/b011-ingestion/report_pilot.json", encoding="utf-8"))
print("report started:", rep["started_iso"], "first rec freshness:", rep["results"][0]["freshness"])
st.close()
