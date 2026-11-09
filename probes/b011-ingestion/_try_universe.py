# 一次性：universe_full 两路前台验活（akshare 列表 12.9s 基线 vs 现在；baostock 备路计时）
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pipelines"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))

# universe_full 在 ingest_cn_a 内；直接 import 跑
import ingest_cn_a as ing

t0 = time.time()
try:
    codes, vintage = ing.universe_full()
    print(f"universe ok: {len(codes)} codes vintage={vintage} elapsed={time.time()-t0:.1f}s")
    print("head:", codes[:5], "tail:", codes[-3:])
except Exception as e:
    print(f"universe FAILED after {time.time()-t0:.1f}s: {e}")
