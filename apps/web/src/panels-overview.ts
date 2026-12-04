// src/panels-overview.ts —— P0 赛季总览（B213/D220 三区）+ 三盘对照曲线（B215/D222）——B219 拆分批自 panels.ts 迁出。

import { api, SRC, SEASON, getPlayerId, getSecret, isGuestPlayer } from "./api.js";
import { errText } from "./copy.js";   // B225/卷12 G-02：三盘曲线失败分因文案（busy ≠ 空数据 ≠ 缺面）
import { renderMultiLine, type LinePoint } from "./chart.js";
import { sfx } from "./audio.js";      // B287/游戏性：推进日成交音效（既有 C10 语汇复用）
import { checkAchievements } from "./awards.js";   // B287：推进后成就现读（权威判定）
import { el, fmt, mountChart, INITIAL_CASH_FRONTEND, MARGIN_CALL_RATIO_FRONTEND, toast, confirmModal } from "./ui.js";
import type { AccountStateView, PlayerProfileView, TutorialQuestStatus, DataIndexView, LeaderboardView } from "./types.js";
// B254/T-06（卷 24 R-01）：赛季卡跟随 ?season=——共用状态源单源（卷 25 雷④）
import { arrowTxt, ensureSnapshot, panelShell, fileOnlyBadge, blindEqualWeight, gameDaysElapsed, liveDayAxis, statusBadge, tierBadge, medalLabel, medalWall, seasonQuarterEnd, syncSeasonStatus, SEASON_STATUS, SEASON_SETTLED, SEASON_SETTLED_LABEL, SEASON_OPENED_AT, switchSeason, mtAcctChanged } from "./panels-core.js";

// ============================================================
// P0 赛季总览（B213/D220——卷 09 §2 三区：英雄区/落差区/行动区——游戏性主屏）
// 每次进页全量现读（新鲜度 = B212 mt:acct-changed 失效 + 页重进渲染）；各源独立容错
// ——⛔ 一源炸全屏炸（诚实缺省逐块标注）；落差区复用 twin 展示派生口径 ⛔ 语义计算。
// ============================================================
// B284/竞态修复：总览渲染令牌——入季/交易后 acct 事件触发重渲与玩家手点页签
// 交错时两路 async renderOverview 并发（await 链各走各的）⇒ 双英雄卡/双曲线
// 实锤（b284 冒烟 run1）。守卫：每渲染取序号；await 链毕后序号已旧 ⇒ 旧渲染
// 弃置（新渲染已 textContent="" 清场负责重建——旧路零 append）。
let ovRenderSeq = 0;

