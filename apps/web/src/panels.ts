// src/panels.ts —— 九大面板（B087 前端体验刀——网页游戏门面）。
// 纪律延续：⛔ 假接线（数据不可得 ⇒ 显式空态/禁用态+原因）；⛔ file 假交互；
// ⛔ 前端第二套净值/收益口径（KPI 一律读服务端字段；展示派生线在图表层显式标注）；
// ⛔ I6 泄漏（BLIND 面只出现 rand_id/B-xxxx）。

import { api, SRC, SEASON, getSecret, setSecret, getPlayerId, setPlayerId, getAuthToken, setAuthToken } from "./api.js";
import { renderKline, renderLine, type CandleDatum, type LinePoint } from "./chart.js";
import {
  el, fmt, toast, confirmModal, sparkline, mountChart, destroyAllCharts,
  BORROW_LIMIT_FRONTEND, MARGIN_CALL_RATIO_FRONTEND,
} from "./ui.js";
import type { Snapshot, AccountStateView, LoanState, TradeResult, GeneratorManualView, SettleResult, PlayerSeasonView, AuthMeView, TeachingLevelMeta, TeachingLevelPayload, TeachingAttempt } from "./types.js";

// ---------------- 缓存 ----------------
let snap: Snapshot | null = null;
const symSeries = new Map<string, CandleDatum[]>();
const tsOrder: string[] = [];
let acct: AccountStateView | null = null;
let loan: LoanState | null = null;
let loanHostRef: HTMLElement | null = null;   // renderLoan 自存 host——doLoan 成功回刷目标（B111 修错接线：原误绑揭示面板 host）

export function seasonLabel(): string { return snap?.season_id ?? SEASON; }

// 「⟳ 刷新」缓存复位（B111：原实现不清 snap ⇒ 刷新按钮从不真正重拉数据）
export function resetPanelsCache(): void {
  snap = null;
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
// P1 双盘行情
// ============================================================
export async function renderMarket(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("盲盘行情",
    "混淆真实历史生成的观察宇宙（I6——只出现 rand_id，揭晓前无人知晓对应谁）"));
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
      const c = el("button", { className: "chip", text: m.sym.replace("B4", "…") });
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
    { const h1 = el("div", { className: "chart-head" }); h1.append(el("h3", { text: "全池等权指数（展示派生——区间累计，⛔ 服务端结算口径）" })); idxCard.append(h1); }
    const idxHost = el("div", { className: "chart-host sm" });
    idxCard.append(idxHost);
    host.append(idxCard);

    // ===== 标的列表 =====
    const tblHead = el("div", { className: "panel-head", style: "margin-top:26px" });
    const search = el("input", { attrs: { type: "search", placeholder: "搜索 rand_id…", style: "max-width:240px", "aria-label": "搜索标的" } });
    tblHead.append(el("h2", { text: "标的列表" }), search);
    host.append(tblHead);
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
          el("td", { className: `mono ${d1 >= 0 ? "up" : "down"}`, text: fmt.pct(d1) }),
          el("td", { className: `mono ${r.rangeChg >= 0 ? "up" : "down"}`, text: fmt.pct(r.rangeChg) }),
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
      metaRow.append(el("span", { text: "最新" }), el("b", { className: `mono ${d1 >= 0 ? "up" : "down"}`, text: `${fmt.money(last.c)}（${fmt.pct(d1)}）` }));
      metaRow.append(el("span", { className: "badge", text: `I5 新鲜度：DELAYED——快照口径 ⛔ 实时` }));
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
    host.append(el("div", { className: "empty", text: `⛔ 快照加载失败：${String(e)}` }));
  }
}

// ============================================================
// P2 交易台
// ============================================================
export async function renderTrade(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("交易台", "服务端权威撮合（G019 信号日次日 open 成交——⛔ body 传价）"));
  if (SRC !== "api") {
    const lock = el("div", { className: "card", style: "border-color:var(--warn)" });
    lock.append(el("div", { className: "card-k", text: "交互锁定" }));
    lock.append(el("p", { className: "hint", text: `file 模式 ⛔ 假交互（D100 纪律延续）。启动后端后以 ?src=api&port=NNNN 打开即可实盘：\npython packages/api/server.py（env MARKETTWIN_SERVER_SECRET —— 起服打印端口）` }));
    host.append(lock);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) { toast(`账户读取失败：${String(e)}`, "err"); return; }

  const secCard = el("div", { className: "card" });
  secCard.append(el("div", { className: "card-k", text: "X-Server-Secret（本地演示口径——内存态 ⛔ 持久化 ⛔ 生产）" }));
  const secIn = el("input", { attrs: { type: "password", placeholder: "服务端 secret——用户自输" } }) as HTMLInputElement;
  secIn.value = getSecret();
  const secSave = el("button", { text: "保存到本会话", className: "btn" });
  secSave.addEventListener("click", () => {
    setSecret(secIn.value.trim());
    toast(secIn.value ? "secret 已就绪（本会话内存态）" : "secret 已清空", "ok");
    void renderTrade(host);
  });
  const secRow = el("div", { className: "row", style: "margin-top:8px" });
  secRow.append(secIn, secSave);
  secCard.append(secRow);
  host.append(secCard);

  const grid = el("div", { className: "grid-32" });
  const formCard = el("div", { className: "card" });
  const sideCard = el("div", { className: "col" });
  grid.append(formCard, sideCard);
  host.append(grid);

  formCard.append(el("div", { className: "card-k", text: "下单（POST /trade/buy|sell——四订单类型 × 四 TIF 全通 D110）" }));
  const fg = el("div", { className: "form-grid", attrs: { style: "margin-top:10px" } });
  formCard.append(fg);

  const mkField = (label: string, node: HTMLElement): HTMLElement => {
    const f = el("div", { className: "field" });
    f.append(el("label", { text: label }));
    f.append(node);
    return f;
  };
  const sym = el("input", { attrs: { placeholder: "LIVE 代码（600165 / 920001 / 0000001）" } }) as HTMLInputElement;
  const qty = el("input", { attrs: { placeholder: "100 起（整数倍）", inputmode: "numeric" } }) as HTMLInputElement;
  const day = el("input", { attrs: { type: "date", value: recentTradeDate().toISOString().slice(0, 10) } }) as HTMLInputElement;
  const otype = el("select") as HTMLSelectElement;
  for (const t of ["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]) {
    const o = document.createElement("option"); o.value = t; o.textContent = t; otype.append(o);
  }
  const tif = el("select") as HTMLSelectElement;
  for (const t of ["DAY", "GTC", "IOC", "FOK"]) {
    const o = document.createElement("option"); o.value = t; o.textContent = t; tif.append(o);
  }
  const limitIn = el("input", { attrs: { placeholder: "limit_price", inputmode: "decimal" } }) as HTMLInputElement;
  const stopIn = el("input", { attrs: { placeholder: "stop_price", inputmode: "decimal" } }) as HTMLInputElement;
  fg.append(mkField("标的 symbol_id", sym), mkField("数量 qty", qty),
    mkField("信号日（次日成交）", day), mkField("订单类型", otype),
    mkField("TIF", tif), mkField("限价", limitIn), mkField("止损价", stopIn));

  // 语义必填提示（服务端显式 400 防线——前端只做条件显隐 ⛔ 拦截语义）
  const semHint = el("div", { className: "hint", text: "LIMIT/STOP_LIMIT ⇒ limit_price 必填；STOP/STOP_LIMIT ⇒ stop_price 必填（服务端显式 400 ⛔ 静默 0 价）。IOC/FOK ⇒ 参与率 cap 场景部分成交/全单拒。" });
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
    status.textContent = "…";
    try {
      const r = kind === "buy" ? await api.buy(currentBody()) : await api.sell(currentBody());
      tradeReceipt(status, r);
      toast(kind === "buy" ? "买入回执已入账户" : "卖出回执已入账户", "ok");
      if (r.fills.length) window.dispatchEvent(new CustomEvent("mt:first-fill"));   // B177 首单成交 → main 注册引导（先玩后注册）
      acct = await api.account();          // 成交后账户真值回刷（旧版 loadTrade 语义——B087 找回）
      renderSide();
    } catch (e) {
      status.textContent = `⛔ ${String(e)}`;
    }
  }
  const buyBtn = el("button", { text: "买入", className: "btn btn-buy" });
  const sellBtn = el("button", { text: "卖出", className: "btn btn-sell" });
  buyBtn.addEventListener("click", () => void act("buy"));
  sellBtn.addEventListener("click", () => void act("sell"));
  actions.append(buyBtn, sellBtn);

  // 挂单推进
  const advRow = el("div", { className: "row", style: "margin-top:12px;padding-top:12px;border-top:1px solid var(--line-1)" });
  const advDay = el("input", { attrs: { type: "date", value: day.value, "aria-label": "推进目标日" } }) as HTMLInputElement;
  const advBtn = el("button", { text: "推进挂单（/trade/advance）", className: "btn" });
  advRow.append(el("span", { className: "hint", text: "推进目标日：" }), advDay, advBtn);
  formCard.append(advRow);

  async function adv(): Promise<void> {
    advBtn.textContent = "…";
    try {
      const r = await api.advance(advDay.value);
      tradeReceipt(status, r);
      toast(`advance 成交 ${r.fills.length} / 拒单 ${r.rejects.length}`, r.rejects.length ? "info" : "ok");
      acct = await api.account();
      renderSide();
    } catch (e) { status.textContent = `⛔ advance：${String(e)}`; }
    advBtn.textContent = "推进挂单（/trade/advance）";
  }
  advBtn.addEventListener("click", () => void adv());

  // 右侧：账户快照 + 持仓速览
  function renderSide(): void {
    sideCard.textContent = "";
    if (!acct) return;
    const cards = el("div", { className: "cards" });
    cards.append(
      numCard("现金 cash", +acct.cash),
      numCard("净值 nav（服务端 ⛔ 前端重算）", +acct.nav),
    );
    const ratio = acct.margin_ratio === null ? null : Number(acct.margin_ratio);
    if (ratio === null) {
      cards.append(card("强平线", "无负债", `margin_ratio = null（D97 语义）`));
    } else {
      const danger = ratio < MARGIN_CALL_RATIO_FRONTEND;
      const c = card("维持担保比例", ratio.toFixed(2),
        danger ? `⚠ 低于强平线 ${MARGIN_CALL_RATIO_FRONTEND}——settle 将自动强平（D104）` : `强平线 ${MARGIN_CALL_RATIO_FRONTEND}`);
      const vEl = c.querySelector(".card-v") as HTMLElement;
      vEl.style.color = danger ? "var(--danger)" : "var(--ok)";
      cards.append(c);
    }
    sideCard.append(cards);

    const posWrap = el("div", { className: "tbl-wrap", attrs: { style: "max-height:340px" } });
    const tb = el("table");
    const h = el("tr");
    for (const t of ["symbol", "持仓", "可卖（T+1 锁定）", "成本", "现值成本计"]) h.append(el("th", { text: t }));
    const thead = el("thead"); const tbody = el("tbody");
    thead.append(h);
    for (const p of acct.positions) {
      const avail = p.avail_qty ?? p.qty;   // /account 无此键 ⇒ 缺省全可卖（回执面才有 T+1 真值——契约现读）
      const locked = avail < p.qty;
      const tr = el("tr");
      tr.append(el("td", { className: "mono", text: p.symbol_id }),
        el("td", { className: "mono", text: fmt.int(p.qty) }),
        el("td", { className: `mono ${locked ? "down" : ""}`, text: `${fmt.int(avail)}${locked ? "（锁定）" : ""}` }),
        el("td", { className: "mono", text: fmt.money(p.cost_basis) }),
        el("td", { className: "mono", text: fmt.money(p.qty * +p.cost_basis) }));
      tbody.append(tr);
    }
    if (acct.positions.length === 0) tbody.append(emptyRow("当前零持仓"));
    tb.append(thead, tbody);
    posWrap.append(tb);
    const head = el("div", { className: "panel-head" });
    head.append(el("h2", { text: "持仓与挂单" }));
    sideCard.append(head, posWrap);
    sideCard.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: "可卖列：/account 契约无 avail_qty ⇒ 缺省全可卖；T+1 锁定真值以成交回执为准（D123 契约注记）。" }));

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
    if (acct.pending_orders.length === 0) ptbody.append(emptyRow("零挂单（GTC 挂单在此列，advance 推进撮合）"));
    ptb.append(pthead, ptbody);
    pendWrap.append(ptb);
    const ph = el("div", { className: "panel-head" });
    ph.append(el("h2", { text: `挂单（${acct.pending_orders.length}）` }));
    sideCard.append(ph, pendWrap);
  }
  renderSide();
}

