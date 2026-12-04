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

// B178/D188 教学互动化三类型（公开面——进度 localStorage 客户端管）
export interface TeachingLevelMeta {
  level: number;
  kind: "action" | "choice" | "read";
  title: string;
}

export interface TeachingLevelPayload {
  level: number;
  kind: "action" | "choice" | "read";
  title: string;
  task: string;
  scenario: Record<string, string>;
  options: Array<{ id: string; label: string }>;
}

export interface TeachingAttempt {
  level: number;
  kind: "action" | "choice" | "read";
  passed: boolean;
  outcome: string;
  explanation: string;
  engine: { level: number; check_passed: boolean | null; evidence: Record<string, string> };
}

// D190（B181）第一局任务链：真实流程引导（完成态 = 服务端现读真实库派生
// ⛔ localStorage 打卡——join/first_fill/loan 三谓词 + 毕业关前两必做合取派生
// （B195/E3：loan 转选修 optional 键 ⛔ 拦毕业））
export interface TutorialQuest {
  no: number;
  key: "join" | "first_fill" | "loan" | "graduation";
  target: string;
  optional?: boolean;   // B195/E3：选修任务（不拦毕业——服务端 QUESTS 键）
  title: string;
  task: string;
  hint: string;
  passed: boolean;
  evidence: string;
}

export interface TutorialQuestStatus {
  season_id: string;
  player_id: string;
  quests: TutorialQuest[];
}

// 视图命名（G008/D30 防线：WIRE 契约类名 Bar/Fill/Reject/Position/AccountState 等 ⛔ 在此手写；
// 下列 interface 是 HTTP 响应投影形——*View 后缀显式分道，⛔ 与契约语义混同）
// B226/卷12 G-04：/account 与 /trade 回执 positions 两面同键（avail_qty additive 落位——
// T+1 可卖真值服务端现读）；avail_qty? 可缺省 = 旧响应/极端缺省面兜底（消费点 ?? qty）。
export interface PositionView {
  symbol_id: string; qty: number; avail_qty?: number; cost_basis: string;
}

// B224/D154：融券空头视图（唯一出处 = server.py _shorts_view——trade 四动作/advance/
// account 响应共用；金额 money 两位规范 Decimal 字符串）。fee_last_date = 最近计费日
// （未计费 null——诚实缺省 ⛔ 假日期）。
export interface ShortPositionView {
  symbol_id: string;
  qty: number;
  avg_entry_price: string;
  fee_paid: string;
  fee_last_date: string | null;
}

// B251/T-02（D158）：空头强平事件视图（server.py advance 响应手构 dict——
// kernel.shorts.ShortLiquidation dataclass 投影；触发 = 130% 维保线全平回补）。
export interface LiquidationView {
  symbol_id: string;
  qty: number;
  price: string;
  costs_total: string;
}

export interface PendingOrderView {
  order_id: string; symbol_id: string; side: string; type: string; qty: number;
  tif: string; limit_price: string | null; stop_price: string | null;
}

