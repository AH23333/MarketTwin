# 费用计算（七层成本第 1 层显性费用 + 2/3 层接口形状）
# 判据来源：work/01 §6（G011–G014 golden 值）；理由：docs/06 §2/§4。
# ⛔ 在别处再写一份成本实现（I1 / G010）。
from __future__ import annotations

from decimal import Decimal

from .types import CostBreakdown, FeeTable, MarketProfile, Side, money

ZERO = Decimal("0")


def compute_costs(notional: Decimal, qty: int, side: Side,
                  profile: MarketProfile) -> CostBreakdown:
    """按【未复权实际成交金额】计费（G020：⛔ 用复权价）。

    notional = fill_price × filled_qty（实际成交价×实际成交量）。
    """
    f: FeeTable = profile.fees
    n = Decimal(notional)

    # 佣金（G012 golden：1000 元 ⇒ 5 元，⛔ 0.25）：
    # rate 假设值受 cap 封顶；最低 5 元是**金额下限**（行业惯例，小额可突破 cap ⇒ 语义按已核原文「不足5元按5元」）
    commission = money(max(min(n * f.commission_rate, n * f.commission_cap_rate),
                           f.commission_min))

    # 含规费开关（G014）：True ⇒ ⛔ 另收经手/证管；False ⇒ 三项分列
    if profile.commission_includes_regulatory_fees:
        handling = ZERO
        regulatory = ZERO
    else:
        handling = money(n * f.handling_rate)
        regulatory = money(n * f.regulatory_rate)

    # 印花税（G013）：CN_A 卖出单边 0.5‰；买入恒 0
    if side == Side.SELL:
        stamp = money(n * f.stamp_tax_rate)
    else:
        stamp = money(n * f.stamp_tax_rate) if not f.stamp_tax_sell_only else ZERO

    # 过户费：双边
    transfer = money(n * f.transfer_rate)

    # 美股项（CN_A 画像下恒 0）
    sec = money(n * f.sec_fee_rate) if (side == Side.SELL and f.sec_fee_rate) else ZERO
    taf = ZERO
    if f.finra_taf_per_share:
        taf = money(min(Decimal(qty) * f.finra_taf_per_share, f.finra_taf_cap))

    return CostBreakdown(
        commission=commission,
        stamp_tax=stamp,
        transfer_fee=transfer,
        handling_fee=handling,
        regulatory_fee=regulatory,
        sec_fee=sec,
        finra_taf=taf,
        # spread_cost / impact_cost：MVP 接口形状，Y 未标定 ⇒ 0 + 估计标记在 Fill 层（D22，M2 标定）
    )
