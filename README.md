# MarketTwin · 双盘对照投资游戏

一个网页投资游戏：真实盘吃真实世界行情，模拟盘吃由真实历史生成的合成未来，玩家用同一套模型和同一套手续费规则同时打盘。产品真正计量的是**盘与盘之间的落差**，并把它归因到费用、滑点、过拟合、生成器伪规律和玩家自己的手。

> **当前状态**：MVP 功能面完整——数据层（CN_A 554 + US_EQ 50 + 北交所 357 全量，共 441,613 bars）、交易/贷款/舆情三大功能线、BLIND 赛季对照、15 关教学机检、防过拟合全套。逐批次的开发流水账与恢复快照在 [work/02 交接文档](work/02-交接文档.md) 与 [work/04 进度账本](work/04-进度账本.md)，本 README 只做项目概览与使用入口。

## 项目结构

| 目录 | 内容 |
|---|---|
| `packages/kernel` | 撮合/费用/账户/贷款内核（纯函数、确定性——三盘 + 回测共用） |
| `packages/store` | DuckDB 规范存储（单库三盘同 schema） |
| `packages/data` | 数据源适配（baostock/akshare/sina 多源互备）+ 缺口补取 + 板别分层宇宙 + 涨跌停物理约束 gate |
| `packages/backtest` | 回测 runner + purged CV + 前视硬约束 |
| `packages/experiment` | 防过拟合（试验记账 N / Deflated Sharpe / PBO / 泄漏检查 / 金丝雀） |
| `packages/contracts` | 数据契约单一出处（Python dataclass → TS 生成） |
| `packages/synth` | 模拟盘生成器（L1 bootstrap + L2 GJR-GARCH 因子层） |
| `packages/blind` | BLIND 混淆映射（HMAC 服务端保密 + 保留期 embargo + leak_scan） |
| `packages/report` | 落差归因（成本瀑布 / 行为指标对照 / 两段分解） |
| `packages/season` | 赛季层（权威结算 / 冻结幂等 / 揭示公平 / BLIND 百分位排名） |
| `packages/levels` | 教学关机检（15 关——前视/成本/泄密/杠杆/强平等） |
| `packages/profiles` | 市场画像（CN_A / US_EQ 费率 / 段位 / 最小申报单位） |
| `packages/api` | HTTP API 服务（标准库 http.server 零框架） |
| `packages/sentiment` | 舆情信号（开关 / 按季差异化配置 / BLIND 抽象 / 前视过滤） |
| `apps/web` | 前端（vanilla TS + 原生 ESM——BLIND 盘渲染 / 贷款面板 / 交易面板） |
| `pipelines` | 数据管道（ingest / backfill / expand / season_e2e / blind_snapshot / alpha_scan / teaching_demo 等） |
| `tests` | pytest 证人（正件 + 变异臂，1165 用例） |
| `work/` | 执行活文档（治理体系——见下「开发与治理」表） |
| `docs/` | 设计方案（冻结——历史提案） |
| `probes/` | 管道审计产物（摘要口径） |

## 快速开始

```bash
# 1) 依赖安装（Python 3.11+——依赖清单见 pyproject.toml；前端零 npm 依赖，仅需 Node 的 npx tsc）
pip install -e .

# 2) 数据入库（真实行情——DuckDB data/market.duckdb）
python pipelines/ingest_cn_a.py pilot    # CN_A 冒烟集：10 只板别代表（最小可玩路径，约几分钟）
python pipelines/ingest_cn_a.py full     # CN_A 宇宙 v1：全市场列表序前 300 只
python pipelines/backfill_cn_a.py        # 2y 窗口回填（缺口补取）
python pipelines/ingest_us_eq.py         # US_EQ 批量（可选）

# 3) 赛季生成 + BLIND 快照
python pipelines/season_e2e.py
python pipelines/blind_snapshot.py S2026Q1 b028-blind-snapshot

# 4) 一键启动（推荐）：起 API + 前端静态服务 + 开浏览器；控制台打印管理口令与 URL；
#    apps/web/main.js 缺失时自动 npx tsc 编译（该文件 gitignored——fresh clone 不再开死页）
python scripts/serve.py

#    手动路径（替代 4）：
#    python packages/api/server.py      # 端口/secret 等服务端参数见 work/01 §API
#    cd apps/web && npx tsc             # src/*.ts → 根产物 main.js 等（gitignored）
#    打开 index.html：file 模式直接打开；api 模式 index.html?src=api&port=NNNN 连 API

# 5) 测试
python -m pytest tests -q               # 全量（正件 + 变异臂）
```

