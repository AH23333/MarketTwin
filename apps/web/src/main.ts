// src/main.ts —— 应用装配入口。
// D68 数据源参数化、D100/D106 secret 内存态、⛔ 假接线纪律照旧；
// B087 前端体验刀：面板渲染编排、数据预检、主题即时换肤。

// 模块内扩展全局 Window 需 declare global 块（无 global 前缀的 interface 只在模块作用域生效）
declare global {
  interface Window { MarketTwin?: Record<string, unknown>; }
}

import { SRC, PORT, SEASON, api, getAuthToken, setAuthToken, ensurePlayerContext, ensureGuestContext, setPlayerId, getPlayerId, isGuestPlayer, resolveSeason } from "./api.js";
import type { TutorialQuest } from "./types.js";
import { errText } from "./copy.js";
import { el, fmt, toast, destroyAllCharts, repaintCharts } from "./ui.js";
import { spotlightShow, spotlightClear } from "./spotlight.js";
import { applyTheme, getTheme, wireThemeSeg } from "./theme.js";
import { isMuted, toggleMuted } from "./audio.js";
import { seedAchievements } from "./awards.js";
import {
  renderMarket, renderTrade, renderAccount, renderLoan, refreshTwin, renderOverview,
  renderReveal, renderTeaching, renderSettle, renderLeaderboard, renderManual, renderBacktest, renderML, renderGameConsole, renderHealth, renderAuth, helpHTML, seasonLabel,
  resetPanelsCache, USERNAME_RE_FRONTEND,
} from "./panels.js";
import { seasonQuarterEnd, MT_ACCT_CHANGED, syncSeasonStatus, SEASON_SETTLED, SEASON_SETTLED_LABEL, MT_SEASON_STATUS } from "./panels-core.js";   // B221/C5：季末派生单源（B253/T-07 自本文件迁居 panels-core——放榜横幅同源消费）+ B238/NC-07（D244）：acct 事件名常量单源 + B254/T-06（卷 24）：只读横幅状态源/事件单源（雷④——各视图共用）

// ============================================================
// boot：预检 + 装配
// ============================================================
async function boot(): Promise<void> {
  // D200（B195/D14 选项 c）：api 模式缺省赛季服务端权威解析——先于一切数据读
  // （chipWire 首屏/快照预检/引导轨全在解析后；显式 ?season= / file 模式直通）。
  await resolveSeason();
  window.MarketTwin = { SRC, PORT, SEASON };   // 解析后终态快照（模块尾加载期同名赋值 = api 模式空串初值）
  void seedAchievements();   // B210/C11：老玩家成就已见集播种（静默 ⛔ 老成就假庆祝——首次 B210 升级面）
  chipWire();
  themeWire();
  panelWire();
  wireTabsOverflow();   // B207/W8：tab 条溢出右缘渐隐——滚到尾淡出（at-end）
  seasonStatusWire();   // B254/T-06：只读横幅事件接线（先接线后首刷——⛔ 漏事件窗口）
  entryGate();                 // B189 开局页（外壳批一）：标题页先行——不阻塞后台预检/首屏渲染
  await preflight();
  await renderActive();        // 缺省 = market
  syncChip();                  // 快照已加载——chip 终态（seasonLabel · src，B111 去 1.5s 盲等变脸）
  void refreshHud();           // B202/C16：HUD 首刷（boot）
  void syncSeasonStatus();     // B254/T-06：只读横幅状态源首刷（事件驱动 paintReadonlyBanner）
  maybeCoach();                // B177 新手引导：情境化 coach（api 欢迎语已让位 B189 开局页——⛔ 双弹）
}

// ---------- 新手引导（B177 整个重做：先玩后注册 + 情境化一次性 coach mark） ----------
// 取代 B174 四步弹墙（部署说明书式引导——用户判「这不是游戏该有的引导」）。
// 纪律：玩家面文案 ⛔ 内部决策编号（D/B/G）——账本语言不是玩家语言；
// 首访零弹墙直落可玩（公共演示账户先玩），注册在首单成交后按需出现。

const coachSeen = (key: string): boolean => {
  try { return localStorage.getItem(`mt.coach.${key}`) === "1"; }
  catch { return true; }   // file:// 沙箱不可存 ⇒ 视为已看（⛔ 每次刷新重弹）
};

function coachMark(key: string, msg: string, ms = 5600): void {
  if (coachSeen(key)) return;
  try { localStorage.setItem(`mt.coach.${key}`, "1"); } catch { /* 同上 */ }
  toast(msg, "info", ms);
}

function maybeCoach(): void {
  // 首访欢迎（一次）：file = 只读说明（api 模式欢迎语由 B189 开局页承载——移除此处 ⛔ 双弹，
  // B183 路人走查教训：两 toast 叠加互抢注意力）
  if (SRC !== "api") {
    coachMark("welcome",
      "当前为本地文件模式（只读快照——行情可看、交互禁用）——本地起服后以 ?src=api&port=NNNN 打开即可实盘");
  }
  // 首单成交 → 注册引导（先玩后注册：panels.ts 成功回执派 mt:first-fill，此处一次性接）
  window.addEventListener("mt:first-fill", () => {
    guestFilled = true;   // B196/D201：本会话服务端成交回执（游客步①点亮——服务端事实）
    receiptGraceUntil = performance.now() + 3200;   // G-03：回执 3 秒独占窗开（窗内 spotlight 让位）
    // B197/F2：reg-nudge 受众 = 游客（先玩后注册）——已登录玩家本就保有档案战绩，
    // 再弹「去注册」即受众错（B197 注册玩家走查实锤）；其毕业指路由 refreshGuide 毕业分支承接。
    if (!getAuthToken()) {
      // B279/W12 刀①：旧句以「保留战绩」为由劝注册，读作「注册可保留这笔试玩
      // 战绩」——实况：公共演示账户的操作不带入新档案（B270 教学事实）⇒ 承诺诚实化。
      coachMark("reg-nudge",
        "第一单成交！注册即得专属战绩档案（游客账户的操作不带入）：到「我的·账号」注册，再入季领 100 万初始资金", 7000);
    }
    void refreshGuide();   // B194：成交即重查引导轨（第一单点亮服务端事实即时反映 ⛔ 等切页）——轨文本即时、spotlight 由让位门拦
    // B255/R-06 后半（卷 23 修法②）：t=3.3s 接力抢滚根除——回执仍可见 ⇒ 推迟接力
    //（回执出视口/玩家首次交互先到者），⛔ refreshGuide 原样抢滚复辟（t=4s scrollY 398→0 实锤）。
    window.setTimeout(() => {
      if (guideDismissed) return;
      if (receiptInView()) { armGuideRelay(); return; }   // 回执可见期语义（修法③）——3.2s 只是下限
      void refreshGuide();
    }, 3300);   // G-03：回执独占期尽——注册步骤 spotlight 接力亮
    void refreshHud();     // B202/C16：成交后现金/净值即变——HUD 随动
  });
  // B197/F1（B194 开放项③入季臂）：入季成功（panels.ts 两 join 点派 mt:joined）——
  // 即时重查引导轨（「注册并入季」点亮 ⛔ 等切页 1.2s 去抖才换任务——B197 走查实锤）
  window.addEventListener("mt:joined", () => { refreshAfterIdentity(); });
  // B200/W3：身份/玩家上下文变化（登录/登出/注册档案/切换）——面板懒加载去重不失效则
  // 重访面板仍见登录前旧态（走查实锤：登录后「当前玩家：未设置」否认玩家刚完成的操作）
  window.addEventListener("mt:identity-changed", () => { refreshAfterIdentity(); });
  // B212/D219：账户变动事件（下单/推进/借还/结算单点派发）——HUD/对照卡随动 +
  // 数据面板失效（截图实锤：借入 50,000 后重访账户页负债 0.00 vs 服务端 50,000——
  // tabWire 懒加载旧态；当前页 ⛔ 强刷（表单输入防清），非当前页失效即可）
  window.addEventListener(MT_ACCT_CHANGED, () => {   // B238/NC-01+NC-07（D244）：监听侧接共享常量——与派发侧（panels-core mtAcctChanged）单源耦合
    void refreshHud();
    void refreshTwin();
    for (const pid of ["p-account", "p-loan", "p-teach", "p-overview"]) {
      if (curTab !== pid) tabWire.delete(pid);
    }
  });
  // B206/W9（入季可见反馈批）：入季确认卡 CTA「去交易台开第一单」——panels ⛔ import
  // main（单向依赖），跨模块切 tab 走事件（detail.panel 非串 ⇒ 忽略——⛔ 盲切）。
  window.addEventListener("mt:goto-tab", (e: Event) => {
    const panel = (e as CustomEvent<{ panel?: string }>).detail?.panel;
    if (typeof panel === "string" && panel) selectTab(panel);
  });
}

