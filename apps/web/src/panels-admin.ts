// src/panels-admin.ts —— 「管理区」页簇：游戏主控台/结算排名/数据健康/帮助内容（含 joinConfirm 入季确认卡状态——S 单点）——B219 拆分批自 panels.ts 迁出。

import { api, SRC, SEASON, getSecret, setSecret, getPlayerId, setPlayerId, getAuthToken, isGuestPlayer } from "./api.js";
import { errText } from "./copy.js";
import { sfx } from "./audio.js";
import { checkAchievements, notifyAchievements } from "./awards.js";
import { el, fmt, toast, confirmModal, INITIAL_CASH_FRONTEND } from "./ui.js";
import type { SettleResult, LeaderboardEntryView, ReportView } from "./types.js";
import { S, panelShell, card, playerBadge, mtAcctChanged, statusBadge, tierLabel, medalLabel, tierBadge, medalWall, SEASON_RE_FRONTEND, PLAYER_RE_FRONTEND, seasonQuarterEnd, syncSeasonStatus, SEASON_SETTLED, SEASON_SETTLED_LABEL, switchSeason, ensureSnapshot, blindEqualWeight } from "./panels-core.js";

// ============================================================
// P7 结算与排名（破坏性操作二次确认）
// ============================================================
export async function renderSettle(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("赛季结算与盲池分位", "结算 = 赛季收口：平台重算净值 + 结清负债利息 + 触发强平时自动变现。结算后不可撤销"));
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
  const rankBtn = el("button", { text: "查询盲池分位", className: "btn" });
  const settleBtn = el("button", { text: "赛季结算（终态定版 + 强平自动变现）", className: "btn btn-danger" });
  const adv = el("details", { className: "adv-claim" });
  adv.append(el("summary", { text: "高级申报（可选）——报你自己的收益率，看平台重算认不认" }));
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
        try { S.acct = await api.account(); } catch { /* 瞬时失败可容忍 */ }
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
      dc.append(el("p", { className: "status-err", text: "申报与官方口径失配（以官方重算为准）：" + keys.join("、") }));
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
        ? "分位秒出（按季缓存——全季同值）"
        : "分位算好了（首次全量计算——本季度之后再查秒出）", "ok", 4200);
    } catch (e) { toast(`查询分位失败（多为缺合成盘注册快照，或未登录且无管理口令）：${errText(e)}`, "err"); }
    rankBtn.textContent = "查询盲池分位";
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
      try { S.acct = await api.account(); } catch { /* file/瞬时失败可容忍 */ }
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


// T-07/N-04（卷 17 素材 F 称号阶梯）：MVP 称号 = achievements/medals 派生展示
// （GET /player 公开端点现读 ⛔ 新库表新端点——素材 F 注记）。阶梯逐字取素材 F：
// 常客（3 枚奖牌）＞ 连登台（2 枚奖牌）＞ 初登场（首笔成交 first_trade）；素材 F
// 后两档（面具学者＝知识角全通 / 三盘哲学家＝LEGEND＋落差归因关正确）条件含教学
// 面——教学零库表零会话（B178 纪律：完成 = 事实的函数，进度客户端 localStorage
// 自治）⇒ 他人教学面服务端不可派生，本榜诚实不授（⛔ 假称号——档案面留待教学
// 进度有服务端存储后再接）。档案不可得 ⇒ 空串（称号诚实缺省 ⛔ 假数据）。
async function titleFor(mvp: Pick<LeaderboardEntryView, "player_id">): Promise<string> {
  try {
    const p = await api.player(mvp.player_id);
    const medals = p.seasons.filter((s) => s.medal === "GOLD" || s.medal === "SILVER" || s.medal === "BRONZE").length;
    const firstTrade = p.achievements.some((a) => a.achievement_id === "first_trade");
    if (medals >= 3) return "常客";
    if (medals === 2) return "连登台";
    if (firstTrade) return "初登场";
    return "";
  } catch {
    return "";   // 档案不可得——称号诚实缺省
  }
}


