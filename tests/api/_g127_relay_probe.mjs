// tests/api/_g127_relay_probe.mjs —— G127⑦ 行为臂驱动（B255/R-06 后半，卷 23）。
// headless Edge/Chrome CDP 真跑（node ≥21 内建 WebSocket/fetch——零依赖 ⛔ puppeteer）：
// 开局页游客直进 → 交易台真实 UI 填单买入 → 首胜回执滚进视口 → 四点采样
// （~0.2/1.7/3.7/5.2s——跨过 3.3s 接力点）scrollY + 回执 rect。
// stdout 末行 = 判定 JSON（pytest 侧断言）；异常 ⇒ 非 0 退出 + stderr。
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import { createServer } from "node:net";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const EDGE = process.env.MT_EDGE_PATH;
const PAGE_URL = process.env.MT_PAGE_URL;
const TRADE_SYM = process.env.MT_TRADE_SYM ?? "3000001";
const TRADE_DATE = process.env.MT_TRADE_DATE ?? "2026-01-05";
if (!EDGE || !PAGE_URL) {
  console.error("MT_EDGE_PATH / MT_PAGE_URL 未给（pytest 侧负责注入）");
  process.exit(2);
}

const freePort = () => new Promise((resolve, reject) => {
  const s = createServer();
  s.once("error", reject);
  s.listen(0, "127.0.0.1", () => {
    const p = s.address().port;
    s.close(() => resolve(p));
  });
});

const cdpPort = await freePort();
const profile = mkdtempSync(join(tmpdir(), "mt-g127-edge-"));
const browser = spawn(EDGE, [
  "--headless=new",
  `--remote-debugging-port=${cdpPort}`,
  `--user-data-dir=${profile}`,
  "--no-first-run",
  "--no-default-browser-check",
  "--disable-gpu",
  "--window-size=800,600",
  "about:blank",
], { stdio: "ignore" });

// B256 卫生刀：profile 用毕即清（rmSync maxRetries——Windows 浏览器子进程延迟放锁）；
// B255 首版漏此步 ⇒ 每跑漏一份 Edge profile（~34MB）——C 盘塞满后 DuckDB 写 temp
// 炸「磁盘空间不足」假红（全量裸跑实锤：1023 绿 + G127⑦ 环境伤）。
const cleanupProfile = () => {
  try {
    rmSync(profile, { recursive: true, force: true, maxRetries: 6, retryDelay: 300 });
  } catch { /* 尽力清——锁未放则留给系统 temp 清扫（⛔ 因此失败） */ }
};

const finish = (verdict) => {
  console.log(JSON.stringify(verdict));
  try { browser.kill(); } catch { /* 已退 */ }
  cleanupProfile();
  process.exit(0);
};

try {
  let up = false;
  for (let i = 0; i < 80 && !up; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${cdpPort}/json/version`);
      up = r.ok;
    } catch { /* 未就绪 */ }
    if (!up) await sleep(250);
  }
  if (!up) finish({ ok: false, why: "浏览器 CDP 端点未就绪（80×250ms）" });
  const res = await fetch(
    `http://127.0.0.1:${cdpPort}/json/new?${encodeURIComponent(PAGE_URL)}`,
    { method: "PUT" });
  if (!res.ok) finish({ ok: false, why: `/json/new ${res.status}` });
  const tab = await res.json();
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("CDP WebSocket 连接失败"));
  });
  let seq = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id !== undefined && pending.has(m.id)) {
      pending.get(m.id)(m);
      pending.delete(m.id);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++seq;
    pending.set(id, (m) => (m.error
      ? reject(new Error(`${method}: ${JSON.stringify(m.error)}`))
      : resolve(m.result)));
    ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate",
      { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) {
      throw new Error(`页面执行异常：${JSON.stringify(r.exceptionDetails).slice(0, 500)}`);
    }
    return r.result.value;
  };
  await send("Runtime.enable");
  await sleep(500);   // 模块加载 + 首帧

  const verdict = await evalJs(`(async () => {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const byText = (sel, txt) =>
      [...document.querySelectorAll(sel)].find((b) => b.textContent.includes(txt));
    let guest = null;
    for (let i = 0; i < 60 && !guest; i++) {
      guest = byText("button", "游客直接玩");
      if (!guest) await sleep(250);
    }
    if (!guest) return { ok: false, why: "开局页游客钮未现（SRC=api 开局页未渲染？）" };
    guest.click();
    await sleep(400);
    const tab = byText("#tabs button", "交易");
    if (!tab) return { ok: false, why: "交易页签未现" };
    tab.click();
    await sleep(800);
    const panel = document.getElementById("p-trade");
    if (!panel || panel.hidden) return { ok: false, why: "交易面板未开" };
    const sym = document.getElementById("trade-sym");
    const qty = document.getElementById("trade-qty");
    const day = document.querySelector("#trade-form-card input[type=date]");
    if (!sym || !qty || !day) return { ok: false, why: "下单表单控件缺" };
    sym.value = ${JSON.stringify(TRADE_SYM)};
    qty.value = "100";
    day.value = ${JSON.stringify(TRADE_DATE)};
    const buy = [...document.querySelectorAll("#trade-form-card button")]
      .find((b) => b.textContent.trim() === "买入");
    if (!buy) return { ok: false, why: "买入钮未现" };
    window.scrollTo(0, 0);   // 采样基准归零：回执 center 滚动后 scrollY > 0 = 场景在场硬前提
    buy.click();
    const receipt = document.getElementById("fill-receipt");
    let shown = false;
    for (let i = 0; i < 60 && !shown; i++) {
      shown = !!receipt && !receipt.hidden && receipt.textContent.length > 0;
      if (!shown) await sleep(250);
    }
    if (!shown) {
      const st = document.getElementById("trade-status");
      return { ok: false, why: "回执未现（成交未成？）", status: st ? st.textContent : "" };
    }
    const t0 = performance.now();
    const sample = () => {
      const r = receipt.getBoundingClientRect();
      return { t: Math.round(performance.now() - t0),
               scrollY: Math.round(window.scrollY),
               top: Math.round(r.top), bottom: Math.round(r.bottom),
               vh: window.innerHeight,
               inView: r.bottom > 0 && r.top < window.innerHeight };
    };
    const samples = [];
    samples.push(sample());
    await sleep(1500); samples.push(sample());
    await sleep(2000); samples.push(sample());   // ~3.7s：跨过 3.3s 接力点
    await sleep(1500); samples.push(sample());   // ~5.2s：终态定格
    return { ok: true, samples };
  })()`);

  finish(verdict);
} catch (e) {
  console.error(String(e && e.stack ? e.stack : e));
  try { browser.kill(); } catch { /* 已退 */ }
  cleanupProfile();
  process.exit(1);
}
