# 行为归因指标（G048/D41/D43；E017 阈值对照：B&O 年换手 75%、Odean 1998
# Table I 聚合口径 PGR 0.148/PLR 0.098——B265/NC-08/D271：0.57/0.36 为原文
# :433 账户级平均（每账户各算再跨账户平均——小样本账户膨胀的均值）⛔ 对照）。
# 数据前提（D43）：result.orders（(bar_ts, OrderIntent) 签发序）——Fill ⛔ symbol_id/side，
# OrderIntent 是标的/方向唯一显式来源；orders+fills 按 order_id 关联，未成交订单 ⛔ 计入。
# B262/NC-09（D268）：同 oid 多 fill（部分成交/跨 bar 续成交）⛔ 末笔折叠——
# fills_by_oid 逐笔聚合（list）+ traded = Σ全 fill（换手低估根除）+ 买卖判定 =
# 订单 VWAP vs 滚动均价（每订单一判定——Odean 实现决策数口径维持 ⛔ 按 fill 膨胀；
# 单 fill 订单 VWAP = 该 fill 价——既有数值零漂移）。
# 卖出盈亏判定 = 卖出价 vs 该标的此前买入滚动均价（MVP）；账面盈亏 = final_state
# 中 last_price vs cost_basis 的持仓（B265/NC-08/D271：PGR 分母 = 账面收益——
# Odean 原文 :376 定义 RG/(RG+PG)；旧 (盈利+亏损卖出) 分母非原文口径）。对照
# flag 是教学信号 ⛔ 折算成成本数字（D41/G048 分账）。
from decimal import Decimal

from backtest.runner import BacktestResult
from kernel.types import Side

E017_TURNOVER_BENCHMARK = Decimal("0.75")   # B&O 2000：平均家庭年换手 75%
E017_PGR_BENCHMARK = Decimal("0.148")       # Odean 1998 Table I 聚合口径（B265/NC-08：
                                            # RG 13,883/(13,883+PG 79,658)——原文 :391-395）
E017_PLR_BENCHMARK = Decimal("0.098")       # RL 11,930/(11,930+PL 110,348)


def behavior_metrics(result: BacktestResult) -> dict:
    fills_by_oid: dict = {}
    for _, f in result.fills:
        fills_by_oid.setdefault(f.order_id, []).append(f)
    if not fills_by_oid and not result.orders:
        raise ValueError("fills/orders ⛔ 空（行为指标 ⛔ 空成交场景）")
    buy_avg: dict = {}      # symbol → 滚动买入均价
    buy_cnt: dict = {}
    gains = losses = 0
    traded = Decimal("0")
    for _, o in result.orders:
        fs = fills_by_oid.get(o.order_id)
        if not fs:
            continue                       # 未成交订单 ⛔ 计入（fills 为准，D43）
        notional = sum(f.price * f.qty for f in fs)
        vwap = notional / sum(f.qty for f in fs)
        traded += notional                 # B262/NC-09：Σ全 fill（⛔ 末笔折叠）
        if o.side == Side.SELL:
            avg = buy_avg.get(o.symbol_id)
            if avg is not None:
                if vwap > avg:
                    gains += 1
                elif vwap < avg:
                    losses += 1
        else:
            cnt = buy_cnt.get(o.symbol_id, 0)
            prev = buy_avg.get(o.symbol_id, Decimal("0"))
            buy_avg[o.symbol_id] = (prev * cnt + vwap) / (cnt + 1)
            buy_cnt[o.symbol_id] = cnt + 1
    st = result.final_state
    paper_gains = paper_losses = 0
    if st is not None:
        lp = dict(st.last_price)
        for p in st.positions:
            lpv = lp.get(p.symbol_id)
            if lpv is None:
                continue
            if lpv < p.cost_basis:
                paper_losses += 1
            elif lpv > p.cost_basis:
                paper_gains += 1
    pgr = (Decimal(gains) / Decimal(gains + paper_gains)) \
        if (gains + paper_gains) else None   # B265/NC-08/D271：Odean 定义 RG/(RG+PG)
    plr = (Decimal(losses) / Decimal(losses + paper_losses)) \
        if (losses + paper_losses) else None
    n_bars = len(result.track)
    mv = st.nav() if st is not None else Decimal("0")
    turnover = (traded / mv * Decimal(250) / Decimal(n_bars)) \
        if (mv > 0 and n_bars) else None
    return {
        "turnover_annual": turnover,
        "pgr": pgr, "plr": plr,
        "realized_gains": gains, "realized_losses": losses,
        "paper_gains": paper_gains, "paper_losses": paper_losses,
        "flags": {
            "over_bno_turnover": bool(turnover is not None
                                      and turnover > E017_TURNOVER_BENCHMARK),
            "pgr_above_odean": bool(pgr is not None and pgr > E017_PGR_BENCHMARK),
            "plr_above_odean": bool(plr is not None and plr > E017_PLR_BENCHMARK),
        },
    }