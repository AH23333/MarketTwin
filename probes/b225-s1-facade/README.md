# B225 S1 门面四件走查（b225-s1-facade）

卷 12 游戏性走查 + 卷 13 静态三面审查 S1 工作单的端到端裁决批：G-01 / G-02 / G-03 / M-01。
pytest 棘轮 = `tests/api/test_g127_s1_facade.py`（六臂静态钉）；本目录 = 动态走查原始记录（隔离演示树，零污染真实 S2026Q4）。

## 底座（隔离演示树配方——b206/b211 同族）

- 合成 LIVE DuckDB：3000001（10/11/12）× 3000002（20/22/25）× 2026-01-05/06/07，齐格非退化。
- 空 api_models + 开季 S2026Q4（events off）+ 种 3 momentum bot（排行榜非空）。
- serve 线程先起再开季（b206 坑防 1）；静态 = `apps/web` emit 产物；`?src=api&port=N`。
- 脚本（temp 非 git）：`b225_serve.py` / `b225_walk.py` / `b225_diag*.py`（%TEMP%\deveco）。

## 结果 15/15（walk_output.txt 全文）

| 项 | 判据 | 实测 |
|---|---|---|
| M-01 | 390×844 整页零横拖 + hud-short 可见 / hud-long 藏 | scrollWidth=390；`净值 100.0万 · 余 358 天` |
| G-01 | 点「排行」即见名单 + 游客名次卡 + 二级双页签 | 3 bot 行；「我的名次」游客分支；排行榜 \| 盲池分位 · 结算 |
| G-02 | LIVE 首请 500（route 注入）⇒ 2s 自动重试 ⇒ 曲线渲染 | requests=2；canvas 在位；图例「真实盘 LIVE」 |
| G-03 | 游客首单回执卡非 hidden、在视口、3 秒可见保障 | `#fill-receipt` 可见含「成交回执/100 股」；y=509 |
| 全局 | 零 pageerror | ✓ |

## G-03 走查实锤出真 bug：spotlight 抢滚（当场修）

- 现象：`receipt.scrollIntoView` 执行了，但终态回执 y=1079 出视口（scrollY=0）。
- 归因（`diag_scroll_forensics.txt`，scrollIntoView 全监听）：t=595ms 回执滚进视口 →
  t=610ms **first-fill 触发引导新步骤「点『我的』」，spotlightShow 的
  `target.scrollIntoView({block:"center", behavior:"smooth"})` 15ms 内把窗口抢滚回页签** →
  回执顶出视口。B199 引导链击穿 G-03 首胜 3 秒可见保障——静态静读不可见，唯走查可裁决。
- 修（main.ts 三点，G127 臂③/⑥钉）：`receiptGraceUntil = performance.now() + 3200`
  （mt:first-fill 置位）；窗内 `syncSpotlight` 让位（mask 同撤——回执不被压暗）；
  `setTimeout(refreshGuide, 3300)` 窗尽接力亮注册步骤（⛔ 引导断线）。
- 复走查：15/15 全绿（回执 y=509 稳在视口）。

## 卷 12 G-03「receiptArea 伪空」疑云定案

- hidden 元素 `inner_text` 恒空 = 探针伪空实锤（回执卡本体始终在渲染）。
- `#trade-status` 成功路径清空 = 设计（成功走回执卡 ⛔ status-line 双通道）。

## shots/

- `b225_m01_topbar_390.png`：390×844 顶栏换行 + hud-short。
- `b225_g01_leaderboard.png`：排行门面（3 bot + 游客名次卡 + 双页签）。
- `b225_g02_tri_curve_retry.png`：500 自愈后三盘曲线（LIVE 渲染）。
- `b225_g03_first_fill_receipt.png`：游客首胜回执卡在视口。
