# 内核运行形状（规范主人 = work/01 §4；D20/D21/D23 定案）
# dataclass + Decimal 金额；⛔ float；⛔ 可变默认值；frozen 优先。
from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum

ZERO = Decimal("0")
MONEY = Decimal("0.01")


def money(x: Decimal) -> Decimal:
    """金额舍入：ROUND_HALF_UP → 0.01 元（D20，产品决定，UI 有标注义务）。"""
    return Decimal(x).quantize(MONEY, rounding=ROUND_HALF_UP)


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    SHORT = "SHORT"       # D154：融券卖出（开空）
    COVER = "COVER"       # D154：买券还券（平空）


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class Tif(str, Enum):
    DAY = "DAY"
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"


class RejectReason(str, Enum):
    T1_RESTRICT = "T1_RESTRICT"
    LIMIT_UP_NO_FILL = "LIMIT_UP_NO_FILL"
    LIMIT_DOWN_NO_FILL = "LIMIT_DOWN_NO_FILL"
    HALTED_PENDING = "HALTED_PENDING"
    INSUFFICIENT_CASH = "INSUFFICIENT_CASH"
    INSUFFICIENT_POSITION = "INSUFFICIENT_POSITION"
    LOT_SIZE = "LOT_SIZE"
    EXPIRED_DAY = "EXPIRED_DAY"
    NO_TRIGGER = "NO_TRIGGER"          # 限价/止损未触发（≠错误，但按未成交落账）
    NOT_FOK = "NOT_FOK"
    NOT_IOC_REMAINDER = "NOT_IOC_REMAINDER"
    SHORTING_DISABLED = "SHORTING_DISABLED"        # D154：画像未开融券
    INSUFFICIENT_SHORT = "INSUFFICIENT_SHORT"      # D154：还券量超空头持仓
    INSUFFICIENT_MARGIN = "INSUFFICIENT_MARGIN"    # D154：融券保证金不足
    INSUFFICIENT_BORROW = "INSUFFICIENT_BORROW"    # D159：借券量超可借容量（池上限）


@dataclass(frozen=True)
class Bar:
    """规范存储口径：未复权 OHLCV + adj_factor（work/01 §4 存储口径）。"""
    symbol_id: str
    ts: str                       # 交易日 YYYY-MM-DD（⛔ 时钟依赖：调用方给）
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    adj_factor: Decimal = Decimal("1")
    halted: bool = False
    limit_up: bool = False        # 收盘/全天封涨停（数据层按画像幅度标注）
    limit_down: bool = False
    amount: Decimal | None = None
    source_id: str = ""
    freshness: str = "FRESH"      # FRESH|DELAYED|STALE（I5）


@dataclass(frozen=True)
class OrderIntent:
    order_id: str                 # 幂等键（idempotency_key）
    symbol_id: str
    side: Side
    type: OrderType
    qty: int
    tif: Tif = Tif.DAY
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    strategy_id: str = ""
    # ⛔ 含成交价（I4：模型只出信号）


@dataclass(frozen=True)
class CostBreakdown:
    commission: Decimal = ZERO
    stamp_tax: Decimal = ZERO
    transfer_fee: Decimal = ZERO
    handling_fee: Decimal = ZERO
    regulatory_fee: Decimal = ZERO
    sec_fee: Decimal = ZERO
    finra_taf: Decimal = ZERO
    spread_cost: Decimal = ZERO     # 第2层：MVP 接口形状（D22，未标定=0）
    impact_cost: Decimal = ZERO     # 第3层：同上

    @property
    def total(self) -> Decimal:
        return money(
            self.commission + self.stamp_tax + self.transfer_fee + self.handling_fee
            + self.regulatory_fee + self.sec_fee + self.finra_taf
            + self.spread_cost + self.impact_cost
        )


@dataclass(frozen=True)
class Fill:
    order_id: str
    ts: str
    qty: int
    price: Decimal
    fill_ratio: Decimal
    costs: CostBreakdown
    estimated_costs: bool = False   # 价差/冲击估计标记（M2 起 True）


@dataclass(frozen=True)
class Reject:
    order_id: str
    reason: RejectReason
    attempted_qty: int
    filled_qty: int = 0             # 部分成交+剩余拒绝时记录


@dataclass(frozen=True)
class Position:
    symbol_id: str
    qty: int = 0
    avail_qty: int = 0              # T+1 解锁后可卖
    bought_today: int = 0           # 当日买入锁定（G015）
    cost_basis: Decimal = ZERO      # 摊薄成本（未复权口径）
    lots: tuple[tuple[str, int], ...] = ()   # FIFO 持股台账 (买入日, 数量)——红利税定档载体（D148）


