# capability 声明（docs/04 §3：能力驱动转移，⛔ 转到缺字段的源假装完整）
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class FeedKind(str, Enum):
    EOD = "EOD"
    DELAYED = "DELAYED"
    IEX = "IEX"
    SIP = "SIP"


@dataclass(frozen=True)
class Capabilities:
    bars_eod: bool = False
    bars_intraday: bool = False
    adj_factor: bool = False
    dividends: bool = False
    splits: bool = False
    delisted_symbols: bool = False
    pit_constituents: bool = False
    fundamentals: bool = False
    calendar: bool = False
    gap_recoverable: bool = False   # 缺口可补性声明（D31/K014：baostock=True/akshare=False）
    feed_kind: FeedKind = FeedKind.EOD
    markets: tuple[str, ...] = ()

    def covers(self, need: "Capabilities") -> bool:
        """目标源必须覆盖当前所需 capability（docs/04 §3 转移规则）。
        ⛔ gap_recoverable 不进 covers()——它是补取策略依据，非需求能力（D31）。"""
        for f in ("bars_eod", "bars_intraday", "adj_factor", "dividends",
                  "splits", "delisted_symbols", "pit_constituents",
                  "fundamentals", "calendar"):
            if getattr(need, f) and not getattr(self, f):
                return False
        return True
