# 一次性：000777 双源交叉裁决（akshare 仅 9 bar 后消失——长停 vs 源缺失）
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

from data import BaostockProvider  # noqa: E402

rows = BaostockProvider().fetch_bars(("000777",), "2025-11-03", "2026-11-06")
print("baostock 000777 rows:", len(rows))
if rows:
    print("首:", rows[0].ts, "末:", rows[-1].ts)
    if len(rows) < 40:
        print("末 5 行:", [(r.ts, float(r.close) if r.close else None) for r in rows[-5:]])
