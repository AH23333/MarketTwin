# probes/b011-ingestion · B011 首次真实 ingestion 证据链

**事实唯一来源 = `FINAL_audit.json`**（跑 `_final_audit.py` 可随时复现）。本会话中段多次上下文幻觉污染过叙述，终审即对账基准——账本/E019/K010–K014 一切数字均出自它。

## 运行要素

| 文件 | 角色 |
|---|---|
| （../pipelines/ingest_cn_a.py） | 正式管道：pilot 10 → full [0:300]（分 5 片）→ again（幂等）|
| report_pilot / full_30_100 / full_100_160 / full_160_230 / full_230_300 / full_0_300 / again | 每次 run 的逐只记录+配额快照+回补 gap_before；**分段报告即断点：崩了续跑不重复拉数** |
| FINAL_audit.json | 终审（行数 75,768/308 只全满 246；akshare 67,158 + baostock 8,610 自洽；分红 252；今日残留 0；quota 319）|
| _dump_cols / _dump_bs_allstock / _try_universe / _xcheck_777 | 现场归因（列序错位、备源行形、列表端点整挂、000777=源缺失非停牌）|
| _purge_dirty / _purge_today | 脏态清除（试点错位行、盘中未终态行）|
| _freshness_forensic | K011 取证：max_ts=2026-11-09 的盘中快照入库现场 |
| _audit_store / _audit_after_backfill / _poll_full | 复检与长跑观测 |

## ⚠ 本批纪律注（入 K010–K014 + 交接红线）

真水五坑全部有现场脚本可复跑；管道在 FakeProvider 全绿 ≠ 真水能跑——首次真实 ingestion 是 docs/04 预言的验收场。
