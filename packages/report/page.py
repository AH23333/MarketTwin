# 报告页数据组装（G048/D42）：三键**独立数据源** ⛔ 交叉计入。
#   waterfall = 成本数字（cost_waterfall，from fills）
#   behavior  = 指标 + E017 对照 flag（⛔ 成本数字——对照 ≠ 计分）
#   gap       = 两段分解条（gap_decomposition 直连，G034 恒等式产出）
# assert_no_cross = 分账检查器（G048 变异臂主人）：键名模式双向钉住——
#   behavior ⛔ 含成本字段（cost/fee/tax）；waterfall ⛔ 含行为字段（turnover/pgr/plr）。
from decimal import Decimal

from backtest.runner import BacktestResult
from .behavior import behavior_metrics
from .gap import gap_decomposition
from .waterfall import cost_waterfall

_BEHAVIOR_FORBIDDEN = ("cost", "fee", "tax")
_WATERFALL_FORBIDDEN = ("turnover", "pgr", "plr", "behavior")


def assert_no_cross(page: dict) -> None:
    beh = page["behavior"]
    wf = page["waterfall"]
    for k in beh:
        if any(m in k.lower() for m in _BEHAVIOR_FORBIDDEN):
            raise ValueError(
                f"分账 ⛔ 交叉计入：behavior.{k} 疑似成本字段（G048——同一笔损失"
                "⛔ 双计进行为段与执行段）")
    for k in wf:
        if any(m in k.lower() for m in _WATERFALL_FORBIDDEN):
            raise ValueError(
                f"分账 ⛔ 交叉计入：waterfall.{k} 疑似行为指标字段（G048）")


def build_report_page(result: BacktestResult, *, alpha_syn, alpha_blind,
                      alpha_live, experiment_N: int) -> dict:
    if experiment_N < 1:
        raise ValueError(f"experiment_N={experiment_N} ⛔（出报告页前必须已在 ledger 记账）")
    page = {
        "waterfall": cost_waterfall(result),
        "behavior": behavior_metrics(result),
        "gap": gap_decomposition(alpha_syn, alpha_blind, alpha_live),
        "experiment_N": experiment_N,
    }
    assert_no_cross(page)
    return page