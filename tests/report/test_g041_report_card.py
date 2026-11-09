# G041 证人：报告卡完整（D26 接线；packages/backtest/report.py）。
# 正件：run() 完整字段 ⇒ 出卡（experiment_N 接线自 ledger 实值）；双层门槛复验
#（run() 构造口 raise + 报告卡出具口 raise）；experiment_N=0 ⇒ ⛔ 未记账出成绩。
from decimal import Decimal as D

import pytest

from backtest.report import build_report_card
from backtest.runner import run
from experiment.ledger import ExperimentLedger, SPLIT_PURGED_EMBARGO
from kernel import Bar, FeeTable, MarketProfile

PROFILE = MarketProfile(market="CN_A", fees=FeeTable())


def _bars(n=5):
    return [Bar(symbol_id="X", ts=f"2026-01-{d:02d}", open=D("10"), high=D("11"),
                low=D("9"), close=D("10.5"), volume=1000) for d in range(1, n + 1)]


def _hold(state, visible):
    return []


def _run_ok():
    return run(_hold, _bars(), PROFILE, universe_vintage="2026-11-09",
               survivorship_flag=False)


def test_report_card_built_with_experiment_n(tmp_path):
    lg = ExperimentLedger(tmp_path / "exp.sqlite")
    rec = dict(account_id="A", season_id="S1", strategy_hash="h", params_hash="p",
               train_window="w", valid_window="v", split=SPLIT_PURGED_EMBARGO,
               metrics={"sharpe": 1.0}, created_at="2026-11-09T00:00:00")
    for _ in range(3):
        lg.record(**rec)
    card = build_report_card(_run_ok(), experiment_id="E1",
                             experiment_N=lg.count("A", "S1"))   # 接线：ledger 实值
    assert card.experiment_N == 3
    assert card.universe_vintage == "2026-11-09"
    assert card.survivorship_flag is False
    assert "ret" in card.metrics and "costs_total" in card.metrics


def test_mutation_arm_run_level_gate(tmp_path):
    with pytest.raises(ValueError):
        run(_hold, _bars(), PROFILE)          # D26 构造口：缺字段 ⛔ 出成绩


def test_mutation_arm_report_level_gate():
    from backtest.runner import BacktestResult
    with pytest.raises(ValueError):
        build_report_card(BacktestResult(universe_vintage="",
                                         survivorship_flag=False),
                          experiment_id="E1", experiment_N=1)
    with pytest.raises(ValueError):
        build_report_card(BacktestResult(universe_vintage="v",
                                         survivorship_flag=None),
                          experiment_id="E1", experiment_N=1)


def test_mutation_arm_unledgered_result_rejected():
    with pytest.raises(ValueError):
        build_report_card(_run_ok(), experiment_id="E1", experiment_N=0)  # ⛔ 未记账