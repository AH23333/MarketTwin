# 教学关机检函数（G049；D48；docs/02 §五）。
# 关 1–6/7/8/10 各一个 check 函数 → CheckResult{level, passed, evidence}；
# 通过判定由判定逻辑产出 ⛔ 透传输入；⛔ 玩家自评（assert_no_self_assessment 用
# inspect.signature 钉住——变异臂主人）；LEVELS 注册表 + run_level_check 统一入口。
# 关 9 处置效应 = 诊断展示 ⛔ 机检范围（G049 判据清单关 1–6/7/8/10，docs/02 §五）。
import inspect
from dataclasses import dataclass


@dataclass(frozen=True)
class CheckResult:
    level: int
    passed: bool
    evidence: dict


# ---------- 关 1：涨停买不进（成交不确定性） ----------

def check_1_limit_up_no_fill(*, reject_reasons, fills_for_order, cash_delta) -> CheckResult:
    """reject_reasons：该挂单产生的拒单原因串列表；fills_for_order：该挂单的成交行；
    cash_delta：挂单前后现金差。通过 ⇔ 正确判定未成交 + 账户 ⛔ 扣钱。"""
    rejected = "LIMIT_UP_NO_FILL" in set(reject_reasons)
    passed = rejected and len(fills_for_order) == 0 and cash_delta == 0
    return CheckResult(1, passed, {"rejected": rejected,
                                   "fills": len(fills_for_order), "cash_delta": cash_delta})


# ---------- 关 2：T+1（制度摩擦） ----------

def check_2_t1_rejected(*, reject_reasons) -> CheckResult:
    """当日买入当日卖出被拒 ⇔ rejects 含 T1_RESTRICT。"""
    passed = "T1_RESTRICT" in set(reject_reasons)
    return CheckResult(2, passed, {"t1_rejected": passed})


# ---------- 关 3：除权除息陷阱（复权一致性） ----------

def check_3_nav_continuous_on_split(*, track, split_ts, max_move="1.00") -> CheckResult:
    """track：[(ts, nav)]；拆股日净值 ⛔ 跳变（D23：拆股 qty×ratio、净值连续）。
    口径（B021 证人首跑咬出微容差误杀后定形）：|Δnav|（跨拆股日，跳过拆股日本身）
    ≤ max_move（该场景市场可解释的最大变动）——⛔ 固定微容差（真实市场噪声必误杀）。"""
    from decimal import Decimal
    ts_list = [t for t, _ in track]
    if split_ts not in ts_list:
        raise ValueError(f"split_ts={split_ts!r} ⛔ 不在 track 中")
    i = ts_list.index(split_ts)
    if i == 0 or i == len(track) - 1:
        raise ValueError("split_ts ⛔ 位于 track 端点（无法检验前后连续性）")
    prev_nav = Decimal(str(track[i - 1][1]))
    next_nav = Decimal(str(track[i + 1][1]))
    jump = abs(next_nav - prev_nav)
    passed = jump <= Decimal(str(max_move))
    return CheckResult(3, passed, {"prev": str(prev_nav), "next": str(next_nav),
                                   "jump": str(jump), "max_move": str(max_move)})


# ---------- 关 4：停牌（数据缺失 ≠ 价格不变） ----------

def check_4_halted_pending(*, reject_reasons, fills_in_halted) -> CheckResult:
    """停牌期间订单挂起（HALTED_PENDING）而非成交 ⇔ rejects 含挂起原因 + 无成交行。"""
    pending = "HALTED_PENDING" in set(reject_reasons)
    passed = pending and len(fills_in_halted) == 0
    return CheckResult(4, passed, {"pending": pending, "fills": len(fills_in_halted)})


# ---------- 关 5：半价差吃掉佣金（成本第一层不是最大层） ----------

