# 一次性：回补终态审计——35 只缺口标的补后行数 vs 日历应有数（停牌豁免归因）
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
import duckdb  # noqa: E402

db = str(Path(__file__).resolve().parents[2] / "data" / "market.duckdb")
con = duckdb.connect(db, read_only=True)
q = con.execute
exp = q("SELECT count(*) FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN date '2025-11-03' AND date '2026-11-06'").fetchone()[0]
print("窗口应有交易日:", exp)
rows = q(
    "SELECT symbol_id, count(*) c, count(*) FILTER (WHERE source_id='baostock') bc "
    "FROM bars GROUP BY 1 HAVING c <> ? ORDER BY c LIMIT 20", [exp]).fetchall()
print("非满行股票数(<=20 显示):", len(rows), rows[:20])
still = q("SELECT symbol_id, count(*) FROM bars GROUP BY 1 HAVING count(*)<246 ORDER BY 2 LIMIT 10").fetchall()
print("补后仍 <246 行:", still)
print("baostock 行数占比:", q("SELECT source_id, count(*) FROM bars GROUP BY 1").fetchall())
print("总:", q("SELECT count(*), count(DISTINCT symbol_id) FROM bars").fetchone())
con.close()