function tabCoach(panelId: string): void {
  // 情境化提示：只在对应面板首访出现一次（⛔ 开机全倒）
  if (panelId === "p-trade" && SRC === "api") {
    coachMark("trade",
      "选个 LIVE 代码 → 买入：信号日默认昨日、次日开盘成交（T+1 锁定）；GTC/STOP 挂单用下方「推进」逐日撮合");
  } else if (panelId === "p-console") {
    // B183（D191 序五）：原 2.2s 全局定时 toast 撤销改此处情境化（路人走查实锤：
    // 落地 3 秒内欢迎 + secret 提示两 toast 叠加——路人不知该信哪条）；主控台
    // 首访才提：管理面 secret / 玩家面 token 双轨。
    coachMark("console",
      "本面板含管理操作（开赛/结算/归档——需管理口令，本面板上方输入）；玩家注册/入季可凭「账号」登录态操作", 6400);
  } else if (panelId === "p-settle") {
    coachMark("settle",
      "盲池分位查询与赛季结算在这里——排行榜在「排行」首页签；申报值与官方重算对拍会告诉你手抖在哪；结算由管理端发起");
  } else if (panelId === "p-ml") {
    coachMark("ml",
      "在浏览器里写 Python 训模型：模型只交信号（目标仓位），正式成绩只认服务端重跑；数据集里埋了中性名陷阱列——误用即未来信息、成绩作废", 7000);
  }
}

