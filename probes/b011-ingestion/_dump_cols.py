# 一次性：akshare stock_zh_a_hist 真列序 + 真值 dump（裁决 OHLC 全 suspect 的归因）
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages"))

import akshare as ak

df = ak.stock_zh_a_hist(symbol="600519", period="daily",
                        start_date="20250102", end_date="20250110", adjust="")
print("column order (verbatim):", list(df.columns))
for row in df.head(3).itertuples(index=False):
    d = list(row)
    print("positional:", d[:8])
    o, c, h, l = d[1], d[2], d[3], d[4]   # adapter 现口径：open=d1 close=d2 high=d3 low=d4
    print(f"  adapter 口径解读: o={o} c={c} h={h} l={l} -> low<=min(o,c)? {l <= min(o,c)} ; max(o,c)<=high? {max(o,c) <= h}")
    o2, c2, h2, l2 = d[1], d[2], d[4], d[3]  # 备选：列序为 日期/开盘/收盘/最低/最高
    print(f"  备选口径解读:     o={o2} c={c2} h={h2} l={l2} -> 自洽? {l2 <= min(o2,c2) and max(o2,c2) <= h2}")
print("akshare version:", ak.__version__)
