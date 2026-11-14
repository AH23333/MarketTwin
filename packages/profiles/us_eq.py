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
    finra_taf_per_share=Decimal("0.000195"),          # 名义费率（暂停窗内实际征收=0——见下）
    finra_taf_cap=Decimal("9.79"),
    # D162：TAF 暂停窗数据面（E012：SR-FINRA-2026-021 即时生效 2026-10-01~12-31）
    # ——窗内卖出/融券卖出边免征（kernel/fees.compute_costs ts 开关）；matching 传
    # bar.ts / settle 强平变现传最新 bar ts；空串 = 无窗（CN 恒空）。
    taf_suspension_start="2026-10-01",
    taf_suspension_end="2026-12-31",
)

# ⚠ TAF 暂停期：2026-10-01 ~ 2026-12-31（SR-FINRA-2026-021 即时生效）。
# D162：暂停窗落 FeeTable 数据面（taf_suspension_start/end）+ kernel/fees.compute_costs
# ts 参数征收开关（原「征收开关由调用方按日期窗判断 ⇒ M1 data/season 层实现」注记
# 废止——窗进画像、开关进费用层、日期上下文由撮合/清算调用点传入）。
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
        # D159 融券池容量（教学统一值）：每标的可借券容量上限 1,000,000 股
        # （真实可借券池逐标的动态（easy-to-borrow/证券商库存）——教学统一值 +
        # 注记；占用 = 空头 qty 派生零新状态；0 = OFF 安全缺省）。
        short_borrow_pool=1_000_000,
        # E106 US 滑点标定（2026-11-14 duckdb 只读 25,450 行现读：avg_close=$314.07
        # / avg_σ_P=0.014940 / 半价差目标 = 半 tick $0.005/314.07 ≈ 0.159bp
        # ⇒ spread_frac=0.001（0.001066 取净——σ_P 驱动波幅联动——落账后半价差
        # 0.149bp/$0.0047 ≈ 半 tick 6% 内）；impact_coef=1（平方根法则锚——
        # cn_a E102 同款跨市场一致；flat bar ⇒ 双零）。B126 开放项「US 滑点标定」清账。
        spread_frac=Decimal("0.001"),
        impact_coef=Decimal("1"),
        read_date="2026-11-14",
    )
    if overrides:
        from dataclasses import replace
        return replace(base, **overrides)
    return base