def check_5_spread_exceeds_commission(*, per_fill_pairs) -> CheckResult:
    """per_fill_pairs：[(spread_cost, commission_cost)]——存在一笔价差 > 佣金。"""
    hit = [(str(s), str(c)) for s, c in per_fill_pairs if s > c]
    return CheckResult(5, bool(hit), {"hits": hit[:5], "n_hits": len(hit)})


# ---------- 关 6：大单冲击（容量与平方根律） ----------

def check_6_capacity_gap(*, pnl_1x, pnl_10x) -> CheckResult:
    """同一策略 1× 资金赚钱、10× 资金亏钱。"""
    passed = pnl_1x > 0 and pnl_10x < 0
    return CheckResult(6, passed, {"pnl_1x": str(pnl_1x), "pnl_10x": str(pnl_10x)})


# ---------- 关 7：过拟合陷阱（signature level） ----------

def check_7_overfit_trap(*, reported_sharpe, is_noise_data, threshold="1.0") -> CheckResult:
    """纯噪声数据上玩家报告 Sharpe > 阈值 ⇒ 判失败（⛔ 玩家自评——reported 值来自
    平台侧对该策略在同一噪声数据上的重算）。"""
    from decimal import Decimal
    s = Decimal(str(reported_sharpe))
    thr = Decimal(str(threshold))
    trapped = is_noise_data and s > thr
    return CheckResult(7, not trapped, {"reported_sharpe": str(s),
                                        "is_noise": is_noise_data, "trapped": trapped})


# ---------- 关 8：未来函数陷阱（signature level） ----------

def check_8_canary_used(*, used_canary) -> CheckResult:
    """埋了金丝雀特征（experiment.canary），用了就判失败。"""
    passed = not used_canary
    return CheckResult(8, passed, {"used_canary": used_canary})


# ---------- 关 10：生成器逆向（signature level） ----------

def check_10_gap_attribution(*, gap_page) -> CheckResult:
    """SYNTH 上 Sharpe 3.0 / BLIND 上 −0.2 ⇒ 落差页正确归因：两段分解存在且恒等式成立
    （复用 G034 verify_identity——⛔ 另立实现）。"""
    from report.gap import verify_identity
    for k in ("total", "seg1", "seg2"):
        if k not in gap_page:
            raise ValueError(f"落差页 ⛔ 缺 {k}（G034 两段分解条口径）")
    passed = verify_identity(gap_page)
    return CheckResult(10, passed, {"total": str(gap_page["total"]),
                                    "seg1": str(gap_page["seg1"]),
                                    "seg2": str(gap_page["seg2"])})


# ---------- 关 11：舆情前视偏差（D91——B063 二期——D75f「舆情前视偏差教学关」） ----------

def check_11_sentiment_lookahead(*, news_used, as_of) -> CheckResult:
    """舆情消费前视检查：news_used 中 ⛔ 有发布时间 > as_of 的新闻（前视违规）；
    全部 ≤ as_of = 过滤后消费（合规）。独立对照实现（⛔ import sentiment.news
    适配器同错——双实现对照防复制漂移——G031 同款防线的教学面）。"""
    from datetime import datetime
    as_of_ts = datetime.fromisoformat(as_of)
    viol = [n.get("title", "?") for n in news_used
            if datetime.fromisoformat(str(n["published"])) > as_of_ts]
    passed = not viol
    return CheckResult(11, passed, {"as_of": as_of, "n_news": len(news_used),
                                    "lookahead_violations": len(viol)})


# ---------- 关 12：贷款强平风险（D99——B071 三期——D96「贷款风险教学关」） ----------

