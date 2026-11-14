# Provider Adapter 契约（docs/04 §3）+ FakeProvider（证人专用，⛔ 单测联网）。
# 真实源 adapter（akshare/baostock）在 adapters.py，延迟/失败语义由本层声明。
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from .capabilities import Capabilities


@dataclass(frozen=True)
class RawBar:
    symbol_id: str
    ts: str                      # YYYY-MM-DD
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None
    volume: int | None
    amount: Decimal | None = None
    adj_factor: Decimal = Decimal("1")
    halted: bool = False
    limit_up: bool = False
    limit_down: bool = False


@dataclass(frozen=True)
class RawAction:
    symbol_id: str
    ts: str                      # 除权除息日
    type: str                    # DIVIDEND | SPLIT（真源行动面；ST_HAT_ON/OFF 为库内派生 ⛔ RawAction——D160）
    per_share_cash: Decimal | None = None
    split_ratio: int | None = None


class ProviderAdapter(Protocol):
    id: str

    def capabilities(self) -> Capabilities: ...

    def health(self) -> str: ...          # OK | UNHEALTHY

    def fetch_bars(self, symbols: tuple[str, ...], start: str, end: str
                   ) -> list[RawBar]: ...

    def fetch_corporate_actions(self, symbols: tuple[str, ...], start: str, end: str
                                ) -> list[RawAction]: ...


class FakeProvider:
    """证人用可控源：可编程数据、失败序列、能力声明。"""

    def __init__(self, pid: str, caps: Capabilities,
                 bars: list[RawBar] | None = None,
                 actions: list[RawAction] | None = None,
                 fail_times: int = 0, fail_exc: Exception | None = None):
        self.id = pid
        self._caps = caps
        self.bars = list(bars or [])
        self.actions = list(actions or [])
        self.fail_times = fail_times
        self.fail_exc = fail_exc or RuntimeError("simulated 429")
        self.calls: list[tuple[tuple[str, ...], str, str]] = []

    def capabilities(self) -> Capabilities:
        return self._caps

    def health(self) -> str:
        return "OK"

    def fetch_bars(self, symbols, start, end):
        self.calls.append((tuple(symbols), start, end))
        if self.fail_times > 0:
            self.fail_times -= 1
            raise self.fail_exc
        return [b for b in self.bars if b.symbol_id in set(symbols)
                and start <= b.ts <= end]

    def fetch_corporate_actions(self, symbols, start, end):
        return [a for a in self.actions if a.symbol_id in set(symbols)
                and start <= a.ts <= end]
