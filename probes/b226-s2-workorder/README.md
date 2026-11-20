# B226 S2 工作单四件走查（b226-s2-workorder）

卷 12 游戏性走查 + 卷 13 静态三面审查 S2 工作单的端到端裁决批：G-04 / G-07 / M-02 / M-03。
pytest 棘轮 = `tests/api/test_g128_s2_work_order.py`（六臂静态钉 + srv 实跑语义臂）；本目录 = 动态走查原始记录（隔离演示树，零污染真实 S2026Q4）。

## 底座（隔离演示树配方——b206/b225 同族 + 盲盘快照手植 + 双静态服务）

- 合成 LIVE DuckDB：3000001（10/11/12）× 3000002（20/22/25）× 2026-01-05/06/07，齐格非退化。
- **手植 S2026Q4 盲盘快照**：`obfuscate.py` 真混淆（rand_id 马甲 + B-xxxx 揭示日）+ `reveal_schedule` 5 条
  + `audit.json {"leak_clean": true}`（`_load_snapshot` 两形态等价读数实证——leak_clean / leak_scan.clean 任一过检）。
- 空 api_models + 开季 S2026Q4（events off）+ 种 3 momentum bot。
- **双静态服务**：api 模式 = `apps/web` emit 产物（`?src=api&port=N`）；file 模式 = filetree 拷贝树
  （apps/web 静态件 + `snapshot.json` 同源拷贝）——「HTTP 静态无 ?src=api」数据源口径
  （真 file:// 协议 fetch 被 Chromium 拦——卷 13 :6123 方法论同构，非产品缺陷）。
- serve 重启后才取新 emit（filetree 树 serve 启动时快照——emit 变更后必须重启 serve）。
- 脚本（temp 非 git）：`b226_serve.py` / `b226_walk.py`（%TEMP%\deveco）。

## 结果 21/21（walk_output.txt 全文）

| 项 | 判据 | 实测 |
|---|---|---|
| G-07 | 首访开盒条在场（⛔ B210 全量静默播种 hasBox=false） | hasBox: true；恰 1 张「🔒 第 3 日」 |
| G-07 | 盒内物 = 当日马甲涨跌榜（卷 14 换物 ⛔ 全池均值独占） | 🎭 rows=2/4 + 摘要行（高/低/收 + 量） |
| G-07 | 调度表挂载 + 状态列 + 标题 + QA 撤屏 | rows=5（3 已解锁 ✓ + 2 🔒 待解锁）；无 ⚠ |
| G-04 | 游客首单成交回执 + /account additive avail_qty | avail_qty=0；交易台「0（锁定）」/我的「0 🔒」两面同真值 |
| M-02 | 390 视口溢出 + ::after 常驻 + at-end 淡出 | scrollWidth=628>390；content='""'；opacity 1→0 |
| M-03 | file 模式落地 p-market + 盲盘行情装载 + 页签归位 | p-market visible；rows=2 rand_id；aria='true' |
| 全局 | 零 pageerror（四场景） | ✓ |

## 走查咬点一：调度表孤儿（存量真 bug 当场修）

- 首跑 19/21：G-07 调度表 rows=0——`tblWrap` 建而未挂（`host.append(tblWrap)` 缺失）。
- HEAD 现读同缺：**B111 起整表 ⛔ 上屏**（非本批引入——「揭示调度」对玩家从未可见，静态静读不可见唯走查可裁决）。
- 修：panel-head 块后 `host.append(tblWrap);` 一行 + G128 needle 钉（`host.append(tblWrap)`）。
- 复跑 21/21 全绿。

## 走查咬点二：持仓高亮死支撤除（走查前现读发现）

- 开盒「（你持有）」标记结构性不可达：玩家持仓 = LIVE 真名（/trade 报价 D103），movers.rid = 马甲
  rand_id；真名↔马甲映射 = 服务端 secret（I6 ⛔ 序列化）⇒ `held.has(mv.rid)` 恒 false 永不亮。
- 撤：held 集 + api.account() fetch + unbox-held span + `.unbox-held` 样式；G128 负断言三连钉
  （「（你持有）」/unbox-held/api.account() 不在 seg+css）——诚实缺席 ⛔ 永不亮的假高亮。

## 卷 13 M-02/M-03 误报关案口径

- M-02 `fadeHint:false` = 伪元素探针误报（::after 非 DOM 节点 querySelector 恒 null）——实测 390px
  溢出 + content '""' + 未滚尽 opacity 1 + 滚到尾 at-end opacity 0 全链在位。
- M-03「总览死页」= 旧拷贝疑云——file 模式 = HTTP 静态无 ?src=api（真 file:// fetch 被 Chromium 拦），
  实测落地 p-market 可玩面 + 盲盘行情 2 行 rand_id 装载 + page-home aria-selected。

## shots/

- `b226_g07_unbox.png`：首访开盒条（1 张锁卡 + 🎭 涨跌榜 + 调度表 5 行 + 状态列）。
- `b226_g04_avail_locked.png`：可卖列两面同真值（交易台「0（锁定）」/我的「0 🔒」）。
- `b226_m02_fade_390.png`：390×844 页签溢出渐隐（scrollWidth 628 > clientWidth 390）。
- `b226_m03_file_market.png`：file 模式落地 p-market（盲盘行情 rand_id 行）。