function tradeReceipt(status: HTMLElement, r: TradeResult): void {
  const lines: string[] = [];
  if (r.fills.length) {
    lines.push(`成交：` + r.fills.map(f => `${f.qty}股@${f.price}（费 ${f.costs_total}）`).join("，"));
  }
  if (r.rejects.length) lines.push(`拒单：` + r.rejects.map(x => `${x.reason} ×${fmt.int(x.attempted_qty)}`).join("，"));
  if (r.pending.length) lines.push(`挂单中 ${r.pending.length} 单`);
  lines.push(`cash ${fmt.money(r.cash)} → nav ${fmt.money(r.nav)}`);
  status.textContent = lines.join("\n");
}

function emptyRow(text: string): HTMLElement {
  const td = el("td", { className: "empty" });
  td.setAttribute("colspan", "8");
  td.textContent = text;
  const tr = el("tr");
  tr.append(td);
  return tr;
}

// D178（B157）：玩家上下文徽章——sessionStorage 本会话玩家（getPlayerId——D177 ② 同源）；
// 空 = MVP 缺省账户（additive 拍板：未选玩家维持既有语义 ⛔ 动）。注册/切换/清除 = 游戏主控台（P11 段二）。
function playerBadge(): HTMLElement {
  const pid = getPlayerId();
  const b = el("div", { className: "card", style: "margin-top:12px" });
  b.append(el("div", { className: "card-k", text: "玩家上下文（本会话——D178 贯穿）" }));
  if (pid) {
    b.append(el("p", { className: "mono", text: `当前玩家：${pid}` }));
    b.append(el("p", { className: "hint", text: "本面板读写按此玩家（读面未入季 = 默认初始态 ⛔ 闸；写面未入季 = 400 引导先入季——主控台段二）。切换/清除 = 游戏主控台（P11）。" }));
  } else {
    b.append(el("p", { className: "hint", text: "未选玩家——本面板维持 MVP 缺省账户既有语义。注册/切换玩家 = 游戏主控台（P11 段二）。" }));
  }
  return b;
}

function recentTradeDate(): Date {
  // 缺省信号日 = 今天 - 1 天（次日有 bar 概率最高；用户可改——⛔ 服务端语义前端猜测）
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return d;
}

// ============================================================
// P3 账户
// ============================================================
export async function renderAccount(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("我的账户", "cash/nav/持仓/挂单——服务端权威（I4）"));
  if (SRC !== "api") {   // file 模式显式引导卡（B111：原走「发请求→红错」路径——⛔ 假接线纪律应为显式空态）
    host.append(fileOnlyBadge());
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "账户为 api 交互面" }),
      el("p", { className: "hint", text: "file 模式无账户数据拷贝（/season/{s}/account）——以 ?src=api&port=NNNN 打开后可读（服务端权威 I4）。" }));
    host.append(g);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
    const s = await ensureSnapshot();
    const cards = el("div", { className: "cards" });
    cards.append(numCard("现金 cash", +acct.cash), numCard("净值 nav", +acct.nav));
    cards.append(numCard("负债合计", +acct.loan_principal + +acct.loan_interest_accrued, 2,
      `本金 ${fmt.money(acct.loan_principal)} + 应计息 ${fmt.money(acct.loan_interest_accrued)}`));
    const ratio = acct.margin_ratio === null ? null : Number(acct.margin_ratio);
    cards.append(card("维持担保比例", ratio === null ? "无负债" : ratio.toFixed(2),
      ratio === null ? "" : ratio < MARGIN_CALL_RATIO_FRONTEND ? "⚠ 低于强平线，settle 自动强平" : `强平线 ${MARGIN_CALL_RATIO_FRONTEND}`));
    cards.append(card("赛季", s.season_id, `盲窗口 ${s.reveal_schedule.length} 交易日 · ${symSeries.size} 只`));
    host.append(cards);

    // 持仓表 + 挂单表复用交易台逻辑（简化：直接内联表）
    const wrap = el("div", { className: "tbl-wrap", style: "margin-top:18px" });
    const tb = el("table");
    const thead = el("thead");
    const h = el("tr");
    for (const t of ["symbol", "数量", "可卖", "成本", "市值(成本)"]) h.append(el("th", { text: t }));
    thead.append(h);
    const tbody = el("tbody");
    for (const p of acct.positions) {
      const tr = el("tr");
      const avail = p.avail_qty ?? p.qty;   // /account 无此键 ⇒ 缺省全可卖（回执面才有 T+1 真值——契约现读）
      const locked = avail < p.qty;
      tr.append(el("td", { className: "mono", text: p.symbol_id }),
        el("td", { className: "mono", text: fmt.int(p.qty) }),
        el("td", { className: `mono ${locked ? "down" : ""}`, text: `${fmt.int(avail)}${locked ? " 🔒" : ""}` }),
        el("td", { className: "mono", text: fmt.money(p.cost_basis) }),
        el("td", { className: "mono", text: fmt.money(+p.cost_basis * p.qty) }));
      tbody.append(tr);
    }
    if (!acct.positions.length) tbody.append(emptyRow("零持仓——去「交易台」下第一单"));
    tb.append(thead, tbody);
    wrap.append(tb);
    host.append(wrap);
    const hint = el("div", { className: "hint", style: "margin-top:10px", text: "持仓 symbol 为 LIVE 代码（交易台同源）——盲盘 rand_id 见「盲盘行情」「盲盘揭示」。可卖列：/account 契约无 avail_qty ⇒ 缺省全可卖；T+1 锁定真值以成交回执为准（D123）。" });
    host.append(hint);
  } catch (e) {
    host.append(el("div", { className: "empty", text: `⛔ 账户读取失败：${String(e)}` }));
  }
}

