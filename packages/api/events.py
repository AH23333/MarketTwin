# -*- coding: utf-8 -*-
# D184（B173 游戏系统续期序四）：游戏内市场事件——注册表 + 纯函数掷点 +
# per-season 价格覆写层（纯函数 ⛔ I/O——I2 边界；server 接线 = open/reopen
# opt-in 闸 + trade/advance/bots/leaderboard/settle 定价面 EventStore 代理）。
# 语义：事件 = 价格断层事实——event_day 起 bar OHLC 同比例缩放
# （volume/halted/limit 旗不变——量能/停牌/布尔旗 ⛔ 事件改写；后续 bar 沿断层
# 后轨道持续——单日跳空 + 轨道维持——真实崩盘/题材潮数据形态同构）。
# 掷点：纯函数 seed = f"{sid}:market-event:{day}"（I2 ⛔ 全局随机态；
# 请求序无关 ⛔ 懒掷回溯漂移——(sid, day) 数学上先在，advance 只揭晓；
# 排程锚 = sid 季度首日 _season_anchor（S2026Q1→2026-01-01——纯 sid 派生
# ⛔ opened_at 依赖——同季排程与开赛时刻无关）。
# opt-in：seasons.events_enabled（open/reopen 落列；缺省 0——既有赛季/
# 证人群零漂移；reopen 缺省承接老季旗标——游戏体验随季延续）。
# 类型：black_swan 黑天鹅（全 symbol 跳空下行）/ sector_rally 题材潮
# （universe 子集跳空上行）；概率 EVENT_P 逐日；幅度 bp 区间纯整数运算
# ⛔ float 污染（D39 同族防线）。
# ⛔ 落表：排程 = 纯函数可随时重算（⛔ 第二真源——market_events 表不做；
# 历史面未来可枚举季度 firing days 现算——D184 注记）。
from __future__ import annotations

import datetime as _dt
import random
from decimal import Decimal

EVENT_P = Decimal("0.125")   # 逐日触发概率 1/8（服务面常量——可调 D184）
_MAG_MIN_BP = 600            # 最小幅度 6.00%（bp）
_MAG_MAX_BP = 1500           # 最大幅度 15.00%（bp）

# 事件注册表单源（id → (名称, 描述)——advance 揭晓面/前端展示共用
# ⛔ server 第二套文案）。
EVENTS: dict[str, tuple[str, str]] = {
    "black_swan": ("黑天鹅", "市场全标的跳空下行（event_day 起 OHLC 同比例下移）"),
    "sector_rally": ("题材潮", "题材 symbol 跳空上行（universe 子集同比例上移）"),
}


def _season_anchor(sid: str) -> _dt.date:
    """排程锚 = sid 季度首日（S2026Q1→2026-01-01——纯 sid 派生；锚前日
    ⛔ 事件——赛季事件面自季度起算）。"""
    return _dt.date(int(sid[1:5]), 1 + 3 * (int(sid[6]) - 1), 1)


def roll_event(sid: str, day: str, universe: list[str]) -> dict | None:
    """(sid, day) 事件掷点（纯函数——同参恒同果 I2 ⛔ 全局随机态）。
    返回 None = 无事件；{"event_id", "factor"（Decimal）, "symbols"
    （None = 全 symbol / 题材潮子集列表）}。幅度 bp 纯整数 → Decimal 精确
    （⛔ float 污染——D39 同族）；题材潮 universe 空 ⇒ None 如实（⛔ 虚构
    symbol）。"""
    rng = random.Random(f"{sid}:market-event:{day}")
    if rng.random() >= float(EVENT_P):
        return None
    bp = _MAG_MIN_BP + rng.randrange(_MAG_MAX_BP - _MAG_MIN_BP + 1)
    if rng.random() < 0.5:   # 黑天鹅：全场跳空下行
        return {"event_id": "black_swan",
                "factor": (Decimal(10000) - Decimal(bp)) / Decimal(10000),
                "symbols": None}
    if not universe:
        return None          # 题材潮无可选标的 ⇒ 如实无事件
    k = min(len(universe), 1 + rng.randrange(3))   # 1-3 只题材标的
    return {"event_id": "sector_rally",
            "factor": (Decimal(10000) + Decimal(bp)) / Decimal(10000),
            "symbols": sorted(rng.sample(universe, k))}


class EventStore:
    """D184：per-season 事件价格覆写层（只读 Store 代理——read_bars 唯一
    覆写点，其余面 __getattr__ 透传；read_actions（分红/拆股现金流）⛔
    覆写——真实现金流 ⛔ 事件改写）。factor(sym, ts) = Π 受影响事件因子
    （锚 ≤ event_day ≤ ts——逐日纯函数掷点缓存复用；多事件连乘——
    累计断层）。覆写字段 = open/high/low/close 同比例（价格轨道整体平移
    ⛔ 单字段漂移；store 行 limit_up/limit_down 布尔旗 ⛔ 缩放——涨跌停
    价派生在处理器层 _derive_seal——参考/当前价同走覆写面自洽）。"""

    def __init__(self, base, sid: str, universe: list[str]):
        self._base = base
        self._sid = sid
        self._universe = universe
        self._anchor = _season_anchor(sid)
        self._day_cache: dict[str, dict | None] = {}
        self._factor_cache: dict[tuple[str, str], Decimal] = {}

    def _event(self, day: str) -> dict | None:
        if day not in self._day_cache:
            self._day_cache[day] = roll_event(self._sid, day, self._universe)
        return self._day_cache[day]

    def _factor(self, symbol_id: str, ts: str) -> Decimal:
        """累计因子（锚..ts 逐日受影响事件连乘；ts < 锚 ⇒ 1——赛季前
        ⛔ 事件；(symbol, ts) 结果缓存——同请求重复读免重扫）。"""
        key = (symbol_id, str(ts))
        if key in self._factor_cache:
            return self._factor_cache[key]
        try:
            d = _dt.date.fromisoformat(str(ts)[:10])
        except ValueError:
            return Decimal(1)   # 盲 ts 无日历语义 ⇒ 如实无事件（K059 同族）
        f = Decimal(1)
        cur = self._anchor
        while cur <= d:
            ev = self._event(cur.isoformat())
            if ev is not None and (ev["symbols"] is None
                                   or symbol_id in ev["symbols"]):
                f *= ev["factor"]
            cur += _dt.timedelta(days=1)
        self._factor_cache[key] = f
        return f

    def read_bars(self, board: str, symbol_id: str, start: str,
                  end: str) -> list:
        rows = self._base.read_bars(board, symbol_id, start, end)
        if board != "LIVE" or not rows:
            return rows
        out = []
        for r in rows:
            f = self._factor(symbol_id, r["ts"])
            if f == 1:
                out.append(r)
                continue
            r2 = dict(r)
            # 价格四字段同比例缩放（store 行 limit_up/limit_down = 布尔旗
            # ⛔ 缩放——schema 布尔面；涨跌停价派生在处理器层 _derive_seal
            # ——参考价/当前价同走覆写面自洽；值面归一 Decimal（store 面
            # 可能 float——float × Decimal ⛔ TypeError；str() 过 Decimal
            # 精确语义同构下游 _D(str(...)) 包装口径））。
            for k in ("open", "high", "low", "close"):
                v = r2.get(k)
                if v is not None:
                    r2[k] = ((v if isinstance(v, Decimal)
                              else Decimal(str(v))) * f)
            out.append(r2)
        return out

    def __getattr__(self, name: str):
        return getattr(self._base, name)   # 其余面透传（read_actions/
        # list_symbols/is_st/source_health/…——单一覆写点纪律）
