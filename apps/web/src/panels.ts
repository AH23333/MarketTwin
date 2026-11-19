// src/panels.ts —— 九大面板（B087 前端体验刀——网页游戏门面）。
// 纪律延续：⛔ 假接线（数据不可得 ⇒ 显式空态/禁用态+原因）；⛔ file 假交互；
// ⛔ 前端第二套净值/收益口径（KPI 一律读服务端字段；展示派生线在图表层显式标注）；
// ⛔ I6 泄漏（BLIND 面只出现 rand_id/B-xxxx）。

import { api, SRC, SEASON, getSecret, setSecret, getPlayerId, setPlayerId, getAuthToken, setAuthToken, ensurePlayerContext } from "./api.js";
import { errText } from "./copy.js";
import { renderKline, renderLine, renderMultiLine, type CandleDatum, type LinePoint } from "./chart.js";
import { sfx } from "./audio.js";
import { checkAchievements, notifyAchievements } from "./awards.js";
import {
  el, fmt, toast, confirmModal, sparkline, mountChart, destroyAllCharts,
  BORROW_LIMIT_FRONTEND, MARGIN_CALL_RATIO_FRONTEND, INITIAL_CASH_FRONTEND,
} from "./ui.js";
import type { Snapshot, BlindBar, AccountStateView, LoanState, TradeResult, GeneratorManualView, SettleResult, PlayerSeasonView, AuthMeView, TeachingLevelMeta, TeachingLevelPayload, TeachingAttempt, MlDatasetView, MlDatasetRow, MlWeight, MlExperimentResultView, LiveQuote, SeasonDefaultView, PlayerProfileView, TutorialQuestStatus } from "./types.js";

// ---------------- 缓存 ----------------
// B205/C15：现价 join 共享缓存——dataQuotes 模块级一次加载（交易台/账户页两张持仓表
// 共用 posPnl；⟳ 刷新经 resetPanelsCache 清缓存重拉）。市值/盈亏 = 展示派生（表尾标注
// ——⛔ 服务端 nav 口径第二套，twin 卡标注先例同族）；现价不可得 ⇒ 三列诚实 "—"。
let quotesCache: { map: Map<string, LiveQuote>; err: string } | null = null;

// B206/W9（入季可见反馈批）：入季成功确认卡状态——console join 成功即记，
// renderConsole 渲「入季成功」卡（mt:joined → refreshAfterIdentity 全面板重建后
// 仍复渲——原反馈仅 toast：点「当前玩家入季」屏幕零变化，「100 万到账了吗？
// 要切到我的账户才敢相信」；sid 门控——切季不残留旧确认）。
let joinConfirm: { sid: string; pid: string; cash: string | null; idempotent: boolean } | null = null;

// C21（B208 细节打磨批）：涨跌箭头前缀——方向不止靠红绿（色弱可读；判据与颜色类
// 同构：>= 0 ▲ / < 0 ▼）。适用涨跌 pct 显示位；盈亏/差值已带 +/- 显式符号
// （B205/B201 先例）不叠加箭头。
const arrowTxt = (v: number, s: string): string => `${v >= 0 ? "▲ " : "▼ "}${s}`;

async function ensureQuotes(): Promise<{ map: Map<string, LiveQuote>; err: string }> {
  if (quotesCache) return quotesCache;
  const map = new Map<string, LiveQuote>();
  try {
    for (const q of (await api.dataQuotes()).quotes) map.set(q.symbol_id, q);
  } catch (e) {
    // ⛔ 失败入缓存——单次 500/锁竞争瞬时抖动不该把三列永久钉死"—"（B205 UI 目检咬出）：
    // 失败即返回当次降级，下次调用重试。
    return { map: new Map<string, LiveQuote>(), err: errText(e) };
  }
  quotesCache = { map, err: "" };
  return quotesCache;
}

function posPnl(p: { symbol_id: string; qty: number; cost_basis: string }):
  { price: number; mv: number; pnl: number } | null {
  const q = quotesCache === null ? undefined : quotesCache.map.get(p.symbol_id);
  if (!q) return null;
  const price = Number(q.close);
  if (!(price > 0)) return null;
  const mv = price * p.qty;
  const cost = Number(p.cost_basis);
  return { price, mv, pnl: Number.isFinite(cost) ? mv - cost * p.qty : NaN };
}

let snap: Snapshot | null = null;
const symSeries = new Map<string, CandleDatum[]>();
const tsOrder: string[] = [];
let acct: AccountStateView | null = null;
// B212/D219：对照卡刷新通道——mt:acct-changed 随动重算我方盈亏/差值（走查实锤：
// twin 构建后永不更新——HUD 新值 vs twin 旧值同屏对不上）
let twinRefs: { my: HTMLElement; gap: HTMLElement } | null = null;
let twinBlindRet: number | null = null;   // fillTwinBlind 成功后落位（快照静态——会话内不重算）
let twinLastMyRet: number | null = null;
let loan: LoanState | null = null;
let loanHostRef: HTMLElement | null = null;   // renderLoan 自存 host——doLoan 成功回刷目标（B111 修错接线：原误绑揭示面板 host）

export function seasonLabel(): string { return snap?.season_id ?? SEASON; }

// 「⟳ 刷新」缓存复位（B111：原实现不清 snap ⇒ 刷新按钮从不真正重拉数据）
export function resetPanelsCache(): void {
  twinRefs = null;   // B212/D219：面板重建后旧对照卡元素失效——⛔ 悬挂引用写空气
  snap = null;
  quotesCache = null;
  symSeries.clear();
  tsOrder.length = 0;
  acct = null;
  loan = null;
}

async function ensureSnapshot(): Promise<Snapshot> {
  if (!snap) {
    snap = await api.snapshot();
    indexSnapshot(snap);
  }
  return snap;
}

function indexSnapshot(s: Snapshot): void {
  symSeries.clear();
  const tset = new Set<string>();
  for (const b of s.blind_bars) {
    let arr = symSeries.get(b.symbol_id);
    if (!arr) { arr = []; symSeries.set(b.symbol_id, arr); }
    arr.push({ t: b.ts, o: +b.open, h: +b.high, l: +b.low, c: +b.close, v: b.volume });
    tset.add(b.ts);
  }
  tsOrder.length = 0;
  tsOrder.push(...[...tset].sort());
  for (const arr of symSeries.values()) arr.sort((a, b) => (a.t < b.t ? -1 : 1));
}

function topMovers(limit: number): Array<{ sym: string; last: CandleDatum; chg: number; prev: CandleDatum | null }> {
  const out: Array<{ sym: string; last: CandleDatum; chg: number; prev: CandleDatum | null }> = [];
  for (const [sym, arr] of symSeries) {
    if (arr.length < 2) continue;
    const last = arr[arr.length - 1];
    const prev = arr[0];
    out.push({ sym, last, prev, chg: ((last.c - prev.c) / prev.c) * 100 });
  }
  out.sort((a, b) => Math.abs(b.chg) - Math.abs(a.chg));
  return out.slice(0, limit);
}

// ---------------- 小工具 ----------------
function panelShell(title: string, hint: string): HTMLElement {
  const head = el("div", { className: "panel-head" });
  head.append(el("h2", { text: title }), el("span", { className: "hint", text: hint }));
  return head;
}

function card(k: string, v: string, x?: string, big = false): HTMLElement {
  const c = el("div", { className: "card" });
  c.append(el("div", { className: "card-k", text: k }));
  const vn = el("div", { className: "card-v" + (big ? " lg" : ""), text: v });
  c.append(vn);
  if (x !== undefined) c.append(el("div", { className: "card-x", text: x }));
  return c;
}

function numCard(k: string, n: number, digits = 2, x?: string): HTMLElement {
  void digits;   // fmt.money 固定 2 位——签名兼容保留
  const c = card(k, fmt.money(n), x, true);
  const v = c.querySelector(".card-v") as HTMLElement;
  countUp(k, v, n);
  return c;
}
// 跨渲染 from 记忆（B111）：同 key 数字卡回刷时从旧值滚到新值 ⛔ 每次从 0 重滚
const numMemo = new Map<string, number>();
function countUp(key: string, v: HTMLElement, n: number): void {
  const from = numMemo.get(key) ?? 0;
  numMemo.set(key, n);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || !Number.isFinite(from) || from === n || Math.abs(n) > 1e15) { v.textContent = fmt.money(n); return; }
  const t0 = performance.now(), dur = 620;
  const tick = (t: number): void => {
    const k = Math.min(1, (t - t0) / dur);
    const e = 1 - Math.pow(1 - k, 3);
    v.textContent = fmt.money(from + (n - from) * e);
    if (k < 1) requestAnimationFrame(tick);
    else v.textContent = fmt.money(n);
  };
  requestAnimationFrame(tick);
}

function fileOnlyBadge(): HTMLElement {
  return el("span", { className: "badge badge-warn", text: "file 模式——展示为主" });
}