@dataclass(frozen=True)
class ShortPosition:
    """D154：融券空头台账（独立于多仓——⛔ 负 qty 污染 FIFO/T1/税档面）。"""
    symbol_id: str
    qty: int = 0
    avg_entry_price: Decimal = ZERO   # 融券卖出均价（entry notional = avg × qty）
    fee_paid: Decimal = ZERO          # 累计融券费（计提即扣现金——仪表）
    fee_last_date: str = ""           # 计提游标（开仓日 = 成交日——含起不含止）


@dataclass(frozen=True)
class AccountState:
    account_id: str
    season_id: str
    cash: Decimal = Decimal("1000000")
    positions: tuple[Position, ...] = ()      # tuple 保序 ⇒ 确定性（D21）
    shorts: tuple[ShortPosition, ...] = ()    # D154：融券空头台账（独立 ShortPosition）
    last_price: tuple[tuple[str, Decimal], ...] = ()
    pending_orders: tuple[OrderIntent, ...] = ()
    last_trade_date: str = ""                 # T+1 解锁幂等锚（同 bar 多次 step ⛔ 重复解锁）
    last_action_date: str = ""                # 企业行动游标（D147——(cursor, as_of] 窗口——'' = 未起算 ⛔ 追溯）
    loan_principal: Decimal = ZERO            # 贷款未偿本金（D97 一期——Decimal 原生 D39）
    loan_interest_accrued: Decimal = ZERO     # 贷款应计利息（单利——只对本金计息）
    loan_interest_last_date: str = ""         # D249/MK-04：计息游标（borrow 置位=游戏日；'' = 窗未起 ⛔ 假窗——shorts.fee_last_date 先例）

    # —— 便捷访问（不可变风格：一切返回新对象）——
    def pos(self, symbol_id: str) -> Position:
        for p in self.positions:
            if p.symbol_id == symbol_id:
                return p
        return Position(symbol_id)

    def with_pos(self, p: Position) -> "AccountState":
        seen = False
        out = []
        for q in self.positions:
            if q.symbol_id == p.symbol_id:
                out.append(p)
                seen = True
            else:
                out.append(q)
        if not seen:
            out.append(p)
        return replace(self, positions=tuple(out))

    def short(self, symbol_id: str) -> "ShortPosition":
        """D154：空头便捷访问（无 ⇒ 空 ShortPosition——pos() 同款）。"""
        for s in self.shorts:
            if s.symbol_id == symbol_id:
                return s
        return ShortPosition(symbol_id)

    def with_short(self, s: ShortPosition) -> "AccountState":
        seen = False
        out = []
        for t in self.shorts:
            if t.symbol_id == s.symbol_id:
                out.append(s)
                seen = True
            else:
                out.append(t)
        if not seen:
            out.append(s)
        return replace(self, shorts=tuple(out))

    def without_short(self, symbol_id: str) -> "AccountState":
        """D154：空头清仓移除（qty 归零不残留台账——cover 全平口径）。"""
        return replace(self, shorts=tuple(s for s in self.shorts
                                          if s.symbol_id != symbol_id))

    def price_of(self, symbol_id: str) -> Decimal | None:
        for s, v in self.last_price:
            if s == symbol_id:
                return v
        return None

    def with_price(self, symbol_id: str, price: Decimal) -> "AccountState":
        out, seen = [], False
        for s, v in self.last_price:
            if s == symbol_id:
                out.append((s, price)); seen = True
            else:
                out.append((s, v))
        if not seen:
            out.append((symbol_id, price))
        return replace(self, last_price=tuple(out))

    def nav(self) -> Decimal:
        """D154：nav = cash + Σ long mv − Σ short mv（⛔ 无 last_price 的持仓按
        成本估——多仓 cost_basis / 空头 avg_entry_price 兜底——标注义务在报告层）。"""
        mv = ZERO
        for p in self.positions:
            lp = self.price_of(p.symbol_id)
            mv += Decimal(p.qty) * (lp if lp is not None else p.cost_basis)
        smv = ZERO
        for s in self.shorts:
            lp = self.price_of(s.symbol_id)
            smv += Decimal(s.qty) * (lp if lp is not None else s.avg_entry_price)
        return money(self.cash + mv - smv)

    def debt(self) -> Decimal:
        """D246/NC-04：debt = loan_principal + loan_interest_accrued（负债合计——
        account/trade/advance/leaderboard 各面同源单源 ⛔ 各处手写第二套）。"""
        return money(self.loan_principal + self.loan_interest_accrued)

    def equity(self) -> Decimal:
        """D246/NC-04：equity = nav() − debt()（净值 = 总资产 − 负债——杠杆玩家
        公平口径；_leaderboard_equity D174 口径展示面归一：借入现金 ⛔ 虚增「净值」
        ——对照卡/HUD/回执与排行榜同屏一致）。"""
        return money(self.nav() - self.debt())


