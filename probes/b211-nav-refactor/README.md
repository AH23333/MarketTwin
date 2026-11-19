# probes/b211-nav-refactor —— B211 导航重构批（14-tab → 5+1 页）走查留档

- 批次：B211 / D218 / G114（LF 结构大件批序一——卷 09 §1 IA 归并：6 顶级页 + 页内二级页签 + 帮助浮层）
- 走查日期：2026-11-19；结果：**20/20 全绿**（walk_b211.txt）；零 pageerror

## 走查环境

- serve 栈：`b211_serve.py`（temp deveco 留盘复用制——b210_serve.py 复制改名）：合成 LIVE DuckDB（两标的 × 5 日）+ 空 api_models + b028 盲盘快照拷贝 + 静态 web；walk 必带 `?src=api&port={api_port}`
- 走查脚本：`b211_walk.py`——fresh context 注册用户路径（时戳防撞）

## 20 检清单

| # | 检 | 结果 |
|---|---|---|
| 1 | 注册并进入（自动登录） | PASS |
| 2 | 6 页签序（卷09 IA：🏠赛季总览\|⚡交易\|🏆排行\|👤我的\|🧪实验室\|🔧管理区） | PASS |
| 3 | p-help 撤（零顶级 data-panel + 零 p-help section） | PASS |
| 4 | api 落地交易页（B201/C3 缺省 p-trade） | PASS |
| 5 | 交易页渲染 + 二级条隐藏（单面板页） | PASS |
| 6 | 帮助浮层开（「玩法与模式」撤 tab 后顶栏常驻形态） | PASS |
| 7 | 帮助浮层关 | PASS |
| 8 | 赛季总览二级 2 枚（双盘行情\|盲盘揭示） | PASS |
| 9 | 缺省面板 = 双盘行情 | PASS |
| 10 | 二级切盲盘揭示（p-reveal 渲染 + 二级选中） | PASS |
| 11 | 我的二级 4 枚（我的账户\|两融借款\|账号\|教学关） | PASS |
| 12 | 缺省面板 = 我的账户 | PASS |
| 13 | 二级切账号（p-auth 渲染） | PASS |
| 14 | 实验室二级 2 枚（策略工作台\|ML 实验室——T1 前缀撤） | PASS |
| 15 | 缺省面板 = 策略工作台 | PASS |
| 16 | 管理区二级 3 枚（游戏主控台\|数据健康\|生成器说明书） | PASS |
| 17 | 缺省面板 = 游戏主控台（入季钮在位） | PASS |
| 18 | 键盘 → 切页（home → trade） | PASS |
| 19 | 任务卡「去账号 →」在位 + mt:goto-tab 落「我的 · 账号」（顶级页 + 二级页签双激活） | PASS |
| 20 | 零 pageerror | PASS |

## 截图

- shots/b211_help_overlay.png —— 帮助浮层（宽体 modal + sticky 关闭）
- shots/b211_home_subtabs.png —— 赛季总览页二级条（2 枚）
- shots/b211_me_subtabs.png —— 我的页二级条（4 枚）
- shots/b211_quest_goto.png —— 任务卡 goto 落「我的 · 账号」终态
