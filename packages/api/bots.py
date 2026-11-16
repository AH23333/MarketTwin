# -*- coding: utf-8 -*-
# D181（B170 游戏系统续期序一）：AI 机器人玩家策略单源（纯函数 ⛔ I/O——I2
# 边界；server 回合接线 = advance 尾 _bots_turn）。
# 形态：bot = players 普通行（player_id = bot-{strategy}-{nn} 前缀约定 ⛔ 新列
# 零迁移）+ join 同源初始资金（cash 100 万 D102/D173）——rank/leaderboard/settle
# 真玩家池自动兼容（D171 ②「rank 面升级真玩家池」延伸：单玩家也有对手）。
# 前视防线：策略信号面 = hist（升序 ⛉ ≤ adv_day-1——G019/D103 次日 open
# 同款语义：advance 日 bar 撮合 = 信号日次日成交 ⛔ 信号日当根）。
# 确定性：random 策略 seed = f"{sid}:{bot_id}:{adv_day}" 稳定派生（I2 ⛔ 全局
# 随机态）；momentum/buyhold 天然确定（字典序平局打破）。
from __future__ import annotations

import random
import re
from decimal import Decimal

BOT_STRATEGIES = ("momentum", "buyhold", "random")   # 白名单（G085 拒面）
BOT_COUNT_MAX = 8            # spawn 上限（防刷）
BOT_UNIVERSE_MAX = 20        # universe 上限（回合读面成本控制）
BOT_UNIVERSE_DEFAULT = 8     # 缺省 universe 大小（list_symbols 字典序前 N）
_CASH_FACTOR = Decimal("0.9")   # 建仓成本余量（佣金/滑点/次日 open 跳空兜底——
                                # 预算 0.9×cash，现金 ⛏ 超扣由 kernel reject 诚实兜底）
# D182（B171 游戏系统续期序二）：系统 bot 精确形态（bot-{strategy}-{nn}——
# 用户自选 bot-foo ⛔ 误伤；carry_over 玩家承接排除面单源）。
SYSTEM_BOT_RE = re.compile(r"^bot-(" + "|".join(BOT_STRATEGIES) + r")-\d{2}$")


def is_system_bot(pid: str) -> bool:
    """系统 bot 精确判别（spawn 生成形态——用户自选近似 id ⛔ 误伤）。"""
    return bool(SYSTEM_BOT_RE.fullmatch(pid))


def bot_pid(strategy: str, n: int) -> str:
    """bot player_id（bot-{strategy}-{nn}——PLAYER_RE 合规 1-32 位字母数字_-）。"""
    return f"bot-{strategy}-{n:02d}"


def bot_display_name(strategy: str, n: int) -> str:
    """bot 显示名（≤32 字——players.display_name 校验同源）。"""
    _zh = {"momentum": "动量", "buyhold": "长持", "random": "随机"}
    return f"机器人·{_zh[strategy]}{n:02d}"


def _ret(hist: list[Decimal]) -> Decimal | None:
    """区间收益（末/首 − 1）；单根 ⇒ None（无动量面——如实 ⛔ 虚构）。"""
    if len(hist) < 2:
        return None
    return hist[-1] / hist[0] - 1


def decide(strategy: str, *, sid: str, bot_id: str, adv_day: str,
           cash: Decimal, positions: dict[str, int],
           hist: dict[str, list[Decimal]]) -> tuple[tuple[str, str, int], ...]:
    """纯策略回合决策：cash/positions = 账户现值；hist = {symbol: 收盘序列
    （升序 ⛉ ≤ adv_day-1）}；返回 0..N 条 (side, symbol_id, qty)（side ∈
    buy/sell——qty > 0 过滤保证）。"""
    if strategy not in BOT_STRATEGIES:
        raise ValueError(f"bot strategy ⛔ {strategy}（白名单外——D181）")
    if strategy == "buyhold":
        if positions or not hist:
            return ()                      # 建仓后长持（一动不动是策略）
        out = []
        per = cash * _CASH_FACTOR / Decimal(len(hist))
        for sym in sorted(hist):
            px = hist[sym][-1]
            if px > 0:
                out.append(("buy", sym, int(per / px)))
        return tuple(o for o in out if o[2] > 0)
    if strategy == "momentum":
        ranked = sorted(((s, _ret(h)) for s, h in hist.items()),
                        key=lambda kv: (kv[1] is None, -(kv[1] or Decimal(0)), kv[0]))
        top = ranked[0][0] if ranked else None
        if top is None:
            return ()
        if not positions:
            px = hist[top][-1]
            return (("buy", top, int(cash * _CASH_FACTOR / px)),) if px > 0 else ()
        out = []
        for sym in sorted(positions):      # 持仓非 top 全清（换仓）
            if sym != top:
                out.append(("sell", sym, positions[sym]))
        if top not in positions:
            px = hist[top][-1]
            if px > 0:
                out.append(("buy", top, int(cash * _CASH_FACTOR / px)))
        return tuple(o for o in out if o[2] > 0)
    # random：seeded 稳定派生（I2——同 (sid, bot_id, adv_day) 同决策 ⛔ 全局随机态）
    rng = random.Random(f"{sid}:{bot_id}:{adv_day}")
    if rng.random() < 0.4 or not hist:
        return ()                          # 40% 持币观望
    if not positions or rng.random() < 0.6:
        sym = sorted(hist)[rng.randrange(len(hist))]
        px = hist[sym][-1]
        return (("buy", sym, int(cash * _CASH_FACTOR / px)),) if px > 0 else ()
    sym = sorted(positions)[rng.randrange(len(positions))]
    return (("sell", sym, positions[sym]),)
