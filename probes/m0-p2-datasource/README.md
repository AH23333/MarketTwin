# probes/m0-p2-datasource · M0-P2 零 key 数据通路实测（G002 修订口径 / E001-E006-E010-E011）

**背景（2026-11-08 用户裁决）：** B005 原口径需要各官方免费档真 key；用户答「没有 key，走零 key 降级方案，
你可以找找有没有这方面的开源项目，而不是非要我去获取key」⇒ 本批改测**零 key 开源通路**的真实行为（[D19](../../work/06-决策日志.md)）：
akshare / baostock / yfinance / stooq；官方 key 类源（AV/Alpaca/Massive/FMP）的文档限额记为 **BYOK 场景**，
不在本次实测范围（BYOK 玩家到手后自行跑同脚本验证）。

**变异臂（修订口径）：** Alpha Vantage 以无效 key 请求 ⇒ 必须观察到明确拒绝（证明「限额/鉴权」这堵墙真实存在，⛔ 假设无限）。
报成功 ⇒ G002 变异臂红，进 [work/03 坑表](../../work/03-踩坑记录.md)。

## 跑法（隔离 venv，⛔ 污染产品依赖）

```
cd "D:/Visual Studio Code/Something/MarketTwin"
probes/m0-p2-datasource/venv/Scripts/python.exe -m pip install akshare baostock yfinance   # 若 venv 未建
probes/m0-p2-datasource/venv/Scripts/python.exe probes/m0-p2-datasource/zero_key_probe.py
```

输出：`results.json`（每通路：连通 / 延迟 / bar 数 / 批量能力 / 失败模式 + 变异臂观察）。
B005 第二跑（美股补测）：`_probe_us_addendum.py` ⇒ `results-us-addendum.json`（yfinance 429 重试 / stooq 备用 URL / akshare sina+东财美股两路）。**两脚本+两 JSON 皆为留档资产，后续批可重跑复测，⛔ 当一次性脚本清理。**

## 读数去处

- E005（AkShare）/ E006（Baostock·Efinance）/ E010（yfinance）/ E004（Tushare 全市场行为之开源平替观察）→ `实测`（或实测不符时**以实测为准**改写）
- E001/E002/E003/E011 → 状态维持文档口径，标注「BYOK 场景，零 key ⛔ 实测范围（D19）」
- [work/01 §11](../../work/01-产品技术文档.md) 实测读数区 + docs/04 数据源层角色调整（如需）

## ⚠ 诚实边界

单次实跑（中国出口网络）读数，⛔ SLA、⛔ 代表所有玩家网络；akshare 系网页端点聚合，封禁/改版是常态风险 ⇒ M1 起「数据质量闸门 + 多源转移」（G023/G027）不是可选项。