// ---------- B189 开局页（外壳批一）：全屏标题页——游客直进 / 注册登录 / 继续游戏 ----------
// 用户痛点拍板①：游戏第一屏应是标题页而非 14 tab 平铺；先玩后注册（D191）不翻案——
// 「游客直接玩」保持大按钮。登录态本机持久（D194 翻 D186 sessionStorage 面）：
// token 进 localStorage，7 天 TTL 服务端权威，/auth/me 校验失败即清态回标准开局面。
function entryGate(): void {
  if (SRC !== "api") return;   // file 模式无开局页（只读快照——welcome coach 照旧）
  const root = document.getElementById("entry-root");
  if (!root) return;
  root.textContent = "";
  root.hidden = false;
  const closeEntry = (): void => { root.hidden = true; root.textContent = ""; void refreshGuide(); };   // B194：开局页关 = 引导轨首刷（游客/登录/续玩三径同点）

  const box = el("div", { className: "entry-box" });
  box.append(
    el("div", { className: "entry-brand mono", text: "◤ MarketTwin" }),
    el("h1", { className: "entry-title", text: "三盘对照投资游戏" }),   // B227/H-01：双盘→三盘命名裁决（四处同改——title/brand-sub/开局页/帮助首句 B211 已清）
    // B278/W5（LF-文案-05 品牌叙事）：开局页一句话定位——「这是什么游戏/为什么
    // 值得玩」先于操作项（B276 help 链接答「怎么玩」，定位句答「为何玩」）。
    // B279/W12：旧句许诺「随时保留战绩」误导（读作「游客战绩注册后保留」
    // ——实况：游客账户操作不带入新档案）⇒ 诚实化——试玩/建档两段说清。
    // B295：游客 = 本次会话专属账户（非全站共享）——「公共演示账户」话术退场。
    el("p", { className: "entry-tag", text: "真实 · 合成 · 盲盘三盘对照——放榜那天，量出你的收益是真本事还是运气；先玩后注册：游客账户试玩，建档后战绩归你" }),
  );

  // B278/W5（LF-文案-05 品牌叙事）三卖点卡：定位句之下的具象展开——真实行情/
  // 盲盘考试/赛季档案（文案全部对齐已验证事实：真历史标的、盲盘结算才揭晓、入季
  // 领 100 万 + 名次/段位/奖牌）。行式卡 430px 盒内可读优先（⛔ 三列挤）；次路径
  // 弱化——卖点卡视觉恒弱于「游客直接玩」主按钮（W6/B208 单绿纪律不破）。
  const points = el("div", { className: "entry-points" });
  const POINT_DATA: Array<{ ico: string; k: string; d: string }> = [
    { ico: "🏛", k: "真实行情", d: "A 股 + 美股真实历史价格——费用、涨跌停、除权都算数" },
    { ico: "🎲", k: "盲盘考试", d: "没见过的行情才是考题——放榜才揭晓它的真面目" },
    { ico: "🏆", k: "赛季档案", d: "入季领 100 万初始资金，放榜定名次/段位/奖牌，战绩跨季累积" },
  ];
  for (const p of POINT_DATA) {
    const item = el("div", { className: "entry-point" });
    item.append(el("span", { className: "entry-point-ico", text: p.ico }));
    const body = el("div", { className: "entry-point-b" });
    body.append(el("div", { className: "entry-point-k", text: p.k }), el("div", { className: "entry-point-d", text: p.d }));
    item.append(body);
    points.append(item);
  }
  box.append(points);

  // B276/走查观察项①（help 可发现性）：开局页全屏遮罩（.entry z-index 150）盖住
  // 顶栏「帮助」钮——用户第一屏无任何玩法说明入口（B275 走查实锤：首访只能盲点
  // 「游客直接玩」）。补「玩法说明」链接复用 showHelpOverlay（.overlay 层级同批
  // 抬至 200 > 150——浮层在开局页之上可见；⛔ 关开局页：看完关闭仍在原地）。
  const helpLink = el("button", { className: "entry-help", text: "❓ 这游戏怎么玩？——玩法与模式说明" });
  helpLink.addEventListener("click", showHelpOverlay);
  box.append(helpLink);

  // ---- 已登录续玩卡（localStorage token → /auth/me 校验——服务端 401 权威裁决） ----
  const contCard = el("div", { className: "entry-cont" });
  contCard.hidden = true;
  const contBtn = el("button", { className: "btn btn-accent entry-cta", text: "继续游戏" });
  const switchBtn = el("button", { className: "btn entry-alt", text: "换个账号（登出）" });
  contBtn.addEventListener("click", () => {
    closeEntry();
    // D196（LF3-01）：「继续游戏」= 关遮罩 + 恢复玩家上下文——此前只关遮罩，
    // 续玩后面板仍显演示账户（token 持久而玩家态丢——loomy-found 卷 10 实锤）。
    // contCard 可见已意味 /auth/me 校验通过——ensurePlayerContext 幂等轻调用。
    void ensurePlayerContext().catch(() => undefined);
  });
  switchBtn.addEventListener("click", () => {
    setAuthToken("");
    setPlayerId("");    // D196：登出清玩家上下文（⛔ 上一账号档案残留进游客面）
    contCard.hidden = true;
    // B279/W12：登出即真游客——按钮标签还原（⛔ 残留「直接进入（保持当前账号）」
    // 上下文错位——token 已清，「保持当前账号」无所指）。
    guestBtn.textContent = "游客直接玩（无需注册）";
    window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：登出=身份变化
    toast("已登出——可用下方表单登录其他账号，或游客直接玩", "info");
  });
  contCard.append(contBtn, switchBtn);
  box.append(contCard);
  const tok = getAuthToken();
  if (tok) {
    void api.authMe().then((me) => {
      contBtn.textContent = `继续游戏（${me.username}）`;
      contCard.hidden = false;
      guestBtn.classList.remove("btn-accent");   // W6（B208）：登录态单绿——续玩为唯一主按钮，游客按钮撤绿（双绿并存易误点）
      // B279/W12（会话语义卫生）：登录态游客按钮标签错上下文根除——「游客直接玩
      // （公共演示账户）」对已登录玩家撒谎（点击不切演示账户——玩家上下文不变；
      // B270/P2② 已修 toast 同族面，标签本体未修）⇒ 如实改「直接进入」。
      guestBtn.textContent = "直接进入（保持当前账号）";
    }).catch(() => { setAuthToken(""); });   // 过期/无效——清态回标准开局面（服务端权威）
  }

  // ---- 游客直进（B295/D295：per-session 专属体验账户——失败回落公共演示账户 D191） ----
  const guestBtn = el("button", { className: "btn btn-accent entry-cta", text: "游客直接玩（无需注册）" });
  if (isGuestPlayer()) guestBtn.textContent = "继续游客试玩（本次会话）";   // B295：刷新后仍回同一游客账户
  guestBtn.addEventListener("click", () => {
    // B270/P2②：已登录玩家（token 在场）保持当前账号进入——⛔ 切游客/⛔ 演示话术。
    if (getAuthToken()) {
      closeEntry();
      toast("已进入", "info");
      return;
    }
    // B295：先签发会话再关开局页——⛔ 关页后仍用公共演示账户下首单（共享持仓
    // 污染游客第一视角）；签发失败 = 诚实回落公共演示账户（D191 不翻案）。
    const oldText = guestBtn.textContent;
    guestBtn.disabled = true;
    guestBtn.textContent = "正在准备你的游客账户…";
    void ensureGuestContext().then(() => {
      closeEntry();
      toast("已进入——这是你本次会话专属的游客账户，买第一单试试", "info");
      window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：身份变化——面板整体换人
    }).catch(() => {
      // B295：签发失败（服务不可达/本机上限）⇒ 回落公共演示账户（D191 不翻案）。
      // ⛔ 清已有游客态：已有会话的本地令牌只在服务端权威否定时失效，网络瞬时
      // 失败不该把本次会话的账户指针丢掉（下次点击重试）。
      closeEntry();
      toast("已进入——用公共演示账户买第一单试试", "info");
    }).finally(() => {
      guestBtn.disabled = false;
      guestBtn.textContent = oldText;
    });
  });
  box.append(guestBtn);

  // ---- 注册 / 登录卡（注册成功自动登录并进入；服务端幂等/冲突权威裁决） ----
  const formCard = el("div", { className: "card entry-card" });
  formCard.append(
    el("div", { className: "card-k", text: "注册 / 登录（保留战绩）" }),
    el("p", { className: "hint", text: "用户名 3-32 位字母数字_-；密码 6-128 位。登录态本机持久（7 天有效期），下次开局页一键继续。" }),
  );
  const uIn = el("input", { attrs: { placeholder: "用户名（3-32 位字母数字_-）", autocomplete: "username" } }) as HTMLInputElement;
  const pIn = el("input", { attrs: { placeholder: "密码（6-128 位）", type: "password", autocomplete: "current-password" } }) as HTMLInputElement;
  const loginBtn = el("button", { text: "登录", className: "btn" });
  const regBtn = el("button", { text: "注册并进入", className: "btn" });   // W6（B208）：撤 btn-accent——开局页单绿（主按钮 = 游客直进；注册是次路径）
  const formRow = el("div", { className: "row" });
  formRow.append(uIn, pIn, loginBtn, regBtn);
  const errP = el("p", { className: "hint entry-err", text: "" });
  formCard.append(formRow, errP);
  box.append(formCard);

  async function doEntryLogin(username: string, password: string, isNew = false): Promise<void> {
    loginBtn.textContent = "…";
    regBtn.textContent = "…";
    try {
      const r = await api.authLogin(username, password);
      setAuthToken(r.token);
      // D196（LF3-01 身份链修复）：登录成功 = 账号 + 玩家上下文一并激活——
      // 无档案自动建默认档案（ensurePlayerContext 单点——⛔ 注册后游戏里还是没有你）。
      let pid = "";
      try { pid = await ensurePlayerContext(); } catch { /* 档案解析失败不挡进入——账号页有手动路径 */ }
      void seedAchievements();   // B210/C11：换号/登录后重播种新档案既有成就（静默——同 boot 语义）
      closeEntry();
      window.dispatchEvent(new CustomEvent("mt:identity-changed"));   // B200/W3：登录态=身份变化——面板全面板重建
      // B279/W12 刀③：注册预期管理——游客常把公共演示账户的试玩操作读作「我的战绩」
      //（旧句无「不带入」预期 ⇒ 首单后见 0 持仓落差）；如实说清起点。
      toast(isNew
        ? `账号已创建：${r.username}${pid ? `——档案「${pid}」已就绪（游客账户的操作不带入），去「交易台」买第一只股票` : ""}`
        : `欢迎回来：${r.username}${pid ? `（以档案「${pid}」对局）` : ""}`, "ok");
      return;
    } catch (e) {
      errP.textContent = `登录被拒：${errText(e)}`;
    }
    loginBtn.textContent = "登录";
    regBtn.textContent = "注册并进入";
  }
  loginBtn.addEventListener("click", () => {
    const u = uIn.value.trim(), p = pIn.value;
    if (!u || !p) { errP.textContent = "用户名/密码不能为空"; return; }
    void doEntryLogin(u, p);
  });
  regBtn.addEventListener("click", () => {
    const u = uIn.value.trim(), p = pIn.value;
    if (!USERNAME_RE_FRONTEND.test(u)) { errP.textContent = "用户名格式不对（3-32 位字母数字_-）"; return; }
    if (p.length < 6 || p.length > 128) { errP.textContent = "密码长度须为 6-128 位"; return; }
    regBtn.textContent = "…";
    void api.authRegister(u, p).then(async () => {
      await doEntryLogin(u, p, true);   // LF3-03：独立「注册完成」toast 撤——登录路径合一枚（B183 双弹教训）
    }).catch((e: unknown) => {
      errP.textContent = `注册被拒：${errText(e)}`;
      regBtn.textContent = "注册并进入";
    });
  });

  // Enter 提交（登录优先——注册走显式按钮）
  pIn.addEventListener("keydown", (e) => { if (e.key === "Enter") loginBtn.click(); });
  uIn.addEventListener("keydown", (e) => { if (e.key === "Enter") loginBtn.click(); });

  root.append(box);
}

