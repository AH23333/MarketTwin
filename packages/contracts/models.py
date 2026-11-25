# 线格式契约单一出处（work/01 §4 规范主人；D30）。
# kernel dataclass = 运行形状（D21 不变）⇒ 双轨对靠纪律：本文件字段集合 == kernel/types.py
# 字段集合，逐型字段名 + Enum/Literal 值集由 tests/contracts 对拍，漂移即红（G008）。
# ⛔ 手写第二份 TS——TS 类型只由 generate.py 从本文件生成（generated/contracts.ts）。
# Decimal 全线保精度（D20 同源）：pydantic 校验用 Decimal，TS 序列化为 string。
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

Freshness = Literal["FRESH", "DELAYED", "STALE"]
Side = Literal["BUY", "SELL", "SHORT", "COVER"]   # D154：SHORT/COVER 融券四边
OrderType = Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT"]
Tif = Literal["DAY", "GTC", "IOC", "FOK"]
RejectReason = Literal[
    "T1_RESTRICT", "LIMIT_UP_NO_FILL", "LIMIT_DOWN_NO_FILL", "HALTED_PENDING",
    "INSUFFICIENT_CASH", "INSUFFICIENT_POSITION", "LOT_SIZE", "EXPIRED_DAY",
    "NO_TRIGGER", "NOT_FOK", "NOT_IOC_REMAINDER",
    "SHORTING_DISABLED", "INSUFFICIENT_SHORT", "INSUFFICIENT_MARGIN",  # D154
    "INSUFFICIENT_BORROW",  # D159：融券池容量（可借券上限）
]
Split = Literal["PURGED_EMBARGO"]


