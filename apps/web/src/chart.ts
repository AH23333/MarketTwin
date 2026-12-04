// src/chart.ts —— 自绘 Canvas 图表引擎（零依赖，D56 vanilla 哲学延伸——⛔ 引 Chart.js/ECharts）。
// 主题感知：颜色一律经 CSS 变量读取 ⇒ 三主题（terminal/finance/retro）切换即换肤。
// 能力：K 线（candles）+ 收盘线（line）+ 成交量副图 + 十字光标 + Tooltip + 滚轮缩放/拖拽平移 +
//        devicePixelRatio 高清 + ResizeObserver 自适应。
// 展示层纪律：数据进、像素出；⛔ 在图表内计算/改写价格语义。

export interface CandleDatum {
  t: string;          // x 轴标签（rel_idx 混淆形 或 ISO 日期）
  o: number; h: number; l: number; c: number;
  v: number;
}

export interface LinePoint { t: string; y: number; }

export interface ChartPalette {
  up: string; down: string; volumeUp: string; volumeDown: string;
  grid: string; axis: string; text: string; crosshair: string;
  tooltipBg: string; tooltipText: string;
  line: string; lineFillTop: string; lineFillBottom: string;
  upIsHollow: boolean;    // 复古/港股口径：阳线空心
}

const PAD_L = 10, PAD_R = 66, PAD_T = 14, PAD_B = 26, VOL_H_RATIO = 0.2;

export interface ChartHandle { destroy: () => void; redraw: () => void; }

function readPalette(host: HTMLElement): ChartPalette {
  const cs = getComputedStyle(host);
  const v = (name: string, fallback: string): string =>
    (cs.getPropertyValue(name) || "").trim() || fallback;
  return {
    up: v("--ch-up", "#e5484d"),
    down: v("--ch-down", "#2fbf71"),
    volumeUp: v("--ch-vol-up", "rgba(229,72,77,.35)"),
    volumeDown: v("--ch-vol-down", "rgba(47,191,113,.35)"),
    grid: v("--ch-grid", "rgba(128,140,160,.14)"),
    axis: v("--ch-axis", "rgba(128,140,160,.42)"),
    text: v("--ch-text", "#98a3b3"),
    crosshair: v("--ch-cross", "rgba(160,175,200,.55)"),
    tooltipBg: v("--ch-tip-bg", "rgba(16,20,28,.94)"),
    tooltipText: v("--ch-tip-text", "#e8edf5"),
    line: v("--ch-line", "#4f8cff"),
    lineFillTop: v("--ch-line-fill-top", "rgba(79,140,255,.24)"),
    lineFillBottom: v("--ch-line-fill-bottom", "rgba(79,140,255,0)"),
    upIsHollow: v("--ch-up-hollow", "0") === "1",
  };
}