// ---------- B194 新手引导轨（外壳批四·新手引导串开局）：开局页 → 任务链第一步点亮 → 首单成交 → 注册提示 ----------
// 一条常驻底轨（api 模式）：游客 = 两步（买第一单 → 注册保留战绩——点亮 = 服务端事实
// 现读 ⛔ 客户端打卡）；注册后 = 任务链第一个未完成任务点亮（第一步亮 = 玩家永远知道
// 从哪开始——痛点「新手指引做的太差了」）；全毕业 = 轨让位 + 一次性毕业指路。
// 开局页开着 / 数据不可得 / 已手动收起 = 隐藏（⛔ 拿旧状态或半真半假装点亮）。
  let guideDismissed = false;
  let guestFilled = false;   // B196/D201：游客步① = 本会话成交回执（服务端回执口径 ⛔ localStorage 打卡——共享演示账户持仓现读恒真，B196 游客第一视角走查实锤）
  let guideSeq = 0;   // 防过期响应竞态（慢回包覆盖新状态）
let guideTimer = 0;

function guideRailEl(): HTMLElement {
  let rail = document.getElementById("guide-rail");
  if (!rail) {
    rail = el("div", { className: "guide-rail" });
    rail.id = "guide-rail";
    rail.hidden = true;
    document.body.append(rail);
  }
  return rail;
}

function guideGoBtn(label: string, panelId: string): HTMLButtonElement {
  const b = el("button", { text: label, className: "btn btn-accent guide-go" });
  b.addEventListener("click", () => selectTab(panelId));
  return b;
}

function railSetVisible(rail: HTMLElement, visible: boolean): void {
  rail.hidden = !visible;
  document.body.classList.toggle("guide-open", visible);   // B199/W11：轨悬底遮挡补偿——给页面底部留位
}

function appendGuideClose(rail: HTMLElement): void {
  const x = el("button", { className: "guide-close", text: "×", attrs: { "aria-label": "收起引导", title: "收起引导（本次会话——刷新后回来）" } });
  x.addEventListener("click", () => {
    guideDismissed = true;
    railSetVisible(rail, false);
    spotDismissedKeys.add(spotKey);   // B199：收轨 = 连 spotlight 一并收（同会话不回弹）
    spotlightClear();
  });
  rail.append(x);
}

function renderGuestGuide(rail: HTMLElement, traded: boolean): void {
  rail.textContent = "";
  const steps = el("div", { className: "guide-steps" });
  steps.append(
    el("span", { className: `guide-step ${traded ? "done" : "now"}`, text: traded ? "✓ 第一单已成交" : "① 买第一单（游客可玩）" }),
    el("span", { className: `guide-step ${traded ? "now" : "todo"}`, text: "② 注册保留战绩" }),
  );
  rail.append(el("span", { className: "guide-brand", text: "新手引导" }), steps);
  rail.append(traded ? guideGoBtn("去注册 →", "p-auth") : guideGoBtn("去交易台 →", "p-trade"));
  appendGuideClose(rail);
  railSetVisible(rail, true);
}

function renderQuestGuide(rail: HTMLElement, q: TutorialQuest): void {
  rail.textContent = "";
  const steps = el("div", { className: "guide-steps" });
  steps.append(
    el("span", { className: "guide-step now", text: `任务 ${q.no} · ${q.title}` }),
    el("span", { className: "guide-task", text: q.task }),
  );
  rail.append(el("span", { className: "guide-brand", text: "新手引导" }), steps);
  if (q.target) rail.append(guideGoBtn("去做 →", q.target));
  rail.append(guideGoBtn("全部任务", "p-teach"));
  appendGuideClose(rail);
  railSetVisible(rail, true);
}

// B270/P2②：SETTLED/ARCHIVED 季封存轨——本季任务链已封存（join 闸 = RUNNING——D172），
// 「注册并入季」+ 去做 CTA = 死路（B267 走查实锤：定版季回看仍亮任务 1 指引入季）；
// 有用 CTA 换「看排行榜」（本季战绩定版可查 ⛔ 死路）。
function renderSettledGuide(rail: HTMLElement): void {
  rail.textContent = "";
  const steps = el("div", { className: "guide-steps" });
  steps.append(
    el("span", { className: "guide-step now", text: `本季已结算（回看模式）——${SEASON} 任务链已封存` }),
    el("span", { className: "guide-task", text: "本季战绩已定版（排行榜可查最终名次）；新季开赛后新手引导自动恢复。" }),
  );
  rail.append(el("span", { className: "guide-brand", text: "新手引导" }), steps);
  rail.append(guideGoBtn("看排行榜 →", "p-leaderboard"));
  appendGuideClose(rail);
  railSetVisible(rail, true);
}

