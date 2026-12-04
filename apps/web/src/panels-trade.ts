// src/panels-trade.ts —— P2 交易台（核心循环一屏）+ 对照卡 twin 机器（B212/D219 刷新通道）——B219 拆分批自 panels.ts 迁出。

import { api, SRC, getPlayerId } from "./api.js";
import { errText, rejectCopy } from "./copy.js";
import { focusTeachLevel } from "./panels-teach.js";
import { renderKline, type CandleDatum } from "./chart.js";
import { sfx } from "./audio.js";
import { checkAchievements } from "./awards.js";
import { el, fmt, toast, mountChart, MARGIN_CALL_RATIO_FRONTEND, INITIAL_CASH_FRONTEND } from "./ui.js";
import type { TradeResult, LiveQuote, ShortPositionView } from "./types.js";
import { S, arrowTxt, ensureQuotes, ensureSnapshot, panelShell, card, numCard, emptyRow, blindEqualWeight, gameDaysElapsed, liveDayAxis, playerBadge, recentTradeDate, mtAcctChanged, posPnl } from "./panels-core.js";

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
    S.acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) { toast(`账户读取失败：${errText(e)}`, "err"); return; }
  // B183（D191 序三）：缺省信号日 = LIVE 库内最大交易日 − 1 天（dataHealth 现读——
  // 公开面 ⛔ secret）；不可达 ⇒ recentTradeDate() 日历昨日兜底（原缺省全量降级路径）。
  // B275/走查 UX 伤收口：游戏进度游标（account.last_action_date——服务端 additive）
  // 已起 ⇒ 缺省信号日 = 游标当日（次日成交恰 = 跳日闸放行的最远日）——游标与
  // LIVE max 脱节时〔世界只推进到 01-07 而表单仍填 LIVE max − 1 = 01-15〕首单
  // 必 400 跳日拒，游客首笔买入即断链（b275 走查实锤）。游标 ''（首动作前）⇒
  // 维持 LIVE max − 1 原逻辑（首笔全史任选——B257 拍板语义零漂移）。
  const progress = S.acct.last_action_date ?? "";
  let sigDefault = progress || recentTradeDate().toISOString().slice(0, 10);
  if (!progress) {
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
  } else if (!/^\d{4}-\d{2}-\d{2}$/.test(S.acct.next_trade_day ?? "")) {
    // B289/游戏性（真实数据走查实锤）：游标已到行情前沿（next_trade_day 缺/None）
    // ⇒ 原缺省「信号日 = 游标当日」的次日无 bar，游客首单必 400「次日无行情」
    // （游戏承诺「买第一单」首步断链）。回退 = 游标前一个有 bar 交易日——成交日
    // = 游标当日（B230 同日续单语义放行，⛔ 历史重放）；日轴不可得 ⇒ 维持原缺省。
    try {
      const axis = await liveDayAxis();
      const prev = axis ? axis.filter((d) => d < progress).pop() : undefined;
      if (prev) sigDefault = prev;
    } catch { /* 日轴不可得——维持游标同日缺省（服务端权威裁决） */ }
  }

  // B190/D195（游戏外壳批二·交易台标的点选）：LIVE 可交易标的最新行情——
  // 「股票代码还要自己找，来回切换麻烦」痛点收口（点选 ⛔ 手填黑箱）。
  // 不可得 ⇒ 如实降级（列表空 + 原因显式——手填仍可，服务端 D103 权威校验兜底）。
  const qc = await ensureQuotes();   // B205：并入模块级共享缓存（posPnl 与本页点选器同源）
  const quotes: LiveQuote[] = [...qc.map.values()];   // 服务端字典序保持（picker 榜首序不变）
  const quotesErr = qc.err;

  // B201/C1：对照一眼卡——产品灵魂上屏（落差归因第一步）：你的盈亏 | 盲盘等权同期 | 差值。
  // 我方数字同步（S.acct 现读）；盲盘等权异步（snapshot 大载荷不挡面板——到了再填）；
  // 不可得 ⇒ 如实降级（⛔ 假数据）；全部前端展示派生（⛔ 语义计算口径——标注在卡头）。
  const twin = el("div", { className: "card twin-card" });
  twin.append(el("div", { className: "card-k", text: "对照一眼——你的成绩 vs 盲盘市场平均（展示派生）" }));
  const twinBody = el("div", { className: "twin-body" });
  const twinMy = el("div", { className: "twin-block" });
  const twinBlind = el("div", { className: "twin-block" });
  const twinGap = el("div", { className: "twin-block twin-gap" });
  twin.append(twinBody);
  host.append(twin);
  S.twinRefs = { my: twinMy, gap: twinGap, blind: twinBlind };   // B212/D219 刷新通道挂点；B285/GP-04：blind 挂点——账户随动重填（游戏日推进 ⇒ 同期前缀伸长）
  S.twinBlindRet = null;
  twinBlind.append(
    el("div", { className: "twin-k", text: "盲盘等权同期" }),
    el("div", { className: "twin-num mono", text: "计算中…" }),
    el("div", { className: "twin-sub hint", text: "盲盘 = 真实历史换马甲（排名只认它）" }),
  );
  twinBody.append(twinMy, twinBlind, twinGap);
  // D246/NC-04：盈亏口径 = equity（nav − 负债）——借入 ⛔ 「+100%」虚增（leaderboard 同口径）
  const eqNum = parseFloat(S.acct.equity);
  paintTwinMy(Number.isFinite(eqNum) ? (eqNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null, S.acct.equity);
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

  formCard.append(el("div", { className: "card-k", text: "下单（买入/卖出/融券做空/买券还券——市价/限价/止损/止损限价 × 四种有效期）" }));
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
  // B269（P1①）：速览/点选行陈旧标记——停牌或数据滞后标的（如 920305 停牌近 4 月）
  // 涨跌榜高悬却无标记，新玩家按引导点选首单必拒（B267 走查实锤）。口径：标的最新
  // bar 落后全盘最新日 > 10 自然日（LF3-04 同阈值）⇒ 陈旧——行内「止于 MM-DD」badge
  // + 选中提示拒单预警（⛔ 前端拦截下单——服务端 D103 权威校验兜底维持）。
  const maxQuoteTs = quotes.reduce((m, q) => (q.ts > m ? q.ts : m), "");
  function staleQuote(q: LiveQuote): boolean {
    if (!maxQuoteTs || !q.ts) return false;
    const gap = Date.parse(maxQuoteTs + "T00:00:00Z") - Date.parse(q.ts + "T00:00:00Z");
    return Number.isFinite(gap) && gap > 10 * 86400000;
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
      if (staleQuote(q)) row.append(el("span", { className: "stale-badge", text: `止于 ${q.ts}` }));   // B269/P1①：陈旧行 badge（全日期 ⛔ 跨年歧义——12-31 读似近期）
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
      symHint.append(el("span", { className: "hint", text: "LIVE 盘暂无可交易标的（行情生成后出现）——可手填代码，下单以平台校验为准" }));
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
    if (staleQuote(q)) symHint.append(el("span", { className: "hint", text: `⚠ 该标的行情止于 ${q.ts}（停牌或数据滞后）——按此下单可能被拒` }));   // B269/P1①：选中陈旧标的 = 拒单预警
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
      mkList.append(el("div", { className: "hint", text: "LIVE 盘暂无可交易标的（行情生成后出现）——可手填代码下单" }));
      return;
    }
    for (const q of ranked.slice(0, 8)) {
      const row = el("button", { className: "mk-row" }) as HTMLButtonElement;
      row.type = "button";
      const d1 = dayPct(q);
      row.append(el("span", { className: "mono mk-sym", text: q.symbol_id }));
      if (staleQuote(q)) row.append(el("span", { className: "stale-badge", text: `止于 ${q.ts}` }));   // B269/P1①：陈旧行 badge（全日期 ⛔ 跨年歧义——12-31 读似近期）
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
  // B294：入场默认图 = 首只有「最新交易日」行情的标的（⛔ 沿用榜首极值——榜首常是
  // 长期停牌/退市样式的极端跌幅标的，首屏 K 线 -95% 观感差且不可交易）；全部
  // 陈旧（停牌/数据缺口）⇒ 回落榜首（如实展示，标题已标「止于」）。
  const liveMaxTs = quotes.reduce((m, q) => (q.ts > m ? q.ts : m), "");
  const chartPick = mkRanked.find((q) => q.ts === liveMaxTs) ?? mkRanked[0];
  if (chartPick) void loadMkChart(chartPick.symbol_id);   // 仅展示 ⛔ 代选代码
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
  // B289/游戏性：行情前沿诚实提示（缺省信号日已回退上一交易日——成交于游戏日当日；
  // 玩家可见「为什么日期不是今天」）。
  if (progress && !/^\d{4}-\d{2}-\d{2}$/.test(S.acct.next_trade_day ?? "")) {
    fg.append(el("div", { className: "hint",
      attrs: { style: "grid-column:1/-1" },
      text: `你的游戏日 ${progress} 已在行情前沿——信号日默认回退到上一交易日（成交于游戏日当日），可正常下单；继续推进需行情更新或新赛季。` }));
  }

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
  // B237/FE-02（D243）：in-flight 防抖——四动作飞行中全钮 disabled（双击物理
  // 消除——非幂等操作双提交用户面收口；finally 复位 ⛔ 异常卡死）。
  function setBusy(busy: boolean): void {
    buyBtn.disabled = busy;
    sellBtn.disabled = busy;
    shortBtn.disabled = busy;
    coverBtn.disabled = busy;
  }
  // B237/V-03（D243）：显式 order_id = 服务端幂等键（D237 claim-first——并发
  // 双发恰一执行 + 同 oid 重放返首笔回执）。FE 每次新意图生成唯一 oid；失败
  // 重发同单（kind + body 逐键全等——order_id 键除外）复用同 oid——网络丢响应
  // 重试 ⛔ 双扣；换单/改量/成功后再点 = 新意图新 oid（有意连续同单加仓不受扰）。
  let retryStash: { kind: string; body: Record<string, string>; oid: string } | null = null;
  function newOid(): string {
    return "fe-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10);
  }
  function sameTradeBody(a: Record<string, string>, b: Record<string, string>): boolean {
    const ka = Object.keys(a).filter(k => k !== "order_id");
    const kb = Object.keys(b).filter(k => k !== "order_id");
    if (ka.length !== kb.length) return false;
    for (const k of ka) if (a[k] !== b[k]) return false;
    return true;
  }
  // B224/D154：四动作统一入口（buy/sell/short/cover——body 形同构；short/cover 为
  // 做空面接线：融券卖出开空/买券还券平空，服务端 G059–G068 权威校验兜底）。
  async function act(kind: "buy" | "sell" | "short" | "cover"): Promise<void> {
    // B196/D202：空表单预检（游客第一视角走查实锤：空表单回「下单失败：qty 非整数」不可解）；
    // 只拦明显空/非法——服务端校验权威维持
    const pre = currentBody();
    if (!pre["symbol_id"]) { status.textContent = "请先点选或输入股票代码"; return; }
    if (!/^\d+$/.test(pre["qty"]) || parseInt(pre["qty"], 10) <= 0) { status.textContent = "请输入数量（正整数股——例 100）"; return; }
    const st = retryStash;   // B237/V-03：失败同单复用判据（kind + body 全等 ⇒ 同 oid 重发）
    const oid = st !== null && st.kind === kind && sameTradeBody(st.body, pre) ? st.oid : newOid();
    const body = pre;
    body["order_id"] = oid;
    setBusy(true);
    status.textContent = "…";
    try {
      const r = kind === "buy" ? await api.buy(body)
        : kind === "sell" ? await api.sell(body)
        : kind === "short" ? await api.short(body)
        : await api.cover(body);
      retryStash = null;   // B237/V-03：成功 = 意图完成——再点新意图新 oid
      tradeReceipt(receipt, status, r);
      receipt.scrollIntoView({ block: "center" });   // B225/卷12 G-03 + B255/R-06 后半：回执卡滚进视口——center 全卡居中（卷 23 取证：nearest 对含费用分项的高卡只露头半截 ⛔ 复辟）
      const ACT_TXT: Record<string, string> = { buy: "买入", sell: "卖出", short: "融券做空", cover: "买券还券" };
      toast(`${ACT_TXT[kind]}回执已入账户`, "ok");
      if (r.fills.length) {
        window.dispatchEvent(new CustomEvent("mt:first-fill"));   // B177 首单成交 → main 注册引导（先玩后注册）
        sfx("fill");   // B210/C10：成交确认音（🔇 静音闸在 audio.ts 内）
      }
      void checkAchievements();   // B210/C11：首笔交易成就检测（事件驱动现读 diff——G87 名称单源）
      S.acct = await api.account();          // 成交后账户真值回刷（旧版 loadTrade 语义——B087 找回）
      await renderSide();
      mtAcctChanged();   // B212/D219：账户变动 → HUD/twin/数据面板失效随动
    } catch (e) {
      retryStash = { kind, body: pre, oid };   // B237/V-03：失败存意图——同单重点复用同 oid（服务端重放返首笔回执）
      status.textContent = `下单失败：${errText(e)}`;
    } finally {
      setBusy(false);   // B237/FE-02：飞行结束复位（成功/失败两路皆复）
    }
  }
  const buyBtn = el("button", { text: "买入", className: "btn btn-buy" });
  const sellBtn = el("button", { text: "卖出", className: "btn btn-sell" });
  // B224/D154：做空双入口（A 股色惯例同源——开空 = 卖出方向绿、还券 = 买入方向红；
  // 服务端 D154 融券费 checkpoint 计提/保证金占用权威在服务端——前端只做入口 ⛔ 校验拦截）
  const shortBtn = el("button", { text: "融券做空", className: "btn btn-sell", attrs: { title: "融券卖出开空：先借券卖出，跌了赚差价；占用保证金并逐日计融券费" } });
  const coverBtn = el("button", { text: "买券还券", className: "btn btn-buy", attrs: { title: "买券还券平空：买入等量券归还，了结空头" } });
  buyBtn.addEventListener("click", () => void act("buy"));
  sellBtn.addEventListener("click", () => void act("sell"));
  shortBtn.addEventListener("click", () => void act("short"));
  coverBtn.addEventListener("click", () => void act("cover"));
  actions.append(buyBtn, sellBtn, shortBtn, coverBtn);

  // 挂单推进
  // B187（D11）：推进缺省日 = 信号日 + 1 天（UTC 锚——日期纯串面 ⛔ 时区，B183 同款）；
  // 原缺省 = 信号日本日 ⇒ 首次推进目标日早于成交日，空转无任何说明（隐性游戏钟）。
  // B275/走查 UX 伤收口：服务端权威 next_trade_day（account additive——游标后全市场
  // 首个有 bar 交易日，即跳日闸恰好放行的推进日）在场 ⇒ 优先用之；缺键/前沿外
  // （null）⇒ 信号日 + 1 兜底（B187 原逻辑零漂移——旧响应兼容）。
  const advDefault = new Date(sigDefault + "T00:00:00Z");
  advDefault.setUTCDate(advDefault.getUTCDate() + 1);
  let advDefaultStr = advDefault.toISOString().slice(0, 10);
  const advNext = S.acct.next_trade_day;
  if (typeof advNext === "string" && /^\d{4}-\d{2}-\d{2}$/.test(advNext)) {
    advDefaultStr = advNext;
  }
  const advRow = el("div", { className: "row", style: "margin-top:12px;padding-top:12px;border-top:1px solid var(--line-1)" });
  const advDay = el("input", { attrs: { type: "date", value: advDefaultStr, "aria-label": "推进目标日" } }) as HTMLInputElement;
  const advBtn = el("button", { text: "推进挂单", className: "btn" });
  // B289：行情前沿（无下一交易日）⇒ 推进不可用（⛔ 空转同日报成功——诚实禁用）
  if (progress && !/^\d{4}-\d{2}-\d{2}$/.test(S.acct.next_trade_day ?? "")) {
    advBtn.disabled = true;
    advBtn.title = "游戏日已在行情前沿——行情更新后可继续推进";
    advDay.disabled = true;
  }
  advRow.append(el("span", { className: "hint", text: "推进目标日（时间随推进前进——挂单按交易日逐日撮合）：" }), advDay, advBtn);
  formCard.append(advRow);

  async function adv(): Promise<void> {
    advBtn.textContent = "…";
    advBtn.disabled = true;   // B237/FE-02（D243）：in-flight 防抖——推进飞行中钮 disabled（finally 复位 ⛔ 异常卡死）
    try {
      const r = await api.advance(advDay.value);
      tradeReceipt(receipt, status, r);
      receipt.scrollIntoView({ block: "center" });   // B225/卷12 G-03 + B255/R-06：推进成交回执同滚进视口（center 同修法①——高卡全卡可见）
      // B227/G-05：0 成交 0 拒单时裸「成交 0 / 拒单 0」= 玩家误读「刚才没买上」（走查实锤：
      // 市价单在下单时已即时定案，推进只处理挂单）——toast 分叉给语境。
      // B269/P1③：原 toast 断言市价单「已成交」——买入被拒玩家见之 = 假话
      // （B267 走查实锤）；改两态皆真中性句（成交或拒单在下单当时已定）。
      toast(r.fills.length || r.rejects.length
        ? `推进完成：成交 ${r.fills.length} / 拒单 ${r.rejects.length}`
        : "推进完成：无挂单撮合（市价单在下单当时已定——不经过推进）", r.rejects.length ? "info" : "ok");
      if (r.fills.length) sfx("fill");   // B210/C10：推进撮合成交同庆
      // D255/AP-07（B249）：推进时刻保证金监控警告（服务端权威 margin_call——
      // 危险卡被动展示外补主动报警：深亏杠杆玩家在推进回执即时见警 ⛔ 等侧栏）。
      if (r.margin_call) {
        toast(`⚠ 保证金比例 ${r.margin_ratio ?? "?"} 已低于强平线 ${MARGIN_CALL_RATIO_FRONTEND}——settle 将自动强平`, "err");
      }
      void checkAchievements();          // B210/C11：首次盈利成就（advance 检测——服务端权威）
      S.acct = await api.account();
      await renderSide();
      mtAcctChanged();   // B212/D219：推进后净值/持仓/利息可能变——HUD/twin/数据面板随动
    } catch (e) { status.textContent = `推进失败：${errText(e)}`; }
    finally { advBtn.disabled = false; advBtn.textContent = "推进挂单"; }
  }
  advBtn.addEventListener("click", () => void adv());

  // 右侧：账户快照 + 持仓速览（B205/D211① 目检咬出：act/adv/首渲三调用点均
  // posPnl 消费前喂缓存——原只靠 renderTrade 首喂，失败后本表无重试路径恒「—」）。
  async function renderSide(): Promise<void> {
    await ensureQuotes();   // 喂缓存（成功缓存化/失败不入——下次调用重试）
    sideCard.textContent = "";
    if (!S.acct) return;
    const cards = el("div", { className: "cards" });
    cards.append(
      numCard("现金", +S.acct.cash),
      numCard("净值", +S.acct.equity),   // D246/NC-04：equity 口径（= nav − 负债）
    );
    const ratio = S.acct.margin_ratio === null ? null : Number(S.acct.margin_ratio);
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
    // B224/D154：空头保证金占用仪表（服务端现读——⛔ 前端重算；旧响应无键 ⇒ 跳过降级）
    if (S.acct.short_margin_used !== undefined) {
      const smu = Number(S.acct.short_margin_used);
      cards.append(card("空头保证金占用", Number.isFinite(smu) ? fmt.money(smu) : "—", "融券做空占用的保证金"));
    }
    sideCard.append(cards);

    const posWrap = el("div", { className: "tbl-wrap", attrs: { style: "max-height:340px" } });
    const tb = el("table");
    const h = el("tr");
    for (const t of ["股票代码", "持仓", "可卖（T+1 锁定）", "成本", "成本合计", "现价", "市值", "盈亏"]) h.append(el("th", { text: t }));
    const thead = el("thead"); const tbody = el("tbody");
    thead.append(h);
    for (const p of S.acct.positions) {
      const avail = p.avail_qty ?? p.qty;   // B226/G-04：/account additive avail_qty（T+1 真值服务端现读）——?? 兜底旧响应缺键面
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
    if (S.acct.positions.length === 0) tbody.append(emptyRow("当前零持仓"));
    tb.append(thead, tbody);
    posWrap.append(tb);
    const head = el("div", { className: "panel-head", attrs: { id: "trade-positions" } });   // B206/C4①：回执卡「去持仓看」锚
    head.append(el("h2", { text: "持仓与挂单" }));
    sideCard.append(head, posWrap);
    sideCard.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: "可卖数量为当前可卖出部分；当日买入的股票 T+1 锁定，次日可卖。现价/市值/盈亏按最新收盘快照派生（展示派生——净值以服务端为准）；行情不可得时三列显「—」。" }));

    // B224/D154：融券空头台账（AccountStateView.shorts 键 additive——旧响应无键 ⇒ 跳过；
    // 空数组 ⇒ 诚实空态行）。浮盈亏 =（开仓均价 − 现价）× 数量（空头跌了赚钱——方向与
    // 多头相反）；现价 = quotes 共享缓存 join（posPnl 同源单点——行情不可得 ⇒ "—"
    // 诚实缺省 ⛔ 假价）；融券费/计费日 = 服务端逐日 checkpoint 计提权威现读。
    const shorts: ShortPositionView[] | undefined = S.acct.shorts;
    if (shorts !== undefined) {
      const swWrap = el("div", { className: "tbl-wrap", attrs: { style: "max-height:220px;margin-top:12px" } });
      const stb = el("table");
      const sh = el("tr");
      for (const t of ["代码（空头）", "数量", "开仓均价", "融券费已计", "最近计费日", "现价", "浮盈亏"]) sh.append(el("th", { text: t }));
      const sthead = el("thead"); const stbody = el("tbody");
      sthead.append(sh);
      for (const sv of shorts) {
        const sp = posPnl({ symbol_id: sv.symbol_id, qty: sv.qty, cost_basis: sv.avg_entry_price });   // 共享缓存 join（现价单源——B205/D211① 同源纪律）
        const entry = Number(sv.avg_entry_price);
        const pnl = sp !== null && Number.isFinite(entry) ? (entry - sp.price) * sv.qty : null;
        const tr = el("tr");
        tr.append(
          el("td", { className: "mono", text: sv.symbol_id }),
          el("td", { className: "mono", text: fmt.int(sv.qty) }),
          el("td", { className: "mono", text: fmt.money(sv.avg_entry_price) }),
          el("td", { className: "mono", text: fmt.money(sv.fee_paid) }),
          el("td", { className: "mono", text: sv.fee_last_date ?? "—" }),
          el("td", { className: "mono", text: sp === null ? "—" : fmt.money(sp.price) }),
          el("td", { className: `mono${pnl === null ? "" : pnl >= 0 ? " up" : " down"}`, text: pnl === null ? "—" : (pnl >= 0 ? "+" : "") + fmt.money(pnl) }));
        stbody.append(tr);
      }
      if (shorts.length === 0) stbody.append(emptyRow("当前无融券空头（「融券做空」成交后在此列示）"));
      stb.append(sthead, stbody);
      swWrap.append(stb);
      // B251/T-02（D158·卷 21 §二）：空头维保比例仪表（融券面板头部——台账之上；
      // 服务端 maintenance_ratio 权威 ⛔ 前端重算；显示 = 回包字符串逐字 ⛔
      // toFixed 二番舍入〔卷 21 验收 3〕；null ⇒ 整行隐藏〔未动用的杠杆不上屏
      // 占视线〕）。三档沿用 HUD 既有色 ⛔ 新造第三套：≥1.50 绿「充足」（1.50
      // 阈值 = 卷 20 关 17「150% 预警习惯」——教什么显什么两卷互指）；1.30~1.50
      // 黄「贴线」；<1.30 红档（trade ⛔ 强平检查 ⇒ advance 前瞬态可见——引擎
      // 将全平回补如实预告；强平后空头 0 ⇒ null 整行消失 + 回执卡交代）。
      const mr = S.acct.maintenance_ratio;
      if (mr != null) {
        const v = Number(mr);
        const tag = v >= 1.5 ? "充足"
          : v < 1.3 ? "已破线——下次推进引擎将全平回补"
          : "贴线——空头每涨 1%，这个数都在变小";
        const col = v >= 1.5 ? "var(--ok)" : v < 1.3 ? "var(--danger)" : "var(--warn)";
        const gauge = el("div", { attrs: { style: `margin-top:12px;padding:8px 10px;border:1px solid ${col};border-radius:8px;` } });
        gauge.append(
          el("div", { className: "mono", attrs: { style: `color:${col};font-weight:600` }, text: `维保 ${mr} · ${tag}` }),
          el("div", { className: "hint", text: "空头维保比例 =（现金 + 多头市值）÷ 空头市值（130% 维保线——跌破引擎全平回补；数据服务端权威）" }),
        );
        sideCard.append(gauge);
      }
      const shHead = el("div", { className: "panel-head" });
      shHead.append(el("h2", { text: `融券空头（${shorts.length}）` }));
      sideCard.append(shHead, swWrap);
      sideCard.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: "空头浮盈亏 =（开仓均价 − 现价）× 数量（展示派生——净值以平台为准）；现价不可得时显「—」。融券费逐日计提，保证金占用见上方仪表。" }));
    }

    const pendWrap = el("div", { className: "tbl-wrap", style: "margin-top:12px" });
    const ptb = el("table");
    const ptRow = el("tr");
    for (const t of ["id", "标的", "方向", "类型", "量", "TIF", "限价", "止损"]) ptRow.append(el("th", { text: t }));
    const pthead = el("thead"); pthead.append(ptRow);
    const ptbody = el("tbody");
    for (const o of S.acct.pending_orders) {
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
    if (S.acct.pending_orders.length === 0) ptbody.append(emptyRow("零挂单（GTC 挂单在此列，用上方「推进」逐日撮合）"));
    ptb.append(pthead, ptbody);
    pendWrap.append(ptb);
    const ph = el("div", { className: "panel-head" });
    ph.append(el("h2", { text: `挂单（${S.acct.pending_orders.length}）` }));
    sideCard.append(ph, pendWrap);
  }
  await renderSide();
}


