# 一次性：B011 库内全量审计（300 宇宙 + 试点板别覆盖的 readonly 体检）
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packages"))
import duckdb  # noqa: E402

db = str(Path(__file__).resolve().parents[2] / "data" / "market.duckdb")
con = duckdb.connect(db, read_only=True)
q = con.execute
print("总行数:", q("SELECT count(*) FROM bars").fetchone()[0])
print("股票数:", q("SELECT count(DISTINCT symbol_id) FROM bars").fetchone()[0])
print("ts 范围:", q("SELECT min(ts), max(ts) FROM bars").fetchone())
print("per-symbol 行数分布:", q(
    "SELECT min(c), quantile_cont(c,0.5), max(c) FROM "
    "(SELECT count(*) c FROM bars GROUP BY symbol_id)").fetchone())
print("rows<200（缺口嫌疑只数）:", q(
    "SELECT count(*) FROM (SELECT symbol_id, count(*) c FROM bars GROUP BY symbol_id HAVING c<200)").fetchone()[0])
print("freshness 分布:", q("SELECT freshness, count(*) FROM bars GROUP BY 1").fetchall())
print("source 分布:", q("SELECT source_id, count(*) FROM bars GROUP BY 1").fetchall())
print("halted 行数:", q("SELECT count(*) FROM bars WHERE halted").fetchone()[0])
print("公司行动:", q("SELECT type, count(*) FROM corporate_actions GROUP BY 1").fetchall())
print("日历:", q("SELECT min(d), max(d), count(*) FROM trade_dates WHERE is_trading").fetchone())
# 抽样一只非 000001 的完整性（K001 教训：抽样 ⛔ 只抽默认主角）
s = q("SELECT DISTINCT symbol_id FROM bars WHERE symbol_id<>'000001' AND symbol_id>'000500' LIMIT 1").fetchone()[0]
r = q("SELECT count(*), min(ts), max(ts), sum(CASE WHEN low<=open AND low<=close AND high>=open AND high>=close THEN 1 ELSE 0 END) FROM bars WHERE symbol_id=?", [s]).fetchone()
print(f"抽样 {s}: rows={r[0]} {r[1]}..{r[2]} OHLC自洽行={r[3]}/{r[0]}")
# 今日未终态行必须为 0（B011 真水修复 #2 的回验）
print("今日盘中残留行:", q("SELECT count(*) FROM bars WHERE ts >= date '2026-11-09'").fetchone()[0])
# 000777=9bar 归因：首根日期贴近窗口起 ⇒ 数据如此；远晚于 ⇒ 需查源缺失/停牌
low = q("SELECT symbol_id, count(*) c, min(ts), max(ts) FROM bars GROUP BY 1 HAVING c<100 ORDER BY c").fetchall()
print("低行数只详情:", low)
exp = q("SELECT count(*) FROM trade_dates WHERE market='CN_A' AND is_trading AND d BETWEEN date '2026-09-01' AND date '2026-11-06'").fetchone()[0]
print("2026-09-01..11-06 应有交易日:", exp)
con.close()