async function refreshGuide(): Promise<void> {
  if (SRC !== "api" || guideDismissed) { spotlightClear(); return; }
  const entry = document.getElementById("entry-root");
  if (entry && !entry.hidden) { spotlightClear(); return; }   // 开局页开着——轨让位（closeEntry 同点再刷）
  const seq = ++guideSeq;
  const rail = guideRailEl();
  // B270/P2②：SETTLED/ARCHIVED 季先行闸（状态源 syncSeasonStatus 单源——只读横幅
  // 同源 ⛔ 第二套现读；await 现读防首刷竞态）——封存轨接管，join 类任务轨 ⛔ 渲染。
  await syncSeasonStatus();
  if (seq !== guideSeq) return;
  if (SEASON_SETTLED) { spotlightClear(); renderSettledGuide(rail); return; }
  try {
    const pid = getPlayerId();
    if (!pid || isGuestPlayer()) {
      // 游客步①（B196/D201）：本会话成交回执（mt:first-fill 服务端回执口径 ⛔ localStorage 打卡）；
      // 原 D199 演示账户持仓/挂单现读在真实共享账户下恒真 ⇒ 新游客首单引导恒假阳（游客第一视角走查实锤）。
      // B295：per-session 游客账户仍走两步游客轨（⛔ 任务链——任务链 = 注册档案内容）。
      renderGuestGuide(rail, guestFilled);
      if (!guestFilled) {
        // B213：总览在屏 ⇒ 亮快捷去交易（同一步骤、就地 affordance——页签亮着但模态挡
        // 快捷钮反而自断直达路径）；在交易页 ⇒ 亮下单卡
        // B227/G-08：tip 指位化——引导轨（常驻）已说「做什么」，spotlight 只说「哪里」，
        // ⛔ 复读全量指令文案（走查实锤：轨 + 气泡同屏双份「买第一单」= 信息重复 + 视觉噪音）。
        syncSpotlight("guest-first", curTab === "p-overview" ? "p-overview" : "p-trade",
          "买第一单的入口");
      } else {
        syncSpotlight("guest-reg", "p-auth", "去注册的入口");
      }
    } else {
      const st = await api.tutorialQuest(SEASON, pid);
      if (seq !== guideSeq) return;
      const cur = st.quests.find((q) => !q.passed && !q.optional);   // B195/E3：选修任务（借第一笔钱）不占引导位
      if (!cur) {
        railSetVisible(rail, false);
        spotlightClear();   // 全毕业——轨让位，spotlight 同撤
        coachMark("grad", "第一局任务链毕业——去「排行」看排行榜，或回「交易」继续冲段位", 7000);
        return;
      }
      renderQuestGuide(rail, cur);
      // B227/G-08：任务链 spotlight 同款指位化——轨（常驻）载任务文案，此处只指「哪里」。
      if (cur.target) syncSpotlight(`quest-${cur.no}`, cur.target, `「${cur.title}」的入口`);
      else spotlightClear();
    }
  } catch {
    if (seq !== guideSeq) return;
    railSetVisible(rail, false);   // 数据不可得——隐藏（⛔ 半真半假状态）
    spotlightClear();
  }
}

function scheduleGuide(): void {
  window.clearTimeout(guideTimer);
  guideTimer = window.setTimeout(() => { void refreshGuide(); }, 1200);   // 切页去抖重查（入季/借款/成交后自然点亮）
}

// B200/W3：身份/玩家上下文变化后的全面板重建（登录/登出/注册档案/切换/入季共用单点）
function refreshAfterIdentity(): void {
  destroyAllCharts();
  resetPanelsCache();
  tabWire.clear();       // 懒加载去重清——重访面板按新身份重渲染（⛔ 旧态残留）
  void renderActive(true);
  void refreshGuide();
  void refreshHud();
  void refreshTwin();    // B212/D219：身份切换对照卡随换人（twinRefs 已被 resetPanelsCache 清——幂等空转）
}

// ---------- B202/C16 顶栏 HUD：现金 · 净值 · 行情日（资金锚常驻——切到任意页不失锚） ----------
// 数据面 = account()（游客=演示账户）+ dataHealth LIVE max_ts；不可得 ⇒ 徽章隐藏（⛔ 假数据）。
// 更新四面：boot / ⟳ 刷新 / 身份刷新（D207 单点）/ 首单成交（mt:first-fill）。

let hudSeq = 0;
async function refreshHud(): Promise<void> {
  const chip = document.getElementById("hud-chip");
  if (!chip) return;
  const seq = ++hudSeq;
  try {
    const a = await api.account();
    let liveMax = "";
    try {
      const dh = await api.dataHealth();
      liveMax = dh.sources
        .filter((s) => s.board === "LIVE" && /^\d{4}-\d{2}-\d{2}/.test(s.max_ts))
        .map((s) => s.max_ts.slice(0, 10))
        .sort().pop() ?? "";
    } catch { /* 行情日缺省——只显现金/净值（⛔ 假数据） */ }
    if (seq !== hudSeq) return;   // 慢回包竞态防（guideSeq 同族）
    chip.innerHTML = "";
    const seg = (k: string, v: string): HTMLElement => {
      const s = document.createElement("span");
      const kb = document.createElement("span");
      kb.textContent = k;
      const vb = document.createElement("b");
      vb.textContent = v;
      s.append(kb, vb);
      return s;
    };
    // B225/卷13 M-01：HUD 双格式——宽屏全量段（现金/净值/行情日/赛季余），
    // ≤760px 换紧凑段（净值 X.X万 · 余 N 天）；两段同源同刷（⛔ 第二套数据口径）。
    const long = el("span", { className: "hud-long" });
    // D246/NC-04：HUD「净值」= equity（nav − 负债——借入 ⛔ 虚增；leaderboard 同口径）
    long.append(seg("现金 ", fmt.money(a.cash)), seg("净值 ", fmt.money(a.equity)));
    if (liveMax) long.append(seg("行情至 ", liveMax));
    // B287/游戏性：游戏日（玩家推进游标——与行情前沿区分：前沿 ≠ 我的进度）
    if (a.last_action_date) long.append(seg("游戏日 ", a.last_action_date));
    // B221/C5：赛季余量刻度——季末 − 行情至（世界今天）；行情日不可得 ⇒ 无刻度
    //（与「行情至」同降级 ⛔ 半真半假）；过季 ⇒ 如实「季末已过」。
    const qEnd = seasonQuarterEnd(SEASON);
    let daysLeft: number | null = null;
    if (liveMax && qEnd) {
      daysLeft = Math.round((Date.parse(qEnd + "T00:00:00Z")
        - Date.parse(liveMax + "T00:00:00Z")) / 86400000);
      const q = seg("赛季余 ", daysLeft >= 0 ? `${daysLeft} 天` : "季末已过");
      q.title = `${SEASON} 季末 ${qEnd}（日历天 · 展示派生）`;
      long.append(q);
    }
    const navNum = parseFloat(a.equity);   // D246/NC-04：净值短段同 equity 口径
    const shortParts = [`净值 ${Number.isFinite(navNum) ? `${(navNum / 10000).toFixed(1)}万` : "—"}`];
    if (daysLeft !== null) shortParts.push(daysLeft >= 0 ? `余 ${daysLeft} 天` : "季末已过");
    const short = el("span", { className: "hud-short", text: shortParts.join(" · ") });
    chip.append(long, short);
    chip.hidden = false;
  } catch {
    if (seq !== hudSeq) return;
    chip.hidden = true;   // 账户不可得——藏（⛔ 半真半假）
  }
}

