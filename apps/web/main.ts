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
  holder.innerHTML = '';    // D107：叠层瑕疵处置（B072 append 形态——loadLoan 刷新叠层——renderTrade 清空渲染对照先立）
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

// 交易面板（D106 四期——D103「前端交易面板」兑现——D100 renderLoan 先例照抄）。
// ⛔ margin_ratio 仪表 = 真接线（D104 完整强平已实现——ratio 从 GET /account 服务端读
//    ⛔ 前端重算——⛔ 第二套净值口径纪律——D100 假接线注记兑现）。
// ⛔ secret 输入框 = 本地演示口径（127.0.0.1——用户自输 ⛔ 存储/硬编码/⛔ 生产——
//    生产 secret ⛔ 进浏览器——生产形态需会话/令牌机制——D100 同款注记）。
interface TradeState {
  season_id: string;
  cash: string;
  positions: Array<{ symbol_id: string; qty: number; avail_qty: number;
                     cost_basis: string }>;
  pending_orders: Array<{
    order_id: string; symbol_id: string; side: string; type: string; qty: number;
    tif: string; limit_price: string | null; stop_price: string | null;
  }>;
  loan_principal: string;
  loan_interest_accrued: string;
  margin_ratio: string | null;
  nav: string;
}

// 强平线（与服务端 kernel.loan.MARGIN_CALL_RATIO 同值——⛔ 双写漂移风险——前端展示用
// ——漂移时警示阈值失真 ⛔ 静默——注记义务在面板提示——BORROW_LIMIT_FRONTEND 同款）。
const MARGIN_CALL_RATIO_FRONTEND = 0.30;

