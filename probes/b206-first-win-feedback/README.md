# probes/b206-first-win —— B206 首胜反馈批（C4①+W15+W9）UI 目检留档（2026-11-19）

## 判据（design_review_b199 C4 + report_b199 W9/W15）
- **C4①+W15 成交回执卡**：tradeReceipt 从 status-line 一行小灰字「成交：100股@11.76（费 5.27）」
  升级为回执卡——方向色块（买红卖绿 A 股惯例，btn-buy/btn-sell 同源 --ch-up/--ch-down）
  + 逐笔成交明细（量 @ 价 + 成交额）+ **费用分项**（服务端 trade/advance fills 序列化 B206
  additive 三键：commission/stamp_tax/transfer_fee——costs_total 权威合计不变；旧响应缺键
  ⇒ 「费用合计：」单行如实降级）+ 拒单/挂单/⚡事件/无事发生面保留（G103 判据零漂移）
  + 脚（现金 → 净值）+「去持仓看 ↓」锚链（#trade-positions——renderSide 持仓表头，scrollIntoView）。
- **W9 入季可见反馈**：console join 成功即渲「✅ 入季成功」确认卡（joinConfirm 模块态——
  mt:joined → refreshAfterIdentity 重建后 renderConsole 起手复渲，反馈在屏 ⛔ 只在 toast 里）；
  文案双态（首次「初始资金 … 已到账」/ 幂等「此前已入季——初始资金未重复发放」——「幂等」
  玩家面禁词 G097 咬出即清）+ CTA「去交易台开第一单 →」（panels ⛔ import main——跨模块切 tab
  走 mt:goto-tab 事件）。

## 走查 22/22（b206_walk.py——目检树 ports.json 动态读；walk_b206.txt 原始记录）
- C4① buy 臂：`fill-receipt-buy` + 徽「买入」+ 100 股 @ 11.00（信号 01-05 ⇒ 次日 01-06 开盘成交）
  + 费用分项逐位（佣金 5.00 · 印花税 0.00 · 过户费 0.01（合计 5.01）——佣金 5 元下限 G012 实测）
  + 脚（现金 998,894.99 → 净值 999,994.99）→ shots/b206_receipt_buy.png
- C4① 卖臂：`fill-receipt-sell` + 徽「卖出」+ 100 股 @ 13.00（01-06 仓 T+1 解锁后信号 01-08 ⇒ 01-09 成交）
  + 印花税单边 0.65（合计 5.66）+ 脚（现金 1,000,189.33 → 净值 1,000,189.33）→ shots/b206_receipt_sell.png
- 锚链臂：「去持仓看 ↓」点击 → #trade-positions 入视口（y=443 < vh=960）
- advance 臂：徽「推进撮合」+ 无事发生显式化保留
- W9 臂：零凭证 → 账号注册并登录 → 主控台「当前玩家入季」→ 确认卡在屏
  （「walkb206 已入季 S2026Q1——初始资金 1000000 已到账」）→ shots/b206_join_card.png
- CTA 臂：卡内「去交易台开第一单 →」→ p-trade aria-selected=true（mt:goto-tab → selectTab）
- 幂等臂：再入季 → 卡面切「此前已入季——初始资金未重复发放」
- 零 pageerror / 零 console.error

## 走查坑两枚（temp 留档脚本 b206_serve.py / b206_walk.py——非 git）
1. **serve_forever 前发开季请求即挂死**（ThreadingHTTPServer 未 serve 先 urlopen——10s 超时树死）：
   修 = serve 线程先起、主线程再开季。
2. **T+1 锁仓走查序**：同信号日买入即卖必拒单（avail_qty=0——sell 臂无 fill 断言全红）；
   修 = buy 信号 01-05（01-06 成交）→ sell 信号 01-08（01-09 成交，仓已解锁）。
   另：树状态跨 walk 累积（同 mvp 账户残仓撞断言）——断言前重启树取净态。

## 验证总账
tsc --noEmit RC 0 + emit 同步；G109 定向 5/5 首跑一次绿（中途 G097 咬「幂等」玩家面禁词即清）；
相邻棘轮 30/30（G101/G102/G103/G104/G106/G107 + G109）；fill 断言面 API 87/87；
全量 **769/769**（764 + G109×5）。
