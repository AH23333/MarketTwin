# probes/b205-position-pnl · B205 持仓盈亏批 UI 目检 + 并发锤证据（2026-11-19）

## 缺陷两层（UI 目检咬出，当场修）

1. **前端消费路径喂缓存缺口（D211① 延伸）**：renderAccount/renderSide 只读 quotesCache 不拉数 ⇒ ⟳-账户页、买入回执后三列恒「—」。
   修法：renderAccount 表构建前 `await ensureQuotes()`；renderSide async 化自喂（act/adv/首渲三调用点 await）——G107⑥ 臂固化（`await ensureQuotes()` 出现 ≥3）。
2. **服务端 Store 线程安全缺陷（K027/D212）**：浏览器 boot 并发拉 /data/health + /data/bars + /data/quotes ⇒ `Store` 单 DuckDB 连接跨线程 execute 交错 ⇒
   `Resource In Use Error: connection is busy with another call; it refuses` ⇒ GET 手柄 except 归一 500（curl 单发恒 200——「瞬时抖动」假象；服务端无落盘）。
   并发锤锁前：data/health 500 **6/6**、bars 4/6、quotes 1/6。
   修法：Store 全 17 方法 `threading.RLock()` 串行化；锁后并发锤 **36/36 全 200**。G108 金丝雀棘轮（连接代理在场深度 ==1 正件 + `_NoLock` 拆锁变异臂「深度>1 或 busy 异常任一即咬」）。

## 走查四臂 6/6（b205c_walk.py——目检树 ports.json 动态读；walk_b205c.txt 原始记录）

- W1 交易台三列真实数：12.07 / 2,414.00 / +52.00 → shots/w1_trade_pnl.png
- W2 账号页同源同数 → shots/w2_account_pnl.png
- W3 ⟳-账户页后仍真数（层一修复验证）→ shots/w3_account_after_refresh.png
- W4a route-abort 行情中断 → 三列诚实「—」→ shots/w4a_trade_degraded.png
- W4b 中断解除后买入触发重渲恢复：12.07 / 3,621.00 / +78.00（失败不入缓存证明；selectTab 懒去重 ⛔ 重渲——重试须走买入动作路径）→ shots/w4b_trade_recovered.png
- W5 零 pageerror

## 验证总账

tsc --noEmit 0 + emit 同步；定向 store/G107/G106/G097 30 绿；全量 **764/764**（761 + G107⑥ + G108×2）。
走查器/并发锤脚本留存 temp deveco（b205c_walk.py / b205c_race.py——工具惯例位）。
