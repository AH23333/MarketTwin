# MarketTwin · 双盘对照投资游戏

一个网页投资游戏：真实盘吃真实世界行情，模拟盘吃由真实历史生成的合成未来，玩家用同一套模型和同一套手续费规则同时打盘。产品真正计量的是**两个盘之间的落差**，并把它归因到费用、滑点、过拟合、生成器伪规律和玩家自己的手。

> **当前状态：前端 MVP 落地（B029/D56）——vanilla TS + 原生 ESM（零框架零 npm install），BLIND 盘渲染页 + tsc 编译 PASS + HTTP 四资源 200 全过。** 十二模块在册：`kernel`/`profiles`/`store`/`data`（D31 缺口补取 + O8 板别分层宇宙 + US_EQ 通路 sina/东财互备）/`backtest`（D24 前视硬约束 + D28 purged CV + G041 ReportCard + D43 orders 签发序）/`experiment`（D29 记账 N ⛔ 重置 + D27 DSR/PBO + D32 泄漏检查 + D33 特征注册 + D34 金丝雀）/`contracts`（D30 单一出处 → TS）/`synth`（D35 L1 块行 bootstrap + D36 同构管道 CI 闸门 + **D50 L2 GJR-GARCH 因子层 + D51 F2 逼近撤回裁决 + D52 分布对分布比较/数值稳定性修复 + D53 非对称 α 机制升级——xfail 移除转正常断言**）/`blind`（D37 HMAC 混淆映射服务端保密 I6 + D38 保留期 embargo 强制 + D55 赛季接线管道实战 + leak_scan 字段级修复）/`report`（D39 落差恒等式 Decimal 逐位 ⛔ float + D40 成本瀑布 + D41 行为指标对照 flag + D42 三键分账）/`season`（D44 权威结算 verdict=服务端重跑 ⛔ 采纳自报 + D45 冻结幂等键三元组 ⛔ 旧模型复活 + D46 揭示公平 byok ⛔ 加速 + D47 主分=BLIND 百分位）/`levels`（D48 教学关九关机检 + assert_no_self_assessment ⛔ 玩家自评）+ **`apps/web`（D56 前端 MVP——BLIND 盘渲染页，React/Vite 留 Q6 用户拍板）**。**库内实底 132,282 bars（CN_A 127,182 + US_EQ 5,100）/ 板别分层宇宙 v2 300 只全满 246 / US_EQ 20 只 × 255**。名册绿 **50/51**（G022 移交段除外）。
> 落盘日期：2026-11-09。

---

## 怎么读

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

---

## 执行活文档区（work/）

开工后读这里。`docs/` 设计方案冻结；**产品规范以 [work/01](work/01-产品技术文档.md) 为唯一主人**，两者冲突时 work/01 是规范、docs 是历史提案。

| 文件 | 角色 |
|---|---|
| [work/00 文档体系与纪律](work/00-文档体系与纪律.md) | 宪法：两区分离/编号轴/现读/变异臂/git 红线 |
| [work/01 产品技术文档](work/01-产品技术文档.md) | ★ **目标**：规范唯一主人（契约/不变量/API/画像/成本） |
| [work/02 交接文档](work/02-交接文档.md) | **中断后第一个读**：最新快照 + 恢复检查单 |
| [work/03 踩坑记录](work/03-踩坑记录.md) | 坑表 K### |
| [work/04 进度账本](work/04-进度账本.md) | 批次 B### + 计数器 + 队列 |
| [work/05 验收名册](work/05-验收名册.md) | 闸门 G### + 证人 + 变异臂 |
| [work/06 决策日志](work/06-决策日志.md) | D###/O###/Q### + 用户逐字原话 |
| [work/07 数据源证据册](work/07-数据源证据册.md) | 证据 E###（已核/待现读/实测） |
| [work/08 测试策略](work/08-测试策略.md) | 深度测试：正件+变异臂 / property-based / 跨盘 parity |
| [work/模板](work/模板.md) | 空白条目模板 |

> **冷启动恢复：** 读 [work/02](work/02-交接文档.md) 最新快照 → 跑恢复检查单（现读，⛔ 信旧数字）→ 读 [work/03](work/03-踩坑记录.md) 坑表 → 动手。
> **git：** 小步提交已授权（[D14](work/06-决策日志.md)）；**push ⛔ 默认**（一事一授权）。深度测试策略见 [work/08](work/08-测试策略.md)。