// ---------- B199/D206 引导 spotlight（B198 首要工作项：玩家不知道点哪里——把「哪里」亮出来） ----------
// 每步只亮一个目标：不在目标面板 ⇒ 亮 tab 按钮（「点这里去」）；已在面板 ⇒ 亮该面板的关键控件。
// 「我知道了」按步骤记忆（同步骤不重弹）；步骤切换（任务推进/成交/入季）⇒ 新步骤重新亮。
const PANEL_LABEL: Record<string, string> = {
  "p-overview": "赛季总览", "p-market": "双盘行情", "p-trade": "交易", "p-health": "数据健康",
  "p-account": "我的·账户", "p-loan": "我的·两融", "p-reveal": "盲盘揭示", "p-teach": "我的·教学关",
  "p-leaderboard": "排行榜", "p-settle": "盲池分位 · 结算", "p-manual": "生成器说明书", "p-backtest": "策略工作台", "p-ml": "ML 实验室",
  "p-console": "游戏主控台", "p-auth": "我的·账号",
};   // B213：总览入表 + B211 页签名对齐；B225/卷12 G-01：排行页门面 = 排行榜（p-leaderboard），p-settle 让位门面改实名
// 各面板「该步骤的关键控件」——玩家落进面板后 spotlight 从 tab 收拢到控件；
// 数组按序取第一个存在者（账号页登录态=入季钮 / 未登录态=注册框——两态各有其锚）
const PANEL_KEY_CTRL: Record<string, string[]> = {
  // 目标 = 一张卡/一行（⛔ 单控件——b199b 走查 S3 实锤：孔只亮代码框会把数量框与买入钮
  // 挡在暗区，表单流自断）；卡内自由操作，卡外维持暗遮罩。
  "p-trade": ["#trade-form-card"], "p-loan": ["#loan-row"],
  "p-console": ["#console-join"], "p-auth": ["#auth-join-row", "#auth-reg-card"],
  "p-overview": ["#ov-go-trade"],   // B213：总览在屏时亮快捷去交易（模态 ⛔ 挡直达路径——b213 走查 O2a 实锤）
};

let spotKey = "";
const spotDismissedKeys = new Set<string>();
let spotAutoTimer = 0;   // B227/G-08：一次性指位自动收计时——轨常驻唯一，spotlight 亮一下即让屏
// B225/卷12 G-03：成交回执可见期（首胜 3 秒保障）——first-fill 后 spotlight 新步骤的
// scrollIntoView(center) 会在 15ms 内把窗口抢滚回页签、回执卡顶出视口（走查实锤）；
// 窗内 syncSpotlight 让位（mask 同撤——回执不被压暗），窗尽由延迟 refreshGuide 接力亮。
let receiptGraceUntil = 0;

// B255/R-06 后半（卷 23 修法③）：可见期语义 = 「3.2s 起且回执可见期间」——
// #fill-receipt 在 DOM、非 hidden 且与视口相交（getBoundingClientRect 零盒 = 面板
// 切走/未渲染 ⇒ 不可见——祖先 display:none 同为零盒，无假阳）。
function receiptInView(): boolean {
  const el = document.getElementById("fill-receipt");
  if (!el || el.hidden) return false;
  const r = el.getBoundingClientRect();
  return r.bottom > 0 && r.top < window.innerHeight;
}

// B255/R-06 后半（卷 23 修法②）：接力推迟——回执出视口 / 玩家首次交互（pointerdown/
// keydown 一次性）先到者触发 refreshGuide；poll 800ms 兜底（回执被后续内容顶出视口同接力）。
let guideRelayArmed = false;   // 单飞钉（多 fill 并发 ⛔ 重复武装双弹）
function armGuideRelay(): void {
  if (guideRelayArmed) return;
  guideRelayArmed = true;
  const relay = (): void => {
    if (!guideRelayArmed) return;
    guideRelayArmed = false;
    window.removeEventListener("pointerdown", relay);
    window.removeEventListener("keydown", relay);
    if (!guideDismissed) void refreshGuide();
  };
  window.addEventListener("pointerdown", relay);
  window.addEventListener("keydown", relay);
  const poll = (): void => {
    if (!guideRelayArmed) return;
    if (!receiptInView()) { relay(); return; }
    window.setTimeout(poll, 800);
  };
  window.setTimeout(poll, 800);
}

function syncSpotlight(key: string, panelId: string, tip: string): void {
  if (performance.now() < receiptGraceUntil || receiptInView()) { spotlightClear(); return; }   // G-03 回执可见期——让位（mask 同撤；B255：可见期语义延伸，3.2s 只是下限）
  if (spotKey !== key) { spotKey = key; spotDismissedKeys.delete(key); }   // 新步骤——重置收起记忆
  if (spotDismissedKeys.has(key)) { spotlightClear(); return; }
  const page = PAGE_OF_PANEL.get(panelId);
  if (!page) { spotlightClear(); return; }   // B211：未知路由键（p-help 撤 tab）——亮不了
  let sel = `#tabs button[data-page="${page.id}"]`;   // B211：顶级目标 = 页签（面板在页内二级条）
  const label = page.label;
  // 任务文案可能自带「到「X」」前缀（服务端 task）——不重复包装
  let text = tip.includes(label) ? tip : `点「${label}」——${tip}`;
  if (curTab === panelId) {
    const ctrlSel = (PANEL_KEY_CTRL[panelId] ?? []).find((s) => document.querySelector(s));
    if (ctrlSel) {
      sel = ctrlSel;
      text = tip;
    }
  }
  const t = document.querySelector(sel);
  if (!t) { spotlightClear(); return; }
  spotlightShow(t, text, { onDismiss: () => spotDismissedKeys.add(key) });
  // B227/G-08：一次性指位——7.5s 自动收并记步骤（复亮 = 噪音回潮；手动「我知道了」同记）。
  // 计时先清后挂：同步骤重进（切页去抖）重亮不叠加；新步骤由上方 key 切换路径接管。
  window.clearTimeout(spotAutoTimer);
  spotAutoTimer = window.setTimeout(() => {
    spotDismissedKeys.add(key);
    spotlightClear();
  }, 7500);
}

