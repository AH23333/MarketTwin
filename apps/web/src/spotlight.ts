// src/spotlight.ts —— B199/D206 新手引导 spotlight：半透明遮罩 + 目标挖孔高亮 + 指向气泡。
// 用户痛点（B198 移交·首要工作项）：引导轨只说「做什么」没把「哪里」亮出来——玩家不知道点哪里。
// 实现口径：
// - 挖孔用 SVG evenodd 路径（外框 = 视口矩形，内框 = 目标圆角矩形）：孔外填暗拦截点击，
//   孔内不填充 ⇒ 点击穿透到目标（⛔ 对目标元素做 z-index 浮起手术——堆叠上下文不可控，
//   会破面板布局；挖孔方案目标元素零触碰）。
// - 每次只亮一个目标（分步引导串——B198 候选方向）；气泡带「我知道了」按钮收起本次步骤。
// - resize/scroll 跟随重排；ESC 收起；prefers-reduced-motion 停脉冲（styles.css 媒体查询）。

const PAD = 6;          // 孔外扩（px）
const RADIUS = 10;      // 孔圆角（px）
const EDGE = 16;        // 气泡距视口边缘最小间距（px）
const GAP = 10;         // 气泡与孔的间距（px）

let root: HTMLElement | null = null;
let svgEl: SVGSVGElement | null = null;
let pathEl: SVGPathElement | null = null;
let ring: HTMLElement | null = null;
let bubble: HTMLElement | null = null;
let bubbleText: HTMLElement | null = null;
let bubbleBtn: HTMLButtonElement | null = null;
let curTarget: Element | null = null;
let onDismiss: (() => void) | null = null;
let wired = false;

function ensureDom(): void {
  if (root) return;
  root = document.getElementById("spotlight-root");
  if (!root) {
    root = document.createElement("div");
    root.id = "spotlight-root";
    root.hidden = true;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    pathEl = document.createElementNS("http://www.w3.org/2000/svg", "path");
    pathEl.setAttribute("fill-rule", "evenodd");
    svg.append(pathEl);
    svgEl = svg;
    root.append(svg);
    ring = document.createElement("div");
    ring.className = "spotlight-ring";
    bubble = document.createElement("div");
    bubble.className = "spotlight-bubble";
    const k = document.createElement("div");
    k.className = "spotlight-bubble-k";
    k.textContent = "新手引导";
    bubbleText = document.createElement("div");
    bubbleText.className = "spotlight-bubble-t";
    const actions = document.createElement("div");
    actions.className = "actions";
    bubbleBtn = document.createElement("button");
    bubbleBtn.type = "button";
    bubbleBtn.className = "btn btn-accent";
    bubbleBtn.textContent = "我知道了";
    actions.append(bubbleBtn);
    bubble.append(k, bubbleText, actions);
    root.append(ring, bubble);
    document.body.append(root);
  }
  if (!wired) {
    wired = true;
    window.addEventListener("resize", render);
    window.addEventListener("scroll", render, true);   // 捕获阶段——内部滚动容器也跟随
    window.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && curTarget) {
        // ESC = 「我知道了」同语义：收起 + onDismiss（步骤记忆——⛔ 只清不记则 1.2s 后
        // refreshGuide 重亮，玩家按 ESC 像失灵——b200b 走查 F2b 实锤当场修）
        const cb = onDismiss;
        spotlightClear();
        cb?.();
      }
    });
    bubbleBtn?.addEventListener("click", () => {
      const cb = onDismiss;
      spotlightClear();
      cb?.();
    });
  }
}

function roundedHole(x: number, y: number, w: number, h: number): string {
  const r = Math.min(RADIUS, w / 2, h / 2);
  return `M${x + r} ${y} H${x + w - r} A${r} ${r} 0 0 1 ${x + w} ${y + r} `
    + `V${y + h - r} A${r} ${r} 0 0 1 ${x + w - r} ${y + h} `
    + `H${x + r} A${r} ${r} 0 0 1 ${x} ${y + h - r} V${y + r} A${r} ${r} 0 0 1 ${x + r} ${y} Z`;
}

function render(): void {
  if (!root || !pathEl || !ring || !bubble || !curTarget) return;
  const t = curTarget;
  if (!t.isConnected) { spotlightClear(); return; }
  const box = t.getBoundingClientRect();
  if (box.width <= 0 && box.height <= 0) { spotlightClear(); return; }   // 隐藏面板里的目标——不亮
  const w = window.innerWidth, h = window.innerHeight;
  const x = Math.max(0, box.left - PAD), y = Math.max(0, box.top - PAD);
  const bw = Math.min(box.width + PAD * 2, w - x), bh = Math.min(box.height + PAD * 2, h - y);
  if (!svgEl) { spotlightClear(); return; }
  svgEl.setAttribute("width", String(w));
  svgEl.setAttribute("height", String(h));
  svgEl.setAttribute("viewBox", `0 0 ${w} ${h}`);
  pathEl.setAttribute("d", `M0 0 H${w} V${h} H0 Z ` + roundedHole(x, y, bw, bh));
  ring.style.left = `${x}px`;
  ring.style.top = `${y}px`;
  ring.style.width = `${bw}px`;
  ring.style.height = `${bh}px`;
  // 气泡定位：先量自身尺寸再摆位——先下后上，两侧夹紧
  bubble.style.visibility = "hidden";
  bubble.style.left = "0px";
  bubble.style.top = "0px";
  const bw2 = bubble.offsetWidth, bh2 = bubble.offsetHeight;
  let bx = x + bw / 2 - bw2 / 2;
  bx = Math.min(Math.max(EDGE, bx), w - bw2 - EDGE);
  let by = y + bh + GAP;
  if (by + bh2 > h - EDGE && y - GAP - bh2 >= EDGE) by = y - GAP - bh2;   // 下方放不下 → 上方
  by = Math.min(Math.max(EDGE, by), h - bh2 - EDGE);
  bubble.style.left = `${bx}px`;
  bubble.style.top = `${by}px`;
  bubble.style.visibility = "";
}

export function spotlightShow(target: Element, text: string, opts?: { onDismiss?: () => void }): void {
  ensureDom();
  if (!root || !bubbleText) return;
  curTarget = target;
  onDismiss = opts?.onDismiss ?? null;
  bubbleText.textContent = text;
  root.hidden = false;
  if (target.isConnected && typeof target.scrollIntoView === "function") {
    target.scrollIntoView({ block: "center", behavior: "smooth" });
  }
  render();
}

export function spotlightClear(): void {
  if (root) root.hidden = true;
  curTarget = null;
  onDismiss = null;
}

export function spotlightActive(): boolean {
  return curTarget !== null;
}