class _Wire(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Bar(_Wire):
    symbol_id: str
    ts: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    adj_factor: Decimal = Decimal("1")
    halted: bool = False
    limit_up: bool = False
    limit_down: bool = False
    amount: Decimal | None = None
    source_id: str = ""
    freshness: Freshness = "FRESH"


class OrderIntent(_Wire):
    order_id: str
    symbol_id: str
    side: Side
    type: OrderType
    qty: int
    tif: Tif = "DAY"
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    strategy_id: str = ""


class CostBreakdown(_Wire):
    commission: Decimal = Decimal("0")
    stamp_tax: Decimal = Decimal("0")
    transfer_fee: Decimal = Decimal("0")
    handling_fee: Decimal = Decimal("0")
    regulatory_fee: Decimal = Decimal("0")
    sec_fee: Decimal = Decimal("0")
    finra_taf: Decimal = Decimal("0")
    spread_cost: Decimal = Decimal("0")
    impact_cost: Decimal = Decimal("0")


class Fill(_Wire):
    order_id: str
    ts: str
    qty: int
    price: Decimal
    fill_ratio: Decimal
    costs: CostBreakdown
    estimated_costs: bool = False


class Reject(_Wire):
    order_id: str
    reason: RejectReason
    attempted_qty: int
    filled_qty: int = 0


class Position(_Wire):
    symbol_id: str
    qty: int = 0
    avail_qty: int = 0
    bought_today: int = 0
    cost_basis: Decimal = Decimal("0")
    lots: list[tuple[str, int]] = []   # D148：FIFO 台账（买入日, 数量）


class ShortPosition(_Wire):
    """D154：融券空头台账（独立于多仓）。"""
    symbol_id: str
    qty: int = 0
    avg_entry_price: Decimal = Decimal("0")
    fee_paid: Decimal = Decimal("0")
    fee_last_date: str = ""


class AccountState(_Wire):
    account_id: str
    season_id: str
    cash: Decimal = Decimal("1000000")
    positions: list[Position] = []
    shorts: list[ShortPosition] = []    # D154：融券空头台账
    last_price: list[tuple[str, Decimal]] = []
    pending_orders: list[OrderIntent] = []
    last_trade_date: str = ""
    last_action_date: str = ""        # D147：企业行动游标（'' = 未起算 ⛔ 追溯）
    loan_principal: Decimal = Decimal("0")           # D109：契约欠账补齐（B069 kernel 加字段未随动——B080 全量回归暴露——潜伏 10 批）
    loan_interest_accrued: Decimal = Decimal("0")    # D109：同上（G008 字段集对拍 assert_fields_aligned）
    loan_interest_last_date: str = ""                # D249/MK-04：计息游标（borrow 置位=游戏日；'' = 窗未起 ⛔ 假窗）


class StepResult(_Wire):
    fills: list[Fill]
    rejects: list[Reject]
    costs: CostBreakdown
    new_state: AccountState
    nav: Decimal


class CorporateAction(_Wire):
    # D160：+ST_HAT_ON/ST_HAT_OFF（戴帽/摘帽信息性事件——库内派生行 ⛔ 真源）。
    type: Literal["DIVIDEND", "SPLIT", "ST_HAT_ON", "ST_HAT_OFF"]
    symbol_id: str
    ts: str
    per_share_cash: Decimal | None = None
    split_ratio: float | None = None   # 扩张倍数（B052/D80：int ⛔ 存小数比例——10送3 ⇒ 1.3；_PRIM float→number 映射稳定；⚠ 生产级 Decimal string 传输留注记）


class FeeTable(_Wire):
    stamp_tax_rate: Decimal = Decimal("0")
    stamp_tax_sell_only: bool = True
    transfer_rate: Decimal = Decimal("0")
    handling_rate: Decimal = Decimal("0")
    regulatory_rate: Decimal = Decimal("0")
    commission_rate: Decimal = Decimal("0.00025")
    commission_min: Decimal = Decimal("5")
    commission_cap_rate: Decimal = Decimal("0.003")
    sec_fee_rate: Decimal = Decimal("0")
    finra_taf_per_share: Decimal = Decimal("0")
    finra_taf_cap: Decimal = Decimal("0")
    taf_suspension_start: str = ""   # D162：TAF 暂停窗起（空 = 无窗——CN/缺省）
    taf_suspension_end: str = ""     # D162：TAF 暂停窗止（两端含）


class MarketProfile(_Wire):
    market: Literal["CN_A", "US_EQ"]
    fees: FeeTable
    commission_includes_regulatory_fees: bool = True
    lot_size_buy: int = 100
    odd_lot_sell_ok: bool = True
    settlement: Literal["T1"] = "T1"
    participation_cap: Decimal = Decimal("0.10")
    segment_limits: list[tuple[str, Decimal]] = []
    segment_lots: list[tuple[str, int]] = []
    dividend_withholding: Decimal = Decimal("0")
    dividend_tax_tiered: bool = False    # D148：A股差别化红利税开关（CN_A True）
    spread_frac: Decimal = Decimal("0")   # D149：滑点价差层标定系数（0 = OFF；cn_a 0.01）
    impact_coef: Decimal = Decimal("0")   # D149：滑点冲击层系数（0 = OFF；cn_a 1）
    shorting_enabled: bool = False        # D154：融券开关（CN/US True；安全缺省 OFF）
    short_borrow_daily_rate: Decimal = Decimal("0")   # D154：融券费率/日
    short_margin_ratio: Decimal = Decimal("0")        # D154：融券保证金比例（0 = 检查 OFF）
    short_borrow_pool: int = 0                        # D159：每标的可借券容量上限（0 = OFF 不设限）
    read_date: str = ""


class Experiment(_Wire):
    account_id: str
    season_id: str
    strategy_hash: str
    params_hash: str
    train_window: str
    valid_window: str
    split: Split
    metrics: dict[str, float]
    created_at: str


class ModelRegistry(_Wire):
    strategy_hash: str
    params_hash: str
    feature_versions: list[str]
    frozen_at: str
    season_id: str
    experiment_N: int
    server_rerun_result: str


class ManualMetrics(_Wire):
    """B144：说明书基准/oracle 读数（sharpe = mean/sd×√len ⛔ 年化——D164 口径）。"""
    sharpe: Decimal
    cum_ret: Decimal
    max_dd: Decimal


class OracleUpperBound(_Wire):
    """B144：Oracle 完美前视上界（MVP proxy——每日最优 symbol；picked = 逐 bar 最优表）。"""
    sharpe: Decimal
    cum_ret: Decimal
    max_dd: Decimal
    picked: list[str]


class GeneratorDividend(_Wire):
    """B144：生成器红利反向指标（docs/05 §4.2——median(玩家红利) verdict 闭环）。"""
    n_players: int
    median: Decimal
    threshold: Decimal
    verdict: Literal["OK", "RAISE_DIFFICULTY"]
    suggestion: list[str]


class GeneratorManual(_Wire):
    """B144：生成器说明书（docs/02 屏 9 / docs/05 §4——赛季存档公开面；D163/D165）。"""
    season_id: str
    generator_family: str
    noise_floor: float | None
    baseline_suite: dict[str, ManualMetrics]
    oracle_upper_bound: OracleUpperBound
    generator_dividend: GeneratorDividend
    gate_readings: dict[str, float]


class BacktestMetrics(_Wire):
    """B147：T1 DSL 回测读数（sharpe = mean/sd×√len ⛔ 年化——experiment.metrics 单源 D164）。"""
    sharpe: Decimal
    cum_ret: Decimal
    max_dd: Decimal


class BacktestBoardArm(_Wire):
    """B280/C26④ 刀一：三盘对照只读臂（同树 LIVE/SYNTH/BLIND 对照读数）。
    ⛔ 记账（ExperimentLedger 只记 SYNTH 主跑）/⛔ 成绩/⛔ 折算（GP-02 a 不做）；
    缺席 = status=absent + note 诚实缺席 ⛔ 假线（三盘曲线 D222 同族）。"""
    board: str                       # LIVE / SYNTH / BLIND
    status: str                      # ok / absent
    metrics: BacktestMetrics | None  # absent ⇒ None
    n_ts: int | None
    n_symbols: int | None
    window: str | None
    note: str | None                 # absent 原因（诚实缺席）；ok ⇒ None


class ShadowAccount(_Wire):
    """B281/C26④ 刀二（方案 A 拍板）：LIVE 影子账户响应——游戏日同步。
    注册树挂影 + 读时重算（rank D83 同构 ⛔ 增量状态）：评估窗 =
    [live_scan 窗起, min(窗末, 玩家游戏日)]——推进/交易 ⇒ 窗口伸长
    （W10 推进可见变化兑现）。LIVE 缺格物化 = 影子私有数据层（停牌/缺行
    日按前收盘补格——真实行情 feed 同语义；rank D83/刀一 LIVE 臂复用留
    后续候选）；窗起无价标的诚实剔除 + note。⛔ 记账/⛔ 成绩/⛔ 折算
    （GP-02 a 不做）。status：none = 未注册 / pending = 已注册窗未足
    （游戏日未起或 <2 交易日）/ ok = 可算 / absent = 数据面不可用
    （诚实缺席 ⛔ 假线——三盘曲线 D222 同族）。"""
    season_id: str
    player_id: str
    registered: bool
    status: str                    # none / pending / ok / absent
    dsl_json: str | None           # 注册树 canonical JSON 文本（未注册 ⇒ None）
    tree_hash: str | None
    registered_at: str | None
    as_of: str                     # 玩家游戏日（'' = 首动作前——last_action_date 单源）
    window: str | None             # ok ⇒ "LIVE:首..末"（窗末封口=游戏日超窗末 ⇒ cap 窗末）
    metrics: BacktestMetrics | None
    n_ts: int | None
    n_symbols: int | None
    note: str | None               # 物化/剔除/不可算注记


class BacktestResult(_Wire):
    """B147：T1 DSL 回测端点响应（POST /season/{sid}/backtest——runner/记账 N G036）。
    B280/C26④ 刀一：+boards 三盘对照只读臂（LIVE/SYNTH/BLIND——⛔ 记账/⛔ 成绩）。"""
    season_id: str
    experiment_N: int
    metrics: BacktestMetrics
    n_ts: int
    n_symbols: int
    window: str
    boards: list[BacktestBoardArm]


WIRE_MODELS = [Bar, OrderIntent, CostBreakdown, Fill, Reject, Position,
               ShortPosition, AccountState,
               StepResult, CorporateAction, FeeTable, MarketProfile, Experiment,
               ModelRegistry, ManualMetrics, OracleUpperBound, GeneratorDividend,
               GeneratorManual, BacktestMetrics, BacktestBoardArm,
               ShadowAccount, BacktestResult]