// B211（卷09）：帮助浮层——原「玩法与模式」tab 撤导航后的常驻形态（顶栏按钮随时开；
// 内部常量 HTML（helpHTML 同 ui.ts el 口径 ⛔ 外部数据）；点遮罩/关闭钮收起）
function showHelpOverlay(): void {
  const overlay = el("div", { className: "overlay" });
  const modal = el("div", { className: "modal help-modal" });
  modal.innerHTML = helpHTML();
  const actions = el("div", { className: "actions" });
  const close = el("button", { text: "关闭", className: "btn" });
  close.addEventListener("click", () => overlay.remove());
  actions.append(close);
  modal.append(actions);
  overlay.append(modal);
  overlay.addEventListener("click", (ev) => { if (ev.target === overlay) overlay.remove(); });
  document.getElementById("overlay-root")?.append(overlay);
  close.focus();
}

// season chip 终态同步（初始 = URL SEASON 兜底；快照加载/刷新后调）
function syncChip(): void {
  const chip = document.getElementById("season-chip");
  if (chip) chip.textContent = `${seasonLabel()} · ${SRC}`;
}

// ---------- B254/T-06（卷 24）：赛季只读横幅——SETTLED/ARCHIVED 全局「回看模式」条 ----------
// 状态源 = panels-core syncSeasonStatus 单源（事件驱动重画——boot/⟳/各面板 sync 均触发）；
// settled_at 缺 ⇒ 诚实无日期形（⛔ seasonQuarterEnd 季末假充放榜日——放榜日 = 定版时刻）。
function paintReadonlyBanner(): void {
  const b = document.getElementById("readonly-banner");
  if (!b) return;
  if (!SEASON_SETTLED) { b.hidden = true; b.textContent = ""; return; }
  b.textContent = SEASON_SETTLED_LABEL
    ? `回看模式 · ${SEASON} · 已于 ${SEASON_SETTLED_LABEL} 放榜`
    : `回看模式 · ${SEASON} · 本季已放榜`;
  b.hidden = false;
}

function seasonStatusWire(): void {
  window.addEventListener(MT_SEASON_STATUS, paintReadonlyBanner);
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
      ? "API 端点直连（本地服务端）"
      : "本地只读快照（运行时拷贝 snapshot.json/audit.json）——交互功能禁用";
  }
  const rf = document.getElementById("btn-refresh");
  rf?.addEventListener("click", async () => {
    destroyAllCharts();
    resetPanelsCache();   // 真正重拉快照（B111：原实现 snap 模块缓存不清 ⇒ 刷新从不重取数据）
    tabWire.clear();      // 全面板懒加载重置——切回各 tab 按新缓存重渲染（B111：原仅当前 tab 生效）
    await preflight(true);
    await renderActive(true);
    syncChip();
    void syncSeasonStatus();   // B254/T-06：⟳ 同刷只读横幅状态源（事件驱动重画）
    void refreshGuide();   // B194 手动刷新同查引导轨（服务端事实重读）
    void refreshHud();     // B202/C16：⟳ 同刷 HUD
    toast("已刷新", "ok");
  });

  // B211（卷09）：「玩法与模式」撤 tab——顶栏帮助按钮开浮层（随时可开 ⛔ 占导航位；
  // mermaid 口径「帮助浮层常驻」——顶栏常驻按钮即常驻入口）
  document.getElementById("btn-guide")?.addEventListener("click", showHelpOverlay);

  // B210/C10（游戏感增强批）：顶栏音效开关——🔇 持久（localStorage mt.muted），默认开；
  // 状态随 localStorage 恢复（跨会话记忆静音偏好）
  const muteBtn = document.getElementById("btn-mute");
  if (muteBtn) {
    const paintMute = (): void => {
      muteBtn.textContent = isMuted() ? "🔇" : "🔊";
      muteBtn.title = isMuted() ? "音效已关——点击开启" : "音效开关——点击静音";
    };
    paintMute();
    muteBtn.addEventListener("click", () => { toggleMuted(); paintMute(); });
  }

  // B183（D191 序五）：原此处 2.2s 全局 secret 提示 toast 撤销——改主控台首访
  // 情境化（tabCoach "p-console" 分支；路人走查实锤：落地 3 秒内双 toast 叠加
  // 互抢注意力，且游客免注册即可玩——全局 secret 提示非首访必读）。
}

async function preflight(force = false): Promise<void> {
  try {
    const h = await fetch(`${SRC === "api" ? `http://127.0.0.1:${PORT}` : "."}/health`, { method: "GET" }).then(r => r.ok ? r.json() : null);
    void h;
  } catch { /* health 非必达——静默退化 */ }
  void force;
}

// ---------- B207/W8：tab 条溢出提示——右缘渐隐（还有更多可横滚），滚到尾淡出 ----------
// B187 已令滚动条可见（LF-UI-01）；W8 再补语义提示：渐隐缘常驻 = 右侧还有内容，
// at-end（scrollLeft + clientWidth ≥ scrollWidth）即整条滚尽——淡出免遮尾 tab。
function wireTabsOverflow(): void {
  const wrap = document.getElementById("tabs-wrap");
  const nav = document.getElementById("tabs");
  if (!wrap || !nav) return;
  const sync = (): void => {
    wrap.classList.toggle("at-end", nav.scrollLeft + nav.clientWidth >= nav.scrollWidth - 2);
  };
  nav.addEventListener("scroll", sync);
  window.addEventListener("resize", sync);
  sync();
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
  ["p-overview", async (h) => { await renderOverview(h); }],   // B213/D220 P0 赛季总览
  ["p-market", renderMarket],
  ["p-trade", async (h) => { await renderTrade(h); } ],
  ["p-health", async (h) => { await renderHealth(h); }],   // P3 数据健康（屏 3——B167/差距③序二刀二：G083 数据面）
  ["p-account", async (h) => { await renderAccount(h); }],
  ["p-loan", async (h) => { await renderLoan(h); }],
  ["p-reveal", async (h) => { await renderReveal(h); }],
  ["p-teach", async (h) => { await renderTeaching(h); }],
  ["p-settle", async (h) => { await renderSettle(h); }],
  ["p-leaderboard", async (h) => { await renderLeaderboard(h); }],   // B225/卷12 G-01：排行门面（自动加载 + 我的名次卡）
  ["p-manual", async (h) => { await renderManual(h); }],   // P9 生成器说明书（屏 9——B145/D166）
  ["p-backtest", async (h) => { await renderBacktest(h); }],   // P10 T1 策略工作台（屏 10——D169/D168/G077）
  ["p-ml", async (h) => { await renderML(h); }],   // P13 ML 实验室（B179 T2 Pyodide 档——浏览器训练/服务端重跑）
  ["p-console", async (h) => { await renderGameConsole(h); }],   // P11 游戏主控台（D177/B156——D171 四期：game 面 11 端点）——B211 归「管理区」页
  ["p-auth", async (h) => { await renderAuth(h); }],   // P12 账号（D186/B175 登录体系序一：注册/登录/档案——玩家操作免 secret 拍板②）——B211 归「我的」页
]);

