# B227 S3 文案五刀走查（b227-s3-copy）

卷 12 游戏性走查 G-05/06/08/09 + 卷 13 静态三面审查 H-01「三盘对照」四处同改的端到端裁决批。
pytest 棘轮 = `tests/api/test_g129_s3_copy_batch.py`（六臂静态钉）；本目录 = 动态走查原始记录（隔离演示树，零污染真实 S2026Q4）。

## 底座（隔离演示树配方——b206/b225/b226 同族 + 两阶段单服务器）

- 合成 LIVE DuckDB（%TEMP%\deveco\b227_tree）：3000001（10/11/12）× 3000002（20/22/25）
  × 2026-01-05/06/07，齐格非退化。
- **两阶段单服务器**（无需双实例）：fresh api.db 零赛季起手——浏览器先走 H-01/G-08/G-06
  （空季 404 面）；随后交易面板买入**隐式开季**，走 G-05 推进语境臂。
- Store + make_server（secret="witness-b227"）+ http.server 静态（api=11714 / web=11715）。
- advance 无该日 bar = 挂单保留不 400（server.py 注释口径）——推进到无 bar 日仍 200 零成交，G-05 臂可行。
- 游客买入免注册：server player_id 缺省 MVP_ACCOUNT_ID（B226 srv 臂已证）；前端 sigDefault =
  库内最大交易日 −1 = 2026-01-06 → 次日 01-07 open 成交。
- 脚本（temp 非 git）：`b227_walk_serve.py` / `b227_walk.py`（%TEMP%\deveco）。

## 结果 21/21（walk_output.txt 全文）

| 项 | 判据 | 实测 |
|---|---|---|
| H-01 | entry-title / document.title / brand-sub 三盘对照 | 「三盘对照投资游戏」/「MarketTwin · 三盘对照」/「三盘对照投资游戏」 |
| G-08 | 轨可见 + step① + spotlight 指位 + tip ⛔复读全量 + 7.5s 自动收 + 轨常驻 | bubble=「买第一单的入口」；tip 指位化；8600ms 后隐藏；轨常驻唯一 |
| G-06 | 空季人话 + ⛔误诊面 | 「还没有开赛的赛季——管理员开赛后自动出现」 |
| G-05 | 买入回执前置 + 推进语境行 + 无事发生行 + toast 分叉 | 「你的市价单已在下单当时成交——推进只处理挂单（GTC/限价/止损）」+「推进完成：无挂单撮合（市价单在下单时已成交）」 |
| G-09 | rankBtn 去括注 + panelShell 平台重算 + help 术语 平台重算 + help ⛔双盘对照 | 三处全过；「双盘对照」零命中 |
| 全局 | 零 pageerror | ✓ |

## 走查口径修正两处（均走查脚本自身，零产品咬点）

- `button.btn-buy` strict mode violation：页面有「买入」+「买券还券」两个 .btn-buy——
  改 `get_by_role("button", name="买入", exact=True)` 精确锁定。
- help 术语表 `<details>` 折叠态：inner_text 不含隐藏文——先点开「点开看术语表」再断言
  （「（平台重算，非自报）」在折叠面内，首跑误红非产品缺陷）。

## shots/

- `b227_h01_entry.png`：开局页三盘对照品牌（entry-title + 游客按钮）。
- `b227_g08_rail_spotlight.png`：引导轨 step① + spotlight 指位气泡「买第一单的入口」。
- `b227_g06_hero_empty.png`：空季英雄区 404 分因人话。
- `b227_g05_advance_context.png`：推进回执语境行 + 无事发生 + toast 分叉。
- `b227_g09_settle.png`：结算面去括注（panelShell 平台重算）。
- `b227_g09_help.png`：帮助浮层术语表（details 展开——「（平台重算，非自报）」）。
