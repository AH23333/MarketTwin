# 撮合 step：一套内核，三盘 + 回测共用（I1）。纯函数、无 I/O、无时钟、确定性（I2）。
# 判据：work/05 G015–G019；理由：docs/06 §5/§8；保守简化集：D22。
# ⛔ 全局 RNG / 时钟 / I/O；封单量由 (season_id, symbol_id, ts) hash 派生（D152 兑现）。
from __future__ import annotations

import hashlib
from dataclasses import replace
from decimal import Decimal

from .fees import compute_costs, compute_slippage
from .shorts import short_margin_used
from .types import (
    AccountState, Bar, CostBreakdown, Fill, MarketProfile, OrderIntent,
    OrderType, Position, Reject, RejectReason, ShortPosition, Side, StepResult,
    Tif, money,
)

ZERO = Decimal("0")
FOUR_LN2 = Decimal("4") * Decimal("2").ln()   # Parkinson 分母（D149——确定性常量）


def parkinson_sigma(bar: Bar) -> Decimal:
    """D149：Parkinson 日波幅 σ_P = √(ln(H/L)² / (4·ln2))——bar 派生、无 I/O、
    确定性（Decimal 原生 ln/sqrt）；flat bar（一字板/合成桩）⇒ 0 ⇒ 滑点双零。"""
    if bar.high <= bar.low or bar.low <= ZERO:
        return ZERO
    r = (bar.high / bar.low).ln()
    return (r * r / FOUR_LN2).sqrt()


def _sort_key(o: OrderIntent):
    """确定性执行序：卖先于买（现金依赖），同侧按 order_id 字典序。
    D154 四边：现金生成侧（SELL/SHORT）先 / 现金消耗侧（BUY/COVER）后。"""
    return (0 if o.side in (Side.SELL, Side.SHORT) else 1, o.order_id)


def seal_quota(season_id: str, symbol_id: str, ts: str, volume: int) -> int:
    """D152：封单量配额（G016 二值封锁升级——D146 二期二项兑现）。
    封单比 m = 10^(1+3u) 对数均匀 ∈ [10, 10^4)，u = sha256(season_id|symbol_id|ts)
    前 8 字节 / 2^64 ∈ [0, 1)；quota = ⌊volume / m⌋。
    语义：封板 bar 反向单按配额内成交（放量板 ⇒ 部分排队成交；一字板/缩量板
    volume 小 ⇒ 配额趋 0 自然全拒）；m ≥ 10 ⇒ 配额恒 ≤ 参与率 cap（封板时
    配额必为约束项）。⛔ 全局 RNG/时钟/I/O——同输入同配额（G009 确定性面）。"""
    digest = hashlib.sha256(
        f"{season_id}|{symbol_id}|{ts}".encode("utf-8")).digest()
    u = Decimal(int.from_bytes(digest[:8], "big")) / Decimal(2 ** 64)
    m = Decimal(10) ** (Decimal(1) + Decimal(3) * u)
    return int(Decimal(volume) / m)


def _trigger_price(o: OrderIntent, bar: Bar) -> tuple[bool, Decimal | None]:
    """bar 内触发判定（docs/06 §5.1，D22 简化）。返回 (可成交, 基准价)。
    D154：buy-like = BUY/COVER、sell-like = SELL/SHORT 双桶映射。"""
    _buy_like = o.side in (Side.BUY, Side.COVER)
    if o.type == OrderType.MARKET:
        return True, bar.open                      # 市价：本 bar open（= 信号 bar 的下一根，G019）
    if o.type == OrderType.LIMIT:
        lp = o.limit_price
        if _buy_like:
            if bar.low < lp:
                return True, lp
            if bar.low == lp:                       # 排队（D22：与 low<lp 同按参与率 cap）
                return True, lp
            return False, None
        else:
            if bar.high > lp:
                return True, lp
            if bar.high == lp:
                return True, lp
            return False, None
    if o.type == OrderType.STOP:
        sp = o.stop_price
        if not _buy_like:
            if bar.low <= sp:
                return True, min(bar.open, sp)      # ⛔ 按触发价精确成交（跳空更差 ⇒ min）
            return False, None
        else:
            if bar.high >= sp:
                return True, max(bar.open, sp)
            return False, None
    if o.type == OrderType.STOP_LIMIT:              # 触发后转限价
        sp, lp = o.stop_price, o.limit_price
        if not _buy_like:
            if bar.low <= sp:
                if bar.high > lp or bar.high == lp:
                    return True, lp
                return False, None
            return False, None
        else:
            if bar.high >= sp:
                if bar.low < lp or bar.low == lp:
                    return True, lp
                return False, None
            return False, None
    return False, None