// ---------- B211/C14+卷09：5+1 页面归组层（14 路由键全保留——服务端 teaching target /
// awards goto / panels goto 事件契约零改；顶级导航 = 页，页内二级页签切路由键） ----------
interface PageDef { readonly id: string; readonly label: string; readonly panels: readonly string[]; }   // panels[0] = 页缺省面板
const PAGES: readonly PageDef[] = [
  { id: "page-home", label: "赛季总览", panels: ["p-overview", "p-market", "p-reveal"] },   // B213/D220：总览页为页首（英雄/落差/行动三区）
  { id: "page-trade", label: "交易", panels: ["p-trade"] },
  { id: "page-rank", label: "排行", panels: ["p-leaderboard", "p-settle"] },   // B225/卷12 G-01：门面 = 排行榜（点「排行」即见名单 ⛔ 先见结算表单+红按钮）；分位/结算让位次级页签
  { id: "page-me", label: "我的", panels: ["p-account", "p-loan", "p-auth", "p-teach"] },
  { id: "page-lab", label: "实验室", panels: ["p-backtest", "p-ml"] },
  { id: "page-admin", label: "管理区", panels: ["p-console", "p-health", "p-manual"] },
];
const PAGE_OF_PANEL = new Map<string, PageDef>();
for (const pg of PAGES) for (const pid of pg.panels) PAGE_OF_PANEL.set(pid, pg);

const tabWire = new Map<string, boolean>(); // 懒加载标志

let curTab = SRC === "api" ? "p-overview" : "p-market";   // B213/D220：api 模式落地=赛季总览（英雄/落差/行动三区——C3 演进：D208 落地见可玩面的游戏化承接，总览行动区直达交易）；file 模式维持 p-market

function panelWire(): void {
  const tabs = document.getElementById("tabs");
  if (!tabs) return;
  for (const btn of Array.from(tabs.querySelectorAll<HTMLButtonElement>("button[data-page]"))) {
    btn.addEventListener("click", () => {
      tabs.scrollIntoView({ block: "nearest" });
      const page = PAGES.find((p) => p.id === btn.dataset.page);
      if (page) selectTab(page.panels[0]);   // 点顶级页签 = 进页缺省面板（已在页内同款——页签即「回页首」）
    });
  }
  selectTab(curTab);   // 默认
  // 键盘导航 ←/→（顶级 6 页签）
  tabs.addEventListener("keydown", (e) => {
    const list = Array.from(tabs.querySelectorAll<HTMLButtonElement>("button[data-page]"));
    const idx = list.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "ArrowRight" && idx >= 0 && idx < list.length - 1) {
      list[idx + 1].focus(); list[idx + 1].click();
    } else if (e.key === "ArrowLeft" && idx > 0) {
      list[idx - 1].focus(); list[idx - 1].click();
    }
  });
}

async function renderActive(rebuild = false): Promise<void> {
  const tab = curTab;   // B263/NC-15（D269）：await fn(host) 竞态窗内切页 ⇒ curTab 漂移——delete 误删新页懒加载锁 + 旧页 wire 滞留；全程局部
  const host = document.getElementById(tab);
  if (!host) return;
  if (!rebuild && tabWire.get(tab)) return;   // 懒加载去重（B111：原 activeTab/lastRenderKey 死变量检查删除——永假分支）
  tabWire.set(tab, true);
  const fn = panels.get(tab);
  if (!fn) return;
  host.textContent = "";
  // 先占骨架
  const spin = el("div", { className: "skeleton", attrs: { style: "height:120px" } });
  host.append(spin);
  try {
    await fn(host);
  } catch (e) {
    tabWire.delete(tab);   // 失败面板解除懒加载锁定（B111：原失败后卡死错误态——切回不重试）——B263/NC-15：删的是本渲染起手 tab ⛔ 竞态漂移新页
    host.textContent = "";
    host.append(el("div", { className: "empty", text: `渲染失败：${errText(e)}` }));
  }
}

// B211：二级页签条（多面板页动态填充；单面板页隐藏——顶级导航不重复自己）
function paintSubtabs(page: PageDef): void {
  const bar = document.getElementById("subtabs");
  if (!bar) return;
  bar.textContent = "";
  if (page.panels.length <= 1) { bar.hidden = true; return; }
  for (const pid of page.panels) {
    const b = el("button", {
      text: PANEL_LABEL[pid] ?? pid,
      attrs: { role: "tab", "aria-selected": pid === curTab ? "true" : "false" },
    });
    b.addEventListener("click", () => selectTab(pid));
    bar.append(b);
  }
  bar.hidden = false;
}

function selectTab(panelId: string): void {
  const page = PAGE_OF_PANEL.get(panelId);
  if (!page) return;   // 未知路由键忽略（p-help 已撤 tab——帮助走顶栏浮层）
  curTab = panelId;
  for (const b of document.querySelectorAll<HTMLButtonElement>("#tabs button[data-page]")) {
    b.setAttribute("aria-selected", b.dataset.page === page.id ? "true" : "false");
  }
  paintSubtabs(page);
  for (const sec of document.querySelectorAll<HTMLElement>("main .panel")) {
    sec.hidden = sec.id !== panelId;
  }
  tabCoach(panelId);   // B177 情境化 coach mark（面板首访一次）
  scheduleGuide();     // B194 引导轨随切页去抖重查（服务端事实——成交/入季/借款后自然点亮）
  void renderActive();
}

// 启动
boot().catch(async (e: unknown) => {
  toast(`app 启动异常：${errText(e)}`, "err", 8000);
  const host = document.getElementById("p-market");
  if (host) {
    host.textContent = "";
    host.append(el("div", { className: "empty", text: `加载失败：${errText(e)}\n\n检查：服务端是否在运行？本地文件模式需同目录 snapshot.json` }));
  }
});

// 兼容旧版全局名（防止文档外部锚点）——Window.MarketTwin 接口声明见文件头；
// 模块加载期初值（api 模式 SEASON 空串——boot 首步 resolveSeason 后重赋终态）
window.MarketTwin = { SRC, PORT, SEASON };

export { boot };
