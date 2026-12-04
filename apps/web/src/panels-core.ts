// src/panels-core.ts —— 面板共享状态与助手（B219/D225 panels.ts 拆分批——hub 态单点 + 跨域助手）。
// 状态纪律：S 对象单点（域模块 import 读写——⛔ 各域复制态）；symSeries/tsOrder = Map/数组
// 引用态（方法变异 ⛔ 重赋值）。缓存语义：dataQuotes/snapshot 模块级一次加载，⟳ 经
// resetPanelsCache 清缓存重拉（B111 语义）；行情快照失败即当次降级下次重试（B205 注记）。

import { api, SEASON, getPlayerId, isGuestPlayer, ensureGuestContext } from "./api.js";
import { errText } from "./copy.js";
import { el, fmt, toast, confirmModal } from "./ui.js";
import type { CandleDatum } from "./chart.js";
import type { Snapshot, AccountStateView, LoanState, LiveQuote, BlindBar, PlayerSeasonView } from "./types.js";

// ---------------- 共享状态（域模块经 import { S } 读写） ----------------
// joinConfirm：入季成功确认卡状态（B206/W9——console join 成功即记，sid 门控切季不残留）。
// twinRefs/twinBlindRet/twinLastMyRet：对照卡刷新通道（B212/D219——mt:acct-changed 随动重算）。
// B268/P0b（B267 走查实锤）：snap 采 getter/setter 对——任何写 S.snap 的路径
// （含直赋）都经 setter 把 snapIndexed 打回 false，ensureSnapshot 见 false 即补
// indexSnapshot（不变式单点：S.snap 在场 ⇒ symSeries/tsOrder 必已索引）。原伤：
// fillTwinBlind 直赋 S.snap 绕过索引 ⇒ 入季后盲盘行情「24,327 bars / 0 只 × 0 日」
// 永久空载，⟳ 刷新才恢复。
let _snap: Snapshot | null = null;
let snapIndexed = false;

export const S = {
  get snap(): Snapshot | null { return _snap; },
  set snap(v: Snapshot | null) { _snap = v; snapIndexed = false; },
  quotesCache: null as { map: Map<string, LiveQuote>; err: string } | null,
  acct: null as AccountStateView | null,
  loan: null as LoanState | null,
  loanHostRef: null as HTMLElement | null,
  joinConfirm: null as { sid: string; pid: string; cash: string | null; idempotent: boolean } | null,
  twinRefs: null as { my: HTMLElement; gap: HTMLElement; blind: HTMLElement } | null,
  twinBlindRet: null as number | null,
  twinLastMyRet: null as number | null,
};

export const symSeries = new Map<string, CandleDatum[]>();
export const tsOrder: string[] = [];

// C21（B208 细节打磨批）：涨跌箭头前缀——方向不止靠红绿（色弱可读；判据与颜色类
// 同构：>= 0 ▲ / < 0 ▼）。适用涨跌 pct 显示位；盈亏/差值已带 +/- 显式符号
// （B205/B201 先例）不叠加箭头。
export const arrowTxt = (v: number, s: string): string => `${v >= 0 ? "▲ " : "▼ "}${s}`;


export async function ensureQuotes(): Promise<{ map: Map<string, LiveQuote>; err: string }> {
  if (S.quotesCache) return S.quotesCache;
  const map = new Map<string, LiveQuote>();
  try {
    for (const q of (await api.dataQuotes()).quotes) map.set(q.symbol_id, q);
  } catch (e) {
    // ⛔ 失败入缓存——单次 500/锁竞争瞬时抖动不该把三列永久钉死"—"（B205 UI 目检咬出）：
    // 失败即返回当次降级，下次调用重试。
    return { map: new Map<string, LiveQuote>(), err: errText(e) };
  }
  S.quotesCache = { map, err: "" };
  return S.quotesCache;
}


export function posPnl(p: { symbol_id: string; qty: number; cost_basis: string }):
  { price: number; mv: number; pnl: number } | null {
  const q = S.quotesCache === null ? undefined : S.quotesCache.map.get(p.symbol_id);
  if (!q) return null;
  const price = Number(q.close);
  if (!(price > 0)) return null;
  const mv = price * p.qty;
  const cost = Number(p.cost_basis);
  return { price, mv, pnl: Number.isFinite(cost) ? mv - cost * p.qty : NaN };
}


export function seasonLabel(): string { return S.snap?.season_id ?? SEASON; }


