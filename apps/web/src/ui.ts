// src/ui.ts —— 通用 UI 原子件（零框架，D56 vanilla 纪律延续）。
// 口径注记：
// - ⛔ 第二套净值/口径前端计算——展示型派生（区间涨跌幅等图元）只进图表层并显式标注「展示派生」。
// - 双写常量（BORROW_LIMIT/MARGIN_CALL_RATIO）沿用 D100/D106 注记义务——漂移时提示失真 ⛔ 静默。

import type { ChartHandle } from "./chart.js";

// B204/W16：非 ISO/解析失败串的截断兜底（⛔ 假时间——原样短截可见真相）
function cutIso(iso: string): string { return iso.length > 24 ? iso.slice(0, 24) + "…" : iso; }

export const fmt = {
  money(s: string | number | null | undefined): string {
    if (s === null || s === undefined || s === "") return "—";
    const n = typeof s === "number" ? s : Number(s);
    if (!Number.isFinite(n)) return String(s);
    return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  },
  pct(s: string | number, digits = 2): string {
    const n = typeof s === "number" ? s : Number(s);
    if (!Number.isFinite(n)) return "—";
    return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}%`;
  },
  int(n: number): string { return n.toLocaleString("zh-CN"); },
  // B204/W16：ISO 微秒串人话化（玩家面 ⛔ 直出 "2026-11-17T04:17:49.718615+00:00" 开发者格式）
  // 解析失败/空值 ⇒ 原样短截兜底（⛔ 假时间）；day 只日期、dateTime 到分钟。
  day(iso: string | null | undefined): string {
    if (!iso) return "—";
    const t = Date.parse(iso);
    return Number.isFinite(t) ? new Date(t).toLocaleDateString("zh-CN") : cutIso(iso);
  },
  dateTime(iso: string | null | undefined): string {
    if (!iso) return "—";
    const t = Date.parse(iso);
    return Number.isFinite(t)
      ? new Date(t).toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      : cutIso(iso);
  },
  big(n: number): string {
    if (!Number.isFinite(n)) return "—";
    const abs = Math.abs(n);
    if (abs >= 1e8) return `${(n / 1e8).toFixed(2)} 亿`;
    if (abs >= 1e4) return `${(n / 1e4).toFixed(2)} 万`;
    return n.toLocaleString("zh-CN");
  },
};

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  opts?: { text?: string; html?: string; className?: string; style?: string; attrs?: Record<string, string> },
): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (opts?.text !== undefined) e.textContent = opts.text;
  if (opts?.html !== undefined) e.innerHTML = opts.html;   // 仅内部常量 HTML，⛔ 拼外部数据
  if (opts?.className) e.className = opts.className;
  if (opts?.style !== undefined) (e as HTMLElement).style.cssText = opts.style;
  if (opts?.attrs) for (const [k, v] of Object.entries(opts.attrs)) e.setAttribute(k, v);
  return e;
}

// Toast 通知
// B285/GP-08（08 卷无障碍）：toast 区 = aria-live="polite"（屏幕阅读器播报——
// holder 带 live 属性先于内容插入）；err 级 role="alert"（断言级——即时打断播报），
// ok/info 级 role="status"（ polite 区内常规播报）。
export function toast(msg: string, kind: "ok" | "err" | "info" = "info", ms = 3400): void {
  let holder = document.getElementById("toasts");
  if (!holder) {
    holder = el("div", { className: "toast-holder", attrs: { "aria-live": "polite" } });
    holder.id = "toasts";
    document.body.append(holder);
  }
  const t = el("div", { text: msg, attrs: { role: kind === "err" ? "alert" : "status" } });
  t.className = `toast toast-${kind}`;
  holder.append(t);
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => {
    t.classList.remove("show");
    setTimeout(() => t.remove(), 320);
  }, ms);
}

// Modal 确认（破坏性操作二次确认——settle 终态语义）
export function confirmModal(title: string, body: string, danger = true): Promise<boolean> {
  return new Promise((resolve) => {
    const overlay = el("div", { className: "overlay" });
    const modal = el("div", { className: "modal" });
    modal.append(el("h3", { text: title }), el("p", { text: body }));
    const actions = el("div", { className: "actions" });
    const cancel = el("button", { text: "取消", className: "btn" });
    const ok = el("button", { text: "我确认", className: danger ? "btn btn-danger" : "btn btn-accent" });
    cancel.addEventListener("click", () => { overlay.remove(); resolve(false); });
    ok.addEventListener("click", () => { overlay.remove(); resolve(true); });
    actions.append(cancel, ok);
    modal.append(actions);
    overlay.append(modal);
    overlay.addEventListener("click", (ev) => { if (ev.target === overlay) { overlay.remove(); resolve(false); } });
    document.getElementById("overlay-root")?.append(overlay);
    ok.focus();
  });
}

// 迷你走势 SVG（展示派生线——⛔ 语义计算复用）
export function sparkline(values: number[], up: boolean): SVGElement {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 74 20");
  svg.setAttribute("class", "spark");
  if (values.length < 2) return svg;
  let lo = Infinity, hi = -Infinity;
  for (const v of values) { if (v < lo) lo = v; if (v > hi) hi = v; }
  const span = hi - lo || 1;
  const pts = values.map((v, i) =>
    `${((i / (values.length - 1)) * 72 + 1).toFixed(1)},${(18 - ((v - lo) / span) * 16).toFixed(1)}`);
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  line.setAttribute("points", pts.join(" "));
  line.setAttribute("stroke", up ? "var(--ch-up)" : "var(--ch-down)");
  svg.append(line);
  return svg;
}

// 图表生命周期管理——面板切换/主题切换时统一销毁重建
const chartRegistry = new Map<string, ChartHandle>();
export function mountChart(key: string, host: HTMLElement, builder: () => ChartHandle): void {
  chartRegistry.get(key)?.destroy();
  // 等待布局完成（host 在 hidden panel 内 width=0——先渲染再切可见的场景由调用方保证可见后挂载）
  chartRegistry.set(key, builder());
}
export function destroyChart(key: string): void {
  chartRegistry.get(key)?.destroy();
  chartRegistry.delete(key);
}
export function destroyAllCharts(): void {
  for (const h of chartRegistry.values()) h.destroy();
  chartRegistry.clear();
}

// 主题换肤重绘通道：⛔ 重建 DOM——只重读 CSS 变量重画布（B087——重建路径曾叠加观察器泄漏）
export function repaintCharts(): void {
  for (const h of chartRegistry.values()) h.redraw();
}

// 双写常量（D100/D106 注记义务：与服务端 kernel.loan 同值——漂移 ⇒ 提示失真 ⛔ 静默）
export const BORROW_LIMIT_FRONTEND = 1000000;
export const MARGIN_CALL_RATIO_FRONTEND = 0.3;
// B201/C1：入季初始资金（与服务端 join 发放同值——漂移 ⇒ 对照卡盈亏率失真 ⛔ 静默）
export const INITIAL_CASH_FRONTEND = 1000000;
