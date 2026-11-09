# 报告卡（G041；D26 接线）：BacktestResult 的对外投影 + experiment_N（experiment 层接线）。
# D26 硬门槛复验（双层：run() 构造口 + 本卡出具口）——缺 universe_vintage/survivorship_flag
# ⇒ ⛔ 拒绝出具正式成绩。experiment_N 由调用方从 ledger.count 取（本模块 ⛔ 存储依赖）。
from dataclasses import dataclass

from .runner import BacktestResult


@dataclass(frozen=True)
class ReportCard:
    experiment_id: str
    universe_vintage: str
    survivorship_flag: bool
    experiment_N: int
    metrics: dict


def build_report_card(result: BacktestResult, *, experiment_id: str,
                      experiment_N: int) -> ReportCard:
    missing = []
    if not result.universe_vintage:
        missing.append("universe_vintage")
    if result.survivorship_flag is None:
        missing.append("survivorship_flag")
    if missing:
        raise ValueError(
            f"报告卡缺 {missing} ⇒ ⛔ 拒绝出具正式成绩（G041/D26）")
    if experiment_N < 1:
        raise ValueError(f"experiment_N={experiment_N} ⛔（出成绩前必须已在 ledger 记账）")
    metrics: dict = {}
    if result.track:
        nav0, nav1 = result.track[0][1], result.track[-1][1]
        if nav0:
            metrics["ret"] = float(nav1 / nav0 - 1)
    metrics["costs_total"] = str(result.costs_total)
    metrics["fills"] = len(result.fills)
    metrics["rejects"] = len(result.rejects)
    metrics["bars"] = len(result.track)
    return ReportCard(experiment_id=experiment_id,
                      universe_vintage=result.universe_vintage,
                      survivorship_flag=result.survivorship_flag,
                      experiment_N=experiment_N, metrics=metrics)