export async function renderOverview(host: HTMLElement): Promise<void> {
  const mySeq = ++ovRenderSeq;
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
  // B282 实收：真实数据面串行取数链（状态/档案/任务/账户/快照）在服务端重载
  // （推进/回测挤占锁）时可数秒不返——正文未就绪前给载入提示（诚实反馈 ⛃ 空白屏）。
  const loading = el("div", { className: "hint", attrs: { style: "margin-top:14px" }, text: "赛季数据载入中——真实数据面首访/服务端重载时较慢，稍候…" });
  host.append(loading);
  // B254/T-06（卷 24 R-01）：赛季卡跟随 ?season=——hero 消费 SEASON + 共用状态源
  // （panels-core syncSeasonStatus——只读横幅/持仓/终榜同源，卷 25 雷④）；
  // ⛔ seasonDefault 第二套现读（R-01：?season=S2026Q1 时总览卡仍显缺省季）。
  await syncSeasonStatus();
  const pid = getPlayerId();
  let prof: PlayerProfileView | null = null;
  if (pid) { try { prof = await api.player(pid); } catch { /* 档案不可得——如实 */ } }
  let quest: TutorialQuestStatus | null = null;
  if (pid) { try { quest = await api.tutorialQuest(SEASON, pid); } catch { /* 未入季——任务卡指引 */ } }
  let acctNow: AccountStateView | null = null;
  try { acctNow = await api.account(); } catch { /* 账户不可得——落差块如实 */ }
  // B285/GP-04：同期截断——盲盘等权只取「已过游戏日」前缀（k = **扫描窗内** LIVE 日轴
  // ≤ 游标 last_action_date 的交易日计数——窗 = 日轴末盲盘窗长 totalDays 日，b285 冒烟
  // 实锤整轴计数含窗外史日 ⇒ 假全窗；日轴不可得 ⇒ k=null 全窗降级 + 诚实标注 ⛔ 假同期）。
  // 修前 = 我方 k 日 NAV 收益对盲盘全窗收益（「同期」标签中期失真——08 卷 GP-04）。
  let blind = { ret: null as number | null, nSyms: 0, days: 0, totalDays: 0 };
  let blindK: number | null = null;
  let snapOk = false;
  // B287/游戏性：本季行情窗（盲盘窗长单源 totalDays —— 与同期对照同窗）+ 游戏日进度
  let winDays: string[] | null = null;
  let gameTotal = 0;
  try {
    const s = await ensureSnapshot();
    snapOk = true;
    const liveDays = await liveDayAxis();
    const cursor = acctNow?.last_action_date ?? "";
    const full = blindEqualWeight(s.blind_bars);   // 全窗——totalDays（窗长）单源：k 的窗切位
    blindK = liveDays ? gameDaysElapsed(cursor, liveDays, full.totalDays) : null;
    blind = blindK === null ? full : blindEqualWeight(s.blind_bars, blindK);
    gameTotal = full.totalDays;
    if (liveDays && full.totalDays > 0) winDays = liveDays.slice(-full.totalDays);
  } catch { /* 快照不可得——盲盘块如实 */ }
  if (mySeq !== ovRenderSeq) return;   // B284/竞态修复：并发重渲——本路已旧，弃置

  // B287：入季判定——推进/开局主行动只对「已入季」玩家开放（未入季 advance 必 400
  // ——死按钮 ⛔ 复辟；prof.seasons 服务端现读 = 入季事实单源，panels-me 同款）。
  const curSeason = pid && prof
    ? prof.seasons.find((s) => s.season_id === SEASON) : undefined;
  const joined = isGuestPlayer() ? !!curSeason : (!pid || !!curSeason);
  // B295：游客账户不入榜（服务端榜单排除 guest-）——⛔ 白白拉榜；已入季的
  // 注册玩家才拉（B293）。
  const canRank = !!pid && joined && !isGuestPlayer();

  // B293/游戏性：实时名次常驻首屏——已入季玩家拉排行榜（0.3s 级）找自己 + 距上一名
  // 落差；不可得/未上榜 ⇒ 诚实缺省（⛔ 假名次）；游客不拉（不入榜）。
  let lb: LeaderboardView | null = null;
  if (canRank) {
    try { lb = await api.leaderboard(SEASON); } catch { /* 名次不可得——如实省略 */ }
  }
  if (mySeq !== ovRenderSeq) return;   // 名次拉取后二次竞态检查
  loading.remove();

  const goto = (panel: string): void => {
    window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel } }));
  };

  // ====== 一区 · 英雄：赛季身份 + 你的档案 ======
  const hero = el("div", { className: "card ov-hero" });
  const heroMain = el("div", { className: "ov-hero-main" });
  heroMain.append(el("div", { className: "ov-season mono", text: SEASON }));
  heroMain.append(el("div", { className: "hint", text: SEASON_STATUS
    ? `状态 ${statusBadge(SEASON_STATUS)}`
    // B227/G-06：空表（SEASON 未解析——/season/default 404 设计内）≠ 服务没开——
    // 分因文案（走查实锤：新库无赛季行被误诊成「检查服务端」）；
    // 真不可得（超时/5xx/网络）才提服务端，且 ⛔ （服务端…）括注（G-09 禁词族）。
    : SEASON === ""
      ? "还没有开赛的赛季——管理员开赛后自动出现"
      : "赛季状态不可得——服务端可能未启动或正忙，⟳ 刷新重试" }));
  // B284/游戏性③：赛季进度条（展示派生——opened_at（服务端单源）→ 季末
  // （seasonQuarterEnd 日历派生单源）；开赛时刻不可得/未开季 ⇒ 诚实缺省不渲染）。
  const qEnd = seasonQuarterEnd(SEASON);
  if (SEASON_OPENED_AT && qEnd) {
    const t0 = Date.parse(SEASON_OPENED_AT);
    const t1 = Date.parse(`${qEnd}T23:59:59`);
    if (Number.isFinite(t0) && Number.isFinite(t1) && t1 > t0) {
      const pct = Math.max(0, Math.min(100, Math.round(((Date.now() - t0) / (t1 - t0)) * 100)));
      const sp = el("div", { className: "hint", attrs: { style: "margin-top:10px" } });
      const spBar = el("div", { className: "bar", attrs: { style: "max-width:280px;margin-top:4px" } });
      spBar.append(el("i", { attrs: { style: `width:${pct}%` } }));
      sp.append(el("span", { text: `赛季进度 ${pct}%（${fmt.day(SEASON_OPENED_AT)} 开赛 → ${qEnd} 季末）` }), spBar);
      heroMain.append(sp);
    }
  }
  // B287/游戏性：本季行情窗 + 游戏日进度 + 主行动「推进一天」——把「回合」摆到
  // 总览首屏（此前推进只藏在交易台下单表单底部——玩家看不到「今天该做什么」；
  // 推进日期 = 服务端 next_trade_day 权威，⛔ 前端日历猜测）。
  const cursor = acctNow?.last_action_date ?? "";
  const nextDay = typeof acctNow?.next_trade_day === "string"
    && /^\d{4}-\d{2}-\d{2}$/.test(acctNow.next_trade_day) ? acctNow.next_trade_day : "";
  const dayBox = el("div", { attrs: { style: "margin-top:10px" } });
  const dayText = el("div", { className: "hint" });
  if (winDays && winDays.length && gameTotal > 0) {
    const k = blindK !== null ? blindK : gameDaysElapsed(cursor, winDays, winDays.length);
    dayText.textContent = `本季行情窗 ${winDays[0]} → ${winDays[winDays.length - 1]}`
      + `（${gameTotal} 个交易日）· 游戏进度 ${k}/${gameTotal} 天`;
    const dayBar = el("div", { className: "bar", attrs: { style: "max-width:320px;margin-top:4px" } });
    dayBar.append(el("i", { attrs: { style: `width:${Math.max(0, Math.min(100, Math.round((k / gameTotal) * 100)))}%` } }));
    dayBox.append(dayText, dayBar);
  } else {
    dayText.textContent = cursor ? `游戏日 ${cursor}` : "游戏日：尚未开局";
    dayBox.append(dayText);
  }
  const advRow = el("div", { className: "row", attrs: { style: "margin-top:8px;align-items:center" } });
  if (!joined) {
    // B287：注册未入季——先入季（advance/交易服务端必 400，⛔ 死按钮）
    const joinBtn = el("button", { className: "btn btn-accent", text: "▶ 先入季（领 100 万初始资金）" });
    joinBtn.addEventListener("click", () => goto("p-account"));
    advRow.append(joinBtn, el("span", { className: "hint", text: "入季后才能交易/推进——到「我的·账号」一键入季" }));
  } else if (nextDay) {
    const advBtn = el("button", { className: "btn btn-accent", text: `▶ 推进一天 → ${nextDay}` });
    advBtn.addEventListener("click", () => void advanceOneDay(nextDay, advBtn, host, mySeq));
    advRow.append(advBtn, el("span", { className: "hint", text: "推进一天 = 下一交易日挂单撮合 + 全场 AI 回合" }));
  } else if (!cursor && winDays && winDays.length) {
    const start = winDays[0];
    const startBtn = el("button", { className: "btn btn-accent", text: `▶ 从行情窗起点开始（${start}）` });
    startBtn.addEventListener("click", () => void advanceOneDay(start, startBtn, host, mySeq));
    advRow.append(startBtn, el("span", { className: "hint", text: "先把游戏日锚到赛季行情窗起点——再逐日推进" }));
  } else if (cursor) {
    advRow.append(el("span", { className: "hint", text: `已到行情前沿（${cursor}）——行情更新后可继续推进；本季按已推进的交易日结算` }));
  }
  dayBox.append(advRow);
  heroMain.append(dayBox);
  const heroSide = el("div", { className: "ov-hero-side" });
  if (pid && prof && !isGuestPlayer()) {
    const cur = curSeason;
    heroSide.append(el("div", { className: "ov-line", text: `玩家 ${prof.display_name}（${prof.player_id}）` }));
    // B293/游戏性：实时名次 + 距上一名——竞技目标常驻首屏（runtime 榜含 AI 对手；
    // 定版名次以放榜成绩单为准——title 注记；未上榜/不可得 ⇒ 整块省略 ⛔ 假名次）。
    if (lb) {
      const my = lb.entries.find((e) => e.player_id === pid);
      if (my) {
        const rankLine = el("div", { className: "ov-line", attrs: { style: "display:flex;align-items:center;gap:8px;flex-wrap:wrap" } });
        const rankBadge = el("span", { className: `badge ${my.rank <= 3 ? "badge-ok" : ""}`, text: `第 ${my.rank} 名 / 共 ${lb.count} 人` });
        rankBadge.title = "实时排名（含 AI 对手）——定版以放榜成绩单为准";
        rankLine.append(rankBadge);
        const ahead = lb.entries.find((e) => e.rank === my.rank - 1);
        const myEq = parseFloat(my.equity);
        const aheadEq = ahead ? parseFloat(ahead.equity) : NaN;
        if (ahead && Number.isFinite(myEq) && Number.isFinite(aheadEq)) {
          const gap = aheadEq - myEq;
          rankLine.append(el("span", { className: "hint", text: gap > 0
            ? `距上一名（${ahead.display_name}）差 ${fmt.money(gap)} 权益`
            : "与上一名并列——下一笔交易就可能反超" }));
        } else if (!ahead) {
          rankLine.append(el("span", { className: "hint", text: "暂列第 1 名——守住" }));
        }
        const goRank = el("button", { className: "btn", text: "看完整排行 →" });
        goRank.addEventListener("click", () => goto("p-leaderboard"));
        rankLine.append(goRank);
        heroSide.append(rankLine);
      }
    }
    // B284/游戏性①：段位徽章上桌——纯文本行升 tierBadge 彩徽（B158 语汇既有
    // 未接线）+ 名次强调；奖牌墙同批上桌（跨季 medal/tier 一眼可见——激励元素）。
    const tierLine = el("div", { className: "ov-line", attrs: { style: "display:flex;align-items:center;gap:8px;flex-wrap:wrap" } });
    if (cur?.tier) {
      tierLine.append(tierBadge(cur.tier));
      if (cur.medal) tierLine.append(el("span", { className: "medal-chip", text: medalLabel(cur.medal) }));
      if (cur.rank !== undefined) tierLine.append(el("span", { className: "ov-line", attrs: { style: "font-weight:600" }, text: `名次 #${cur.rank}` }));
    } else {
      tierLine.textContent = "本季暂无段位（赛季结算定版后上榜）";
    }
    heroSide.append(tierLine);
    if (prof.seasons.length > 0) heroSide.append(medalWall(prof.seasons));
    // B217/D224：进度可见（C8 演进）——任务完成 X/N（服务端 quest 现读——完成 =
    // 事实的函数 ⛔ 本地打卡）+ 成就枚数（服务端注册表授予面现读）。
    // B284/游戏性②：任务进度条——纯文本「X/N」升 .bar 可视化（游戏感主屏）。
    const passedN = quest ? quest.quests.filter((q) => q.passed).length : null;
    const questN = quest ? quest.quests.length : null;
    const progLine = el("div", { className: "ov-line", attrs: { style: "margin-top:6px" } });
    if (passedN !== null && questN !== null && questN > 0) {
      const bar = el("div", { className: "bar", attrs: { style: "max-width:320px;margin-top:4px" } });
      bar.append(el("i", { attrs: { style: `width:${Math.min(100, Math.round((passedN / questN) * 100))}%` } }));
      progLine.append(el("span", { text: `本季任务 ${passedN}/${questN} · 成就 ${prof.achievements.length} 枚${prof.achievements.length ? `——最近「${prof.achievements[0].name}」` : ""}` }), bar);
    } else {
      progLine.textContent = `本季进度：成就 ${prof.achievements.length} 枚${prof.achievements.length ? `——最近「${prof.achievements[0].name}」` : ""}`;
    }
    heroSide.append(progLine);
  } else {
    // B295：游客账户（per-session）——档案/名次面 ⛔ 渲染（不入榜、不发成就；
    // 服务端榜单/定版池排除 guest-）——如实引导注册；签发失败回落公共演示账户
    // （空 pid）时保留原共享语义标注。
    if (isGuestPlayer()) {
      heroSide.append(el("div", { className: "ov-line", text: "游客模式（本次会话专属账户）" }));
      heroSide.append(el("div", { className: "ov-line hint", text: "注册后战绩/段位/成就才归你——游客账户不入榜、不发成就，关闭标签页即释放（试玩操作不带入档案）" }));
    } else {
      heroSide.append(el("div", { className: "ov-line", text: "游客模式（公共演示账户）" }));
      heroSide.append(el("div", { className: "ov-line hint", text: "注册后战绩/段位/成就才归你——随时可注，先玩不亏" }));
    }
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
    // D246/NC-04：盈亏口径 = equity（nav − 负债）——借入 ⛔ 虚增（leaderboard 同口径）
    const eqNum = parseFloat(acctNow.equity);
    return Number.isFinite(eqNum) ? (eqNum - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 : null;
  })() : null;
  if (acctNow && myRet !== null) {
    gbMy.append(
      el("div", { className: `twin-k${myRet >= 0 ? " up" : " down"}`, text: "你的盈亏（较入季初始 100 万）" }),
      el("div", { className: `twin-num mono${myRet >= 0 ? " up" : " down"}`, text: arrowTxt(myRet, fmt.pct(myRet)) }),
      el("div", { className: "twin-sub hint", text: `净值 ${fmt.money(acctNow.equity)}${acctNow.pricing_basis === "GAME_DAY_CLOSE" && acctNow.pricing_as_of ? ` · 按游戏日 ${acctNow.pricing_as_of} 收盘盯市（榜行按最新行情——口径不同均有标注）` : " · 按最近已知价格估值（尚无游戏日收盘行情）"}` }),
    );
  } else {
    gbMy.append(el("div", { className: "twin-k", text: "你的盈亏（较入季初始 100 万）" }),
      el("div", { className: "twin-num mono hint", text: "不可得" }),
      el("div", { className: "twin-sub hint", text: "账户数据不可得——⟳ 刷新" }));
  }
  if (blind.ret !== null) {
    // B285/GP-04：截断态分因——k < 全窗 = 同期前缀（随游戏日推进）；k=null = 日轴
    // 不可得全窗降级（诚实标注）；k=全窗 = 季末同窗（截断与全窗合一）。
    const blindSub = blindK !== null && blind.days < blind.totalDays
      ? `${blind.nSyms} 标的 × 前 ${blind.days} 个对照日（同期——随你的游戏日推进）`
      : blindK === null
        ? `${blind.nSyms} 标的 × ${blind.days} 个对照日（LIVE 日轴不可得——全窗对照）`
        : `${blind.nSyms} 标的 × ${blind.days} 个对照日`;
    gbBlind.append(
      el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: `twin-num mono${blind.ret >= 0 ? " up" : " down"}`, text: arrowTxt(blind.ret, fmt.pct(blind.ret)) }),
      el("div", { className: "twin-sub hint", text: blindSub }),
    );
  } else if (snapOk && blindK === 0) {
    // B285/GP-04：窗内已过日 = 0（⛔ 假 0% 对照）——二分：游标 '' = 尚未开局；
    // 游标在窗起前（B257 首笔全史任选）= 已开局但未进对照窗。
    gbBlind.append(el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: "twin-num mono hint", text: "—" }),
      el("div", { className: "twin-sub hint", text: acctNow?.last_action_date ? "首笔在对照窗前——推进至窗起后开始同期对照" : "尚未开局——首笔交易/推进后开始同期对照" }));
  } else {
    gbBlind.append(el("div", { className: "twin-k", text: "盲盘等权同期" }),
      el("div", { className: "twin-num mono hint", text: "不可得" }),
      el("div", { className: "twin-sub hint", text: "盲盘快照未生成——跑 season_e2e 后 ⟳" }));
  }
  const gapRet = myRet !== null && blind.ret !== null ? myRet - blind.ret : null;
  // B284/游戏性⑤：差值卡跑赢/跑输徽章——正负结论一眼可见（游戏感正反馈；
  // gapRet === null 两侧未齐诚实缺省不渲染）。
  if (gapRet !== null) {
    gbGap.append(el("span", { className: `badge ${gapRet >= 0 ? "badge-ok" : "badge-bad"}`, attrs: { style: "margin-bottom:4px" }, text: gapRet >= 0 ? "跑赢市场" : "跑输市场" }));
  }
  gbGap.append(
    el("div", { className: "twin-k", text: "差值" }),
    el("div", { className: `twin-num mono${gapRet === null ? " hint" : gapRet >= 0 ? " up" : " down"}`,
      text: gapRet === null ? "—" : `${gapRet >= 0 ? "+" : ""}${gapRet.toFixed(2)}pp` }),
    el("div", { className: "twin-sub hint", text: gapRet === null ? "两侧数据齐了才可对照" : gapRet >= 0 ? "正 = 你跑赢市场平均" : "负 = 你跑输市场平均" }),
  );
  // B271/D275（GP-01 归因上桌）：落差卡尾归因详情入口行——屏 1 → 屏 6
  // （我的·账户·行为诊断卡：成本逐层 + 买卖行为画像）。
  const gapEntry = el("div", { className: "ov-line hint", attrs: { style: "margin-top:8px" } });
  const gapBtn = el("button", { text: "归因详情 → 我的账户", className: "btn", attrs: { style: "margin-left:8px" } });
  gapBtn.addEventListener("click", () => goto("p-account"));
  gapEntry.append(document.createTextNode("成绩落差从哪来？逐层成本与买卖行为画像："), gapBtn);
  gapCard.append(gapEntry);

  // ====== 二区·五 三盘对照曲线（B215/C26②——等权指数基 100，x = 对照日序号） ======
  const triCard = el("div", { className: "card" });
  triCard.append(el("div", { className: "card-k", text: "三盘对照曲线（等权指数 · 基 100 · 展示派生——同一天数窗内看三盘走势分离）" }));
  const triLegend = el("div", { className: "ov-legend hint" });
  const triHost = el("div", { className: "ov-chart-host" });
  // B284/游戏性④：曲线载入占位（B283 验收截图实锤——真实数据面首访三盘索引
  // 并发拉取期图区空白被误读「没数据」；loadTriCurve 开头清占位——成功挂 canvas
  // / 失败落分因文案，占位不残留）。
  triHost.append(el("div", { className: "hint", attrs: { style: "padding:26px 4px" }, text: "三盘曲线载入中——真实数据面首访稍慢，稍候…" }));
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
  } else if (!pid || isGuestPlayer()) {
    // B279/W12 刀①：旧句「先玩后注册（随时保留战绩）」误导（游客战绩不转移——
    // 游客账户操作不带入新档案）⇒ 与开局页定位句同语义诚实化。
    // B295：per-session 游客账户仍为「先玩后注册」两段式（⛔ 任务链——注册档案内容）。
    actCard.append(el("div", { className: "ov-quest", text: "先玩后注册：游客账户试玩，建档后战绩归你" }));
    actCard.append(el("div", { className: "hint", text: "① 交易页买第一单（游客就能玩）→ ② 注册账号 → ③ 入季领 100 万初始资金。" }));
    const goBtn = el("button", { text: "去交易 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
    goBtn.addEventListener("click", () => goto("p-trade"));
    actCard.append(goBtn);
  } else {
    actCard.append(el("div", { className: "hint", text: "任务状态不可得（未入季？）——到「管理区 · 游戏主控台」入季，或先交易热身。" }));
  }
  const quick = el("div", { className: "ov-quick" });
  for (const [label, panel, anchor] of [["⚡ 去交易", "p-trade", "ov-go-trade"], ["🏆 看排行", "p-leaderboard", ""], ["🎭 盲盘揭示", "p-reveal", ""], ["🏦 两融借款", "p-loan", ""]] as const) {
    const qb = el("button", { text: label, className: "btn", attrs: anchor ? { id: anchor } : {} });
    qb.addEventListener("click", () => goto(panel));
    quick.append(qb);
  }   // B213：去交易锚 id——总览在屏时 spotlight 亮快捷钮（模态不再挡直达路径）
  actCard.append(quick);
  host.append(actCard);

  // B272/D276（GP-05 回流卡）：收口季总览出「续开下一季」卡——服务端 reopen
  // 端点此前 UI 零接线（08 卷 GP-05：long-term loop 在 UI 层断链）。有管理
  // 口令 = 直接续开（成功跳新季——switchSeason 保参换季）；无口令 = 引导到
  // 管理区主控台；file 模式 = 只读引导。
  if (SEASON_SETTLED) {
    const reCard = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
    reCard.append(el("div", { className: "card-k", text: "本季已收口——下一季从这里回来" }));
    reCard.append(el("div", { className: "hint", style: "margin-top:6px", text: SEASON_SETTLED_LABEL
      ? `本季已于 ${SEASON_SETTLED_LABEL} 放榜（名次/段位/奖牌已定版，排行可查）。`
      : "本季已放榜（名次/段位/奖牌已定版，排行可查）。" }));
    if (SRC === "api" && getSecret()) {
      const reBtn = el("button", { text: "续开下一季 →", className: "btn btn-accent", attrs: { style: "margin-top:8px" } });
      reBtn.addEventListener("click", async () => {
        if (!await confirmModal("确认续开下一季？",
          "续开：本季定版战绩保留可查，下一季自动开赛并承接本季真玩家（初始资金重新发放，系统对手不承接）。是否继续？")) return;
        reBtn.disabled = true;
        try {
          const r = await api.reopenSeason(SEASON);
          toast(`已续开：${r.old_season_id} → ${r.new_season_id}（承接 ${r.carried_over.length} 位玩家）`, "ok");
          switchSeason(r.new_season_id);
        } catch (e) {
          toast(`续开被拒：${errText(e)}`, "err", 4200);
          reBtn.disabled = false;
        }
      });
      reCard.append(reBtn);
    } else {
      reCard.append(el("div", { className: "hint", style: "margin-top:6px", text: SRC === "api"
        ? "续开下一季需管理口令：到「管理区 · 游戏主控台」输入口令后点「续开下一季」；续开后你的账号自动承接进入新赛季（初始资金重新发放）。"
        : "只读模式不可续开——以 ?src=api&port=NNNN 打开后，由管理员在「管理区 · 游戏主控台」续开下一季。" }));
    }
    host.append(reCard);
  }
}


// B287/游戏性：总览主行动「推进一天」——服务端 next_trade_day 权威目标日；
// 成功后全量现读重绘（进度条/净值/对照/任务随动）+ 成就现读 + 全场事件随动。
// 失败如实玩家语（errText 单源——G097 锚），按钮复位（⛔ 卡死）。
async function advanceOneDay(target: string, btn: HTMLButtonElement,
                              host: HTMLElement, seq: number): Promise<void> {
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = "推进中…";
  try {
    const r = await api.advance(target);
    if (r.fills.length) sfx("fill");
    toast(r.fills.length || r.rejects.length
      ? `推进到 ${target}：成交 ${r.fills.length} / 拒单 ${r.rejects.length}`
      : `游戏日推进到 ${target}（无挂单撮合）`, r.rejects.length ? "info" : "ok");
    if (r.margin_call) {
      toast(`⚠ 保证金比例 ${r.margin_ratio ?? "?"} 已低于强平线 ${MARGIN_CALL_RATIO_FRONTEND}——结算将自动强平`, "err");
    }
    void checkAchievements();          // B210/C11：成就现读（权威判定）
    mtAcctChanged();                   // HUD/对照卡/其他面板失效
    if (seq === ovRenderSeq) await renderOverview(host);   // 全量现读重绘
  } catch (e) {
    toast(`推进被拒：${errText(e)}`, "err", 4200);
    btn.disabled = false;
    btn.textContent = label;
  }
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
  hostEl.textContent = "";   // B284：清载入占位（成功挂 canvas / 失败落分因文案——占位不残留）
  // B225/卷12 G-02：失败分类计数（文案分因——全忙/全空/混合三态终文各归位）
  let busyN = 0;
  let emptyN = 0;
  for (const b of boards) {
    // B225/卷12 G-02：瞬时失败自愈重试——首败等 2s 再试 1 次（500 锁竞争实测 ~1s 自愈、
    // 网络抖动/超时同类——卷 12 补记双层根因之②：catch 归一「不可得」零重试吞错面）。
    let r: DataIndexView | null = null;
    let errLast: unknown = null;
    for (let attempt = 0; attempt < 2 && r === null; attempt++) {
      if (attempt > 0) await new Promise<void>((res) => setTimeout(res, 2000));
      try { r = await api.dataIndex(b.board, 60); } catch (e) { errLast = e; }
    }
    if (r === null) {
      // 分因（errText 人话面归类 ⛔ 码面直判）：正忙/超时 ⇒ 已重试提示；还没生成 ⇒ 空数据话术；
      // 其余 ⇒ 原样人话（诚实归因）
      const msg = errText(errLast);
      if (/没能送达|正忙|出了点意外|暂时不可用/.test(msg)) {
        notes.push(`${b.label} 服务正忙（已自动重试）`);
        busyN++;
      } else if (/还没生成/.test(msg)) {
        notes.push(`${b.label} 还没数据`);
        emptyN++;
      } else {
        notes.push(`${b.label} ${msg}`);
      }
      continue;
    }
    if (!r.points.length) { notes.push(`${b.label} 还没数据`); emptyN++; continue; }
    // B286/ENG：服务端已出「等权收益指数（基 100）」（composition-stable
    // 收益链——⛔ 前端按首点价格归一，价格水平面在标的不齐/跨市场日历会
    // 出现假尖峰）；此处只做数值解析 + 非法点防御。
    const ys = r.points.map((p) => parseFloat(p.index));
    if (!ys.every((y) => Number.isFinite(y) && y > 0)) {
      notes.push(`${b.label} 指数异常`);
      continue;
    }
    series.push({
      label: b.label,
      color: css.getPropertyValue(b.colorVar).trim() || "#888",
      points: r.points.map((p, i) => ({ t: p.ts, y: ys[i] })),
    });
  }
  legend.textContent = "";
  if (!series.length) {
    // B225/卷12 G-02：终文分因——全忙（重试过仍忙）/全空（盘还没数据）/混合（行情生成后刷新）
    hostEl.append(el("div", { className: "empty", text: busyN > 0
      ? "三盘行情暂时拉不到——服务正忙（已自动重试一次）：稍后点 ⟳ 刷新再试"
      : emptyN === boards.length
        ? "三盘还没数据——开赛生成行情后出现在这里"
        : "三盘曲线不可得——行情/快照未生成（生成后 ⟳ 刷新）" }));
    legend.append(el("span", { className: "hint", text: notes.join(" · ") }));
    return;
  }
  for (const s of series) {
    legend.append(el("span", { className: "ov-legend-item", attrs: { style: `color:${s.color}` }, text: `● ${s.label}` }));
  }
  if (notes.length) legend.append(el("span", { className: "hint", text: `（${notes.join(" · ")}）` }));
  mountChart("overview-tri", hostEl, () => renderMultiLine(hostEl, series));
}

