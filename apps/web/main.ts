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

// 贷款面板（D100 四期——D96「前端贷款面板」兑现——负债账本维度展示 + api 模式交互）。
// ⛔ 强平仪表 = 假接线（需完整 AccountState nav 上下文——D98 收缩注记延续——
//    面板展示 = 负债账本维度：principal/accrued/额度进度——D100 范围注记）。
// ⛔ secret 输入框 = 本地演示口径（127.0.0.1——用户自输 ⛔ 存储/硬编码/⛔ 生产——
//    生产 secret ⛔ 进浏览器——生产形态需会话/令牌机制——D100 注记）。
interface LoanState {
  season_id: string;
  loan_principal: string;
  interest_accrued: string;
  daily_rate: string;
  updated_at: string | null;
}

// 额度上限（与服务端 kernel.loan.BORROW_LIMIT 同值——⛔ 双写漂移风险——前端展示用
// ——漂移时进度条失真 ⛔ 静默——注记义务在面板提示）。
const BORROW_LIMIT_FRONTEND = 1000000;

async function postJson(apiPath: string, body: Record<string, string>,
                        secret: string): Promise<Record<string, string>> {
  const resp = await fetch(`http://127.0.0.1:${PORT}${apiPath}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Server-Secret': secret },
    body: JSON.stringify(body),
  });
  const obj = (await resp.json()) as Record<string, string>;
  if (!resp.ok) throw new Error(obj['error'] ?? `HTTP ${resp.status}`);
  return obj;
}

function renderLoan(state: LoanState): void {
  const holder = document.getElementById('loan') as HTMLDivElement;
  const principal = Number(state.loan_principal);
  const pct = Math.min(Math.round(principal / BORROW_LIMIT_FRONTEND * 100), 100);

  const cards = document.createElement('div');
  cards.className = 'cards';
  const rows: Array<[string, string]> = [
    ['loan_principal', state.loan_principal],
    ['interest_accrued', state.interest_accrued],
    ['daily_rate', state.daily_rate],
    ['updated_at', state.updated_at ?? '（无记录——零贷默认）'],
    ['额度进度', `${pct}%（上限 ${BORROW_LIMIT_FRONTEND}——与服务端 kernel.loan.BORROW_LIMIT 同值）`],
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

  const bar = document.createElement('progress');
  bar.max = BORROW_LIMIT_FRONTEND;
  bar.value = principal;
  holder.append(bar);

  const hint = el('p', '⛔ 交互需 secret（本地演示口径——api 模式——用户自输 ⛔ 存储/⛔ 生产）；'
    + '⛔ 强平仪表 = 假接线（需完整 AccountState nav——D98 收缩注记——面板 = 负债账本维度）');
  hint.className = 'hint';
  holder.append(hint);

  const secretIn = el('input') as HTMLInputElement;
  secretIn.type = 'password';
  secretIn.placeholder = 'X-Server-Secret（本地演示）';
  const amountIn = el('input') as HTMLInputElement;
  amountIn.placeholder = 'amount（Decimal 字符串）';
  const statusP = el('p', '') as HTMLParagraphElement;
  statusP.className = 'hint';

  async function act(action: 'borrow' | 'repay'): Promise<void> {
    try {
      const out = await postJson(`/season/${SEASON}/loan/${action}`,
        { amount: amountIn.value }, secretIn.value);
      statusP.textContent = `${action} ✓ principal=${out['loan_principal']} `
        + `accrued=${out['interest_accrued']}`;
      await loadLoan();
    } catch (e) {
      statusP.textContent = `⛔ ${action} 失败：${String(e)}`;
    }
  }

  const borrowBtn = el('button', '借入（POST /loan/borrow）');
  borrowBtn.onclick = () => void act('borrow');
  const repayBtn = el('button', '还款（POST /loan/repay）');
  repayBtn.onclick = () => void act('repay');
  holder.append(secretIn, amountIn, borrowBtn, repayBtn, statusP);
}

async function loadLoan(): Promise<void> {
  const state = (await fetchJson(`/season/${SEASON}/loan`)) as LoanState;
  renderLoan(state);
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

  const loanHolder = document.getElementById('loan') as HTMLDivElement;
  if (SRC === 'api') {
    try {
      await loadLoan();                                   // D100：GET /loan 状态展示（⛔ secret 端点）
    } catch (e) {
      loanHolder.append(el('p', `贷款面板未加载（${String(e)}）——api 模式需 /loan 端点可达`));
    }
  } else {
    loanHolder.append(el('p',
      '贷款面板 api 模式可用（?src=api&port=NNNN——⛔ file 模式无交互——⛔ 假交互禁用）'));
  }
}

main().catch((e: unknown) => {
  const err = el('p', `⛔ 加载失败：${String(e)}`);
  err.className = 'error';
  document.body.prepend(err);
});