// ============================================================
// P4 贷款
// ============================================================
export async function renderLoan(host: HTMLElement): Promise<void> {
  host.textContent = "";
  loanHostRef = host;   // 自存 host——doLoan 成功后 renderLoanHost 回刷本面板（B111 修错接线）
  host.append(panelShell("两融借款", "日息 0.05%（年化 ~18.25%）——利息优先偿还（两融惯例 D97）——额度 ≤ 初始现金 2x"));
  if (SRC !== "api") {   // file 模式显式引导卡（B111：原走「发请求→红错」路径）
    host.append(fileOnlyBadge());
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "贷款为 api 交互面" }),
      el("p", { className: "hint", text: "file 模式无贷款数据拷贝（/season/{s}/loan）——以 ?src=api&port=NNNN 打开后可读（日息计提 D97/D102）。" }));
    host.append(g);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    loan = await api.loan();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) {
    host.append(el("div", { className: "empty", text: `⛔ 贷款状态读取失败：${String(e)}` }));
    return;
  }
  const principal = Number(loan.loan_principal);
  const pct = Math.min(100, (principal / BORROW_LIMIT_FRONTEND) * 100);
  const cards = el("div", { className: "cards" });
  cards.append(
    numCard("未偿本金", principal),
    numCard("应计利息", Number(loan.interest_accrued)),
    card("日息率", loan.daily_rate, "单利计提 ⛔ 复利（D97）"),
    card("额度进度", `${pct.toFixed(1)}%`, `上限 ${fmt.money(BORROW_LIMIT_FRONTEND)}（与服务端 BORROW_LIMIT 同值 ⚠ 双写注记）`),
  );
  host.append(cards);
  const bar = el("div", { className: "bar" + (pct > 85 ? " danger" : ""), attrs: { style: "margin-top:14px" } });
  bar.append(el("i", { attrs: { style: `width:${pct.toFixed(2)}%` } }));
  host.append(bar);
  host.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: `最近记账 ${loan.updated_at ?? "（实时视图——account_states 同源 D102）"}` }));

  const row = el("div", { className: "row", attrs: { style: "margin-top:18px" } });
  const amt = el("input", { attrs: { placeholder: "金额（1,000 起——服务端显式拒绝）", inputmode: "decimal", style: "max-width:240px" } }) as HTMLInputElement;
  const bBtn = el("button", { text: "借入", className: "btn btn-buy" });
  const rBtn = el("button", { text: "还款（利息优先）", className: "btn btn-sell" });
  const st = el("div", { className: "status-line" });
  bBtn.addEventListener("click", () => void doLoan("borrow", amt, st));
  rBtn.addEventListener("click", () => void doLoan("repay", amt, st));
  row.append(amt, bBtn, rBtn);
  host.append(row, st);
}

async function doLoan(kind: "borrow" | "repay", amt: HTMLInputElement, st: HTMLElement): Promise<void> {
  st.textContent = "…";
  try {
    const r = kind === "borrow" ? await api.borrow(amt.value) : await api.repay(amt.value);
    st.textContent = `✓ ${kind} cash=${fmt.money(r.cash)} 本金=${fmt.money(r.loan_principal)} 应计=${fmt.money(r.interest_accrued)}`;
    toast(kind === "borrow" ? "借入成功——现金已联动" : "还款成功——利息优先", "ok");
    await renderLoanHost();
  } catch (e) { st.textContent = `⛔ ${String(e)}`; }
}
async function renderLoanHost(): Promise<void> {
  if (loanHostRef) await renderLoan(loanHostRef);
}

// ============================================================
// P5 盲盘揭示
// ============================================================
export async function renderReveal(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("盲盘揭示", "reveal_schedule——bar i 第 i+1 交易日揭示（G046 确定性调度 ⛔ BYOK 加速）"));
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
    const candles: CandleDatum[] = dailySorted.map(([t, d]) => ({
      t: t.replace("B-", "D"), o: 0, h: d.hiSum / d.n, l: d.loSum / d.n, c: d.last / d.n, v: d.vol,
    }));
    for (let i = 0; i < candles.length; i++) candles[i].o = i === 0 ? candles[0].c : candles[i - 1].c;
    const chartCard = el("div", { className: "chart-card" });
    const ch = el("div", { className: "chart-host" });
    const chh = el("div", { className: "chart-head" });
    chh.append(el("h3", { text: "宇宙均线（全池 high/low/close 均值——揭示进度可视化 ⛔ 个股行情）" }));
    chartCard.append(chh, ch);
    host.append(chartCard);
    // 面板隐藏时 width=0——先入 DOM 再挂载（render() 已 append 完毕才调 chart）——main.js 保证激活顺序
    mountChart("reveal", ch, () => renderKline(ch, candles));
    host.append(el("div", { className: "hint", attrs: { style: "margin-top:8px" }, text: "揭示语义：每根日线由当日全池混淆行情聚合而成；真实映射在揭示期后才可被玩家验证。" }));

    const tblWrap = el("div", { className: "tbl-wrap", style: "margin-top:16px" });
    const tb = el("table");
    const th = el("thead"); const thr = el("tr");
    for (const t of ["rel_idx", "reveal_day"]) thr.append(el("th", { text: t }));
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
      agreeTxt = same ? "——API 与快照调度逐项对拍一致 ✓" : "——⚠ API 与快照调度失配（表列 API 值，以服务端为准）";
    }
    { const ph = el("div", { className: "panel-head" }); ph.append(el("h2", { text: `揭示调度（前 ${Math.min(25, src.length)} 日${agreeTxt}）` })); host.append(ph); }
  } catch (e) {
    host.append(el("div", { className: "empty", text: `⛔ 揭示面加载失败：${String(e)}` }));
  }
}

// ============================================================
// P6 教学关
// ============================================================
// P6 教学关（B178/D188 互动化重做：13 关顺序解锁——体验关亲手触发引擎/
// 判定关你来当机检/阅读关看懂即过；判定服务端 levels 引擎同源 ⛔ 客户端
// 假判定；进度 localStorage（服务端零会话）；file 模式 ⛔ 互动降级只读）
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
      card("verdict", audit.verdict),
      card("关 9 raise", audit.level9_raise_caught ? "捕获 ✓" : "⛔ 未捕获"),
      card("自评臂", audit.self_assessment_clean ? "干净 ✓" : "⛔ 异常"),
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
    box.append(el("div", { className: "empty", text: `自证报告加载失败（${String(e)}）——file 模式需 audit.json 拷贝；api 模式先跑 pipelines/teaching_demo.py` }));
  }
}

export async function renderTeaching(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("教学关（互动）", "13 关顺序解锁：体验关亲手触发引擎 · 判定关你来当机检 · 阅读关看懂即过——判定全走服务端引擎同源（⛔ 客户端假判定）"));
  if (SRC !== "api") {
    const lock = el("div", { className: "card", attrs: { style: "border-color:var(--warn)" } });
    lock.append(el("div", { className: "card-k", text: "互动教学需 api 模式" }));
    lock.append(el("p", { className: "hint", text: "file 模式 ⛔ 假交互——教学判定必须走服务端引擎。本地起服后以 ?src=api&port=NNNN 打开即可互动；下面附录可看只读自证报告。" }));
    host.append(lock);
    await appendTeachAudit(host);
    return;
  }
  const { levels } = await api.teachingLevels();
  let done = loadTeachProgress();
  let active: number = levels.find(l => !done.includes(l.level))?.level ?? levels[levels.length - 1].level;

  const bar = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  bar.append(el("div", { className: "card-k", text: `通关进度：${done.length} / ${levels.length}` }));
  const barRow = el("div", { className: "row", style: "margin-top:8px;align-items:center" });
  for (const m of levels) {
    const b = el("span", { className: `badge ${done.includes(m.level) ? "badge-ok" : "badge-src-file"}`, attrs: { style: "cursor:pointer", title: `关 ${m.level} · ${m.title}` }, text: done.includes(m.level) ? `${m.level}✓` : `${m.level}` });
    b.addEventListener("click", () => { active = m.level; void renderTeaching(host); });
    barRow.append(b);
  }
  const reset = el("button", { text: "重置进度", className: "btn", attrs: { style: "margin-left:12px" } });
  reset.addEventListener("click", () => { saveTeachProgress([]); void renderTeaching(host); });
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
            next.addEventListener("click", () => void renderTeaching(host));
            result.append(next);
            toast(`关 ${m.level}「${m.title}」通关`, "ok");
          } else {
            for (const b of Array.from(btnRow.children)) (b as HTMLButtonElement).disabled = false;
            btn.textContent = o.label;
          }
        } catch (e) {
          result.textContent = "";
          result.append(el("div", { className: "empty", text: `⛔ 判定失败：${String(e)}` }));
          for (const b of Array.from(btnRow.children)) (b as HTMLButtonElement).disabled = false;
          btn.textContent = o.label;
        }
      });
      btnRow.append(btn);
    }
    c.append(btnRow, result);
    grid.append(c);
  }
  await appendTeachAudit(host);
}

