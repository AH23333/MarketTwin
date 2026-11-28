// src/panels-lab.ts —— 「实验室」页簇：策略工作台（T1）/ML 实验室/生成器说明书——B219 拆分批自 panels.ts 迁出。

import { api, SRC, getSecret, getAuthToken } from "./api.js";
import { errText } from "./copy.js";
import { el, toast } from "./ui.js";
import type { GeneratorManualView, MlDatasetView, MlDatasetRow, MlWeight, ShadowAccountView } from "./types.js";
import { panelShell, card, syncSeasonStatus, SEASON_SETTLED } from "./panels-core.js";

// ============================================================
// P9 生成器说明书（docs/02 §7 屏 9——D163 三期/D165/D166）
// ============================================================
export async function renderManual(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("生成器说明书", "赛季结束后揭示：生成器家族、噪声底、基准分布与完美前视上界"));
  // B270/P2③：RUNNING 季 ⛔ 揭示面提前暴露（B267 走查实锤：S2026Q4 进行中生成器
  // 家族 L1-bootstrap+L2-GARCH(MS)/五基准/Oracle SHARPE 13.5 全显——「赛季结束后
  // 揭示」承诺 vs 现行暴露）；已授权裁决：SETTLED 后全显（ARCHIVED 同归定版全显）。
  // 状态源 syncSeasonStatus 单源（只读横幅同源 ⛔ 第二套现读）；file 模式 = 定版
  // 快照档（manual.json 为 season e2e settle 产物）⛔ 闸。
  if (SRC === "api") {
    await syncSeasonStatus();
    if (!SEASON_SETTLED) {
      const lock = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
      lock.append(
        el("div", { className: "card-k", text: "本季进行中——揭示面未开放" }),
        el("p", { className: "hint", text: "生成器家族、噪声底、基准分布与完美前视上界将在本季结算后揭示——进行中的赛季不提前透露。" }));
      host.append(lock);
      return;
    }
  }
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
    card("生成器家族", m.generator_family, "家族命名由平台登记"),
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