> 各数据管道（bank_expand / bjb_expand / expand_universe 等）用法见各文件头部注释。

## API 端点（MVP）

| 端点 | 说明 |
|---|---|
| `GET /season/{sid}/teaching-demo` | 教学关演示数据 |
| `POST /season/{sid}/freeze` | 赛季冻结（幂等键三元组） |
| `GET /season/{sid}/snapshot` | BLIND 快照（混淆盘 + 揭示日程） |
| `GET /season/{sid}/account` | 账户状态（现金/持仓/挂单/负债/margin_ratio） |
| `POST /season/{sid}/loan/borrow` \| `/loan/repay` | 贷款借入/偿还（利息优先） |
| `POST /season/{sid}/trade/buy` \| `/trade/sell` | 市价/限价/止损单（T+1、最小单位、参与率 cap） |
| `POST /season/{sid}/trade/advance` | 时间推进（挂单按交易日撮合） |
| `GET /season/{sid}/rank?client_claim=…` | 排名（服务端重算 ⛔ 采纳自报） |
| `POST /season/{sid}/settle` | 赛季结算（含强平自动变现） |

> 请求/响应字段与不变量见 [work/01 §API](work/01-产品技术文档.md)。

## 配置

| 文件 | 说明 |
|---|---|
| `data/sentiment_config.json` | 舆情开关全局缺省（`{"enabled": bool}`——缺省 false） |
| `data/sentiment_config_SYYYYQN.json` | 按季覆盖（季文件存在 ⇒ 覆盖全局） |
| `data/market.duckdb` | 规范存储（DuckDB——单库三盘） |

> `data/` 整目录 gitignored（真实数据与用户设置 ⛔ 进版本库）。

## 数据源

| 市场 | 主源 | 备源 |
|---|---|---|
| CN_A（沪深主板/创业板/科创板） | baostock | 东财 hist / 新浪 daily |
| 北交所（920xxx/83x/43x） | 新浪 daily（`bj` 前缀——volume 股原生） | —（baostock/东财 push2 均不可用或限流） |
| US_EQ | 新浪 daily | — |

> 多源互备与切换实录见 [work/07 数据源证据册](work/07-数据源证据册.md)。

## 架构不变量（违反即缺陷）

- **I1** 一套撮合与费用内核，三个盘 + 回测共用。⛔ 各写一份。
- **I2** 内核纯函数、无 I/O、无时钟、确定性，依赖上限 = 标准库 + numpy。
- **I3** 行情只有一个规范存储（DuckDB + Parquet），所有盘同 schema。
- **I4** 模型只出信号，成交与费用由服务端权威计算。
- **I5** 每个展示价格都带来源/延迟/新鲜度，过期 ⛔ 当实时。
- **I6** 种子、生成器参数、BLIND 身份映射只在服务端，⛔ 进客户端/日志。

## 三个核心判断（详见 00 册）

1. **「模拟盘赚翻、真实盘亏惨」不是缺陷，是产品本身。** 但只有两盘时落差不可归因 ⇒ 加**第三盘 BLIND（混淆真实历史）**做对照组。
2. **免费 API 撑不起实时多标的真实盘**（Alpha Vantage 免费 25 请求/天、Alpaca 免费只给 IEX 单一 feed，均已核）⇒ 真实盘 MVP = 日频/延迟 + 小宇宙 + 多源转移。
3. **手续费只是成本第一层。** 真正吃掉收益的是价差、冲击、成交不确定性和玩家自己的行为 ⇒ 七层成本 + 行为归因。允许跑 ML 就必须替玩家扛过拟合 ⇒ 平台数试验次数 N、算 Deflated Sharpe / PBO。