// ============================================================
// P7 结算与排名（破坏性操作二次确认）
// ============================================================
export async function renderSettle(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("赛季结算与盲池分位", "⚠ settle 终态语义：服务端重算（D71）+ 负债计息 + 强平自动变现——操作后挂单/负债按服务端规则演化——请确认后执行"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("p", { className: "hint", text: "file 模式 ⛔ 结算交互——以 ?src=api&port=NNNN 打开。" }));
    host.append(c);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文徽章——单结算按钮随会话玩家显隐
  if (!getSecret()) {
    const c = el("div", { className: "card", style: "border-color:var(--warn)" });
    c.append(el("div", { className: "card-k", text: "先配 secret" }),
      el("p", { className: "hint", text: "结算/排名为写面端点——请先到「交易台」顶部填入服务端 secret（D55 env 口径，本地演示）。" }));
    host.append(c);
  }
  const row = el("div", { className: "row", style: "margin-top:12px" });
  const rankBtn = el("button", { text: "查询盲池分位（POST /rank——服务端重算）", className: "btn" });
  const settleBtn = el("button", { text: "赛季结算（POST /settle——终态 + 强平自动变现）", className: "btn btn-danger" });
  const claimIn = el("input", { attrs: { value: "{}", placeholder: 'client_claim JSON，例 {"cum_ret":"0.05"}——服务端与重算对拍', style: "max-width:280px" } }) as HTMLInputElement;
  row.append(el("span", { className: "hint", text: "client_claim JSON：" }), claimIn, rankBtn, settleBtn);
  host.append(row);
  // D178（B157）：单结算当前玩家（additive——会话玩家非空才显示；上方批量按钮语义 ⛔ 动）
  const curPid = getPlayerId();
  if (curPid) {
    const soloRow = el("div", { className: "row", style: "margin-top:12px" });
    const soloBtn = el("button", { text: `单结算当前玩家 ${curPid}（⛔ 状态转移）`, className: "btn" });
    soloBtn.addEventListener("click", async () => {
      if (!getSecret()) { toast("未配 secret——写面端点需 X-Server-Secret，请先到「交易台」顶部输入", "err", 4200); return; }
      if (!await confirmModal(`确认单结算玩家 ${curPid}？`,
        `单结算 = 仅结算该玩家（D174 混合形态/D177 前端接线）：⛔ 赛季状态转移（RUNNING 维持——其余玩家续结算）；重复结算利息双计如实暴露。是否继续？`, false)) return;
      soloBtn.textContent = "单结算中…";
      try {
        const r = await api.settle({}, curPid);
        showSettleOut(r, `单结算 ${curPid}`);
        toast(`单结算 ${curPid} 完成`, "ok");
        try { acct = await api.account(); } catch { /* 瞬时失败可容忍 */ }
      } catch (e) { toast(`单结算失败（未入季玩家先到主控台入季）：${String(e)}`, "err"); }
      soloBtn.textContent = `单结算当前玩家 ${curPid}（⛔ 状态转移）`;
    });
    soloRow.append(el("span", { className: "hint", text: "D178 additive：" }), soloBtn);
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
      dc.append(el("p", { className: "status-err", text: "申报与官方口径失配（D71 服务端不采纳自报）：" + keys.join("、") }));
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
    if (!getSecret()) { toast("未配 secret——写面端点需 X-Server-Secret，请先到「交易台」顶部输入", "err", 4200); return; }
    rankBtn.textContent = "…";
    try {
      const r = await api.rank();
      const cards = el("div", { className: "cards" });
      cards.append(card("分位（官方口径）", r.official.value, `source=${r.official.source}`, true));
      for (const [k, v] of Object.entries(r.diagnostics)) {
        cards.append(innerDiag(k, v));
      }
      out.textContent = "";
      out.append(cards, el("div", { className: "hint", text: r.recompute }));
      toast("分位已刷新（服务端重算）", "ok");
    } catch (e) { toast(`rank 失败（多为缺 synth/live_scan 注册快照或 secret 未配）：${String(e)}`, "err"); }
    rankBtn.textContent = "查询盲池分位（POST /rank——服务端重算）";
  });
  settleBtn.addEventListener("click", async () => {
    if (!getSecret()) { toast("未配 secret——写面端点需 X-Server-Secret，请先到「交易台」顶部输入", "err", 4200); return; }
    let claim: Record<string, unknown> = {};
    const raw = claimIn.value.trim();
    if (raw && raw !== "{}") {
      try { claim = JSON.parse(raw); } catch { toast("client_claim 非 JSON——已按空申报处理", "err"); }
    }
    if (!await confirmModal("确认赛季结算？",
      "settle 将按服务端规则：重算对拍（D71——申报值与官方口径失配会被记录）→ 负债计息 → 强平线检查（触发时持仓变现 auto_repay 开关语义）。此操作会演化账户状态——是否继续？")) return;
    settleBtn.textContent = "结算中…";
    try {
      const r = await api.settle(claim);
      showSettleOut(r);   // D178（B157）：展示提取共享（单结算同形复用——语义零漂移）
      toast("结算完成——账户负债/强平态按服务端规则演化", "ok");
      // 回刷相关面板缓存
      try { acct = await api.account(); } catch { /* file/瞬时失败可容忍 */ }
    } catch (e) { toast(`settle 失败：${String(e)}`, "err"); }
    settleBtn.textContent = "赛季结算（POST /settle——终态 + 强平自动变现）";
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
  host.append(panelShell("生成器说明书", "赛季结束后揭示：家族、噪声底、基准分布、Oracle 上界（docs/02 §7 屏 9——存档审计面公开 ⛔ D83 运行时重算）"));
  let m: GeneratorManualView;
  try {
    m = await api.manual();
  } catch (e) {
    // file 模式缺拷贝 / api 模式 404（SYNTH 快照或 audit 读数缺 = 前置未跑）——显式空态 ⛔ 假接线
    const g = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    g.append(el("div", { className: "card-k", text: "说明书数据不可得" }),
      el("p", { className: "hint", text: `${String(e)}\nfile 模式需 manual.json 运行时拷贝（与 snapshot.json 同目录同口径——probes/b143-manual/manual.json 同形可拷）；api 模式 404 = 前置未跑（D165：先跑 pipelines/alpha_scan.py + season e2e settle 使 SYNTH 快照与 audit 读数就位）。` }));
    host.append(g);
    return;
  }

  // ---- 头排卡：赛季 / 家族 / 噪声底 ----
  const cards = el("div", { className: "cards" });
  cards.append(
    card("赛季", m.season_id, `盲盘与说明书面共用 season_id（I6 混淆面在揭示期后可验证）`),
    card("生成器家族", m.generator_family, "家族命名 = 服务端常量现读（D165 ⛔ 前端硬编码）"),
  );
  if (m.noise_floor === null) {
    cards.append(card("噪声底", "未评估", "noise_floor = null 诚实缺省（D163 ⛔ 假装测过）"));
  } else {
    cards.append(card("噪声底", String(m.noise_floor), "服务端 caller 声明值"));
  }
  host.append(cards);

  // ---- 基准分布（五基准——服务端现算 ⛔ 前端第二套口径）----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "基准分布" }), el("span", { className: "hint", text: "五基准同数同窗同权公平（D163）——Decimal 字符串原样展示（D20）" }));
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
    h.append(el("h2", { text: "Oracle 完美前视上界" }), el("span", { className: "hint", text: "先视全窗逐日 argmax——MVP proxy（真参数 oracle 留 L2 参数化档，D163）" }));
    host.append(h); }
  const o = m.oracle_upper_bound;
  const pickedUniq = new Set(o.picked).size;
  const ocards = el("div", { className: "cards" });
  ocards.append(
    card("sharpe", o.sharpe),
    card("cum_ret", o.cum_ret),
    card("max_dd", o.max_dd),
    card("picked 覆盖", `${pickedUniq} 只 / ${o.picked.length} bar`, `逐 bar 最优 symbol 平局字典序首——全量序列 ⛔ 面板倾倒（D166）`),
  );
  host.append(ocards);

  // ---- 生成器红利（反向指标闭环）----
  { const h = el("div", { className: "panel-head", style: "margin-top:22px" });
    h.append(el("h2", { text: "生成器红利" }), el("span", { className: "hint", text: "median > threshold ⇒ RAISE_DIFFICULTY（D163/D165——threshold = 服务面常量 MVP 产品假设）" }));
    host.append(h); }
  const d = m.generator_dividend;
  const dcards = el("div", { className: "cards" });
  dcards.append(
    card("注册玩家", String(d.n_players)),
    card("红利 median", d.median),
    card("threshold", d.threshold, "GENERATOR_DIVIDEND_THRESHOLD 服务端常量（D165）"),
  );
  const vCard = el("div", { className: "card" });
  vCard.append(el("div", { className: "card-k", text: "verdict" }));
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
    h.append(el("h2", { text: "闸门读数" }), el("span", { className: "hint", text: "服务端注入 audit 现读（D163 ⛔ 硬编码——改 audit ⇒ 此处随动）" }));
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

  host.append(el("div", { className: "hint", style: "margin-top:14px", text: "口径注记：Decimal 字段 = 字符串线格式（D20）原样展示 ⛔ 前端重算；基准/Oracle 为服务端现算（说明书 = 生成器面公开语义 ⛔ BLIND 快照，D165）。" }));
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
  host.append(panelShell("T1 策略工作台",
    "积木 DSL 回测：JSON IR 算子树（白名单 15 算子，根必须 top_k——I4）→ 服务端 runner（G019 前视防线）→ ExperimentLedger 记账 N 递增（G036 ⛔ 重置）；数据面 = SYNTH 快照（⛔ BLIND/LIVE，D168）"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "file 模式 ⛔ 回测交互" }),
      el("p", { className: "hint", text: "回测为写面端点（secret 校验 + 记账）——以 ?src=api&port=NNNN 打开后操作（D100 ⛔ 假交互）。" }));
    host.append(c);
    return;
  }
  if (!getSecret()) {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "先配 secret" }),
      el("p", { className: "hint", text: "回测为写面端点——请先到「交易台」顶部填入服务端 secret（D55 env 口径，本地演示）。" }));
    host.append(c);
  }

  // ---- 树编辑器（textarea + 示例树预填）----
  { const h = el("div", { className: "panel-head", style: "margin-top:18px" });
    h.append(el("h2", { text: "策略树（JSON IR）" }), el("span", { className: "hint", text: '三键树 {"op","args","params"}——validate_dsl 服务端先验 400（白名单/类别链/参数域/走私拒，D167）' }));
    host.append(h); }
  const ta = el("textarea", {
    attrs: {
      rows: "10", spellcheck: "false",
      style: "width:100%;max-width:860px;font-family:var(--font-mono);font-size:12.5px;line-height:1.7;background:var(--bg-2);color:var(--ink-1);border:1px solid var(--line-1);border-radius:var(--radius-lg);padding:10px 12px;resize:vertical",
    },
  }) as HTMLTextAreaElement;
  ta.value = SAMPLE_DSL;
  const sampleBtn = el("button", { text: "填入示例树（动量 top_k）", className: "btn" });
  const runBtn = el("button", { text: "运行回测（POST /backtest——记账 N 递增）", className: "btn btn-accent" });
  const row = el("div", { className: "row", style: "margin-top:10px;gap:10px" });
  row.append(sampleBtn, runBtn);
  host.append(ta, row);
  const out = el("div", { className: "col", style: "margin-top:16px" });
  host.append(out);

  sampleBtn.addEventListener("click", () => { ta.value = SAMPLE_DSL; toast("已填入示例树（E111/E112 探针同款）", "ok"); });

  runBtn.addEventListener("click", async () => {
    if (!getSecret()) { toast("未配 secret——写面端点需 X-Server-Secret，请先到「交易台」顶部输入", "err", 4200); return; }
    let dsl: unknown;
    try { dsl = JSON.parse(ta.value); } catch { toast("树 ⛔ JSON——先修编辑器内容", "err"); return; }
    if (typeof dsl !== "object" || dsl === null || Array.isArray(dsl)) {
      toast("dsl ⛔ 须为 JSON 对象（算子树三键形态）", "err");
      return;
    }
    runBtn.textContent = "回测中…";
    try {
      const r = await api.backtest(dsl);
      out.textContent = "";
      // ---- 结果：metrics 主排 + 记账/窗面副排（Decimal 字符串原样展示——D20 ⛔ 前端重算）----
      const m = el("div", { className: "cards" });
      m.append(
        card("sharpe", r.metrics.sharpe, "experiment.metrics 物理单源（D164）——⛔ 年化", true),
        card("cum_ret", r.metrics.cum_ret, "全窗累计收益（Decimal 字符串原样，D20）"),
        card("max_dd", r.metrics.max_dd, "最大回撤（Decimal 字符串原样，D20）"),
      );
      out.append(m);
      const s = el("div", { className: "cards", style: "margin-top:12px" });
      s.append(
        card("试验 N", String(r.experiment_N), "ExperimentLedger 服务端记账（G036——N 递增 ⛔ 重置）"),
        card("时间步", String(r.n_ts)),
        card("标的数", String(r.n_symbols)),
        card("窗口", r.window, "SYNTH 盘面（⛔ BLIND/LIVE——玩家实验在合成盘，D168）"),
      );
      out.append(s);
      out.append(el("div", { className: "hint", style: "margin-top:10px", text: "口径注记：w_i 只用 ≤i 收盘、吃 i→i+1 段收益（G019 前视防线——改末 bar 不改前段）；strategy_hash = params_hash = sha256(canonical tree JSON)（DSL 无独立超参面——同源双记）；split = PURGED_EMBARGO（D28）。" }));
      toast(`回测完成——试验 N = ${r.experiment_N}（记账已落）`, "ok");
    } catch (e) {
      // 拒面显式解译（401/400/404/503——D168 端点语义）⛔ 静默吞错
      out.textContent = "";
      const c = el("div", { className: "card", attrs: { style: "border-color:var(--danger);margin-top:0" } });
      const msg = e instanceof Error ? e.message : String(e);
      const code = e instanceof Error && "code" in e ? Number((e as { code?: number }).code) : 0;
      let diag = "";
      if (code === 401) diag = "secret 校验失败——检查「交易台」顶部 secret 与服务端 MARKETTWIN_SERVER_SECRET 一致";
      else if (code === 400) diag = "validate_dsl 拒（白名单/类别链/参数域/未声明参数/根非 top_k——D167）——按报文修树";
      else if (code === 404) diag = "SYNTH 快照不可得——前置未跑（先跑 pipelines/alpha_scan.py 使 synth_snapshot.json 就位，D165 同族）";
      else if (code === 503) diag = "synth 快照数据面拒（缺格/空窗/非正价——D71 归一）——检查快照完整性";
      else diag = "请求未达——api 模式先确认 server 已起 + port 正确";
      c.append(el("div", { className: "card-k", text: `回测被拒（HTTP ${code}）` }),
        el("p", { className: "mono", style: "font-size:12px", text: msg }),
        el("p", { className: "hint", text: diag }));
      out.append(c);
      toast(`回测被拒：${msg}`, "err", 5200);
    }
    runBtn.textContent = "运行回测（POST /backtest——记账 N 递增）";
  });

  // ---- 算子注册表参考（15 算子——与服务端 dsl.py _OPS 双写，D100 注记义务）----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "算子注册表" }), el("span", { className: "hint", text: "15 算子（D167）——与服务端 packages/experiment/dsl.py _OPS 双写（D100 注记义务：漂移 ⇒ 提示失真 ⛔ 静默）；weights ⛔ 作输入——根必须 top_k（I4）" }));
    host.append(h); }
  const OPS_REF: Array<[string, string, string, string]> = [
    ["close", "0", "—", "收盘价序列（num）"],
    ["const", "0", "v", "常数序列（有限数值域）"],
    ["returns", "1", "n", "n 日收益"],
    ["sma", "1", "n", "简单滚动均值"],
    ["ema", "1", "span", "指数滚动均值"],
    ["stdev", "1", "n", "滚动标准差"],
    ["cs_rank", "1", "—", "截面降序名次 0=最大（平局字典序——I2 确定性）"],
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
  host.append(el("div", { className: "hint", style: "margin-top:12px", text: "教学注记：任何白名单外的 op（eval/exec/__import__/open…）一律拒——T1 面结构性根除任意代码执行（D167）；未声明参数拒（center=True 走私防线——G039 的 DSL 前置）；I6 禁区键（seed/secret/hmac）树内拒；节点 64/深度 8 上限。" }));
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
    wall.append(el("span", { className: "hint", text: "暂无奖牌——定版批量结算收口后上榜（D176 金银铜 = final_rank 1/2/3）" }));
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
    "赛季运营 + 本地多玩家 + 胜负目标面（D171 四期——game 面 11 端点，D177）：状态机/开赛/结算（批量收口 + 单结算）/归档 + 玩家注册/入季/切换（sessionStorage 本会话态）+ 历史赛季 + 排行榜 + 成绩单（段位/奖牌/收益率——Decimal 字符串原样 D20 ⛔ 前端重算）"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "file 模式 ⛔ 主控台交互" }),
      el("p", { className: "hint", text: "主控台 11 端点均为 api 模式面（读面公开端点 + 写面 secret 校验）——file 模式无数据拷贝，以 ?src=api&port=NNNN 打开（D100 ⛔ 假交互）。" }));
    host.append(c);
    return;
  }
  if (!getSecret()) {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "管理面需 secret（玩家面可登录免）" }),
      el("p", { className: "hint", text: "B176 自查随动（D186 双鉴权）：开赛/结算/归档为管理面——需 secret（「交易台」顶部输入）；注册/入季可凭「账号」tab 登录态操作（token 归属——玩家操作免 secret）。" }));
    host.append(c);
  }

  // ---- 段一：赛季运营（状态卡 + 开赛/结算/归档） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:18px" });
    h.append(el("h2", { text: "赛季运营" }), el("span", { className: "hint", text: "状态机 D172（无行 = RUNNING 视图）+ 开赛幂等 + 结算混合形态 D174 + 归档 D175（仅 SETTLED）" }));
    host.append(h); }
  const sidIn = el("input", { attrs: { value: SEASON, placeholder: "SYYYYQN", style: "max-width:130px" } }) as HTMLInputElement;
  const stRefreshBtn = el("button", { text: "刷新状态", className: "btn" });
  const openBtn = el("button", { text: "开赛（POST /open）", className: "btn" });
  const settleAllBtn = el("button", { text: "批量结算·赛季收口（POST /settle）", className: "btn btn-danger" });
  const settleOneBtn = el("button", { text: "单结算当前玩家", className: "btn" });
  const archiveBtn = el("button", { text: "归档（POST /archive）", className: "btn" });
  const row1 = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  row1.append(el("span", { className: "hint", text: "赛季 sid：" }), sidIn, stRefreshBtn);
  const rowOps = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  rowOps.append(openBtn, settleAllBtn, settleOneBtn, archiveBtn);
  host.append(row1, rowOps);
  const stCards = el("div", { className: "cards", style: "margin-top:12px" });
  const settleOut = el("div", { className: "col", style: "margin-top:12px" });
  host.append(stCards, settleOut);

  const curSid = (): string => sidIn.value.trim();
  const needSid = (): boolean => {
    if (!SEASON_RE_FRONTEND.test(curSid())) { toast("sid ⛔ 格式（SYYYYQN）", "err"); return false; }
    return true;
  };
  const needSecret = (): boolean => {
    if (!getSecret()) { toast("未配 secret——写面端点需 X-Server-Secret，请先到「交易台」顶部输入", "err", 4200); return false; }
    return true;
  };

  async function refreshStatus(): Promise<void> {
    if (!needSid()) return;
    try {
      const r = await api.seasonStatus(curSid());
      stCards.textContent = "";
      stCards.append(
        card("状态", statusBadge(r.status), "无行 = RUNNING 视图（D172 ②）", true),
        card("opened_at", r.opened_at ?? "—（隐式 RUNNING 未落行）"),
        card("settled_at", r.settled_at ?? "—"),
      );
    } catch (e) { toast(`status 拉取失败：${String(e)}`, "err"); }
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
    s.append(card("结算账户数", String(Object.keys(r.players ?? {}).length), "players 键 per-账户分组（D174）"));
    if (r.loan) s.append(card("负债计息", r.loan.interest_accrued, `本金 ${r.loan.loan_principal}`));
    if (r.margin_call) s.append(card("margin_call", "触发", "强平检查已执行（D98/D104）"));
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
      const r = await api.openSeason(curSid());
      toast(`开赛完成：${r.status}（${r.idempotent ? "幂等——已开赛，opened_at 未漂移" : "新开赛"}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`开赛被拒：${String(e)}`, "err", 4200); }
    openBtn.textContent = "开赛（POST /open）";
  });

  settleAllBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认批量结算（赛季收口）？",
      "settle 批量全员（D174）：该季全部账户跑完整结算管线（计息/强平）→ RUNNING→SETTLED 终态 → 战绩定版落表（名次/段位/奖牌，D175/D176——此后本季交易/推进/结算全闸拒）。重复批量结算利息重复计提如实。是否继续？")) return;
    settleAllBtn.textContent = "结算中…";
    try {
      const r = await api.settle({}, undefined, curSid());
      showSettle(r, `批量结算结果（${curSid()}）`);
      toast("批量结算完成——赛季已收口（SETTLED + 定版落表）", "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`结算失败：${String(e)}`, "err", 5200); }
    settleAllBtn.textContent = "批量结算·赛季收口（POST /settle）";
  });

  settleOneBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先在「玩家」段注册/切换", "err", 4200); return; }
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("当前玩家 id ⛔ 格式", "err"); return; }
    if (!await confirmModal(`确认单结算玩家 ${pid}？`,
      "settle 单结算（D174 混合形态）：只结算该玩家——⛔ 状态转移（RUNNING 维持，其余玩家续结算）；赛季收口走批量结算。是否继续？", false)) return;
    settleOneBtn.textContent = "结算中…";
    try {
      const r = await api.settle({}, pid, curSid());
      showSettle(r, `单结算结果（${pid}——RUNNING 维持）`);
      toast(`单结算完成：${pid}（RUNNING 维持）`, "ok");
    } catch (e) { toast(`单结算失败：${String(e)}`, "err", 5200); }
    settleOneBtn.textContent = "单结算当前玩家";
  });

  archiveBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认归档该赛季？",
      "archive（D175）：仅 SETTLED 可归档；SETTLED → ARCHIVED 终态——此后写面全闸拒（历史只读可查）。是否继续？")) return;
    archiveBtn.textContent = "…";
    try {
      const r = await api.archiveSeason(curSid());
      toast(`归档完成：${r.status}（${r.idempotent ? "幂等——已归档，archived_at 未漂移" : "新归档"}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`归档被拒：${String(e)}`, "err", 4200); }
    archiveBtn.textContent = "归档（POST /archive）";
  });

  // ---- 段二：玩家（注册/切换/入季——当前玩家 sessionStorage 本会话态，D177 拍板②） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "玩家" }), el("span", { className: "hint", text: "本地多玩家（D171 ②/D173）：幂等注册（同 id 同名 200/异名 400 ⛔ 静默改写）+ 入季发初始资金 100 万（幂等防双发）+ 当前玩家本会话态（刷新丢回缺省 MVP 面）" }));
    host.append(h); }
  const playerChip = el("span", { className: "badge", text: "" });
  function syncPlayerChip(): void {
    const pid = getPlayerId();
    playerChip.textContent = pid ? `当前玩家：${pid}` : "当前玩家：未设置（缺省 MVP 面）";
  }
  syncPlayerChip();
  const row2 = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  row2.append(playerChip);
  const regPidIn = el("input", { attrs: { placeholder: "player_id（1-32 位字母数字_-）", style: "max-width:210px" } }) as HTMLInputElement;
  const regNameIn = el("input", { attrs: { placeholder: "显示名（≤32 字）", style: "max-width:150px" } }) as HTMLInputElement;
  const regBtn = el("button", { text: "注册（POST /player/register）", className: "btn btn-accent" });
  const row3 = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  row3.append(regPidIn, regNameIn, regBtn);
  const switchPidIn = el("input", { attrs: { placeholder: "player_id 切换（空 = 清空回缺省）", style: "max-width:210px" } }) as HTMLInputElement;
  const switchBtn = el("button", { text: "切换", className: "btn" });
  const joinBtn = el("button", { text: "当前玩家入季（POST /join）", className: "btn" });
  const row4 = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  row4.append(switchPidIn, switchBtn, joinBtn);
  const rosterLine = el("div", { className: "hint", style: "margin-top:6px", text: "入季名单：—" });
  host.append(row2, row3, row4, rosterLine);

  regBtn.addEventListener("click", async () => {
    if (!needSecret()) return;
    const pid = regPidIn.value.trim();
    const name = regNameIn.value.trim();
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("player_id ⛔ 格式（1-32 位字母数字_-）", "err"); return; }
    if (!name || name.length > 32) { toast("display_name ⛔ 空/超 32 字", "err"); return; }
    regBtn.textContent = "…";
    try {
      const r = await api.register(pid, name);
      setPlayerId(pid);           // 注册成功即切换为当前玩家（本会话态）
      syncPlayerChip();
      toast(`注册完成：${r.display_name}（${r.idempotent ? "幂等——已注册" : "新注册"}）——已设为当前玩家`, "ok");
    } catch (e) { toast(`注册被拒：${String(e)}`, "err", 4200); }
    regBtn.textContent = "注册（POST /player/register）";
  });

  switchBtn.addEventListener("click", () => {
    const pid = switchPidIn.value.trim();
    if (!pid) { setPlayerId(""); syncPlayerChip(); toast("已清空当前玩家（回缺省 MVP 面）", "info"); return; }
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("player_id ⛔ 格式（1-32 位字母数字_-）", "err"); return; }
    setPlayerId(pid);
    syncPlayerChip();
    toast(`当前玩家：${pid}（本会话态——刷新回缺省）`, "ok");
  });

  joinBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先注册/切换", "err", 4200); return; }
    joinBtn.textContent = "…";
    try {
      const r = await api.join(curSid(), pid);
      toast(`入季完成：${r.season_id} / ${r.player_id}（${r.idempotent ? "幂等——已入季，资金不双发" : `初始资金 ${r.cash ?? "—"}` }）`, "ok");
      await refreshStatus();
    } catch (e) { toast(`入季被拒：${String(e)}`, "err", 4200); }
    joinBtn.textContent = "当前玩家入季（POST /join）";
  });

  // ---- 段三：玩家档案（跨季战绩——段位/奖牌展示，D175/D176） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "玩家档案" }), el("span", { className: "hint", text: "GET /player/{pid}（D173/D175/D176）：跨季战绩累积——定版条目 rank/equity/tier/medal（未定版 results_frozen=false ⛔ 假名次）" }));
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
    } catch (e) { toast(`档案查询失败：${String(e)}`, "err", 4200); }
    profileBtn.textContent = "查询当前玩家档案";
  });

  // ---- 段四：历史赛季列表（D175） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "历史赛季" }), el("span", { className: "hint", text: "GET /seasons（D175）：仅显式落行季（season_id 字典序）——隐式无行季 ⛔ 列 ⛔ 虚构" }));
    host.append(h); }
  const seasonsOut = el("div", { className: "col", style: "margin-top:10px" });
  host.append(seasonsOut);
  async function refreshSeasons(): Promise<void> {
    try {
      const r = await api.seasons();
      seasonsOut.textContent = "";
      if (r.count === 0) {
        seasonsOut.append(el("div", { className: "empty", text: "无显式落行季——「开赛」后此处可查" }));
        return;
      }
      const wrap = el("div", { className: "tbl-wrap" });
      const t = el("table");
      const thead = el("thead");
      const th = el("tr");
      for (const x of ["赛季", "状态", "opened_at", "settled_at", "archived_at", "入季数", "定版数"]) th.append(el("th", { text: x }));
      thead.append(th);
      const tb = el("tbody");
      for (const s of r.seasons) {
        const tr = el("tr");
        tr.append(el("td", { className: "mono", text: s.season_id }),
          el("td", { text: statusBadge(s.status) }),
          el("td", { className: "mono", text: s.opened_at ?? "—" }),
          el("td", { className: "mono", text: s.settled_at ?? "—" }),
          el("td", { className: "mono", text: s.archived_at ?? "—" }),
          el("td", { className: "mono", text: String(s.player_count) }),
          el("td", { className: "mono", text: String(s.results_count) }));
        tb.append(tr);
      }
      t.append(thead, tb);
      wrap.append(t);
      seasonsOut.append(wrap);
    } catch (e) {
      seasonsOut.textContent = "";
      seasonsOut.append(el("div", { className: "empty", text: `seasons 拉取失败：${String(e)}` }));
    }
  }

  // ---- 段五：排行榜（运行时现算 D174）+ 成绩单（定版面 D176） ----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "排行榜与成绩单" }), el("span", { className: "hint", text: "leaderboard（D174 运行时现算——live_store 定价 + 空池如实）+ report（D176 成绩单定版面——仅定版后可读；段位四档绝对收益 + 金银铜）" }));
    host.append(h); }
  const lbBtn = el("button", { text: "刷新排行榜（GET /leaderboard）", className: "btn" });
  const repBtn = el("button", { text: "刷新成绩单（GET /report）", className: "btn" });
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
        lbOut.append(el("div", { className: "empty", text: "空池——显式玩家入季后可查（mvp-player ⛔ 列——D174）" }));
      } else {
        const wrap = el("div", { className: "tbl-wrap" });
        const t = el("table");
        const thead = el("thead");
        const th = el("tr");
        for (const x of ["rank", "player_id", "显示名", "nav", "debt", "equity"]) th.append(el("th", { text: x }));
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
      lbOut.append(el("div", { className: "empty", text: `排行榜不可得：${String(e)}` }));
    }
    lbBtn.textContent = "刷新排行榜（GET /leaderboard）";
  });

  repBtn.addEventListener("click", async () => {
    if (!needSid()) return;
    repBtn.textContent = "…";
    try {
      const r = await api.report(curSid());
      repOut.textContent = "";
      const head = el("div", { className: "cards" });
      head.append(card("状态", statusBadge(r.status), `${r.season_id} · 定版 ${r.count} 人`, true));
      if (r.settled_at) head.append(card("settled_at", r.settled_at));
      repOut.append(head);
      const tierCards = el("div", { className: "cards", style: "margin-top:10px" });
      const tk = Object.keys(r.tiers);
      const tierTotal = Object.values(r.tiers).reduce((a, b) => a + b, 0);   // B158（D179 ④）：占比纯展示派生（tiers 计数/总数——四舍五入整数）
      if (tk.length === 0) {
        tierCards.append(el("div", { className: "hint", text: "段位分布：—（B155 前定版行 NULL 如实缺键——D176 ⛔ 补评）" }));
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
      for (const x of ["rank", "奖牌", "player_id", "显示名", "equity", "return", "段位"]) th.append(el("th", { text: x }));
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
      repOut.append(el("div", { className: "hint", style: "margin-top:8px", text: "口径注记：return = equity/初始资金 100 万 − 1（Decimal 字符串原样，D20/D176 ⛔ 前端重算）；段位结算时定版（阈值后改 ⛔ 改历史段位）；段位分布占比 = tiers 计数/定版人数（展示层派生四舍五入）" }));
    } catch (e) {
      repOut.textContent = "";
      const msg = e instanceof Error ? e.message : String(e);
      repOut.append(el("div", { className: "empty", text: `成绩单不可得：${msg}${msg.includes("成绩单闸门") ? "——赛季未定版（单结算 ⛔ 定版——批量结算收口后可读，D176）" : ""}` }));
    }
    repBtn.textContent = "刷新成绩单（GET /report）";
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
  host.append(panelShell("数据健康", "GET /data/health（B166/G083）——免费源必然过期/挂掉：透明展示比藏起来更诚实（D10）"));
  const h = await api.dataHealth();
  const cards = el("div", { className: "cards" });
  cards.append(
    card("服务", h.service, `ok = ${h.ok}`, true),
    card("读数时刻", h.generated_at, "I4 服务端权威"),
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
    host.append(el("div", { className: "empty", text: "空库——sources=[]（诚实缺省 ⛔ 虚构行，D10）" }));
  }
  host.append(el("div", { className: "hint", style: "margin-top:12px", text: "诚实缺省（D10）：配额余量/故障转移日志 = ⛔ 数据未持久化（管线层概念无查询面）——本页 ⛔ 假数据。状态灯 = max_ts 距读数时刻日历日数（≤7 新鲜/≤30 滞后/>30 过期——展示派生规则 ⛛ 服务端口径）；freshness 分布 = bars.freshness 列现读（I5——FRESH/DELAYED/STALE）。" }));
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
    <div class="card"><div class="card-k">盘 1 · 真实盘 LIVE</div><div class="card-x">真实 A 股/美股历史行情（DuckDB 全量 bars——数量以库为准，⛔ 前端硬编码漂移）</div></div>
    <div class="card"><div class="card-k">盘 2 · 合成盘 SYNTH</div><div class="card-x">生成器造出的「未来平行市场」（bootstrap + GARCH）</div></div>
    <div class="card"><div class="card-k">盘 3 · 盲盘 BLIND</div><div class="card-x">真实历史换马甲（rand_id 混淆）——对照组</div></div>
    <div class="card"><div class="card-k">计分模型</div><div class="card-x">NAV = 现金 + min(负债, 现金)（D97 语义）</div></div>
  </div>
  <h3 style="font-size:15px;margin-top:8px">三种模式 × 三种主题</h3>
  <p class="hint" style="font-size:13px;line-height:1.8">
  • <b>file（本页缺省）</b>：直接看快照拷贝（snapshot.json）——行情与教学只读；交互端点灰显 + 原因（⛔ 假交互）。<br>
  • <b>api</b>：<code>?src=api&amp;port=NNNN</code> 连本地 server.py（env 起服），解锁交易/结算全交互——secret 仅本会话内存态（D55/D100）。<br>
  • <b>season</b>：<code>?season=SYYYYQN</code> 切换赛季盲窗。<br>
  • 右上角「终端/理财/复古」= 视觉主题偏好（存 localStorage，⛔ 业务数据进），图表配色即时联动。</p>
  <h3 style="font-size:15px">新手上手三步（api 模式——先玩后注册）</h3>
  <ol class="hint" style="font-size:13px;line-height:2">
    <li><b>先玩</b>：直接到「交易台」用公共演示账户买一单（信号日默认昨日 ⇒ 次日 open 成交，G019 前视防线）——零配置零注册。</li>
    <li><b>保留战绩</b>：到「账号」tab 注册/登录（玩家操作免 secret）；管理面（开赛/结算/归档）才需在「交易台」顶部输入服务端 secret（与后端一致——仅存本会话内存）。</li>
    <li><b>看落差</b>：在「盲盘揭示」观察全池聚均线，结算/排名在「赛季结算」——申报值与官方重算对拍会告诉你<b>手抖在哪</b>。</li>
  </ol>
  <h3 style="font-size:15px">设计出处</h3>
  <p class="hint" style="font-size:12px">玩法（docs/02）· 撮合与成本（docs/06）· 防过拟合（docs/07）· 治理（work/00）；不变量 I1–I6 在 work/01。</p>
  `;
}

// ---------------- P12 账号（D186/B175 登录体系序一——question 三拍板①②③兑现） ----------------
// 形态：一账号多档案（拍板①）+ 登录后玩家操作免 secret（拍板②——token 走
// X-Auth-Token，服务端 _auth_write 归属判定）+ 旧本地档案保留不迁移（拍板③
// ⛔ 认领）；管理面（开赛/结算/归档/bots）仍需 secret（secret 体系并行 ⛔ 替代）。
// token/当前玩家 = sessionStorage 本会话态（secret/玩家先例——刷新丢回登录面）。
const USERNAME_RE_FRONTEND = /^[A-Za-z0-9_-]{3,32}$/;   // 服务端 USERNAME_RE 同源现读

export async function renderAuth(host: HTMLElement): Promise<void> {
  host.textContent = "";   // renderActive 先塞骨架屏——渲染函数自清场（B174 频闪教训）
  host.append(panelShell("账号",
    "注册/登录（D186 登录体系序一）：一账号多档案 + 登录后玩家操作免 secret（交易/推进/入季/借贷走 token）+ 旧本地档案保留不迁移；管理面（开赛/结算/归档/机器人）仍需 secret"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "file 模式 ⛔ 账号面" }),
      el("p", { className: "hint", text: "auth 端点为 api 模式面——以 ?src=api&port=NNNN 打开（D100 ⛔ 假交互）。" }));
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
  const regCard = el("div", { className: "card", attrs: { style: "margin-top:4px" } });
  regCard.append(el("div", { className: "card-k", text: "注册账号（POST /auth/register）" }),
    el("p", { className: "hint", text: "用户名 3-32 位字母数字_-；密码 6-128 位（PBKDF2 落库 ⛔ 明文）。注册成功自动登录。" }));
  const regU = el("input", { attrs: { placeholder: "用户名（3-32 位字母数字_-）", style: "max-width:220px" } }) as HTMLInputElement;
  const regP = el("input", { attrs: { placeholder: "密码（6-128 位）", type: "password", style: "max-width:180px" } }) as HTMLInputElement;
  const regBtn = el("button", { text: "注册并登录", className: "btn btn-accent" });
  const regRow = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  regRow.append(regU, regP, regBtn);
  regCard.append(regRow);
  // ---- 登录卡 ----
  const loginCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  loginCard.append(el("div", { className: "card-k", text: "登录（POST /auth/login）" }),
    el("p", { className: "hint", text: "token = 本会话态（sessionStorage——刷新丢回登录面；7 天服务端 TTL）。登录后本会话玩家操作免 secret。" }));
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
      toast(`登录成功：${r.username}（有效期至 ${r.expires_at.slice(0, 10)}）`, "ok");
      await renderLoggedIn(box);
    } catch (e) { toast(`登录被拒：${String(e)}`, "err", 4200); }
    loginBtn.textContent = "登录";
    regBtn.textContent = "注册并登录";
  }

  regBtn.addEventListener("click", async () => {
    const u = regU.value.trim(), p = regP.value;
    if (!USERNAME_RE_FRONTEND.test(u)) { toast("用户名 ⛔ 格式（3-32 位字母数字_-）", "err"); return; }
    if (p.length < 6 || p.length > 128) { toast("密码 ⛔ 长度（6-128）", "err"); return; }
    regBtn.textContent = "…";
    try {
      const r = await api.authRegister(u, p);
      toast(`注册完成：${u}（${r.idempotent ? "幂等——已注册" : "新注册"}）`, "ok");
      await doLogin(u, p);
      return;   // doLogin 已复位按钮文案
    } catch (e) { toast(`注册被拒：${String(e)}`, "err", 4200); }
    regBtn.textContent = "注册并登录";
  });
  loginBtn.addEventListener("click", async () => {
    const u = loginU.value.trim(), p = loginP.value;
    if (!u || !p) { toast("用户名/密码 ⛔ 空", "err"); return; }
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
    toast(`登录态已失效：${String(e)}——请重新登录`, "err", 4200);
    renderAuthForms(box);
    return;
  }
  // ---- 身份卡 ----
  const who = el("div", { className: "cards" });
  who.append(card("已登录", me.username, `注册于 ${me.created_at?.slice(0, 10) ?? "—"}`, true),
    card("档案数", String(me.profiles.length), "一账号多档案（拍板①）"),
    card("当前玩家", getPlayerId() || "未设置（缺省 MVP 面）", "本会话态——「以此身份游戏」切换"));
  box.append(who);
  // ---- 档案列表 ----
  const profCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  profCard.append(el("div", { className: "card-k", text: "我的玩家档案（/auth/me）" }));
  if (!me.profiles.length) {
    profCard.append(el("p", { className: "hint", text: "暂无档案——用下方表单创建（token 归属注册，免 secret）。" }));
  }
  for (const p of me.profiles) {
    const row = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap;align-items:center" });
    const useBtn = el("button", { text: "以此身份游戏", className: "btn" });
    const pid = p.player_id;
    useBtn.addEventListener("click", () => {
      setPlayerId(pid);
      toast(`当前玩家：${pid}（${p.display_name}）——交易/推进/借贷本会话免 secret`, "ok");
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
  const newBtn = el("button", { text: "注册档案（token 归属）", className: "btn btn-accent" });
  const newRow = el("div", { className: "row", style: "margin-top:12px;gap:10px;flex-wrap:wrap" });
  newRow.append(newPid, newName, newBtn);
  profCard.append(el("p", { className: "hint", style: "margin-top:12px", text: "新建档案：注册后归本账号（owner 落库）；之后入季/交易/推进/借贷均可凭登录态操作（免 secret）。" }), newRow);
  box.append(profCard);
  // ---- 入季快捷（当前玩家） ----
  const joinRow = el("div", { className: "row", style: "margin-top:12px;gap:10px;flex-wrap:wrap" });
  const joinBtn = el("button", { text: `当前玩家入季（${SEASON}）`, className: "btn" });
  joinRow.append(joinBtn);
  box.append(joinRow);
  // ---- 登出 ----
  const outRow = el("div", { className: "row", style: "margin-top:16px" });
  const logoutBtn = el("button", { text: "登出（POST /auth/logout）", className: "btn" });
  outRow.append(logoutBtn);
  box.append(outRow);

  newBtn.addEventListener("click", async () => {
    const pid = newPid.value.trim(), name = newName.value.trim();
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("player_id ⛔ 格式（1-32 位字母数字_-）", "err"); return; }
    if (!name || name.length > 32) { toast("display_name ⛔ 空/超 32 字", "err"); return; }
    newBtn.textContent = "…";
    try {
      const r = await api.register(pid, name);   // postJSON 自动带 X-Auth-Token（服务端归属绑定）
      setPlayerId(pid);
      toast(`档案注册完成：${r.display_name}——已设为当前玩家${r.idempotent ? "（幂等）" : ""}`, "ok");
      await renderLoggedIn(box);
    } catch (e) { toast(`档案注册被拒：${String(e)}`, "err", 4200); newBtn.textContent = "注册档案（token 归属）"; }
  });
  joinBtn.addEventListener("click", async () => {
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先点档案旁「以此身份游戏」", "err", 4200); return; }
    joinBtn.textContent = "…";
    try {
      const r = await api.join(SEASON, pid);   // token 免 secret（拍板②）
      toast(`入季完成：${pid}（${r.idempotent ? "幂等——已入季" : `初始资金 ${r.cash ?? "1000000"}`}）`, "ok");
    } catch (e) { toast(`入季被拒：${String(e)}`, "err", 4200); }
    joinBtn.textContent = `当前玩家入季（${SEASON}）`;
  });
  logoutBtn.addEventListener("click", async () => {
    logoutBtn.textContent = "…";
    try {
      await api.authLogout();
    } catch { /* 网络失败也照常清本地态——服务端 TTL 兜底 */ }
    setAuthToken("");
    toast("已登出（token 已撤销/清除）", "ok");
    renderAuthForms(box);
  });
}