def step(state: AccountState, bar: Bar, orders: tuple[OrderIntent, ...],
         profile: MarketProfile, segment: str = "main",
         profile_for=None) -> StepResult:
    """处理一根 bar：pending（GTC 续挂）+ 本批新单 ⇒ fills/rejects/costs/new_state/nav。

    调用约定（G019 前视防线）：信号在 bar t 收盘后产生的订单，必须作为 `orders`
    随 **bar t+1** 传入。内核以传入 bar 的 open 为市价成交基准 ⇒ ⛔ 用信号 bar close 成交。

    D157：`profile_for(symbol_id) -> MarketProfile` 可选注入（盘层 =
    server._profile_for）——融券保证金账户级净额合并需跨 symbol 画像 ratio；
    未注入 ⇒ 退化为本 symbol 画像（单 symbol 状态与旧 per-symbol 口径恒等）。
    """
    # T+1 解锁：仅当进入更新的交易日（bar.ts > last_trade_date ⇒ 幂等，同 bar
    # 多次 step ⛔ 重复解锁）。B230/MK-02（D236）：旧 bar ⛔ 触发解锁——时钟
    # 倒放提前解锁 T+1 封死（`≠` 判定旧 bar 也解锁 = 潜在提前卖锁仓）。
    st = state
    if bar.ts > st.last_trade_date:
        unlocked = []
        for p in st.positions:
            unlocked.append(replace(p, avail_qty=p.avail_qty + p.bought_today, bought_today=0))
        st = replace(st, positions=tuple(unlocked))

    all_orders = tuple(st.pending_orders) + tuple(orders)
    st = replace(st, pending_orders=())
    fills: list[Fill] = []
    rejects: list[Reject] = []
    total = CostBreakdown()

    # 停牌：整根 bar 订单挂起，⛔ 成交（G017）
    if bar.halted:
        pending = tuple(o for o in all_orders if o.tif in (Tif.GTC,))
        for o in all_orders:
            if o.tif not in (Tif.GTC,):
                rejects.append(Reject(o.order_id, RejectReason.HALTED_PENDING, o.qty))
        st = replace(st, pending_orders=pending,
                     last_trade_date=bar.ts if bar.ts > st.last_trade_date
                     else st.last_trade_date)   # B230/MK-02 单调锁：停牌面同守
        return StepResult((), tuple(rejects), CostBreakdown(), st, st.nav())

    # 涨跌停封单配额（G016 升级——D152：封板 ⛔ 二值全拒——封单比 hash 派生 ⇒
    # quota = volume/m 配额内成交；bar 内封板侧共享配额（确定性执行序先到先得）；
    # 配额 0（一字板/缩量）⇒ 全拒落账（reason 串不变——教学关 1/接字符串面零漂移）。
    quota_left: int | None = None
    if bar.limit_up or bar.limit_down:
        quota_left = seal_quota(st.season_id, bar.symbol_id, bar.ts, bar.volume)

    for o in sorted(all_orders, key=_sort_key):
        # D154：封板映射四边（涨停挡买向 BUY/COVER / 跌停挡卖向 SELL/SHORT）
        _buy_like = o.side in (Side.BUY, Side.COVER)
        sealed = (bar.limit_up and _buy_like) or \
                 (bar.limit_down and not _buy_like)
        # ---- 制度检查：最小单位 / T+1 / 持仓 / 融券 ----
        lot = profile.lot(segment)
        if o.side == Side.SHORT:
            # D154：融券卖出——画像闸门 + 整手同买入（star 200 起）
            if not profile.shorting_enabled:
                rejects.append(Reject(o.order_id, RejectReason.SHORTING_DISABLED, o.qty)); continue
            if segment == "star":
                if o.qty < 200:
                    rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue
            elif o.qty % lot != 0:
                rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue
            # D159：融券池容量——每标的可借券上限（画像 short_borrow_pool；0 = OFF）；
            # 占用 = 空头 qty 派生（台账单源——COVER/强平/SPLIT 自动随动，零新状态）；
            # o.qty > available ⇒ 整单拒（COVER INSUFFICIENT_SHORT 镜像——order-level）；
            # 恰边界 == available 放行（INSUFFICIENT_MARGIN 恰边界同款）；先于保证金
            # 检查（制度闸门序：SHORTING_DISABLED → LOT → 池 → … → MARGIN）。
            if profile.short_borrow_pool > 0:
                available = profile.short_borrow_pool - st.short(o.symbol_id).qty
                if o.qty > available:
                    rejects.append(Reject(o.order_id, RejectReason.INSUFFICIENT_BORROW,
                                          o.qty)); continue
        elif o.side == Side.COVER:
            # D154：买券还券——空头足量 + 尾差还清例外（o.qty == short.qty 放行
            # 零股——还清口径 ⛔ 奇股空头死锁；部分还券仍按整手）。
            sh = st.short(o.symbol_id)
            if o.qty > sh.qty:
                rejects.append(Reject(o.order_id, RejectReason.INSUFFICIENT_SHORT, o.qty)); continue
            if o.qty % lot != 0 and o.qty != sh.qty:
                rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue
        elif o.side == Side.BUY:
            if segment == "star":
                if o.qty < 200:
                    rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue
            elif o.qty % lot != 0:
                rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue
        else:
            pos = st.pos(o.symbol_id)
            if o.qty > pos.avail_qty:
                # 持仓够但可用不够 ⇒ 当日买入被 T+1 锁定（G015）；连持仓都不够 ⇒ 数量不足
                reason = RejectReason.T1_RESTRICT if pos.qty >= o.qty \
                    else RejectReason.INSUFFICIENT_POSITION
                rejects.append(Reject(o.order_id, reason, o.qty)); continue
            if not profile.odd_lot_sell_ok and o.qty % lot != 0:
                rejects.append(Reject(o.order_id, RejectReason.LOT_SIZE, o.qty)); continue

        # ---- 触发判定 ----
        ok, base = _trigger_price(o, bar)
        if not ok:
            if o.tif == Tif.DAY:
                rejects.append(Reject(o.order_id, RejectReason.NO_TRIGGER, o.qty))
            else:
                st = replace(st, pending_orders=tuple(st.pending_orders) + (o,))
            continue

        # ---- 参与率上限（G018）+ 封单配额（D152）----
        cap_qty = int(profile.participation_cap * Decimal(bar.volume))  # floor ⇒ 保守
        if sealed:
            if quota_left is not None and quota_left <= 0:
                rejects.append(Reject(o.order_id,
                                      RejectReason.LIMIT_UP_NO_FILL if _buy_like
                                      else RejectReason.LIMIT_DOWN_NO_FILL, o.qty))
                continue
            cap_qty = min(cap_qty, quota_left)
        filled = min(o.qty, cap_qty)
        if o.tif == Tif.FOK and filled < o.qty:
            rejects.append(Reject(o.order_id, RejectReason.NOT_FOK, o.qty)); continue

        if filled <= 0:
            if o.tif == Tif.DAY:
                rejects.append(Reject(o.order_id, RejectReason.NO_TRIGGER, o.qty))
            else:
                st = replace(st, pending_orders=tuple(st.pending_orders) + (o,))
            continue

        # ---- 封板成交价 = 封板价 = close（D152：封板 ⇒ close 即限价——市价单
        # ⛔ 吃 open（盘中后封板 open<限价，吃 open = 前视占便宜）；限价单触发
        # 价恰为限价时同值零影响）。----
        if sealed:
            base = bar.close
        price = money(base)
        notional = money(price * Decimal(filled))
        costs = compute_costs(notional, filled, o.side, profile,
                              ts=bar.ts)   # D162：TAF 暂停窗征收开关（成交日上下文）

        # ---- 滑点/冲击成本线（D149——第 2/3 层标定兑现）----
        # σ_P bar 派生（flat ⇒ 0 ⇒ 存量 flat-bar golden 零影响）；市价化成交
        # （MARKET/STOP）付价差（吃单方），限价化（LIMIT/STOP_LIMIT）⛔（限价保护）。
        sigma = parkinson_sigma(bar)
        participation = Decimal(filled) / Decimal(bar.volume)
        spread_c, impact_c = compute_slippage(
            notional, sigma, participation,
            o.type in (OrderType.MARKET, OrderType.STOP), profile)
        if spread_c or impact_c:
            costs = replace(costs, spread_cost=spread_c, impact_cost=impact_c)

        # ---- 现金约束（买入/买券还券）----
        if o.side in (Side.BUY, Side.COVER) and notional + costs.total > st.cash:
            rejects.append(Reject(o.order_id, RejectReason.INSUFFICIENT_CASH, o.qty)); continue

        # ---- 融券保证金约束（D157 账户级净额合并：req = Σ 全 symbol 空头
        # entry × 各自画像 ratio（short_margin_used 单源）+ 本单增量
        # notional × ratio；现金侧含本单融券所得（cash + notional）。
        # profile_for 未注入 ⇒ 退化本 symbol 画像（D154 旧 per-symbol 口径
        # 对单 symbol 状态恒等——存量证人零漂移）。----
        if o.side == Side.SHORT and profile.short_margin_ratio > ZERO:
            pf = profile_for if profile_for is not None else (lambda _s: profile)
            req = short_margin_used(st, pf) \
                + notional * profile.short_margin_ratio
            if st.cash + notional - costs.total < req:
                rejects.append(Reject(o.order_id, RejectReason.INSUFFICIENT_MARGIN,
                                      o.qty)); continue

        # ---- 落账 ----
        if o.side == Side.SHORT:
            # D154：开空/追加——合并均价（entry notional 加权）；追加 ⛔ 重置计提
            # 游标（fee_last_date 保留——已计提区间 ⛔ 重复计提）。
            sh = st.short(o.symbol_id)
            if sh.qty > 0:
                new_qty = sh.qty + filled
                new_avg = money((sh.avg_entry_price * Decimal(sh.qty) + notional)
                                / Decimal(new_qty))
                sh = replace(sh, qty=new_qty, avg_entry_price=new_avg)
            else:
                sh = ShortPosition(symbol_id=o.symbol_id, qty=filled,
                                   avg_entry_price=price, fee_last_date=bar.ts)
            st = replace(st, cash=st.cash + notional - costs.total).with_short(sh)
        elif o.side == Side.COVER:
            # D154：买券还券——qty 递减、均价不变（entry 锚定）；清仓移除台账。
            sh = st.short(o.symbol_id)
            if sh.qty - filled > 0:
                st = st.with_short(replace(sh, qty=sh.qty - filled))
            else:
                st = st.without_short(o.symbol_id)
            st = replace(st, cash=st.cash - notional - costs.total)
        elif o.side == Side.BUY:
            pos = st.pos(o.symbol_id)
            new_qty = pos.qty + filled
            new_cost = money((pos.cost_basis * Decimal(pos.qty) + notional + costs.total)
                             / Decimal(new_qty)) if new_qty else ZERO
            # D148：FIFO 台账落账——同日成交合并一段（序列化瘦身）；台账与持仓
            # 漂移（强平清仓后再买先例）⇒ 重置起算（⛔ 带病台账定档）。
            lots = pos.lots
            if lots and sum(q for _, q in lots) != pos.qty:
                lots = ()
            if lots and lots[-1][0] == bar.ts:
                lots = lots[:-1] + ((bar.ts, lots[-1][1] + filled),)
            else:
                lots = lots + ((bar.ts, filled),)
            pos = replace(pos, qty=new_qty,
                          bought_today=pos.bought_today + filled,
                          cost_basis=new_cost, lots=lots)
            st = replace(st, cash=st.cash - notional - costs.total).with_pos(pos)
        else:
            pos = st.pos(o.symbol_id)
            # D148：SELL FIFO 弹出（先买先卖——税档随卖出让渡）；台账空（旧账户
            # 追溯前持仓）⇒ 跳过（分红走回退档）。
            lots = pos.lots
            if lots:
                remaining = filled
                kept = []
                for d, q in lots:
                    if remaining <= 0:
                        kept.append((d, q))
                        continue
                    take = q if q <= remaining else remaining
                    remaining -= take
                    if q - take > 0:
                        kept.append((d, q - take))
                lots = tuple(kept)
            pos = replace(pos, qty=pos.qty - filled, avail_qty=pos.avail_qty - filled,
                          lots=lots)
            st = replace(st, cash=st.cash + notional - costs.total).with_pos(pos)

        if sealed:
            quota_left -= filled     # D152：bar 内封板侧共享配额——成交即消耗

        fills.append(Fill(o.order_id, bar.ts, filled, price,
                          money(Decimal(filled) / Decimal(o.qty)), costs,
                          estimated_costs=bool(spread_c or impact_c)))   # D149 估计标记
        total = CostBreakdown(
            commission=total.commission + costs.commission,
            stamp_tax=total.stamp_tax + costs.stamp_tax,
            transfer_fee=total.transfer_fee + costs.transfer_fee,
            handling_fee=total.handling_fee + costs.handling_fee,
            regulatory_fee=total.regulatory_fee + costs.regulatory_fee,
            sec_fee=total.sec_fee + costs.sec_fee,
            finra_taf=total.finra_taf + costs.finra_taf,
            spread_cost=total.spread_cost + costs.spread_cost,
            impact_cost=total.impact_cost + costs.impact_cost,
        )

        # ---- 剩余量按 TIF（G018；封板 D152：DAY 剩余落封板侧 reason——
        # 「剩余因封单未成交」语义直读，⛔ 含混日终失效）----
        remainder = o.qty - filled
        if remainder > 0:
            if sealed and o.tif == Tif.DAY:
                rejects.append(Reject(o.order_id,
                                      RejectReason.LIMIT_UP_NO_FILL if _buy_like
                                      else RejectReason.LIMIT_DOWN_NO_FILL,
                                      remainder, filled))
            elif o.tif == Tif.DAY:
                rejects.append(Reject(o.order_id, RejectReason.EXPIRED_DAY, remainder, filled))
            elif o.tif == Tif.IOC:
                rejects.append(Reject(o.order_id, RejectReason.NOT_IOC_REMAINDER, remainder, filled))
            else:  # GTC：剩余续挂
                st = replace(st, pending_orders=tuple(st.pending_orders)
                             + (replace(o, qty=remainder),))

    st = st.with_price(bar.symbol_id, bar.close)
    # B230/MK-02（D236）：账户游戏时钟单调锁——last_trade_date 只进不退
    #（旧 bar step ⛔ 倒拨——历史重放面在内核层封死；服务层闸为第一道防线）。
    st = replace(st, last_trade_date=bar.ts if bar.ts > st.last_trade_date
                 else st.last_trade_date)
    return StepResult(tuple(fills), tuple(rejects), total, st, st.nav())


def expire_day_orders(state: AccountState) -> tuple[AccountState, tuple[Reject, ...]]:
    """日终：DAY 挂单失效落账（G018 TIF 语义）。收盘后由盘层调用。"""
    expired = tuple(Reject(o.order_id, RejectReason.EXPIRED_DAY, o.qty)
                    for o in state.pending_orders if o.tif == Tif.DAY)
    keep = tuple(o for o in state.pending_orders if o.tif != Tif.DAY)
    return replace(state, pending_orders=keep), expired
