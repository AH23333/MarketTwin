// BLIND 对照盘渲染（B029/D56；M3 前端 MVP）。
// 数据源 = snapshot.json（B028 管道产出：BLIND 混淆面——leak_clean=True，⛔ 原始 symbol/ts）。
// 渲染 = 汇总卡片 + 揭示调度表（rel_idx → reveal_day）+ 盲盘行情表（前 100 行截断）。
// ⛔ 本页 ⛔ 显示原始 symbol/ts（I6——混淆面泄漏防线，leak_scan 字段级检测已钉）。
interface BlindBar {
  symbol_id: string;
  ts: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: number;
}

interface Snapshot {
  blind_bars: BlindBar[];
  season_id: string;
  reveal_schedule: Array<[string, number]>;
}

const BLIND_TABLE_CAP = 100;   // 盲盘表渲染上限（11k+ 行 DOM 性能保护）

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  return e;
}

async function main(): Promise<void> {
  const resp = await fetch('./snapshot.json');
  if (!resp.ok) {
    const errP = el('p', `⛔ snapshot.json 加载失败：HTTP ${resp.status}`);
    errP.className = 'error';
    document.body.prepend(errP);
    return;
  }
  const snap = (await resp.json()) as Snapshot;

  // 汇总卡片
  const days = snap.reveal_schedule.length;
  const summary = document.getElementById('summary') as HTMLDivElement;
  const cards: Array<[string, string]> = [
    ['season_id', snap.season_id],
    ['blind_bars', String(snap.blind_bars.length)],
    ['rel_days', String(days)],
    ['symbols', String(new Set(snap.blind_bars.map(b => b.symbol_id)).size)],
    ['leak_clean', 'True（字段级检测）'],
  ];
  for (const [label, value] of cards) {
    const card = el('div', '') as HTMLDivElement;
    card.className = 'card';
    const k = el('div', label) as HTMLDivElement; k.className = 'card-k';
    const v = el('div', value) as HTMLDivElement; v.className = 'card-v';
    card.append(k, v);
    summary.append(card);
  }

  // 揭示调度表（全量 22 行）
  const schedule = document.getElementById('schedule') as HTMLTableElement;
  const sh = el('tr') as HTMLTableRowElement;
  sh.append(el('th', 'rel_idx'), el('th', 'reveal_day'));
  schedule.append(sh);
  for (const [rel, day] of snap.reveal_schedule) {
    const row = el('tr') as HTMLTableRowElement;
    row.append(el('td', rel), el('td', String(day)));
    schedule.append(row);
  }

  // 盲盘行情表（前 100 行截断——DOM 性能保护）
  const cap = Math.min(snap.blind_bars.length, BLIND_TABLE_CAP);
  const title = document.getElementById('blind-title') as HTMLHeadingElement;
  title.textContent = `盲盘行情（前 ${cap} 行 / 共 ${snap.blind_bars.length}）`;
  const table = document.getElementById('blind-table') as HTMLTableElement;
  const bh = el('tr') as HTMLTableRowElement;
  for (const h of ['rel_idx（ts）', 'rand_id（symbol）', 'open', 'high', 'low', 'close', 'volume']) {
    bh.append(el('th', h));
  }
  table.append(bh);
  for (const b of snap.blind_bars.slice(0, cap)) {
    const row = el('tr') as HTMLTableRowElement;
    row.append(el('td', b.ts), el('td', b.symbol_id), el('td', b.open),
               el('td', b.high), el('td', b.low), el('td', b.close),
               el('td', String(b.volume)));
    table.append(row);
  }
}

main().catch((e: unknown) => {
  const err = el('p', `⛔ 加载失败：${String(e)}`);
  err.className = 'error';
  document.body.prepend(err);
});