function fmtNum(n: number, digits = 2): string {
  if (!Number.isFinite(n)) return "—";
  return n.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

interface Base {
  canvas: HTMLCanvasElement;
  ctx: CanvasRenderingContext2D;
  host: HTMLElement;
  tooltip: HTMLDivElement;
  view: { i0: number; count: number };
  hover: number | null;
  mouseY: number;
  dragging: boolean; dragX: number; dragI0: number;
  dataLen: number;
  redraw: () => void;
  destroy: () => void;
}

function makeBase(host: HTMLElement, dataLenProvider: () => number): Base {
  host.textContent = "";
  const dpr = (): number => Math.max(1, Math.min(2.5, window.devicePixelRatio || 1));
  const canvas = document.createElement("canvas");
  canvas.className = "chart-canvas";
  const tooltip = document.createElement("div");
  tooltip.className = "chart-tooltip";
  tooltip.style.display = "none";
  host.append(canvas, tooltip);
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas 2d ⛔ 不可用");

  const base: Base = {
    canvas, ctx, host, tooltip,
    view: { i0: 0, count: 0 },
    hover: null, mouseY: 0,
    dragging: false, dragX: 0, dragI0: 0,
    dataLen: 0,
    redraw: () => undefined,
    destroy: () => undefined,
  };
  const syncLen = (): number => { base.dataLen = dataLenProvider(); return base.dataLen; };

  const onWinUp = (): void => {
    base.dragging = false; canvas.classList.remove("dragging");
  };
  const fit = (): void => {
    const rect = host.getBoundingClientRect();
    const s = dpr();
    // 尺寸守卫：同尺寸 ⛔ 再赋 canvas.width/height——赋值本身会触发 ResizeObserver，
    // 无条件写 = 自持观察器环（B087 浏览器实测绞死主线程的根因——多次主题切换泄漏叠加）
    const w = Math.max(80, Math.round(rect.width * s));
    const h = Math.max(60, Math.round(rect.height * s));
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== h) canvas.height = h;
  };
  const ro = new ResizeObserver(() => { fit(); base.redraw(); });
  ro.observe(host);
  base.destroy = () => { ro.disconnect(); window.removeEventListener("mouseup", onWinUp); };
  fit();

  const localX = (ev: MouseEvent): number => ev.clientX - canvas.getBoundingClientRect().left;

  window.addEventListener("mouseup", onWinUp);
  canvas.addEventListener("mousedown", (ev) => {
    base.dragging = true; base.dragX = localX(ev); base.dragI0 = base.view.i0;
    canvas.classList.add("dragging");
  });
  canvas.addEventListener("mouseleave", () => {
    base.hover = null; tooltip.style.display = "none"; base.redraw();
  });
  canvas.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    syncLen();
    const x = localX(ev);
    const plotW = canvas.clientWidth - PAD_L - PAD_R;
    const count0 = Math.max(8, base.view.count);
    const per = plotW / count0;
    const anchor = base.view.i0 + Math.max(0, Math.min(count0, (x - PAD_L) / per));
    const factor = ev.deltaY > 0 ? 1.18 : 0.85;
    const count = Math.max(8, Math.min(base.dataLen, Math.round(count0 * factor)));
    base.view.count = count;
    base.view.i0 = Math.max(0, Math.min(base.dataLen - count, anchor - (x - PAD_L) / (plotW / count)));
    base.redraw();
  }, { passive: false });

  return base;
}

function visible(b: Base): { start: number; end: number } {
  const count = Math.max(8, Math.min(b.dataLen, Math.round(b.view.count || b.dataLen)));
  const start = Math.max(0, Math.min(Math.max(0, b.dataLen - count), Math.round(b.view.i0)));
  return { start, end: Math.min(b.dataLen, start + count) };
}

