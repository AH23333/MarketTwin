// src/theme.ts —— 三主题切换（B087 用户裁决：terminal/finance/retro 可切换——D122）。
// 持久化 localStorage "mt.theme"（file:// 沙箱拒绝时静默退化 = 本会话内可切）。
// ⛔ 服务端相关状态进 localStorage（D68/I6 精神：本地只存显示偏好）。

export type ThemeName = "terminal" | "finance" | "retro";
export const THEMES: ThemeName[] = ["terminal", "finance", "retro"];
const KEY = "mt.theme";

let current: ThemeName = read();
const listeners: Array<(t: ThemeName) => void> = [];

function read(): ThemeName {
  // URL ?theme= 显式口径（截图取证/分享链接用——不写入持久化，⛔ 污染用户偏好）
  const q = new URLSearchParams(location.search).get("theme");
  if (q === "finance" || q === "retro" || q === "terminal") return q;
  try {
    const v = localStorage.getItem(KEY);
    if (v === "finance" || v === "retro" || v === "terminal") return v;
  } catch { /* 沙箱拒绝——缺省 terminal */ }
  return "terminal";
}

export function getTheme(): ThemeName { return current; }

export function applyTheme(t: ThemeName, persist = true): void {
  current = t;
  document.documentElement.dataset.theme = t;
  if (persist) {
    try { localStorage.setItem(KEY, t); } catch { /* 本地偏好存不上不影响本会话切换 */ }
  }
  for (const f of listeners) f(t);
}

export function onThemeChange(f: (t: ThemeName) => void): void { listeners.push(f); }

/** 顶栏段控件接线（radiogroup 语义——键盘可达） */
export function wireThemeSeg(container: HTMLElement, afterSwitch?: () => void): void {
  const buttons = [...container.querySelectorAll<HTMLButtonElement>("button[data-theme]")];
  const sync = (t: ThemeName): void => {
    for (const b of buttons) b.setAttribute("aria-checked", b.dataset.theme === t ? "true" : "false");
  };
  sync(current);
  for (const b of buttons) {
    b.addEventListener("click", () => {
      const t = (b.dataset.theme ?? "terminal") as ThemeName;
      if (t !== current) { applyTheme(t); afterSwitch?.(); }
    });
  }
  onThemeChange(sync);
}
