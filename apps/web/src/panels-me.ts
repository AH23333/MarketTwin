// src/panels-me.ts —— 「我的」页簇：账户/两融/账号（D196 登录体系）——B219 拆分批自 panels.ts 迁出。

import { api, SRC, SEASON, getPlayerId, setPlayerId, getAuthToken, setAuthToken, ensurePlayerContext } from "./api.js";
import { errText } from "./copy.js";
import { el, fmt, toast, BORROW_LIMIT_FRONTEND, MARGIN_CALL_RATIO_FRONTEND } from "./ui.js";
import type { AuthMeView, AttributionView } from "./types.js";
// B254/T-06（卷 24 L-03）：持仓只读态——共用状态源单源（卷 25 雷④）
import { S, ensureQuotes, ensureSnapshot, panelShell, card, numCard, fileOnlyBadge, emptyRow, playerBadge, mtAcctChanged, posPnl, symSeries, PLAYER_RE_FRONTEND, USERNAME_RE_FRONTEND, syncSeasonStatus, SEASON_SETTLED } from "./panels-core.js";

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
      el("p", { className: "hint", text: "本地文件模式无账户数据拷贝——从服务端打开（?src=api&port=NNNN）后可读。" }));
    host.append(g);
    return;
  }
  host.append(playerBadge());   // D178（B157）：玩家上下文贯穿徽章
  try {
    S.acct = await api.account();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
    const s = await ensureSnapshot();
    const cards = el("div", { className: "cards" });
    cards.append(numCard("现金", +S.acct.cash), numCard("净值", +S.acct.equity));   // D246/NC-04：净值 = equity（nav − 负债）
    cards.append(numCard("负债合计", +S.acct.loan_principal + +S.acct.loan_interest_accrued, 2,
      `本金 ${fmt.money(S.acct.loan_principal)} + 应计息 ${fmt.money(S.acct.loan_interest_accrued)}`));
    const ratio = S.acct.margin_ratio === null ? null : Number(S.acct.margin_ratio);
    cards.append(card("维持担保比例", ratio === null ? "无负债" : ratio.toFixed(2),
      ratio === null ? "" : ratio < MARGIN_CALL_RATIO_FRONTEND ? "⚠ 低于强平线，settle 自动强平" : `强平线 ${MARGIN_CALL_RATIO_FRONTEND}`));
    cards.append(card("赛季", s.season_id, `盲窗口 ${s.reveal_schedule.length} 交易日 · ${symSeries.size} 只`));
    host.append(cards);

    // B205/D211①（目检咬出）：本表 posPnl 消费前必喂缓存——原不喂 ⇒ ⟳ 在账户页
    // 后缓存空转，三列恒「—」（与交易台 renderSide 同族缺口，两表渲染路径共建单源）。
    await ensureQuotes();
    // B254/T-06（卷 24 L-03）：只读态（已放榜赛季）——「可卖」列灰化 + 表头注记：
    // 数字对（引擎记账）但闸门已关卖不了，裸数字语义误导。settled 消费共用状态源
    // （panels-core syncSeasonStatus——只读横幅/总览同源 ⛔ 第二套现读）。
    await syncSeasonStatus();
    const ro = SEASON_SETTLED;
    // 持仓表 + 挂单表复用交易台逻辑（简化：直接内联表）
    const wrap = el("div", { className: "tbl-wrap", style: "margin-top:18px" });
    const tb = el("table");
    const thead = el("thead");
    const h = el("tr");
    // B187（LF-UX-07）：原列名「市值(成本)」实为 cost_basis × qty（成本合计）——
    // 「市值」误导玩家按市价理解（触碰口径诚实纪律）；/account 无现价字段 ⇒
    // 如实标「成本合计」，盈亏到行情/结算面看。
    for (const t of ["股票代码", "数量", ro ? "可卖（赛季已放榜——持仓仅供回看）" : "可卖", "成本", "成本合计", "现价", "市值", "盈亏"]) h.append(el("th", { text: t }));
    thead.append(h);
    const tbody = el("tbody");
    for (const p of S.acct.positions) {
      const tr = el("tr");
      const avail = p.avail_qty ?? p.qty;   // B226/G-04：/account additive avail_qty（T+1 真值服务端现读）——?? 兜底旧响应缺键面
      const locked = avail < p.qty;
      const pn = posPnl(p);   // B205/C15：与交易台同源缓存
      const pnlCls = pn === null || !Number.isFinite(pn.pnl) ? "" : pn.pnl >= 0 ? " up" : " down";
      tr.append(el("td", { className: "mono", text: p.symbol_id }),
        el("td", { className: "mono", text: fmt.int(p.qty) }),
        el("td", { className: `mono ${locked ? "down" : ""}`, style: ro ? "opacity:0.55" : "", text: `${fmt.int(avail)}${locked ? " 🔒" : ""}` }),
        el("td", { className: "mono", text: fmt.money(p.cost_basis) }),
        el("td", { className: "mono", text: fmt.money(+p.cost_basis * p.qty) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.price) }),
        el("td", { className: "mono", text: pn === null ? "—" : fmt.money(pn.mv) }),
        el("td", { className: `mono${pnlCls}`, text: pn !== null && Number.isFinite(pn.pnl) ? (pn.pnl >= 0 ? "+" : "") + fmt.money(pn.pnl) : "—" }));
      tbody.append(tr);
    }
    if (!S.acct.positions.length) tbody.append(emptyRow("零持仓——去「交易台」下第一单"));
    tb.append(thead, tbody);
    wrap.append(tb);
    host.append(wrap);
    const hint = el("div", { className: "hint", style: "margin-top:10px", text: "持仓代码与「交易台」一致；盲盘代号见「双盘行情」「盲盘揭示」。现价/市值/盈亏按最新收盘快照派生（展示派生——净值以服务端为准）；「成本合计」按买入成本计。当日买入（T+1）锁定的部分次日可卖。" });
    host.append(hint);
  } catch (e) {
    host.append(el("div", { className: "empty", text: `账户读取失败：${errText(e)}` }));
  }
  // B271/D275（GP-01 归因上桌）：行为诊断卡——独立数据面独立容错
  // （归因接口失败 ⛔ 连坐账户主面——一源炸全屏炸反面）。
  await renderDiagnosis(host);
}

