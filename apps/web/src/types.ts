// src/types.ts —— 前后端契约形态（唯一出处 = packages/api/server.py 现读响应构造段）。
// 规范口径：work/01 §API / D68（数据源参数化）/ D100、D104、D106（面板面）。
// ⛔ 在本文件发明服务端不存在的字段；服务端字段演进时此处随动（新增可选 `?` 而非改写必填）。

export interface BlindBar {
  symbol_id: string;   // rand_id（混淆面，I6：⛔ 原始 symbol）
  ts: string;          // B-0001 形（混淆 rel_idx）
  open: string; high: string; low: string; close: string;
  volume: number;
}

export interface Snapshot {
  blind_bars: BlindBar[];
  season_id: string;
  reveal_schedule: Array<[string, number]>;
  // 快照键演进注记（D65）：现行注册快照仅含上三键 +（个别目录）sentiment_enabled——
  // ⛔ 依赖不存在的 equity_curve/stats 键（那是旧设计稿形态，以盘上现读为准）。
  sentiment_enabled?: boolean;
  sentiment_signals?: Array<{ rand_id: string; rel_idx: string; direction: number }>;
}

export interface DemoRow {
  level: number;
  scenario: string;
  expected_passed: boolean;
  passed: boolean;
  match: boolean;
  evidence_echo?: Record<string, string | boolean | number>;
}

export interface DemoAudit {
  n_scenarios: number;
  n_match: number;
  n_failures: number;
  level9_raise_caught: boolean;
  self_assessment_clean: boolean;
  levels_covered: number[];
  results: DemoRow[];
  failures?: unknown[];
  verdict: string;
}

// 视图命名（G008/D30 防线：WIRE 契约类名 Bar/Fill/Reject/Position/AccountState 等 ⛔ 在此手写；
// 下列 interface 是 HTTP 响应投影形——*View 后缀显式分道，⛔ 与契约语义混同）
// ⚠ 盘上契约现读（B087 浏览器实测咬出）：GET /account positions 仅 symbol_id/qty/cost_basis
// ——avail_qty 只在成交回执 positions 字段出现（server.py 349-358 vs 572-575 两形状不同）
export interface PositionView {
  symbol_id: string; qty: number; avail_qty?: number; cost_basis: string;
}

export interface PendingOrderView {
  order_id: string; symbol_id: string; side: string; type: string; qty: number;
  tif: string; limit_price: string | null; stop_price: string | null;
}

// GET /season/{sid}/account —— 服务端权威（D106：⛔ 前端重算净值口径；margin 复用 ⛔ 第二套）
export interface AccountStateView {
  season_id: string; account_id: string;
  cash: string;
  positions: PositionView[];
  loan_principal: string; loan_interest_accrued: string;
  pending_orders: PendingOrderView[];
  margin_ratio: string | null;
  nav: string;
}

export interface LoanState {
  season_id: string;
  loan_principal: string;
  interest_accrued: string;
  daily_rate: string;
  updated_at: string | null;
}

// POST /trade/{buy|sell} 与 /trade/advance 共用响应形
export interface FillView {
  order_id: string; qty: number; price: string; costs_total: string;
  symbol_id?: string;
}
export interface RejectView {
  order_id: string; reason: string; attempted_qty: number;
}
export interface TradeResult {
  season_id: string; action: string;
  symbol_id?: string;
  trade_date: string;
  fills: FillView[]; rejects: RejectView[]; pending: PendingOrderView[];
  cash: string; nav: string;
  positions?: PositionView[];
}

// POST /season/{sid}/settle
export interface DivergeDetail { client: string | null; server: string; }

export interface SettleResult {
  official: Record<string, string>;
  divergence: Record<string, DivergeDetail>;
  diverged: boolean;
  loan: { interest_accrued: string; loan_principal: string } | null;
  margin_call: boolean | null;
  liquidation: {
    triggered: boolean;
    sold: Array<{ symbol_id: string; qty: number; price: string; costs_total: string }>;
    auto_repay: boolean;
    repaid: { amount: string } | null;
    ratio_after: string | null;
  } | null;
  recompute: string;
}

// POST /season/{sid}/rank
export interface RankResult {
  official: { value: string; source: string };
  diagnostics: Record<string, string>;
  recompute: string;
}

// GET /season/{sid}/reveal/{n}
export interface RevealResult { season_id: string; schedule: Array<[string, number]>; }

// loan/borrow、loan/repay 响应（D102：cash 真联动）
export interface LoanActionResult {
  season_id: string; action: string; cash: string;
  loan_principal: string; interest_accrued: string;
}

// POST /season/{sid}/freeze
export interface FreezeResult {
  idempotent: boolean; season_id: string;
  experiment_N?: number; frozen_at?: string;
}

// GET /season/{sid}/manual —— 生成器说明书（docs/02 §7 屏 9——D163/D165/D166）
// Decimal 字段 = 字符串线格式（D20）——前端原样展示 ⛔ 重算；gate_readings = 服务端 audit 现读注入（D163 ⛔ 硬编码）
export interface ManualMetricsView {
  sharpe: string; cum_ret: string; max_dd: string;
}

export interface OracleUpperBoundView {
  sharpe: string; cum_ret: string; max_dd: string;
  picked: string[];
}

export interface GeneratorDividendView {
  n_players: number;
  median: string;
  threshold: string;
  verdict: "OK" | "RAISE_DIFFICULTY";
  suggestion: string[];
}

export interface GeneratorManualView {
  season_id: string;
  generator_family: string;
  noise_floor: number | null;
  baseline_suite: Record<string, ManualMetricsView>;
  oracle_upper_bound: OracleUpperBoundView;
  generator_dividend: GeneratorDividendView;
  gate_readings: Record<string, number>;
}

// POST /season/{sid}/backtest —— T1 积木 DSL 回测（D168/G077——B147 二期端点，P10 工作台消费）
// Decimal 字段 = 字符串线格式（D20）——前端原样展示 ⛔ 重算；
// experiment_N = 服务端 ExperimentLedger 记账（G036 ⛔ 重置/⛔ 客户端传）。
export interface BacktestMetricsView {
  sharpe: string;
  cum_ret: string;
  max_dd: string;
}

export interface BacktestResultView {
  season_id: string;
  experiment_N: number;
  metrics: BacktestMetricsView;
  n_ts: number;
  n_symbols: number;
  window: string;
}
