// src/panels.ts —— 面板 barrel（B219/D225 拆分批：原 3300+ 行单文件 → core + 7 域模块）。
// 域模块：panels-overview（总览+三盘曲线）/ market（双盘行情+盲盘揭示）/ trade（交易台+对照卡）/
// me（账户+两融+账号）/ teach（教学关+知识角）/ lab（策略工作台+ML+生成器说明书）/
// admin（主控台+结算排名+数据健康+帮助内容）——共享态与助手单点在 panels-core.ts（S 对象）。
// 本文件只做转出（main.ts import 面零改——路由键即契约延续）。
// 纪律延续：⛔ 假接线（数据不可得 ⇒ 显式空态）；⛔ 前端第二套净值/收益口径；⛔ I6 泄漏。

export { seasonLabel, resetPanelsCache, USERNAME_RE_FRONTEND } from "./panels-core.js";
export { renderOverview } from "./panels-overview.js";
export { renderMarket, renderReveal } from "./panels-market.js";
export { renderTrade, refreshTwin } from "./panels-trade.js";
export { renderAccount, renderLoan, renderAuth } from "./panels-me.js";
export { renderTeaching } from "./panels-teach.js";
export { renderManual, renderBacktest, renderML } from "./panels-lab.js";
export { renderSettle, renderLeaderboard, renderGameConsole, renderHealth, helpHTML } from "./panels-admin.js";
