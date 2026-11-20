// src/panels-market.ts —— P1 双盘行情 + 盲盘揭示（page-home 二级簇）——B219 拆分批自 panels.ts 迁出。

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
import {
  S, arrowTxt, ensureQuotes, ensureSnapshot, indexSnapshot, topMovers, panelShell, card, numCard,
  countUp, numMemo, fileOnlyBadge, emptyRow, blindEqualWeight, playerBadge, recentTradeDate,
  mtAcctChanged, posPnl, statusBadge, tierLabel, medalLabel, tierBadge, medalWall, seasonLabel,
  symSeries, tsOrder, SEASON_RE_FRONTEND, PLAYER_RE_FRONTEND, USERNAME_RE_FRONTEND,
} from "./panels-core.js";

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
    // B226/卷12 G-07 + 卷 14「换盒内物」：当日逐马甲收盘价（ts → rand_id → close）——
    // 开盒主角从「全池均值统计数」（卷 14 实锤：与悬念无关）换成池内逐马甲动作（涨跌榜）。
    const daySym = new Map<string, Map<string, number>>();
    for (const b of s.blind_bars) {
      let d = daily.get(b.ts);
      if (!d) { d = { hiSum: 0, loSum: 0, last: 0, vol: 0, n: 0 }; daily.set(b.ts, d); }
      d.hiSum += +b.high; d.loSum += +b.low; d.last += +b.close; d.vol += b.volume; d.n += 1;
      let dm = daySym.get(b.ts);
      if (!dm) { dm = new Map<string, number>(); daySym.set(b.ts, dm); }
      dm.set(b.symbol_id, +b.close);
    }
    const dailySorted = [...daily.entries()].sort((a, b) => a[0] < b[0] ? -1 : 1);
    // B210/C27 → B226/卷12 G-07 + 卷 14 升级：盲盘开箱条——新解锁交易日的开箱仪式（🔒 覆盖卡
    // 点击揭幕）；揭示日数 = 快照现读（daily 条目数——⛔ 前端自算日历猜解锁）；已见数 =
    // localStorage mt.reveal.seen.{sid} 本机持久；盒内物 = 当日马甲涨跌榜（卷 14 换物——
    // ⛔ 全池均值统计数独占）；摘要口径与宇宙均线同源派生（⛔ 第二套）。
    const totalDays = dailySorted.length;
    const unboxKey = `mt.reveal.seen.${SEASON}`;
    let seenDays = totalDays;
    try {
      const rawSeen = localStorage.getItem(unboxKey);
      if (rawSeen === null) {
        // 首访播种（B226/卷12 G-07 改）：最新一日留待开箱——首访也有开盒仪式 ⛔ 全量轰炸
        //（B210 原全量静默播种 ⇒ 新玩家 hasBox=false「开盒缺席」——卷 12 实测实锤）。
        seenDays = Math.max(0, totalDays - 1);
        localStorage.setItem(unboxKey, String(seenDays));
      } else {
        seenDays = Number(rawSeen);
        if (!Number.isFinite(seenDays) || seenDays < 0) seenDays = 0;
      }
    } catch { /* 存不上 ⇒ 本次不开箱（⛔ 假仪式） */ }
    // B226/G-07 走查前现读撤支：开盒持仓高亮标记结构性不可达——玩家持仓 = LIVE
    // 真名（/trade 报价 LIVE——D103），盒内 movers.rid = 马甲 rand_id；真名↔马甲映射 =
    // 服务端 secret（I6 ⛔ 序列化——卷 14 翻真名同族结论），揭示期前前端无从对照 ⇒
    // 撤死支（诚实缺席 ⛔ 永不亮的假高亮）。
    if (seenDays < totalDays) {
      const strip = el("div", { className: "unbox-strip" });
      strip.append(el("div", { className: "unbox-title", text: `📩 盲盘有 ${totalDays - seenDays} 个新解锁交易日——点卡开箱` }));
      const cardsRow = el("div", { className: "unbox-cards" });
      for (let i = seenDays; i < totalDays; i++) {
        const d = dailySorted[i][1];
        const prev = i > 0 ? dailySorted[i - 1][1].last / dailySorted[i - 1][1].n : null;
        const card = el("button", { className: "unbox-card", text: `🔒 第 ${i + 1} 日`, attrs: { title: "点击开箱——看当日池内涨跌揭晓" } });
        card.addEventListener("click", () => {
          if (card.classList.contains("open")) return;
          card.classList.add("open");
          card.textContent = "";
          const closeAvg = d.last / d.n;
          const pctV = prev !== null && prev > 0 ? ((closeAvg - prev) / prev) * 100 : null;
          card.append(el("b", { text: `第 ${i + 1} 日` }));
          // 盒内物（卷 14「换盒内物」）：当日马甲涨跌榜——榜首/榜尾各 3（rand_id 是悬念主角，
          // ⛔ 全池均值统计数独占）——玩家与悬念的正面接触点。
          const movers: Array<{ rid: string; pct: number }> = [];
          const curC = daySym.get(dailySorted[i][0]);
          const prevC = i > 0 ? daySym.get(dailySorted[i - 1][0]) : undefined;
          if (curC && prevC) {
            for (const [rid, close] of curC) {
              const pc = prevC.get(rid);
              if (pc === undefined || !(pc > 0)) continue;
              movers.push({ rid, pct: (close - pc) / pc * 100 });
            }
            movers.sort((a, b) => b.pct - a.pct);
          }
          if (movers.length) {
            const shown = new Set<string>();
            for (const mv of [...movers.slice(0, 3), ...movers.slice(-3).reverse()]) {
              if (shown.has(mv.rid)) continue;
              shown.add(mv.rid);
              const row = el("div", { className: `mono unbox-d${mv.pct >= 0 ? " up" : " down"}` });
              row.append(el("span", { text: `🎭 ${mv.rid} ${arrowTxt(mv.pct, fmt.pct(mv.pct))}` }));
              card.append(row);
            }
          } else {
            card.append(el("div", { className: "unbox-d", text: "首日无前收——涨跌榜从第 2 日起" }));
          }
          card.append(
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
    for (const t of ["序号", "揭示日", "状态"]) thr.append(el("th", { text: t }));
    th.append(thr);
    const tbody = el("tbody");
    const src = rv ?? s.reveal_schedule;
    for (const [idx, day] of src.slice(0, 25)) {
      const tr = el("tr");
      const dayN = Number(day);
      const unlocked = Number.isFinite(dayN) && dayN <= totalDays;   // 已进入盲盘窗 = 已解锁（C27：状态列补齐——原运维表无状态）
      tr.append(el("td", { className: "mono", text: idx }),
        el("td", { className: "mono", text: String(day) }),
        el("td", { text: unlocked ? "已解锁 ✓" : "🔒 待解锁" }));
      tbody.append(tr);
    }
    tb.append(th, tbody);
    tblWrap.append(tb);
    let mismatch = false;   // 真对拍（B111 原语义保留）：不一致才上屏 ⚠——一致 ✓ 是 QA 噪声，撤出玩家屏（B204 纪律）
    if (rv) {
      const rs = s.reveal_schedule;
      mismatch = !(rv.length === rs.length && rv.every((p, i) => p[0] === rs[i]?.[0] && p[1] === rs[i]?.[1]));
    }
    { const ph = el("div", { className: "panel-head" });
      ph.append(el("h2", { text: `揭示调度（前 ${Math.min(25, src.length)} 个交易日）` }));
      if (mismatch) ph.append(el("div", { className: "hint", text: "⚠ 揭示调度与快照记录不一致——以服务端为准" }));
      host.append(ph); }
    host.append(tblWrap);   // B226 走查咬点：调度表孤儿——tblWrap 建而未挂（B111 起整表 ⛔ 上屏；状态列升级随动修复）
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

