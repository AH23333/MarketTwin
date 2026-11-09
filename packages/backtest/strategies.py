# 测试策略（D26：流程验证件，⛔ 投资建议；报告侧展示同款标注）
from __future__ import annotations

from decimal import Decimal

from kernel import Bar, OrderIntent, OrderType, Side, Tif

from .runner import StrategyFn  # noqa: F401 (typing)


def buy_and_hold(symbol_id: str, qty: int = 100) -> "object":
    """首根见后下一根全仓买入，此后永不操作（parity 基准件）。"""
    fired = {"done": False}

    def strat(state, visible):
        if fired["done"] or not visible:
            return ()
        fired["done"] = True
        return (OrderIntent(order_id="BH1", symbol_id=symbol_id, side=Side.BUY,
                            type=OrderType.MARKET, qty=qty, tif=Tif.GTC),)
    return strat


def sma_cross(symbol_id: str, fast: int = 5, slow: int = 20, unit: int = 100) -> object:
    """SMA 金叉买入（空仓时）/死叉清仓（持仓时）。只用截至 t 的收盘价（runner 保证窗口）。"""
    last_sig = {"pos": None}

    def _sma(closes, n):
        return sum(closes[-n:]) / n if len(closes) >= n else None

    def strat(state, visible):
        closes = [float(b.close) for b in visible if str(b.symbol_id) == symbol_id]
        if len(closes) < slow + 1:
            return ()
        f_now = _sma(closes, fast)
        s_now = _sma(closes, slow)
        f_was = _sma(closes[:-1], fast)
        s_was = _sma(closes[:-1], slow)
        cross_up = f_was <= s_was and f_now > s_now
        cross_dn = f_was >= s_was and f_now < s_now
        pos = state.positions[0].qty if state.positions else 0
        want = None
        if cross_up and pos == 0:
            want = ("BUY", f"X{len(closes)}")
        elif cross_dn and pos > 0:
            want = ("SELL", f"X{len(closes)}")
        if want is None or want[1] == last_sig["pos"]:
            return ()
        last_sig["pos"] = want[1]
        side = Side.BUY if want[0] == "BUY" else Side.SELL
        qty = unit if side == Side.BUY else pos  # 卖出清仓（余额可能不足 unit 整数倍 ⇒ odd_lot allowed）
        if qty <= 0:
            return ()
        return (OrderIntent(order_id=want[1], symbol_id=symbol_id, side=side,
                            type=OrderType.MARKET, qty=qty, tif=Tif.DAY),)
    return strat