// ============================================================
// P0 赛季总览（B213/D220——卷 09 §2 三区：英雄区/落差区/行动区——游戏性主屏）
// 每次进页全量现读（新鲜度 = B212 mt:acct-changed 失效 + 页重进渲染）；各源独立容错
// ——⛔ 一源炸全屏炸（诚实缺省逐块标注）；落差区复用 twin 展示派生口径 ⛔ 语义计算。
// ============================================================
export async function renderOverview(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("赛季总览", "一屏看清：赛季到哪了 · 你打得怎么样 · 下一步做什么"));
  if (SRC !== "api") {
    host.append(fileOnlyBadge());
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "总览为 api 交互面" }),
      el("p", { className: "hint", text: "本地文件模式可看「双盘行情」「盲盘揭示」（页内二级页签切换）；实盘面从服务端打开（?src=api&port=NNNN）。" }));
    host.append(g);
    return;
  }

  // —— 数据面（独立容错） ——
  let season: SeasonDefaultView | null = null;
  try { season = await api.seasonDefault(); } catch { /* 服务端不可得——英雄块如实降级 */ }
  const pid = getPlayerId();
  let prof: PlayerProfileView | null = null;
  if (pid) { try { prof = await api.player(pid); } catch { /* 档案不可得——如实 */ } }
  let quest: TutorialQuestStatus | null = null;
  if (pid) { try { quest = await api.tutorialQuest(SEASON, pid); } catch { /* 未入季——任务卡指引 */ } }
  let acctNow: AccountStateView | null = null;
  try { acctNow = await api.account(); } catch { /* 账户不可得——落差块如实 */ }
  let blind = { ret: null as number | null, nSyms: 0, days: 0 };
  try {
    const s = await ensureSnapshot();
    blind = blindEqualWeight(s.blind_bars);
  } catch { /* 快照不可得——盲盘块如实 */ }

  const goto = (panel: string): void => {
    window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel } }));
  };

  // ====== 一区 · 英雄：赛季身份 + 你的档案 ======
  const hero = el("div", { className: "card ov-hero" });
  const heroMain = el("div", { className: "ov-hero-main" });
  heroMain.append(el("div", { className: "ov-season mono", text: season ? season.season_id : SEASON }));
  heroMain.append(el("div", { className: "hint", text: season
    ? `状态 ${statusBadge(season.status)}${season.source === "latest" ? "（最新历史季——续玩历史面）" : ""}`
    : "赛季状态不可得（服务端未启动？）——⟳ 刷新或检查服务端" }));
  const heroSide = el("div", { className: "ov-hero-side" });
  if (pid && prof) {
    const cur = prof.seasons.find((s) => s.season_id === (season?.season_id ?? SEASON));
    heroSide.append(el("div", { className: "ov-line", text: `玩家 ${prof.display_name}（${prof.player_id}）` }));
    heroSide.append(el("div", { className: "ov-line", text: cur?.tier
      ? `段位 ${tierLabel(cur.tier)}${cur.medal ? ` · ${medalLabel(cur.medal)}` : ""}${cur.rank !== undefined ? ` · 名次 #${cur.rank}` : ""}`
      : "本季暂无段位（赛季结算定版后上榜）" }));
    // B217/D224：进度可见（C8 演进）——任务完成 X/N（服务端 quest 现读——完成 =
    // 事实的函数 ⛔ 本地打卡）+ 成就枚数（服务端注册表授予面现读）。
    const passedN = quest ? quest.quests.filter((q) => q.passed).length : null;
    const questN = quest ? quest.quests.length : null;
    heroSide.append(el("div", { className: "ov-line", text: `本季进度：任务 ${passedN ?? "—"}/${questN ?? "—"} 完成 · 成就 ${prof.achievements.length} 枚${prof.achievements.length ? `——最近「${prof.achievements[0].name}」` : ""}` }));
  } else {
    heroSide.append(el("div", { className: "ov-line", text: "游客模式（公共演示账户）" }));
    heroSide.append(el("div", { className: "ov-line hint", text: "注册后战绩/段位/成就才归你——随时可注，先玩不亏" }));
    const regBtn = el("button", { text: "去注册 →", className: "btn btn-accent", attrs: { style: "margin-top:6px" } });
    regBtn.addEventListener("click", () => goto("p-auth"));
    heroSide.append(regBtn);
  }
  hero.append(heroMain, heroSide);
  host.append(hero);

  // ====== 二区 · 落差：对照三数（展示派生——同交易台对照卡口径） ======
  const gapCard = el("div", { className: "card" });
  gapCard.append(el("div", { className: "card-k", text: "盘间落差——你的成绩 vs 盲盘市场平均（展示派生）" }));
  const gapBody = el("div", { className: "twin-body" });
  const gbMy = el("div", { className: "twin-block" });
  const gbBlind = el("div", { className: "twin-block" });
  const gbGap = el("div", { className: "twin-block twin-gap" });
  gapBody.append(gbMy, gbBlind, gbGap);
  gapCard.append(gapBody);
  host.append(gapCard);
  const myRet = acctNow ? (() => {
    const navNum = parseFloat(acctNow.nav);
    return Number.isFinite(navNum) ? (navNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null;
  })() : null;
  if (acctNow && myRet !== null) {
    gbMy.append(
      el("div", { className: `twin-k${myRet >= 0 ? " up" : " down"}`, text: "你的盈亏（较入季初始 100 万）" }),
      el("div", { className: `twin-num mono${myRet >= 0 ? " up" : " down"}`, text: arrowTxt(myRet, fmt.pct(myRet)) }),
      el("div", { className: "twin-sub hint", text: `净值 ${fmt.money(acctNow.nav)}` }),
    );
  } else {
    gbMy.append(el("div", { className: "twin-k", text: "你的盈亏（较入季初始 100 万）" }),
      el("div", { className: "twin-num mono hint", text: "不可得" }),
      el("div", { className: "twin-sub hint", text: "账户数据不可得——⟳ 刷新" }));
  }
  if (blind.ret !== null) {
    gbBlind.append(
      el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: `twin-num mono${blind.ret >= 0 ? " up" : " down"}`, text: arrowTxt(blind.ret, fmt.pct(blind.ret)) }),
      el("div", { className: "twin-sub hint", text: `${blind.nSyms} 标的 × ${blind.days} 个对照日` }),
    );
  } else {
    gbBlind.append(el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: "twin-num mono hint", text: "不可得" }),
      el("div", { className: "twin-sub hint", text: "盲盘快照未生成——跑 season_e2e 后 ⟳" }));
  }
  const gapRet = myRet !== null && blind.ret !== null ? myRet - blind.ret : null;
  gbGap.append(
    el("div", { className: "twin-k", text: "差值" }),
    el("div", { className: `twin-num mono${gapRet === null ? " hint" : gapRet >= 0 ? " up" : " down"}`,
      text: gapRet === null ? "—" : `${gapRet >= 0 ? "+" : ""}${gapRet.toFixed(2)}pp` }),
    el("div", { className: "twin-sub hint", text: gapRet === null ? "两侧数据齐了才可对照" : gapRet >= 0 ? "正 = 你跑赢市场平均" : "负 = 你跑输市场平均" }),
  );

  // ====== 二区·五 三盘对照曲线（B215/C26②——等权指数基 100，x = 对照日序号） ======
  const triCard = el("div", { className: "card" });
  triCard.append(el("div", { className: "card-k", text: "三盘对照曲线（等权指数 · 基 100 · 展示派生——同一天数窗内看三盘走势分离）" }));
  const triLegend = el("div", { className: "ov-legend hint" });
  const triHost = el("div", { className: "ov-chart-host" });
  triCard.append(triLegend, triHost);
  host.append(triCard);
  void loadTriCurve(triLegend, triHost);

  // ====== 三区 · 行动：当前任务 + 快捷入口 ======
  const actCard = el("div", { className: "card" });
  actCard.append(el("div", { className: "card-k", text: "下一步" }));
  if (pid && quest) {
    const cur = quest.quests.find((q) => !q.passed && !q.optional);
    if (cur) {
      actCard.append(el("div", { className: "ov-quest", text: `任务 ${cur.no} · ${cur.title}` }));
      actCard.append(el("div", { className: "hint", text: cur.task }));
      if (cur.target) {
        const go = el("button", { text: "去做 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
        go.addEventListener("click", () => goto(cur.target));
        actCard.append(go);
      }
    } else {
      actCard.append(el("div", { className: "ov-quest", text: "任务链已毕业 🎓" }));
      actCard.append(el("div", { className: "hint", text: "继续冲段位，或去「排行」看对手们——下一季见。" }));
    }
  } else if (!pid) {
    actCard.append(el("div", { className: "ov-quest", text: "先玩后注册（战绩随时保留）" }));
    actCard.append(el("div", { className: "hint", text: "① 交易页买第一单（游客就能玩）→ ② 注册账号 → ③ 入季领 100 万初始资金。" }));
    const goBtn = el("button", { text: "去交易 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
    goBtn.addEventListener("click", () => goto("p-trade"));
    actCard.append(goBtn);
  } else {
    actCard.append(el("div", { className: "hint", text: "任务状态不可得（未入季？）——到「管理区 · 游戏主控台」入季，或先交易热身。" }));
  }
  const quick = el("div", { className: "ov-quick" });
  for (const [label, panel, anchor] of [["⚡ 去交易", "p-trade", "ov-go-trade"], ["🏆 看排行", "p-settle", ""], ["🎭 盲盘揭示", "p-reveal", ""], ["🏦 两融借款", "p-loan", ""]] as const) {
    const qb = el("button", { text: label, className: "btn", attrs: anchor ? { id: anchor } : {} });
    qb.addEventListener("click", () => goto(panel));
    quick.append(qb);
  }   // B213：去交易锚 id——总览在屏时 spotlight 亮快捷钮（模态不再挡直达路径）
  actCard.append(quick);
  host.append(actCard);
}

// ============================================================
// P1 双盘行情（B051 面板化——file 模式主视图；api 模式同构）
// ============================================================
export async function renderMarket(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("盲盘行情",
    "混淆真实历史生成的观察宇宙（只出现 rand_id，揭晓前无人知晓对应谁）"));
  try {
    const s = await ensureSnapshot();
    if (SRC === "file") host.append(fileOnlyBadge());

    // 主图区
    const chart = el("div", { className: "chart-card" });
    const head = el("div", { className: "chart-head" });
    head.append(el("h3", { text: "行情主图" }));
    const sel = el("select", { attrs: { "aria-label": "选择标的", style: "max-width:220px" } }) as HTMLSelectElement;
    const chips = el("div", { className: "row" });
    const metaRow = el("div", { className: "meta" });
    head.append(sel, metaRow);
    chart.append(head);

    // 图例 chips（涨跌幅 Top）
    const movers = topMovers(6);
    for (const m of movers) {
      const c = el("button", { className: "chip", text: `${m.sym.replace("B4", "…")} ${m.chg >= 0 ? "▲" : "▼"}` });   // C21：箭头尾缀——chip 方向不止靠色
      c.title = `最近区间涨跌 ${fmt.pct(m.chg)}`;
      c.classList.add(m.chg >= 0 ? "chip-up" : "chip-down");
      c.addEventListener("click", () => { sel.value = m.sym; pick(m.sym); window.scrollTo({ top: 0, behavior: "smooth" }); });   // 与表格行点击同款滚顶（B111 一致性）
      chips.append(c);
    }

    // 全池等权指数曲线（展示派生口径注记）
    const hostMain = el("div", { className: "chart-host" });
    chart.append(hostMain);
    const foot = el("div", { className: "row", style: "padding:10px 16px;border-top:1px solid var(--line-1)" });
    foot.append(el("span", { className: "hint", text: `滚轮缩放 · 拖拽平移 · 悬停看 OHLCV——共 ${s.blind_bars.length.toLocaleString()} bars / ${symSeries.size} 只 × ${tsOrder.length} 日` }));
    const idxSwitch = el("label", { className: "switch" });
    const idxCb = el("input", { attrs: { type: "checkbox" } }) as HTMLInputElement;
    idxSwitch.append(idxCb, el("span", { className: "track" }), el("span", { text: "全池等权指数" }));
    foot.append(el("span", { className: "spacer", attrs: { style: "flex:1" } }), idxSwitch);
    chart.append(foot);
    host.append(chart);
    host.append(chips);
    // 指数卡
    const idxCard = el("div", { className: "chart-card", attrs: { style: "margin-top:16px" } });
    { const h1 = el("div", { className: "chart-head" }); h1.append(el("h3", { text: "全池等权指数（展示派生——区间累计，非服务端结算口径）" })); idxCard.append(h1); }
    const idxHost = el("div", { className: "chart-host sm" });
    idxCard.append(idxHost);
    host.append(idxCard);

    // ===== 标的列表 =====
    const tblHead = el("div", { className: "panel-head", style: "margin-top:26px" });
    const search = el("input", { attrs: { type: "search", placeholder: "搜索 rand_id…", style: "max-width:240px", "aria-label": "搜索标的" } });
    tblHead.append(el("h2", { text: "标的列表" }), search);
    host.append(tblHead);
    // B195/E1：rand_id 交互提示——标的表四能力原隐身（混淆代号语义/行点击上主图/
    // 表头排序/搜索），首次玩家无从得知「这些代码是什么、能点什么」
    host.append(el("p", { className: "hint", attrs: { style: "margin:4px 0 10px" },
      text: "代号 rand_id 是混淆代码（真实身份在赛季结算揭示前不可知）；点击任意行 = 上方主图查看该标的 K 线；表头可点排序；支持搜索。" }));
    const tableWrap = el("div", { className: "tbl-wrap" });
    host.append(tableWrap);

    const listRows = Array.from(symSeries.entries())
      .map(([sym, arr]) => {
        const last = arr[arr.length - 1], prev = arr.length > 1 ? arr[arr.length - 2] : arr[0];
        const rangeChg = arr.length > 1 ? ((last.c - arr[0].c) / arr[0].c) * 100 : 0;
        return { sym, last, prev, rangeChg, closes: arr.map(d => d.c).slice(-16) };
      });

    let sortKey = "chg1d";   // 排序态外提（B111）：搜索重置排序 = 交互缺陷——跨 buildTable 保持
    let sortDir = -1;
    function buildTable(filter: string): void {
      tableWrap.textContent = "";
      const tb = el("table");
      const thead = el("thead");
      const htrow = el("tr");
      type RowKey = "last" | "chg1d" | "rangeChg" | "vol" | "spark";
      const cols: Array<[string, RowKey | null]> = [
        ["rand_id", null], ["最新收盘", "last"], ["日涨跌", "chg1d"],
        ["区间涨跌", "rangeChg"], ["成交量", "vol"], ["近 16 日", "spark"],
      ];
      const valueOf = (r: (typeof listRows)[number], key: string): number => {
        switch (key) {
          case "last": return r.last.c;
          case "chg1d": return ((r.last.c - r.prev.c) / r.prev.c) * 100;
          case "rangeChg": return r.rangeChg;
          case "vol": return r.last.v;
          default: return 0;
        }
      };
      for (const [label, key] of cols) {
        const th = el("th", { text: label });
        if (key && key !== "spark") {
          const k: string = key;
          th.classList.add("sortable");
          if (k === sortKey) {   // 激活排序指示符（B111：CSS th.sorted::after 原为死样式——JS 从未标注）
            th.classList.add("sorted");
            th.setAttribute("data-dir", sortDir > 0 ? "↑" : "↓");
            th.setAttribute("aria-sort", sortDir > 0 ? "ascending" : "descending");
          }
          th.addEventListener("click", () => {
            sortDir = sortKey === k ? -sortDir : -1;
            sortKey = k;
            buildTable(search.value);
          });
        }
        htrow.append(th);
      }
      thead.append(htrow);
      const tbody = el("tbody");
      const rows = listRows
        .filter(r => !filter || r.sym.toLowerCase().includes(filter.toLowerCase()))
        .sort((a, b) => {
          if (sortKey === "spark") return a.sym.localeCompare(b.sym);
          return (valueOf(a, sortKey) - valueOf(b, sortKey)) * sortDir;
        });
      for (const r of rows.slice(0, 150)) {
        const d1 = ((r.last.c - r.prev.c) / r.prev.c) * 100;
        const tr = el("tr", { className: d1 >= 0 ? "hl-up" : "hl-down" });
        const tds: Array<HTMLElement | SVGElement> = [
          el("td", { className: "mono", text: r.sym }),
          el("td", { className: "mono", text: fmt.money(r.last.c) }),
          el("td", { className: `mono ${d1 >= 0 ? "up" : "down"}`, text: arrowTxt(d1, fmt.pct(d1)) }),
          el("td", { className: `mono ${r.rangeChg >= 0 ? "up" : "down"}`, text: arrowTxt(r.rangeChg, fmt.pct(r.rangeChg)) }),
          el("td", { className: "mono", text: fmt.big(r.last.v) }),
          el("td"),
        ];
        tds[5].append(sparkline(r.closes, r.rangeChg >= 0));
        for (const td of tds) tr.append(td);
        tr.addEventListener("click", () => { sel.value = r.sym; pick(r.sym); window.scrollTo({ top: 0, behavior: "smooth" }); });
        tbody.append(tr);
      }
      tb.append(thead, tbody);
      tableWrap.append(tb);
      if (rows.length > 150) {
        tableWrap.append(el("div", { className: "empty", text: `仅显示前 150 / 共 ${rows.length}——用搜索或排序定位` }));
      }
    }

    search.addEventListener("input", () => buildTable(search.value));

    // select 选项（按区间涨跌排序）
    const sortedSyms = [...symSeries.keys()].sort((a, b) => {
      const ma = listRows.find(r => r.sym === a), mb = listRows.find(r => r.sym === b);
      return (mb?.rangeChg ?? 0) - (ma?.rangeChg ?? 0);
    });
    for (const sym of sortedSyms) {
      const opt = document.createElement("option");
      opt.value = sym; opt.textContent = sym;
      sel.append(opt);
    }

    function indexPoints(): LinePoint[] {
      const syms = Array.from(symSeries.keys());
      const pxm = new Map<string, Map<string, number>>();
      for (const s2 of syms) {
        const m = new Map<string, number>();
        for (const d of symSeries.get(s2) ?? []) m.set(d.t, d.c);
        pxm.set(s2, m);
      }
      const pts: LinePoint[] = [];
      let acc = 100;
      for (let i = 1; i < tsOrder.length; i++) {
        const prevT = tsOrder[i - 1], curT = tsOrder[i];
        if (prevT === undefined || curT === undefined) continue;
        let sum = 0, cnt = 0;
        for (const s2 of syms) {
          const p0 = pxm.get(s2)?.get(prevT), p1 = pxm.get(s2)?.get(curT);
          if (p0 !== undefined && p1 !== undefined && p0 > 0) { sum += p1 / p0 - 1; cnt++; }
        }
        if (cnt > 0) acc *= 1 + sum / cnt;
        pts.push({ t: curT.replace("B-", "D"), y: acc });
      }
      return [{ t: tsOrder[0]?.replace("B-", "D") ?? "D1", y: 100 }, ...pts];
    }
    let showIndex = false;
    function pick(sym: string): void {
      metaRow.textContent = "";
      metaRow.append(el("span", { text: "rand_id" }), el("b", { className: "mono", text: sym }));
      if (showIndex || !symSeries.has(sym)) { renderIndexCurve(); return; }
      const arr = symSeries.get(sym) ?? [];
      const last = arr[arr.length - 1];
      const prev = arr.length > 1 ? arr[arr.length - 2] : last;
      const d1 = ((last.c - prev.c) / prev.c) * 100;
      metaRow.append(el("span", { text: "最新" }), el("b", { className: `mono ${d1 >= 0 ? "up" : "down"}`, text: `${fmt.money(last.c)}（${arrowTxt(d1, fmt.pct(d1))}）` }));
      metaRow.append(el("span", { className: "badge", text: "快照数据（非实时）" }));
      mountChart("market-main", hostMain, () => renderKline(hostMain, arr));
    }
    function renderIndexCurve(): void {
      const pts = indexPoints();
      const last = pts[pts.length - 1];
      metaRow.textContent = "";
      metaRow.append(el("span", { className: "hint", text: `等权指数 —— ${pts.length - 1} 日累计 ${fmt.pct((last?.y ?? 100) - 100, 2)}（展示派生口径）` }));
      mountChart("market-main", hostMain, () => renderLine(hostMain, pts, { label: "等权指数" }));
    }

    idxCb.addEventListener("change", () => { showIndex = idxCb.checked; if (showIndex) renderIndexCurve(); else pick(sel.value); });
    sel.addEventListener("change", () => { showIndex = false; idxCb.checked = false; pick(sel.value); });
    buildTable("");
    sel.value = sortedSyms[0];
    pick(sel.value);
    // 指数卡初始挂载（此前只建容器未绘制——B087 浏览器实测咬出的静默空卡缺陷）
    mountChart("market-index", idxHost, () => renderLine(idxHost, indexPoints()));
  } catch (e) {
    host.append(el("div", { className: "empty", text: `快照加载失败：${errText(e)}` }));
  }
}

// ============================================================
// P2 交易台
// ============================================================
export async function renderTrade(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("交易台", "下单后于信号日次日开盘价撮合（成交价与费用由服务端计算，不以你填写为准）"));
  if (SRC !== "api") {
    const lock = el("div", { className: "card", style: "border-color:var(--warn)" });
    lock.append(el("div", { className: "card-k", text: "交互锁定" }));
    lock.append(el("p", { className: "hint", text: `本地文件模式为只读快照。启动后端后以 ?src=api&port=NNNN 打开即可实盘：\npython packages/api/server.py（env MARKETTWIN_SERVER_SECRET —— 起服打印端口）` }));
    host.append(lock);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) { toast(`账户读取失败：${errText(e)}`, "err"); return; }
  // B183（D191 序三）：缺省信号日 = LIVE 库内最大交易日 − 1 天（dataHealth 现读——
  // 公开面 ⛔ secret）；不可达 ⇒ recentTradeDate() 日历昨日兜底（原缺省全量降级路径）。
  let sigDefault = recentTradeDate().toISOString().slice(0, 10);
  try {
    const dh = await api.dataHealth();
    const liveMax = dh.sources
      .filter((s) => s.board === "LIVE" && /^\d{4}-\d{2}-\d{2}/.test(s.max_ts))
      .map((s) => s.max_ts.slice(0, 10))
      .sort();
    if (liveMax.length) {
      // UTC 锚（Z 后缀）：本地时区锚 + toISOString 会在 UTC+8 回退一天（B183 走查
      // 实锤：max 11-13 算出 11-11——本地 00:00 = UTC 前日 16:00）。日期纯串面 ⛔ 时区。
      const d = new Date(liveMax[liveMax.length - 1] + "T00:00:00Z");
      d.setUTCDate(d.getUTCDate() - 1);
      sigDefault = d.toISOString().slice(0, 10);
    }
  } catch { /* dataHealth 不可达 ⇒ 日历昨日兜底（⛔ 假数据——如实降级） */ }

  // B190/D195（游戏外壳批二·交易台标的点选）：LIVE 可交易标的最新行情——
  // 「股票代码还要自己找，来回切换麻烦」痛点收口（点选 ⛔ 手填黑箱）。
  // 不可得 ⇒ 如实降级（列表空 + 原因显式——手填仍可，服务端 D103 权威校验兜底）。
  const qc = await ensureQuotes();   // B205：并入模块级共享缓存（posPnl 与本页点选器同源）
  const quotes: LiveQuote[] = [...qc.map.values()];   // 服务端字典序保持（picker 榜首序不变）
  const quotesErr = qc.err;

  // B201/C1：对照一眼卡——产品灵魂上屏（落差归因第一步）：你的盈亏 | 盲盘等权同期 | 差值。
  // 我方数字同步（acct 现读）；盲盘等权异步（snapshot 大载荷不挡面板——到了再填）；
  // 不可得 ⇒ 如实降级（⛔ 假数据）；全部前端展示派生（⛔ 语义计算口径——标注在卡头）。
  const twin = el("div", { className: "card twin-card" });
  twin.append(el("div", { className: "card-k", text: "对照一眼——你的成绩 vs 盲盘市场平均（展示派生）" }));
  const twinBody = el("div", { className: "twin-body" });
  const twinMy = el("div", { className: "twin-block" });
  const twinBlind = el("div", { className: "twin-block" });
  const twinGap = el("div", { className: "twin-block twin-gap" });
  twin.append(twinBody);
  host.append(twin);
  twinRefs = { my: twinMy, gap: twinGap };   // B212/D219：刷新通道挂点
  twinBlindRet = null;
  twinBlind.append(
    el("div", { className: "twin-k", text: "盲盘等权同期" }),
    el("div", { className: "twin-num mono", text: "计算中…" }),
    el("div", { className: "twin-sub hint", text: "盲盘 = 真实历史换马甲（排名只认它）" }),
  );
  twinBody.append(twinMy, twinBlind, twinGap);
  const navNum = parseFloat(acct.nav);
  paintTwinMy(Number.isFinite(navNum) ? (navNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null, acct.nav);
  void fillTwinBlind(twinBlind);

  // B193/D198（游戏外壳批三·核心循环一屏）：行情速览卡——涨跌榜 + 迷你 K 线
  // （「来回切换麻烦的要死」痛点收口：行情/下单/持仓/推进同屏闭环——B186-B5
  // 交易台零行情归此）。涨跌榜 = |日涨跌| 降序（dayPct null 排尾——诚实缺省）；
  // 点行 = 选入下单代码 + 图切（⛔ 代填数量/价格——B190 点选 ⛔ 代决策先例）；
  // 入场自动挂载榜首图（仅展示 ⛔ 代选代码——sym 留空待玩家）；行情/图不可得
  // ⇒ 如实降级（手填仍可，服务端 D103 权威校验兜底）。
  const mkCard = el("div", { className: "card" });
  mkCard.append(el("div", { className: "card-k", text: "行情速览（LIVE——点行选入下单代码）" }));
  const mkBody = el("div", { className: "mk-body" });
  const mkList = el("div", { className: "mk-list" });
  const mkChartCol = el("div", { className: "mk-chart" });
  const mkTitle = el("div", { className: "mk-title hint" });
  const mkChartHost = el("div", { className: "mk-chart-host" });
  mkChartCol.append(mkTitle, mkChartHost);
  mkBody.append(mkList, mkChartCol);
  mkCard.append(mkBody);
  host.append(mkCard);

  // W7（B209 口令卡迁移批）：管理口令卡迁「游戏主控台」（管理操作聚集地——
  // 开赛/结算/归档/种 AI 对手全在那）；交易台回归纯玩家面（下单/持仓/速览）。

  const grid = el("div", { className: "grid-32" });
  const formCard = el("div", { className: "card", attrs: { id: "trade-form-card" } });
  const sideCard = el("div", { className: "col" });
  grid.append(formCard, sideCard);
  host.append(grid);

  formCard.append(el("div", { className: "card-k", text: "下单（买入/卖出——市价/限价/止损/止损限价 × 四种有效期）" }));
  const fg = el("div", { className: "form-grid", attrs: { style: "margin-top:10px" } });
  formCard.append(fg);

  const mkField = (label: string, node: HTMLElement): HTMLElement => {
    const f = el("div", { className: "field" });
    f.append(el("label", { text: label }));
    f.append(node);
    return f;
  };
  // B190/D195（游戏外壳批二）：股票代码点选器——输入框 + 下拉列表
  // （代码/最新价/涨跌——涨跌 web 派生：prev_close null ⇒ 不显（诚实缺省 ⛔ 假 0）；
  // 行选中 pointerdown preventDefault ⛔ blur 竞态——市场页表格行点选先例）。
  const symPick = el("div", { className: "sym-pick" }) as HTMLDivElement;
  const sym = el("input", { attrs: { placeholder: "输入或点选股票代码，例 600165", autocomplete: "off", id: "trade-sym" } }) as HTMLInputElement;
  const symDrop = el("div", { className: "sym-drop" }) as HTMLDivElement;
  symDrop.hidden = true;
  const symHint = el("div", { className: "sym-hint" });
  symPick.append(sym, symDrop, symHint);
  function dayPct(q: LiveQuote): number | null {
    if (q.prev_close === null) return null;
    // LF3-04（B191）：prev_close = 次新 bar 非"上一交易日"——长停牌标的（如 920305
    // 隔 71 天复牌）会显示 ±80% 失真"日涨跌"。间隔 > 10 自然日 ⇒ 不显涨跌（"—"）。
    if (q.prev_ts !== null) {
      const gap = Date.parse(q.ts + "T00:00:00Z") - Date.parse(q.prev_ts + "T00:00:00Z");
      if (Number.isFinite(gap) && gap > 10 * 86400000) return null;
    }
    const prev = parseFloat(q.prev_close);
    if (!(prev > 0)) return null;
    return ((parseFloat(q.close) - prev) / prev) * 100;
  }
  function renderDrop(): void {
    symDrop.textContent = "";
    if (!quotes.length) return;
    const kw = sym.value.trim().toLowerCase();
    const rows = quotes.filter((q) => !kw || q.symbol_id.toLowerCase().includes(kw)).slice(0, 60);
    if (!rows.length) return;
    for (const q of rows) {
      const row = el("button", { className: "sym-row" }) as HTMLButtonElement;
      row.type = "button";
      row.append(el("span", { className: "mono sym-code", text: q.symbol_id }));
      row.append(el("span", { className: "mono", text: fmt.money(parseFloat(q.close)) }));
      const d1 = dayPct(q);
      row.append(el("span", { className: `mono ${d1 === null ? "hint" : d1 >= 0 ? "up" : "down"}`,
        text: d1 === null ? "—" : arrowTxt(d1, fmt.pct(d1)) }));
      row.addEventListener("pointerdown", (ev) => {
        ev.preventDefault();              // ⛔ 先 blur 后 click 竞态
        sym.value = q.symbol_id;
        symDrop.hidden = true;
        renderSymHint();
      });
      symDrop.append(row);
    }
    symDrop.hidden = false;
  }
  function renderSymHint(): void {
    symHint.textContent = "";
    if (quotesErr) {
      symHint.append(el("span", { className: "hint", text: `行情列表不可得（${quotesErr}）——仍可手填代码，下单以服务端校验为准` }));
      return;
    }
    if (!quotes.length) {
      symHint.append(el("span", { className: "hint", text: "LIVE 盘暂无可交易标的（先跑数据管道）——可手填代码，下单以服务端校验为准" }));
      return;
    }
    const v = sym.value.trim();
    if (!v) {
      symHint.append(el("span", { className: "hint", text: `可交易标的 ${quotes.length} 只——点击代码框选择` }));
      return;
    }
    const q = quotes.find((x) => x.symbol_id === v);
    if (!q) {
      symHint.append(el("span", { className: "hint", text: "该代码不在可交易列表——下单以服务端校验为准" }));
      return;
    }
    symHint.append(el("span", { text: "最新" }),
      el("b", { className: "mono", text: fmt.money(parseFloat(q.close)) }));
    const d1 = dayPct(q);
    if (d1 !== null) symHint.append(el("span", { className: `mono ${d1 >= 0 ? "up" : "down"}`, text: arrowTxt(d1, fmt.pct(d1)) }));
    symHint.append(el("span", { className: "hint", text: `${q.ts} · 量 ${fmt.big(q.volume)}` }));
  }
  sym.addEventListener("focus", renderDrop);
  sym.addEventListener("input", () => { renderDrop(); renderSymHint(); });
  sym.addEventListener("blur", () => { symDrop.hidden = true; });
  sym.addEventListener("keydown", (ev) => { if (ev.key === "Escape") symDrop.hidden = true; });
  renderSymHint();

  // B193/D198：速览卡接线（sym/renderSymHint 就绪后——TDZ 秩序；行点击闭包晚绑）。
  const mkBars = new Map<string, CandleDatum[]>();
  function rankQuotes(): LiveQuote[] {
    // |日涨跌| 降序；dayPct null（单根/长停牌——LF3-04 降级）排尾 ⛔ 假 0
    return [...quotes].sort((a, b) => {
      const da = dayPct(a), db = dayPct(b);
      if (da === null) return 1;
      if (db === null) return -1;
      return Math.abs(db) - Math.abs(da);
    });
  }
  function buildMkList(ranked: LiveQuote[]): void {
    mkList.textContent = "";
    if (quotesErr) {
      mkList.append(el("div", { className: "hint", text: `行情列表不可得（${quotesErr}）——仍可手填代码下单，以服务端校验为准` }));
      return;
    }
    if (!quotes.length) {
      mkList.append(el("div", { className: "hint", text: "LIVE 盘暂无可交易标的（先跑数据管道）——可手填代码下单" }));
      return;
    }
    for (const q of ranked.slice(0, 8)) {
      const row = el("button", { className: "mk-row" }) as HTMLButtonElement;
      row.type = "button";
      const d1 = dayPct(q);
      row.append(el("span", { className: "mono mk-sym", text: q.symbol_id }));
      row.append(el("span", { className: "mono", text: fmt.money(parseFloat(q.close)) }));
      row.append(el("span", { className: `mono ${d1 === null ? "hint" : d1 >= 0 ? "up" : "down"}`,
        text: d1 === null ? "—" : arrowTxt(d1, fmt.pct(d1)) }));
      row.addEventListener("click", () => pickMover(q));
      mkList.append(row);
    }
  }
  function pickMover(q: LiveQuote): void {
    sym.value = q.symbol_id;
    renderSymHint();
    void loadMkChart(q.symbol_id);
  }
  async function loadMkChart(symId: string): Promise<void> {
    let arr = mkBars.get(symId);
    if (!arr) {
      mkTitle.textContent = "";
      mkChartHost.textContent = "";
      mkChartHost.append(el("div", { className: "hint", text: "…（加载行情图）" }));
      try {
        const bv = await api.dataBars(symId, 60);
        arr = bv.bars.map((b) => ({ t: b.ts, o: +b.open, h: +b.high, l: +b.low, c: +b.close, v: b.volume }));
        mkBars.set(symId, arr);
      } catch (e) {
        mkChartHost.textContent = "";
        mkChartHost.append(el("div", { className: "hint", text: `行情图不可得（${errText(e)}）` }));
        return;
      }
    }
    if (!arr.length) {
      mkTitle.textContent = "";
      mkChartHost.textContent = "";
      mkChartHost.append(el("div", { className: "hint", text: "该标的暂无 K 线数据" }));
      return;
    }
    const first = arr[0], last = arr[arr.length - 1];
    const rangePct = first && first.c > 0 ? ((last.c - first.c) / first.c) * 100 : null;
    mkTitle.textContent = "";
    mkTitle.append(el("b", { className: "mono", text: symId }),
      el("span", { text: ` 近 ${arr.length} 日` }),
      el("span", { className: `mono ${rangePct === null ? "hint" : rangePct >= 0 ? "up" : "down"}`,
        text: rangePct === null ? "—" : `累计 ${fmt.pct(rangePct)}` }));
    mkChartHost.textContent = "";
    mountChart("trade-mk", mkChartHost, () => renderKline(mkChartHost, arr));
  }
  const mkRanked = rankQuotes();
  buildMkList(mkRanked);
  if (mkRanked.length) void loadMkChart(mkRanked[0].symbol_id);   // 入场挂榜首图（仅展示 ⛔ 代选代码）
  const qty = el("input", { attrs: { placeholder: "100 起（整数倍）", inputmode: "numeric", id: "trade-qty" } }) as HTMLInputElement;
  const day = el("input", { attrs: { type: "date", value: sigDefault } }) as HTMLInputElement;
  const otype = el("select") as HTMLSelectElement;
  const OTYPE_LABEL: Record<string, string> = { MARKET: "市价", LIMIT: "限价", STOP: "止损", STOP_LIMIT: "止损限价" };
  for (const t of ["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]) {
    const o = document.createElement("option"); o.value = t; o.textContent = OTYPE_LABEL[t]; otype.append(o);
  }
  const tif = el("select") as HTMLSelectElement;
  const TIF_LABEL: Record<string, string> = { DAY: "当日有效", GTC: "撤单前有效", IOC: "立即成交否则取消", FOK: "全部成交否则取消" };
  for (const t of ["DAY", "GTC", "IOC", "FOK"]) {
    const o = document.createElement("option"); o.value = t; o.textContent = TIF_LABEL[t]; tif.append(o);
  }
  const limitIn = el("input", { attrs: { placeholder: "限价（元）", inputmode: "decimal" } }) as HTMLInputElement;
  const stopIn = el("input", { attrs: { placeholder: "触发价（元）", inputmode: "decimal" } }) as HTMLInputElement;
  fg.append(mkField("股票代码（点选）", symPick), mkField("数量（股）", qty),
    mkField("信号日（次日成交）", day), mkField("订单类型", otype),
    mkField("有效期", tif), mkField("限价", limitIn), mkField("触发价", stopIn));

  // 语义必填提示（服务端显式 400 防线——前端只做条件显隐 ⛔ 拦截语义）
  const semHint = el("div", { className: "hint", text: "限价/止损限价单需填「限价」；止损/止损限价单需填「触发价」；市价单无需价格。IOC/FOK 在部分成交场景可能只成交一部分或整单取消。" });
  formCard.append(semHint);
  otype.addEventListener("change", () => {
    const t = otype.value;
    limitIn.parentElement?.style.setProperty("display", (t === "LIMIT" || t === "STOP_LIMIT") ? "" : "none");
    stopIn.parentElement?.style.setProperty("display", (t === "STOP" || t === "STOP_LIMIT") ? "" : "none");
  });
  // 初始隐显
  limitIn.parentElement?.style.setProperty("display", "none");
  stopIn.parentElement?.style.setProperty("display", "none");

  const actions = el("div", { className: "row", style: "margin-top:14px" });
  formCard.append(actions);
  // B206/C4①+W15（首胜反馈批）：成交回执卡——第一笔成交是游戏最重的正反馈时刻，
  // 原实现只有按钮下方一行小灰字「成交：100股@11.76（费 5.27）」，滚离表单/页面
  // 顶部即失联。升级为回执卡：方向色块（买红卖绿 A 股惯例——btn-buy/btn-sell 同源）
  // + 逐笔成交明细 + 费用分项（服务端 B206 additive 三键）+「去持仓看」锚链。
  // status-line 保留错误/预检通道（本卡只承载成功回执）。
  const receipt = el("div", { className: "fill-receipt", attrs: { id: "fill-receipt", hidden: "" } });
  formCard.append(receipt);
  const status = el("div", { className: "status-line", attrs: { id: "trade-status" } });
  formCard.append(status);

  function currentBody(): Record<string, string> {
    const b: Record<string, string> = { symbol_id: sym.value.trim(), qty: qty.value.trim(), trade_date: day.value };
    const curPid = getPlayerId();
    if (curPid) b["player_id"] = curPid;   // D178（B157）：玩家上下文贯穿（D173 body 可选键——空 = MVP 缺省）
    if (otype.value !== "MARKET") b["type"] = otype.value;
    if (tif.value !== "DAY") b["tif"] = tif.value;
    if (limitIn.value.trim()) b["limit_price"] = limitIn.value.trim();
    if (stopIn.value.trim()) b["stop_price"] = stopIn.value.trim();
    return b;
  }
  async function act(kind: "buy" | "sell"): Promise<void> {
    // B196/D202：空表单预检（游客第一视角走查实锤：空表单回「下单失败：qty 非整数」不可解）；
    // 只拦明显空/非法——服务端校验权威维持
    const pre = currentBody();
    if (!pre["symbol_id"]) { status.textContent = "请先点选或输入股票代码"; return; }
    if (!/^\d+$/.test(pre["qty"]) || parseInt(pre["qty"], 10) <= 0) { status.textContent = "请输入数量（正整数股——例 100）"; return; }
    status.textContent = "…";
    try {
      const r = kind === "buy" ? await api.buy(currentBody()) : await api.sell(currentBody());
      tradeReceipt(receipt, status, r);
      toast(kind === "buy" ? "买入回执已入账户" : "卖出回执已入账户", "ok");
      if (r.fills.length) {
        window.dispatchEvent(new CustomEvent("mt:first-fill"));   // B177 首单成交 → main 注册引导（先玩后注册）
        sfx("fill");   // B210/C10：成交确认音（🔇 静音闸在 audio.ts 内）
      }
      void checkAchievements();   // B210/C11：首笔交易成就检测（事件驱动现读 diff——G87 名称单源）
      acct = await api.account();          // 成交后账户真值回刷（旧版 loadTrade 语义——B087 找回）
      await renderSide();
      mtAcctChanged();   // B212/D219：账户变动 → HUD/twin/数据面板失效随动
    } catch (e) {
      status.textContent = `下单失败：${errText(e)}`;
    }
  }
  const buyBtn = el("button", { text: "买入", className: "btn btn-buy" });
  const sellBtn = el("button", { text: "卖出", className: "btn btn-sell" });
  buyBtn.addEventListener("click", () => void act("buy"));
  sellBtn.addEventListener("click", () => void act("sell"));
  actions.append(buyBtn, sellBtn);

  // 挂单推进
  // B187（D11）：推进缺省日 = 信号日 + 1 天（UTC 锚——日期纯串面 ⛔ 时区，B183 同款）；
  // 原缺省 = 信号日本日 ⇒ 首次推进目标日早于成交日，空转无任何说明（隐性游戏钟）。
  const advDefault = new Date(sigDefault + "T00:00:00Z");
  advDefault.setUTCDate(advDefault.getUTCDate() + 1);
  const advRow = el("div", { className: "row", style: "margin-top:12px;padding-top:12px;border-top:1px solid var(--line-1)" });
  const advDay = el("input", { attrs: { type: "date", value: advDefault.toISOString().slice(0, 10), "aria-label": "推进目标日" } }) as HTMLInputElement;
  const advBtn = el("button", { text: "推进挂单", className: "btn" });
  advRow.append(el("span", { className: "hint", text: "推进目标日（时间随推进前进——挂单按交易日逐日撮合）：" }), advDay, advBtn);
  formCard.append(advRow);

  async function adv(): Promise<void> {
    advBtn.textContent = "…";
    try {
      const r = await api.advance(advDay.value);
      tradeReceipt(receipt, status, r);
      toast(`推进完成：成交 ${r.fills.length} / 拒单 ${r.rejects.length}`, r.rejects.length ? "info" : "ok");
      if (r.fills.length) sfx("fill");   // B210/C10：推进撮合成交同庆
      void checkAchievements();          // B210/C11：首次盈利成就（advance 检测——服务端权威）
      acct = await api.account();
      await renderSide();
      mtAcctChanged();   // B212/D219：推进后净值/持仓/利息可能变——HUD/twin/数据面板随动
    } catch (e) { status.textContent = `推进失败：${errText(e)}`; }
    advBtn.textContent = "推进挂单";
  }
  advBtn.addEventListener("click", () => void adv());

  // 右侧：账户快照 + 持仓速览（B205/D211① 目检咬出：act/adv/首渲三调用点均
  // posPnl 消费前喂缓存——原只靠 renderTrade 首喂，失败后本表无重试路径恒「—」）。
  async function renderSide(): Promise<void> {
    await ensureQuotes();   // 喂缓存（成功缓存化/失败不入——下次调用重试）
    sideCard.textContent = "";
    if (!acct) return;
    const cards = el("div", { className: "cards" });
    cards.append(
      numCard("现金", +acct.cash),
      numCard("净值", +acct.nav),
    );
    const ratio = acct.margin_ratio === null ? null : Number(acct.margin_ratio);
    if (ratio === null) {
      cards.append(card("强平线", "无负债", "当前无借款"));
    } else {
      const danger = ratio < MARGIN_CALL_RATIO_FRONTEND;
      const c = card("维持担保比例", ratio.toFixed(2),
        danger ? `⚠ 低于强平线 ${MARGIN_CALL_RATIO_FRONTEND}——settle 将自动强平` : `强平线 ${MARGIN_CALL_RATIO_FRONTEND}`);
      const vEl = c.querySelector(".card-v") as HTMLElement;
      vEl.style.color = danger ? "var(--danger)" : "var(--ok)";
      cards.append(c);
    }
    sideCard.append(cards);

    const posWrap = el("div", { className: "tbl-wrap", attrs: { style: "max-height:340px" } });
    const tb = el("table");
    const h = el("tr");
    for (const t of ["股票代码", "持仓", "可卖（T+1 锁定）", "成本", "成本合计", "现价", "市值", "盈亏"]) h.append(el("th", { text: t }));
    const thead = el("thead"); const tbody = el("tbody");
    thead.append(h);
    for (const p of acct.positions) {
      const avail = p.avail_qty ?? p.qty;   // /account 无此键 ⇒ 缺省全可卖（回执面才有 T+1 真值——契约现读）
      const locked = avail < p.qty;
      const tr = el("tr");
      const pn = posPnl(p);   // B205/C15：现价×数量——展示派生（服务端 nav 口径为准）
      const pnlCls = pn === null || !Number.isFinite(pn.pnl) ? "" : pn.pnl >= 0 ? " up" : " down";
      tr.append(el("td", { className: "mono", text: p.symbol_id }),
        el("td", { className: "mono", text: fmt.int(p.qty) }),
        el("td", { className: `mono ${locked ? "down" : ""}`, text: `${fmt.int(avail)}${locked ? "（锁定）" : ""}` }),
        el("td", { className: "mono", text: fmt.money(p.cost_basis) }),
        el("td", { className: "mono", text: fmt.money(p.qty * +p.cost_basis) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.price) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.mv) }),
        el("td", { className: `mono${pnlCls}`, text: pn !== null && Number.isFinite(pn.pnl) ? (pn.pnl >= 0 ? "+" : "") + fmt.money(pn.pnl) : "—" }));
      tbody.append(tr);
    }
    if (acct.positions.length === 0) tbody.append(emptyRow("当前零持仓"));
    tb.append(thead, tbody);
    posWrap.append(tb);
    const head = el("div", { className: "panel-head", attrs: { id: "trade-positions" } });   // B206/C4①：回执卡「去持仓看」锚
    head.append(el("h2", { text: "持仓与挂单" }));
    sideCard.append(head, posWrap);
    sideCard.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: "可卖数量为当前可卖出部分；当日买入的股票 T+1 锁定，次日可卖。现价/市值/盈亏按最新收盘快照派生（展示派生——净值以服务端为准）；行情不可得时三列显「—」。" }));

    const pendWrap = el("div", { className: "tbl-wrap", style: "margin-top:12px" });
    const ptb = el("table");
    const ptRow = el("tr");
    for (const t of ["id", "标的", "方向", "类型", "量", "TIF", "限价", "止损"]) ptRow.append(el("th", { text: t }));
    const pthead = el("thead"); pthead.append(ptRow);
    const ptbody = el("tbody");
    for (const o of acct.pending_orders) {
      const tr = el("tr");
      tr.append(el("td", { className: "mono", text: o.order_id.slice(-10) }),
        el("td", { className: "mono", text: o.symbol_id }),
        el("td", { text: o.side }), el("td", { text: o.type }),
        el("td", { className: "mono", text: fmt.int(o.qty) }),
        el("td", { text: o.tif }),
        el("td", { className: "mono", text: o.limit_price ?? "—" }),
        el("td", { className: "mono", text: o.stop_price ?? "—"}));
      tr.title = o.order_id;
      ptbody.append(tr);
    }
    if (acct.pending_orders.length === 0) ptbody.append(emptyRow("零挂单（GTC 挂单在此列，用上方「推进」逐日撮合）"));
    ptb.append(pthead, ptbody);
    pendWrap.append(ptb);
    const ph = el("div", { className: "panel-head" });
    ph.append(el("h2", { text: `挂单（${acct.pending_orders.length}）` }));
    sideCard.append(ph, pendWrap);
  }
  await renderSide();
}