// 行为诊断卡（B271/D275）：成本瀑布 + 行为指标——服务端归因面单源消费
// （九费层对账 + 处置效应/换手 + 学术基准对照人话）；空季显式空态
// （⛔ 假零指标）；玩家面文案人话（禁词闸纪律）。
async function renderDiagnosis(host: HTMLElement): Promise<void> {
  let at: AttributionView;
  try {
    at = await api.attribution();
  } catch (e) {
    host.append(el("div", { className: "hint", style: "margin-top:10px", text: `行为诊断暂不可读：${errText(e)}` }));
    return;
  }
  const box = el("div", { className: "card", style: "margin-top:14px" });
  box.append(el("div", { className: "card-k", text: "行为诊断" }));
  if (at.empty || !at.waterfall || !at.behavior) {
    box.append(el("p", { className: "hint", text: "本季还没有成交——下第一单后，这里会逐笔算出你的交易成本与买卖行为画像。" }));
    host.append(box);
    return;
  }
  const wf = at.waterfall;
  const bh = at.behavior;
  // 成本瀑布九层表（合计 = 九层和；尾差 = 分位四舍五入累积——单列 ⛔ 藏进合计）
  const LAYER_NAMES: Array<[string, string]> = [
    ["stamp_tax", "印花税"], ["commission", "佣金"], ["transfer_fee", "过户费"],
    ["handling_fee", "手续费"], ["regulatory_fee", "监管费"], ["sec_fee", "证监费"],
    ["finra_taf", "交易活动费"], ["spread_cost", "价差成本"], ["impact_cost", "冲击成本"],
  ];
  const t = el("table", { className: "mono" });
  const thead = el("thead");
  const hr = el("tr");
  hr.append(el("th", { text: "费用层" }), el("th", { text: "金额" }));
  thead.append(hr);
  const tbody = el("tbody");
  for (const [k, name] of LAYER_NAMES) {
    const tr = el("tr");
    tr.append(el("td", { text: name }),
      el("td", { className: "mono", text: fmt.money(wf.layers[k] ?? "0") }));
    tbody.append(tr);
  }
  const sumRow = el("tr");
  sumRow.append(el("td", { text: "九层合计" }),
    el("td", { className: "mono", text: fmt.money(wf.layers_sum) }));
  tbody.append(sumRow);
  const resRow = el("tr");
  resRow.append(el("td", { text: "分位尾差" }),
    el("td", { className: "mono", text: fmt.money(wf.rounding_residual) }));
  tbody.append(resRow);
  const totRow = el("tr");
  totRow.append(el("td", { text: "成本总计" }),
    el("td", { className: "mono", text: fmt.money(wf.total) }));
  tbody.append(totRow);
  t.append(thead, tbody);
  const wfWrap = el("div", { className: "tbl-wrap" });
  wfWrap.append(t);
  box.append(el("p", { className: "hint", text: "本季成交成本逐层拆解（分）——分位尾差是逐笔四舍五入的累积，单列显示不藏进合计。" }),
    wfWrap);
  // 行为指标（处置效应/换手——学术基准对照人话）
  const pctOf = (v: string | null, digits = 1): string =>
    v === null ? "—" : `${(Number(v) * 100).toFixed(digits)}%`;
  const b = el("table", { className: "mono", style: "margin-top:12px" });
  const bh2 = el("thead");
  const bhr = el("tr");
  bhr.append(el("th", { text: "行为指标" }), el("th", { text: "你的值" }), el("th", { text: "对照" }));
  bh2.append(bhr);
  const bb = el("tbody");
  const rowOf = (label: string, mine: string, ref: string) => {
    const tr = el("tr");
    tr.append(el("td", { text: label }),
      el("td", { className: "mono", text: mine }),
      el("td", { className: "hint", text: ref }));
    bb.append(tr);
  };
  rowOf("年化换手", pctOf(bh.turnover_annual),
    bh.flags.over_bno_turnover ? "高于美国家庭平均（75%）" : "美国家庭平均约 75%");
  rowOf("盈利实现倾向", pctOf(bh.pgr),
    bh.flags.pgr_above_odean ? "高于 Odean（1998）样本（14.8%）" : "Odean（1998）样本约 14.8%");
  rowOf("亏损实现倾向", pctOf(bh.plr),
    bh.flags.plr_above_odean ? "高于 Odean（1998）样本（9.8%）" : "Odean（1998）样本约 9.8%");
  rowOf("已实现盈/亏笔数", `${fmt.int(bh.realized_gains)} / ${fmt.int(bh.realized_losses)}`,
    "按买入/卖出单判定");
  rowOf("账面盈/亏持仓", `${fmt.int(bh.paper_gains)} / ${fmt.int(bh.paper_losses)}`,
    "按最新收盘对买入成本");
  b.append(bh2, bb);
  const bhWrap = el("div", { className: "tbl-wrap" });
  bhWrap.append(b);
  box.append(el("p", { className: "hint", style: "margin-top:10px", text: "买卖行为画像：「盈利实现倾向」高 = 赚一点就卖（让利润奔跑的反面）；「亏损实现倾向」高 = 亏了不肯卖、急于割肉两头摇摆都要警惕；对照数字来自行为金融经典论文的大样本统计，供参照不是及格线。" }),
    bhWrap);
  box.append(el("p", { className: "hint", style: "margin-top:8px", text: `口径：统计本季的 ${fmt.int(at.trades)} 笔成交（市价即时成交 + 挂单到期成交）；行为倾向只按买入/卖出单计算（融券另计）。` }));
  host.append(box);
}