---

## 三个核心判断（详见 00 册）

1. **「模拟盘赚翻、真实盘亏惨」不是缺陷，是产品本身。** 但只有两盘时落差不可归因 ⇒ 加**第三盘 BLIND（混淆真实历史）**做对照组。
2. **免费 API 撑不起实时多标的真实盘**（Alpha Vantage 免费 25 请求/天、Alpaca 免费只给 IEX 单一 feed，均已核）⇒ 真实盘 MVP = 日频/延迟 + 小宇宙 + 多源转移。
3. **手续费只是成本第一层。** 真正吃掉收益的是价差、冲击、成交不确定性和玩家自己的行为 ⇒ 七层成本 + 行为归因。允许跑 ML 就必须替玩家扛过拟合 ⇒ 平台数试验次数 N、算 Deflated Sharpe / PBO。

---

## 架构不变量（违反即缺陷）

- **I1** 一套撮合与费用内核，三个盘 + 回测共用。⛔ 各写一份。
- **I2** 内核纯函数、无 I/O、无时钟、确定性，依赖上限 = 标准库 + numpy。
- **I3** 行情只有一个规范存储（DuckDB + Parquet），所有盘同 schema。
- **I4** 模型只出信号，成交与费用由服务端权威计算。
- **I5** 每个展示价格都带来源/延迟/新鲜度，过期 ⛔ 当实时。
- **I6** 种子、生成器参数、BLIND 身份映射只在服务端，⛔ 进客户端/日志。

---

## 下一步