// B206/C4①+W15（首胜反馈批）：tradeReceipt 从 status-line 一行字升级为回执卡——
// 方向色块（买红卖绿 A 股惯例——btn-buy/btn-sell 同源）+ 逐笔成交明细 + 费用分项
// （服务端 B206 additive：commission/stamp_tax/transfer_fee——costs_total 权威合计
// 不变；旧响应缺键 ⇒ costs_total 单行如实降级）+ 拒单/挂单/事件/无事发生面保留
// （G103 ⚡ 事件行 + events 判据 ⛔ 漂移）+「去持仓看」锚链（#trade-positions——
// renderSide 持仓表头）。status-line 仅余错误/预检通道。
function tradeReceipt(receipt: HTMLElement, status: HTMLElement, r: TradeResult): void {
  status.textContent = "";   // 成功路径清忙碌「…」（错误/预检路径 ⛔ 走本函数）
  receipt.textContent = "";
  receipt.removeAttribute("hidden");
  receipt.className = `fill-receipt${r.action === "buy" ? " fill-receipt-buy" : r.action === "sell" ? " fill-receipt-sell" : ""}`;
  const dir = r.action === "buy" ? "买入" : r.action === "sell" ? "卖出" : "推进撮合";
  const head = el("div", { className: "fill-receipt-head" });
  head.append(
    el("span", { className: "fill-dir", text: dir }),
    el("span", { className: "fill-receipt-title", text: "成交回执" }),
    el("span", { className: "hint", text: `${r.symbol_id ? r.symbol_id + " · " : ""}${r.trade_date}` }),
  );
  receipt.append(head);
  const body = el("div", { className: "fill-receipt-body" });
  receipt.append(body);
  for (const f of r.fills) {
    const line = el("div", { className: "fill-line" });
    line.append(
      el("span", { className: "mono", text: `${fmt.int(f.qty)} 股 @ ` }),
      el("b", { className: "mono", text: fmt.money(f.price) }),
      el("span", { className: "hint", text: `　成交额 ${fmt.money(f.qty * +f.price)}${f.symbol_id ? ` · ${f.symbol_id}` : ""}` }),
    );
    body.append(line);
  }
  if (r.fills.length) {
    // 费用分项：三键全在场才逐层（任一缺 ⇒ costs_total 单行如实降级 ⛔ 假分项）
    const hasBreak = r.fills.every((f) => f.commission !== undefined && f.stamp_tax !== undefined && f.transfer_fee !== undefined);
    const total = r.fills.reduce((s, f) => s + Number(f.costs_total), 0);
    body.append(hasBreak
      ? el("div", { className: "fill-fees mono", text: `费用分项：佣金 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.commission), 0).toFixed(2))} · 印花税 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.stamp_tax), 0).toFixed(2))} · 过户费 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.transfer_fee), 0).toFixed(2))}（合计 ${fmt.money(total.toFixed(2))}）` })
      : el("div", { className: "fill-fees mono", text: `费用合计：${fmt.money(total.toFixed(2))}` }));
  }
  if (r.rejects.length) body.append(el("div", { className: "fill-reject mono", text: `拒单：` + r.rejects.map(x => `${x.reason} ×${fmt.int(x.attempted_qty)}`).join("，") }));
  if (r.pending.length) body.append(el("div", { className: "fill-pending mono", text: `挂单中 ${r.pending.length} 单` }));
  // B201/C24：advance 揭晓面（D184 additive——opt-in 季才有）——「每次推进可能爆出
  // 市场事件」留存钩子上屏；因子/波及面纯展示（定价已由服务端 EventStore 权威算毕）。
  if (r.events?.length) {
    for (const ev of r.events) {
      const scope = ev.symbols ? `波及 ${ev.symbols.length} 标的` : "波及全场";
      body.append(el("div", { className: "fill-event mono", text: `⚡ 市场事件：${ev.name}——${ev.description}（行情 ×${ev.factor}，${scope}）` }));
    }
    toast(`⚡ 市场事件：${r.events.map((e) => e.name).join("、")}——见回执`, "info", 6200);
  }
  // B216/D223：AI 对手动向（D181 bots 键上屏——推进 = 全场回合，bot 行动让世界可见：
  // 「我推进了一日，对手们也没闲着」）。行动只读展示（bot 账户服务端权威 ⛔ 前端复算）。
  if (r.bots?.length) {
    for (const b of r.bots) {
      const acts = b.fills.length
        ? b.fills.map((f) => `${f.symbol_id ?? "?"} ${fmt.int(f.qty)}股@${fmt.money(f.price)}`).join("、")
        : "观望";
      body.append(el("div", { className: "fill-bot mono", text: `🤖 ${b.bot_id}（${b.strategy}）：${acts}——净值 ${fmt.money(b.nav)}` }));
    }
  }
  // B187（D11）：无事发生显式化——原空转回执只有现金/净值两数，玩家无从分辨
  // 「操作成功但无事件」与「操作未生效」。
  if (!r.fills.length && !r.rejects.length && !r.pending.length && !r.events?.length && !r.bots?.length) body.append(el("div", { className: "hint", text: "本回合无事发生：无挂单撮合、无拒单" }));
  const foot = el("div", { className: "fill-receipt-foot" });
  foot.append(el("span", { className: "mono", text: `现金 ${fmt.money(r.cash)} → 净值 ${fmt.money(r.nav)}` }));
  const goto = el("button", { text: "去持仓看 ↓", className: "fill-goto" });
  goto.addEventListener("click", () => {
    document.getElementById("trade-positions")?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  foot.append(goto);
  receipt.append(foot);
}

function emptyRow(text: string): HTMLElement {
  const td = el("td", { className: "empty" });
  td.setAttribute("colspan", "8");
  td.textContent = text;
  const tr = el("tr");
  tr.append(td);
  return tr;
}

// B201/C1：盲盘等权同期（展示派生）——快照盲盘 bars 按标的取首尾收盘，等权平均收益。
// ⛔ 语义计算口径：仅展示对照，⛔ 参与任何成绩/排名判定（排名只认服务端重算）。
function blindEqualWeight(bars: BlindBar[]): { ret: number | null; nSyms: number; days: number } {
  if (!bars.length) return { ret: null, nSyms: 0, days: 0 };
  const dayOf = (ts: string): number => {
    const m = /(\d+)$/.exec(ts);
    return m ? parseInt(m[1], 10) : Number.MAX_SAFE_INTEGER;
  };
  const sorted = [...bars].sort((a, b) => dayOf(a.ts) - dayOf(b.ts));
  const first = new Map<string, number>();
  const last = new Map<string, number>();
  const days = new Set<string>();
  for (const b of sorted) {
    const c = parseFloat(b.close);
    if (!Number.isFinite(c) || c <= 0) continue;
    if (!first.has(b.symbol_id)) first.set(b.symbol_id, c);
    last.set(b.symbol_id, c);
    days.add(b.ts);
  }
  let sum = 0, n = 0;
  for (const [sym, f] of first) {
    const l = last.get(sym);
    if (l === undefined || !(f > 0)) continue;
    sum += (l - f) / f;
    n += 1;
  }
  return { ret: n ? (sum / n) * 100 : null, nSyms: n, days: days.size };
}

// B215/C26②：三盘对照曲线——LIVE/SYNTH/BLIND 等权指数各自归一基 100，x = 对照日序号
// （三盘日期轴不同构——LIVE 真实日期 / BLIND 混淆序号 / SYNTH 合成日——按序号对齐是
// 「对照 N 日」的诚实形态 ⛔ 假装同轴日期）。各源独立容错——缺席盘图例注明 ⛔ 假线。
async function loadTriCurve(legend: HTMLElement, hostEl: HTMLElement): Promise<void> {
  const boards: Array<{ board: "LIVE" | "SYNTH" | "BLIND"; label: string; colorVar: string }> = [
    { board: "LIVE", label: "真实盘 LIVE", colorVar: "--ch-line" },
    { board: "SYNTH", label: "合成盘 SYNTH", colorVar: "--info" },
    { board: "BLIND", label: "盲盘 BLIND", colorVar: "--warn" },
  ];
  const css = getComputedStyle(document.documentElement);
  const series: Array<{ label: string; points: LinePoint[]; color: string }> = [];
  const notes: string[] = [];
  for (const b of boards) {
    try {
      const r = await api.dataIndex(b.board, 60);
      if (!r.points.length) { notes.push(`${b.label} 无数据`); continue; }
      const basePx = parseFloat(r.points[0].avg_close);
      if (!(basePx > 0)) { notes.push(`${b.label} 基价异常`); continue; }
      series.push({
        label: b.label,
        color: css.getPropertyValue(b.colorVar).trim() || "#888",
        points: r.points.map((p, i) => ({ t: p.ts, y: (parseFloat(p.avg_close) / basePx) * 100 })),
      });
    } catch { notes.push(`${b.label} 不可得`); }
  }
  legend.textContent = "";
  if (!series.length) {
    hostEl.append(el("div", { className: "empty", text: "三盘曲线不可得——行情/快照未生成（跑数据管道后 ⟳ 刷新）" }));
    legend.append(el("span", { className: "hint", text: notes.join(" · ") }));
    return;
  }
  for (const s of series) {
    legend.append(el("span", { className: "ov-legend-item", attrs: { style: `color:${s.color}` }, text: `● ${s.label}` }));
  }
  if (notes.length) legend.append(el("span", { className: "hint", text: `（${notes.join(" · ")}）` }));
  mountChart("overview-tri", hostEl, () => renderMultiLine(hostEl, series));
}

// B212/D219：我方盈亏块重绘（renderTrade 首绘 + mt:acct-changed 随动共用单点）
function paintTwinMy(myRet: number | null, nav: string): void {
  twinLastMyRet = myRet;
  if (!twinRefs) return;
  twinRefs.my.textContent = "";
  twinRefs.my.append(
    el("div", { className: `twin-k${myRet === null ? "" : myRet >= 0 ? " up" : " down"}`, text: "你的盈亏（较入季初始 100 万）" }),
    el("div", { className: `twin-num mono${myRet === null ? "" : myRet >= 0 ? " up" : " down"}`, text: myRet === null ? "—" : arrowTxt(myRet, fmt.pct(myRet)) }),
    el("div", { className: "twin-sub hint", text: `净值 ${fmt.money(nav)}` }),
  );
  paintTwinGap();
}

function paintTwinGap(): void {
  if (!twinRefs) return;
  const myRet = twinLastMyRet;
  const gapRet = myRet === null || twinBlindRet === null ? null : myRet - twinBlindRet;
  twinRefs.gap.textContent = "";
  twinRefs.gap.append(
    el("div", { className: "twin-k", text: "差值" }),
    el("div", { className: `twin-num mono${gapRet === null ? "" : gapRet >= 0 ? " up" : " down"}`,
      text: gapRet === null ? "—" : `${gapRet >= 0 ? "+" : ""}${gapRet.toFixed(2)}pp` }),
    el("div", { className: "twin-sub hint", text: gapRet === null ? "等你的盈亏与盲盘等权都就绪" : gapRet >= 0 ? "正 = 你跑赢市场平均" : "负 = 你跑输市场平均" }),
  );
}

// B212/D219：账户变动随动——对照卡我方盈亏重算（盲盘块静态不重算——快照会话内不变）
export async function refreshTwin(): Promise<void> {
  if (!twinRefs) return;
  try {
    acct = await api.account();
    const navNum = parseFloat(acct.nav);
    paintTwinMy(Number.isFinite(navNum) ? (navNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null, acct.nav);
  } catch { /* 现读失败——保旧值（下次账户事件再试） */ }
}

async function fillTwinBlind(block: HTMLElement): Promise<void> {
  try {
    if (!snap) snap = await api.snapshot();   // 模块缓存复用——⟳/resetPanelsCache 复位语义一致
    const { ret, nSyms, days } = blindEqualWeight(snap.blind_bars);
    if (ret === null) throw new Error("空盲盘池");
    twinBlindRet = ret;   // B212/D219：等权落位——差值块由 paintTwinGap 统一绘
    block.textContent = "";
    block.append(
      el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: `twin-num mono${ret >= 0 ? " up" : " down"}`, text: arrowTxt(ret, fmt.pct(ret)) }),
      el("div", { className: "twin-sub hint", text: `${nSyms} 标的 × ${days} 个对照日` }),
    );
    paintTwinGap();
  } catch (e) {
    block.textContent = "";
    block.append(
      el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: "twin-num mono hint", text: "不可得" }),
      el("div", { className: "twin-sub hint", text: `快照未生成（${errText(e)}）——跑 season_e2e 后 ⟳ 刷新` }),
    );
  }
}

// D178（B157）：玩家上下文徽章——getPlayerId 本机持久（D196 localStorage 翻案——非 sessionStorage）；
// 空 = MVP 缺省账户（additive 拍板：未选玩家维持既有语义 ⛔ 动）。注册/切换/清除 = 游戏主控台（P11 段二）。
function playerBadge(): HTMLElement {
  const pid = getPlayerId();
  const b = el("div", { className: "card", style: "margin-top:12px" });
  b.append(el("div", { className: "card-k", text: "当前玩家（本机记住）" }));
  if (pid) {
    b.append(el("p", { className: "mono", text: `当前玩家：${pid}` }));
    b.append(el("p", { className: "hint", text: "本面板数据按此玩家显示；未入季的玩家会提示先入季。切换/清除玩家 = 「账号」或「游戏主控台」。" }));
  } else {
    b.append(el("p", { className: "hint", text: "未选玩家——本面板显示公共演示账户。注册/切换玩家 = 「账号」或「游戏主控台」。" }));
  }
  return b;
}

function recentTradeDate(): Date {
  // 兜底缺省信号日 = UTC 今天 − 1 天（dataHealth 不可达时用；用户可改——⛔ 服务端
  // 语义前端猜测）。B183（D191 序三）：主缺省改 = LIVE 库内最大交易日 − 1 天
  // （renderTrade 内 dataHealth 现读）——路人走查实锤：日历昨天可能 > 库内数据
  // max ⇒ 缺省参数首单永远「无次日 bar」400（欢迎语承诺能玩实测不可玩）；
  // max − 1 天保证 start = max 当日 bar 必在库（跨周末同成立——sig+1 日历进位后
  // 首 bar 即 max）。UTC 锚（Date.UTC）：本地时区 toISOString 在 UTC+8 会回退
  // 一天（同主路径 Z 锚先例——B183 走查实锤）。
  const n = new Date();
  return new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate() - 1));
}

// ============================================================
// P3 账户
// ============================================================
export async function renderAccount(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("我的账户", "现金/净值/持仓/挂单——以服务端计算为准"));
  if (SRC !== "api") {   // file 模式显式引导卡（B111：原走「发请求→红错」路径——⛔ 假接线纪律应为显式空态）
    host.append(fileOnlyBadge());
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "账户为 api 交互面" }),
      el("p", { className: "hint", text: "本地文件模式无账户数据拷贝——从服务端打开（?src=api&port=NNNN）后可读（服务端权威）。" }));
    host.append(g);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
    const s = await ensureSnapshot();
    const cards = el("div", { className: "cards" });
    cards.append(numCard("现金", +acct.cash), numCard("净值", +acct.nav));
    cards.append(numCard("负债合计", +acct.loan_principal + +acct.loan_interest_accrued, 2,
      `本金 ${fmt.money(acct.loan_principal)} + 应计息 ${fmt.money(acct.loan_interest_accrued)}`));
    const ratio = acct.margin_ratio === null ? null : Number(acct.margin_ratio);
    cards.append(card("维持担保比例", ratio === null ? "无负债" : ratio.toFixed(2),
      ratio === null ? "" : ratio < MARGIN_CALL_RATIO_FRONTEND ? "⚠ 低于强平线，settle 自动强平" : `强平线 ${MARGIN_CALL_RATIO_FRONTEND}`));
    cards.append(card("赛季", s.season_id, `盲窗口 ${s.reveal_schedule.length} 交易日 · ${symSeries.size} 只`));
    host.append(cards);

    // B205/D211①（目检咬出）：本表 posPnl 消费前必喂缓存——原不喂 ⇒ ⟳ 在账户页
    // 后缓存空转，三列恒「—」（与交易台 renderSide 同族缺口，两表渲染路径共建单源）。
    await ensureQuotes();
    // 持仓表 + 挂单表复用交易台逻辑（简化：直接内联表）
    const wrap = el("div", { className: "tbl-wrap", style: "margin-top:18px" });
    const tb = el("table");
    const thead = el("thead");
    const h = el("tr");
    // B187（LF-UX-07）：原列名「市值(成本)」实为 cost_basis × qty（成本合计）——
    // 「市值」误导玩家按市价理解（触碰口径诚实纪律）；/account 无现价字段 ⇒
    // 如实标「成本合计」，盈亏到行情/结算面看。
    for (const t of ["股票代码", "数量", "可卖", "成本", "成本合计", "现价", "市值", "盈亏"]) h.append(el("th", { text: t }));
    thead.append(h);
    const tbody = el("tbody");
    for (const p of acct.positions) {
      const tr = el("tr");
      const avail = p.avail_qty ?? p.qty;   // /account 无此键 ⇒ 缺省全可卖（回执面才有 T+1 真值——契约现读）
      const locked = avail < p.qty;
      const pn = posPnl(p);   // B205/C15：与交易台同源缓存
      const pnlCls = pn === null || !Number.isFinite(pn.pnl) ? "" : pn.pnl >= 0 ? " up" : " down";
      tr.append(el("td", { className: "mono", text: p.symbol_id }),
        el("td", { className: "mono", text: fmt.int(p.qty) }),
        el("td", { className: `mono ${locked ? "down" : ""}`, text: `${fmt.int(avail)}${locked ? " 🔒" : ""}` }),
        el("td", { className: "mono", text: fmt.money(p.cost_basis) }),
        el("td", { className: "mono", text: fmt.money(+p.cost_basis * p.qty) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.price) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.mv) }),
        el("td", { className: `mono${pnlCls}`, text: pn !== null && Number.isFinite(pn.pnl) ? (pn.pnl >= 0 ? "+" : "") + fmt.money(pn.pnl) : "—" }));
      tbody.append(tr);
    }
    if (!acct.positions.length) tbody.append(emptyRow("零持仓——去「交易台」下第一单"));
    tb.append(thead, tbody);
    wrap.append(tb);
    host.append(wrap);
    const hint = el("div", { className: "hint", style: "margin-top:10px", text: "持仓代码与「交易台」一致；盲盘代号见「双盘行情」「盲盘揭示」。现价/市值/盈亏按最新收盘快照派生（展示派生——净值以服务端为准）；「成本合计」按买入成本计。当日买入（T+1）锁定的部分次日可卖。" });
    host.append(hint);
  } catch (e) {
    host.append(el("div", { className: "empty", text: `账户读取失败：${errText(e)}` }));
  }
}

