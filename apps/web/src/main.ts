// src/main.ts —— 应用装配入口。
// D68 数据源参数化、D100/D106 secret 内存态、⛔ 假接线纪律照旧；
// B087 前端体验刀：面板渲染编排、数据预检、主题即时换肤。

// 模块内扩展全局 Window 需 declare global 块（无 global 前缀的 interface 只在模块作用域生效）
declare global {
  interface Window { MarketTwin?: Record<string, unknown>; }
}

import { SRC, PORT, SEASON, api, getSecret, getAuthToken } from "./api.js";
import { el, toast, destroyAllCharts, repaintCharts } from "./ui.js";
import { applyTheme, getTheme, wireThemeSeg } from "./theme.js";
import {
  renderMarket, renderTrade, renderAccount, renderLoan,
  renderReveal, renderTeaching, renderSettle, renderManual, renderBacktest, renderGameConsole, renderHealth, renderAuth, helpHTML, seasonLabel,
  resetPanelsCache,
} from "./panels.js";

// ============================================================
// boot：预检 + 装配
// ============================================================
async function boot(): Promise<void> {
  chipWire();
  themeWire();
  panelWire();
  await preflight();
  await renderActive();        // 缺省 = market
  syncChip();                  // 快照已加载——chip 终态（seasonLabel · src，B111 去 1.5s 盲等变脸）
  maybeGuide();                // B174 新手引导：首访自动弹（localStorage 记忆——顶栏「指南」随时重开）
}

// ---------- 新手引导（B174/D185 体验反馈批——用户实测「对着一堆数字一头雾水」） ----------
const ONBOARD_KEY = "mt.onboarded.v1";

function showGuide(): void {
  document.getElementById("overlay-root")?.querySelector(".overlay.guide")?.remove();   // 防叠
  const overlay = el("div", { className: "overlay guide" });
  const modal = el("div", { className: "modal" });
  modal.append(el("h3", { text: "欢迎来到 MarketTwin · 双盘对照投资游戏" }));
  const steps: Array<[string, string]> = [
    ["① 填 secret（api 模式）", "到「交易台」顶部输入服务端 secret（起服控制台打印的那串）→「保存到本会话」。"],
    ["② 建玩家 · 开赛季", "推荐先去「账号」tab 注册/登录（登录后入季/下单/推进免 secret——D186）；再到「游戏主控台」点「开赛」（缺省 S2026Q1）——或在账号页直接注册档案并入季。"],
    ["③ 交易 · 推进", "回「交易台」：填 LIVE 代码/数量 → 买入/卖出；「推进挂单」按钮推进交易日，成交/拒单实时回执。"],
    ["④ 看成绩 · 进阶", "「我的账户」看持仓净值；「结算排名」看排行榜/段位/奖牌；进阶：「盲盘揭示」「教学关」「T1 工作台」「两融借款」。"],
  ];
  const ol = el("ol");
  for (const [t, d] of steps) {
    const li = el("li");
    li.append(el("strong", { text: t }), el("p", { className: "hint", text: d }));
    ol.append(li);
  }
  modal.append(ol);
  if (SRC !== "api") {
    modal.append(el("p", { className: "hint", text: "当前 file 模式只读（⛔ 假交互）——完整玩法请以 ?src=api&port=NNNN 打开。" }));
  }
  const actions = el("div", { className: "actions" });
  const ok = el("button", { text: "开始游戏", className: "btn btn-accent" });
  ok.addEventListener("click", () => {
    try { localStorage.setItem(ONBOARD_KEY, "1"); } catch { /* file:// 沙箱可能抛——不阻塞关闭 */ }
    overlay.remove();
  });
  actions.append(ok);
  modal.append(actions);
  overlay.append(modal);
  overlay.addEventListener("click", (ev) => { if (ev.target === overlay) overlay.remove(); });   // 背景点击仅关闭（⛔ 误触记忆——「开始」才落 onboarded）
  document.getElementById("overlay-root")?.append(overlay);
  ok.focus();
}

function maybeGuide(): void {
  let seen = false;
  try { seen = localStorage.getItem(ONBOARD_KEY) === "1"; } catch { seen = false; }
  if (!seen) showGuide();
}

// season chip 终态同步（初始 = URL SEASON 兜底；快照加载/刷新后调）
function syncChip(): void {
  const chip = document.getElementById("season-chip");
  if (chip) chip.textContent = `${seasonLabel()} · ${SRC}`;
}

// ---------- 顶栏：赛季/模式/刷新 ----------
function chipWire(): void {
  const chip = document.getElementById("season-chip");
  if (chip) chip.textContent = SEASON;   // 初始兜底——boot 尾部 syncChip 终态
  const badge = document.getElementById("src-badge");
  if (badge) {
    badge.textContent = SRC === "api" ? `api · 127.0.0.1:${PORT}` : "file · 运行时拷贝";
    badge.classList.add(SRC === "api" ? "badge-src-api" : "badge-src-file");
    badge.title = SRC === "api"
      ? "B040 API 端点直连（server.py 起服 + env MARKETTWIN_SERVER_SECRET 注入端口）"
      : "D68 运行时拷贝（snapshot.json/audit.json）——交互端点禁用（⛔ 假交互）";
  }
  const rf = document.getElementById("btn-refresh");
  rf?.addEventListener("click", async () => {
    destroyAllCharts();
    resetPanelsCache();   // 真正重拉快照（B111：原实现 snap 模块缓存不清 ⇒ 刷新从不重取数据）
    tabWire.clear();      // 全面板懒加载重置——切回各 tab 按新缓存重渲染（B111：原仅当前 tab 生效）
    await preflight(true);
    await renderActive(true);
    syncChip();
    toast("已刷新", "ok");
  });

  // B174 新手引导：顶栏「指南」随时重开（首访自动弹在 boot 尾 maybeGuide）
  document.getElementById("btn-guide")?.addEventListener("click", () => showGuide());

  // account 区 secret 同步提示（B176 自查随动：登录后玩家操作免 secret——提示分岔）
  if (SRC === "api" && !getSecret() && !getAuthToken()) {
    setTimeout(() => toast("提示：玩家操作可到「账号」tab 注册/登录免 secret；管理面（开赛/结算等）需 secret——「交易台」顶部输入", "info", 5000), 2200);
  }
}