export async function renderBacktest(host: HTMLElement): Promise<void> {
  host.textContent = "";
  host.append(panelShell("策略工作台",
    "结构生成器搭树回测：下拉选算子自动生成策略树（也可直接编辑 JSON 算子树——15 个白名单算子，根必须 top_k）→ 服务端执行（前视防线）→ 试验计数 N 递增；数据面 = 合成盘快照；结果并排三盘对照只读卡（同树 LIVE/SYNTH/BLIND——只读不给成绩，缺席盘诚实注明）"));
  if (SRC !== "api") {
    const c = el("div", { className: "card", attrs: { style: "border-color:var(--warn);margin-top:12px" } });
    c.append(el("div", { className: "card-k", text: "本地文件模式不支持回测" }),
      el("p", { className: "hint", text: "回测需注册账户登录或管理口令（成绩由平台记账）——以 ?src=api&port=NNNN 打开后操作。" }));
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

  // ---- 结构生成器（L-01 名实不符收口：下拉选算子 → 自动填树——「不写代码」承诺兑现；JSON 编辑器留高级路径）----
  const gen = el("div", { className: "card", attrs: { style: "margin-top:12px" } });
  gen.append(el("div", { className: "card-k", text: "结构生成器（下拉选算子，自动搭树）" }),
    el("p", { className: "hint", text: "选一个信号算子 → 自动生成 top_k 策略树填入下方编辑器；想搭更复杂的嵌套树（gt/and 等组合），直接改编辑器里的 JSON。" }));
  const opSel = el("select", { attrs: { "aria-label": "选信号算子", style: "max-width:280px" } }) as HTMLSelectElement;
  for (const g of GEN_OPS) {
    const o = document.createElement("option");
    o.value = g.op;
    o.textContent = g.label;
    opSel.append(o);
  }
  const opHint = el("span", { className: "hint", text: GEN_OPS[0].hint });
  const paramIn = el("input", { attrs: { type: "number", min: "1", step: "1", value: GEN_OPS[0].paramDefault, "aria-label": "算子参数", style: "width:92px" } }) as HTMLInputElement;
  const kIn = el("input", { attrs: { type: "number", min: "1", step: "1", value: "2", "aria-label": "持仓数 k", style: "width:92px" } }) as HTMLInputElement;
  const rpIn = el("input", { attrs: { type: "number", min: "1", step: "1", value: "5", "aria-label": "调仓间隔", style: "width:92px" } }) as HTMLInputElement;
  const genBtn = el("button", { text: "生成并填入", className: "btn" });
  const genRow1 = el("div", { className: "row", style: "margin-top:8px;gap:8px;flex-wrap:wrap;align-items:center" });
  genRow1.append(el("span", { className: "hint", text: "信号算子：" }), opSel, opHint);
  const genRow2 = el("div", { className: "row", style: "margin-top:8px;gap:8px;flex-wrap:wrap;align-items:center" });
  genRow2.append(el("span", { className: "hint", text: "参数：" }), paramIn,
    el("span", { className: "hint", text: "持仓数 k：" }), kIn,
    el("span", { className: "hint", text: "调仓间隔（bar）：" }), rpIn, genBtn);
  gen.append(genRow1, genRow2);
  const syncGen = (): void => {
    const g = GEN_OPS.find(x => x.op === opSel.value);
    if (!g) return;
    opHint.textContent = g.hint;
    paramIn.disabled = !g.paramKey;
    paramIn.value = g.paramDefault;   // 切换算子回该算子缺省（参数语义随算子变——旧值不揣走）
  };
  opSel.addEventListener("change", syncGen);
  genBtn.addEventListener("click", () => {
    const g = GEN_OPS.find(x => x.op === opSel.value);
    if (!g) { toast("未识别的算子", "err"); return; }
    const k = Number(kIn.value);
    const rp = Number(rpIn.value);
    if (!Number.isInteger(k) || k < 1) { toast("持仓数 k 须为正整数", "err"); return; }
    if (!Number.isInteger(rp) || rp < 1) { toast("调仓间隔须为正整数", "err"); return; }
    let signal: DslNode;
    if (!g.paramKey) {
      signal = { op: g.op, args: g.op === "close" ? [] : [CLOSE_NODE], params: {} };
    } else {
      const p = Number(paramIn.value);
      if (!Number.isInteger(p) || p < 1) { toast(`参数 ${g.paramKey} 须为正整数`, "err"); return; }
      const params: Record<string, number> = {};
      params[g.paramKey] = p;
      signal = { op: g.op, args: [CLOSE_NODE], params };
    }
    const tree: DslNode = { op: "top_k", args: [signal], params: { k, rebalance_period: rp } };
    ta.value = JSON.stringify(tree, null, 2);
    toast(`已生成 top_k 策略树（信号 = ${g.op}）——可直接运行回测`, "ok");
  });

  const sampleBtn = el("button", { text: "填入示例树（动量 top_k）", className: "btn" });
  const runBtn = el("button", { text: "运行回测", className: "btn btn-accent" });
  const row = el("div", { className: "row", style: "margin-top:10px;gap:10px" });
  row.append(sampleBtn, runBtn);
  host.append(gen, ta, row);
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
    runBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖——双击回测 = 试验 N 虚增（finally 复位 ⛔ 异常卡死）
    try {
      const r = await api.backtest(dsl);
      out.textContent = "";
      // ---- 结果：metrics 主排 + 记账/窗面副排（Decimal 字符串原样展示——D20 ⛔ 前端重算）----
      const m = el("div", { className: "cards" });
      m.append(
        card("sharpe", r.metrics.sharpe, "服务端单源口径（非年化）", true),
    card("cum_ret", r.metrics.cum_ret, "全窗累计收益（原样数值）"),
    card("max_dd", r.metrics.max_dd, "最大回撤（原样数值）"),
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
      // ---- B280/C26④ 刀一：三盘对照只读卡（同树 LIVE/SYNTH/BLIND 对照读数）——
      //      只读不给成绩（⛔ 记账——SYNTH 主跑才进试验 N；GP-02 a 不做）；
      //      缺席臂诚实注明 ⛔ 假线（三盘曲线 D222 同族）；数值服务端
      //      原样展示 ⛔ 前端重算（D20）。----
      const triHead = el("div", { className: "panel-head", style: "margin-top:18px" });
      triHead.append(el("h2", { text: "三盘对照（只读 · 不给成绩）" }),
        el("span", { className: "hint", text: "同一棵树在 LIVE/SYNTH/BLIND 三盘的对照读数——只看不记账不入成绩（试验 N 只记 SYNTH 主跑）" }));
      out.append(triHead);
      const triWrap = el("div", { className: "tbl-wrap" });
      const tt = el("table");
      const tthead = el("thead");
      const tthr = el("tr");
      for (const h of ["盘", "状态", "sharpe", "cum_ret", "max_dd", "窗口", "说明"]) tthr.append(el("th", { text: h }));
      tthead.append(tthr);
      const ttbody = el("tbody");
      const BOARD_LABEL: Record<string, string> = { LIVE: "真实盘 LIVE", SYNTH: "合成盘 SYNTH", BLIND: "盲盘 BLIND" };
      for (const arm of r.boards) {
        const tr = el("tr");
        tr.append(
          el("td", { text: BOARD_LABEL[arm.board] ?? arm.board }),
          el("td", { text: arm.status === "ok" ? "在场" : "缺席" }),
          el("td", { className: "mono", text: arm.metrics ? arm.metrics.sharpe : "—" }),
          el("td", { className: "mono", text: arm.metrics ? arm.metrics.cum_ret : "—" }),
          el("td", { className: "mono", text: arm.metrics ? arm.metrics.max_dd : "—" }),
          el("td", { className: "mono", text: arm.window ?? "—" }),
          el("td", { text: arm.note ?? "对照读数（不进成绩）" }),
        );
        ttbody.append(tr);
      }
      tt.append(tthead, ttbody);
      triWrap.append(tt);
      out.append(triWrap);
      out.append(el("div", { className: "hint", style: "margin-top:8px", text: "口径注记：LIVE = 注册窗现读（真实数据含停牌缺口时该臂诚实缺席，不出假线）；BLIND = 盲盘快照混淆面（匿名序号轴）；对照臂不折算、不进任何成绩——盲测成绩只在放榜时由结算给出。" }));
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
      else diag = "请求超时或未达——真实数据三盘回测较重（LIVE/SYNTH/BLIND 三臂），稍候重试；api 模式先确认 server 已起 + port 正确";
      c.append(el("div", { className: "card-k", text: `回测被拒（HTTP ${code}）` }),
        el("p", { className: "mono", style: "font-size:12px", text: msg }),
        el("p", { className: "hint", text: diag }));
      out.append(c);
      toast(`回测被拒：${msg}`, "err", 5200);
    } finally {
      runBtn.disabled = false;
      runBtn.textContent = "运行回测";
    }
  });

  // ---- B281/C26④ 刀二（方案 A 拍板）：影子账户卡（LIVE · 游戏日同步）——
  //      注册策略挂「上场影子」：评估窗 = [扫描窗起, min(窗末, 你的游戏日)]——
  //      推进/交易 ⇒ 影子多走一天（W10 推进可见变化）；读时重算 ⛔ 增量状态
  //      （rank D83 同构）；换树 = 重挂覆写（一玩家一影子）；只读对照面——
  //      ⛔ 记账/⛔ 成绩/GP-02 a 不做（口径注记随动 G180 ④ count 1→2）。----
  { const h = el("div", { className: "panel-head", style: "margin-top:26px" });
    h.append(el("h2", { text: "影子账户（LIVE · 游戏日同步 · 只读对照）" }),
      el("span", { className: "hint", text: "注册策略即挂「上场影子」：评估窗 = [扫描窗起, min(窗末, 你的游戏日)]——你推进/交易，影子多走一天；换树 = 重挂覆写" }));
    host.append(h); }
  const SHADOW_STATUS: Record<string, string> = {
    none: "未挂影", pending: "窗未足（游戏日未起/不足 2 交易日）",
    ok: "在场", absent: "缺席（诚实注明）",
  };
  const shadowOut = el("div", { className: "col", style: "margin-top:4px" });
  const shadowRegBtn = el("button", { text: "挂上/换树（当前编辑器树）", className: "btn btn-accent" });
  const shadowUnregBtn = el("button", { text: "撤销影子", className: "btn" });
  const shadowGetBtn = el("button", { text: "现读影子", className: "btn" });
  const shadowRow = el("div", { className: "row", style: "gap:10px;flex-wrap:wrap" });
  shadowRow.append(shadowRegBtn, shadowUnregBtn, shadowGetBtn);
  host.append(shadowRow, shadowOut);
  const renderShadow = (v: ShadowAccountView): void => {
    shadowOut.textContent = "";
    const m = el("div", { className: "cards" });
    m.append(
      card("影子状态", SHADOW_STATUS[v.status] ?? v.status,
        v.status === "ok" ? "读时重算（评估窗随游戏日伸长）" : (v.note ?? "—")),
      card("你的游戏日", v.as_of || "（首动作前）", "账户进度游标单源——推进/交易即前进"),
    );
    if (v.status === "ok" && v.metrics) {
      m.append(
        card("sharpe", v.metrics.sharpe, "影子 LIVE 面（非年化）", true),
        card("cum_ret", v.metrics.cum_ret, "窗口内累计（原样数值）"),
        card("max_dd", v.metrics.max_dd, "窗口内回撤（原样数值）"),
      );
    }
    shadowOut.append(m);
    if (v.status !== "none") {
      const s = el("div", { className: "cards", style: "margin-top:12px" });
      s.append(
        card("窗口", v.window ?? "—", "游戏日超窗末 ⇒ 封口窗末"),
        card("时间步", v.n_ts !== null ? String(v.n_ts) : "—"),
        card("标的数", v.n_symbols !== null ? String(v.n_symbols) : "—"),
        card("挂影时间", v.registered_at ?? "—", "重挂 = 换树覆写（时间重置）"),
      );
      shadowOut.append(s);
    }
    shadowOut.append(el("div", { className: "hint", style: "margin-top:8px",
      text: `口径注记：影子不折算、不进成绩（试验 N 只记回测主跑）——只随游戏日延长评估窗；生产 LIVE 缺格按前收盘补格（0 收益段——无假信号）。${v.note ?? ""}` }));
  };
  shadowRegBtn.addEventListener("click", async () => {
    let dsl: unknown;
    try { dsl = JSON.parse(ta.value); } catch { toast("编辑器内容不是合法 JSON——请先修正", "err"); return; }
    if (typeof dsl !== "object" || dsl === null || Array.isArray(dsl)) {
      toast("dsl 必须为 JSON 对象（算子树三键形态）", "err");
      return;
    }
    shadowRegBtn.disabled = true;   // in-flight 防抖（回测同款——双击不重发）
    try {
      renderShadow(await api.shadowRegister(dsl));
      toast("影子已挂上（换树覆写）——评估窗随你的游戏日伸长", "ok", 4200);
    } catch (e) {
      toast(`挂影被拒：${errText(e)}`, "err", 5200);
    } finally {
      shadowRegBtn.disabled = false;
    }
  });
  shadowUnregBtn.addEventListener("click", async () => {
    shadowUnregBtn.disabled = true;
    try {
      renderShadow(await api.shadowUnregister());
      toast("影子已撤销（未挂影）", "ok");
    } catch (e) {
      toast(`撤影被拒：${errText(e)}`, "err", 5200);
    } finally {
      shadowUnregBtn.disabled = false;
    }
  });
  shadowGetBtn.addEventListener("click", async () => {
    shadowGetBtn.disabled = true;
    try {
      renderShadow(await api.shadowGet());
    } catch (e) {
      toast(`现读失败：${errText(e)}`, "err", 5200);
    } finally {
      shadowGetBtn.disabled = false;
    }
  });
  // 开面板现读一次（非致命——读面失败保留三按钮入口手读）
  api.shadowGet().then(renderShadow).catch(() => { /* 读面失败 ⛔ 假数据 */ });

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
    trainBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖——双击训练 = 双 Pyodide 重跑（finally 复位 ⛔ 异常卡死）
    try {
      const py = await ensurePyodide(s => { rtOut.textContent = s; });
      const code = ta.value;
      const origJson = JSON.stringify(dataset.rows);
      py.globals.set("DATA_JSON", origJson);
      py.globals.set("RESULT_JSON", "");   // B263/NC-10（D269）：run A 前清残留——用户代码未设 RESULT_JSON 时旧 run 值泄漏被当本 run 结果（parseWeightsResult("") throw :384 现成）
      await py.runPythonAsync(code);
      const rawA = py.globals.get("RESULT_JSON");
      const wsA = parseWeightsResult(rawA);
      // 陷阱列置换自检：同一代码、置换陷阱列后重训——输出全等 ⇔ 模型没用未来信息
      py.globals.set("DATA_JSON", JSON.stringify(permuteCanaryRows(dataset.rows)));
      py.globals.set("RESULT_JSON", "");   // B263/NC-10（D269）：run B 前清残留——同上（run A 值泄漏 ⇒ canary 假等）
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
    } finally {
      trainBtn.disabled = false;
      trainBtn.textContent = "训练（浏览器内）";
    }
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
    submitBtn.disabled = true;   // B256/FE-02 余量（D262）：in-flight 防抖——双击提交 = experiment_N 双记账（finally 复位 ⛔ 异常卡死）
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
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "提交实验";
    }
  });
}