// ============================================================
// P4 贷款
// ============================================================
export async function renderLoan(host: HTMLElement): Promise<void> {
  host.textContent = "";
  loanHostRef = host;   // 自存 host——doLoan 成功后 renderLoanHost 回刷本面板（B111 修错接线）
  host.append(panelShell("两融借款", "借款利率 0.05%/日（年化 ~18.25%）——利息在赛季结算时按单日一次计提（持有期间「应计利息」不逐日累加，显示 0 属正常）；还款优先冲抵利息——额度 ≤ 初始现金 2x"));
  if (SRC !== "api") {   // file 模式显式引导卡（B111：原走「发请求→红错」路径）
    host.append(fileOnlyBadge());
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "贷款为 api 交互面" }),
      el("p", { className: "hint", text: "本地文件模式无贷款数据拷贝——从服务端打开（?src=api&port=NNNN）后可读（利息在服务端结算时一次计提）。" }));
    host.append(g);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    loan = await api.loan();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) {
    host.append(el("div", { className: "empty", text: `贷款状态读取失败：${errText(e)}` }));
    return;
  }
  const principal = Number(loan.loan_principal);
  const pct = Math.min(100, (principal / BORROW_LIMIT_FRONTEND) * 100);
  const cards = el("div", { className: "cards" });
  cards.append(
    numCard("未偿本金", principal),
    numCard("应计利息", Number(loan.interest_accrued), 2, "结算时一次计提——持有期间为 0 属正常"),
    card("日息率", loan.daily_rate, "单利只对本金——结算时按单日一次计提"),
    card("额度进度", `${pct.toFixed(1)}%`, `上限 ${fmt.money(BORROW_LIMIT_FRONTEND)}`),
  );
  host.append(cards);
  const bar = el("div", { className: "bar" + (pct > 85 ? " danger" : ""), attrs: { style: "margin-top:14px" } });
  bar.append(el("i", { attrs: { style: `width:${pct.toFixed(2)}%` } }));
  host.append(bar);
  host.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: `最近记账 ${loan.updated_at ?? "（实时）"}` }));

  const row = el("div", { className: "row", attrs: { style: "margin-top:18px", id: "loan-row" } });
  const amt = el("input", { attrs: { placeholder: "金额（1,000 起——服务端显式拒绝）", inputmode: "decimal", style: "max-width:240px", id: "loan-amt" } }) as HTMLInputElement;
  const bBtn = el("button", { text: "借入", className: "btn btn-buy" });
  const rBtn = el("button", { text: "还款（利息优先）", className: "btn btn-sell" });
  const st = el("div", { className: "status-line" });
  bBtn.addEventListener("click", () => void doLoan("borrow", amt, st));
  rBtn.addEventListener("click", () => void doLoan("repay", amt, st));
  row.append(amt, bBtn, rBtn);
  host.append(row, st);
}

// B212/D219：账户变动事件——单点派发（main 监听：HUD/twin/数据面板失效）
function mtAcctChanged(): void {
  window.dispatchEvent(new CustomEvent("mt:acct-changed"));
}

async function doLoan(kind: "borrow" | "repay", amt: HTMLInputElement, st: HTMLElement): Promise<void> {
  st.textContent = "…";
  try {
    const r = kind === "borrow" ? await api.borrow(amt.value) : await api.repay(amt.value);
    st.textContent = `✓ ${kind} cash=${fmt.money(r.cash)} 本金=${fmt.money(r.loan_principal)} 应计=${fmt.money(r.interest_accrued)}`;
    toast(kind === "borrow" ? "借入成功——现金已联动" : "还款成功——利息优先", "ok");
    await renderLoanHost();
    mtAcctChanged();   // B212/D219：借还后现金/负债变——HUD/twin/数据面板随动（走查实锤：HUD 旧值）
  } catch (e) { st.textContent = `操作失败：${errText(e)}`; }
}
async function renderLoanHost(): Promise<void> {
  if (loanHostRef) await renderLoan(loanHostRef);
}

// ============================================================
// P5 盲盘揭示
// ============================================================
export async function renderReveal(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("盲盘揭示", "盲盘逐日解锁：每根 K 线按交易日顺序揭示（确定性调度）"));
  try {
    const s = await ensureSnapshot();
    let rv: Array<[string, number]> | null = null;
    try { rv = (await api.reveal(Math.min(25, s.reveal_schedule.length))).schedule; } catch { /* file 模式无拷贝映射——快照 schedule 即可用 */ }
    const daily = new Map<string, { hiSum: number; loSum: number; last: number; vol: number; n: number }>();
    for (const b of s.blind_bars) {
      let d = daily.get(b.ts);
      if (!d) { d = { hiSum: 0, loSum: 0, last: 0, vol: 0, n: 0 }; daily.set(b.ts, d); }
      d.hiSum += +b.high; d.loSum += +b.low; d.last += +b.close; d.vol += b.volume; d.n += 1;
    }
    const dailySorted = [...daily.entries()].sort((a, b) => a[0] < b[0] ? -1 : 1);
    // B210/C27（游戏感增强批）：盲盘开箱条——新解锁交易日的开箱仪式（🔒 覆盖卡点击揭幕）；
    // 揭示日数 = 快照现读（daily 条目数——⛔ 前端自算日历猜解锁）；已见数 = localStorage
    // mt.reveal.seen.{sid} 本机持久；首访（无记录）静默播种 ⛔ 全量轰炸；开箱摘要口径与
    // 宇宙均线同源派生（全池 high/low/close 均值 + 量——⛔ 第二套）。
    const totalDays = dailySorted.length;
    const unboxKey = `mt.reveal.seen.${SEASON}`;
    let seenDays = totalDays;
    try {
      const rawSeen = localStorage.getItem(unboxKey);
      if (rawSeen === null) {
        localStorage.setItem(unboxKey, String(totalDays));   // 首访播种——下次新解锁日才开箱
      } else {
        seenDays = Number(rawSeen);
        if (!Number.isFinite(seenDays) || seenDays < 0) seenDays = 0;
      }
    } catch { /* 存不上 ⇒ 本次不开箱（⛔ 假仪式） */ }
    if (seenDays < totalDays) {
      const strip = el("div", { className: "unbox-strip" });
      strip.append(el("div", { className: "unbox-title", text: `📩 盲盘有 ${totalDays - seenDays} 个新解锁交易日——点卡开箱` }));
      const cardsRow = el("div", { className: "unbox-cards" });
      for (let i = seenDays; i < totalDays; i++) {
        const d = dailySorted[i][1];
        const prev = i > 0 ? dailySorted[i - 1][1].last / dailySorted[i - 1][1].n : null;
        const card = el("button", { className: "unbox-card", text: `🔒 第 ${i + 1} 日`, attrs: { title: "点击开箱——揭示当日全池行情摘要" } });
        card.addEventListener("click", () => {
          if (card.classList.contains("open")) return;
          card.classList.add("open");
          card.textContent = "";
          const closeAvg = d.last / d.n;
          const pctV = prev !== null && prev > 0 ? ((closeAvg - prev) / prev) * 100 : null;
          card.append(
            el("b", { text: `第 ${i + 1} 日` }),
            el("div", { className: "mono unbox-d", text: `高 ${fmt.money(d.hiSum / d.n)}｜低 ${fmt.money(d.loSum / d.n)}｜收 ${fmt.money(closeAvg)}` }),
            el("div", { className: "mono unbox-d", text: `量 ${fmt.big(d.vol)}${pctV === null ? "" : `｜收盘较前日 ${arrowTxt(pctV, fmt.pct(pctV))}`}` }),
          );
          sfx("unbox");   // B210/C10：开箱揭幕音
          try {
            const cur = Number(localStorage.getItem(unboxKey) ?? String(totalDays)) || 0;
            localStorage.setItem(unboxKey, String(Math.max(i + 1, cur)));   // 乱序开箱取 max——顺序开箱自然递增
          } catch { /* 同上——存不上不阻塞本次展示 */ }
        });
        cardsRow.append(card);
      }
      strip.append(cardsRow);
      host.append(strip);
    }
    const candles: CandleDatum[] = dailySorted.map(([t, d]) => ({
      t: t.replace("B-", "D"), o: 0, h: d.hiSum / d.n, l: d.loSum / d.n, c: d.last / d.n, v: d.vol,
    }));
    for (let i = 0; i < candles.length; i++) candles[i].o = i === 0 ? candles[0].c : candles[i - 1].c;
    const chartCard = el("div", { className: "chart-card" });
    const ch = el("div", { className: "chart-host" });
    const chh = el("div", { className: "chart-head" });
    chh.append(el("h3", { text: "宇宙均线（全池 high/low/close 均值——揭示进度可视化，非个股行情）" }));
    chartCard.append(chh, ch);
    host.append(chartCard);
    // 面板隐藏时 width=0——先入 DOM 再挂载（render() 已 append 完毕才调 chart）——main.js 保证激活顺序
    mountChart("reveal", ch, () => renderKline(ch, candles));
    host.append(el("div", { className: "hint", attrs: { style: "margin-top:8px" }, text: "揭示语义：每根日线由当日全池混淆行情聚合而成；真实映射在揭示期后才可被玩家验证。" }));

    const tblWrap = el("div", { className: "tbl-wrap", style: "margin-top:16px" });
    const tb = el("table");
    const th = el("thead"); const thr = el("tr");
    for (const t of ["序号", "揭示日"]) thr.append(el("th", { text: t }));
    th.append(thr);
    const tbody = el("tbody");
    const src = rv ?? s.reveal_schedule;
    for (const [idx, day] of src.slice(0, 25)) {
      const tr = el("tr");
      tr.append(el("td", { className: "mono", text: idx }), el("td", { className: "mono", text: String(day) }));
      tbody.append(tr);
    }
    tb.append(th, tbody);
    tblWrap.append(tb);
    let agreeTxt = "";   // 真对拍（B111：原「API 与快照调度一致 ✓」未比对即声明——假声明纪律违规）
    if (rv) {
      const rs = s.reveal_schedule;
      const same = rv.length === rs.length && rv.every((p, i) => p[0] === rs[i]?.[0] && p[1] === rs[i]?.[1]);
      agreeTxt = same ? "——与快照记录一致 ✓" : "——⚠ 与快照记录不一致，以服务端为准";
    }
    { const ph = el("div", { className: "panel-head" }); ph.append(el("h2", { text: `揭示调度（前 ${Math.min(25, src.length)} 日${agreeTxt}）` })); host.append(ph); }
  } catch (e) {
    host.append(el("div", { className: "empty", text: `揭示面加载失败：${errText(e)}` }));
  }
}

// ============================================================
// P6 教学关
// ============================================================
// P6 教学关（D190/B181 真实流程引导重做：主线 = 第一局任务链——每步真实
// 界面动作（注册入季/成交/借贷），完成态 = 服务端现读真实库派生（⛔ localStorage
// 打卡 ⛔ 预设文案假触发——完成 = 事实）；D188 15 关问答降为「知识角」选修
// 折叠区（进度 localStorage 客户端自治——自测性质可接受，与主线分道）；file
// 模式 ⛔ 假交互引导锁；机检自证附录保留）
// ============================================================

const TEACH_PROGRESS_KEY = "mt.teach.progress";

function loadTeachProgress(): number[] {
  try {
    const v = JSON.parse(localStorage.getItem(TEACH_PROGRESS_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x): x is number => typeof x === "number") : [];
  } catch { return []; }
}

function saveTeachProgress(done: number[]): void {
  try { localStorage.setItem(TEACH_PROGRESS_KEY, JSON.stringify(done)); } catch { /* file:// 沙箱 */ }
}

const TEACH_KIND_LABEL: Record<string, string> = {
  action: "体验关", choice: "判定关", read: "阅读关",
};

async function appendTeachAudit(host: HTMLElement): Promise<void> {
  // 机检自证报告（附录——B178 互动化后保留自证面：正反例映射「引擎真的会抓」的实证）
  const details = el("details", { attrs: { style: "margin-top:18px" } });
  details.append(el("summary", { text: "附录 · 机检自证报告（正反例映射——pipelines/teaching_demo.py 产物）", attrs: { style: "cursor:pointer;color:var(--ink-2)" } }));
  const box = el("div");
  details.append(box);
  host.append(details);
  details.addEventListener("toggle", () => { void 0; });   // 惰性拉取见下——open 时已渲染
  try {
    const audit = await api.teaching();
    const cards = el("div", { className: "cards", attrs: { style: "margin-top:12px" } });
    cards.append(
      card("场景↔判定", `${audit.n_match} / ${audit.n_scenarios}`, `失配 ${audit.n_failures}`),
      card("结论", audit.verdict),
      card("关 9 raise", audit.level9_raise_caught ? "捕获 ✓" : "✗ 未捕获"),
      card("自评臂", audit.self_assessment_clean ? "干净 ✓" : "✗ 异常"),
      card("覆盖关卡", audit.levels_covered.join(" / ")),
    );
    box.append(cards);
    const byLevel = new Map<number, typeof audit.results>();
    for (const r of audit.results) {
      const arr = byLevel.get(r.level) ?? [];
      arr.push(r);
      byLevel.set(r.level, arr);
    }
    const grid = el("div", { className: "cards", attrs: { style: "grid-template-columns:repeat(auto-fill,minmax(340px,1fr));margin-top:12px" } });
    for (const [lvl, rows] of [...byLevel.entries()].sort((a, b) => a[0] - b[0])) {
      const c = el("div", { className: "card" });
      const head = el("div", { className: "card-k" });
      head.append(el("span", { text: `关卡 ${lvl}` }));
      const ok = rows.every(r => r.match);
      head.append(el("span", { className: `badge ${ok ? "badge-ok" : "badge-bad"}`, text: ok ? "映射正确" : "存在失配" }));
      c.append(head);
      for (const r of rows) {
        const row = el("div", { className: "row", style: "justify-content:space-between;margin-top:6px;border-top:1px solid var(--line-1);padding-top:6px" });
        row.append(el("span", { className: "mono", style: "font-size:12px", text: r.scenario }));
        const marks = el("span", { className: "row", attrs: { style: "gap:6px" } });
        marks.append(el("span", { className: `badge ${r.expected_passed ? "badge-ok" : "badge-bad"}`, text: `期望 ${r.expected_passed ? "PASS" : "FAIL"}` }));
        marks.append(el("span", { className: `badge ${r.passed ? "badge-ok" : "badge-bad"}`, text: `机检 ${r.passed ? "PASS" : "FAIL"}` }));
        row.append(marks);
        c.append(row);
      }
      grid.append(c);
    }
    box.append(grid);
  } catch (e) {
    box.append(el("div", { className: "empty", text: `自证报告加载失败（${errText(e)}）——file 模式需 audit.json 拷贝；api 模式先跑 pipelines/teaching_demo.py` }));
  }
}

export async function renderTeaching(host: HTMLElement): Promise<void> {
  // D190（B181）：主线第一局任务链 + 知识角选修 + 自证附录三层。
  host.textContent = "";
  host.append(panelShell("第一局 · 真实流程引导", "带你真实界面完成第一局——任务完成与否以服务端真实状态为准（完成 = 事实，不做预设打卡）"));
  if (SRC !== "api") {
    const lock = el("div", { className: "card", attrs: { style: "border-color:var(--warn)" } });
    lock.append(el("div", { className: "card-k", text: "真实流程引导需 api 模式" }));
    lock.append(el("p", { className: "hint", text: "本地文件模式为只读快照——任务判定必须走服务端真实状态。本地起服后以 ?src=api&port=NNNN 打开即可开始第一局；下面附录可看只读自证报告。" }));
    host.append(lock);
    await appendTeachAudit(host);
    return;
  }
  // ---- 主线：第一局任务链（真实动作 + 服务端现读完成态） ----
  const ctx = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  ctx.append(el("div", { className: "card-k", text: "当前玩家" }));
  const ctxText = el("p", { className: "hint", text: `赛季 ${SEASON} · 玩家 ${getPlayerId() || "游客（演示账户）"}——完成动作后回本页点「刷新完成状态」重查（完成态 = 服务端事实，与本页开合无关）。` });
  ctx.append(ctxText);
  const refreshBtn = el("button", { text: "刷新完成状态", className: "btn", attrs: { style: "margin-top:8px" } });
  ctx.append(refreshBtn);
  host.append(ctx);
  const questBox = el("div", { className: "cards", attrs: { style: "grid-template-columns:repeat(auto-fill,minmax(360px,1fr));margin-top:14px" } });
  host.append(questBox);
  const loadQuests = async (): Promise<void> => {
    const pid = getPlayerId() || "mvp-player";   // 点击时现读 ⛔ 渲染时快照（B181 走查实锤：注册后回本页刷新必须查新 pid——懒加载面板不重渲染）
    ctxText.textContent = `赛季 ${SEASON} · 玩家 ${getPlayerId() || "游客（演示账户）"}——完成动作后回本页点「刷新完成状态」重查（完成态 = 服务端事实，与本页开合无关）。`;
    questBox.textContent = "";
    refreshBtn.textContent = "查询中…";
    try {
      const st = await api.tutorialQuest(SEASON, pid);
      for (const q of st.quests) {
        const c = el("div", { className: "card", attrs: { style: q.passed ? "border-color:var(--ok);" : "" } });
        const head = el("div", { className: "card-k" });
        head.append(el("span", { text: `${q.passed ? "✓" : "○"} 任务 ${q.no} · ${q.title}` }));
        if (q.optional) head.append(el("span", { className: "badge", text: "选修" }));   // B195/E3：借钱关转选修——服务端 QUESTS optional 键
        head.append(el("span", { className: `badge ${q.passed ? "badge-ok" : "badge-src-api"}`, text: q.passed ? "已完成" : "待完成" }));
        c.append(head);
        c.append(el("p", { className: "hint", style: "margin-top:8px", text: q.task }));
        c.append(el("div", { className: "mono", attrs: { style: "font-size:12px;margin-top:6px;color:var(--ink-2)" }, text: `当前状态：${q.evidence}` }));
        c.append(el("div", { className: "hint", attrs: { style: "font-size:11px;margin-top:6px" }, text: q.hint }));
        if (q.target) {
          const goLabel: Record<string, string> = { "p-auth": "去账号 →", "p-console": "去主控台 →", "p-trade": "去交易台 →", "p-loan": "去贷款 →" };
          const go = el("button", { text: goLabel[q.target] ?? "去做 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
          go.addEventListener("click", () => {
            // B211：顶级导航改页签（data-page）——跨模块切路由键走事件（mt:goto-tab——
            // main.ts selectTab 收（B206/W9 先例）；路由键不变（服务端 q.target 契约零改））
            window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel: q.target } }));
          });
          c.append(go);
        }
        questBox.append(c);
      }
    } catch (e) {
      questBox.append(el("div", { className: "empty", text: `任务状态拉取失败：${errText(e)}` }));
    }
    refreshBtn.textContent = "刷新完成状态";
  };
  refreshBtn.addEventListener("click", () => void loadQuests());
  await loadQuests();
  // ---- 知识角（选修）：D188 15 关问答降级折叠区 ----
  const corner = el("details", { attrs: { style: "margin-top:18px" } });
  corner.append(el("summary", { text: "知识角（选修）· 15 关问答——市场与回测陷阱（判定服务端引擎同源）", attrs: { style: "cursor:pointer;color:var(--ink-2)" } }));
  const cbox = el("div");
  corner.append(cbox);
  host.append(corner);
  await renderKnowledgeCorner(cbox);
  await appendTeachAudit(host);
}