---

## 开发与治理（work/ 活文档区）

开工/接手后读这里。`docs/` 设计方案冻结；**产品规范以 [work/01](work/01-产品技术文档.md) 为唯一主人**，两者冲突时 work/01 是规范、docs 是历史提案。**逐批次开发流水账、恢复快照与下一刀候选都在本区**（⛔ 本 README 不承载批次跟踪）。

| 文件 | 角色 |
|---|---|
| [work/00 文档体系与纪律](work/00-文档体系与纪律.md) | 宪法：两区分离/编号轴/现读/变异臂/git 红线 |
| [work/01 产品技术文档](work/01-产品技术文档.md) | ★ **目标**：规范唯一主人（契约/不变量/API/画像/成本） |
| [work/02 交接文档](work/02-交接文档.md) | **中断后第一个读**：最新快照 + 恢复检查单 |
| [work/03 踩坑记录](work/03-踩坑记录.md) | 坑表 K### |
| [work/04 进度账本](work/04-进度账本.md) | 批次 B### + 计数器 + 队列 + 下一刀候选 |
| [work/05 验收名册](work/05-验收名册.md) | 闸门 G### + 证人 + 变异臂 |
| [work/06 决策日志](work/06-决策日志.md) | D###/O###/Q### + 用户逐字原话 |
| [work/07 数据源证据册](work/07-数据源证据册.md) | 证据 E###（已核/待现读/实测） |
| [work/08 测试策略](work/08-测试策略.md) | 深度测试：正件+变异臂 / property-based / 跨盘 parity |
| [work/模板](work/模板.md) | 空白条目模板 |

> **冷启动恢复：** 读 [work/02](work/02-交接文档.md) 最新快照 → 跑恢复检查单（现读，⛔ 信旧数字）→ 读 [work/03](work/03-踩坑记录.md) 坑表 → 动手。
> **git：** 小步提交已授权；**push ⛔ 默认**（一事一授权）。

## 怎么读（docs/ 设计方案）

| 你的问题 | 读哪册 |
|---|---|
| 这项目到底值不值得做、坑在哪 | [00-方案总览](docs/00-方案总览.md) ← **先读这册** |
| 有没有人做过、抄谁 | [01-竞品与可参考项目](docs/01-竞品与可参考项目.md) |
| 具体怎么玩、怎么计分 | [02-玩法与产品设计](docs/02-玩法与产品设计.md) |
| 怎么搭、代码放哪 | [03-系统架构与技术选型](docs/03-系统架构与技术选型.md) |
| 真实行情从哪来、配额怎么办 | [04-真实盘数据层](docs/04-真实盘数据层.md) |
| 合成未来怎么生成、怎么防被逆向 | [05-模拟盘生成引擎](docs/05-模拟盘生成引擎.md) |
| 手续费/滑点/成交怎么做真 | [06-撮合与费用真实性](docs/06-撮合与费用真实性.md) |
| 玩家建模 + 反过拟合 | [07-建模工作台与防过拟合](docs/07-建模工作台与防过拟合.md) |
| 先做什么、怎么验收 | [08-路线图与验收](docs/08-路线图与验收.md) |
| 合规与待拍板 | [09-风险合规与开放问题](docs/09-风险合规与开放问题.md) |

## 证据口径

文档里所有外部数字都标了来源与两态：`已核`（取到一手页面正文并逐字读到）/ `待现读`（只有搜索摘要，一手页被 403 或 JS 渲染挡住）。**⛔ 把 `待现读` 当事实引用。** `已核` 也仅表示读到了页面，⛔ 表示实测过 API 行为 —— 实测在治理文档的证据册（[work/07](work/07-数据源证据册.md)）。