@dataclass(frozen=True)
class StepResult:
    fills: tuple[Fill, ...]
    rejects: tuple[Reject, ...]
    costs: CostBreakdown
    new_state: AccountState
    nav: Decimal


@dataclass(frozen=True)
class CorporateAction:
    type: str                     # DIVIDEND | SPLIT | ST_HAT_ON | ST_HAT_OFF（D160 戴帽/摘帽信息性事件——后两型 per_share_cash/split_ratio 恒 None）
    symbol_id: str
    ts: str
    per_share_cash: Decimal | None = None   # 每股现金红利（含税前口径）
    split_ratio: Decimal | None = None      # 扩张倍数（qty × ratio）——1拆10 ⇒ 10、10送3 ⇒ 1.3、10转4.9 ⇒ 1.49（B052/D80：int ⛔ 存小数比例——列类型 DECIMAL(18,6) 同步）


@dataclass(frozen=True)
class FeeTable:
    stamp_tax_rate: Decimal = ZERO          # CN_A 0.0005
    stamp_tax_sell_only: bool = True
    transfer_rate: Decimal = ZERO           # CN_A 0.00001
    handling_rate: Decimal = ZERO           # CN_A 0.0000341
    regulatory_rate: Decimal = ZERO         # CN_A 0.00002
    commission_rate: Decimal = Decimal("0.00025")   # 产品假设（O7，UI 标注）
    commission_min: Decimal = Decimal("5")
    commission_cap_rate: Decimal = Decimal("0.003")
    sec_fee_rate: Decimal = ZERO            # US 20.60/1e6
    finra_taf_per_share: Decimal = ZERO     # US 0.000195
    finra_taf_cap: Decimal = ZERO           # US 9.79
    # D162：TAF 暂停窗（E012：SR-FINRA-2026-021 即时生效 2026-10-01~12-31）——
    # 窗内卖出/融券卖出边免征（compute_costs ts 命中 [start, end] 两端含 ⇒ TAF=0）；
    # 空串 = 无窗（CN/缺省——名义征收语义不变）；ts=None（无日期上下文调用面）
    # ⇒ 名义征收（向后兼容——存量调用点零漂移）。
    taf_suspension_start: str = ""
    taf_suspension_end: str = ""


@dataclass(frozen=True)
class MarketProfile:
    market: str                             # CN_A | US_EQ
    fees: FeeTable
    commission_includes_regulatory_fees: bool = True
    lot_size_buy: int = 100
    odd_lot_sell_ok: bool = True
    settlement: str = "T1"                  # CN_A/US 均 T+1（M0-P4/P5）
    participation_cap: Decimal = Decimal("0.10")
    segment_limits: tuple[tuple[str, Decimal], ...] = ()   # 板别涨跌幅子表（E013）
    segment_lots: tuple[tuple[str, int], ...] = ()         # 板别最小单位（科创板 200 起）
    dividend_withholding: Decimal = ZERO    # 开关默认 OFF（D23）
    dividend_tax_tiered: bool = False       # A股差别化红利税开关（D148——CN_A True）
    spread_frac: Decimal = ZERO             # 滑点价差层标定系数（D149——0 = OFF；σ_P 驱动——flat bar ⇒ 0）
    impact_coef: Decimal = ZERO             # 滑点冲击层系数（D149——0 = OFF；平方根法则锚 cn_a=1）
    shorting_enabled: bool = False          # D154：融券开关（安全缺省 OFF——CN/US 画像 True）
    short_borrow_daily_rate: Decimal = ZERO # D154：融券费率/日（CN 0.00025 / US 0.0001）
    short_margin_ratio: Decimal = ZERO      # D154：融券保证金比例（CN 0.80 / US 0.50；0 = 检查 OFF）
    short_borrow_pool: int = 0              # D159：每标的可借券容量上限（股——CN/US 100 万教学统一值；0 = OFF 不设限——占用 = 空头 qty 派生，零新状态）
    read_date: str = ""                     # 画像现读日期戳（B007 时效教训）

    def limit_pct(self, segment: str) -> Decimal | None:
        for s, v in self.segment_limits:
            if s == segment:
                return v
        return None

    def lot(self, segment: str) -> int:
        for s, v in self.segment_lots:
            if s == segment:
                return v
        return self.lot_size_buy