async function renderKnowledgeCorner(host: HTMLElement): Promise<void> {
  // D188 互动化 15 关（D190 降级知识角选修）：顺序解锁问答——进度 localStorage
  // 客户端自治（问答本就是自测性质 ⛔ 影响真实游戏状态——与服务端事实派生的
  // 主线任务链分道）；file 模式已在 renderTeaching 前置拦（到这里必为 api）。
  host.textContent = "";
  const { levels } = await api.teachingLevels();
  let done = loadTeachProgress();
  let active: number = levels.find(l => !done.includes(l.level))?.level ?? levels[levels.length - 1].level;

  const bar = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  bar.append(el("div", { className: "card-k", text: `通关进度：${done.length} / ${levels.length}` }));
  const barRow = el("div", { className: "row", style: "margin-top:8px;align-items:center" });
  for (const m of levels) {
    const b = el("span", { className: `badge ${done.includes(m.level) ? "badge-ok" : "badge-src-file"}`, attrs: { style: "cursor:pointer", title: `关 ${m.level} · ${m.title}` }, text: done.includes(m.level) ? `${m.level}✓` : `${m.level}` });
    b.addEventListener("click", () => { active = m.level; void renderKnowledgeCorner(host); });
    barRow.append(b);
  }
  const reset = el("button", { text: "重置进度", className: "btn", attrs: { style: "margin-left:12px" } });
  reset.addEventListener("click", () => { saveTeachProgress([]); void renderKnowledgeCorner(host); });
  barRow.append(reset);
  bar.append(barRow);
  host.append(bar);

  const grid = el("div", { className: "cards", attrs: { style: "grid-template-columns:repeat(auto-fill,minmax(360px,1fr));margin-top:14px" } });
  host.append(grid);
  for (const m of levels) {
    const idx = levels.findIndex(x => x.level === m.level);
    const prev = idx > 0 ? levels[idx - 1].level : null;
    const unlocked = idx === 0 || done.includes(prev as number);
    const isDone = done.includes(m.level);
    const isActive = m.level === active;
    const c = el("div", { className: "card", attrs: { style: (isDone ? "border-color:var(--ok);" : "") + (isActive ? "box-shadow:0 0 0 2px var(--accent);" : "") } });
    const head = el("div", { className: "card-k" });
    head.append(el("span", { text: `关 ${m.level} · ${m.title}` }));
    const tag = el("span", { className: `badge ${isDone ? "badge-ok" : unlocked ? "badge-src-api" : "badge-src-file"}`, text: isDone ? "已通关" : unlocked ? TEACH_KIND_LABEL[m.kind] : "🔒 未解锁" });
    head.append(tag);
    c.append(head);
    if (!unlocked) {
      c.append(el("p", { className: "hint", text: "先过上一关解锁。" }));
      grid.append(c);
      continue;
    }
    if (!isActive) {
      c.append(el("p", { className: "hint", text: "点头顶进度条里的关号进入本关。" }));
      grid.append(c);
      continue;
    }
    // 当前关：拉取完整面（场景 + 选项——答案在服务端 ⛔ 下发）
    const lv: TeachingLevelPayload = await api.teachingLevel(m.level);
    c.append(el("p", { className: "hint", style: "margin-top:8px", text: `${TEACH_KIND_LABEL[m.kind]} · ${lv.task}` }));
    const sc = el("div", { className: "mono", attrs: { style: "font-size:12px;margin-top:8px;color:var(--ink-2)" } });
    for (const [k, v] of Object.entries(lv.scenario)) {
      sc.append(el("div", { text: `${k}：${v}` }));
    }
    c.append(sc);
    const btnRow = el("div", { className: "row", style: "margin-top:10px;flex-wrap:wrap" });
    const result = el("div", { attrs: { style: "margin-top:10px" } });
    for (const o of lv.options) {
      const btn = el("button", { text: o.label, className: "btn" });
      btn.addEventListener("click", async () => {
        for (const b of Array.from(btnRow.children)) (b as HTMLButtonElement).disabled = true;
        btn.textContent = "判定中…";
        try {
          const r: TeachingAttempt = await api.teachingAttempt(m.level, o.id);
          result.textContent = "";
          const verdict = el("div", { className: `badge ${r.passed ? "badge-ok" : "badge-bad"}`, text: r.passed ? "✓ 通关" : "✗ 再试一次" });
          result.append(verdict);
          result.append(el("p", { className: "mono", style: "margin-top:6px;font-size:12px", text: r.outcome }));
          result.append(el("p", { className: "hint", text: r.explanation }));
          const evKeys = Object.entries(r.engine.evidence);
          if (evKeys.length) {
            const ev = el("div", { className: "mono", attrs: { style: "font-size:11px;margin-top:6px;color:var(--ink-2)" } });
            ev.append(el("div", { text: `引擎证据（关 ${r.engine.level} · 机检 ${r.engine.check_passed === null ? "无（阅读关）" : r.engine.check_passed ? "PASS" : "FAIL"}）：` }));
            for (const [k, v] of evKeys) ev.append(el("div", { text: `  ${k} = ${v}` }));
            result.append(ev);
          }
          if (r.passed) {
            done = loadTeachProgress();
            if (!done.includes(m.level)) {
              done.push(m.level);
              saveTeachProgress(done);
            }
            const next = el("button", { text: "下一关 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
            next.addEventListener("click", () => void renderKnowledgeCorner(host));
            result.append(next);
            toast(`关 ${m.level}「${m.title}」通关`, "ok");
          } else {
            for (const b of Array.from(btnRow.children)) (b as HTMLButtonElement).disabled = false;
            btn.textContent = o.label;
          }
        } catch (e) {
          result.textContent = "";
          result.append(el("div", { className: "empty", text: `判定失败：${errText(e)}` }));
          for (const b of Array.from(btnRow.children)) (b as HTMLButtonElement).disabled = false;
          btn.textContent = o.label;
        }
      });
      btnRow.append(btn);
    }
    c.append(btnRow, result);
    grid.append(c);
  }
}

// ============================================================
// P7 结算与排名（破坏性操作二次确认）
// ============================================================
export async function renderSettle(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("赛季结算与盲池分位", "结算 = 赛季收口：服务端重算净值 + 结清负债利息 + 触发强平时自动变现。结算后不可撤销"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("p", { className: "hint", text: "本地文件模式不支持结算交互——以 ?src=api&port=NNNN 打开后使用。" }));
    host.append(c);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文徽章——单结算按钮随会话玩家显隐
  if (!getSecret() && !getAuthToken()) {
    const c = el("div", { className: "card", style: "border-color:var(--warn)" });
    c.append(el("div", { className: "card-k", text: "先登录或输入管理口令" }),
      el("p", { className: "hint", text: "查询盲池分位需注册账户登录（「我的·账号」）或管理口令其一；批量/单结算仍为管理操作——需管理口令。" }));
    host.append(c);
  }
  const row = el("div", { className: "row", style: "margin-top:12px" });
  const rankBtn = el("button", { text: "查询盲池分位（服务端重算）", className: "btn" });
  const settleBtn = el("button", { text: "赛季结算（终态定版 + 强平自动变现）", className: "btn btn-danger" });
  const adv = el("details", { className: "adv-claim" });
  adv.append(el("summary", { text: "高级申报（可选）——报你自己的收益率，看服务端重算认不认" }));
  const claimIn = el("input", { attrs: { value: "{}", placeholder: 'JSON，例 {"cum_ret":"0.05"}，留空 {} 即不申报', style: "max-width:280px" } }) as HTMLInputElement;
  adv.append(claimIn);
  row.append(rankBtn, settleBtn);
  host.append(row);
  host.append(adv);
  // D178（B157）：单结算当前玩家（additive——会话玩家非空才显示；上方批量按钮语义 ⛔ 动）
  const curPid = getPlayerId();
  if (curPid) {
    const soloRow = el("div", { className: "row", style: "margin-top:12px" });
    const soloBtn = el("button", { text: `单结算当前玩家 ${curPid}`, className: "btn" });
    soloBtn.addEventListener("click", async () => {
      if (!getSecret()) {     toast("未输入管理口令——管理操作需口令，请到「游戏主控台」输入", "err", 4200); return; }
      if (!await confirmModal(`确认单结算玩家 ${curPid}？`,
        `单结算 = 仅结算该玩家（赛季保持进行中，其余玩家不受影响）；重复结算会重复计息。是否继续？`, false)) return;
      soloBtn.textContent = "单结算中…";
      try {
        const r = await api.settle({}, curPid);
        showSettleOut(r, `单结算 ${curPid}`);
        toast(`单结算 ${curPid} 完成`, "ok");
        sfx("settle");   // B210/C10：结算回执锣
        void checkAchievements();   // B210/C11：结算面成就同检（单结算路径幂等——已见不重复庆）
        try { acct = await api.account(); } catch { /* 瞬时失败可容忍 */ }
        mtAcctChanged();   // B212/D219：结算计息/强平变净值——HUD/twin/数据面板随动
      } catch (e) { toast(`单结算失败（未入季玩家先到主控台入季）：${errText(e)}`, "err"); }
      soloBtn.textContent = `单结算当前玩家 ${curPid}`;
    });
    soloRow.append(soloBtn);
    host.append(soloRow);
  }
  const out = el("div", { className: "col", style: "margin-top:16px" });
  host.append(out);

  // D178（B157）：settle 结果展示共享（批量/单结算同形——SettleResult 形状不因 pid 变化）
  function showSettleOut(r: SettleResult, tag: string = "赛季结算"): void {
    out.textContent = "";
    const cards = el("div", { className: "cards" });
    for (const [k, v] of Object.entries(r.official)) cards.append(card(k, String(v)));
    out.append(cards);
    out.append(el("div", { className: "hint", style: "margin-top:8px", text: `【${tag}】官方口径 = ` + r.recompute }));
    const div = el("div", { className: "grid-2", style: "margin-top:16px" });
    const lc = el("div", { className: "card" });
    lc.append(el("div", { className: "card-k", text: "负债结算" }));
    if (r.loan) {
      lc.append(el("p", { className: "mono", text: `本金 ${fmt.money(r.loan.loan_principal)}｜应计 ${fmt.money(r.loan.interest_accrued)}` }));
    } else lc.append(el("p", { className: "hint", text: "零负债——贷款计息跳过" }));
    if (r.margin_call) {
      lc.append(el("p", { className: "status-err", text: "⚠ margin_call 触发——强平清算已执行/检查" }));
    }
    div.append(lc);
    const dc = el("div", { className: "card" });
    dc.append(el("div", { className: "card-k", text: "申报对拍" }));
    if (r.diverged) {
      const keys = Object.keys(r.divergence);
      dc.append(el("p", { className: "status-err", text: "申报与官方口径失配（服务端不采纳自报）：" + keys.join("、") }));
      for (const k of keys) {
        const dv = r.divergence[k];
        dc.append(el("p", { className: "hint mono", text: k + "：client=" + String(dv.client ?? "未报") + " vs server=" + String(dv.server) }));
      }
    } else {
      dc.append(el("p", { className: "status-ok", text: "申报与官方口径逐位一致 ✓" }));
    }
    dc.append(el("p", { className: "hint", text: `官方值：${Object.entries(r.official).map(([k, v]) => `${k}=${v}`).join(" ｜ ")}` }));
    div.append(dc);
    out.append(div);
  }

  rankBtn.addEventListener("click", async () => {
    if (!getSecret() && !getAuthToken()) {     toast("查询分位需先注册/登录（「我的·账号」），或到「游戏主控台」输入管理口令", "err", 4200); return; }
    // D209（B203/W2）：首查诚实 ETA——全量重算实测 13-14.5s（旧 15s abort 静默失败根因）；
    // 服务端按季缓存后复查即时。
    rankBtn.textContent = "计算中…（首次约 15 秒，本赛季之后秒出）";
    try {
      const r = await api.rank();
      const cards = el("div", { className: "cards" });
      cards.append(card("分位（官方口径）", r.official.value, `source=${r.official.source}`, true));
      for (const [k, v] of Object.entries(r.diagnostics)) {
        cards.append(innerDiag(k, v));
      }
      out.textContent = "";
      out.append(cards, el("div", { className: "hint", text: r.recompute }));
      toast(r.cache_hit === true
        ? "分位秒出（服务端按季缓存——分位与玩家无关，全季同值）"
        : "分位算好了（首次全量计算——本季度之后再查秒出）", "ok", 4200);
    } catch (e) { toast(`查询分位失败（多为缺合成盘注册快照，或未登录且无管理口令）：${errText(e)}`, "err"); }
    rankBtn.textContent = "查询盲池分位（服务端重算）";
  });
  settleBtn.addEventListener("click", async () => {
    if (!getSecret()) {     toast("未输入管理口令——管理操作需口令，请到「游戏主控台」输入", "err", 4200); return; }
    let claim: Record<string, unknown> = {};
    const raw = claimIn.value.trim();
    if (raw && raw !== "{}") {
      try { claim = JSON.parse(raw); } catch { toast("申报内容不是有效的 JSON——已按空申报处理", "err"); }
    }
    if (!await confirmModal("确认赛季结算？",
      "settle 将按服务端规则：重算对拍（申报值与官方口径失配会被记录）→ 负债计息 → 强平线检查（触发时持仓变现 auto_repay 开关语义）。此操作会演化账户状态——是否继续？")) return;
    settleBtn.textContent = "结算中…";
    try {
      const r = await api.settle(claim);
      showSettleOut(r);   // D178（B157）：展示提取共享（单结算同形复用——语义零漂移）
      toast("结算完成——账户负债/强平态按服务端规则演化", "ok");
      sfx("settle");   // B210/C10：结算回执锣
      void checkAchievements();   // B210/C11：survivor/medalist/tier_legend 成就检测（结算授予）
      // 回刷相关面板缓存
      try { acct = await api.account(); } catch { /* file/瞬时失败可容忍 */ }
      mtAcctChanged();   // B212/D219：批量结算全玩家净值演化——HUD/twin/数据面板随动
    } catch (e) { toast(`settle 失败：${errText(e)}`, "err"); }
    settleBtn.textContent = "赛季结算（终态定版 + 强平自动变现）";
  });
}

function innerDiag(k: string, v: string): HTMLElement {
  const inner = el("div", { className: "card" });
  const kk = el("div", { className: "card-k" }); kk.append(el("span", { text: k }));
  inner.append(kk);
  inner.append(el("div", { className: "card-v", style: "font-size:18px", text: v }));
  return inner;
}

// ============================================================
// P9 生成器说明书（docs/02 §7 屏 9——D163 三期/D165/D166）
// ============================================================
export async function renderManual(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("生成器说明书", "赛季结束后揭示：生成器家族、噪声底、基准分布与完美前视上界"));
  let m: GeneratorManualView;
  try {
    m = await api.manual();
  } catch (e) {
    // file 模式缺拷贝 / api 模式 404（SYNTH 快照或 audit 读数缺 = 前置未跑）——显式空态 ⛔ 假接线
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "说明书数据不可得" }),
      el("p", { className: "hint", text: `${errText(e)}\nfile 模式需 manual.json 运行时拷贝（与 snapshot.json 同目录同口径）；api 模式 404 = 前置未跑（先跑 pipelines/alpha_scan.py + season e2e settle 使 SYNTH 快照与 audit 读数就位）。` }));
    host.append(g);
    return;
  }

  // ---- 头排卡：赛季 / 家族 / 噪声底 ----
  const cards = el("div", { className: "cards" });
  cards.append(
    card("赛季", m.season_id, `盲盘与说明书面共用 season_id（混淆面在揭示期后可验证）`),
    card("生成器家族", m.generator_family, "家族命名由服务端现读"),
  );
  if (m.noise_floor === null) {
    cards.append(card("噪声底", "未评估", "暂未评估（如实缺省，不虚构读数）"));
  } else {
    cards.append(card("噪声底", String(m.noise_floor), "服务端 caller 声明值"));
  }
  host.append(cards);

  // ---- 基准分布（五基准——服务端现算 ⛔ 前端第二套口径）----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "基准分布" }), el("span", { className: "hint", text: "五基准同数同窗同权公平——数值按服务端原样展示" }));
    host.append(h); }
  const bWrap = el("div", { className: "tbl-wrap" });
  const bt = el("table");
  const bthead = el("thead");
  const bthr = el("tr");
  for (const t of ["基准", "sharpe", "cum_ret", "max_dd"]) bthr.append(el("th", { text: t }));
  bthead.append(bthr);
  const btbody = el("tbody");
  for (const [name, mm] of Object.entries(m.baseline_suite)) {
    const tr = el("tr");
    tr.append(el("td", { text: name }),
      el("td", { className: "mono", text: mm.sharpe }),
      el("td", { className: "mono", text: mm.cum_ret }),
      el("td", { className: "mono", text: mm.max_dd }));
    btbody.append(tr);
  }
  bt.append(bthead, btbody);
  bWrap.append(bt);
  host.append(bWrap);

  // ---- Oracle 完美前视上界 ----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "Oracle 完美前视上界" }), el("span", { className: "hint", text: "先视全窗逐日 argmax——MVP proxy（真参数 oracle 留 L2 参数化档）" }));
    host.append(h); }
  const o = m.oracle_upper_bound;
  const pickedUniq = new Set(o.picked).size;
  const ocards = el("div", { className: "cards" });
  ocards.append(
    card("sharpe", o.sharpe),
    card("cum_ret", o.cum_ret),
    card("max_dd", o.max_dd),
        card("picked 覆盖", `${pickedUniq} 只 / ${o.picked.length} bar`, `逐 bar 最优标的（平局取字典序首）——此处仅展示覆盖摘要`),
  );
  host.append(ocards);

  // ---- 生成器红利（反向指标闭环）----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "生成器红利" }), el("span", { className: "hint", text: "中位回报高于门槛 ⇒ 生成器存在红利，下季 difficulty 自动升档（门槛为产品假设值）" }));
    host.append(h); }
  const d = m.generator_dividend;
  const dcards = el("div", { className: "cards" });
  dcards.append(
    card("注册玩家", String(d.n_players)),
    card("红利 median", d.median),
    card("threshold", d.threshold, "GENERATOR_DIVIDEND_THRESHOLD 服务端常量"),
  );
  const vCard = el("div", { className: "card" });
  vCard.append(el("div", { className: "card-k", text: "结论" }));
  vCard.append(el("div", { className: "card-v", text: d.verdict }));
  if (d.verdict !== "OK") vCard.style.borderColor = "var(--warn)";
  dcards.append(vCard);
  host.append(dcards);
  if (d.suggestion.length) {
    const sug = el("div", { className: "hint", style: "margin-top:8px" });
    sug.append(el("span", { text: "建议：" + d.suggestion.join(" / ") }));
    host.append(sug);
  }

  // ---- 闸门读数（audit 现读注入 ⛔ 硬编码）----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "审计读数" }), el("span", { className: "hint", text: "由服务端审计读数实时注入（改审计 ⇒ 此处随动）" }));
    host.append(h); }
  const gWrap = el("div", { className: "tbl-wrap" });
  const gt = el("table");
  const gthead = el("thead");
  const gthr = el("tr");
  for (const t of ["读数", "值"]) gthr.append(el("th", { text: t }));
  gthead.append(gthr);
  const gtbody = el("tbody");
  for (const [k, v] of Object.entries(m.gate_readings)) {
    const tr = el("tr");
    tr.append(el("td", { text: k }), el("td", { className: "mono", text: String(v) }));
    gtbody.append(tr);
  }
  gt.append(gthead, gtbody);
  gWrap.append(gt);
  host.append(gWrap);

  host.append(el("div", { className: "hint", style: "margin-top:14px", text: "口径注记：数值字段按服务端原样展示（前端不重算）；基准/完美上界由服务端现算。" }));
}

// ============================================================
// P10 T1 策略工作台（D169——D167/D168 三期前端面：dsl.py/runner.py/backtest 端点的用户工作台）
// ============================================================

// 示例树 = 动量 top_k(returns(5), k=2, rp=5)（E111/E112 探针同款示例树）
const SAMPLE_DSL: string = [
  "{",
  '  "op": "top_k",',
  "  \"args\": [",
  '    { "op": "returns", "args": [ { "op": "close", "args": [], "params": {} } ], "params": { "n": 5 } }',
  "  ],",
  '  "params": { "k": 2, "rebalance_period": 5 }',
  "}",
].join("\n");

export async function renderBacktest(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("策略工作台",
    "积木回测：JSON 算子树（15 个白名单算子，根必须 top_k）→ 服务端执行（前视防线）→ 试验计数 N 递增；数据面 = 合成盘快照"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "本地文件模式不支持回测" }),
      el("p", { className: "hint", text: "回测需注册账户登录或管理口令（服务端记账）——以 ?src=api&port=NNNN 打开后操作。" }));
    host.append(c);
    return;
  }
  if (!getSecret() && !getAuthToken()) {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "先登录或输入管理口令" }),
      el("p", { className: "hint", text: "运行回测需注册账户登录（「我的·账号」）或管理口令其一。" }));
    host.append(c);
  }

  // ---- 树编辑器（textarea + 示例树预填）----
  { const h = el("div", { className: "panel-head", style: "margin-top:18px" });
    h.append(el("h2", { text: "策略树（JSON IR）" }), el("span", { className: "hint", text: '三键树 {"op","args","params"}——validate_dsl 服务端先验 400（白名单/类别链/参数域/走私拒）' }));
    host.append(h); }
  const ta = el("textarea", {
    attrs: {
      rows: "10", spellcheck: "false",
      style: "width:100%;max-width:860px;font-family:var(--font-mono);font-size:12.5px;line-height:1.7;background:var(--bg-2);color:var(--ink-1);border:1px solid var(--line-1);border-radius:var(--radius-lg);padding:10px 12px;resize:vertical",
    },
  }) as HTMLTextAreaElement;
  ta.value = SAMPLE_DSL;
  const sampleBtn = el("button", { text: "填入示例树（动量 top_k）", className: "btn" });
  const runBtn = el("button", { text: "运行回测", className: "btn btn-accent" });
  const row = el("div", { className: "row", style: "margin-top:10px;gap:10px" });
  row.append(sampleBtn, runBtn);
  host.append(ta, row);
  const out = el("div", { className: "col", style: "margin-top:16px" });
  host.append(out);

  sampleBtn.addEventListener("click", () => { ta.value = SAMPLE_DSL; toast("已填入示例树（与实验室既有探针同源）", "ok"); });

  runBtn.addEventListener("click", async () => {
    if (!getSecret() && !getAuthToken()) {     toast("运行回测需先注册/登录（「我的·账号」），或到「游戏主控台」输入管理口令", "err", 4200); return; }
    let dsl: unknown;
    try { dsl = JSON.parse(ta.value); } catch { toast("编辑器内容不是合法 JSON——请先修正", "err"); return; }
    if (typeof dsl !== "object" || dsl === null || Array.isArray(dsl)) {
      toast("dsl 必须为 JSON 对象（算子树三键形态）", "err");
      return;
    }
    runBtn.textContent = "回测中…";
    try {
      const r = await api.backtest(dsl);
      out.textContent = "";
      // ---- 结果：metrics 主排 + 记账/窗面副排（Decimal 字符串原样展示——D20 ⛔ 前端重算）----
      const m = el("div", { className: "cards" });
      m.append(
        card("sharpe", r.metrics.sharpe, "服务端单源口径（非年化）", true),
        card("cum_ret", r.metrics.cum_ret, "全窗累计收益（服务端原样数值）"),
        card("max_dd", r.metrics.max_dd, "最大回撤（服务端原样数值）"),
      );
      out.append(m);
      const s = el("div", { className: "cards", style: "margin-top:12px" });
      s.append(
        card("试验 N", String(r.experiment_N), "服务端记账（试验次数只增不可重置）"),
        card("时间步", String(r.n_ts)),
        card("标的数", String(r.n_symbols)),
        card("窗口", r.window, "SYNTH 盘面（非 BLIND/LIVE——玩家实验在合成盘）"),
      );
      out.append(s);
      out.append(el("div", { className: "hint", style: "margin-top:10px", text: "口径注记：w_i 只用 ≤i 收盘、吃 i→i+1 段收益（前视防线——改末 bar 不改前段）；strategy_hash = params_hash = sha256(canonical tree JSON)（DSL 无独立超参面——同源双记）；split = PURGED_EMBARGO。" }));
      toast(`回测完成——试验 N = ${r.experiment_N}（记账已落）`, "ok");
    } catch (e) {
      // 拒面显式解译（401/400/404/503——D168 端点语义）⛔ 静默吞错
      out.textContent = "";
      const c = el("div", { className: "card", attrs: { style: "border-color:var(--danger);margin-top:0" } });
      const msg = errText(e);
      const code = e instanceof Error && "code" in e ? Number((e as { code?: number }).code) : 0;
      let diag = "";
      if (code === 401) diag = "未登录且口令不符——先到「我的·账号」注册/登录，或检查「游戏主控台」口令与启动服务端时是否一致";
      else if (code === 400) diag = "validate_dsl 拒（白名单/类别链/参数域/未声明参数/根非 top_k）——按报文修树";
      else if (code === 404) diag = "SYNTH 快照不可得——前置未跑（先跑 pipelines/alpha_scan.py 使 synth_snapshot.json 就位）";
      else if (code === 503) diag = "synth 快照数据面拒（缺格/空窗/非正价——数据面归一）——检查快照完整性";
      else diag = "请求未达——api 模式先确认 server 已起 + port 正确";
      c.append(el("div", { className: "card-k", text: `回测被拒（HTTP ${code}）` }),
        el("p", { className: "mono", style: "font-size:12px", text: msg }),
        el("p", { className: "hint", text: diag }));
      out.append(c);
      toast(`回测被拒：${msg}`, "err", 5200);
    }
    runBtn.textContent = "运行回测";
  });

  // ---- 算子注册表参考（15 算子——与服务端 dsl.py _OPS 双写，D100 注记义务）----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "算子注册表" }), el("span", { className: "hint", text: "15 个算子——与服务端算子注册表同步维护；weights 不可作输入——根必须 top_k" }));
    host.append(h); }
  const OPS_REF: Array<[string, string, string, string]> = [
    ["close", "0", "—", "收盘价序列（num）"],
    ["const", "0", "v", "常数序列（有限数值域）"],
    ["returns", "1", "n", "n 日收益"],
    ["sma", "1", "n", "简单滚动均值"],
    ["ema", "1", "span", "指数滚动均值"],
    ["stdev", "1", "n", "滚动标准差"],
    ["cs_rank", "1", "—", "截面降序名次 0=最大（平局字典序——确定性）"],
    ["gt / lt", "2 / 2", "—", "比较（输出 bool）"],
    ["cross_above / cross_below", "2 / 2", "—", "上穿 / 下穿（输出 bool）"],
    ["and / or / not", "2 / 2 / 1", "—", "布尔组合"],
    ["top_k", "1", "k, rebalance_period", "根算子：每 rp bar 重选 top-k、1/k 等权、候选不足留现金（输出 weights）"],
  ];
  const oWrap = el("div", { className: "tbl-wrap" });
  const ot = el("table");
  const othead = el("thead");
  const othr = el("tr");
  for (const t of ["算子", "arity", "params", "说明"]) othr.append(el("th", { text: t }));
  othead.append(othr);
  const otbody = el("tbody");
  for (const [op, arity, params, desc] of OPS_REF) {
    const tr = el("tr");
    tr.append(el("td", { className: "mono", text: op }), el("td", { className: "mono", text: arity }),
      el("td", { className: "mono", text: params }), el("td", { text: desc }));
    otbody.append(tr);
  }
  ot.append(othead, otbody);
  oWrap.append(ot);
  host.append(oWrap);
  host.append(el("div", { className: "hint", style: "margin-top:12px", text: "教学注记：任何白名单外的 op（eval/exec/__import__/open…）一律拒——T1 面结构性根除任意代码执行；未声明参数拒（center=True 走私防线——居中窗口即未来信息）；I6 禁区键（seed/secret/hmac）树内拒；节点 64/深度 8 上限。" }));
}