/** K 线 + 成交量副图。host 需有显式尺寸（CSS 负责）。 */
export function renderKline(host: HTMLElement, all: CandleDatum[]): ChartHandle {
  const base = makeBase(host, () => all.length);
  syncInit();
  function syncInit(): void {
    const n = all.length;
    const count = Math.max(8, Math.min(n, 90));
    base.view = { i0: Math.max(0, n - count), count };
    base.dataLen = n;
  }
  if (all.length === 0) {
    const ctx = base.ctx;
    ctx.fillStyle = readPalette(host).text;
    ctx.textAlign = "center";
    ctx.fillText("（无行情数据）", base.canvas.clientWidth / 2, 40);
    return { destroy: base.destroy, redraw: () => base.redraw() };
  }
  const pal = readPalette(host);

  const geom = (): { plotX: number; plotY: number; plotW: number; plotH: number; volY: number; volH: number; cw: number; ch: number } => {
    const cw = base.canvas.clientWidth, ch = base.canvas.clientHeight;
    const volH = Math.round(ch * VOL_H_RATIO);
    return {
      plotX: PAD_L, plotY: PAD_T,
      plotW: cw - PAD_L - PAD_R, plotH: ch - PAD_T - PAD_B - volH - 8,
      volY: ch - PAD_B - volH, volH, cw, ch,
    };
  };

  const draw = (): void => {
    const dprScale = base.canvas.width / Math.max(1, base.canvas.clientWidth);
    base.ctx.setTransform(dprScale, 0, 0, dprScale, 0, 0);
    base.ctx.clearRect(0, 0, base.canvas.clientWidth, base.canvas.clientHeight);
    const g = geom();
    const { start, end } = visible(base);
    const slice = all.slice(start, end);
    if (slice.length === 0 || g.plotH < 10) return;

    let lo = Infinity, hi = -Infinity, vmax = 0;
    for (const d of slice) {
      if (d.l < lo) lo = d.l;
      if (d.h > hi) hi = d.h;
      if (d.v > vmax) vmax = d.v;
    }
    const span = hi - lo || Math.abs(hi) || 1;
    lo -= span * 0.05; hi += span * 0.05;
    const per = g.plotW / slice.length;
    const xOf = (i: number): number => g.plotX + (i + 0.5) * per;
    const yOf = (p: number): number => g.plotY + (1 - (p - lo) / (hi - lo)) * g.plotH;
    const ctx = base.ctx;

    // 网格 + 价格刻度
    ctx.strokeStyle = pal.grid; ctx.fillStyle = pal.text;
    ctx.font = "11px ui-monospace, Consolas, monospace"; ctx.textAlign = "left";
    for (let k = 0; k <= 4; k++) {
      const y = g.plotY + (g.plotH * k) / 4;
      ctx.beginPath(); ctx.moveTo(g.plotX, y + 0.5); ctx.lineTo(g.plotX + g.plotW, y + 0.5); ctx.stroke();
      ctx.fillText(fmtNum(hi - ((hi - lo) * k) / 4), g.plotX + g.plotW + 8, y + 3);
    }
    // x 标签
    ctx.textAlign = "center";
    // B294：标签密度按绘图宽自适应——原固定 6 个在 390 移动端（ISO 日期 ≈66px/个）
    // 必重叠；按 76px/标签上限取数（桌面 7-9 个、移动 3 个），步长仍均分。
    const maxLabels = Math.max(2, Math.floor(g.plotW / 76));
    const nLab = Math.min(slice.length, maxLabels);
    ctx.textAlign = "center";
    for (let k = 0; k < nLab; k++) {
      // B294：按「等距分布 + 中心夹在绘图区内」取标签（原固定 6 个按索引步进，
      // 390 端首两个挤在一起且左缘被裁）；半宽 34 ≈ 11px 等宽 ISO 日期半宽。
      const i = nLab <= 1 ? 0 : Math.round((k * (slice.length - 1)) / (nLab - 1));
      const lx = Math.max(g.plotX + 34, Math.min(g.plotX + g.plotW - 34, xOf(i)));
      ctx.fillText(slice[i].t, lx, g.ch - 9);
    }
    // 蜡烛 + 成交量
    const bw = Math.max(1.5, Math.min(20, per * 0.62));
    for (let i = 0; i < slice.length; i++) {
      const d = slice[i];
      const up = d.c >= d.o;
      const color = up ? pal.up : pal.down;
      ctx.strokeStyle = color; ctx.fillStyle = color;
      const x = xOf(i);
      ctx.beginPath(); ctx.moveTo(x, yOf(d.h)); ctx.lineTo(x, yOf(d.l)); ctx.stroke();
      const yO = yOf(d.o), yC = yOf(d.c);
      const top = Math.min(yO, yC);
      const hgt = Math.max(1, Math.abs(yC - yO));
      if (up && pal.upIsHollow) {
        ctx.strokeRect(x - bw / 2 + 0.5, top + 0.5, bw - 1, Math.max(1, hgt - 1));
      } else {
        ctx.fillRect(x - bw / 2, top, bw, hgt);
      }
      const vh = vmax > 0 ? (d.v / vmax) * (g.volH - 3) : 0;
      ctx.fillStyle = up ? pal.volumeUp : pal.volumeDown;
      ctx.fillRect(x - bw / 2, g.volY + g.volH - vh, bw, vh);
    }
    // 区域分隔线
    ctx.strokeStyle = pal.axis; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(g.plotX, g.volY - 4.5); ctx.lineTo(g.plotX + g.plotW, g.volY - 4.5); ctx.stroke();

    // 十字光标
    if (base.hover !== null && base.hover >= start && base.hover < end) {
      const i = base.hover - start;
      const x = xOf(i);
      const y = Math.max(g.plotY, Math.min(g.plotY + g.plotH, base.mouseY));
      ctx.strokeStyle = pal.crosshair; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x + 0.5, g.plotY); ctx.lineTo(x + 0.5, g.volY); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(g.plotX, y + 0.5); ctx.lineTo(g.plotX + g.plotW, y + 0.5); ctx.stroke();
      ctx.setLineDash([]);
      // 悬浮价签
      const price = hi - ((y - g.plotY) / g.plotH) * (hi - lo);
      ctx.fillStyle = pal.tooltipBg;
      ctx.fillRect(g.plotX + g.plotW + 2, y - 8, PAD_R - 4, 16);
      ctx.fillStyle = pal.tooltipText; ctx.textAlign = "left";
      ctx.fillText(fmtNum(price), g.plotX + g.plotW + 8, y + 4);
    }
  };
  base.redraw = draw;

  base.canvas.addEventListener("mousemove", (ev) => {
    base.dataLen = all.length;
    const r = base.canvas.getBoundingClientRect();
    const x = ev.clientX - r.left;
    base.mouseY = ev.clientY - r.top;
    if (base.dragging) {
      const g = geom();
      const per = g.plotW / Math.max(8, Math.round(base.view.count));
      base.view.i0 = Math.max(0, Math.min(all.length - 8, base.dragI0 - (x - base.dragX) / per));
      draw();
      return;
    }
    const g = geom();
    const { start, end } = visible(base);
    const per = g.plotW / Math.max(1, end - start);
    const idx = start + Math.floor((x - g.plotX) / per);
    base.hover = (idx >= start && idx < end) ? idx : null;
    if (base.hover !== null) {
      const d = all[base.hover];
      const prev = base.hover > 0 ? all[base.hover - 1] : null;
      const chg = prev ? ((d.c - prev.c) / prev.c) * 100 : 0;
      const cls = (n: number): string => (n >= 0 ? "up" : "down");
      base.tooltip.innerHTML =
        `<div class="tt-t">${d.t}</div>` +
        `<div class="tt-grid">` +
        `<span>开</span><b>${fmtNum(d.o)}</b>` +
        `<span>高</span><b>${fmtNum(d.h)}</b>` +
        `<span>低</span><b>${fmtNum(d.l)}</b>` +
        `<span>收</span><b class="${cls(d.c - d.o)}">${fmtNum(d.c)}</b>` +
        `<span>量</span><b class="vol">${d.v.toLocaleString("zh-CN")}</b>` +
        `<span>涨跌</span><b class="${cls(chg)}">${chg >= 0 ? "+" : ""}${fmtNum(chg)}%</b>` +
        `</div>`;
      base.tooltip.style.display = "block";
      const tw = base.tooltip.offsetWidth, th = base.tooltip.offsetHeight;
      base.tooltip.style.left = `${Math.max(6, Math.min(r.width - tw - 6, x + 16))}px`;
      base.tooltip.style.top = `${Math.max(6, Math.min(r.height - th - 6, base.mouseY - th - 12))}px`;
    } else {
      base.tooltip.style.display = "none";
    }
    draw();
  });
  draw();
  return { destroy: base.destroy, redraw: () => base.redraw() };
}