// B220/C17：费用全分项九层键（FillView 费用键子集——标签映射见 tradeReceipt FEE_LAYERS）。
type FillLayerKey = "commission" | "stamp_tax" | "transfer_fee" | "handling_fee"
  | "regulatory_fee" | "sec_fee" | "finra_taf" | "spread_cost" | "impact_cost";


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
  receipt.className = `fill-receipt${r.action === "buy" || r.action === "cover" ? " fill-receipt-buy" : r.action === "sell" || r.action === "short" ? " fill-receipt-sell" : ""}`;
  // B224/D154：四动作方向文案（cover = 买入方向色、short = 卖出方向色——A 股惯例同源）
  const dir = r.action === "buy" ? "买入" : r.action === "sell" ? "卖出"
    : r.action === "short" ? "融券做空" : r.action === "cover" ? "买券还券" : "推进撮合";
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
    // B220/C17（费用全分项）：九键全在场 ⇒ 逐层全分项（零层如实省略——Σ 非零层
    // = costs_total 权威合计恒等）；旧响应三键（B206）⇒ 三层降级；再缺 ⇒
    // costs_total 单行如实降级 ⛔ 假分项。价差/冲击为估计口径（D22 estimated_costs
    // 标记）⇒ 行尾标注——教学关 5「半价差吃掉佣金」真实对位。
    const FEE_LAYERS: Array<[string, FillLayerKey]> = [
      ["佣金", "commission"], ["印花税", "stamp_tax"], ["过户费", "transfer_fee"],
      ["经手费", "handling_fee"], ["证管费", "regulatory_fee"], ["SEC 费", "sec_fee"],
      ["交易活动费", "finra_taf"], ["价差成本", "spread_cost"], ["冲击成本", "impact_cost"],
    ];
    const full = r.fills.every((f) => FEE_LAYERS.every(([, k]) => f[k] !== undefined));
    const hasBreak = r.fills.every((f) => f.commission !== undefined && f.stamp_tax !== undefined && f.transfer_fee !== undefined);
    const total = r.fills.reduce((s, f) => s + Number(f.costs_total), 0);
    if (full) {
      const parts: string[] = [];
      for (const [label, k] of FEE_LAYERS) {
        const v = r.fills.reduce((s, f) => s + Number(f[k]), 0);
        if (v > 0) parts.push(`${label} ${fmt.money(v.toFixed(2))}`);
      }
      const est = r.fills.some((f) => f.estimated_costs === true);
      body.append(el("div", { className: "fill-fees mono", text: `费用分项：${parts.join(" · ")}（合计 ${fmt.money(total.toFixed(2))}${est ? "；价差/冲击为估计口径" : ""}）` }));
    } else {
      body.append(hasBreak
        ? el("div", { className: "fill-fees mono", text: `费用分项：佣金 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.commission), 0).toFixed(2))} · 印花税 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.stamp_tax), 0).toFixed(2))} · 过户费 ${fmt.money(r.fills.reduce((s, f) => s + Number(f.transfer_fee), 0).toFixed(2))}（合计 ${fmt.money(total.toFixed(2))}）` })
        : el("div", { className: "fill-fees mono", text: `费用合计：${fmt.money(total.toFixed(2))}` }));
    }
  }
  // B250/T-03（loomy-found 卷 19/26）：拒因翻译表消费——裸枚举 ⛔ 上屏，
  // 每条拒单按码查表出「发生了什么 / 为什么 / 下一步」（+可跳的关联课）；
  // 查不到的码保持现状透传（⛔ 白屏兜底——服务端新枚举而表未随动时玩家仍见原始码）。
  if (r.rejects.length) {
    for (const x of r.rejects) {
      const c = rejectCopy(x.reason);
      const qty = fmt.int(x.attempted_qty);
      if (c) {
        body.append(el("div", { className: "fill-reject mono", text: `拒单：${c.title}（×${qty}）` }));
        body.append(el("div", { className: "hint", text: `为什么：${c.why}` }));
        body.append(el("div", { className: "hint", text: `下一步：${c.next}` }));
        if (c.lesson) {
          const lb = el("button", { text: `去上课 → ${c.lesson.label}`, className: "fill-goto" });
          lb.addEventListener("click", () => focusTeachLevel(c.lesson!.level));
          body.append(lb);
        }
      } else {
        body.append(el("div", { className: "fill-reject mono", text: `拒单：${x.reason} ×${qty}` }));
      }
    }
  }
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
  // B251/T-02（D158·卷 21 §三）：空头强平回执（liquidations 服务端权威——
  // ⛔ 无声改台账：被平了要说清〔卷 13 T1 拒单不解释 ⛔ 二次事故〕）。成品
  // 文案：标题 + 保命闸人话 + 逐笔强平明细；「去上课 → 关 17」lesson 跳转
  // B252/T-01 兑现（关 17「130%：倒着做的安全绳」落地——B251 时点关未建，
  // G152⑤ 纪律延后同批回收）。
  if (r.liquidations?.length) {
    body.append(el("div", { className: "fill-reject mono", text: "⚠ 触发了 130% 维保线，引擎已替你全部回补" }));
    for (const lq of r.liquidations) {
      body.append(el("div", { className: "hint", text: `强平明细：${lq.symbol_id} ×${fmt.int(lq.qty)} @ ${fmt.money(lq.price)}（费用 ${fmt.money(lq.costs_total)}）` }));
    }
    body.append(el("div", { className: "hint", text: "强平不是市场不让你卖，是券商的保命闸先落了闸（不商量、不部分恢复）。" }));
    const lqLesson = el("button", { text: "去上课 → 关 17「130%：倒着做的安全绳」", className: "fill-goto" });
    lqLesson.addEventListener("click", () => focusTeachLevel(17));
    body.append(lqLesson);
    toast("⚠ 空头触发 130% 维保线——已全部强平回补（详见回执）", "err");
  }
  // B227/G-05：推进回执语境行——市价单在下单当时已即时定案（回执即时），推进只处理挂单；
  // 0 成交 0 拒单若无此句，玩家把「无事可撮合」误读成「刚才没买上」（卷 12 走查实锤）。
  // B269/P1③：原回执语境行断言「你的市价单」已成交——买入被拒玩家推进后见之
  // = 假话（B267 P1③ 走查实锤）；改两态皆真中性句。
  if (!r.fills.length && !r.rejects.length && dir === "推进撮合") {
    body.append(el("div", { className: "hint", text: "市价单在下单当时已即时定案（成交或拒单）——推进只处理挂单（GTC/限价/止损）" }));
  }
  // B187（D11）：无事发生显式化——原空转回执只有现金/净值两数，玩家无从分辨
  // 「操作成功但无事件」与「操作未生效」。
  if (!r.fills.length && !r.rejects.length && !r.pending.length && !r.events?.length && !r.bots?.length && !r.liquidations?.length) body.append(el("div", { className: "hint", text: "本回合无事发生：无挂单撮合、无拒单" }));
  const foot = el("div", { className: "fill-receipt-foot" });
  foot.append(el("span", { className: "mono", text: `现金 ${fmt.money(r.cash)} → 净值 ${fmt.money(r.equity)}` }))   // D246/NC-04：回执净值 = equity 口径;
  const goto = el("button", { text: "去持仓看 ↓", className: "fill-goto" });
  goto.addEventListener("click", () => {
    document.getElementById("trade-positions")?.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  foot.append(goto);
  receipt.append(foot);
}


// B212/D219：账户变动随动——对照卡我方盈亏重算（盲盘块 B285/GP-04 起改随动重填：
// 游戏日推进 ⇒ 同期前缀伸长——「盲盘静态」注记废止；快照/日轴均会话缓存，重填零重拉）
export async function refreshTwin(): Promise<void> {
  if (!S.twinRefs) return;
  try {
    S.acct = await api.account();
    const eqNum = parseFloat(S.acct.equity);   // D246/NC-04：盈亏口径 = equity
    paintTwinMy(Number.isFinite(eqNum) ? (eqNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null, S.acct.equity);
    void fillTwinBlind(S.twinRefs.blind);   // B285/GP-04：同期前缀随游戏日伸长（推进/交易后重填）
  } catch { /* 现读失败——保旧值（下次账户事件再试） */ }
}


// B212/D219：我方盈亏块重绘（renderTrade 首绘 + mt:acct-changed 随动共用单点）
function paintTwinMy(myRet: number | null, equity: string): void {
  S.twinLastMyRet = myRet;
  if (!S.twinRefs) return;
  S.twinRefs.my.textContent = "";
  S.twinRefs.my.append(
    el("div", { className: `twin-k${myRet === null ? "" : myRet >= 0 ? " up" : " down"}`, text: "你的盈亏（较入季初始 100 万）" }),
    el("div", { className: `twin-num mono${myRet === null ? "" : myRet >= 0 ? " up" : " down"}`, text: myRet === null ? "—" : arrowTxt(myRet, fmt.pct(myRet)) }),
    el("div", { className: "twin-sub hint", text: `净值 ${fmt.money(equity)}` }),
  );
  paintTwinGap();
}


function paintTwinGap(): void {
  if (!S.twinRefs) return;
  const myRet = S.twinLastMyRet;
  const gapRet = myRet === null || S.twinBlindRet === null ? null : myRet - S.twinBlindRet;
  S.twinRefs.gap.textContent = "";
  S.twinRefs.gap.append(
    el("div", { className: "twin-k", text: "差值" }),
    el("div", { className: `twin-num mono${gapRet === null ? "" : gapRet >= 0 ? " up" : " down"}`,
      text: gapRet === null ? "—" : `${gapRet >= 0 ? "+" : ""}${gapRet.toFixed(2)}pp` }),
    el("div", { className: "twin-sub hint", text: gapRet === null ? "等你的盈亏与盲盘等权都就绪" : gapRet >= 0 ? "正 = 你跑赢市场平均" : "负 = 你跑输市场平均" }),
  );
}


async function fillTwinBlind(block: HTMLElement): Promise<void> {
  try {
    // B268/P0b：改走 ensureSnapshot 索引路径单源——⛔ 直赋 S.snap 绕过 indexSnapshot
    // （B267 走查实锤：入季后本直赋先落位 ⇒ ensureSnapshot 永跳索引 ⇒ 盲盘行情
    // 「24,327 bars / 0 只 × 0 日」空载，⟳ 刷新才恢复）。
    const snap = await ensureSnapshot();
    // B285/GP-04：同期截断——k = 已过游戏日（**扫描窗内** LIVE 日轴 ≤ 游标
    // last_action_date 计数——窗 = 日轴末盲盘窗长 totalDays 日，b285 冒烟实锤整轴
    // 计数含窗外史日 ⇒ 假全窗；日轴不可得 ⇒ k=null 全窗降级 + 诚实标注 ⛔ 假同期）。
    // 修前全窗对中途 NAV——「同期」标签失真（08 卷 GP-04——与总览差值卡同源同修）。
    const liveDays = await liveDayAxis();
    const cursor = S.acct?.last_action_date ?? "";
    const full = blindEqualWeight(snap.blind_bars);   // 全窗——totalDays（窗长）单源：k 的窗切位
    const k = liveDays ? gameDaysElapsed(cursor, liveDays, full.totalDays) : null;
    const { ret, nSyms, days, totalDays } = k === null ? full : blindEqualWeight(snap.blind_bars, k);
    block.textContent = "";
    if (!totalDays) throw new Error("空盲盘池");   // 先于 k=0 分支——空盘 ⛔ 误报「尚未开局」
    if (k === 0) {
      // 窗内已过日 = 0（⛔ 假 0% 对照）——二分：游标 '' = 尚未开局；
      // 游标在窗起前（B257 首笔全史任选）= 已开局但未进对照窗。
      S.twinBlindRet = null;
      block.append(
        el("div", { className: "twin-k", text: "盲盘等权同期" }),
        el("div", { className: "twin-num mono hint", text: "—" }),
        el("div", { className: "twin-sub hint", text: cursor ? "首笔在对照窗前——推进至窗起后开始同期对照" : "尚未开局——首笔交易/推进后开始同期对照" }),
      );
      paintTwinGap();
      return;
    }
    if (ret === null) throw new Error("空盲盘池");
    S.twinBlindRet = ret;   // B212/D219：等权落位——差值块由 paintTwinGap 统一绘
    const sub = k !== null && days < totalDays
      ? `${nSyms} 标的 × 前 ${days} 个对照日（同期——随你的游戏日推进）`
      : k === null
        ? `${nSyms} 标的 × ${days} 个对照日（LIVE 日轴不可得——全窗对照）`
        : `${nSyms} 标的 × ${days} 个对照日`;
    block.append(
      el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: `twin-num mono${ret >= 0 ? " up" : " down"}`, text: arrowTxt(ret, fmt.pct(ret)) }),
      el("div", { className: "twin-sub hint", text: sub }),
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