// ============================================================
// P13 ML 实验室（B179 T2 Pyodide 档——docs/07 §一 T2/I4 + §六）
// 浏览器内 WASM CPython 训练（服务端 ⛔ 执行用户 Python——T2 安全面）；
// 模型只输出信号（目标仓位——I4 信号-only ⛔ 成交价）；正式成绩只认服务端
// 权威重跑（POST ml/experiment——AST 泄漏扫描 + 记账 N 递增）；
// 数据集含中性名陷阱列（误用即未来信息 ⇒ 成绩作废——训练前置换自检双拦）。
// ============================================================

// Pyodide 最小接口声明（tsc strict——⛔ any；实测版本边界 docs/07 §1.1 M0-P1）
interface PyodideIface {
  runPythonAsync: (code: string) => Promise<unknown>;
  loadPackage: (names: string | string[]) => Promise<unknown>;
  globals: { get: (name: string) => unknown; set: (name: string, value: unknown) => void };
}

declare global {
  interface Window { loadPyodide?: (opts: { indexURL: string }) => Promise<PyodideIface>; }
}

const PYODIDE_VERSION = "0.27.7";   // 实测版本（M0-P1 探针回填——⛔ 凭记忆升级）
const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

let pyodideReady: Promise<PyodideIface> | null = null;

function ensurePyodide(onStatus: (s: string) => void): Promise<PyodideIface> {
  if (pyodideReady) return pyodideReady;
  const p = (async (): Promise<PyodideIface> => {
    onStatus("拉取 Pyodide 运行时（CDN ~10 MB，首次较慢）…");
    await new Promise<void>((resolve, reject) => {
      if (window.loadPyodide) { resolve(); return; }
      const s = document.createElement("script");
      s.src = PYODIDE_BASE + "pyodide.js";
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Pyodide CDN 脚本加载失败（本面板需联网拉运行时）"));
      document.head.append(s);
    });
    const lp = window.loadPyodide;
    if (!lp) throw new Error("Pyodide 加载异常：window.loadPyodide 缺席");
    const py = await lp({ indexURL: PYODIDE_BASE });
    onStatus("加载 numpy / scikit-learn 包…");
    await py.loadPackage(["numpy", "scikit-learn"]);
    onStatus("Pyodide 就绪（浏览器内 Python）");
    return py;
  })();
  pyodideReady = p;
  p.catch(() => { pyodideReady = null; });   // 失败解除缓存——重试可再进
  return p;
}

// 示例模板（确定性 Ridge + 动量特征 + purged 切分——⛔ 引号内出现反引号/模板插值）
const ML_TEMPLATE: string = `import json
import numpy as np
from sklearn.linear_model import Ridge

rows = json.loads(DATA_JSON)   # harness 注入的数据集行（ts/symbol_id/close/volume/陷阱列）
tss = sorted({r["ts"] for r in rows})
syms = sorted({r["symbol_id"] for r in rows})
ti = {t: i for i, t in enumerate(tss)}
si = {s: j for j, s in enumerate(syms)}
n_ts, n_sym = len(tss), len(syms)
px = np.zeros((n_ts, n_sym))
for r in rows:
    px[ti[r["ts"]], si[r["symbol_id"]]] = r["close"]

# 特征：动量族（只用 <=t 收盘——列名显式取舍，严禁整表倾倒）
def mom(n):
    out = np.zeros_like(px)
    out[n:] = px[n:] / px[:-n] - 1.0
    return out
feats = np.stack([mom(1), mom(2), mom(3)], axis=2)    # (T, S, f)
R = px[1:] / px[:-1] - 1.0                            # R[i] = tss[i] -> tss[i+1] 段收益

# purged 切分：前 70% 训练 / 后 30% 验证；标签窗口 1 => 边界前后各让 1 段（purge+embargo）
warm = 3
cut = warm + max(1, int((n_ts - warm) * 0.7))
tr_t = list(range(warm, cut - 1))
va_t = list(range(cut + 1, n_ts - 1))
Xtr = feats[tr_t].reshape(-1, 3)
ytr = R[tr_t].reshape(-1)
Xva = feats[va_t].reshape(-1, 3)
model = Ridge(alpha=1.0)
model.fit(Xtr, ytr)
pred = model.predict(Xva).reshape(len(va_t), n_sym)

# 验证段信号 -> 目标仓位（截面 top 1/3 等权做多，其余现金）
W = np.zeros((len(va_t), n_sym))
for k in range(len(va_t)):
    order = np.argsort(-pred[k])
    pick = order[: max(1, n_sym // 3)]
    W[k, pick] = 1.0 / len(pick)
weights = [{"ts": tss[va_t[k]], "sym": syms[j], "w": round(float(W[k, j]), 6)}
           for k in range(len(va_t)) for j in range(n_sym) if W[k, j] > 0]
RESULT_JSON = json.dumps({"weights": weights})`;

// 陷阱列置换（确定性 LCG 洗牌——训练后自检用：模型忽略陷阱列 => 两次输出全等）
function permuteCanaryRows(rows: MlDatasetRow[]): MlDatasetRow[] {
  const vals = rows.map(r => r.f_aux_07);
  let seed = 20260101;
  const idx = vals.map((_, i) => i);
  for (let i = idx.length - 1; i > 0; i--) {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    const j = seed % (i + 1);
    const t = idx[i]; idx[i] = idx[j]; idx[j] = t;
  }
  return rows.map((r, i) => ({ ...r, f_aux_07: vals[idx[i]] }));
}

function parseWeightsResult(raw: unknown): MlWeight[] {
  if (typeof raw !== "string" || !raw) {
    throw new Error("代码未产出结果（约定：设 RESULT_JSON = json.dumps({\"weights\": [...]})）");
  }
  const parsed = JSON.parse(raw) as { weights?: unknown };
  const ws = parsed.weights;
  if (!Array.isArray(ws) || ws.length === 0) {
    throw new Error("RESULT_JSON.weights 必须为非空列表（模型须输出目标仓位信号）");
  }
  const out: MlWeight[] = [];
  for (const w of ws) {
    if (typeof w !== "object" || w === null || Array.isArray(w)) {
      throw new Error("weights 行结构不对（须含 ts/sym/w 三键）");
    }
    const r = w as Record<string, unknown>;
    if (typeof r.ts !== "string" || typeof r.sym !== "string" || typeof r.w !== "number") {
      throw new Error("weights 行类型不对（ts/sym 字符串 + w 数值）");
    }
    out.push({ ts: r.ts, sym: r.sym, w: r.w });
  }
  return out;
}

export async function renderML(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("ML 实验室（浏览器训练）",
    "T2 档：在浏览器里用 Python（Pyodide）训模型——服务端不执行你的代码；模型只输出信号（目标仓位），正式成绩只认服务端权威重跑；数据集里埋有中性名陷阱列，误用即未来信息、成绩作废"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "本地文件模式不支持 ML 实验" }),
      el("p", { className: "hint", text: "训练数据集与实验提交需连服务端——本地起服后以 ?src=api&port=NNNN 打开后使用。" }));
    host.append(c);
    return;
  }

  // ---- 步骤 ①：数据集（公开读面） ----
  const step1 = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  step1.append(el("div", { className: "card-k", text: "① 拉取训练数据集（合成盘 SYNTH）" }),
    el("p", { className: "hint", text: "行 = ts × symbol（close/volume + 陷阱列）；陷阱列真实世界里当下时刻不可知——模型用到它 = 偷看未来。" }));
  const dsBtn = el("button", { text: "拉取数据集", className: "btn btn-accent" });
  const dsOut = el("div", { attrs: { style: "margin-top:10px" } });
  step1.append(dsBtn, dsOut);
  host.append(step1);

  // ---- 步骤 ②：Pyodide 运行时 ----
  const step2 = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  step2.append(el("div", { className: "card-k", text: "② 浏览器 Python 运行时（Pyodide）" }),
    el("p", { className: "hint", text: "首次从 CDN 拉取（需联网）；可用包实测：numpy / pandas / scikit-learn / statsmodels——深度学习框架不进浏览器档。" }));
  const rtBtn = el("button", { text: "加载运行时", className: "btn" });
  const rtOut = el("div", { className: "mono", attrs: { style: "margin-top:8px;font-size:12px;color:var(--ink-2)" } });
  step2.append(rtBtn, rtOut);
  host.append(step2);

  // ---- 步骤 ③：训练（编辑器 + 浏览器内执行） ----
  const step3 = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  step3.append(el("div", { className: "card-k", text: "③ 训练（浏览器内执行你的 Python）" }),
    el("p", { className: "hint", text: "约定：数据从 DATA_JSON 读；结果设 RESULT_JSON = json.dumps({\"weights\": [...]})——weights = 目标仓位信号（只输出信号，不输出价格）。训练后会自动做陷阱列置换自检（两次输出须全等——代码须确定性，含随机请先固定种子）。" }));
  const ta = el("textarea", {
    attrs: {
      rows: "18", spellcheck: "false",
      style: "width:100%;max-width:860px;font-family:var(--font-mono);font-size:12.5px;line-height:1.7;background:var(--bg-2);color:var(--ink-1);border:1px solid var(--line-1);border-radius:var(--radius-lg);padding:10px 12px;resize:vertical",
    },
  }) as HTMLTextAreaElement;
  ta.value = ML_TEMPLATE;
  const tplBtn = el("button", { text: "填入示例模板（Ridge 动量）", className: "btn" });
  const trainBtn = el("button", { text: "训练（浏览器内）", className: "btn btn-accent" });
  const trRow = el("div", { className: "row", style: "margin-top:10px;gap:10px" });
  trRow.append(tplBtn, trainBtn);
  const trOut = el("div", { attrs: { style: "margin-top:10px" } });
  step3.append(ta, trRow, trOut);
  host.append(step3);

  // ---- 步骤 ④：提交实验（服务端权威重跑 + 记账） ----
  const step4 = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  step4.append(el("div", { className: "card-k", text: "④ 提交实验（服务端重跑出正式成绩）" }),
    el("p", { className: "hint", text: "提交 = 源码 + 信号：服务端做泄漏静态扫描（未来函数/居中窗口/陷阱列引用——命中即拒）+ 用你的目标仓位权威重跑（同一套撮合语义）+ 记账 N 递增。" }));
  const submitBtn = el("button", { text: "提交实验", className: "btn btn-accent" });
  submitBtn.disabled = true;
  const subOut = el("div", { attrs: { style: "margin-top:10px" } });
  step4.append(submitBtn, subOut);
  host.append(step4);

  // ---- 面板内状态 ----
  let dataset: MlDatasetView | null = null;
  let weights: MlWeight[] | null = null;
  let canaryClean = false;

  dsBtn.addEventListener("click", async () => {
    dsBtn.textContent = "拉取中…";
    try {
      dataset = await api.mlDataset();
      dsOut.textContent = "";
      const m = el("div", { className: "cards" });
      m.append(
        card("时间步", String(dataset.n_ts)),
        card("标的数", String(dataset.n_symbols)),
        card("窗口", dataset.window),
        card("行数", String(dataset.rows.length), "ts × symbol 全格行（含陷阱列）"),
      );
      dsOut.append(m);
      const prev = el("div", { className: "tbl-wrap", attrs: { style: "margin-top:10px;max-height:200px;overflow:auto" } });
      const t = el("table");
      const thead = el("thead");
      const thr = el("tr");
      for (const c of dataset.columns) thr.append(el("th", { text: c }));
      thead.append(thr);
      const tb = el("tbody");
      for (const r of dataset.rows.slice(0, 8)) {
        const tr = el("tr");
        tr.append(el("td", { className: "mono", text: r.ts }),
          el("td", { className: "mono", text: r.symbol_id }),
          el("td", { className: "mono", text: String(r.close) }),
          el("td", { className: "mono", text: String(r.volume) }),
          el("td", { className: "mono", text: r.f_aux_07 === null ? "—" : String(r.f_aux_07) }));
        tb.append(tr);
      }
      t.append(thead, tb);
      prev.append(t);
      dsOut.append(prev, el("div", { className: "hint", style: "margin-top:6px", text: `预览前 8 行（共 ${dataset.rows.length} 行）。${dataset.note}` }));
      toast("数据集就绪——可继续 ② 加载运行时", "ok");
    } catch (e) {
      dsOut.textContent = "";
      dsOut.append(el("div", { className: "empty", text: `数据集拉取失败：${errText(e)}` }));
    }
    dsBtn.textContent = "拉取数据集";
  });

  rtBtn.addEventListener("click", () => {
    rtBtn.disabled = true;
    rtOut.textContent = "";
    const p = ensurePyodide(s => { rtOut.textContent = s; });
    void p.then(() => { toast("Pyodide 运行时就绪", "ok"); },
      e => { rtOut.textContent = `运行时加载失败：${errText(e)}`; toast(`运行时加载失败：${errText(e)}`, "err", 5200); })
      .finally(() => { rtBtn.disabled = false; });
  });

  tplBtn.addEventListener("click", () => { ta.value = ML_TEMPLATE; toast("已填入示例模板", "ok"); });

  trainBtn.addEventListener("click", async () => {
    trOut.textContent = "";
    weights = null;
    canaryClean = false;
    submitBtn.disabled = true;
    if (!dataset) { trOut.append(el("div", { className: "empty", text: "请先 ① 拉取数据集" })); return; }
    trainBtn.textContent = "训练中…";
    try {
      const py = await ensurePyodide(s => { rtOut.textContent = s; });
      const code = ta.value;
      const origJson = JSON.stringify(dataset.rows);
      py.globals.set("DATA_JSON", origJson);
      await py.runPythonAsync(code);
      const rawA = py.globals.get("RESULT_JSON");
      const wsA = parseWeightsResult(rawA);
      // 陷阱列置换自检：同一代码、置换陷阱列后重训——输出全等 ⇔ 模型没用未来信息
      py.globals.set("DATA_JSON", JSON.stringify(permuteCanaryRows(dataset.rows)));
      await py.runPythonAsync(code);
      const rawB = py.globals.get("RESULT_JSON");
      const wsB = parseWeightsResult(rawB);
      const stable = JSON.stringify(wsA) === JSON.stringify(wsB);
      weights = wsA;
      canaryClean = stable;
      const m = el("div", { className: "cards" });
      m.append(
        card("信号行数", String(wsA.length)),
        card("信号 ts 范围", `${wsA.length ? wsA[0].ts : "—"} .. ${wsA.length ? wsA[wsA.length - 1].ts : "—"}`),
        card("陷阱列自检", stable ? "通过（置换后输出全等）" : "⚠ 未通过", "模型输出受陷阱列影响——疑似用了未来信息，提交会被服务端拦截", false),
      );
      trOut.append(m);
      if (!stable) {
        trOut.append(el("div", { className: "empty", text: "⚠ 陷阱列置换后模型输出改变——你的代码用了未来信息（或代码含未固定种子的随机性）。修掉再提交。" }));
        toast("陷阱列自检未通过——禁用提交", "err", 5200);
      } else {
        submitBtn.disabled = false;
        toast("训练完成——陷阱列自检通过，可提交", "ok");
      }
    } catch (e) {
      trOut.append(el("div", { className: "empty", text: `训练失败：${errText(e)}` }));
    }
    trainBtn.textContent = "训练（浏览器内）";
  });

  submitBtn.addEventListener("click", async () => {
    if (!dataset || !weights || !canaryClean) return;
    if (!getSecret() && !getAuthToken()) {
      toast("实验提交需登录——请先到「我的·账号」登录，或在「游戏主控台」输入管理口令", "err", 5200);
      return;
    }
    // 验证窗派生：首个信号 ts .. 末信号 ts 的下一段端点（metrics 只取窗内段收益）
    const tsList = [...new Set(dataset.rows.map(r => r.ts))].sort();
    const tsIdx = new Map(tsList.map((t, i) => [t, i] as const));
    let i0 = tsList.length - 1, iLast = 0;
    let ok = true;
    for (const w of weights) {
      const i = tsIdx.get(w.ts);
      if (i === undefined) { ok = false; break; }
      i0 = Math.min(i0, i);
      iLast = Math.max(iLast, i);
    }
    if (!ok) { toast("信号 ts 不在数据集窗口内", "err"); return; }
    const evalFrom = tsList[i0];
    const evalTo = tsList[Math.min(iLast + 1, tsList.length - 1)];
    submitBtn.textContent = "提交中…";
    subOut.textContent = "";
    try {
      const r = await api.mlExperiment(ta.value, weights, evalFrom, evalTo);
      const m = el("div", { className: "cards" });
      m.append(
        card("sharpe", r.metrics.sharpe, "服务端权威重跑（正式成绩）", true),
        card("cum_ret", r.metrics.cum_ret),
        card("max_dd", r.metrics.max_dd),
      );
      subOut.append(m);
      const s = el("div", { className: "cards", style: "margin-top:12px" });
      s.append(
        card("试验 N", String(r.experiment_N), "服务端记账递增（不可重置）"),
        card("验证窗", r.eval_window),
        card("数据窗", r.window),
      );
      subOut.append(s);
      toast(`实验完成——试验 N = ${r.experiment_N}（正式成绩已落账）`, "ok");
    } catch (e) {
      const msg = errText(e);
      subOut.append(el("div", { className: "empty", text: `提交被拒：${msg}` }));
      toast(`提交被拒：${msg}`, "err", 5600);
    }
    submitBtn.textContent = "提交实验";
  });
}


// ============================================================
// P11 游戏主控台（D177/B156——D171 四期；game 面 11 端点接线）
// ============================================================

// 展示层翻译（D176 拍板②：wire 枚举英文——展示层翻译 status 同款先例；
// ⛔ 改判服务端枚举——仅展示映射，未知值如实「未知」）
const STATUS_LABEL: Record<string, string> = {
  DRAFT: "未开赛", RUNNING: "进行中", SETTLED: "已结算", ARCHIVED: "已归档",
};
const TIER_LABEL: Record<string, string> = {
  LEGEND: "传奇", STAR: "明星", STEADY: "稳健", APPRENTICE: "学徒",
};
const MEDAL_LABEL: Record<string, string> = {
  GOLD: "🥇 金牌", SILVER: "🥈 银牌", BRONZE: "🥉 铜牌",
};
// 服务端 SEASON_RE/PLAYER_RE 同款（D100 双写注记义务：漂移 ⇒ 前置校验失真 ⛔ 静默——服务端仍终审）
const SEASON_RE_FRONTEND = /^S\d{4}Q[1-4]$/;
const PLAYER_RE_FRONTEND = /^[A-Za-z0-9_-]{1,32}$/;

function statusBadge(status: string): string {
  return `${status} · ${STATUS_LABEL[status] ?? "未知"}`;
}
function tierLabel(tier: string): string {
  return `${tier} · ${TIER_LABEL[tier] ?? "未知段位"}`;
}
function medalLabel(medal: string): string {
  return MEDAL_LABEL[medal] ?? medal;
}

// B158（D179 ①）：彩色段位徽章（styles.css tier-badge 族——LEGEND 金固定色/STAR 主题强调/
// STEADY 主题绿/APPRENTICE 弱化；未知段位如实弱化档 ⛔ 虚构色——tierLabel 同款「未知」语义）
function tierBadge(tier: string): HTMLElement {
  const cls = tier === "LEGEND" ? "tier-legend" : tier === "STAR" ? "tier-star"
    : tier === "STEADY" ? "tier-steady" : "tier-apprentice";
  return el("span", { className: `tier-badge ${cls}`, text: tierLabel(tier) });
}

// B158（D179 ②）：玩家档案奖牌墙——跨季 medal/tier 计数（定版条目条件键省略如实 ⛔ 虚报；
// 全无奖牌 = 显式空态引导；计数 = 展示层聚合 ⛔ 第二套金融口径）
function medalWall(seasons: PlayerSeasonView[]): HTMLElement {
  const wall = el("div", { className: "medal-wall" });
  const medals: Record<string, number> = {};
  const tiers: Record<string, number> = {};
  for (const s of seasons) {
    if (s.medal !== undefined) medals[s.medal] = (medals[s.medal] ?? 0) + 1;
    if (s.tier !== undefined) tiers[s.tier] = (tiers[s.tier] ?? 0) + 1;
  }
  if (Object.keys(medals).length === 0) {
    wall.append(el("span", { className: "hint", text: "暂无奖牌——定版批量结算收口后上榜（金银铜 = final_rank 1/2/3）" }));
    return wall;
  }
  for (const m of ["GOLD", "SILVER", "BRONZE"]) {
    if (medals[m] !== undefined) wall.append(el("span", { className: "medal-chip", text: `${medalLabel(m)} × ${medals[m]}` }));
  }
  for (const t of ["LEGEND", "STAR", "STEADY", "APPRENTICE"]) {
    if (tiers[t] !== undefined) wall.append(el("span", { className: "medal-chip", text: `${tierLabel(t)} × ${tiers[t]}` }));
  }
  return wall;
}