// ============================================================
// P4 贷款
// ============================================================
export async function renderLoan(host: HTMLElement): Promise<void> {
  host.textContent = "";
  S.loanHostRef = host;   // 自存 host——doLoan 成功后 renderLoanHost 回刷本面板（B111 修错接线）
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
    S.loan = await api.loan();   // pid 缺省 = getPlayerId()（api 层贯穿——D178）
  } catch (e) {
    host.append(el("div", { className: "empty", text: `贷款状态读取失败：${errText(e)}` }));
    return;
  }
  const principal = Number(S.loan.loan_principal);
  const pct = Math.min(100, (principal / BORROW_LIMIT_FRONTEND) * 100);
  const cards = el("div", { className: "cards" });
  cards.append(
    numCard("未偿本金", principal),
    numCard("应计利息", Number(S.loan.interest_accrued), 2, "结算时一次计提——持有期间为 0 属正常"),
    card("日息率", S.loan.daily_rate, "单利只对本金——结算时按单日一次计提"),
    card("额度进度", `${pct.toFixed(1)}%`, `上限 ${fmt.money(BORROW_LIMIT_FRONTEND)}`),
  );
  host.append(cards);
  const bar = el("div", { className: "bar" + (pct > 85 ? " danger" : ""), attrs: { style: "margin-top:14px" } });
  bar.append(el("i", { attrs: { style: `width:${pct.toFixed(2)}%` } }));
  host.append(bar);
  host.append(el("div", { className: "hint", attrs: { style: "margin-top:6px" }, text: `最近记账 ${S.loan.updated_at ?? "（实时）"}` }));

  const row = el("div", { className: "row", attrs: { style: "margin-top:18px", id: "loan-row" } });
  const amt = el("input", { attrs: { placeholder: "金额（1,000 起——服务端显式拒绝）", inputmode: "decimal", style: "max-width:240px", id: "loan-amt" } }) as HTMLInputElement;
  const bBtn = el("button", { text: "借入", className: "btn btn-buy" });
  const rBtn = el("button", { text: "还款（利息优先）", className: "btn btn-sell" });
  const st = el("div", { className: "status-line" });
  bBtn.addEventListener("click", () => void doLoan("borrow", amt, st, bBtn, rBtn));
  rBtn.addEventListener("click", () => void doLoan("repay", amt, st, bBtn, rBtn));
  row.append(amt, bBtn, rBtn);
  host.append(row, st);
}


