# 费用计算（七层成本第 1 层显性费用 + 2/3 层接口形状）
# 判据来源：work/01 §6（G011–G014 golden 值）；理由：docs/06 §2/§4。
# ⛔ 在别处再写一份成本实现（I1 / G010）。
from __future__ import annotations

from decimal import Decimal

from .types import CostBreakdown, FeeTable, MarketProfile, Side, money

ZERO = Decimal("0")


def compute_costs(notional: Decimal, qty: int, side: Side,
                  profile: MarketProfile, ts: str | None = None) -> CostBreakdown:
    """按【未复权实际成交金额】计费（G020：⛔ 用复权价）。

    notional = fill_price × filled_qty（实际成交价×实际成交量）。
    ts: 成交日（D162——TAF 暂停窗征收开关：命中窗 ⇒ 免征；None = 名义征收向后兼容）。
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
    # D154：SHORT = 卖出边（融券卖出出让方同缴）/ COVER = 买入边（买券还券免）。
    if side in (Side.SELL, Side.SHORT):
        stamp = money(n * f.stamp_tax_rate)
    else:
        stamp = money(n * f.stamp_tax_rate) if not f.stamp_tax_sell_only else ZERO

    # 过户费：双边
    transfer = money(n * f.transfer_rate)

    # 美股项（CN_A 画像下恒 0）；SEC §31 费 + FINRA TAF 均卖出单边
    # （D153 实证钉住：TAF 原双边收取 ⇒ US 买单误收 0.02——FINRA Schedule A §3
    # 卖出语义——单画像时代潜伏、US 路由激活暴露；D154：SHORT 同 SELL 卖边）。
    if side in (Side.SELL, Side.SHORT) and f.sec_fee_rate:
        sec = money(n * f.sec_fee_rate)
    else:
        sec = ZERO
    # D162：TAF 暂停窗征收开关——ts 命中窗（两端含）⇒ 免征（E012：SR-FINRA-2026-021
    # 2026-10-01~12-31 即时生效——us_eq 画像窗字段）；ts=None（无日期上下文调用面）
    # ⇒ 名义征收（向后兼容——存量调用点零漂移）；窗字段空串 = 无窗恒征（CN 画像）。
    suspended = bool(f.taf_suspension_start and ts is not None
                     and f.taf_suspension_start <= ts <= f.taf_suspension_end)
    taf = ZERO
    if (side in (Side.SELL, Side.SHORT) and f.finra_taf_per_share
            and not suspended):
        taf = money(min(Decimal(qty) * f.finra_taf_per_share, f.finra_taf_cap))

    return CostBreakdown(
        commission=commission,
        stamp_tax=stamp,
        transfer_fee=transfer,
        handling_fee=handling,
        regulatory_fee=regulatory,
        sec_fee=sec,
        finra_taf=taf,
        # spread_cost / impact_cost：D149 起由 compute_slippage 计算（matching 接线）——
        # 显性费用层（本函数）恒 0；E102 标定（cn_a spread_frac=0.01 / impact_coef=1）。
    )


def compute_slippage(notional: Decimal, sigma: Decimal, participation: Decimal,
                     market_priced: bool,
                     profile: MarketProfile) -> tuple[Decimal, Decimal]:
    """D149：滑点/冲击成本线（七层成本第 2/3 层——D22 接口形状的标定兑现）。

    - 价差层：spread = notional × spread_frac × σ_P——市价化成交（MARKET/STOP）
      付（吃单方跨价差）；限价化（LIMIT/STOP_LIMIT）⛔（限价保护——D22 排队
      语义已有参与率 cap 保守）。
    - 冲击层：impact = notional × impact_coef × σ_P × √participation——一切成交
      付（平方根法则；参与率 = filled/volume）。
    - σ_P 由调用方按 bar 派生（Parkinson——flat bar ⇒ 0 ⇒ 双零——一字板/合成桩
      存量 golden 零影响锚）；两系数 0（OFF 画像）⇒ 双零。
    - 成本线承载：成交价 ⛔ 变（Fill.estimated_costs 标记——D22「estimated 标记」兑现）。
    """
    spread = ZERO
    if market_priced and profile.spread_frac and sigma > ZERO:
        spread = money(Decimal(notional) * profile.spread_frac * sigma)
    impact = ZERO
    if profile.impact_coef and sigma > ZERO and participation > ZERO:
        impact = money(Decimal(notional) * profile.impact_coef * sigma
                       * participation.sqrt())
    return spread, impact