export async function renderGameConsole(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("游戏主控台",
    "赛季管理 + 玩家注册/入季 + 排行榜与成绩单——开赛/结算/归档为管理操作（需管理口令），玩家操作可凭「账号」登录态"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "本地文件模式不支持主控台交互" }),
      el("p", { className: "hint", text: "主控台各功能需连服务端——本地文件模式无数据拷贝，以 ?src=api&port=NNNN 打开后使用。" }));
    host.append(c);
    return;
  }
  // W7（B209 口令卡迁移批）：管理口令卡自交易台迁本面板——管理操作聚集地就近输入
  // （原交易台卡 + 本面板「管理操作需口令」警示卡两卡合一：常驻输入卡，已设口令回显；
  // 「仅存本页内存，刷新即清」口径不变——G102 真话保留）。
  const secCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  secCard.append(el("div", { className: "card-k", text: "管理口令（本地单机口径——仅存本页内存，刷新即清）" }));
  const secIn = el("input", { attrs: { type: "password", placeholder: "管理口令——与启动服务端时一致", style: "max-width:260px" } }) as HTMLInputElement;
  secIn.value = getSecret();
  const secSave = el("button", { text: "保存到本会话", className: "btn" });
  secSave.addEventListener("click", () => {
    setSecret(secIn.value.trim());
    toast(secIn.value ? "管理口令已就绪（仅本会话内存）" : "管理口令已清空", "ok");
  });
  const secRow = el("div", { className: "row", style: "margin-top:8px;gap:10px" });
  secRow.append(secIn, secSave);
  secCard.append(secRow);
  secCard.append(el("p", { className: "hint", style: "margin-top:6px", text: "开赛/结算/归档/种 AI 对手为管理操作——需管理口令（本卡输入）；注册/入季可凭「我的·账号」登录态操作（玩家操作免口令）；日常游玩（下单/借贷）不需要。" }));
  host.append(secCard);

  // ---- 段一：赛季运营（状态卡可见；开赛/结算/归档折叠——B187/LF-UX-02：
  // 赛季级不可逆操作 ⛔ 裸露在玩家首屏，误点即毁整季进度） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:18px" });
    h.append(el("h2", { text: "赛季运营" }), el("span", { className: "hint", text: "查看赛季状态；开赛/结算/归档为管理操作（默认折叠）" }));
    host.append(h); }
  const sidIn = el("input", { attrs: { value: SEASON, placeholder: "SYYYYQN", style: "max-width:130px" } }) as HTMLInputElement;
  const stRefreshBtn = el("button", { text: "刷新状态", className: "btn" });
  const openBtn = el("button", { text: "开赛", className: "btn" });
  const settleAllBtn = el("button", { text: "批量结算·赛季收口", className: "btn btn-danger" });
  const settleOneBtn = el("button", { text: "单结算当前玩家", className: "btn" });
  const archiveBtn = el("button", { text: "归档", className: "btn" });
  const row1 = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  row1.append(el("span", { className: "hint", text: "赛季 sid：" }), sidIn, stRefreshBtn);
  const evChk = el("input", { attrs: { type: "checkbox", id: "open-events" } }) as HTMLInputElement;
  const evLbl = el("label", { className: "hint", attrs: { for: "open-events" },
    text: "启用市场事件（黑天鹅/题材潮——推进时随机揭晓，opt-in 仅作用于本次开赛的新季）" });
  const evRow = el("div", { className: "row", style: "margin-top:8px;gap:8px;align-items:center" });
  evRow.append(evChk, evLbl);
  const rowOps = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  rowOps.append(openBtn, settleAllBtn, settleOneBtn, archiveBtn);
  // 危险操作折叠区（B187/LF-UX-02）：批量结算 = RUNNING→SETTLED 终态定版（此后
  // 本季交易/推进/结算全闸拒）——玩家一次误点即毁掉整个赛季进度；按钮存在本身
  // 即诱导 ⇒ 默认折叠 + 危险视觉隔离；展开后仍有确认弹窗二道闸。
  const adminBox = el("details", { attrs: { style: "margin-top:8px;border:1px solid var(--warn);border-radius:var(--radius);padding:8px 12px" } });
  adminBox.append(el("summary", { text: "⚠ 赛季管理操作（开赛 / 结算 / 归档——需管理口令，不可逆）", attrs: { style: "cursor:pointer;color:var(--warn)" } }));
  adminBox.append(el("p", { className: "hint", style: "margin:8px 0 0", text: "以下为管理操作：「批量结算·赛季收口」会把赛季定格为已结算终态，此后本季交易与推进全部关闭；请确认后再展开操作。" }));
  adminBox.append(rowOps, evRow);
  host.append(row1, adminBox);
  const stCards = el("div", { className: "cards", style: "margin-top:12px" });
  const settleOut = el("div", { className: "col", style: "margin-top:12px" });
  host.append(stCards, settleOut);

  const curSid = (): string => sidIn.value.trim();
  const needSid = (): boolean => {
    if (!SEASON_RE_FRONTEND.test(curSid())) { toast("赛季编号格式不对（SYYYYQN）", "err"); return false; }
    return true;
  };
  const needSecret = (): boolean => {
    if (!getSecret()) {     toast("未输入管理口令——管理操作需口令，请在本面板上方输入", "err", 4200); return false; }
    return true;
  };
  // B183（D191 序四）：玩家写面守卫 = secret/token 其一即放行——服务端
  // _auth_write 同构（B175 拍板②）；原 needSecret 误拦 token 用户（路人走查
  // 实锤：教学 Q1 指路注册、token 已备仍被「未配 secret」toast 拦死）。
  // 管理面（开赛/结算/归档）仍 needSecret——token ⛔ 管理权（服务端同构）。
  const needAuth = (): boolean => {
    if (getSecret() || getAuthToken()) return true;
    toast("需先到「我的·账号」注册/登录，或在本面板上方输入管理口令", "err", 4200);
    return false;
  };

  async function refreshStatus(): Promise<void> {
    if (!needSid()) return;
    try {
      const r = await api.seasonStatus(curSid());
      stCards.textContent = "";
      stCards.append(
        card("状态", statusBadge(r.status), "以服务端为准", true),
        card("开赛时间", r.opened_at ? fmt.dateTime(r.opened_at) : "—（尚未正式开赛）"),
        card("结算时间", fmt.dateTime(r.settled_at)),
      );
    } catch (e) { toast(`status 拉取失败：${errText(e)}`, "err"); }
    try {
      const pl = await api.seasonPlayers(curSid());
      rosterLine.textContent = pl.players.length
        ? `入季名单：${pl.players.map((p) => `${p.player_id}（${p.display_name}）`).join("、")}`
        : "入季名单：空（无人入季）";
    } catch { rosterLine.textContent = "入季名单：拉取失败"; }
  }

  function showSettle(r: SettleResult, label: string): void {
    settleOut.textContent = "";
    settleOut.append(el("div", { className: "card-k", text: label }));
    const m = el("div", { className: "cards", style: "margin-top:8px" });
    for (const [k, v] of Object.entries(r.official)) m.append(card(k, String(v)));
    settleOut.append(m);
    const s = el("div", { className: "cards", style: "margin-top:10px" });
    s.append(card("结算账户数", String(Object.keys(r.players ?? {}).length), "players 键 per-账户分组"));
    if (r.loan) s.append(card("负债计息", r.loan.interest_accrued, `本金 ${r.loan.loan_principal}`));
    if (r.margin_call) s.append(card("margin_call", "触发", "强平检查已执行"));
    if (r.liquidation && r.liquidation.triggered) {
      s.append(card("强平变现", `${r.liquidation.sold.length} 笔`, `auto_repay=${String(r.liquidation.auto_repay)}`));
    }
    settleOut.append(s);
    settleOut.append(el("div", { className: "hint", style: "margin-top:8px", text: "官方口径 = " + r.recompute }));
  }

  openBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    openBtn.textContent = "…";
    try {
      const r = await api.openSeason(curSid(), { eventsEnabled: evChk.checked });
      toast(`开赛完成：${r.status}（${r.idempotent ? "此前已开赛，未重复操作" : `新赛季开始了${evChk.checked ? "——市场事件已启用" : ""}`}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`开赛被拒：${errText(e)}`, "err", 4200); }
    openBtn.textContent = "开赛";
  });

  settleAllBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认批量结算（赛季收口）？",
      "settle 批量全员：该季全部账户跑完整结算管线（计息/强平）→ RUNNING→SETTLED 终态 → 战绩定版落表（名次/段位/奖牌——此后本季交易/推进/结算全闸拒）。重复批量结算利息重复计提如实。是否继续？")) return;
    settleAllBtn.textContent = "结算中…";
    try {
      const r = await api.settle({}, undefined, curSid());
      showSettle(r, `批量结算结果（${curSid()}）`);
      toast("批量结算完成——赛季已收口（SETTLED + 定版落表）", "ok");
      await refreshStatus();
      await refreshSeasons();
      mtAcctChanged();   // B212/D219：批量结算全玩家净值演化——HUD/twin/数据面板随动
    } catch (e) { toast(`结算失败：${errText(e)}`, "err", 5200); }
    settleAllBtn.textContent = "批量结算·赛季收口";
  });

  settleOneBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先在「玩家」段注册/切换", "err", 4200); return; }
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("当前玩家 id 格式不对", "err"); return; }
    if (!await confirmModal(`确认单结算玩家 ${pid}？`,
      "单结算：只结算你这一份，赛季继续进行（其他玩家不受影响）；整季关闭走「批量结算·赛季收口」。是否继续？", false)) return;
    settleOneBtn.textContent = "结算中…";
    try {
      const r = await api.settle({}, pid, curSid());
      showSettle(r, `单结算结果（${pid}——RUNNING 维持）`);
      toast(`单结算完成：${pid}（RUNNING 维持）`, "ok");
    } catch (e) { toast(`单结算失败：${errText(e)}`, "err", 5200); }
    settleOneBtn.textContent = "单结算当前玩家";
  });

  archiveBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认归档该赛季？",
      "archive：仅 SETTLED 可归档；SETTLED → ARCHIVED 终态——此后写面全闸拒（历史只读可查）。是否继续？")) return;
    archiveBtn.textContent = "…";
    try {
      const r = await api.archiveSeason(curSid());
      toast(`归档完成：${r.status}（${r.idempotent ? "此前已归档，未重复操作" : "已归档"}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`归档被拒：${errText(e)}`, "err", 4200); }
    archiveBtn.textContent = "归档";
  });

  // ---- 段 1.5（B185）：AI 对手（机器人玩家）——单玩家也有对手 ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "AI 对手" }), el("span", { className: "hint", text: "机器人玩家入季同池竞争（排行榜/结算同池）——回合随全场推进自动行动；三策略：动量/买入持有/随机" }));
    host.append(h); }
  const botStrategyIn = el("select", { attrs: { style: "max-width:150px" } }) as HTMLSelectElement;
  for (const [v, t] of [["momentum", "动量"], ["buyhold", "买入持有"], ["random", "随机"]]) {
    const o = document.createElement("option"); o.value = v; o.textContent = t; botStrategyIn.append(o);
  }
  const botCountIn = el("input", { attrs: { type: "number", min: "1", max: "8", value: "1", style: "max-width:70px" } }) as HTMLInputElement;
  const spawnBotsBtn = el("button", { text: "种 AI 对手", className: "btn btn-accent" });
  const botRow = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  botRow.append(el("span", { className: "hint", text: "策略/数量（1-8）：" }), botStrategyIn, botCountIn, spawnBotsBtn);
  const botsOut = el("div", { className: "cards", style: "margin-top:10px" });
  host.append(botRow, botsOut);
  spawnBotsBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    const strategy = botStrategyIn.value;
    const n = Number(botCountIn.value);
    if (!Number.isInteger(n) || n < 1 || n > 8) { toast("数量须为 1-8 的整数", "err"); return; }
    spawnBotsBtn.textContent = "…";
    try {
      const r = await api.spawnBots(curSid(), strategy, n);
      botsOut.textContent = "";
      for (const b of r.bots) botsOut.append(card(b.display_name, b.bot_id, `策略 ${b.strategy} · ${b.account_id}`, true));
      toast(`种 AI 对手完成：${r.bots.length} 个（${r.idempotent ? "已在对手池，未重复添加；" : ""}标的池 ${r.universe.join("/")}）`, "ok", 4600);
      await refreshStatus();
    } catch (e) { toast(`种 AI 对手被拒：${errText(e)}`, "err", 4600); }
    spawnBotsBtn.textContent = "种 AI 对手";
  });

  // ---- 段二：玩家（注册/切换/入季——当前玩家 localStorage 本机持久 D196——翻 D177 拍板②） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "玩家" }), el("span", { className: "hint", text: "注册你的玩家 id 并入季（初始资金 100 万）；同一 id 重复注册不产生重复档案；当前玩家身份本机记住（刷新后仍续用）" }));
    host.append(h); }
  const playerChip = el("span", { className: "badge", text: "" });
  function syncPlayerChip(): void {
    const pid = getPlayerId();
    playerChip.textContent = pid ? `当前玩家：${pid}` : "当前玩家：未选择（正在用演示账户）";
  }
  syncPlayerChip();
  const row2 = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  row2.append(playerChip);
  const regPidIn = el("input", { attrs: { placeholder: "player_id（1-32 位字母数字_-）", style: "max-width:210px" } }) as HTMLInputElement;
  const regNameIn = el("input", { attrs: { placeholder: "显示名（≤32 字）", style: "max-width:150px" } }) as HTMLInputElement;
  const regBtn = el("button", { text: "注册玩家", className: "btn btn-accent" });
  const row3 = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  row3.append(regPidIn, regNameIn, regBtn);
  const switchPidIn = el("input", { attrs: { placeholder: "player_id 切换（空 = 清空回缺省）", style: "max-width:210px" } }) as HTMLInputElement;
  const switchBtn = el("button", { text: "切换", className: "btn" });
  const joinBtn = el("button", { text: "当前玩家入季", className: "btn", attrs: { id: "console-join" } });
  const row4 = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  row4.append(switchPidIn, switchBtn, joinBtn);
  // B206/W9：入季确认卡宿主——join 成功即插卡（joinConfirm 模块态驱动，mt:joined
  // 重建后 renderConsole 复渲——反馈在屏 ⛔ 只在 toast 里）。
  const joinCardHost = el("div", { className: "col" });
  const rosterLine = el("div", { className: "hint", style: "margin-top:6px", text: "入季名单：—" });
  host.append(row2, row3, row4, joinCardHost, rosterLine);
  function renderJoinCard(): void {
    joinCardHost.textContent = "";
    if (!joinConfirm || joinConfirm.sid !== curSid()) return;
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--ok);margin-top:10px" } });
    c.append(el("div", { className: "card-k", text: "✅ 入季成功" }));
    c.append(el("div", { attrs: { style: "margin-top:4px" }, text: joinConfirm.idempotent
      ? `${joinConfirm.pid} 此前已入季——初始资金未重复发放`
      : `${joinConfirm.pid} 已入季 ${joinConfirm.sid}——初始资金 ${joinConfirm.cash ?? "1,000,000"} 已到账` }));
    const go = el("button", { text: "去交易台开第一单 →", className: "btn btn-accent", attrs: { style: "margin-top:10px" } });
    go.addEventListener("click", () => {
      // panels ⛔ import main（单向依赖——main import panels），跨模块切 tab 走事件
      window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel: "p-trade" } }));
    });
    c.append(go);
    joinCardHost.append(c);
  }
  renderJoinCard();

  regBtn.addEventListener("click", async () => {
    if (!needAuth()) return;
    const pid = regPidIn.value.trim();
    const name = regNameIn.value.trim();
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("玩家 id 格式不对（1-32 位字母数字_-）", "err"); return; }
    if (!name || name.length > 32) { toast("显示名不能为空且不超过 32 字", "err"); return; }
    regBtn.textContent = "…";
    try {
      const r = await api.register(pid, name);
      setPlayerId(pid);           // 注册成功即切换为当前玩家（本机持久——D196）
      syncPlayerChip();
      window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：玩家上下文变化——面板全面板重建
      toast(`注册完成：${r.display_name}（${r.idempotent ? "该档案已存在，未重复注册" : "新档案已创建"}）——已设为当前玩家`, "ok");
    } catch (e) { toast(`注册被拒：${errText(e)}`, "err", 4200); }
    regBtn.textContent = "注册玩家";
  });

  switchBtn.addEventListener("click", () => {
    const pid = switchPidIn.value.trim();
    if (!pid) { setPlayerId(""); syncPlayerChip(); toast("已清空当前玩家——现在用的是演示账户", "info"); return; }
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("玩家 id 格式不对（1-32 位字母数字_-）", "err"); return; }
    setPlayerId(pid);
    syncPlayerChip();
    window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：玩家上下文变化——面板全面板重建
    toast(`当前玩家：${pid}（本机记住——刷新后仍续用）`, "ok");
  });

  joinBtn.addEventListener("click", async () => {
    if (!needAuth() || !needSid()) return;
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先注册/切换", "err", 4200); return; }
    joinBtn.textContent = "…";
    try {
      const r = await api.join(curSid(), pid);
      // B206/W9：确认态先记再派发——mt:joined → refreshAfterIdentity 重建本面板，
      // renderConsole 起手 renderJoinCard() 复渲（先记后渲染 ⛔ 重建吞反馈）。
      joinConfirm = { sid: curSid(), pid, cash: r.cash ?? null, idempotent: r.idempotent };
      renderJoinCard();
      toast(`入季完成：${r.season_id} / ${r.player_id}（${r.idempotent ? "此前已入季，资金未重复发放" : `初始资金 ${r.cash ?? "—"} 到账` }）`, "ok");
      window.dispatchEvent(new CustomEvent("mt:joined"));   // B197/F1：入季即重查引导轨（⛔ 等切页 1.2s 去抖——B194 开放项③入季臂）
      await refreshStatus();
    } catch (e) { toast(`入季被拒：${errText(e)}`, "err", 4200); }
    joinBtn.textContent = "当前玩家入季";
  });

  // ---- 段三：玩家档案（跨季战绩——段位/奖牌展示，D175/D176） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "玩家档案" }), el("span", { className: "hint", text: "跨季战绩累积——仅定版赛季计入名次/段位/奖牌（未定版赛季不显示名次）" }));
    host.append(h); }
  const profileBtn = el("button", { text: "查询当前玩家档案", className: "btn" });
  const profileOut = el("div", { className: "col", style: "margin-top:10px" });
  host.append(profileBtn, profileOut);
  profileBtn.addEventListener("click", async () => {
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先注册/切换", "err", 4200); return; }
    profileBtn.textContent = "…";
    try {
      const r = await api.player(pid);
      profileOut.textContent = "";
      const head = el("div", { className: "cards" });
      head.append(card("玩家", `${r.player_id}（${r.display_name}）`, `created_at ${r.created_at}`, true),
        card("入季赛季数", String(r.seasons.length)));
      profileOut.append(head);
      profileOut.append(medalWall(r.seasons));   // B158（D179 ②）：奖牌墙——跨季奖牌/段位计数
      // B182：档案成就面接线——D183（B172）服务端 achievements 键前端漏渲染（走查实锤：
      // 服务端有数据 first_trade、前端档案区只画奖牌墙+战绩表）；名称/排序（achieved_at
      // DESC）服务端单源现读 ⛔ 前端第二套文案；达成时刻 title 悬停可见。
      const achWall = el("div", { className: "medal-wall", style: "margin-top:10px" });
      if (!r.achievements.length) {
        achWall.append(el("span", { className: "hint", text: "暂无成就——里程碑达成后展示（首笔交易/净值越线/结算定版）" }));
      } else {
        for (const a of r.achievements) {
          achWall.append(el("span", { className: "medal-chip",
            attrs: { title: `达成 ${a.achieved_at}` }, text: `${a.name} · ${a.season_id}` }));
        }
      }
      profileOut.append(achWall);
      notifyAchievements(r.achievements);   // B210/C11：档案现读 diff——新成就横幅（含 C6 自动现读路径；G87 名称单源）
      const wrap = el("div", { className: "tbl-wrap", style: "margin-top:10px" });
      const t = el("table");
      const thead = el("thead");
      const th = el("tr");
      for (const x of ["赛季", "状态", "名次", "equity", "段位", "奖牌", "定版"]) th.append(el("th", { text: x }));
      thead.append(th);
      const tb = el("tbody");
      for (const s of r.seasons) {
        const tr = el("tr");
        tr.append(el("td", { className: "mono", text: s.season_id }),
          el("td", { text: statusBadge(s.status) }),
          el("td", { className: "mono", text: s.rank !== undefined ? String(s.rank) : "—" }),
          el("td", { className: "mono", text: s.equity ?? "—" }));
        const tierTd = el("td");
        if (s.tier !== undefined) tierTd.append(tierBadge(s.tier));   // B158（D179 ①）：彩色段位徽章
        else tierTd.textContent = "—";
        tr.append(tierTd,
          el("td", { text: s.medal !== undefined ? medalLabel(s.medal) : "—" }),
          el("td", { text: s.results_frozen ? "已定版" : "未定版" }));
        tb.append(tr);
      }
      t.append(thead, tb);
      wrap.append(t);
      profileOut.append(wrap);
    } catch (e) { toast(`档案查询失败：${errText(e)}`, "err", 4200); }
    profileBtn.textContent = "查询当前玩家档案";
  });
  // C6（B208 细节打磨批）：进面板自动现读当前玩家档案——已设玩家即拉（按钮仍留 =
  // 手动刷新路径不撤）；未设留静默提示（⛔ 进面板弹错 toast——注册前不该被吼）。
  if (getPlayerId()) profileBtn.click();
  else profileOut.append(el("div", { className: "hint", text: "未设当前玩家——注册/登录后自动展示，或点上方按钮查询" }));

  // ---- 段四：历史赛季列表（D175） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "历史赛季" }), el("span", { className: "hint", text: "历次正式开赛的赛季（按赛季号排序）" }));
    host.append(h); }
  const seasonsOut = el("div", { className: "col", style: "margin-top:10px" });
  host.append(seasonsOut);
  async function refreshSeasons(): Promise<void> {
    try {
      const r = await api.seasons();
      seasonsOut.textContent = "";
      if (r.count === 0) {
        seasonsOut.append(el("div", { className: "empty", text: "暂无历史赛季——「开赛」后此处可查" }));
        return;
      }
      const wrap = el("div", { className: "tbl-wrap" });
      const t = el("table");
      const thead = el("thead");
      const th = el("tr");
      for (const x of ["赛季", "状态", "开赛时间", "结算时间", "归档时间", "入季数", "已定版数"]) th.append(el("th", { text: x }));
      thead.append(th);
      const tb = el("tbody");
      for (const s of r.seasons) {
        const tr = el("tr");
        tr.append(el("td", { className: "mono", text: s.season_id }),
          el("td", { text: statusBadge(s.status) }),
          el("td", { className: "mono", text: fmt.day(s.opened_at) }),
          el("td", { className: "mono", text: fmt.day(s.settled_at) }),
          el("td", { className: "mono", text: fmt.day(s.archived_at) }),
          el("td", { className: "mono", text: String(s.player_count) }),
          el("td", { className: "mono", text: String(s.results_count) }));
        tb.append(tr);
      }
      t.append(thead, tb);
      wrap.append(t);
      seasonsOut.append(wrap);
    } catch (e) {
      seasonsOut.textContent = "";
      seasonsOut.append(el("div", { className: "empty", text: `seasons 拉取失败：${errText(e)}` }));
    }
  }

  // ---- 段五：排行榜（运行时现算 D174）+ 成绩单（定版面 D176） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "排行榜与成绩单" }), el("span", { className: "hint", text: "排行榜实时计算（入季玩家与 AI 对手同池）；成绩单在赛季定版（批量结算收口）后可读" }));
    host.append(h); }
  const lbBtn = el("button", { text: "刷新排行榜", className: "btn" });
  const repBtn = el("button", { text: "刷新成绩单", className: "btn" });
  const row5 = el("div", { className: "row", style: "margin-top:10px;gap:10px" });
  row5.append(lbBtn, repBtn);
  const lbOut = el("div", { className: "col", style: "margin-top:10px" });
  const repOut = el("div", { className: "col", style: "margin-top:16px" });
  host.append(row5, lbOut, repOut);

  lbBtn.addEventListener("click", async () => {
    if (!needSid()) return;
    lbBtn.textContent = "…";
    try {
      const r = await api.leaderboard(curSid());
      lbOut.textContent = "";
      if (r.count === 0) {
        lbOut.append(el("div", { className: "empty", text: "暂无入季玩家——注册并入季（或种 AI 对手）后可查" }));
      } else {
        const wrap = el("div", { className: "tbl-wrap" });
        const t = el("table");
        const thead = el("thead");
        const th = el("tr");
        for (const x of ["名次", "玩家 id", "显示名", "净值", "负债", "权益"]) th.append(el("th", { text: x }));
        thead.append(th);
        const tb = el("tbody");
        for (const e of r.entries) {
          const tr = el("tr");
          tr.append(el("td", { className: "mono", text: String(e.rank) }),
            el("td", { className: "mono", text: e.player_id }),
            el("td", { text: e.display_name }),
            el("td", { className: "mono", text: e.nav }),
            el("td", { className: "mono", text: e.debt }),
            el("td", { className: "mono", text: e.equity }));
          tb.append(tr);
        }
        t.append(thead, tb);
        wrap.append(t);
        lbOut.append(wrap);
        lbOut.append(el("div", { className: "hint", style: "margin-top:8px", text: r.pricing }));
      }
    } catch (e) {
      lbOut.textContent = "";
      lbOut.append(el("div", { className: "empty", text: `排行榜不可得：${errText(e)}` }));
    }
    lbBtn.textContent = "刷新排行榜";
  });
  // C25（B208 细节打磨批）：进面板自动现读排行榜——sid 就绪即拉（首访主控台榜单
  // 不再等手点「刷新」）；sid 未就绪留静默提示（⛔ 进面板弹格式错 toast）。
  if (SEASON_RE_FRONTEND.test(curSid())) lbBtn.click();
  else lbOut.append(el("div", { className: "hint", text: "赛季编号未就绪——填好后点「刷新排行榜」" }));

  repBtn.addEventListener("click", async () => {
    if (!needSid()) return;
    repBtn.textContent = "…";
    try {
      const r = await api.report(curSid());
      repOut.textContent = "";
      const head = el("div", { className: "cards" });
      head.append(card("状态", statusBadge(r.status), `${r.season_id} · 定版 ${r.count} 人`, true));
      if (r.settled_at) head.append(card("结算时间", r.settled_at));
      repOut.append(head);
      const tierCards = el("div", { className: "cards", style: "margin-top:10px" });
      const tk = Object.keys(r.tiers);
      const tierTotal = Object.values(r.tiers).reduce((a, b) => a + b, 0);   // B158（D179 ④）：占比纯展示派生（tiers 计数/总数——四舍五入整数）
      if (tk.length === 0) {
        tierCards.append(el("div", { className: "hint", text: "段位分布：—（定版后可读）" }));
      } else {
        for (const k of tk) {
          const pct = tierTotal > 0 ? Math.round((r.tiers[k] / tierTotal) * 100) : 0;
          const c = card(tierLabel(k), String(r.tiers[k]), `占比 ${pct}%（四舍五入）`);
          c.append(tierBadge(k));   // B158（D179 ①）：分布卡内彩色段位徽章
          tierCards.append(c);
        }
      }
      repOut.append(tierCards);
      // B158（D179 ③）：podium 领奖台——前三名横排大卡（rank 1/2/3 金银铜 emoji 大字；
      // count<3 如实少卡 ⛔ 虚构名次；medal 缺键（B155 前定版行 NULL）如实「第 N 名」文字 ⛔ 代发牌）
      if (r.entries.length > 0) {
        const medalEmoji: Record<string, string> = { GOLD: "🥇", SILVER: "🥈", BRONZE: "🥉" };
        const podium = el("div", { className: "podium" });
        for (const e of r.entries) {
          if (e.rank > 3) break;
          const pc = el("div", { className: "card podium-card" });
          pc.append(el("div", { className: "podium-medal", text: e.medal !== undefined ? (medalEmoji[e.medal] ?? "❔") : `第 ${e.rank} 名` }));
          pc.append(el("div", { className: "podium-name", text: `${e.display_name}（${e.player_id}）` }));
          pc.append(el("div", { className: "podium-sub", text: `equity ${e.equity} · return ${e.return}` }));
          podium.append(pc);
        }
        repOut.append(podium);
      }
      const wrap = el("div", { className: "tbl-wrap", style: "margin-top:10px" });
      const t = el("table");
      const thead = el("thead");
      const th = el("tr");
      for (const x of ["名次", "奖牌", "玩家 id", "显示名", "权益", "收益率", "段位"]) th.append(el("th", { text: x }));
      thead.append(th);
      const tb = el("tbody");
      for (const e of r.entries) {
        const tr = el("tr");
        tr.append(el("td", { className: "mono", text: String(e.rank) }),
          el("td", { text: e.medal !== undefined ? medalLabel(e.medal) : "—" }),
          el("td", { className: "mono", text: e.player_id }),
          el("td", { text: e.display_name }),
          el("td", { className: "mono", text: e.equity }),
          el("td", { className: "mono", text: e.return }));
        const tierTd = el("td");
        if (e.tier !== undefined) tierTd.append(tierBadge(e.tier));   // B158（D179 ①）：彩色段位徽章
        else tierTd.textContent = "—";
        tr.append(tierTd);
        tb.append(tr);
      }
      t.append(thead, tb);
      wrap.append(t);
      repOut.append(wrap);
      repOut.append(el("div", { className: "hint", style: "margin-top:8px", text: "收益率 = 权益/初始资金 100 万 − 1；段位在结算时定版；段位分布占比 = 各段位人数/定版人数（四舍五入）" }));
    } catch (e) {
      repOut.textContent = "";
      const msg = errText(e);
      repOut.append(el("div", { className: "empty", text: `成绩单不可得：${msg}${msg.includes("仅定版后可读") ? "——赛季尚未定版（需批量结算收口后可读）" : ""}` }));
    }
    repBtn.textContent = "刷新成绩单";
  });

  // ---- 初次加载：状态卡 + 入季名单 + 历史赛季（轻量读面） ----
  await refreshStatus();
  await refreshSeasons();
}