async function doLoan(kind: "borrow" | "repay", amt: HTMLInputElement, st: HTMLElement, bBtn: HTMLButtonElement, rBtn: HTMLButtonElement): Promise<void> {
  st.textContent = "…";
  bBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖——借还双钮同禁（finally 复位 ⛔ 异常卡死）
  rBtn.disabled = true;
  try {
    const r = kind === "borrow" ? await api.borrow(amt.value) : await api.repay(amt.value);
    st.textContent = `✓ ${kind} cash=${fmt.money(r.cash)} 本金=${fmt.money(r.loan_principal)} 应计=${fmt.money(r.interest_accrued)}`;
    toast(kind === "borrow" ? "借入成功——现金已联动" : "还款成功——利息优先", "ok");
    await renderLoanHost();
    mtAcctChanged();   // B212/D219：借还后现金/负债变——HUD/twin/数据面板随动（走查实锤：HUD 旧值）
  } catch (e) { st.textContent = `操作失败：${errText(e)}`; }
  finally { bBtn.disabled = false; rBtn.disabled = false; }
}

async function renderLoanHost(): Promise<void> {
  if (S.loanHostRef) await renderLoan(S.loanHostRef);
}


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
    card("当前玩家", getPlayerId() || "未选择（正在用公共演示账户）", "本机记住（7 天）——档案旁「以此身份游戏」可切换"));   // B279/W12 刀②：共享语义统一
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