/** 多序列叠线（B215/C26② 三盘对照——x = 对照日序号；基 100 归一化由调用方完成）。
 *  系列各自等长或参差（短序列钳在其自身长度内绘制）；hover 显示全部系列读数。 */
export function renderMultiLine(
  host: HTMLElement,
  series: Array<{ label: string; points: LinePoint[]; color: string }>,
): ChartHandle {
  const n = series.reduce((m, s) => Math.max(m, s.points.length), 0);
  const base = makeBase(host, () => n);
  base.dataLen = n;
  base.view = { i0: 0, count: Math.max(2, n) };
  const pal = readPalette(host);
  if (n === 0 || series.length === 0) return { destroy: base.destroy, redraw: () => base.redraw() };

  const geom = (): { x0: number; y0: number; w: number; h: number; cw: number; ch: number } => {
    const cw = base.canvas.clientWidth, ch = base.canvas.clientHeight;
    return { x0: PAD_L, y0: PAD_T + 4, w: cw - PAD_L - PAD_R, h: ch - PAD_T - PAD_B - 8, cw, ch };
  };
  const draw = (): void => {
    const s = base.canvas.width / Math.max(1, base.canvas.clientWidth);
    base.ctx.setTransform(s, 0, 0, s, 0, 0);
    base.ctx.clearRect(0, 0, base.canvas.clientWidth, base.canvas.clientHeight);
    const g = geom();
    if (g.w < 10 || g.h < 10) return;
    let lo = Infinity, hi = -Infinity;
    for (const ser of series) for (const p of ser.points) { if (p.y < lo) lo = p.y; if (p.y > hi) hi = p.y; }
    const span = hi - lo || Math.abs(hi) || 1;
    lo -= span * 0.08; hi += span * 0.08;
    const xOf = (i: number): number => g.x0 + (i / Math.max(1, n - 1)) * g.w;
    const yOf = (v: number): number => g.y0 + (1 - (v - lo) / (hi - lo)) * g.h;
    const ctx = base.ctx;

    ctx.strokeStyle = pal.grid; ctx.fillStyle = pal.text;
    ctx.font = "11px ui-monospace, Consolas, monospace"; ctx.textAlign = "left";
    for (let k = 0; k <= 4; k++) {
      const y = g.y0 + (g.h * k) / 4;
      ctx.beginPath(); ctx.moveTo(g.x0, y + 0.5); ctx.lineTo(g.x0 + g.w, y + 0.5); ctx.stroke();
      ctx.fillText(fmtNum(hi - ((hi - lo) * k) / 4, 2), g.x0 + g.w + 8, y + 3);
    }
    for (const ser of series) {
      ctx.beginPath();
      ctx.moveTo(xOf(0), yOf(ser.points[0].y));
      for (let i = 1; i < ser.points.length; i++) ctx.lineTo(xOf(i), yOf(ser.points[i].y));
      ctx.strokeStyle = ser.color; ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.stroke();
    }
    ctx.lineWidth = 1;

    const step = Math.max(1, Math.ceil(n / 7));
    ctx.fillStyle = pal.text; ctx.textAlign = "center";
    for (let i = 0; i < n; i += step) ctx.fillText(`第 ${i + 1} 日`, xOf(i), g.ch - 9);

    if (base.hover !== null && base.hover >= 0 && base.hover < n) {
      const i = base.hover;
      const x = xOf(i);
      ctx.strokeStyle = pal.crosshair; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x + 0.5, g.y0); ctx.lineTo(x + 0.5, g.y0 + g.h); ctx.stroke();
      ctx.setLineDash([]);
      let tt = `<div class="tt-t">第 ${i + 1} 对照日</div><div class="tt-grid">`;
      for (const ser of series) {
        const p = ser.points[Math.min(i, ser.points.length - 1)];
        tt += `<span>${ser.label}</span><b style="color:${ser.color}">${fmtNum(p.y, 2)}</b><br>`;
      }
      tt += `</div>`;
      base.tooltip.innerHTML = tt;
      base.tooltip.style.display = "block";
      const tw = base.tooltip.offsetWidth;
      const anyPts = series.map((ser) => ser.points[Math.min(i, ser.points.length - 1)].y);
      const yMid = yOf(anyPts.reduce((a, b2) => a + b2, 0) / anyPts.length);
      base.tooltip.style.left = `${Math.max(6, Math.min(base.canvas.clientWidth - tw - 6, x + 14))}px`;
      base.tooltip.style.top = `${Math.max(6, yMid - 46)}px`;
    } else {
      base.tooltip.style.display = "none";
    }
  };
  base.redraw = draw;
  base.canvas.addEventListener("mousemove", (ev) => {
    const r = base.canvas.getBoundingClientRect();
    const g = geom();
    const i = Math.round(((ev.clientX - r.left - g.x0) / Math.max(1, g.w)) * (n - 1));
    base.hover = (i >= 0 && i < n) ? i : null;
    draw();
  });
  draw();
  return { destroy: base.destroy, redraw: () => base.redraw() };
}