// 「⟳ 刷新」缓存复位（B111：原实现不清 S.snap ⇒ 刷新按钮从不真正重拉数据）
export function resetPanelsCache(): void {
  S.twinRefs = null;   // B212/D219：面板重建后旧对照卡元素失效——⛔ 悬挂引用写空气
  S.snap = null;
  S.quotesCache = null;
  symSeries.clear();
  tsOrder.length = 0;
  S.acct = null;
  S.loan = null;
  _liveDayCache = null;   // B285/GP-04：LIVE 日轴随 ⟳ 复位（换季/重进重拉）
}


export async function ensureSnapshot(): Promise<Snapshot> {
  if (!S.snap) {
    S.snap = await api.snapshot();
  }
  if (!snapIndexed) {   // B268/P0b：直赋/复位后自愈——见 false 即补索引（⛔ 永跳）
    indexSnapshot(S.snap);
  }
  return S.snap;
}


export function indexSnapshot(s: Snapshot): void {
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
  snapIndexed = true;   // B268/P0b：索引完成落旗——与 snap setter 配对的单点不变式
}


export function topMovers(limit: number): Array<{ sym: string; last: CandleDatum; chg: number; prev: CandleDatum | null }> {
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
export function panelShell(title: string, hint: string): HTMLElement {
  const head = el("div", { className: "panel-head" });
  head.append(el("h2", { text: title }), el("span", { className: "hint", text: hint }));
  return head;
}


export function card(k: string, v: string, x?: string, big = false): HTMLElement {
  const c = el("div", { className: "card" });
  c.append(el("div", { className: "card-k", text: k }));
  const vn = el("div", { className: "card-v" + (big ? " lg" : ""), text: v });
  c.append(vn);
  if (x !== undefined) c.append(el("div", { className: "card-x", text: x }));
  return c;
}


export function numCard(k: string, n: number, digits = 2, x?: string): HTMLElement {
  void digits;   // fmt.money 固定 2 位——签名兼容保留
  const c = card(k, fmt.money(n), x, true);
  const v = c.querySelector(".card-v") as HTMLElement;
  countUp(k, v, n);
  return c;
}

export function countUp(key: string, v: HTMLElement, n: number): void {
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


// 跨渲染 from 记忆（B111）：同 key 数字卡回刷时从旧值滚到新值 ⛔ 每次从 0 重滚
export const numMemo = new Map<string, number>();

export function fileOnlyBadge(): HTMLElement {
  return el("span", { className: "badge badge-warn", text: "file 模式——展示为主" });
}


export function emptyRow(text: string): HTMLElement {
  const td = el("td", { className: "empty" });
  td.setAttribute("colspan", "8");
  td.textContent = text;
  const tr = el("tr");
  tr.append(td);
  return tr;
}


// B201/C1：盲盘等权同期（展示派生）——快照盲盘 bars 按标的取首尾收盘，等权平均收益。
// ⛔ 语义计算口径：仅展示对照，⛔ 参与任何成绩/排名判定（排名只认服务端重算）。
// B285/GP-04：sameDays = 同期截断——只取前 sameDays 个对照日（= 玩家已过 LIVE 游戏
// 日数 k——「同期」标签中期诚实化：修前我方 k 日 NAV 收益对盲盘全窗 27 日收益，系统性
// 偏差）；未传 = 全窗（向后兼容——GP-03 榜行窗末定价配全窗基线即用此形态）。
// 返回 days = 实际采用对照日数（截断后），totalDays = 全窗对照日数（消费方判截断态）。
export function blindEqualWeight(bars: BlindBar[], sameDays?: number): { ret: number | null; nSyms: number; days: number; totalDays: number } {
  if (!bars.length) return { ret: null, nSyms: 0, days: 0, totalDays: 0 };
  const dayOf = (ts: string): number => {
    const m = /(\d+)$/.exec(ts);
    return m ? parseInt(m[1], 10) : Number.MAX_SAFE_INTEGER;
  };
  const sorted = [...bars].sort((a, b) => dayOf(a.ts) - dayOf(b.ts));
  const dayList: string[] = [];
  const daySeen = new Set<string>();
  for (const b of sorted) {
    if (!daySeen.has(b.ts)) { daySeen.add(b.ts); dayList.push(b.ts); }
  }
  const totalDays = dayList.length;
  const keep = sameDays === undefined
    ? totalDays
    : Math.max(0, Math.min(Math.floor(sameDays), totalDays));
  const keptDays = new Set(dayList.slice(0, keep));
  const first = new Map<string, number>();
  const last = new Map<string, number>();
  for (const b of sorted) {
    if (!keptDays.has(b.ts)) continue;   // B285/GP-04：同期截断——窗外日剔除
    const c = parseFloat(b.close);
    if (!Number.isFinite(c) || c <= 0) continue;
    if (!first.has(b.symbol_id)) first.set(b.symbol_id, c);
    last.set(b.symbol_id, c);
  }
  let sum = 0, n = 0;
  for (const [sym, f] of first) {
    const l = last.get(sym);
    if (l === undefined || !(f > 0)) continue;
    sum += (l - f) / f;
    n += 1;
  }
  return { ret: n ? (sum / n) * 100 : null, nSyms: n, days: keep, totalDays };
}

// B285/GP-04：已过游戏日数 k——**扫描窗内** ≤ 游标（account.last_action_date）的交易日
// 计数。窗 = LIVE 日轴末 totalDays 日（盲盘窗长单源）——LIVE 板全史 526 日 ⛔ 整轴计数：
// b285 冒烟实锤 dataIndex 60 日轴回溯到窗外史日（08-18 起）⇒ k=46 → cap 全窗 → 假同期
// 无前缀。'' = 首动作前 ⇒ 0；游标先于窗起（B257 首笔全史任选）⇒ 0（消费方二分文案）。
// ISO 日期串比较（ts/cursor 均 YYYY-MM-DD——影子视图同族）。
export function gameDaysElapsed(cursor: string, liveDays: string[], totalDays: number): number {
  if (!cursor || totalDays <= 0) return 0;
  const win = liveDays.slice(-totalDays);
  let k = 0;
  for (const d of win) {
    if (d <= cursor) k += 1;
  }
  return k;
}

// B285/GP-04：LIVE 日轴（dataIndex 现读——游标→k 的对照序）；赛季窗静态 ⇒ 会话级缓存
// 一次拉取（⟳ resetPanelsCache 同清——重进面板不重拉）。失败 = null（消费方全窗降级
// + 诚实标注，⛔ 假同期）。
let _liveDayCache: string[] | null = null;
export async function liveDayAxis(): Promise<string[] | null> {
  if (_liveDayCache) return _liveDayCache;
  try {
    const r = await api.dataIndex("LIVE", 60);
    const days = r.points.map((p) => p.ts).sort();
    _liveDayCache = days.length ? days : null;
    return _liveDayCache;
  } catch {
    return null;   // 不可得 ⇒ null（不缓存失败——下次重试）
  }
}


// D178（B157）：玩家上下文徽章——getPlayerId 本机持久（D196 localStorage 翻案——非 sessionStorage）；
// 空 = MVP 缺省账户（additive 拍板：未选玩家维持既有语义 ⛔ 动）。注册/切换/清除 = 游戏主控台（P11 段二）。
export function playerBadge(): HTMLElement {
  const pid = getPlayerId();
  const b = el("div", { className: "card", style: "margin-top:12px" });
  if (isGuestPlayer()) {
    // B295/D295：per-session 游客账户——会话级身份如实说清（⛔「本机记住」话术：
    // 关标签页即释放；不入榜/不发成就/操作不带入注册档案）。
    b.append(el("div", { className: "card-k", text: "游客账户（本次会话专属）" }));
    b.append(el("p", { className: "mono", text: `当前玩家：${pid}` }));
    b.append(el("p", { className: "hint", text: "本次会话专属的体验账户——不入排行榜、不发成就、关闭标签页即释放；注册并建档后战绩归你。" }));
    // B296/D296：显式重开——不必关标签页即可换新游客账户；二次确认防误触。
    const resetBtn = el("button", { className: "btn", text: "重开一局（新游客账户）", attrs: { style: "margin-top:8px" } });
    resetBtn.addEventListener("click", () => void (async () => {
      const ok = await confirmModal(
        "重开一局？",
        "将创建一个全新的游客账户（100 万初始资金）。当前账户的持仓与成交不会带入新账户；注册账号后才能长期保留战绩。");
      if (!ok) return;
      const oldText = resetBtn.textContent;
      resetBtn.disabled = true;
      resetBtn.textContent = "正在重开…";
      try {
        const pid2 = await ensureGuestContext(true);
        toast(`已重开——新游客账户 ${pid2}`, "ok");
        window.dispatchEvent(new CustomEvent("mt:identity-changed"));
      } catch (e) {
        toast(`重开失败：${errText(e)}`, "err", 4200);
      } finally {
        resetBtn.disabled = false;
        resetBtn.textContent = oldText;
      }
    })());
    b.append(resetBtn);
  } else if (pid) {
    b.append(el("div", { className: "card-k", text: "当前玩家（本机记住）" }));
    b.append(el("p", { className: "mono", text: `当前玩家：${pid}` }));
    b.append(el("p", { className: "hint", text: "本面板数据按此玩家显示；未入季的玩家会提示先入季。切换/清除玩家 = 「账号」或「游戏主控台」。" }));
  } else {
    // B279/W12 刀②：空 pid 面临公共演示账户——共享语义说透（多游客共用累积，
    // ⛔ 读作「我一个人的战绩」）。B295：仅游客会话签发失败回落时触达。
    b.append(el("div", { className: "card-k", text: "当前玩家（本机记住）" }));
    b.append(el("p", { className: "hint", text: "未选玩家——本面板显示公共演示账户（持仓/操作为所有游客共享累积，非你专属）。注册/切换玩家 = 「账号」或「游戏主控台」。" }));
  }
  return b;
}


export function recentTradeDate(): Date {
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


// B212/D219：账户变动事件——单点派发（main 监听：HUD/twin/数据面板失效）
// B238/NC-01+NC-07（D244）：事件名收敛共享常量单源——B219 机械改名曾给派发侧
// 事件名加 "S." 前缀而监听侧零改，六派发点整链致哑（G115 两侧零耦合全绿逃逸）。
// 派发/监听两侧自此引用同一常量名——改名泄漏结构性绝根。
export const MT_ACCT_CHANGED = "mt:acct-changed";

export function mtAcctChanged(): void {
  window.dispatchEvent(new CustomEvent(MT_ACCT_CHANGED));
}


export function statusBadge(status: string): string {
  return `${status} · ${STATUS_LABEL[status] ?? "未知"}`;
}

export function tierLabel(tier: string): string {
  return `${tier} · ${TIER_LABEL[tier] ?? "未知段位"}`;
}

export function medalLabel(medal: string): string {
  return MEDAL_LABEL[medal] ?? medal;
}


// B158（D179 ①）：彩色段位徽章（styles.css tier-badge 族——LEGEND 金固定色/STAR 主题强调/
// STEADY 主题绿/APPRENTICE 弱化；未知段位如实弱化档 ⛔ 虚构色——tierLabel 同款「未知」语义）
export function tierBadge(tier: string): HTMLElement {
  const cls = tier === "LEGEND" ? "tier-legend" : tier === "STAR" ? "tier-star"
    : tier === "STEADY" ? "tier-steady" : "tier-apprentice";
  return el("span", { className: `tier-badge ${cls}`, text: tierLabel(tier) });
}


// B158（D179 ②）：玩家档案奖牌墙——跨季 medal/tier 计数（定版条目条件键省略如实 ⛔ 虚报；
// 全无奖牌 = 显式空态引导；计数 = 展示层聚合 ⛔ 第二套金融口径）
export function medalWall(seasons: PlayerSeasonView[]): HTMLElement {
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


// ---------------- P12 账号（D186/B175 登录体系序一——question 三拍板①②③兑现） ----------------
// 形态：一账号多档案（拍板①）+ 登录后玩家操作免 secret（拍板②——token 走
// X-Auth-Token，服务端 _auth_write 归属判定）+ 旧本地档案保留不迁移（拍板③
// ⛔ 认领）；管理面（开赛/结算/归档/bots）仍需 secret（secret 体系并行 ⛔ 替代）。
// 当前玩家 = localStorage 本机持久（D196 翻 D177——player_id 非凭据；secret 仍 sessionStorage）；
// token = localStorage 本机持久（D194/B189——开局页「继续游戏」配套；7 天 TTL 服务端权威，/auth/me 校验失效清态）。
export const USERNAME_RE_FRONTEND = /^[A-Za-z0-9_-]{3,32}$/;   // 服务端 USERNAME_RE 同源现读（B189 起供 main.ts 开局页复用）


// 服务端 SEASON_RE/PLAYER_RE 同款（D100 双写注记义务：漂移 ⇒ 前置校验失真 ⛔ 静默——服务端仍终审）
export const SEASON_RE_FRONTEND = /^S\d{4}Q[1-4]$/;

// B221/C5（余量刻度收官——G123）：赛季余量纯派生——季末 = SYYYYQN 季度末日期
// （Q1→3-31 / Q2→6-30 / Q3→9-30 / Q4→12-31——季号纯日历派生 ⛔ settle 口径）；
// 非法季号 ⇒ 无刻度（⛔ 假数据）。B253/T-07 自 main.ts 迁居本模块（放榜横幅
// 「季末」标签同源消费——单实现多导入 ⛔ 第二套派生；G123 锚随动）。
export function seasonQuarterEnd(sid: string): string | null {
  if (!SEASON_RE_FRONTEND.test(sid)) return null;   // 非法季号 ⇒ 无刻度（⛔ 假数据）
  const md = sid[6] === "1" ? "03-31" : sid[6] === "2" ? "06-30"
    : sid[6] === "3" ? "09-30" : "12-31";
  return `${sid.slice(1, 5)}-${md}`;
}

export const PLAYER_RE_FRONTEND = /^[A-Za-z0-9_-]{1,32}$/;


// ---------------- B254/T-06（卷 24）：赛季只读态共享状态源 ----------------
// settled = status !== "RUNNING"（SETTLED/ARCHIVED 同归只读）；状态 = api.seasonStatus
// (SEASON) 服务端权威单源 fetch（卷 25 雷④ 兑现：B253 renderLeaderboard 本地 fetch
// 迁此共用——只读横幅/总览赛季卡/持仓只读态/终榜仪式各视图消费同一状态源 ⛔ 第二套
// 现读）。状态不可得 ⇒ RUNNING 缺省（诚实缺省 ⛔ 假回看态 ⛔ 假终榜）；放榜日 =
// settled_at 日期面（服务端定版时刻——slice(0,10) 展示派生，⛔ 季末标签混用）。
export let SEASON_STATUS = "";            // "" = 状态不可得（RUNNING 缺省族）
export let SEASON_SETTLED = false;
export let SEASON_SETTLED_LABEL = "";     // 放榜日 YYYY-MM-DD（settled_at.slice(0,10)）
// B284/游戏性：赛季进度条数据源——opened_at（服务端权威单源 fetch 顺带持有
// ⛔ 第二套现读；"" = 开赛时刻不可得 ⇒ 进度条诚实缺省不渲染）。
export let SEASON_OPENED_AT = "";
// 状态同步事件（main 只读横幅随动重画——MT_ACCT_CHANGED 同款单源常量纪律）
export const MT_SEASON_STATUS = "mt:season-status";

export async function syncSeasonStatus(): Promise<void> {
  try {
    const st = await api.seasonStatus(SEASON);
    SEASON_STATUS = st.status;
    SEASON_SETTLED = st.status !== "RUNNING";
    SEASON_SETTLED_LABEL = SEASON_SETTLED && st.settled_at ? st.settled_at.slice(0, 10) : "";
    SEASON_OPENED_AT = st.opened_at ?? "";
  } catch {
    // 状态不可得——RUNNING 缺省（file 模式未映射路径/网络不可达同归——诚实缺省）
    SEASON_STATUS = "";
    SEASON_SETTLED = false;
    SEASON_SETTLED_LABEL = "";
    SEASON_OPENED_AT = "";
  }
  window.dispatchEvent(new CustomEvent(MT_SEASON_STATUS));
}

// B272/D276（GP-05 回流链）：切季跳转——保留 src/port 等既有 URL 参数仅换
// season（reopen 续开成功后跳新季——long-term loop UI 接线收口；整页重载 =
// 全模块状态随季重建 ⛔ 旧季残留）。
export function switchSeason(newSid: string): void {
  const u = new URL(location.href);
  u.searchParams.set("season", newSid);
  location.href = u.toString();
}


// 展示层翻译（D176 拍板②：wire 枚举英文——展示层翻译 status 同款先例；
// ⛔ 改判服务端枚举——仅展示映射，未知值如实「未知」）
export const STATUS_LABEL: Record<string, string> = {
  DRAFT: "未开赛", RUNNING: "进行中", SETTLED: "已结算", ARCHIVED: "已归档",
};

export const TIER_LABEL: Record<string, string> = {
  LEGEND: "传奇", STAR: "明星", STEADY: "稳健", APPRENTICE: "学徒",
};

export const MEDAL_LABEL: Record<string, string> = {
  GOLD: "🥇 金牌", SILVER: "🥈 银牌", BRONZE: "🥉 铜牌",
};
