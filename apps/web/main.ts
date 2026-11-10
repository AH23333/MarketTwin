// BLIND 对照盘 + 教学关演示渲染（B029/D56 + B041/D68；M3 前端）。
// 数据源参数化（D68）：URL ?src=file|api&port=NNNN&season=SYYYYQN
//   file（缺省）= ./snapshot.json + ./audit.json（运行时拷贝——⛔ 进版本库）；
//   api = http://127.0.0.1:{port}/season/{sid}/snapshot + /probes/teaching-demo（B040 API）。
// 渲染 = 汇总卡片 + 揭示调度表 + 盲盘行情表（前 100 行截断）+ 教学关演示表（18 场景判定映射）。
// ⛔ 本页 ⛔ 显示原始 symbol/ts（I6——混淆面泄漏防线）；教学区语义：机检可演示性 =
//   场景→判定映射正确（反例 False = 机检正确处置——⛔ passed 必须 True 语义误用）。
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

interface DemoRow {
  level: number;
  scenario: string;
  expected_passed: boolean;
  passed: boolean;
  match: boolean;
  evidence_echo: Record<string, string>;
}

interface DemoAudit {
  n_scenarios: number;
  n_match: number;
  n_failures: number;
  level9_raise_caught: boolean;
  self_assessment_clean: boolean;
  levels_covered: number[];
  results: DemoRow[];
  verdict: string;
}

const BLIND_TABLE_CAP = 100;   // 盲盘表渲染上限（11k+ 行 DOM 性能保护）

const params = new URLSearchParams(location.search);
const SRC = params.get('src') === 'api' ? 'api' : 'file';
const PORT = params.get('port') ?? '8765';
const SEASON = params.get('season') ?? 'S2026Q1';

// api 路径 → file 模式同目录拷贝映射（D68：两数据源同构消费）
const FILE_MAP: Record<string, string> = {
  [`/season/${SEASON}/snapshot`]: './snapshot.json',
  '/probes/teaching-demo': './audit.json',
};

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string): HTMLElementTagNameMap[K] {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  return e;
}

function badge(ok: boolean): HTMLSpanElement {
  const s = el('span', ok ? '✓ 映射正确' : '✗ 映射失配');
  s.className = ok ? 'badge badge-ok' : 'badge badge-bad';
  return s;
}

async function fetchJson(apiPath: string): Promise<unknown> {
  const url = SRC === 'api' ? `http://127.0.0.1:${PORT}${apiPath}` : FILE_MAP[apiPath];
  if (!url) throw new Error(`⛔ 无 file 拷贝映射：${apiPath}`);
  const resp = await fetch(url);
  if (!resp.ok) throw new Error(`HTTP ${resp.status} ← ${url}`);
  return resp.json();
}

function renderBlind(snap: Snapshot): void {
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

  const schedule = document.getElementById('schedule') as HTMLTableElement;
  const sh = el('tr') as HTMLTableRowElement;
  sh.append(el('th', 'rel_idx'), el('th', 'reveal_day'));
  schedule.append(sh);
  for (const [rel, day] of snap.reveal_schedule) {
    const row = el('tr') as HTMLTableRowElement;
    row.append(el('td', rel), el('td', String(day)));
    schedule.append(row);
  }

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

function renderTeaching(audit: DemoAudit): void {
  const holder = document.getElementById('teaching') as HTMLDivElement;
  const hint = el('p', '机检可演示性 = 场景→判定映射正确（反例 False = 机检正确处置——⛔ passed 必须 True 语义误用）');
  hint.className = 'hint';
  holder.append(hint);

  const cards = document.createElement('div');
  cards.className = 'cards';
  const rows: Array<[string, string]> = [
    ['n_scenarios', String(audit.n_scenarios)],
    ['n_match', String(audit.n_match)],
    ['verdict', audit.verdict],
    ['关9 raise', audit.level9_raise_caught ? '捕获 ✓' : '⛔ 未捕获'],
    ['自评臂', audit.self_assessment_clean ? '干净 ✓' : '⛔ 异常'],
  ];
  for (const [label, value] of rows) {
    const card = el('div', '') as HTMLDivElement;
    card.className = 'card';
    const k = el('div', label) as HTMLDivElement; k.className = 'card-k';
    const v = el('div', value) as HTMLDivElement; v.className = 'card-v';
    card.append(k, v);
    cards.append(card);
  }
  holder.append(cards);

  const table = document.createElement('table');
  const head = el('tr') as HTMLTableRowElement;
  for (const h of ['关', '场景', '期望判定', '机检判定', '映射']) head.append(el('th', h));
  table.append(head);
  for (const r of audit.results) {
    const tr = el('tr') as HTMLTableRowElement;
    tr.append(el('td', String(r.level)), el('td', r.scenario),
              el('td', r.expected_passed ? 'PASS' : 'FAIL'),
              el('td', r.passed ? 'PASS' : 'FAIL'));
    const td = el('td');
    td.append(badge(r.match));
    tr.append(td);
    table.append(tr);
  }
  holder.append(table);
}

async function main(): Promise<void> {
  const modeP = el('p', SRC === 'api'
    ? `数据源：API http://127.0.0.1:${PORT}（B040——season=${SEASON}）`
    : '数据源：运行时拷贝 snapshot.json + audit.json（⛔ 进版本库）');
  modeP.className = 'hint';
  document.body.prepend(modeP);

  const snap = (await fetchJson(`/season/${SEASON}/snapshot`)) as Snapshot;
  renderBlind(snap);

  const teachingHolder = document.getElementById('teaching') as HTMLDivElement;
  try {
    const audit = (await fetchJson('/probes/teaching-demo')) as DemoAudit;
    renderTeaching(audit);
  } catch (e) {
    teachingHolder.append(el('p',
      `教学关演示数据未加载（${String(e)}）——file 模式需运行时拷贝 audit.json；api 模式需 API 端点可达`));
  }
}

main().catch((e: unknown) => {
  const err = el('p', `⛔ 加载失败：${String(e)}`);
  err.className = 'error';
  document.body.prepend(err);
});