# probes/b010-calendar-dividend · B010-C1 公司行动 + 交易日历端点实测（E018）

**目的：** B008 收口账列明的 M1 前置缺口——akshare/baostock 的公司行动（分红/拆股）与交易日历端点从未实测。
本探针补上这块实底，data/store 垂直切片（G023–G027）开工前判 capability 有无。

## 跑法（解释器配对教训，B006/B010 双记）

```
..\m0-p2-datasource\venv\Scripts\python.exe _probe.py     # ← 库在 B005 探针 venv，⛔ D:\Python（无 akshare/baostock，首跑即 ModuleNotFoundError 实证）
```

输出 `results.json`（2026-11-08 实跑，5 通路全 ok）。

## 读数摘要（详见 results.json / work/07 E018）

- 日历：baostock query_trade_dates（312 行/203 交易日/字段齐）+ akshare tool_trade_date_hist_sina（8797 行自 1990）双源
- 分红：baostock query_dividend_data（茅台 2024 两笔，税前/税后每股+登记/除权/派息日+送股每股）；akshare stock_dividend_cninfo（31 行/326ms）；akshare stock_fhps_em() 全市场 3852 行/3.7s
- 复权因子：baostock query_adjust_factor 12 行（G026 跳变校验数据底）
- 未穷尽：stock_history_dividend_detail 参数形（名称 0 行，⚠ 标心）

## 去处

E018 实测；data 层 Capabilities（dividends/splits/calendar/adj_factor）按此定形；G026 证人数据源坐实。
