# 一次性：poll 全量回填进度（进程 + 库增量双口径；只读 duckdb）
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
import duckdb  # noqa: E402

tl = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
py = [ln for ln in tl.splitlines() if ln.lower().startswith('"python')]
print("python procs:", len(py), "|", "; ".join(p.split(",")[0] + ":" + p.split(",")[1] for p in py[:3]))
db = str(Path(__file__).resolve().parents[2] / "data" / "market.duckdb")
con = duckdb.connect(db, read_only=True)
try:
    n, sym, mx = con.execute("SELECT count(*), count(DISTINCT symbol_id), max(ts) FROM bars").fetchone()
    print(f"bars={n} symbols={sym}/300 max_ts={mx}")
finally:
    con.close()
lg = Path(__file__).resolve().parent / "full_run.log"
print("log tail:", lg.read_text(encoding="utf-8", errors="ignore").splitlines()[-3:] if lg.exists() else "none")
