# packages/backtest —— M2 首刀（B012）：回测 runner + 测试策略。
# 依赖 kernel/store（走同一内核 I1，D25 parity 有运行时证据）；⛔ 自有成本实现。
from .runner import BacktestResult, StrategyFn, run
from .strategies import buy_and_hold, sma_cross

__all__ = ["run", "BacktestResult", "StrategyFn", "buy_and_hold", "sma_cross"]
