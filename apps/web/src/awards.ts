// src/awards.ts —— B210/C11（游戏感增强批）：成就达成通知——达成时刻有感知（原仅档案墙静态展示）。
// 口径：
// - 检测 = 事件驱动零轮询：成交回执/推进/结算回执后 checkAchievements()（GET /player 现读 diff）；
//   主控台档案现读（含 C6 自动现读）直接 notifyAchievements(r.achievements)——成就集变化即横幅；
// - 已见集 = localStorage mt.ach.seen.{pid}（本机持久——同枚只庆一次）；
//   seedAchievements()（boot/登录成功后）静默播种既有成就 ⛔ 老成就假庆祝（首次 B210 升级面）；
// - 横幅文案 ⛔ 前端第二套成就名：名称 = 服务端 GET /player 单源（G87 注册表纪律）；
// - 排队逐枚：一次一枚（~4.5s 自动收），点击跳「游戏主控台」档案区（mt:goto-tab——panels ⛔ import main 单向依赖）；
// - 游客（隐式 mvp-player）/无档案 GET /player 404 ⇒ 静默（无成就面——⛔ 报错轰炸）。

import { api, getPlayerId } from "./api.js";
import { el } from "./ui.js";
import type { PlayerAchievementView } from "./types.js";
import { sfx } from "./audio.js";

const seenKey = (pid: string): string => `mt.ach.seen.${pid}`;

function loadSeen(pid: string): Set<string> {
  try {
    const raw = JSON.parse(localStorage.getItem(seenKey(pid)) ?? "[]");
    return new Set(Array.isArray(raw) ? raw.filter((x): x is string => typeof x === "string") : []);
  } catch {
    return new Set<string>();
  }
}

function saveSeen(pid: string, seen: Set<string>): void {
  try {
    localStorage.setItem(seenKey(pid), JSON.stringify([...seen]));
  } catch { /* 存不上不阻塞——本次会话内存集仍生效（下次再播一次可容忍） */ }
}

// ---- 横幅队列（一次一枚——多枚达成排队逐枚庆祝，4.5s 自动收） ----
const queue: PlayerAchievementView[] = [];
let showing = false;

function pump(): void {
  if (showing) return;
  const a = queue.shift();
  if (!a) return;
  showing = true;
  sfx("ach");   // B210/C10：成就琶音
  let holder = document.getElementById("toasts");
  if (!holder) {
    holder = el("div", { className: "toast-holder" });
    holder.id = "toasts";
    document.body.append(holder);
  }
  const b = el("div", { className: "toast toast-ach", attrs: { role: "status", title: "点击查看档案（游戏主控台）" } });
  b.append(
    el("div", { text: `🏆 达成成就：${a.name} · ${a.season_id}` }),
    el("div", { className: "ach-sub", text: "点击查看档案 →" }),
  );
  const done = (): void => {
    if (!b.isConnected) return;
    b.classList.remove("show");
    setTimeout(() => {
      b.remove();
      showing = false;
      pump();
    }, 320);
  };
  b.addEventListener("click", () => {
    done();
    window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel: "p-console" } }));
  });
  holder.append(b);
  requestAnimationFrame(() => b.classList.add("show"));
  setTimeout(done, 4500);
}

// 成就集现读 diff——新达成者入队横幅；已见集缺位（本机无记录）按空集 diff（首次成就照庆）
export function notifyAchievements(list: PlayerAchievementView[]): void {
  const pid = getPlayerId();
  if (!pid) return;
  const seen = loadSeen(pid);
  let fresh = 0;
  for (const a of list) {
    const k = `${a.achievement_id}|${a.season_id}`;
    if (seen.has(k)) continue;
    seen.add(k);
    queue.push(a);
    fresh++;
  }
  if (!fresh) return;
  saveSeen(pid, seen);
  pump();
}

// 事件驱动现读检测（成交/推进/结算回执后调用——fire-and-forget，⛔ 轮询）
export async function checkAchievements(): Promise<void> {
  const pid = getPlayerId();
  if (!pid) return;
  try {
    notifyAchievements((await api.player(pid)).achievements);
  } catch { /* 游客/无档案 404——静默（无成就面） */ }
}

// 静默播种（boot/登录成功后）：已见集缺位 ⇒ 写入既有成就 ⛔ 老成就假庆祝
export async function seedAchievements(): Promise<void> {
  const pid = getPlayerId();
  if (!pid) return;
  try {
    if (localStorage.getItem(seenKey(pid)) !== null) return;
  } catch {
    return;
  }
  try {
    saveSeen(pid, new Set((await api.player(pid)).achievements.map((a) => `${a.achievement_id}|${a.season_id}`)));
  } catch { /* 游客/无档案 404——同 checkAchievements 静默 */ }
}