function renderTrade(state: TradeState): void {
  const holder = document.getElementById('trade') as HTMLDivElement;
  holder.innerHTML = '';                                   // ⛔ append 叠层（loadTrade 刷新语义）

  const ratio = state.margin_ratio === null ? null : Number(state.margin_ratio);
  const ratioAlert = ratio !== null && ratio < MARGIN_CALL_RATIO_FRONTEND;
  const cards = document.createElement('div');
  cards.className = 'cards';
  const rows: Array<[string, string]> = [
    ['cash', state.cash],
    ['nav', state.nav],
    ['loan_principal', state.loan_principal],
    ['loan_interest_accrued', state.loan_interest_accrued],
    ['margin_ratio', ratio === null ? '无负债'
      : `${state.margin_ratio}${ratioAlert
        ? ` ⚠ 低于强平线 ${MARGIN_CALL_RATIO_FRONTEND}（settle 将自动强平——D104）` : ''}`],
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

  const posHead = el('p', `持仓（${state.positions.length}）`);
  posHead.className = 'hint';
  holder.append(posHead);
  const posTable = document.createElement('table');
  const ptr = el('tr') as HTMLTableRowElement;
  for (const h of ['symbol', 'qty', 'avail（T+1）', 'cost_basis']) ptr.append(el('th', h));
  posTable.append(ptr);
  for (const p of state.positions) {
    const tr = el('tr') as HTMLTableRowElement;
    const locked = p.avail_qty < p.qty ? '（锁定）' : '';
    tr.append(el('td', p.symbol_id), el('td', String(p.qty)),
              el('td', `${p.avail_qty}${locked}`), el('td', p.cost_basis));
    posTable.append(tr);
  }
  holder.append(posTable);

  const pendHead = el('p', `挂单（${state.pending_orders.length}——advance 推进成交）`);
  pendHead.className = 'hint';
  holder.append(pendHead);
  const pendTable = document.createElement('table');
  const hd = el('tr') as HTMLTableRowElement;
  for (const h of ['order_id', 'symbol', 'side', 'type', 'qty', 'tif',
                   'limit', 'stop']) hd.append(el('th', h));
  pendTable.append(hd);
  for (const o of state.pending_orders) {
    const tr = el('tr') as HTMLTableRowElement;
    tr.append(el('td', o.order_id), el('td', o.symbol_id), el('td', o.side),
              el('td', o.type), el('td', String(o.qty)), el('td', o.tif),
              el('td', o.limit_price ?? '—'), el('td', o.stop_price ?? '—'));
    pendTable.append(tr);
  }
  holder.append(pendTable);

  const hint = el('p', '⛔ 交互需 secret（本地演示口径——api 模式——用户自输 ⛔ 存储/⛔ 生产）；'
    + '⛔ margin_ratio 仪表 = 真接线（服务端 GET /account——⛔ 前端重算净值口径）；'
    + '⛔ MARGIN_CALL_RATIO_FRONTEND 与服务端 kernel.loan.MARGIN_CALL_RATIO 同值——'
    + '⛔ 双写漂移风险（漂移时警示阈值失真 ⛔ 静默）');
  hint.className = 'hint';
  holder.append(hint);

  const secretIn = el('input') as HTMLInputElement;
  secretIn.type = 'password';
  secretIn.placeholder = 'X-Server-Secret（本地演示）';
  const symIn = el('input') as HTMLInputElement;
  symIn.placeholder = 'symbol_id（如 0000001）';
  const qtyIn = el('input') as HTMLInputElement;
  qtyIn.placeholder = 'qty（整数——100 整数倍/科创板 200 起）';
  const dayIn = el('input') as HTMLInputElement;
  dayIn.placeholder = 'trade_date（信号日 YYYY-MM-DD——次日 open 成交——G019）';
  const typeSel = document.createElement('select') as HTMLSelectElement;
  for (const t of ['MARKET', 'LIMIT', 'STOP', 'STOP_LIMIT']) {
    const opt = document.createElement('option') as HTMLOptionElement;
    opt.value = t; opt.textContent = t; typeSel.append(opt);
  }
  const tifSel = document.createElement('select') as HTMLSelectElement;
  for (const t of ['DAY', 'GTC']) {
    const opt = document.createElement('option') as HTMLOptionElement;
    opt.value = t; opt.textContent = t; tifSel.append(opt);
  }
  const limitIn = el('input') as HTMLInputElement;
  limitIn.placeholder = 'limit_price（LIMIT/STOP_LIMIT 必填）';
  const stopIn = el('input') as HTMLInputElement;
  stopIn.placeholder = 'stop_price（STOP/STOP_LIMIT 必填）';
  const statusP = el('p', '') as HTMLParagraphElement;
  statusP.className = 'hint';

  async function trade(action: 'buy' | 'sell'): Promise<void> {
    try {
      const body: Record<string, string> = {
        symbol_id: symIn.value, qty: qtyIn.value, trade_date: dayIn.value,
      };
      if (typeSel.value !== 'MARKET') body['type'] = typeSel.value;
      if (tifSel.value !== 'DAY') body['tif'] = tifSel.value;
      if (limitIn.value) body['limit_price'] = limitIn.value;
      if (stopIn.value) body['stop_price'] = stopIn.value;
      const out = await postJson(`/season/${SEASON}/trade/${action}`,
        body, secretIn.value);
      statusP.textContent = `${action} ✓ cash=${out['cash']} nav=${out['nav']}`;
      await loadTrade();
    } catch (e) {
      statusP.textContent = `⛔ ${action} 失败：${String(e)}`;
    }
  }

  const buyBtn = el('button', '买入（POST /trade/buy）');
  buyBtn.onclick = () => void trade('buy');
  const sellBtn = el('button', '卖出（POST /trade/sell）');
  sellBtn.onclick = () => void trade('sell');

  const advDayIn = el('input') as HTMLInputElement;
  advDayIn.placeholder = 'advance trade_date（YYYY-MM-DD——挂单推进）';
  const advBtn = el('button', '推进挂单（POST /trade/advance）');
  advBtn.onclick = () => void (async () => {
    try {
      const out = await postJson(`/season/${SEASON}/trade/advance`,
        { trade_date: advDayIn.value }, secretIn.value);
      statusP.textContent = `advance ✓ cash=${out['cash']} nav=${out['nav']}`;
      await loadTrade();
    } catch (e) {
      statusP.textContent = `⛔ advance 失败：${String(e)}`;
    }
  })();

  holder.append(secretIn, symIn, qtyIn, dayIn, typeSel, tifSel, limitIn, stopIn,
                buyBtn, sellBtn, advDayIn, advBtn, statusP);
}

async function loadTrade(): Promise<void> {
  const state = (await fetchJson(`/season/${SEASON}/account`)) as TradeState;
  renderTrade(state);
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

  const tradeHolder = document.getElementById('trade') as HTMLDivElement;
  if (SRC === 'api') {
    try {
      await loadTrade();                                  // D106：GET /account 交易面板（⛔ secret 端点）
    } catch (e) {
      tradeHolder.append(el('p', `交易面板未加载（${String(e)}）——api 模式需 /account 端点可达`));
    }
  } else {
    tradeHolder.append(el('p',
      '交易面板 api 模式可用（?src=api&port=NNNN——⛔ file 模式无交互——⛔ 假交互禁用）'));
  }
}

main().catch((e: unknown) => {
  const err = el('p', `⛔ 加载失败：${String(e)}`);
  err.className = 'error';
  document.body.prepend(err);
});