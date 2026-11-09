# B011 真终审（盘上文本一切数字以此为准）
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

import duckdb  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
con = duckdb.connect(str(ROOT / "data" / "market.duckdb"), read_only=True)
q = lambda s: con.execute(s).fetchall()

out = {}
out["rows_total"] = q("SELECT count(*) FROM bars")[0][0]
out["symbols"] = q("SELECT count(DISTINCT symbol_id) FROM bars")[0][0]
out["ts_range"] = [str(x) for x in q("SELECT min(ts), max(ts) FROM bars")[0]]
out["per_symbol_min"] = q(
    "SELECT symbol_id, count(*) c FROM bars GROUP BY 1 ORDER BY c LIMIT 5")
out["per_symbol_mode"] = q(
    "SELECT c, count(*) FROM (SELECT count(*) c FROM bars GROUP BY symbol_id) GROUP BY 1 ORDER BY 2 DESC LIMIT 3")
out["source_dist"] = q("SELECT source_id, count(*) FROM bars GROUP BY 1")
exp = q("SELECT count(*) FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN date '2025-11-03' AND date '2026-11-06'")[0][0]
out["expected_days"] = exp
out["symbols_full_246"] = q(
    "SELECT count(*) FROM (SELECT symbol_id, count(*) c FROM bars GROUP BY 1 HAVING c=" + str(exp) + ")")[0][0]
out["symbols_low"] = q(
    "SELECT symbol_id, count(*) c FROM bars GROUP BY 1 HAVING c<" + str(exp) + " ORDER BY c LIMIT 10")
out["today_residual"] = q("SELECT count(*) FROM bars WHERE ts >= date '2026-11-09'")[0][0]
out["actions_dividends"] = q("SELECT count(*) FROM corporate_actions WHERE type='DIVIDEND'")[0][0]
out["actions_sources"] = q("SELECT source_id, count(*) FROM corporate_actions GROUP BY 1")
out["cal"] = q("SELECT min(d), max(d), count(*) FROM trade_dates WHERE is_trading")[0]
out["quota"] = q("SELECT source, day, used FROM pg_read_all_settings") if False else "n/a(duckdb 无 pg)" 
con.close()

led = __import__('sqlite3').connect(str(ROOT / "data" / "quota.sqlite"))
out["quota_rows"] = led.execute("SELECT source, day, used, state FROM quota").fetchall()
led.close()

print(json.dumps(out, indent=1, ensure_ascii=False, default=str))
with open(ROOT / "probes/b011-ingestion/FINAL_audit.json", "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1, default=str)
