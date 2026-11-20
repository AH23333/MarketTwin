# probes/b228-l01-generator —— B228 走查留档（卷 13 L-01 结构生成器收口）

## 底座配方（temp，非 git）

- 基座脚本：`%TEMP%\deveco\b228_walk_serve.py`（b227 同族配方）——fresh `b228_tree\`（api.db 干净树 ⇒ SEASON 缺省回退 S2026Q1）+ LIVE 双标的三日 bar + `b228-walk/synth_snapshot.json`（**S2026Q1 合成盘 6 日 × 2 标的全格**——runner.px_matrix 口径：symbol_id/ts/close、正价、≥2 ts；生成器回测端到端数据面）+ `make_server`（secret=`witness-b228`）+ `http.server`（web 静态 emit）+ `b228_ports.json`。
- 走查脚本：`%TEMP%\deveco\b228_walk.py`（playwright）——游客直进 → 实验室「策略工作台」→ 生成器各态 → 管理区口令 → 回测端到端 → 帮助面。
- 入口 URL：`?src=api&port=<api>`（api 模式解锁回测交互）。

## 结果

18/18 全绿（两跑达成；详见 `walk_output.txt`）：

| # | 断言 | 判据 |
|---|------|------|
| 1 | 生成器卡题头 | 「结构生成器（下拉选算子，自动搭树）」卡在位 |
| 2 | 副题生成器主路径 | 「结构生成器搭树回测…」+ 「积木回测」清零 |
| 3 | 六算子下拉 | returns/sma/ema/stdev/cs_rank/close 恰序 |
| 4 | 下拉人话 label | 动量/波动率等中文 label 在位 |
| 5 | cs_rank 参数框禁用 | syncGen 无参算子 disable |
| 6 | ema 参数框恢复 | 切回有参算子 enable + 缺省 5 回填 |
| 7 | k=0 拒生成 toast | 正整数闸「持仓数 k 须为正整数」 |
| 8 | 生成树形态 | top_k 根 / returns n=4 / k=3 / rp=7 / close 叶三键 |
| 9 | 生成树缩进可读 | `JSON.stringify(tree, null, 2)` |
| 10 | 生成 toast | 「已生成 top_k 策略树（信号 = returns）」 |
| 11 | 示例树按钮保留 | 「填入示例树（动量 top_k）」回填 SAMPLE_DSL |
| 12 | cs_rank 无参生成 | `{op:cs_rank, args:[close], params:{}}` |
| 13 | 回测指标卡 | SHARPE/CUM_RET/MAX_DD 卡（card big 键大写） |
| 14 | 试验 N 记账卡 | 「试验 N · 服务端记账」 |
| 15 | 回测完成 toast | 「回测完成——试验 N = 3（记账已落）」 |
| 16 | 帮助面新措辞 | 「下拉选算子自动搭树（结构生成器）」 |
| 17 | 帮助面旧宣传清零 | 「白名单积木」= 0 |
| 18 | 全局零 pageerror | 走查全程无 JS 错误 |

## 走查口径修正（两处——均走查脚本口径，零产品咬点）

1. **`#p-backtest .panel-head .hint` strict mode violation**：panel-head 内有多枚 `.hint`（副题/校验提示/注册表提示）——locator 加 `.first` 取副题。
2. **回测指标卡断言大小写**：`card(k, v, x, big=true)` 大卡键名大写渲染（DOM 实况 `SHARPE`/`CUM_RET`/`MAX_DD`，源键 `sharpe`/`cum_ret`/`max_dd`）——断言改按渲染面大写。
3. **「生成树形态」步漏选回 returns**：syncGen 测试步停在某算子，后续步显式 `select_option("returns")` 再填参（走查状态泄漏，非产品问题）。

## shots 索引

- `shots/b228_l01_generator_card.png`——生成器卡全貌（下拉/参数/k/rp/按钮）。
- `shots/b228_l01_generated_tree.png`——生成树填入编辑器实况（缩进 JSON）。
- `shots/b228_l01_backtest_run.png`——cs_rank 树回测端到端（指标卡 + 试验 N 记账）。
- `shots/b228_l01_help.png`——帮助面「结构生成器」新措辞。

## 关联

- L-01 定义：`docs/loomy-found/13-静态三面审查.md:11`（承诺积木、交付 JSON textarea——名实不符）；复验 `docs/loomy-found/24-回看全视图串检.md:25-27` 维持原判。
- 棘轮：`tests/api/test_g130_l01_structure_generator.py`（六臂——① UI ② 树形态 ③ 帮助面 ④ 副题 ⑤ 旧路径 ⑥ js 产物）。
- 用户拍板③：结构生成器单独批（退一步修法——下拉选算子→自动填树 + 帮助面「积木」措辞改实；非完整积木拖拽）。