async function preflight(force = false): Promise<void> {
  try {
    const h = await fetch(`${SRC === "api" ? `http://127.0.0.1:${PORT}` : "."}/health`, { method: "GET" }).then(r => r.ok ? r.json() : null);
    void h;
  } catch { /* health 非必达——静默退化 */ }
  void force;
}

// ---------- 主题段控件 ----------
function themeWire(): void {
  const box = document.getElementById("theme-seg");
  if (!box) return;
  wireThemeSeg(box, () => repaintCharts());   // 换肤只重绘图表 ⛔ 重建面板（重建风暴曾绞死渲染进程——B087）
  // 初始状态同步
  applyTheme(getTheme(), false);
}

// ---------- 面板路由 ----------
const panels = new Map<string, (host: HTMLElement) => Promise<void> | void>([
  ["p-market", renderMarket],
  ["p-trade", async (h) => { await renderTrade(h); } ],
  ["p-health", async (h) => { await renderHealth(h); }],   // P3 数据健康（屏 3——B167/差距③序二刀二：G083 数据面）
  ["p-account", async (h) => { await renderAccount(h); }],
  ["p-loan", async (h) => { await renderLoan(h); }],
  ["p-reveal", async (h) => { await renderReveal(h); }],
  ["p-teach", async (h) => { await renderTeaching(h); }],
  ["p-settle", async (h) => { await renderSettle(h); }],
  ["p-manual", async (h) => { await renderManual(h); }],   // P9 生成器说明书（屏 9——B145/D166）
  ["p-backtest", async (h) => { await renderBacktest(h); }],   // P10 T1 策略工作台（屏 10——D169/D168/G077）
  ["p-console", async (h) => { await renderGameConsole(h); }],   // P11 游戏主控台（D177/B156——D171 四期：game 面 11 端点）
  ["p-auth", async (h) => { await renderAuth(h); }],   // P12 账号（D186/B175 登录体系序一：注册/登录/档案——玩家操作免 secret 拍板②）
  ["p-help", (h) => { h.innerHTML = helpHTML(); }],
]);

const tabWire = new Map<string, boolean>(); // 懒加载标志

let curTab = "p-market";

function panelWire(): void {
  const tabs = document.getElementById("tabs");
  if (!tabs) return;
  const btns = Array.from(tabs.querySelectorAll<HTMLButtonElement>('button[data-panel]'));
  const first = btns[0];
  if (first) first.setAttribute("aria-selected", "true");
  for (const btn of btns) {
    btn.addEventListener("click", () => {
      tabs.scrollIntoView({ block: "nearest" });
      if (btn.dataset.panel) selectTab(btn.dataset.panel);
    });
  }
  selectTab(curTab);   // 默认
  // 键盘导航 ←/→
  tabs.addEventListener("keydown", (e) => {
    const list = Array.from(tabs.querySelectorAll<HTMLButtonElement>('button[data-panel]'));
    const idx = list.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "ArrowRight" && idx >= 0 && idx < list.length - 1) {
      list[idx + 1].focus(); list[idx + 1].click();
    } else if (e.key === "ArrowLeft" && idx > 0) {
      list[idx - 1].focus(); list[idx - 1].click();
    }
  });
}

async function renderActive(rebuild = false): Promise<void> {
  const host = document.getElementById(curTab);
  if (!host) return;
  if (!rebuild && tabWire.get(curTab)) return;   // 懒加载去重（B111：原 activeTab/lastRenderKey 死变量检查删除——永假分支）
  tabWire.set(curTab, true);
  const fn = panels.get(curTab);
  if (!fn) return;
  host.textContent = "";
  // 先占骨架
  const spin = el("div", { className: "skeleton", attrs: { style: "height:120px" } });
  host.append(spin);
  try {
    await fn(host);
  } catch (e) {
    tabWire.delete(curTab);   // 失败面板解除懒加载锁定（B111：原失败后卡死错误态——切回不重试）
    host.textContent = "";
    host.append(el("div", { className: "empty", text: `⛔ 渲染失败：${String(e)}` }));
  }
}

function selectTab(panelId: string): void {
  curTab = panelId;
  for (const b of document.querySelectorAll<HTMLButtonElement>("#tabs button[data-panel]")) {
    b.setAttribute("aria-selected", b.dataset.panel === panelId ? "true" : "false");
  }
  for (const sec of document.querySelectorAll<HTMLElement>("main .panel")) {
    sec.hidden = sec.id !== panelId;
  }
  void renderActive();
}

// 启动
boot().catch(async (e: unknown) => {
  toast(`⛔ app 启动异常：${String(e)}`, "err", 8000);
  const host = document.getElementById("p-market");
  if (host) {
    host.textContent = "";
    host.append(el("div", { className: "empty", text: `⛔ 加载失败：${String(e)}\n\n检查：server 是否在跑？file 模式需同目录 snapshot.json` }));
  }
});

// 兼容旧版全局名（防止文档外部锚点）——Window.MarketTwin 接口声明见文件头
window.MarketTwin = { SRC, PORT, SEASON };

export { boot };