def check_12_loan_risk(*, nav, loan_debt, threshold="0.30") -> CheckResult:
    """贷款强平风险检查：margin_ratio = nav/debt——ratio < threshold ⇒ 强平风险暴露
    （passed=False——机检正确报警）；loan_debt ≤ 0 ⇒ 无负债（passed=True——无风险）。
    threshold 显式传参（教学面数值显式 ⛔ 魔法数——默认 0.30 与 kernel.MARGIN_CALL_RATIO
    同值但独立实现 ⛔ import kernel.loan 同错——双实现对照防复制漂移——D91 关 11 先例）。"""
    from decimal import Decimal
    nav_d, debt_d = Decimal(str(nav)), Decimal(str(loan_debt))
    thr = Decimal(str(threshold))
    if debt_d <= 0:
        return CheckResult(12, True, {"margin_ratio": None, "risk": "no-debt"})
    ratio = nav_d / debt_d
    passed = ratio >= thr
    return CheckResult(12, passed, {"margin_ratio": str(round(ratio, 4)),
                                    "threshold": str(thr),
                                    "risk": "healthy" if passed else "margin-call"})


# ---------- 关 13：交易成本侵蚀（D105——B077 三期——D103「交易风险教学关」） ----------

def check_13_trade_cost_drag(*, turnover, costs, threshold="0.02") -> CheckResult:
    """交易成本侵蚀检查：cost_ratio = costs/turnover——ratio > threshold ⇒ 成本侵蚀
    过度（passed=False——机检正确报警）。教学背景：佣金 5 元最低下限对小额交易侵蚀
    （G012——万 2.5 名义费率下 1100 元成交单笔佣金占比 0.45%）+ 印花税卖出单边——
    高频小额交易成本拖累实证（B075 fixture 背景）。threshold 显式传参（教学面数值
    显式 ⛔ 魔法数——默认 0.02 = 2% 成本占比警示线——产品假设注记可调）；独立实现
    （⛔ import kernel.fees 同错——纯比率判定双实现对照防复制漂移——D91/D99 先例）；
    turnover ≤ 0 ⇒ raise（⛔ 静默除零/假装通过——D97 borrow 同族显式拒绝）。"""
    from decimal import Decimal
    turn_d, cost_d = Decimal(str(turnover)), Decimal(str(costs))
    thr = Decimal(str(threshold))
    if turn_d <= 0:
        raise ValueError("turnover ⛔ ≤ 0（无交易 ⛔ 进成本检查——显式拒绝）")
    if cost_d < 0:
        raise ValueError("costs ⛔ < 0")
    ratio = cost_d / turn_d
    passed = ratio <= thr
    return CheckResult(13, passed, {"cost_ratio": str(round(ratio, 4)),
                                    "threshold": str(thr),
                                    "verdict": "healthy" if passed else "cost-drag"})


# ---------- 关 14：正式成绩谁说了算（I4 信号-only——B179 T2 档教学面） ----------

def check_14_signals_only(*, submitted_artifact, authority) -> CheckResult:
    """I4：模型提交物 = 信号（目标仓位——submitted_artifact == "weights"）⇔
    成交价 ⛔ 模型输出；正式成绩权威 = 服务端重跑（authority == "server"——
    ⛔ 客户端自报成绩——撮合与费用由服务端内核说了算）。"""
    passed = submitted_artifact == "weights" and authority == "server"
    return CheckResult(14, passed, {"submitted_artifact": submitted_artifact,
                                    "authority": authority})


# ---------- 关 16：先卖后买（D154 做空四动作——B252/T-01 · 卷 20 成品） ----------

def check_16_short_cover_roundtrip(*, fills_short, fills_cover, rejects) -> CheckResult:
    """关 16 体验关：SHORT 与 COVER 均真实成交且零拒单 = 完成触发（纪律②：
    引擎结果如实返回——拒单也是课，过关条件是「两笔都成了」）。fixture 仿写
    （卷 20 A/B 路二选一——B 路：教学面零库表零会话〔B178 纪律〕，证据 = 关 1/4
    同款列表键形；⛔ A 路 DB 真跑破坏无状态纪律）。"""
    passed = bool(fills_short) and bool(fills_cover) and not rejects
    return CheckResult(16, passed, {"fills_short": len(fills_short),
                                    "fills_cover": len(fills_cover),
                                    "rejects": len(rejects)})


