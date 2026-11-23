// src/panels-teach.ts —— 教学关 + 知识角（D190/D188）——B219 拆分批自 panels.ts 迁出。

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
// B250/T-03（loomy-found 卷 19 注记 ②）：拒因卡「去上课」跳知识角对应关。
// 跨模块切 tab 复用 mt:goto-tab 事件（panels ⛔ import main——单向依赖）；
// 懒加载面板重访不重渲染（tabWire 去重），已渲染的知识角持 host 引用直画
// （goto-tab 单发对已渲染面板不足以触发重画）。
// ============================================================
const TEACH_FOCUS_KEY = "mt.teach.focus";
let cornerHost: HTMLElement | null = null;
let cornerRender: ((host: HTMLElement) => Promise<void>) | null = null;

export function focusTeachLevel(level: number): void {
  try { localStorage.setItem(TEACH_FOCUS_KEY, String(level)); } catch { /* file:// 沙箱 */ }
  window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel: "p-teach" } }));
  if (cornerHost && cornerRender) void cornerRender(cornerHost);   // 已渲染 ⇒ 立即消费焦点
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
          const goLabel: Record<string, string> = { "p-auth": "去账号 →", "p-console": "去主控台 →", "p-trade": "去交易台 →", "p-loan": "去贷款 →" };   // B225：B219 拆分迁移损伤修（p-S.loan 死键——标签恒落「去做 →」默认）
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
  // ---- 知识角（选修）：D188 知识角问答降级折叠区（B252/T-01 后 17 关） ----
  const corner = el("details", { attrs: { style: "margin-top:18px" } });
  corner.append(el("summary", { text: "知识角（选修）· 17 关问答——市场与回测陷阱（判定服务端引擎同源）", attrs: { style: "cursor:pointer;color:var(--ink-2)" } }));
  const cbox = el("div");
  corner.append(cbox);
  host.append(corner);
  cornerHost = cbox;   // B250/T-03：焦点跳转持引用（focusTeachLevel 已渲染路径直画）
  cornerRender = renderKnowledgeCorner;
  await renderKnowledgeCorner(cbox);
  await appendTeachAudit(host);
}


async function renderKnowledgeCorner(host: HTMLElement): Promise<void> {
  // D188 互动化知识角问答（D190 降级选修；B252/T-01 做空双关 16/17 后 17 关）：顺序解锁问答——进度 localStorage
  // 客户端自治（问答本就是自测性质 ⛔ 影响真实游戏状态——与服务端事实派生的
  // 主线任务链分道）；file 模式已在 renderTeaching 前置拦（到这里必为 api）。
  host.textContent = "";
  const { levels } = await api.teachingLevels();
  let done = loadTeachProgress();
  let active: number = levels.find(l => !done.includes(l.level))?.level ?? levels[levels.length - 1].level;
  // B250/T-03：拒因卡「去上课」焦点——存-取-清（目标关在场才让位——跳转优先于顺序缺省）
  try {
    const focusRaw = localStorage.getItem(TEACH_FOCUS_KEY);
    if (focusRaw !== null) {
      localStorage.removeItem(TEACH_FOCUS_KEY);
      const focus = Number(focusRaw);
      if (Number.isInteger(focus) && levels.some(l => l.level === focus)) active = focus;
    }
  } catch { /* file:// 沙箱 */ }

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


function loadTeachProgress(): number[] {
  try {
    const v = JSON.parse(localStorage.getItem(TEACH_PROGRESS_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x): x is number => typeof x === "number") : [];
  } catch { return []; }
}


function saveTeachProgress(done: number[]): void {
  try { localStorage.setItem(TEACH_PROGRESS_KEY, JSON.stringify(done)); } catch { /* file:// 沙箱 */ }
}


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


// B263/NC-13（D269）：键加季隔离——旧全季共享键跨季误承（归档再开新季教学关全跳过）；
// panels-market.ts `mt.reveal.seen.${SEASON}` 同款先例；旧键值不迁移（归档即弃——G097 真话口径）。
const TEACH_PROGRESS_KEY = `mt.teach.progress.${SEASON}`;


const TEACH_KIND_LABEL: Record<string, string> = {
  action: "体验关", choice: "判定关", read: "阅读关",
};

