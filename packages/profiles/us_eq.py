# US_EQ 市场画像（数据 = work/01 §6.2，实测 M0-P4 / work/07 E012，2026-11-08 现读）
# ⚠ 生效窗与暂停期入注（SEC §31 FY 年度调整；FINRA TAF 暂停 2026-10-01~12-31）。
from decimal import Decimal

from kernel.types import FeeTable, MarketProfile

US_EQ_FEES = FeeTable(
    stamp_tax_rate=Decimal("0"),                      # 美股无印花税
    stamp_tax_sell_only=True,
    transfer_rate=Decimal("0"),
    handling_rate=Decimal("0"),
    regulatory_rate=Decimal("0"),
    commission_rate=Decimal("0"),                     # 零售零佣金＝市场事实非规则，参数化（E012）
    commission_min=Decimal("0"),
    commission_cap_rate=Decimal("0"),
    sec_fee_rate=Decimal("20.60") / Decimal("1000000"),  # $20.60/百万，卖出单边（2026-04-04 起）
    finra_taf_per_share=Decimal("0.000195"),          # 名义费率（暂停期内实际征收=0，见注）
    finra_taf_cap=Decimal("9.79"),
)

# ⚠ TAF 暂停期：2026-10-01 ~ 2026-12-31（SR-FINRA-2026-021 即时生效）。
# 画像层用 read_date 戳 + 本注记；征收开关 taf_suspended 由调用方按日期窗判断 ⇒ M1 data/season 层实现。
US_EQ_NOTES = "TAF suspended 2026-10-01..12-31 (SR-FINRA-2026-021); SEC fee FY2026 $20.60/M since 2026-04-04"


def us_eq_profile(**overrides) -> MarketProfile:
    base = MarketProfile(
        market="US_EQ",
        fees=US_EQ_FEES,
        commission_includes_regulatory_fees=False,    # 美股无"含规费"语义，三项本就分列
        lot_size_buy=1,                               # 美股 1 股起（无整手制度约束）
        odd_lot_sell_ok=True,
        settlement="T1",                              # Rule 15c6-1，2024-05-28 合规日
        participation_cap=Decimal("0.10"),
        segment_limits=(),
        segment_lots=(),
        dividend_withholding=Decimal("0.30"),         # NRA 法定 30%（IRS Pub 515）；开关式，默认在画像、启用在盘层（⛔ 税务建议）
        # D154 融券做空（公开常识口径）：融券费率 0.0001/日（≈年化 3.65%——
        # 零售 broker 借券费率带简化锚）；Reg T 初始保证金 0.50（卖空保证金
        # 最低 50%——SEC Reg T / FINRA 4210）。
        shorting_enabled=True,
        short_borrow_daily_rate=Decimal("0.0001"),
        short_margin_ratio=Decimal("0.50"),
        read_date="2026-11-08",
    )
    if overrides:
        from dataclasses import replace
        return replace(base, **overrides)
    return base