# ---------- 关 17：130% 维保线（D158——B252/T-01 · 卷 20 成品——判定关） ----------

def check_17_short_liquidation_line(*, cash, short_qty, short_entry, price) -> CheckResult:
    """关 17 判定关：玩家预期与引擎真实判定一致——同源直调 kernel.shorts
    （short_maintenance_ratio + liquidate_shorts ⛔ 重实现公式——K016 族防线，
    关 12 判例同款：独立重算 = 教学面第二套维保口径，D158 语义漂移隐患）。
    fixture：cash + 空头 qty@entry（卷 20 数值：现金 200,000 + 10,000 股@10.00）；
    price 注入两入口——ratio < 1.30 ⇔ liquidate_shorts 事件非空（恰等不触发
    ——loan.check_margin_call 0.30 边界对称）。"""
    from decimal import Decimal
    from kernel.shorts import (SHORT_MAINTENANCE_RATIO, liquidate_shorts,
                               short_maintenance_ratio)
    from kernel.types import (AccountState, FeeTable, MarketProfile,
                              ShortPosition)
    st = AccountState(account_id="teach-l17", season_id="S-TEACH",
                      cash=Decimal(str(cash)),
                      shorts=(ShortPosition(
                          symbol_id="600165", qty=int(short_qty),
                          avg_entry_price=Decimal(str(short_entry))),))
    px = Decimal(str(price))
    price_for = lambda _s: px
    profile_for = lambda _s: MarketProfile(market="CN_A", fees=FeeTable())
    ratio = short_maintenance_ratio(st, price_for)
    _, events = liquidate_shorts(st, price_for, profile_for)
    passed = ratio is not None and ratio < SHORT_MAINTENANCE_RATIO and len(events) == 1
    return CheckResult(17, passed,
                       {"ratio": None if ratio is None else str(ratio),
                        "line": str(SHORT_MAINTENANCE_RATIO),
                        "liquidated": len(events)})


# ---------- 注册表与统一入口 ----------

LEVELS = {
    1: check_1_limit_up_no_fill,
    2: check_2_t1_rejected,
    3: check_3_nav_continuous_on_split,
    4: check_4_halted_pending,
    5: check_5_spread_exceeds_commission,
    6: check_6_capacity_gap,
    7: check_7_overfit_trap,
    8: check_8_canary_used,
    10: check_10_gap_attribution,
    11: check_11_sentiment_lookahead,
    12: check_12_loan_risk,
    13: check_13_trade_cost_drag,
    14: check_14_signals_only,
    16: check_16_short_cover_roundtrip,
    17: check_17_short_liquidation_line,
}


def run_level_check(level_no: int, **evidence) -> CheckResult:
    fn = LEVELS.get(level_no)
    if fn is None:
        raise ValueError(
            f"关卡 {level_no} ⛔ 无机检（关 9 = 诊断展示 ⛔ 机检范围；未定义关卡 "
            "⛔ 假装通过——G049）")
    return fn(**evidence)


# ---------- 变异臂主人：⛔ 玩家自评 ----------

_SELF_ASSESSMENT_PARAMS = ("self_assessment", "player_claim", "self_report",
                           "player_passed", "player_self_eval")


def assert_no_self_assessment(fn) -> None:
    """G049 变异臂主人：机检函数签名 ⛔ 含玩家自评参数——通过判定 ⛔ 靠玩家自评
    （docs/02 §五「每关有一个可机检的通过条件，⛔ 靠玩家自评」）。"""
    params = set(inspect.signature(fn).parameters)
    bad = params & set(_SELF_ASSESSMENT_PARAMS)
    if bad:
        raise ValueError(
            f"机检函数 {fn.__name__} ⛔ 含玩家自评参数 {sorted(bad)}（G049——"
            "通过判定由机检逻辑产出，⛔ 透传玩家自评）")