1. ✅ M0 探针 6/6 全绿（G001–G006，读数与证据链在 `probes/`，三态清点在 [work/07](work/07-数据源证据册.md)）。
2. ✅ **M1 三刀 + M2 三刀 + M2 主体收官 + synth 开山/L2 机制升级 + blind 对照/赛季接线 + M3 报告页数据层 + season 赛季层 + levels 教学关机检 + US_EQ 真水**：kernel/profiles（B009）→ store/data（B010）→ 真水 ingestion（B011）→ backtest runner（B012，G035）→ purged CV + 记账 N + DSR/PBO（B013，G036–G038）→ contracts（B014，G008）→ 缺口补取 + 板别分层 127,182 bars（B015，G050/G051 + E021）→ 泄漏检查 + 金丝雀 + 报告卡（B016，G039–G043，M2 段 9/9 收官）→ synth L1 生成器 + 风格化闸门（B017，G028–G031）→ blind 混淆 + 保留期 + 落差恒等式（B018，G032–G034）→ 成本瀑布 + 行为分账 + 两段分解条（B019，G048 + D43 契约扩展）→ season 权威结算/冻结/揭示公平/排名口径（B020，G044–G047）→ 教学关九关机检（B021，G049）——全绿收官（移交段除外）→ US_EQ 真水首批 20 只/5,100 行（B022，E022——D17 双市场数据侧全通，库内 132,282）→ synth L2 GJR-GARCH + 闭环校准（B023，D50——统计逼近未达 xfail 降级，L1 主力维持）→ L2 网格重设计裁决：F2 逼近目标撤回（B024，D51——⛔ 追逐抽样点）→ L2 验收口径重定形实验：分布对分布比较裁决 + 数值稳定性修复（B025，D52——L2 中心 0.214 vs 锚点 0.410，中心分离 0.196 真实差距；NaN 8/10→0）→ L2 机制升级：非对称 α + idio_sd 缩放（B026，D53——组合层 F2 0.30–0.44 实测可达，xfail 移除转正常断言）→ idio_scale 敏感性裁决：scale=0.3 最优确认（B027，D54）→ **BLIND 赛季接线实战：四段管道 + 泄漏检测器字段级修复（B028，D55/E023——517 symbols × 22 rel_days 混淆面，leak_clean=True，roundtrip_ok=True）** → **前端 MVP：vanilla TS + 原生 ESM 零 npm 依赖（B029，D56——BLIND 盘渲染页 + tsc 编译 PASS + HTTP 四资源 200，十二模块收官）** → **因子层分解修正实验：L2 参数能力充足裁决（B030，D57——锚点因子层 |f| ACF 0.478 vs L2 0.371±0.12 覆盖锚点，组合层差距 = idio 稀释 + 批间方差，修正 B025 判断；idio_scale=0.3 方向确认）**。名册绿 50/51（G022 移交段除外），`pytest tests` 197/197（含 B021 回归补账兑现；B024 起增量未全量复跑——执行计数约束）。⚠ B028 批次块与 B029/B030 账本头部行曾漏写，B030 补齐注因（K015 族变体：a98138c 声称账本 B028 块实际 diff 无） → **组合层逼近通道否证 + 根因重定位（B031，D58——idio_scale 对组合层 F2 无效（平坦），真差距 = D53 因子 α 偏弱（0.12/0.35 vs 锚点 0.15/0.40）——α 修正实验移交下刀；F7(0.2)=0.863≈锚点 0.847 重裁 D54）** → **因子层 α 参数提升落地（B032，D59——D53_PARAMS 修改：α 对齐锚点 (0.15, 0.40) + idio_scale=0.4 F7 对冲，四统计量对齐锚点（因子层 0.467/组合层 0.435/F7 0.867/F4 -0.011），tests/synth 22/22 一次绿；机制证人翻转为 F7 横截面稀释断言）** → **赛季端到端接线实战（B033，D60——B028 真实混淆面 11,374 bars 进 freeze→reveal→settle→rank 四闸全通：G045 幂等/N 继承 + G046 确定性/byok raise + G044 结算两路/official 权威 + G047 BLIND 主分/purity/假实现 raise——三变异臂实跑捕获，审计 probes/b033-season-e2e/audit.json）** → **US_EQ 宇宙扩容（B034，D61——O2 美股 50 兑现：道指 30 + 标普/纳指龙头 20，50/50 零 error 零备源触发，12,800 bars 库内 139,982，复验段 G023–G027 US 真水再过闸零拒零 suspect）** → **全量回归确认（B035，D62——200/200 全绿 34 文件：L2 参数修改（D59）+ US_EQ 扩容（D61）零回归，B021 遗留回归债务清账；用例数演进 197→200 以现读为准注记）** → **CN_A 增量回补 + BLIND 快照重产（B036，D63/E025——backfill_cn_a.py 差集补取同款路径（cache-first 盲区补位）517/517 零 error，settled 11-06→11-09 库内 140,499；S2026Q2 快照 517 × 23 rel_days = 11,891 bars，同季前缀确定性 sha 逐字节一致实证）** → **教学关场景数据层（B037，D64——teaching_demo.py 九关 18 场景正反例映射实证 18/18 全对 + 关 9 raise 捕获 + 自评臂复验干净，教学可演示性兑现）** → **M4 API 层 MVP 起步（B038，D65——server_secret 环境变量生产化（D55 遗留兑现），health/snapshot/reveal/freeze 四端点，脏快照拒服务 I6 + season 白名单 + 401 无回显，tests/api 9/9 绿）** → **M4 续刀：settle/rank 端点接线 + 绑定口径（B040，D67——settle diverged 自报拒采（I4）+ rank G047 purity 服务面复验 + ⛔ 非 127.0.0.1 ⛔ 无 TLS 绑定防线；⚠ settle MVP 接 body 值 ⛔ 当生产口径，重算接线 = 回测层 M4 续）** → **浏览器端 API 消费 + 教学关交互渲染（B041，D68——main.ts 数据源参数化（file 缺省/api 直连）+ API 新端点 /probes/teaching-demo + 教学关 18 场景判定映射表交互区块（✓/✗ 徽章 + 关9/自评臂卡片），tsc 编译 PASS + HTTP 五资源 200 + 证人 -k teaching 2/2 绿）** → **全历史 2y 回填 + baostock 字段错位事故修复（B042，D69/K016/E026——backfill_cn_a.py 参数化 2y 段 125,114 行零 error；gate suspect 99.5% 暴露 baostock 三字段错位（B011 教训未延伸，自 B011 潜伏）⇒ 适配器修正 + SQL 循环换 134,280 行 + 全量复验 252,813 行零 suspect + 重拉对照双证；库内 265,613）** → **BLIND 快照污染排查收尾（B043，D70/E027——S2026Q1 快照 770 行 baostock 混入实锤 ⇒ 重产修复后版 11,891 bars（settled 滚动 23 天），S2026Q2 干净确认；窗口与 S2026Q2 重叠语义留 Q）** → **settle 服务端重算接线（B044，D71——D67 遗留兑现：body 只收 client_claim，server_rerun = 服务端等权组合重算（Decimal 原生 I4），B040 body 传值口径废止；证人独立复算对照 4/4 绿）** → **rank 服务端重算对齐（B045，D72——D71 同族续刀：blind_percentile = 服务端 BLIND 演示池分位（等权主策略 + 4 随机权重 seed 固定），B040 body 传 percentile 口径废止；synth/live α 维持 body ⛔ 演示口径；证人独立复算对照 3/3 绿）** → **CORS 头 + api 模式跨源验证·自动化部分（B046，D73——Access-Control-Allow-Origin + do_OPTIONS 预检 204（secret 头预检放行），证人 -k cors 2/2 绿；浏览器人工实测留用户）** → **全库数据面深检（B047，D74/E028——deep_scan.py 管道：CN_A 252,813 行跳变率 4.8e-05（on=5/off=7）+ US_EQ 12,800 行 4.7e-04 + off_action 7 行负向模式一致（疑似除权 actions 缺失 ⛔ 定罪只报事实））** → **遗留项集中裁决（B048，D75——七项定案：全量回归刀 B049 立项 / off_action 复核刀 B050 立项 / 赛季窗口保持现状 / O2 实物为准 517 / React 维持 vanilla TS / 舆情开关追加后期开发（四期分期）/ 用户侧行动项移交）** → **全量回归确认（B049，D76——229/229 全绿（72+72+72+13 双口径一致）：B035 后新增/改造用例清账（teaching/settle 服务端重算/rank 服务端重算/cors/profiles G022 首次进全量）** → **off_action 跳变复核（B050，D77/E029——baostock 分红补拉对照：6/7 除权确认（dividOperateDate 精确命中）+ 1/7 未确认（600165 数据异常候选 ⛔ 定罪）；actions 表记录面缺失量化实证——补录留续刀）** → **actions 表补录（B051，D78/E030——14 行现金分红 upsert（actions 451→465）+ deep_scan 重跑 on=10/off=2（B047 5/7 → 语义升级实证）；688005 送股型除权 split_ratio 口径留续刀；600165 留 B 刀）** → **split_ratio 列类型修复（B052，D80——corporate_actions.split_ratio INTEGER→DECIMAL(18,6)（A 股比例普遍带小数 INTEGER 存不下）+ kernel/types 注解 Decimal + contracts float + 运行时抽验 SPLIT 1.49 持仓扩张/估值同步实证；baostock 转增字段实锤 dividReserveToStockPs）** → **600165 跳变复核·数据错误实锤（B053，D81/E032——akshare 东财分红送配交叉验证：双源确认非除权 + 单日 -26.2% 超主板涨跌停 ±10%——源数据错误高概率，修复留专项刀）** → **600165 三源对照翻案·真实特殊交易日（B054，D82/E033——东财 hist + 新浪 daily 独立确认库内行逐字段一致（-26.24% 一字板真实成交 + 次日 ±5% ST 节奏 + 股本 +7%）⇒ D81「数据错误」翻案，数据面零变更；gate 涨跌停物理约束 suspect 防线落地（主板 ±10.5% 容差——待审非拒绝），tests/data -k d82 5/5 首跑绿）** → **synth/live α 生产化·服务端重算（B055，D83/E034——rank 端点 body ⛔ 传 α 废止，α = 各盘等权 sharpe（_recompute_metrics 同构）+ probes 注册口径（alpha_scan.py：synth_snapshot 合成盘 + live_scan 窗口注册）+ live_store 生产注入；生产实测 rank 200 对照 audit MATCH 双 True；附 _load_snapshot audit 双形态兼容修复（B043 重产版嵌套 leak_scan——503 咬点暴露）+ tests/api 全文件 23/23 变更重验）** → **gate 涨跌停段位扩展·创业板/科创板 ±20%（B056，D84/E035——`_LIMIT_BY_BOARD` 段位→阈值映射（主板 ±10.5% + 创业板 300/301/302/科创板 688/689 ±20.5%——suspect 待审非拒绝语义不变）；库内存量抽验 64 只：超 ±20.5% 7 行 = deep_scan 已覆盖面零新增命中（全落已解释除权日）；-k d84 3/3 首跑绿）** → **deep_scan 深检扩展·物理约束全库面 + OHLC 自洽复验（B057，D85/E036——`physical_limit`（CN 段位独立实现 ⛔ import gate 同错：pl_off 4 行候选——000551/000615/000691 新暴露（21% 阈值漏掉的 10.5~21% 区间价值实证）+ 600165 已解释；US ⛔ 检查）+ `ohlc_bad` 全库复验（CN+US 零违例——K016 修复历史对照）；jump 面 12/11/1 口径冻结验证一致）** → **三行 pl_off 候选四面独立源对照复核（B058，D86/E037——东财 hist + 新浪 daily K 线双源与库内行逐字段一致 ⇒ 000551/000615/000691 全部真实交易数据数据面零变更；000691 = 600165 同款特殊交易日形态（停牌→复牌 -18.68% 一字板 + ST 5% 节奏——D82 先例）；000551/000615 除权缺记录候选——分红补录留续刀（fhps_em 不可用））** → **000551 除权缺记录 actions 补录（B059，D87/E038——baostock query_dividend_data 2025 年报期 dividOperateDate=2025-07-04 精确命中（10转2派1——0.1/0.2——D79 映射 split_ratio=1.2）+ 除权参考价验证 (12.90-0.10)/1.2 = 10.6667 ⇒ 实际跌幅 -1.3% 物理合理 + actions 466→468 + deep_scan 重跑 pl_off 4→3（000551 转入 on——000615 零记录候选维持））** → **000615 双源分红接口零记录实证（B060，D88/E039——东财 fhps_em 修正调用（int→str date + 列名动态匹配）20250630/20241231 两期均无记录 + baostock 零记录 = 双源零记录实锤——候选维持人工查证留用户（⛔ 事件性质不臆断）；fhps_em 调用形态缺陷三轮注记）** → **舆情开关一期骨架落地（B061，D89/E040——packages/sentiment 开关模块（sentiment_enabled 恒 False——false-only 关路径现状全通）+ blind_snapshot snapshot/audit 双记录 sentiment_enabled（加键向后兼容——消费方静态审查零破坏）+ tests/sentiment -k sentiment 3/3 首跑绿；B048 四期路线图首期兑现——真水快照重产留二期）** → **舆情二期立项裁决·LIVE 舆情源选型（B062，D90/E041——ak.stock_news_em 可用实锤（600519/000615 双股探测 rows=10/10——发布时间 = 当天实时流）⇒ 二期 LIVE 源选型定案；范围三件套（news.py 适配器 ⛔ 前视过滤 + 前视偏差教学关 + 真水重产）实施留 B063；⚠ 意外线索：000615 新闻自证「*ST美谷」（2026-11 时点 ST 实锤——特殊交易日查证强线索）** → **舆情二期实现·三件套落地（B063，D91/E042——sentiment/news.py 适配器（列名动态映射钉住 + filter_lookahead 前视过滤纯函数——D89 预埋红线兑现）+ levels/checks 关 11 机检（独立对照 ⛔ import 适配器同错）+ teaching_demo 20 场景 ALL-SCENARIOS-MATCH + 真水重产 S2026Q1 新目录既有键逐字节一致 + sentiment_enabled: False 实测；test_news.py 5/5 首跑绿）** → **舆情三期·SYNTH 事件驱动舆情生成落地（B064，D92/E043——sentiment/events.py 事件生成器（gen_events 确定性 ±[0.03,0.08] + apply_events 纯函数 OHLC 自洽）+ generate events=None 默认路径逐字节零变更（⛔ D53 闸门防线——事件耦合只在显式注入时生效——闸门校准不动）+ test_events.py 5/5 首跑绿；sentiment_enabled 恒 False 不变——生产开启留四期后用户决策）** → **舆情四期·BLIND 舆情抽象化落地（B065，D93/E044——sentiment/blind.py abstract_for_blind 门控入口（false-only ⇒ []——D89 延续）+ _map_signals 映射核心纯函数（真实 symbol/日期 → rand_id/rel_idx——secret_map 只用于映射过程 ⛔ 出现在输出——未知 raise——G049 家族精神）+ blind_snapshot snapshot/audit 双记录 sentiment_signals: [] + test_blind_abstract.py 7/7 首跑绿（输出无泄漏 I6 检查）；对象 = LIVE 舆情信号（三期 SYNTH day_idx 不同日历 ⛔ 混用）——**D75f 四期全落里程碑）** → **三行特殊交易日事件性质公告定案（B066，D94/E045——用户授权查证：ak.stock_notice_report 停牌日探测——600165 = 宁科生物/*ST宁科 重整转增除权日（12-10 重整转增 + 除权参考价专项意见公告——除权日涨跌停不适用——股本 +7% 吻合）+ 000691 = 亚太实业/*ST亚太 重整执行完毕复牌首日（12-31 重整执行完毕公告——D86 形态闭环）+ 000615 = *ST美谷 停牌复牌首日（12-26 停牌公告——D90 ST 线索证实）——三股全部 *ST 重整相关，D82/D86 形态族判断全闭环；600165 特殊除权公式 ⛔ D79 不适用——补录留专项评估）** → **银行板块扩容落地（B067，D95/E046——全量成分 42 只（5 已有 + 37 扩容——CN_A 517 → 554）+ bank_expand.py 新管道（baostock 2y 拉取 18,130 行零 error——gate suspect 2 行率 0.011% 无事故）+ 601128/603323 两行除权候选当场闭环（分红一发命中 + 除权参考价验证第四/五例 + actions 468→472 + pl_off 5→3）+ 库内 284,260 bars（CN_A 554 只对齐 11-10 口径）；BLIND 快照 ⛔ 重产——新银行股只影响未来赛季生成）** → **银行贷款功能分期路线图立项（B068，D96——用户拍板「不仅是银行板块，而且是银行贷款」——四期分期（一期 kernel 贷款账户骨架/二期 API 端点接线/三期贷款风险教学关/四期前端贷款面板——B048 舆情四期同款先例——各期独立 D 裁决）+ 推荐参数（日息 0.05%/杠杆 ≤ 2x/强平线 30%/单利/双盘同构——⛔ 用户拍板项数值可调）；纯文档刀 ⛔ 本刀只落档不实施——实施留用户拍板参数后开工）** → **银行贷款一期·kernel 贷款账户骨架落地（B069，D97/E047——kernel/loan.py 新模块（DAILY_RATE 0.05%/BORROW_LIMIT 100 万/MARGIN_CALL_RATIO 0.30 三常量参数钉 ⛔ 漂移 + apply_borrow 累计额度显式拒绝 + apply_repay 利息优先两融惯例 + accrue_interest 单利只对本金 + margin_ratio（负债 0 ⇒ None）+ check_margin_call——⛔ 执行强平留二期结算面）+ AccountState 加 loan_principal/loan_interest_accrued Decimal 原生字段（默认 ZERO 尾部追加向后兼容——现有构造零破坏）+ test_loan.py 6/6 首跑绿（六场景——首跑咬错 2 处用例预期即修实现零变更）；参数定案钉死（D96 推荐转定案））** → **银行贷款二期·API 端点接线落地（B070，D98/E048——api_models.db 加 loans 表（freeze sqlite3 惯例同构——_DDL executescript 双语句修复）+ POST /loan/borrow、/loan/repay 端点（kernel.loan 复用 ⛔ 第二套口径——负债账本语义 cash 占位 bypass + len==4 分支自带 body 解析）+ settle 贷款利息结算接线（服务端权威计息 D71/D72/D83 同族）+ 强平检查收缩注记（需完整 AccountState nav——留三期/四期整合 ⛔ 假接线）+ test_loan_* 6 用例 6/6 首跑绿 + tests/api 全文件 29/29 变更重验——首跑咬错三根因逐一剥洋葱修复（body UnboundLocalError + executescript 双语句 + 断言精度尾零——诊断脚本 stderr 直出定位法 ⛔ 猜测））** → **银行贷款三期·贷款风险教学关落地（B071，D99/E049——levels/checks.py 关 12 机检 check_12_loan_risk（独立实现 ⛔ import kernel.loan 同错——threshold 显式传参教学面数值显式 ⛔ 魔法数）+ LEVELS 注册 12 + teaching_demo 场景对（loan-margin-healthy/call-triggered）——**audit 重生成 20→22 场景 ALL-SCENARIOS-MATCH** + test_loan.py check_12 用例 -k check_12 1/1 首跑绿——D96 三期兑现）** → **银行贷款四期·前端贷款面板落地（B072，D100/E050——apps/web 贷款面板（renderLoan 区块——负债账本维度 principal/accrued/额度进度 + postJson secret 交互——⛔ 本地演示口径 ⛔ 生产 + file 模式 ⛔ 假交互禁用 + 强平仪表 ⛔ 假接线——D98 收缩注记延续）+ api/server.py GET /loan 读端点（⛔ secret 快照同款公开——无行零贷默认）+ tsc 编译 PASS（strict 零错误——npx tsc 假包陷阱注记）+ test_loan_get_* 两用例 2/2 首跑绿 + tests/api 全文件 31/31 变更重验——**D96 四期全落里程碑**（贷款线机制闭环，生产接入决策留用户）——D 号破百**）** → **舆情开关设置化落地（B073，D101/E051——D94 用户拍板「交由用户在设置中选择」兑现——sentiment_enabled 设置驱动（data/sentiment_config.json {"enabled": bool}——gitignored——缺省 False 现状零破坏——解析失败/形态非 bool raise ⛔ 静默照收——K016 家族）+ blind.py abstract_for_blind config_path kwarg 透传 + test_sentiment_cfg.py 7/7 首跑绿（开启态实测——B061 false-only 下机制本体直测演进）+ tests/sentiment 全文件 27/27 重验）** → **贷款账户状态整合一期落地（B074，D102/E052——D98/D100 收缩注记汇总兑现：api_models.db 加 account_states 表（AccountState 持久化——cash/positions JSON/loan 字段）+ _load_account/_save_account helper（无行默认初始态 cash 100 万）+ loans 端点真联动（cash 真联动 ✓——D98 占位 bypass 收缩注记兑现——repay cash 约束真生效——response 加 cash 字段）+ settle 强平检查接线（margin_call 警告字段——⛔ 自动强平执行留交易端点后）+ GET /season/{sid}/account 读端点 + loans 表退役裁决（读写全改 account_states——⛔ 双写漂移——表结构保留 ⛔ DROP）+ tests/api 四新用例首跑绿 + 全文件 35/35 重验；**完整强平（含持仓变现）= 交易端点实现后**——交易端点立项留候选）**。
3. 下一刀候选：A = **B085 两件刀已落（D119/D120——北交所全量扩容·限流受阻落账 + 限速改造就绪（K013 第三次实证——东财 push2 限流——time.sleep(1.5) 逐只间隔——管道串行纪律实证（DuckDB 锁冲突——work/00 line 85 正中）——**全量重试留下一刀开头**——零拉取零入库差集防御无副作用）+ 舆情信号源接线骨架·正面实证达成（D115 链条终点——**sentiment_signals 真实映射信号进快照**——I6 双重验证——None 骨架零变更 + 显式注入双形态——S2026Q1 盲窗口含北交所 17 只——B067 兑现实证））**；B = 北交所全量扩容重试（限速管道就绪——K013 限流解除后——开头执行）；C = 用户自提新功能线（⛔ 禁自选——队列仅余全量重试）。⚠ 数据面深检扩展候选已自动闭环清零（600165/000691 已解释 + 000551 已补录 + 000615 人工查证留用户）。⚠ 后期开发队列：⚠ 后期开发队列：舆情开关四期分期（D75f——用户拍板追加）。⚠ 已关闭 Q：赛季窗口语义（D75c 保持现状）；O2 配额（D75d 实物为准 517）；React/Vite（D75e 维持 vanilla TS）；舆情（D75f 后期开发）。⚠ 注记：B050 收口时候选行漏更（滞留 B049 版），B051 补更。

---

## 证据口径

文档里所有外部数字都标了来源与两态：`已核`（取到一手页面正文并逐字读到）/ `待现读`（只有搜索摘要，一手页被 403 或 JS 渲染挡住）。**⛔ 把 `待现读` 当事实引用。** `已核` 也仅表示读到了页面，⛔ 表示实测过 API 行为 —— 实测在 M0。