// GET /season/{sid}/account —— 服务端权威（D106：⛔ 前端重算净值口径；margin 复用 ⛔ 第二套）
// B224 接线（B223 审计实锤 additive 缺口）：player_id/shorts/short_margin_used 三键
// 服务端已在（D173/D154）而前端零消费——本批补接线（可选 `?`：旧响应无键 ⇒ 降级）。
export interface AccountStateView {
  season_id: string; account_id: string;
  player_id?: string;
  cash: string;
  positions: PositionView[];
  shorts?: ShortPositionView[];
  short_margin_used?: string;
  // B251/T-02（D158）：空头维保比例（130% 线——融券面板仪表数据源；服务端
  // 权威 ⛔ 前端重算）。null = 无空头（引擎 None 语义透传——仪表整行隐藏）；
  // 旧响应缺键 ⇒ 跳过降级。
  maintenance_ratio?: string | null;
  loan_principal: string; loan_interest_accrued: string;
  pending_orders: PendingOrderView[];
  // B275/走查 UX 伤收口：游戏进度游标 + 游标后首个有 bar 交易日（服务端 additive
  // ——旧响应缺键 ⇒ 降级原逻辑）。last_action_date '' = 首动作前；next_trade_day
  // null = 首动作前/数据前沿外。缺省信号日/推进日据此锚定 ⛔ 与 LIVE max 脱节。
  last_action_date?: string;
  next_trade_day?: string | null;
  margin_ratio: string | null;
  // B297/D297：净值定价基准（GAME_DAY_CLOSE = 全部持仓按游戏日最近收盘盯市；
  // LAST_KNOWN = 无游标/行情源，沿用持久账价——⛔ 把旧价谎称当日价）。
  pricing_basis?: "GAME_DAY_CLOSE" | "LAST_KNOWN";
  pricing_as_of?: string | null;
  nav: string;
  debt: string;      // D246/NC-04：负债合计（本金+应计息）
  equity: string;    // D246/NC-04：净值 = nav − 负债（展示面统一口径——借入 ⛔ 虚增净值）
}

export interface LoanState {
  season_id: string;
  loan_principal: string;
  interest_accrued: string;
  daily_rate: string;
  updated_at: string | null;
}

// POST /trade/{buy|sell} 与 /trade/advance 共用响应形
export interface TradeEventView {
  event_id: string;
  name: string;
  description: string;
  factor: string;          // Decimal 字符串（服务端权威——前端仅展示）
  symbols: string[] | null;   // null = 全场波及
}

export interface FillView {
  order_id: string; qty: number; price: string; costs_total: string;
  symbol_id?: string;
  // B206/C4①（服务端费用分项 additive——trade/advance fills 序列化随批）：
  // 回执卡逐层展示（佣金/印花税/过户费）；缺省（旧响应）⇒ 前端退 costs_total 单行如实降级。
  commission?: string; stamp_tax?: string; transfer_fee?: string;
  // B220/C17（费用全分项 additive）：余六费层 + 价差/冲击两层 + D22 估计标记
  // （true ⇒ 分项含估计口径层——回执标注「价差/冲击为估计口径」）；九键全在场 ⇒
  // 全分项行，缺键 ⇒ 降级链（B206 三键层 → costs_total 单行）。
  handling_fee?: string; regulatory_fee?: string; sec_fee?: string;
  finra_taf?: string; spread_cost?: string; impact_cost?: string;
  estimated_costs?: boolean;
}
export interface RejectView {
  order_id: string; reason: string; attempted_qty: number;
}
export interface BotTurnView {
  bot_id: string;
  strategy: string;
  fills: FillView[];
  cash: string;
  nav: string;
}

export interface TradeResult {
  season_id: string; action: string;
  symbol_id?: string;
  trade_date: string;
  fills: FillView[]; rejects: RejectView[]; pending: PendingOrderView[];
  events?: TradeEventView[];   // B201/C24：advance 揭晓面（D184 additive——opt-in 季才有）
  bots?: BotTurnView[];        // B216/D223：AI 对手回合（D181 bots 键上屏——推进 = 全场回合）
  cash: string; nav: string;
  debt: string; equity: string;   // D246/NC-04：净值 = nav − 负债（回执展示与 leaderboard 同口径）
  // D255/AP-07（B249）：advance 面贷款保证金监控（服务端权威——⛔ 前端重算）；
  // margin_call true ⇒ 推进时刻强平警告 toast（panels-trade adv）；margin_ratio
  // = 维持担保比例（负债 0 ⇒ null ⛔ 伪比例）；旧响应缺键 ⇒ 跳过降级。
  margin_call?: boolean;
  margin_ratio?: string | null;
  // B251/T-02（D158）：空头维保比例（trade 四动作/advance 响应顶层——advance
  // 强平检查同闭包同值；空头 0 ⇒ null 透传；旧响应缺键 ⇒ 跳过降级）。
  maintenance_ratio?: string | null;
  // B251/T-02（D158）：空头强平回执（advance checkpoint——非空 = 触发 130%
  // 维保线引擎全平回补；回执卡消费 ⛔ 无声改台账〔卷 13 T1 反面教材〕）。
  liquidations?: LiquidationView[];
  positions?: PositionView[];
}