// ============================================================
// P3 数据健康（B167——差距③序二刀二；docs/02 §七 屏 3「数据健康页」（M1——「第 3 屏 M1 就要有」））
// ============================================================
// 状态灯展示派生规则（⛔ 服务端口径——max_ts 距 generated_at 日历日数）：
// ≤7 = 绿（EOD 周末+假日容差）/ ≤30 = 黄 / >30 = 红——规则显式标注 ⛔ 藏起来。
const LIGHT_DAYS_GREEN = 7;
const LIGHT_DAYS_YELLOW = 30;

function healthLight(maxTs: string, nowIso: string): { cls: string; label: string } {
  const max = Date.parse(maxTs);
  const now = Date.parse(nowIso);
  if (!Number.isFinite(max) || !Number.isFinite(now)) return { cls: "light light-grey", label: "未知" };
  const days = Math.floor((now - max) / 86400000);
  if (days <= LIGHT_DAYS_GREEN) return { cls: "light light-green", label: "新鲜" };
  if (days <= LIGHT_DAYS_YELLOW) return { cls: "light light-yellow", label: "滞后" };
  return { cls: "light light-red", label: "过期" };
}

export async function renderHealth(host: HTMLElement): Promise<void> {
  host.textContent = "";   // B174 频闪修复：renderActive 先塞 120px 骨架屏（shimmer 无限动画）再调本函数——其余十渲染函数均清场，唯此函数漏（用户实测「顶部一大片频闪」= 骨架屏永留）
  host.append(panelShell("数据健康", "免费数据源必然过期/挂掉：透明展示比藏起来更诚实"));
  const h = await api.dataHealth();
  const cards = el("div", { className: "cards" });
  cards.append(
    card("服务", h.service, `ok = ${h.ok}`, true),
    card("读数时刻", h.generated_at, "服务端权威"),
    card("源 × 盘分组", String(h.sources.length), "source_id × board（同源两盘两行）"),
  );
  host.append(cards);
  const wrap = el("div", { className: "tbl-wrap", style: "margin-top:14px" });
  const t = el("table");
  const thead = el("thead");
  const th = el("tr");
  for (const x of ["状态", "源", "盘", "条数", "标的数", "min ts", "max ts", "FRESH", "DELAYED", "STALE"]) th.append(el("th", { text: x }));
  thead.append(th);
  const tb = el("tbody");
  for (const s of h.sources) {
    const light = healthLight(s.max_ts, h.generated_at);
    const tr = el("tr");
    const lightTd = el("td");
    lightTd.append(el("span", { className: light.cls, text: light.label }));   // ⛔ innerHTML——DOM 原子件拼装
    tr.append(lightTd,
      el("td", { className: "mono", text: s.source_id }),
      el("td", { className: "mono", text: s.board }),
      el("td", { className: "mono", text: fmt.int(s.bars) }),
      el("td", { className: "mono", text: fmt.int(s.symbols) }),
      el("td", { className: "mono", text: s.min_ts }),
      el("td", { className: "mono", text: s.max_ts }),
      el("td", { className: "mono", text: fmt.int(s.freshness.FRESH) }),
      el("td", { className: "mono", text: fmt.int(s.freshness.DELAYED) }),
      el("td", { className: "mono", text: fmt.int(s.freshness.STALE) }));
    tb.append(tr);
  }
  t.append(thead, tb);
  wrap.append(t);
  host.append(wrap);
  if (h.sources.length === 0) {
    host.append(el("div", { className: "empty", text: "空库——暂无数据源记录（先运行数据管道入库）" }));
  }
  host.append(el("div", { className: "hint", style: "margin-top:12px", text: "状态灯 = 该源最新数据距读数时刻的日历日数（≤7 新鲜 / ≤30 滞后 / >30 过期）；FRESH/DELAYED/STALE = 各新鲜度分组的 bar 条数。" }));
}

// ============================================================
// P8 玩法说明
// ============================================================
export function helpHTML(): string {
  return `
  <h2 style="font-size:17px">这盘游戏到底在量什么？</h2>
  <p class="hint" style="font-size:13.5px;line-height:1.9;max-width:860px">
  一个网页投资游戏：真实盘吃真实世界行情，模拟盘吃由真实历史生成的合成未来，玩家用同一套模型、同一套手续费规则同时打盘。
  产品真正计量的是 <b>三个盘之间的落差</b>——真实 / 合成 / 混淆真实（BLIND）——并把它归因到费用、滑点、过拟合、生成器伪规律，和<b>玩家自己的手</b>。</p>
  <div class="cards" style="margin:18px 0">
    <div class="card"><div class="card-k">盘 1 · 真实盘 LIVE</div><div class="card-x">真实 A 股/美股历史行情（DuckDB 全量行情——数量以库为准）</div></div>
    <div class="card"><div class="card-k">盘 2 · 合成盘 SYNTH</div><div class="card-x">生成器造出的「未来平行市场」（bootstrap + GARCH）</div></div>
    <div class="card"><div class="card-k">盘 3 · 盲盘 BLIND</div><div class="card-x">真实历史换马甲（rand_id 混淆）——对照组</div></div>
    <div class="card"><div class="card-k">计分模型</div><div class="card-x">NAV = 现金 + min(负债, 现金)（负债市值封顶于现金——冻结风险口径）</div></div>
  </div>
  <h3 style="font-size:15px;margin-top:8px">三种模式 × 三种主题</h3>
  <p class="hint" style="font-size:13px;line-height:1.8">
  • <b>file（本页缺省）</b>：直接看快照拷贝（snapshot.json）——行情与教学只读；交互功能灰显并注明原因。<br>
  • <b>api</b>：<code>?src=api&amp;port=NNNN</code> 连本地服务端，解锁交易/结算全交互——管理口令仅存本会话内存（不落盘、不进 URL）。<br>
  • <b>season</b>：<code>?season=SYYYYQN</code> 切换赛季盲窗。<br>
  • 右上角「终端/理财/复古」= 视觉主题偏好（存 localStorage——仅显示偏好，业务数据不进），图表配色即时联动。</p>
  <h3 style="font-size:15px">新手上手三步（api 模式——先玩后注册）</h3>
  <ol class="hint" style="font-size:13px;line-height:2">
    <li><b>先玩</b>：直接到「交易」页用公共演示账户买一单（信号日默认库内最新可行日 ⇒ 次日 open 成交——前视防线）——零配置零注册。</li>
    <li><b>保留战绩</b>：到「我的 → 账号」注册/登录（玩家操作免管理口令）；管理面（开赛/结算/归档）才需在「管理区 → 游戏主控台」输入管理口令（与后端一致——仅存本会话内存）。</li>
    <li><b>看落差</b>：在「赛季总览 → 盲盘揭示」观察全池聚均线，结算/排名在「排行」——申报值与官方重算对拍会告诉你<b>手抖在哪</b>。</li>
  </ol>
  <h3 style="font-size:15px">术语速查（路人友好——看不懂的词都在这）</h3>
  <details style="margin-top:6px"><summary style="cursor:pointer;font-size:13px">点开看术语表</summary>
  <div class="hint" style="font-size:12.5px;line-height:2">
  <b>信号日 / 次日成交</b>：你下单那天选的日子是「信号日」，实际按<b>它的下一个交易日开盘价</b>成交（T+1 制度——防偷看未来价格）。<br>
  <b>盲盘 BLIND</b>：真实历史行情换上随机代号和马甲（B-0001 这类）——你看不出它是哪只股票，排行榜分位只认它的成绩。<br>
  <b>等权指数 / 对照日</b>：把一个盘里所有股票当天收盘价平均，再把第一天定为 100——三条曲线放一起看三盘走势分离（展示派生，不进成绩）。<br>
  <b>维持担保比例 / 强平线</b>：净值 ÷ 负债。跌破 <b>0.30</b> 触发强平报警，赛季结算时自动卖出持仓还债。<br>
  <b>盲池分位</b>：你的策略成绩在全体盲盘随机策略池里排第几（服务端重算，非自报）。<br>
  <b>试验计数 N / Deflated Sharpe / PBO</b>：平台偷偷记账你试了几次模型（N），试得越多、正式成绩的「运气成分」扣得越狠——防过拟合三件套。<br>
  <b>揭示日程</b>：盲盘 K 线按交易日逐日解锁——到日子才能「开箱」看当天真容（确定性调度——提前偷看不可能）。<br>
  <b>管理口令</b>：开赛/结算/归档这类管理员操作的密码——在「管理区 · 游戏主控台」输入；玩家日常游玩不需要它。
  </div></details>
  <h3 style="font-size:15px">想上模型？两档工作台</h3>
  <p class="hint" style="font-size:13px;line-height:1.9;max-width:860px">
  • <b>策略工作台</b>：不写代码——用白名单积木搭策略回测（确定性、防走私）。<br>
  • <b>ML 实验室</b>：在浏览器里写 Python（numpy/sklearn 可用）训模型——模型只输出信号（目标仓位），<b>正式成绩只认服务端权威重跑</b>；数据集里埋了中性名陷阱列，误用即未来信息、成绩作废。配套问答见「教程」知识角（选修）。</p>
  <details style="margin-top:10px"><summary style="cursor:pointer;font-size:13px">设计出处（工程文档索引）</summary>
  <p class="hint" style="font-size:12px">玩法（docs/02）· 撮合与成本（docs/06）· 防过拟合（docs/07）· 治理（work/00）；不变量 I1–I6 在 work/01。</p></details>
  <details style="margin-top:14px"><summary style="cursor:pointer;font-size:13px">开发者附录（面板 ↔ 服务端端点对照——B184 按钮文案已去路径，技术细节在此）</summary>
  <div class="hint" style="font-size:12px;line-height:2">
  交易台：下单/推进 = <code>POST /season/{sid}/trade/(buy|sell)/advance</code> · 账户 = <code>GET /season/{sid}/account</code> · 借贷 = <code>POST /season/{sid}/loan/(borrow|repay)</code><br>
  赛季结算面板：盲池分位 = <code>POST /season/{sid}/rank</code> · 结算 = <code>POST /season/{sid}/settle</code>（单结算带 player_id）<br>
  主控台：注册玩家 = <code>POST /player/register</code> · 入季 = <code>POST /season/{sid}/join</code> · 开赛/结算/归档 = <code>POST /season/{sid}/(open|settle|archive)</code> · 种 AI 对手 = <code>POST /season/{sid}/bots</code> · 状态/名单 = <code>GET /season/{sid}/(status|players)</code> · 排行榜/成绩单 = <code>GET /season/{sid}/(leaderboard|report)</code> · 历史赛季 = <code>GET /seasons</code> · 玩家档案 = <code>GET /player/{pid}</code><br>
  工作台：T1 回测 = <code>POST /season/{sid}/backtest</code> · ML 数据集/实验 = <code>GET|POST /season/{sid}/ml/(dataset|experiment)</code><br>
  账号 = <code>POST /auth/(register|login|logout)</code> + <code>GET /auth/me</code> · 教学任务链 = <code>GET /teaching/quest/{sid}/{pid}</code> · 数据健康 = <code>GET /data/health</code><br>
  「管理口令」即请求头 <code>X-Server-Secret</code>；玩家登录态 = <code>X-Auth-Token</code>。完整路由表见服务端根路由 <code>GET /</code> 与 docs/01 §5。
  </div></details>
  `;
}

// ---------------- P12 账号（D186/B175 登录体系序一——question 三拍板①②③兑现） ----------------
// 形态：一账号多档案（拍板①）+ 登录后玩家操作免 secret（拍板②——token 走
// X-Auth-Token，服务端 _auth_write 归属判定）+ 旧本地档案保留不迁移（拍板③
// ⛔ 认领）；管理面（开赛/结算/归档/bots）仍需 secret（secret 体系并行 ⛔ 替代）。
// 当前玩家 = localStorage 本机持久（D196 翻 D177——player_id 非凭据；secret 仍 sessionStorage）；
// token = localStorage 本机持久（D194/B189——开局页「继续游戏」配套；7 天 TTL 服务端权威，/auth/me 校验失效清态）。
export const USERNAME_RE_FRONTEND = /^[A-Za-z0-9_-]{3,32}$/;   // 服务端 USERNAME_RE 同源现读（B189 起供 main.ts 开局页复用）

export async function renderAuth(host: HTMLElement): Promise<void> {
  host.textContent = "";   // renderActive 先塞骨架屏——渲染函数自清场（B174 频闪教训）
  host.append(panelShell("账号",
    "注册/登录：一账号多档案 + 登录后玩家操作免管理口令（交易/推进/入季/借贷自动带登录态）+ 旧本地档案保留不迁移；管理面（开赛/结算/归档/机器人）仍需管理口令"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "本地文件模式不支持账号功能" }),
      el("p", { className: "hint", text: "账号功能需连服务端——以 ?src=api&port=NNNN 打开后使用。" }));
    host.append(c);
    return;
  }
  const box = el("div", { style: "margin-top:12px" });
  host.append(box);
  if (getAuthToken()) {
    await renderLoggedIn(box);
  } else {
    renderAuthForms(box);
  }
}

function renderAuthForms(box: HTMLElement): void {
  box.textContent = "";
  // ---- 注册卡（注册并登录一步走——注册幂等/冲突服务端裁决） ----
  const regCard = el("div", { className: "card", attrs: { style: "margin-top:4px", id: "auth-reg-card" } });
  regCard.append(el("div", { className: "card-k", text: "注册账号" }),
    el("p", { className: "hint", text: "用户名 3-32 位字母数字_-；密码 6-128 位（加密落库，不存明文）。注册成功自动登录。" }));
  const regU = el("input", { attrs: { placeholder: "用户名（3-32 位字母数字_-）", style: "max-width:220px", id: "auth-reg-u" } }) as HTMLInputElement;
  const regP = el("input", { attrs: { placeholder: "密码（6-128 位）", type: "password", style: "max-width:180px" } }) as HTMLInputElement;
  const regBtn = el("button", { text: "注册并登录", className: "btn btn-accent" });
  const regRow = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  regRow.append(regU, regP, regBtn);
  regCard.append(regRow);
  // ---- 登录卡 ----
  const loginCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  loginCard.append(el("div", { className: "card-k", text: "登录" }),
    el("p", { className: "hint", text: "登录态本机持久（7 天服务端有效期——刷新自动续用，开局页一键「继续游戏」）。登录后玩家操作免管理口令。" }));
  const loginU = el("input", { attrs: { placeholder: "用户名", style: "max-width:220px" } }) as HTMLInputElement;
  const loginP = el("input", { attrs: { placeholder: "密码", type: "password", style: "max-width:180px" } }) as HTMLInputElement;
  const loginBtn = el("button", { text: "登录", className: "btn btn-accent" });
  const loginRow = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  loginRow.append(loginU, loginP, loginBtn);
  loginCard.append(loginRow);
  box.append(regCard, loginCard);

  async function doLogin(username: string, password: string): Promise<void> {
    loginBtn.textContent = "…";
    regBtn.textContent = "…";
    try {
      const r = await api.authLogin(username, password);
      setAuthToken(r.token);
      // D196（LF3-01）：登录即激活玩家上下文（无档案自动建默认——与开局页同一单点）
      let pid = "";
      try { pid = await ensurePlayerContext(); } catch { /* 解析失败不挡——下方档案列表手动路径仍在 */ }
      toast(`登录成功：${r.username}（有效期至 ${r.expires_at.slice(0, 10)}）${pid ? `——当前档案「${pid}」` : ""}`, "ok");
      window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：登录=身份变化——面板全面板重建
      await renderLoggedIn(box);
    } catch (e) { toast(`登录被拒：${errText(e)}`, "err", 4200); }
    loginBtn.textContent = "登录";
    regBtn.textContent = "注册并登录";
  }

  regBtn.addEventListener("click", async () => {
    const u = regU.value.trim(), p = regP.value;
    if (!USERNAME_RE_FRONTEND.test(u)) { toast("用户名格式不对（3-32 位字母数字_-）", "err"); return; }
    if (p.length < 6 || p.length > 128) { toast("密码长度须为 6-128 位", "err"); return; }
    regBtn.textContent = "…";
    try {
      await api.authRegister(u, p);
      await doLogin(u, p);
      return;   // doLogin 已复位按钮文案（LF3-03：独立「注册完成/幂等」toast 撤——登录合一枚）
    } catch (e) { toast(`注册被拒：${errText(e)}`, "err", 4200); }
    regBtn.textContent = "注册并登录";
  });
  loginBtn.addEventListener("click", async () => {
    const u = loginU.value.trim(), p = loginP.value;
    if (!u || !p) { toast("用户名/密码不能为空", "err"); return; }
    await doLogin(u, p);
  });
}

async function renderLoggedIn(box: HTMLElement): Promise<void> {
  box.textContent = "";
  let me: AuthMeView;
  try {
    me = await api.authMe();
  } catch (e) {
    setAuthToken("");   // 会话过期/无效——清态回登录面（服务端 401 权威裁决）
    toast(`登录态已失效：${errText(e)}——请重新登录`, "err", 4200);
    renderAuthForms(box);
    return;
  }
  // ---- 身份卡 ----
  const who = el("div", { className: "cards" });
  who.append(card("已登录", me.username, `注册于 ${me.created_at?.slice(0, 10) ?? "—"}`, true),
    card("档案数", String(me.profiles.length), "一账号多档案（拍板①）"),
    card("当前玩家", getPlayerId() || "未选择（正在用演示账户）", "本机记住（7 天）——档案旁「以此身份游戏」可切换"));
  box.append(who);
  // ---- 档案列表 ----
  const profCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  profCard.append(el("div", { className: "card-k", text: "我的玩家档案" }));
  if (!me.profiles.length) {
    profCard.append(    el("p", { className: "hint", text: "暂无档案——用下方表单创建（归本账号，免管理口令）。" }));
  }
  for (const p of me.profiles) {
    const row = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap;align-items:center" });
    const useBtn = el("button", { text: "以此身份游戏", className: "btn" });
    const pid = p.player_id;
    useBtn.addEventListener("click", () => {
      setPlayerId(pid);
      toast(`当前玩家：${pid}（${p.display_name}）——交易/推进/借贷本会话免管理口令`, "ok");
      void renderLoggedIn(box);   // 当前玩家卡回刷
    });
    row.append(el("span", { className: "badge", text: pid }),
      el("span", { className: "hint", text: p.display_name }),
      el("span", { className: "hint", text: p.created_at.slice(0, 10) }),
      useBtn);
    profCard.append(row);
  }
  // ---- 新建档案（token 归属注册——拍板②免 secret） ----
  const newPid = el("input", { attrs: { placeholder: "player_id（1-32 位字母数字_-）", style: "max-width:220px" } }) as HTMLInputElement;
  const newName = el("input", { attrs: { placeholder: "显示名（≤32 字）", style: "max-width:150px" } }) as HTMLInputElement;
  const newBtn = el("button", { text: "注册档案（归本账号）", className: "btn btn-accent" });
  const newRow = el("div", { className: "row", style: "margin-top:12px;gap:10px;flex-wrap:wrap" });
  newRow.append(newPid, newName, newBtn);
    profCard.append(el("p", { className: "hint", style: "margin-top:12px", text: "新建档案：注册后归本账号；之后入季/交易/推进/借贷均可凭登录态操作（免管理口令）。" }), newRow);
  box.append(profCard);
  // ---- 入季快捷（当前玩家）+ 已入季徽标（B195/E2） ----
  const joinRow = el("div", { className: "row", style: "margin-top:12px;gap:10px;flex-wrap:wrap", attrs: { id: "auth-join-row" } });
  const joinBtn = el("button", { text: `当前玩家入季（${SEASON}）`, className: "btn", attrs: { id: "auth-join" } });
  const joinedBadge = el("span", { className: "badge badge-ok", text: `已入季（${SEASON}）` });
  const markJoined = (): void => { joinRow.textContent = ""; joinRow.append(joinedBadge); };   // 已入季 = 徽标替代按钮（⛔ 死按钮）
  joinRow.append(joinBtn);
  box.append(joinRow);
  // B195/E2：已入季态现读——api.player(pid).seasons 含 SEASON ⇒ 徽标先行；
  // 读失败保持按钮（点按走服务端权威裁决 ⛔ 预判假态）
  const curPid = getPlayerId();
  if (curPid) {
    void api.player(curPid).then((prof) => {
      if (prof.seasons.some((sn) => sn.season_id === SEASON)) markJoined();
    }).catch(() => undefined);
  }
  // ---- 登出 ----
  const outRow = el("div", { className: "row", style: "margin-top:16px" });
  const logoutBtn = el("button", { text: "登出", className: "btn" });
  outRow.append(logoutBtn);
  box.append(outRow);

  newBtn.addEventListener("click", async () => {
    const pid = newPid.value.trim(), name = newName.value.trim();
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("玩家 id 格式不对（1-32 位字母数字_-）", "err"); return; }
    if (!name || name.length > 32) { toast("显示名不能为空且不超过 32 字", "err"); return; }
    newBtn.textContent = "…";
    try {
      const r = await api.register(pid, name);   // postJSON 自动带 X-Auth-Token（服务端归属绑定）
      setPlayerId(pid);
      toast(`档案注册完成：${r.display_name}——已设为当前玩家${r.idempotent ? "（该档案已存在，未重复）" : ""}`, "ok");
      await renderLoggedIn(box);
    } catch (e) { toast(`档案注册被拒：${errText(e)}`, "err", 4200); newBtn.textContent = "注册档案（token 归属）"; }
  });
  joinBtn.addEventListener("click", async () => {
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先点档案旁「以此身份游戏」", "err", 4200); return; }
    joinBtn.textContent = "…";
    try {
      const r = await api.join(SEASON, pid);   // token 免 secret（拍板②）
      toast(`入季完成：${pid}（${r.idempotent ? "此前已入季，资金未重复发放" : `初始资金 ${r.cash ?? "1000000"} 到账`}）`, "ok");
      markJoined();   // B195/E2：入季成功 = 按钮换徽标（服务端 200 权威）
      window.dispatchEvent(new CustomEvent("mt:joined"));   // B197/F1：入季即重查引导轨（同主控台 join 点——两径同事件）
    } catch (e) { toast(`入季被拒：${errText(e)}`, "err", 4200); }
    joinBtn.textContent = `当前玩家入季（${SEASON}）`;
  });
  logoutBtn.addEventListener("click", async () => {
    logoutBtn.textContent = "…";
    try {
      await api.authLogout();
    } catch { /* 网络失败也照常清本地态——服务端 TTL 兜底 */ }
    setAuthToken("");
      toast("已登出（登录态已清除）", "ok");
    window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：登出=身份变化——面板全面板重建
    renderAuthForms(box);
  });
}
