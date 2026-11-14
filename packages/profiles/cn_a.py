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

# D152：板位涨跌幅前缀表（盘层封板标记派生用——精确幅率 ⛔ 容差口径）。
# 前缀→幅率：主板（沪 60x / 深 000/001/002/003）±10%（默认——CN_A_MAIN_LIMIT）；
# 创业板 300/301/302 + 科创板 688/689 ±20%；北交所 8x/4x/920xxx ±30%。
# ST 2026 新规风险警示幅率同板位（st_main 10% / st_chinext 20% / st_star 20%——
# E013）⇒ 前缀口径无 ST 洞——**仅施行日 2026-07-06 后成立**（D155：施行日前
# 主板 ST ±5% ⇒ _derive_seal ST 感知分支补洞，见 CN_A_ST_UNIFY_DATE）。
# ⚠ 双声明交叉引用：data/ingest._LIMIT_BY_BOARD = 同源幅率 + 0.5pt 容差（suspect
# 审计口径）——改此处必查彼处（K015 多声明点教训）；段位名口径见 CN_A_SEGMENT_LIMITS。
CN_A_MAIN_LIMIT = Decimal("0.10")
CN_A_BOARD_LIMITS = (
    ("688", Decimal("0.20")), ("689", Decimal("0.20")),      # 科创板
    ("300", Decimal("0.20")), ("301", Decimal("0.20")),
    ("302", Decimal("0.20")),                                # 创业板（含 302 新编码段）
    ("8", Decimal("0.30")), ("4", Decimal("0.30")),
    ("92", Decimal("0.30")),                                 # 北交所（D114）
)

# D155：ST 动态段位时间线（E013 一手实测）——2026-07-06 施行日前主板风险警示
# ±5%（旧规），施行日统一入 ±10%。库窗跨施行日 ⇒ _derive_seal 按日分界：
# 主板段位 ∧ ts < 施行日 ∧ is_st ⇒ 幅率 0.05（正行 st_status 表——缺行 False）。
CN_A_ST_MAIN_LIMIT_OLD = Decimal("0.05")   # 主板 ST 旧幅率（施行日前）
CN_A_ST_UNIFY_DATE = "2026-07-06"          # 2026 修订施行日（主板 ST 统一 10%）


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
        # D149 滑点标定（E102 探针 2026-11-14：CN LIVE 416,163 行 avg_close=20.3861
        # / avg_σ_P=0.0244964）——半价差目标 = 半 tick 0.005/avg_close ≈ 2.45bp
        # ⇒ spread_frac = 0.000245/0.024496 = 0.01（σ_P 的 1%——波幅联动：
        # 波动聚集 ⇒ 价差扩张的真实方向；flat bar ⇒ 0）；impact_coef = 1（平方根
        # 法则实证锚 Y≈1——10% 参与率上限 × avg σ_P ⇒ 冲击 ≈ 77bp 上界）。
        spread_frac=Decimal("0.01"),
        impact_coef=Decimal("1"),
        # D154 融券做空（公开常识口径——read_date 戳延续 B007 时效纪律）：
        # 融券费率 0.00025/日（≈年化 9.1%——券商融券费率带简化锚）；融券保证金
        # 比例 0.80（2023-10 沪深交易所修订：融券保证金比例最低 80%）；2026 融券
        # 业务恢复态未知 ⇒ shorting_enabled=True 按可用口径（⛔ 关停假设——保守
        # 关停会砍空 US 对照面，恢复态按可用 + 注记）。
        shorting_enabled=True,
        short_borrow_daily_rate=Decimal("0.00025"),
        short_margin_ratio=Decimal("0.80"),
        # D159 融券池容量（教学统一值）：每标的可借券容量上限 1,000,000 股
        # （真实可借券池逐标的动态——教学统一值 + 注记；占用 = 空头 qty 派生
        # 零新状态——COVER 还券/SPLIT 扩股/强平清仓自动随动；0 = OFF 安全缺省）。
        short_borrow_pool=1_000_000,
        read_date="2026-11-14",                       # 现读日期戳（E007/E008/E013/E102）
    )
    if overrides:
        from dataclasses import replace
        return replace(base, **overrides)
    return base