/** 收盘折线（渐变面积）。 */
export function renderLine(host: HTMLElement, points: LinePoint[], opts?: { label?: string }): ChartHandle {
  const base = makeBase(host, () => points.length);
  base.dataLen = points.length;
  base.view = { i0: 0, count: Math.max(2, points.length) };
  const pal = readPalette(host);
  if (points.length === 0) return { destroy: base.destroy, redraw: () => base.redraw() };

  const geom = (): { x0: number; y0: number; w: number; h: number; cw: number; ch: number } => {
    const cw = base.canvas.clientWidth, ch = base.canvas.clientHeight;
    return { x0: PAD_L, y0: PAD_T + 4, w: cw - PAD_L - PAD_R, h: ch - PAD_T - PAD_B - 8, cw, ch };
  };
  const draw = (): void => {
    const s = base.canvas.width / Math.max(1, base.canvas.clientWidth);
    base.ctx.setTransform(s, 0, 0, s, 0, 0);
    base.ctx.clearRect(0, 0, base.canvas.clientWidth, base.canvas.clientHeight);
    const g = geom();
    if (g.w < 10 || g.h < 10) return;
    let lo = Infinity, hi = -Infinity;
    for (const p of points) { if (p.y < lo) lo = p.y; if (p.y > hi) hi = p.y; }
    const span = hi - lo || Math.abs(hi) || 1;
    lo -= span * 0.08; hi += span * 0.08;
    const xOf = (i: number): number => g.x0 + (i / Math.max(1, points.length - 1)) * g.w;
    const yOf = (v: number): number => g.y0 + (1 - (v - lo) / (hi - lo)) * g.h;
    const ctx = base.ctx;

    ctx.strokeStyle = pal.grid; ctx.fillStyle = pal.text;
    ctx.font = "11px ui-monospace, Consolas, monospace"; ctx.textAlign = "left";
    for (let k = 0; k <= 4; k++) {
      const y = g.y0 + (g.h * k) / 4;
      ctx.beginPath(); ctx.moveTo(g.x0, y + 0.5); ctx.lineTo(g.x0 + g.w, y + 0.5); ctx.stroke();
      ctx.fillText(fmtNum(hi - ((hi - lo) * k) / 4, Math.abs(hi) >= 100 ? 0 : 2), g.x0 + g.w + 8, y + 3);
    }
    const grad = ctx.createLinearGradient(0, g.y0, 0, g.y0 + g.h);
    grad.addColorStop(0, pal.lineFillTop); grad.addColorStop(1, pal.lineFillBottom);
    ctx.beginPath();
    ctx.moveTo(xOf(0), yOf(points[0].y));
    for (let i = 1; i < points.length; i++) ctx.lineTo(xOf(i), yOf(points[i].y));
    ctx.lineTo(xOf(points.length - 1), g.y0 + g.h);
    ctx.lineTo(xOf(0), g.y0 + g.h);
    ctx.closePath();
    ctx.fillStyle = grad; ctx.fill();

    ctx.beginPath();
    ctx.moveTo(xOf(0), yOf(points[0].y));
    for (let i = 1; i < points.length; i++) ctx.lineTo(xOf(i), yOf(points[i].y));
    ctx.strokeStyle = pal.line; ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.stroke();
    ctx.lineWidth = 1;

    const step = Math.max(1, Math.ceil(points.length / 7));
    ctx.fillStyle = pal.text; ctx.textAlign = "center";
    for (let i = 0; i < points.length; i += step) ctx.fillText(points[i].t, xOf(i), g.ch - 9);

    if (base.hover !== null && base.hover >= 0 && base.hover < points.length) {
      const p = points[base.hover];
      const x = xOf(base.hover), y = yOf(p.y);
      ctx.strokeStyle = pal.crosshair; ctx.setLineDash([4, 4]);
      ctx.beginPath(); ctx.moveTo(x + 0.5, g.y0); ctx.lineTo(x + 0.5, g.y0 + g.h); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = pal.line;
      ctx.beginPath(); ctx.arc(x, y, 4, 0, Math.PI * 2); ctx.fill();
      base.tooltip.innerHTML =
        `<div class="tt-t">${p.t}${opts?.label ? ` · ${opts.label}` : ""}</div>` +
        `<div class="tt-grid"><span>值</span><b>${fmtNum(p.y, Math.abs(p.y) >= 1000 ? 0 : 2)}</b></div>`;
      base.tooltip.style.display = "block";
      const tw = base.tooltip.offsetWidth;
      base.tooltip.style.left = `${Math.max(6, Math.min(base.canvas.clientWidth - tw - 6, x + 14))}px`;
      base.tooltip.style.top = `${Math.max(6, y - 46)}px`;
    } else {
      base.tooltip.style.display = "none";
    }
  };
  base.redraw = draw;
  base.canvas.addEventListener("mousemove", (ev) => {
    const r = base.canvas.getBoundingClientRect();
    const g = geom();
    const i = Math.round(((ev.clientX - r.left - g.x0) / Math.max(1, g.w)) * (points.length - 1));
    base.hover = (i >= 0 && i < points.length) ? i : null;
    draw();
  });
  draw();
  return { destroy: base.destroy, redraw: () => base.redraw() };
}
