# probes/b210-game-feel —— 游戏感增强批（C11+C27+C10）走查留档

- 批次：B210 / D217 / G113（design_review_b199 候选池 C11 成就通知 + C27 盲盘揭示开箱 + C10 音效——用户批设计稿三件）
- 走查日期：2026-11-19；结果：**13/13 全绿**（walk_b210.txt）+ 零 pageerror

## 走查环境

- serve 树：`b210_serve.py`（temp deveco 留盘复用）——合成 LIVE DuckDB（两标的 × 5 日，2026-01-05..09）+ 空 api_models + b028 盲盘快照拷贝（23 日 blind_bars——reveal 开箱面数据源）+ 静态 web
- 走查脚本：`b210_walk.py`——fresh context 注册用户路径（时戳防撞）；walk 必带 `?src=api&port={api_port}`

## 13 检清单

| # | 检 | 结果 |
|---|---|---|
| 1 | 注册并进入（自动登录 + 空成就集播种——doEntryLogin 路径） | PASS |
| 2 | 当前玩家入季（token 免口令） | PASS |
| 3 | 首单成交回执（信号日缺省 01-08 → 次日 01-09 开盘成交） | PASS |
| 4 | C11 成就横幅：🏆 达成成就：赛季首笔交易 · S2026Q1（名称 = 服务端注册表单源） | PASS |
| 5 | C11 横幅点击跳档案（mt:goto-tab p-console 激活） | PASS |
| 6 | C10 默认开（🔊） | PASS |
| 7 | C10 静音（🔇 + mt.muted=1 持久） | PASS |
| 8 | C10 开回（🔊 往返） | PASS |
| 9 | C27 首访播种（无开箱条 ⛔ 轰炸；seen=23） | PASS |
| 10 | C11 重载零重复横幅（同枚只庆一次——seen 集去重） | PASS |
| 11 | C27 开箱条在位（📩 盲盘有 22 个新解锁交易日——点卡开箱；22 张覆盖卡） | PASS |
| 12 | C27 开箱揭幕（第 2 日全池摘要：高/低/收/量 + ▲ +0.58% 收盘较前日；seen=2 持久） | PASS |
| 13 | 零 pageerror | PASS |

## 截图

- shots/b210_ach_banner.png——成就横幅（首笔交易达成时刻）
- shots/b210_reveal_first_visit.png——盲盘首访（静默播种，无开箱条）
- shots/b210_unbox_open.png——开箱揭幕（首卡 .open 态 + 当日全池摘要卡）

## 静态棘轮

- tests/api/test_g113_game_feel_batch.py 四臂（成就通知链/开箱落位/音效模块与开关/样式与 toast 通道）
- G111 臂一计数扩展 8→9（B210/C27 开箱卡「收盘较前日」涨跌 pct 位 +1——与既有 8 处同判据同构 `arrowTxt(v, fmt.pct(v))`）
