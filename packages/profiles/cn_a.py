# CN_A 市场画像（数据 = work/01 §6.1 + E007/E008 费用已核 + E013 制度实测 2026-11-08）
# ⚠ 制度/费率年度调整 ⇒ read_date 现读日期戳（B007 时效教训）。
from decimal import Decimal

from kernel.types import FeeTable, MarketProfile

# 费用（已核：浙商/德邦互证，work/07 E007/E008）
CN_A_FEES = FeeTable(
    stamp_tax_rate=Decimal("0.0005"),      # 减半后出让方单边
    stamp_tax_sell_only=True,
    transfer_rate=Decimal("0.00001"),      # 0.01‰ 双边
    handling_rate=Decimal("0.0000341"),    # 经手费 0.0341‰ 双边
    regulatory_rate=Decimal("0.00002"),    # 证管费 0.02‰ 双边
    commission_rate=Decimal("0.00025"),    # 万2.5 产品假设（O7，UI 标注）
    commission_min=Decimal("5"),           # 不足 5 元按 5 元（已核）
    commission_cap_rate=Decimal("0.003"),  # ≤3‰（已核）
)

# 制度（实测：沪深交易所《交易规则(2026年修订)》，2026-07-06 施行，work/07 E013；
# 北交所段位 D114 一期——±30% 公开常识口径 ⛔ 实施前需现读北交所《交易规则》原文核实——B007 时效教训）
CN_A_SEGMENT_LIMITS = (
    ("main", Decimal("0.10")),         # 沪 3.3.13 / 深 3.3.13
    ("chinext", Decimal("0.20")),      # 深 3.3.13 创业板
    ("star", Decimal("0.20")),         # 沪 6.6 科创板
    ("st_main", Decimal("0.10")),      # 2026 新规：主板风险警示统一 10%（⛔ 旧口径 5%）
    ("st_chinext", Decimal("0.20")),   # 创业板 ST 20%
    ("st_star", Decimal("0.20")),      # 科创板 ST 20%
    ("bjb", Decimal("0.30")),          # D114 北交所 ±30%（公开常识口径——同上核实注记）
)
CN_A_SEGMENT_LOTS = (
    ("main", 100), ("chinext", 100),   # 3.3.8 竞价买入 100 股整数倍
    ("star", 200),                      # 沪 6.7 科创板 200 股起、1 股递增
    ("bjb", 100),                       # D114 北交所 MVP 100 股起（1 股递增语义留注记——二期核实）
)


def cn_a_profile(**overrides) -> MarketProfile:
    """CN_A 画像。overrides 仅测试/配置用（⛔ 生产路径改常量口径）。"""
    base = MarketProfile(
        market="CN_A",
        fees=CN_A_FEES,
        commission_includes_regulatory_fees=True,   # 零售默认（docs/06 §2.1）
        lot_size_buy=100,
        odd_lot_sell_ok=True,                        # 余额不足 100 股一次性卖出（3.3.8）
        settlement="T1",
        participation_cap=Decimal("0.10"),           # 产品默认，画像可配（docs/06 §5.2）
        segment_limits=CN_A_SEGMENT_LIMITS,
        segment_lots=CN_A_SEGMENT_LOTS,
        dividend_withholding=Decimal("0"),           # 开关默认 OFF（D23）
        dividend_tax_tiered=True,                    # A股差别化红利税（D148——三档 20%/10%/0%）
        read_date="2026-11-08",                       # 现读日期戳（E007/E008/E013）
    )
    if overrides:
        from dataclasses import replace
        return replace(base, **overrides)
    return base
