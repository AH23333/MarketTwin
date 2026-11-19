// src/audio.ts —— B210/C10（游戏感增强批）：WebAudio 合成音效（零素材依赖——oscillator+gain envelope）。
// 口径：
// - 默认开（游戏定位——短促轻量 0.15 峰值 ⛔ 长音轰炸）；顶栏 🔊/🔇 开关（localStorage mt.muted 持久）；
// - 🔇 状态下零 AudioContext 创建（isMuted 先闸——G113 静态棘轮守）；
// - AudioContext 惰性创建：首次 sfx 调用才建（事件驱动天然带用户手势——下单/开箱/结算皆点击触发）；
//   被动路径触发的音效若 context suspended（无手势 resume 失败）⇒ 静默跳过 ⛔ 强制 resume 打扰；
// - 四音：fill 成交确认（双音上行）/ ach 成就横幅（三连琶音）/ unbox 开箱揭幕（扫频唰）/ settle 结算回执（低锣）。

const MUTE_KEY = "mt.muted";

export function isMuted(): boolean {
  try {
    return localStorage.getItem(MUTE_KEY) === "1";
  } catch {
    return false;   // file:// 沙箱不可存 ⇒ 缺省开（游戏定位）
  }
}

export function toggleMuted(): boolean {
  const next = !isMuted();
  try {
    if (next) localStorage.setItem(MUTE_KEY, "1");
    else localStorage.removeItem(MUTE_KEY);
  } catch { /* 存不上不阻塞——当次会话按新态走 */ }
  return next;
}

let ctx: AudioContext | null = null;

function tone(cx: AudioContext, freq: number, at: number, dur: number, peak = 0.15, type: OscillatorType = "sine"): void {
  const t0 = cx.currentTime + at;
  const osc = cx.createOscillator();
  const g = cx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, t0);
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(peak, t0 + 0.02);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  osc.connect(g);
  g.connect(cx.destination);
  osc.start(t0);
  osc.stop(t0 + dur + 0.05);
}

export type SfxKind = "fill" | "ach" | "unbox" | "settle";

export function sfx(kind: SfxKind): void {
  if (isMuted()) return;   // 🔇 先闸——零 AudioContext 创建
  if (!ctx) ctx = new AudioContext();
  const cx = ctx;
  const play = (): void => {
    if (cx.state !== "running") return;   // 无手势 resume 失败 ⇒ 静默跳过
    if (kind === "fill") {
      tone(cx, 660, 0, 0.12);
      tone(cx, 880, 0.09, 0.14);
    } else if (kind === "ach") {
      tone(cx, 523.25, 0, 0.14);
      tone(cx, 659.25, 0.11, 0.14);
      tone(cx, 783.99, 0.22, 0.22);
    } else if (kind === "unbox") {
      const t0 = cx.currentTime;
      const osc = cx.createOscillator();
      const g = cx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(300, t0);
      osc.frequency.exponentialRampToValueAtTime(900, t0 + 0.2);
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(0.15, t0 + 0.03);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.24);
      osc.connect(g);
      g.connect(cx.destination);
      osc.start(t0);
      osc.stop(t0 + 0.3);
    } else {
      tone(cx, 196, 0, 0.6, 0.18);
      tone(cx, 98, 0.02, 0.7, 0.12);
    }
  };
  if (cx.state === "suspended") {
    void cx.resume().then(play, () => undefined);
  } else {
    play();
  }
}
