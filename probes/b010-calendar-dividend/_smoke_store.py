# 一次性：store 冒烟（写/幂等读/日历/parquet 导出）
import sys, tempfile, datetime as dt
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
from store import Store  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="mt_smoke_"))
st = Store(tmp / "market.duckdb")
row = dict(board="LIVE", season_id=None, symbol_id="600519", ts=dt.date(2026, 1, 6),
           open=D("1425.00"), high=D("1440.00"), low=D("1420.00"), close=D("1433.50"),
           volume=3210000, amount=D("4.59e9"), adj_factor=D("1.0"),
           halted=False, limit_up=False, limit_down=False,
           source_id="akshare", as_of=None,
           ingested_at=dt.datetime(2026, 1, 6, 20, tzinfo=dt.timezone.utc),
           freshness="DELAYED")
print("upsert:", st.upsert_bars([row]))
print("idempotent re-upsert:", st.upsert_bars([row]))
out = st.read_bars("LIVE", "600519", "2026-01-01", "2026-01-31")
print("read rows:", len(out), "close type:", type(out[0]["close"]).__name__, out[0]["close"])
print("actions:", st.upsert_actions([dict(board="LIVE", symbol_id="600519", ts="2026-06-26",
      type="DIVIDEND", per_share_cash=D("30.876"), split_ratio=None, source_id="baostock")]))
print("calendar:", st.upsert_trade_dates("CN_A", [(dt.date(2026, 1, 5), True),
      (dt.date(2026, 1, 6), True), (dt.date(2026, 1, 7), False)], "baostock"),
      "is_trading 01-06:", st.is_trading_day("CN_A", "2026-01-06"),
      "01-07:", st.is_trading_day("CN_A", "2026-01-07"),
      "unknown:", st.is_trading_day("CN_A", "2030-01-01"))
files = st.export_parquet(tmp / "pq")
print("parquet:", [(f.split('/')[-1], Path(f).stat().st_size) for f in files])
# 坏输入必须拒
try:
    st.upsert_bars([{**row, "board": "FAKE"}])
    print("BAD: 非法 board 没拒")
except ValueError as e:
    print("reject illegal board OK:", str(e)[:40])
st.close()
print("SMOKE DONE")