// ============================================================
// P-排行门面（B225/卷12 G-01）：点「排行」即见名单——此前落地面板是
// 「赛季结算」管理表单 + 红色结算按钮（全游戏最欺骗性一跳，走查实锤）。
// 本面板 = 玩家门面：排行榜自动加载（公开读——游客可见）+「我的名次」
// 卡（上榜/未入季/游客三分支诚实缺省）+ 当前玩家行高亮；管理面（结算/
// 批量操作）仍在「盲池分位 · 结算」页签与管理区主控台。
// ============================================================
export async function renderLeaderboard(host: HTMLElement): Promise<void> {
  host.textContent = "";
  // T-07/刀一（卷 22 R-02 + 卷 25 弹药）：副标题分态——SETTLED 季「终榜 · 已定格」，
  // RUNNING 季原文逐字保留（⛔ 仪式泄漏实时赛季）。B254/T-06（卷 25 雷④ 兑现）：
  // settled 状态源迁 panels-core syncSeasonStatus 单源（只读横幅/总览/持仓/终榜共用
  // ——api.seasonStatus 服务端权威 ⛔ 本面板第二套现读）；状态不可得 ⇒ 缺省实时口径
  // （诚实缺省 ⛔ 假终榜）。放榜日 = settled_at 日期面（服务端定版时刻）。
  await syncSeasonStatus();
  const settled = SEASON_SETTLED;
  const settledLabel = SEASON_SETTLED_LABEL;
  host.append(panelShell("排行榜", settled
    ? `终榜 · 已定格——名次不再随交易变动${settledLabel ? `（赛季放榜于 ${settledLabel}）` : ""}——名次按人类玩家定版，AI 对手以影子行对照（不计名次）`
    : "入季玩家与 AI 对手同池——名次实时计算（每手交易后点 ⟳ 刷新）"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("p", { className: "hint", text: "本地文件模式不支持排行榜——以 ?src=api&port=NNNN 打开后使用。" }));
    host.append(c);
    return;
  }
  host.append(playerBadge());
  const bar = el("div", { className: "row", style: "margin-top:12px;gap:10px" });
  const lbBtn = el("button", { text: "⟳ 刷新排行榜", className: "btn" });
  bar.append(lbBtn);
  host.append(bar);
  const out = el("div", { className: "col", style: "margin-top:10px" });
  host.append(out);

  lbBtn.addEventListener("click", async () => {
    lbBtn.textContent = "加载中…";
    try {
      const r = await api.leaderboard(SEASON);
      // B274/D278（GP-06 备选「bot 影子名次」——放榜面 UX 收口）：SETTLED ⇒ 并取
      // 定版成绩单（report——名次权威面 GP-06：定版池排除系统 bot），人类玩家按
      // 定版名次渲染、AI 对手按「影」行穿插对照（不计名次）；report 不可得 ⇒
      // 诚实降级实时口径（⛔ 假定版名次——名次列如实显示实时名次）。
      let rep: ReportView | null = null;
      if (settled) {
        try { rep = await api.report(SEASON); } catch { rep = null; }
      }
      const repRank = new Map<string, number>();
      if (rep) for (const e of rep.entries) repRank.set(e.player_id, e.rank);
      const nBots = r.entries.filter((e) => e.is_bot).length;
      out.textContent = "";
      if (r.count === 0) {
        out.append(el("div", { className: "empty", text: "暂无入季玩家——注册并入季（或管理员种 AI 对手）后上榜" }));
        return;
      }
      // 「我的名次」卡：上榜 / 已登录未入季 / 游客 三分支（⛔ 假数据——诚实缺省）
      const pid = getPlayerId();
      const mine = pid ? r.entries.find((e) => e.player_id === pid) : undefined;
      const myFinal = pid ? repRank.get(pid) : undefined;
      const myCard = el("div", { className: "card", attrs: { style: "border-color:var(--accent)" } });
      // B284/游戏性⑥：「距上一名」驱动力——名次卡补追赶刻度（上一名权益 − 我的
      // 权益，展示派生；解析失败/第一名/上一名不可得 ⇒ 诚实缺省不渲染）。
      const eqNum = (s: string): number | null => { const n = parseFloat(String(s).replace(/,/g, "")); return Number.isFinite(n) ? n : null; };
      const gapToAhead = (myRank: number, pool: Array<{ rank: number; equity: string }>): string | null => {
        if (myRank <= 1) return null;
        const ahead = pool.find((e) => e.rank === myRank - 1);
        const me = pool.find((e) => e.rank === myRank);
        if (!ahead || !me) return null;
        const a = eqNum(ahead.equity), m = eqNum(me.equity);
        if (a === null || m === null) return null;
        const diff = a - m;
        // B285/B284 观察项②：并列/反超精确二分——原「diff <= 0」归并一句，并列与
        // 反超两种事实混报（B284 收口观察项②遗留——精确区分，⛔ 模糊归并）。
        if (diff > 0) return `距上一名（第 ${myRank - 1} 名）还差 ${fmt.money(diff)} 权益——追上即前进一步`;
        if (diff === 0) return `权益与上一名（第 ${myRank - 1} 名）完全并列——⟳ 刷新看并列名次`;
        return `权益已反超上一名（第 ${myRank - 1} 名）${fmt.money(-diff)}——名次待重排，⟳ 刷新看新名次`;
      };
      if (pid && myFinal !== undefined && rep) {
        myCard.append(
          el("div", { className: "card-k", text: "我的名次" }),
          el("div", { className: "card-v", style: "font-size:18px", text: `第 ${myFinal} 名 / 共 ${rep.count} 人（定版）` }),
          el("div", { className: "hint", text: mine ? `净值 ${mine.nav} · 负债 ${mine.debt} · 权益 ${mine.equity}${nBots > 0 ? ` · 另对照 ${nBots} 名 AI（影子行——不计名次）` : ""}` : "定版名次如上（实时明细不可得——诚实缺省）" }),
        );
        const gap = gapToAhead(myFinal, rep.entries);
        if (gap) myCard.append(el("div", { className: "hint", attrs: { style: "color:var(--accent)" }, text: gap }));
      } else if (pid && mine) {
        myCard.append(
          el("div", { className: "card-k", text: "我的名次" }),
          el("div", { className: "card-v", style: "font-size:18px", text: `第 ${mine.rank} 名 / 共 ${r.count} 人` }),
          el("div", { className: "hint", text: `净值 ${mine.nav} · 负债 ${mine.debt} · 权益 ${mine.equity}${settled ? "（定版成绩单不可得——按实时口径显示）" : ""}` }),
        );
        const gap = gapToAhead(mine.rank, r.entries);
        if (gap) myCard.append(el("div", { className: "hint", attrs: { style: "color:var(--accent)" }, text: gap }));
      } else if (isGuestPlayer()) {
        // B295：游客账户不入榜（服务端名单/榜单排除 guest-）——⛔ 误报「已登录
        // 未入季」（游客实已入季开户，只是榜外面）。
        myCard.append(
          el("div", { className: "card-k", text: "我的名次" }),
          el("div", { className: "hint", text: "游客账户（本次会话专属）不入榜——注册并建档后，这里亮出你的名次" }),
        );
      } else if (pid) {
        myCard.append(
          el("div", { className: "card-k", text: "我的名次" }),
          el("div", { className: "hint", text: "已登录但未入季——到「我的·账号」入季领 100 万初始资金，入季即上榜" }),
        );
      } else {
        myCard.append(
          el("div", { className: "card-k", text: "我的名次" }),
          el("div", { className: "hint", text: "游客走公共演示账户（不入榜）——注册并入季后，这里亮出你的名次" }),
        );
      }
      out.append(myCard);
      // B284/游戏性⑦：Top-3 领奖台——podium 语汇上桌（B158 CSS 既有未接线；
      // 实时榜口径（r.entries 权威——RUNNING/SETTLED 同显，定版名次以成绩单/
      // MVP 卡为准——本台 = 当前权益榜前三）；AI 对手上台同显旗标 ⛔ 假人类）。
      const top3 = r.entries.filter((e) => e.rank >= 1 && e.rank <= 3).sort((a, b) => a.rank - b.rank);
      if (top3.length > 0) {
        const podium = el("div", { className: "podium" });
        const medals = ["🥇", "🥈", "🥉"];
        for (const e of top3) {
          const pc = el("div", { className: "card podium-card" });
          if (pid && e.player_id === pid) pc.style.borderColor = "var(--accent)";
          const pn = el("div", { className: "podium-name" });
          pn.append(document.createTextNode(`${e.display_name}${pid && e.player_id === pid ? "（你）" : ""}`));
          if (e.is_bot) pn.append(el("span", { className: "lb-ai", text: "AI" }));
          pc.append(
            el("div", { className: "podium-medal", text: medals[e.rank - 1] ?? "🏅" }),
            pn,
            el("div", { className: "podium-sub", text: `第 ${e.rank} 名 · 权益 ${e.equity}` }),
          );
          podium.append(pc);
        }
        out.append(podium);
      }
      // T-07/刀二（卷 22 R-03 + 卷 17 N-04）：终榜横幅——放榜仪式第一层（settled
      // 才显——「放榜」一词只在放榜时出现，术语双轨纪律）；季末 = seasonQuarterEnd
      // 日历派生（panels-core 单实现——顶栏同源 ⛔ 第二套派生）。
      if (settled) {
        const qEnd = seasonQuarterEnd(SEASON);
        const bannerParts: string[] = [`${r.count} 人入季`];
        if (qEnd) bannerParts.push(`季末 ${qEnd}`);
        bannerParts.push("本榜为最终名次");
        if (nBots > 0) bannerParts.push(`AI 影子行 ${nBots} 名（不计名次）`);
        const banner = el("div", { className: "card", attrs: { style: "border-color:var(--accent)" } });
        banner.append(
          el("div", { className: "card-k", text: `🏆 ${SEASON} · 放榜` }),
          el("div", { className: "hint", text: bannerParts.join(" · ") }),
        );
        out.append(banner);
      }
      // T-07/刀三（卷 22 R-03 + 卷 17 素材 F）：MVP 首行卡——放榜仪式第二层
      //（置顶展示位）；称号 = titleFor 阶梯派生（N-04——见函数注）。
      if (settled && (rep ? rep.entries.length > 0 : r.entries.length > 0)) {
        const mvp = rep ? rep.entries.find((e) => e.rank === 1)
                        : r.entries.find((e) => e.rank === 1);
        if (mvp) {
          const title = await titleFor(mvp);
          const mvpCard = el("div", { className: "card", attrs: { style: "border-color:var(--warn)" } });
          mvpCard.append(
            el("div", { className: "card-k", text: `👑 本季 MVP · ${mvp.display_name || mvp.player_id}` }),
            el("div", { className: "hint", text: title ? `权益 ${mvp.equity} ——${title}` : `权益 ${mvp.equity}（称号暂缺——诚实缺省）` }),
          );
          out.append(mvpCard);
        }
      }
      // B285/GP-03：盘间落差列——竞技与卖点同轴（08 卷 GP-03：榜按 LIVE 净值排、
      // 卖点盘 BLIND 与竞技面脱钩——列让「落差」上榜可读）。口径同域自洽：榜行权益
      // 按窗末收盘定价 ⇒ 配盲盘等权全窗基线（⛔ 与差值卡同期截断口径混用——两窗
      // 各配各基线，均诚实标注）；展示派生 ⛔ 排序仍按权益（排名只认服务端重算）。
      // 快照不可得 ⇒ 列整体缺省不渲染（诚实缺席 ⛔ 假列）。
      let blindRet: number | null = null;
      let blindDays = 0;
      try {
        const bs = await ensureSnapshot();
        const bw = blindEqualWeight(bs.blind_bars);
        blindRet = bw.ret;
        blindDays = bw.days;
      } catch { /* 盲盘不可得——落差列缺省 */ }
      const wrap = el("div", { className: "tbl-wrap" });
      const t = el("table");
      const thead = el("thead");
      const th = el("tr");
      const heads = ["名次", "玩家 id", "显示名", "净值", "负债", "权益"];
      if (blindRet !== null) heads.push("落差");
      for (const x of heads) th.append(el("th", { text: x }));
      thead.append(th);
      const tb = el("tbody");
      for (const e of r.entries) {
        const tr = el("tr");
        if (pid && e.player_id === pid) tr.className = "lb-me";   // 当前玩家行高亮
        if (e.is_bot && settled && rep) tr.className = "lb-shadow";   // B274：AI 影子行（dimmed——不计名次）
        // B274：名次列——SETTLED+report ⇒ 人类定版名次 / AI「影」；RUNNING/降级 ⇒ 实时名次。
        let rankText: string = String(e.rank);
        if (settled && rep) rankText = e.is_bot ? "影" : String(repRank.get(e.player_id) ?? "—");
        const nameTd = el("td", { text: pid && e.player_id === pid ? `${e.display_name}（你）` : e.display_name });
        if (e.is_bot) nameTd.append(el("span", { className: "lb-ai", text: "AI" }));   // AI 对手旗标（RUNNING 同显）
        tr.append(el("td", { className: "mono", text: rankText }),
          el("td", { className: "mono", text: e.player_id }),
          nameTd,
          el("td", { className: "mono", text: e.nav }),
          el("td", { className: "mono", text: e.debt }),
          el("td", { className: "mono", text: e.equity }));
        if (blindRet !== null) {
          // B285/GP-03：落差 = 权益收益率 − 盲盘等权全窗收益（pp——正 = 跑赢市场平均）
          const ev = eqNum(e.equity);
          const gap = ev === null ? null : (ev - INITIAL_CASH_FRONTEND) / INITIAL_CASH_FRONTEND * 100 - blindRet;
          tr.append(el("td", { className: `mono${gap === null ? "" : gap >= 0 ? " up" : " down"}`,
            text: gap === null ? "—" : `${gap >= 0 ? "+" : ""}${gap.toFixed(2)}pp` }));
        }
        tb.append(tr);
      }
      t.append(thead, tb);
      wrap.append(t);
      out.append(wrap);
      out.append(el("div", { className: "hint", style: "margin-top:8px", text: r.pricing }));
      if (blindRet !== null) {
        out.append(el("div", { className: "hint", style: "margin-top:4px", text: `落差列 = 权益收益率 − 盲盘等权全窗收益（${blindDays} 个对照日；展示派生——排序仍按权益；榜行窗末定价配全窗基线，与总览差值卡「同期截断」口径各配各窗；榜行权益按最新行情定价，总览「你的盈亏」按你的游戏日定价——两处口径有意不同，均如实标注）` }));
      }
      if (settled && rep && nBots > 0) {
        out.append(el("div", { className: "hint", style: "margin-top:4px", text: "「影」= AI 对手影子行——按权益穿插对照，不计入定版名次/段位/奖牌（GP-06 定版池排除 bot）" }));
      }
    } catch (e) {
      out.textContent = "";
      out.append(el("div", { className: "empty", text: `排行榜不可得：${errText(e)}` }));
    }
    lbBtn.textContent = "⟳ 刷新排行榜";
  });
  lbBtn.click();   // 进面板自动加载（门面语义——点「排行」即见名单 ⛔ 先见空表+按钮）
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
  const reopenBtn = el("button", { text: "续开下一季", className: "btn" });   // B272/D276（GP-05）
  const row1 = el("div", { className: "row", style: "margin-top:10px;gap:10px;flex-wrap:wrap" });
  row1.append(el("span", { className: "hint", text: "赛季 sid：" }), sidIn, stRefreshBtn);
  const evChk = el("input", { attrs: { type: "checkbox", id: "open-events" } }) as HTMLInputElement;
  const evLbl = el("label", { className: "hint", attrs: { for: "open-events" },
    text: "启用市场事件（黑天鹅/题材潮——推进时随机揭晓，opt-in 仅作用于本次开赛的新季）" });
  const evRow = el("div", { className: "row", style: "margin-top:8px;gap:8px;align-items:center" });
  evRow.append(evChk, evLbl);
  const rowOps = el("div", { className: "row", style: "margin-top:8px;gap:10px;flex-wrap:wrap" });
  rowOps.append(openBtn, settleAllBtn, settleOneBtn, archiveBtn, reopenBtn);
  // 危险操作折叠区（B187/LF-UX-02）：批量结算 = RUNNING→SETTLED 终态定版（此后
  // 本季交易/推进/结算全闸拒）——玩家一次误点即毁掉整个赛季进度；按钮存在本身
  // 即诱导 ⇒ 默认折叠 + 危险视觉隔离；展开后仍有确认弹窗二道闸。
  const adminBox = el("details", { attrs: { style: "margin-top:8px;border:1px solid var(--warn);border-radius:var(--radius);padding:8px 12px" } });
  adminBox.append(el("summary", { text: "⚠ 赛季管理操作（开赛 / 结算 / 归档 / 续开——需管理口令，不可逆）", attrs: { style: "cursor:pointer;color:var(--warn)" } }));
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
    openBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖（finally 复位 ⛔ 异常卡死）
    try {
      const r = await api.openSeason(curSid(), { eventsEnabled: evChk.checked });
      toast(`开赛完成：${r.status}（${r.idempotent ? "此前已开赛，未重复操作" : `新赛季开始了${evChk.checked ? "——市场事件已启用" : ""}`}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`开赛被拒：${errText(e)}`, "err", 4200); }
    finally { openBtn.disabled = false; openBtn.textContent = "开赛"; }
  });

  settleAllBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认批量结算（赛季收口）？",
      "settle 批量全员：该季全部账户跑完整结算管线（计息/强平）→ RUNNING→SETTLED 终态 → 战绩定版落表（名次/段位/奖牌——此后本季交易/推进/结算全闸拒）。重复批量结算利息重复计提如实。是否继续？")) return;
    settleAllBtn.textContent = "结算中…";
    settleAllBtn.disabled = true;   // B237/FE-02（D243）：in-flight 防抖——批量结算重复计息面（finally 复位）
    try {
      const r = await api.settle({}, undefined, curSid());
      showSettle(r, `批量结算结果（${curSid()}）`);
      toast("批量结算完成——赛季已收口（SETTLED + 定版落表）", "ok");
      await refreshStatus();
      await refreshSeasons();
      mtAcctChanged();   // B212/D219：批量结算全玩家净值演化——HUD/twin/数据面板随动
    } catch (e) { toast(`结算失败：${errText(e)}`, "err", 5200); }
    finally { settleAllBtn.disabled = false; settleAllBtn.textContent = "批量结算·赛季收口"; }
  });

  settleOneBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    const pid = getPlayerId();
    if (!pid) { toast("未设当前玩家——先在「玩家」段注册/切换", "err", 4200); return; }
    if (!PLAYER_RE_FRONTEND.test(pid)) { toast("当前玩家 id 格式不对", "err"); return; }
    if (!await confirmModal(`确认单结算玩家 ${pid}？`,
      "单结算：只结算你这一份，赛季继续进行（其他玩家不受影响）；整季关闭走「批量结算·赛季收口」。是否继续？", false)) return;
    settleOneBtn.textContent = "结算中…";
    settleOneBtn.disabled = true;   // B237/FE-02（D243）：in-flight 防抖（finally 复位）
    try {
      const r = await api.settle({}, pid, curSid());
      showSettle(r, `单结算结果（${pid}——RUNNING 维持）`);
      toast(`单结算完成：${pid}（RUNNING 维持）`, "ok");
      mtAcctChanged();   // B237/FE-01（D243）：单结算成功 → 派发——计息/演化净值后 HUD/twin/懒加载面板随动（B212 六派发点外第七条漏网路径收口）
    } catch (e) { toast(`单结算失败：${errText(e)}`, "err", 5200); }
    finally { settleOneBtn.disabled = false; settleOneBtn.textContent = "单结算当前玩家"; }
  });

  archiveBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认归档该赛季？",
      "archive：仅 SETTLED 可归档；SETTLED → ARCHIVED 终态——此后写面全闸拒（历史只读可查）。是否继续？")) return;
    archiveBtn.textContent = "…";
    archiveBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖（finally 复位 ⛔ 异常卡死）
    try {
      const r = await api.archiveSeason(curSid());
      toast(`归档完成：${r.status}（${r.idempotent ? "此前已归档，未重复操作" : "已归档"}）`, "ok");
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`归档被拒：${errText(e)}`, "err", 4200); }
    finally { archiveBtn.disabled = false; archiveBtn.textContent = "归档"; }
  });

  // B272/D276（GP-05 回流链）：续开下一季——POST /season/{sid}/reopen（D182
  // 服务端就绪——此前前端零接线）；老季仅 SETTLED/ARCHIVED 可续开（服务端闸
  // 拒面如实透传）；成功后 settleOut 出结果卡 + 「进入新赛季」跳转钮
  // （switchSeason 保参换季——总览回流卡同源）。
  reopenBtn.addEventListener("click", async () => {
    if (!needSecret() || !needSid()) return;
    if (!await confirmModal("确认续开下一季？",
      "续开：本季定版战绩保留可查，下一季自动开赛并批量承接本季真玩家（初始资金重新发放；系统对手不承接，新赛季可重新种）。是否继续？")) return;
    reopenBtn.textContent = "…";
    reopenBtn.disabled = true;
    try {
      const r = await api.reopenSeason(curSid());
      toast(`续开完成：${r.old_season_id} → ${r.new_season_id}（承接 ${r.carried_over.length} 位玩家${r.idempotent ? "——此前已续开，未重复操作" : ""}）`, "ok");
      settleOut.textContent = "";
      settleOut.append(el("div", { className: "card-k", text: `续开结果（${r.old_season_id} → ${r.new_season_id}）` }));
      settleOut.append(el("div", { className: "hint", style: "margin-top:8px", text: r.carried_over.length
        ? `已承接玩家：${r.carried_over.join("、")}（初始资金重新发放）`
        : "无玩家承接（或此前已承接）" }));
      const goNew = el("button", { text: `进入新赛季 ${r.new_season_id} →`, className: "btn", attrs: { style: "margin-top:8px" } });
      goNew.addEventListener("click", () => switchSeason(r.new_season_id));
      settleOut.append(goNew);
      await refreshStatus();
      await refreshSeasons();
    } catch (e) { toast(`续开被拒：${errText(e)}`, "err", 5200); }
    finally { reopenBtn.disabled = false; reopenBtn.textContent = "续开下一季"; }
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
    playerChip.textContent = isGuestPlayer()
      ? `当前玩家：${pid}（游客·本次会话）`
      : (pid ? `当前玩家：${pid}` : "当前玩家：未选择（正在用公共演示账户）");   // B279/W12 刀②：共享语义统一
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
  // B206/W9：入季确认卡宿主——join 成功即插卡（S.joinConfirm 模块态驱动，mt:joined
  // 重建后 renderConsole 复渲——反馈在屏 ⛔ 只在 toast 里）。
  const joinCardHost = el("div", { className: "col" });
  const rosterLine = el("div", { className: "hint", style: "margin-top:6px", text: "入季名单：—" });
  host.append(row2, row3, row4, joinCardHost, rosterLine);
  function renderJoinCard(): void {
    joinCardHost.textContent = "";
    if (!S.joinConfirm || S.joinConfirm.sid !== curSid()) return;
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--ok);margin-top:10px" } });
    c.append(el("div", { className: "card-k", text: "✅ 入季成功" }));
    c.append(el("div", { attrs: { style: "margin-top:4px" }, text: S.joinConfirm.idempotent
      ? `${S.joinConfirm.pid} 此前已入季——初始资金未重复发放`
      : `${S.joinConfirm.pid} 已入季 ${S.joinConfirm.sid}——初始资金 ${S.joinConfirm.cash ?? "1,000,000"} 已到账` }));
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
    if (!pid) { setPlayerId(""); syncPlayerChip(); toast("已清空当前玩家——现在用的是公共演示账户", "info"); return; }   // B279/W12 刀②：共享语义统一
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
      S.joinConfirm = { sid: curSid(), pid, cash: r.cash ?? null, idempotent: r.idempotent };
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
  // B222/W14：十列列头 title 悬停人话（运维仪表盘→玩家可读——列名零变化，只加解释）
  const headCells: Array<[string, string]> = [
    ["状态", "灯 = 该源最新数据距读数时刻的新旧（天数规则见表下说明）"],
    ["源", "数据源 id（pipeline 标识）"],
    ["盘", "LIVE = 真实盘 / SYNTH = 模拟盘"],
    ["条数", "该源该盘的 bar（K 线）总条数"],
    ["标的数", "该源该盘覆盖的标的数量"],
    ["min ts", "库内最早数据时间戳"],
    ["max ts", "库内最新数据时间戳——行情页/交易页看到的行情就停在这里"],
    ["FRESH", "新鲜分组的 bar 条数"],
    ["DELAYED", "滞后分组的 bar 条数"],
    ["STALE", "过期分组的 bar 条数"],
  ];
  for (const [label, title] of headCells) th.append(el("th", { text: label, attrs: { title } }));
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
  // B222/W14（D228）：三灯玩家影响图例 + 与你何干——「滞后」徽章影响解释（滞后不是故障，
  // 是免费数据源的正常状态）；公平句 = 同季同库，灯色只影响行情新旧 ⛔ 公平。
  const impact = el("div", { className: "hint", style: "margin-top:12px" });
  impact.append(el("div", { text: "灯色对你的影响：" }));
  const impactRows: Array<[string, string, string]> = [
    ["light light-green", "新鲜", "行情接近真实世界此刻——盘面所见即较新的市场"],
    ["light light-yellow", "滞后", "行情快照停在较早的日期——交易与结算仍以库内数据为准，游戏内自洽"],
    ["light light-red", "过期", "该源长期未更新——依赖它的盘面可能停在旧日期（免费数据源的常态，非故障）"],
  ];
  for (const [cls, label, why] of impactRows) {
    const r = el("div", { style: "margin-top:4px" });
    r.append(el("span", { className: cls, text: label }), el("span", { text: " " + why }));
    impact.append(r);
  }
  impact.append(el("div", { style: "margin-top:8px", text: "与你何干：同一赛季所有玩家吃同一份数据库——灯色只影响你看到的行情新旧，不影响公平；你的下单、持仓、结算一律以库内数据为准。" }));
  host.append(impact);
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
    <li><b>先玩</b>：直接到「交易」页用你会话专属的游客账户买一单（信号日默认库内最新可行日 ⇒ 次日 open 成交——前视防线）——零配置零注册。</li>
    <li><b>保留战绩</b>：到「我的 → 账号」注册/登录（玩家操作免管理口令）；管理面（开赛/结算/归档）才需在「管理区 → 游戏主控台」输入管理口令（与后端一致——仅存本会话内存）。</li>
    <li><b>看落差</b>：在「赛季总览 → 盲盘揭示」观察全池聚均线，结算/排名在「排行」——申报值与官方重算对拍会告诉你<b>手抖在哪</b>。</li>
  </ol>
  <h3 style="font-size:15px">术语速查（路人友好——看不懂的词都在这）</h3>
  <details style="margin-top:6px"><summary style="cursor:pointer;font-size:13px">点开看术语表</summary>
  <div class="hint" style="font-size:12.5px;line-height:2">
  <b>信号日 / 次日成交</b>：你下单那天选的日子是「信号日」，实际按<b>它的下一个交易日开盘价</b>成交（T+1 制度——防偷看未来价格）。<br>
  <b>盲盘 BLIND</b>：真实历史行情换上随机代号和马甲（B-0001 这类）——你看不出它是哪只股票，排行榜分位只认它的成绩。<br>
  <b>等权指数 / 对照日</b>：把一个盘里所有股票的每日收益等权平均，再从首日 100 起链式累乘——三条曲线放一起看三盘走势分离（新进/退出标的不污染指数水平；展示派生，不进成绩）。<br>
  <b>维持担保比例 / 强平线</b>：净值 ÷ 负债。跌破 <b>0.30</b> 触发强平报警，赛季结算时自动卖出持仓还债。<br>
  <b>盲池分位</b>：你的策略成绩在全体盲盘随机策略池里排第几（平台重算，非自报）。<br>
  <b>试验计数 N / Deflated Sharpe / PBO</b>：平台会记录你试了几次模型（N——回测/实验各计一次，成绩相关页面可见），帮你警惕「多试几次总有一次好看」的运气分；目前的正式成绩（名次/段位/奖牌）按净值定版，N 只作展示、暂不折算成绩。<br>
  <b>揭示日程</b>：盲盘 K 线按交易日逐日解锁——到日子才能「开箱」看当天真容（确定性调度——提前偷看不可能）。<br>
  <b>管理口令</b>：开赛/结算/归档这类管理员操作的密码——在「管理区 · 游戏主控台」输入；玩家日常游玩不需要它。
  </div></details>
  <h3 style="font-size:15px">想上模型？两档工作台</h3>
  <p class="hint" style="font-size:13px;line-height:1.9;max-width:860px">
  • <b>策略工作台</b>：不写代码——下拉选算子自动搭树（结构生成器）一键回测，也可直接编辑 JSON 算子树（15 个白名单算子，根必须 top_k——确定性、防走私）。<br>
  • <b>ML 实验室</b>：在浏览器里写 Python（numpy/sklearn 可用）训模型——模型只输出信号（目标仓位），<b>正式成绩只认服务端权威重跑</b>；数据集里埋了中性名陷阱列，误用即未来信息、成绩作废。配套问答见「教程」知识角（选修）。</p>
  <details style="margin-top:10px"><summary style="cursor:pointer;font-size:13px">设计出处（工程文档索引）</summary>
  <p class="hint" style="font-size:12px">玩法（docs/02）· 撮合与成本（docs/06）· 防过拟合（docs/07）· 治理（work/00）；不变量 I1–I6 在 work/01。</p></details>
  <details style="margin-top:14px"><summary style="cursor:pointer;font-size:13px">开发者附录（面板 ↔ 服务端端点对照——B184 按钮文案已去路径，技术细节在此）</summary>
  <div class="hint" style="font-size:12px;line-height:2">
  交易台：下单/推进 = <code>POST /season/{sid}/trade/(buy|sell)/advance</code> · 账户 = <code>GET /season/{sid}/account</code> · 借贷 = <code>POST /season/{sid}/loan/(borrow|repay)</code><br>   <!-- B238/NC-06（D244）：S.loan 泄漏清扫——B219 机械改名第二处漏网（真实路径 api.ts loan 端点无 S. 前缀） -->
  赛季结算面板：盲池分位 = <code>POST /season/{sid}/rank</code> · 结算 = <code>POST /season/{sid}/settle</code>（单结算带 player_id）<br>
  主控台：注册玩家 = <code>POST /player/register</code> · 入季 = <code>POST /season/{sid}/join</code> · 开赛/结算/归档 = <code>POST /season/{sid}/(open|settle|archive)</code> · 种 AI 对手 = <code>POST /season/{sid}/bots</code> · 状态/名单 = <code>GET /season/{sid}/(status|players)</code> · 排行榜/成绩单 = <code>GET /season/{sid}/(leaderboard|report)</code> · 历史赛季 = <code>GET /seasons</code> · 玩家档案 = <code>GET /player/{pid}</code><br>
  工作台：T1 回测 = <code>POST /season/{sid}/backtest</code> · ML 数据集/实验 = <code>GET|POST /season/{sid}/ml/(dataset|experiment)</code><br>
  账号 = <code>POST /auth/(register|login|logout)</code> + <code>GET /auth/me</code> · 教学任务链 = <code>GET /teaching/quest/{sid}/{pid}</code> · 数据健康 = <code>GET /data/health</code><br>
  「管理口令」即请求头 <code>X-Server-Secret</code>；玩家登录态 = <code>X-Auth-Token</code>。完整路由表见服务端根路由 <code>GET /</code> 与 docs/01 §5。
  </div></details>
  `;
}


// ============================================================
// P3 数据健康（B167——差距③序二刀二；docs/02 §七 屏 3「数据健康页」（M1——「第 3 屏 M1 就要有」））
// ============================================================
// 状态灯展示派生规则（⛔ 服务端口径——max_ts 距 generated_at 日历日数）：
// ≤7 = 绿（EOD 周末+假日容差）/ ≤30 = 黄 / >30 = 红——规则显式标注 ⛔ 藏起来。
const LIGHT_DAYS_GREEN = 7;

const LIGHT_DAYS_YELLOW = 30;