// ============================================================
// P11 游戏主控台（D177/B156——D171 四期；game 面 11 端点接线）
// ============================================================


const PYODIDE_VERSION = "0.27.7";   // 实测版本（M0-P1 探针回填——⛔ 凭记忆升级）

const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

let pyodideReady: Promise<PyodideIface> | null = null;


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


// ---- 结构生成器（L-01 收口）类型与算子元数据 ----

// 三键树节点（本地生成 typing——服务端 dsl.py 白名单为唯一权威，前端只负责生成合法形态）
interface DslNode {
  op: string;
  args: DslNode[];
  params: Record<string, number>;
}

// close 叶节点原子（生成树的唯一叶子——三键完整）
const CLOSE_NODE: DslNode = { op: "close", args: [], params: {} };

interface GenOpDef {
  op: string;            // DSL 算子名（与算子注册表 OPS_REF 同源白名单）
  label: string;         // 下拉显示文本
  paramKey: string;      // 参数键（"" = 无参数算子）
  paramDefault: string;  // 参数缺省值
  hint: string;          // 选中后的一句话解释
}

// 六信号算子下拉（生成的树 = top_k(信号(close), k, rp)——根恒 top_k；ops ⊆ OPS_REF 白名单）
const GEN_OPS: GenOpDef[] = [
  { op: "returns", label: "动量——近 n 日收益", paramKey: "n", paramDefault: "5", hint: "按近期涨幅截面排名——涨得越快越可能入选" },
  { op: "sma", label: "简单滚动均值（n 日）", paramKey: "n", paramDefault: "5", hint: "均线信号的底料（比较类组合需编辑 JSON 用 gt/lt）" },
  { op: "ema", label: "指数滚动均值（span）", paramKey: "span", paramDefault: "5", hint: "近价权重更大的均线" },
  { op: "stdev", label: "波动率（n 日滚动标准差）", paramKey: "n", paramDefault: "5", hint: "数值越大波动越猛——选「最稳」需编辑 JSON 包一层 lt" },
  { op: "cs_rank", label: "截面名次（当日降序名次）", paramKey: "", paramDefault: "", hint: "0 = 最强——直接按名次选" },
  { op: "close", label: "收盘价（原始序列）", paramKey: "", paramDefault: "", hint: "不加工——价格本身当信号" },
];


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