// POST /season/{sid}/settle
export interface DivergeDetail { client: string | null; server: string; }

export interface SettleResult {
  official: Record<string, string>;
  divergence: Record<string, DivergeDetail>;
  diverged: boolean;
  // D174（B153）：players 键 additive per-账户分组（批量 = MVP 缺省 + 显式玩家；
  // 单结算 = 指定玩家单键）——P11 主控台消费（D177）；值为 _settle_account 管线结果
  players?: Record<string, unknown>;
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
  cache_hit?: boolean;   // D209（B203）additive：服务端按季缓存命中即时返回（首查 false）
}

// GET /season/{sid}/reveal/{n}
export interface RevealResult { season_id: string; schedule: Array<[string, number]>; }

// loan/borrow、loan/repay 响应（D102：cash 真联动）
export interface LoanActionResult {
  season_id: string; action: string; cash: string;
  loan_principal: string; interest_accrued: string;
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
// B280/C26④ 刀一：+boards 三盘对照只读臂（同树 LIVE/SYNTH/BLIND 对照读数——
// ⛔ 记账/⛔ 成绩/⛔ 折算（GP-02 a 不做）；缺席 = absent + note 诚实缺席）。
export interface BacktestMetricsView {
  sharpe: string;
  cum_ret: string;
  max_dd: string;
}

export interface BacktestBoardArmView {
  board: string;
  status: string;
  metrics: BacktestMetricsView | null;
  n_ts: number | null;
  n_symbols: number | null;
  window: string | null;
  note: string | null;
}

export interface BacktestResultView {
  season_id: string;
  experiment_N: number;
  metrics: BacktestMetricsView;
  n_ts: number;
  n_symbols: number;
  window: string;
  boards: BacktestBoardArmView[];
}

// B281/C26④ 刀二（方案 A 拍板）：LIVE 影子账户视图（游戏日同步——读时重算）。
// 注册策略挂上场影子：评估窗 = [扫描窗起, min(窗末, 游戏日 as_of)]——推进 ⇒
// 窗口伸长（W10）；dsl_json = canonical 树文本（JSON.parse 展示）；
// status：none 未注册 / pending 窗未足（游戏日未起/未到窗起/<2 交易日）/
// ok 可算 / absent 数据面不可用（诚实缺席 ⛔ 假线）；⛔ 记账/⛔ 成绩/⛔ 折算
// （GP-02 a 不做）。
export interface ShadowAccountView {
  season_id: string;
  player_id: string;
  registered: boolean;
  status: string;
  dsl_json: string | null;
  tree_hash: string | null;
  registered_at: string | null;
  as_of: string;
  window: string | null;
  metrics: BacktestMetricsView | null;
  n_ts: number | null;
  n_symbols: number | null;
  note: string | null;
}

// ---- B179 T2 Pyodide 档（ML 实验室）：数据集 + 实验提交两投影形 ----
// GET /season/{sid}/ml/dataset——公开读面（⛔ secret）；rows 含中性名陷阱列
// f_aux_07（末 ts 无 t+1 ⇒ null 诚实缺省）；⛔ 误用（未来信息 ⇒ 成绩作废）。
export interface MlDatasetRow {
  ts: string;
  symbol_id: string;
  close: number;
  volume: number;
  f_aux_07: number | null;
}

export interface MlDatasetView {
  season_id: string;
  n_ts: number;
  n_symbols: number;
  window: string;
  columns: string[];
  rows: MlDatasetRow[];
  note: string;
}

// 客户端模型输出的信号行（I4 信号-only——目标仓位 ⛔ 成交价）
export interface MlWeight {
  ts: string;
  sym: string;
  w: number;
}

// POST /season/{sid}/ml/experiment——{code, weights, eval_from?, eval_to?}；
// 服务端权威重跑（W·R 同款语义）+ ExperimentLedger 记账 N 递增；
// eval_window = 验证窗（metrics 只取窗内段收益——purged 切分验证面）。
export interface MlExperimentResultView {
  season_id: string;
  experiment_N: number;
  metrics: BacktestMetricsView;
  n_ts: number;
  n_symbols: number;
  window: string;
  eval_window: string;
}

// ---- P11 游戏主控台（D177/B156——D171 四期；唯一出处 = server.py 现读响应构造段）----
// game 面 11 端点投影形：Decimal 字段一律字符串线格式（D20）——前端原样展示 ⛔ 重算。

// GET /season/{sid}/status（D172——无行 = RUNNING 视图）
export interface SeasonStatusView {
  season_id: string;
  status: string;
  opened_at: string | null;
  settled_at: string | null;
}

// GET /season/default（D200/B195/D14 选项 c——缺省赛季服务端权威推导：
// RUNNING 最新（opened_at DESC）→ 任意态最新 → 空表 404；⛔ secret 公开读面）
export interface SeasonDefaultView {
  season_id: string;
  status: string;
  source: "running" | "latest";
}

// GET /season/{sid}/players（D173——入季名单：account_states ⋈ players 内连）
export interface SeasonPlayersView {
  season_id: string;
  players: Array<{ player_id: string; display_name: string }>;
}

// GET /season/{sid}/leaderboard（D174——真玩家池 equity 排行；无 live_store 503；
// B274/D278——is_bot 旗标（bots.is_system_bot 单源）：运行时榜含 AI 对手语义
// 不变，放榜面据此渲染影子行）
export interface LeaderboardEntryView {
  rank: number;
  player_id: string;
  display_name: string;
  nav: string;
  debt: string;
  equity: string;
  is_bot: boolean;
}
export interface LeaderboardView {
  season_id: string;
  count: number;
  entries: LeaderboardEntryView[];
  pricing: string;
}

// GET /season/{sid}/report（D176——成绩单定版面；RUNNING/无行拒 400 成绩单闸门；
// tier/medal 条件键（NULL/无牌省略 ⛔ 虚报）；return = equity/初始资金 − 1 Decimal str 原样）
export interface ReportEntryView {
  rank: number;
  player_id: string;
  display_name: string;
  equity: string;
  return: string;
  tier?: string;
  medal?: string;
}
export interface ReportView {
  season_id: string;
  status: string;
  opened_at: string | null;
  settled_at: string | null;
  archived_at: string | null;
  count: number;
  tiers: Record<string, number>;
  entries: ReportEntryView[];
}

// GET /season/{sid}/attribution（B271/D275——GP-01 归因上桌第一刀：玩家季内
// 成本瀑布 + 行为指标面；服务端 report 模块单源 ⛔ 前端二套指标计算；
// Decimal 一律字符串 wire）。empty true ⇒ waterfall/behavior 均 null
// （本季零成交——⛔ 假零指标）。
export interface WaterfallView {
  layers: Record<string, string>;    // 九费层（stamp_tax…impact_cost）
  layers_sum: string;
  by_bar: Array<[string, string]>;   // (成交日, 当日成本合计)
  total: string;
  rounding_residual: string;         // 分位残差（显式 ⛔ 藏进合计）
}
export interface BehaviorView {
  turnover_annual: string | null;    // 年化换手（无成交/分母 0 ⇒ null）
  pgr: string | null;                // 处置效应：盈利实现倾向
  plr: string | null;                // 亏损实现倾向
  realized_gains: number; realized_losses: number;
  paper_gains: number; paper_losses: number;
  flags: {
    over_bno_turnover: boolean;      // 换手超 B&O 2000 平均（75%）
    pgr_above_odean: boolean;        // 盈利实现超 Odean 1998（0.148）
    plr_above_odean: boolean;        // 亏损实现超 Odean 1998（0.098）
  };
}
export interface AttributionView {
  season_id: string;
  player_id: string;
  empty: boolean;
  scope: string;                     // 数据面口径（服务端现读）
  behavior_scope?: string;           // 处置效应面口径（empty 时缺省）
  trades: number;                    // 成交回执数
  window: { first: string; last: string } | null;
  n_bars: number;                    // 年化分母（首笔以来交易日数）
  waterfall: WaterfallView | null;
  behavior: BehaviorView | null;
}

// GET /seasons（D175——历史赛季列表；仅显式落行季）
export interface SeasonRowView {
  season_id: string;
  status: string;
  opened_at: string | null;
  settled_at: string | null;
  archived_at: string | null;
  player_count: number;
  results_count: number;
}
export interface SeasonsView {
  count: number;
  seasons: SeasonRowView[];
}

// GET /player/{pid}（D173/D175/D176——档案 + 跨季战绩；定版条目 rank/equity/tier/medal
// 条件键（未定版 results_frozen=false 无名次 ⛔ 假名次））
export interface PlayerSeasonView {
  season_id: string;
  account_id: string;
  status: string;
  rank?: number;
  equity?: string;
  tier?: string;
  medal?: string;
  results_frozen: boolean;
}
export interface PlayerAchievementView {
  achievement_id: string;
  name: string;
  season_id: string;
  achieved_at: string;
}
export interface PlayerProfileView {
  player_id: string;
  display_name: string;
  created_at: string;
  seasons: PlayerSeasonView[];
  achievements: PlayerAchievementView[];   // D183（B172）服务端已有键——B182 前端补接线
}

// POST /season/{sid}/open（D172——幂等 opened_at ⛔ 漂移）
export interface OpenResultView {
  season_id: string;
  status: string;
  opened_at: string | null;
  idempotent: boolean;
}

// POST /season/{sid}/archive（D175——仅 SETTLED 可归档；ARCHIVED 幂等）
export interface ArchiveResultView {
  season_id: string;
  status: string;
  archived_at: string | null;
  idempotent: boolean;
}

// POST /season/{sid}/reopen（D182/B171 服务端就绪——B272/D276 前端接线）：
// 老季 → 新季季度自动推导 + open + 真玩家批量承接（系统 bot 不承接）
export interface ReopenResultView {
  old_season_id: string;
  new_season_id: string;
  status: string;
  opened_at: string | null;
  carried_over: string[];
  idempotent: boolean;
  events_enabled: boolean;
}

// POST /player/register（D173——幂等注册；同 id 异 display_name 400 冲突 ⛔ 静默改写）
export interface RegisterResultView {
  player_id: string;
  display_name: string;
  created_at: string;
  idempotent: boolean;
}

// POST /season/{sid}/join（D173——三前置闸 + 幂等防初始资金双发）
export interface JoinResultView {
  season_id: string;
  player_id: string;
  account_id?: string;
  cash?: string;
  idempotent: boolean;
}

// POST /guest/session（B295/D295——per-session 游客账户签发；同 X-Guest-Token
// 重取幂等 = reused true，⛔ 双发初始资金；joined false = 季非 RUNNING 未开户）
export interface GuestSessionView {
  guest_token: string;
  player_id: string;
  display_name: string;
  season_id: string | null;
  joined: boolean;
  expires_at: string;
  reused: boolean;
}

// POST /season/{sid}/bots（D181/B170 服务面已就绪——B185 前端接线）：AI 对手
// spawn（管理口令门——服务端 _check_secret 独立闸；universe 缺省 LIVE 盘前 8）
export interface BotSpawnedView {
  bot_id: string;
  display_name: string;
  account_id: string;
  strategy: string;
}

export interface BotsSpawnResultView {
  season_id: string;
  strategy: string;
  count: number;
  universe: string[];
  bots: BotSpawnedView[];
  idempotent: boolean;
}

// GET /data/health（B166——差距③序二刀一：数据健康读端点；⛔ secret 公开读面；G083）
export interface SourceHealthRow {
  source_id: string;
  board: string;                 // LIVE | SYNTH | BLIND（分组维度两键——同源两盘两行 ⛔ 合并）
  bars: number;
  symbols: number;
  min_ts: string;
  max_ts: string;
  freshness: { FRESH: number; DELAYED: number; STALE: number };   // I5 列现读
}

export interface DataHealthView {
  ok: boolean;
  service: string;
  generated_at: string;          // I4 服务端权威
  sources: SourceHealthRow[];
}

// GET /data/quotes（B190/D195——游戏外壳批二·交易台标的点选：LIVE 可交易标的
// 最新行情公开读面——点选列表「代码/最新价/涨跌」实底；⛔ secret 公开语义）
export interface LiveQuote {
  symbol_id: string;
  ts: string;                    // 最新 bar 日期（字符串日期面 ⛔ 时区运算）
  close: string;                 // 最新收盘（字符串 Decimal——服务端 CAST 现读）
  prev_close: string | null;     // 前收（仅一根 bar ⇒ null——涨跌 web 派生，诚实缺省）
  prev_ts: string | null;        // 前收 bar 日期（B191/LF3-04：长停牌间隔检测——次新 bar
                                 // ≠ 上一交易日，间隔 >10 日 ⇒ web 层不显涨跌 ⛔ 失真 ±80%）
  volume: number;
}

export interface QuotesView {
  ok: boolean;
  service: string;
  generated_at: string;          // I4 服务端权威
  quotes: LiveQuote[];           // symbol_id 字典序（服务端现读）
}

// GET /data/bars/{symbol}/{days}（B193/D198——游戏外壳批三·核心循环一屏：单标的
// 最近 N 根 bar 公开读面——交易台行情速览卡迷你 K 线实底；ts 升序「最近 N 根」
// ⛔「头 N 根」；board 锁 LIVE；⛔ secret 公开读面）
export interface LiveBarView {
  ts: string;                    // 日期（字符串日期面 ⛔ 时区运算）
  open: string;                  // 字符串 Decimal——服务端 CAST 现读（展示派生交 web）
  high: string;
  low: string;
  close: string;
  volume: number;
}

export interface DataIndexPoint {
  ts: string;
  index: string;        // B286：等权收益指数（基 100——服务端链式现值字符串，展示派生原料）
  symbols: number;
}
export interface DataIndexView {
  ok: boolean; board: string; days: number;
  points: DataIndexPoint[];
}

export interface BarsView {
  ok: boolean;
  service: string;
  generated_at: string;          // I4 服务端权威
  symbol_id: string;
  days: number;                  // 请求的 N（1-250——服务端校验）
  bars: LiveBarView[];           // ts 升序（服务端现读）
}

// ---------------- D186（B175 登录体系序一）：账号鉴权面 ----------------
// POST /auth/register（开放注册——⛔ secret；幂等 = 同用户名同密码 200/异密码 400）
export interface AuthRegisterResultView {
  username: string;
  created_at: string | null;
  idempotent?: boolean;
}

// POST /auth/login（token 32 字节 urlsafe——本机持久 localStorage（D194/B189 开局页「继续游戏」）；⛔ 进 URL/日志）
export interface AuthLoginResultView {
  token: string;
  username: string;
  expires_at: string;            // I4 服务端权威（7 天 TTL）
}

export interface AuthProfileView {
  player_id: string;
  display_name: string;
  created_at: string;
}

// GET /auth/me（X-Auth-Token 闸——登录身份 + 账号档案面现读）
export interface AuthMeView {
  username: string;
  created_at: string | null;
  profiles: AuthProfileView[];   // 一账号多档案（拍板①）
}

