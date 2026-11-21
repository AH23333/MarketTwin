# sentiment/events.py —— SYNTH 舆情事件生成器（D92 三期——D75f「SYNTH 事件驱动舆情生成
# （舆情→价格脉冲耦合）」）。
# ⛔ D53 闸门防线：事件耦合只在 events 显式注入时生效（generate(events=None) 默认路径
# 逐字节零变更——闸门校准不动——D53_PARAMS 防线）；sentiment_enabled 恒 False（生产关），
# events 注入 = 测试/演示显式路径。确定性：同 season_id + seed + 输入 ⇒ events 逐字节相同。
# ⛔ 前视语义：day_idx ∈ [0, n_days)（事件日 ⛔ 越界——G031 同款防线精神）。
import hashlib

import numpy as np


def gen_events(season_id: str, n_days: int, symbols: list[str], *,
               seed: str, n_events: int = 6) -> list[dict]:
    """SYNTH 舆情事件模拟（确定性）：事件 = {symbol, day_idx, impact}。
    impact ∈ ±[0.03, 0.08]（方向 50/50——事件冲击强度——⛔ 不超主板 ±10% 段位限）。"""
    rng = np.random.default_rng(int(hashlib.sha256(
        (season_id + ":" + seed).encode()).hexdigest()[:16], 16))
    events = []
    for _ in range(n_events):
        sym = symbols[int(rng.integers(0, len(symbols)))]
        day = int(rng.integers(0, n_days))
        impact = round(float(rng.uniform(0.03, 0.08)) * (1 if rng.random() < 0.5 else -1), 4)
        events.append({"symbol": sym, "day_idx": day, "impact": impact})
    return sorted(events, key=lambda e: (e["day_idx"], e["symbol"]))


def apply_events(rows: list[dict], events: list[dict]) -> list[dict]:
    """事件→价格脉冲耦合（纯函数——⛔ rows 不变返回新 list）：事件日 close *= (1+impact)
    （同 (sym, day) 多事件累乘，序 = events 排序序），high/low 同步扩展保 OHLC 自洽
    （low ≤ min(o,c) ≤ max(o,c) ≤ high）。ts 格式与 generate 对齐 = SYNTH-{day+1:04d}。
    B248/EM-10：次日 open 随动事件日冲击后收盘（原伤：只冲事件日 close/高价/低价——
    次日 open=未冲击旧 close ⇒ +0.08 事件制造次日 −7.4% 级人为隔夜回跳——合成盘
    系统性「事件后均值回归」伪形态）；次日 high/low 同步扩展含新 open（自洽维持）；
    末事件日无次行不处理；rows 按生成序（ts 升序——generate 契约）。"""
    by_key: dict = {}
    for e in events:
        by_key.setdefault((e["symbol"], "SYNTH-%04d" % (e["day_idx"] + 1)), []).append(
            e["impact"])
    _next_open: dict[str, float] = {}   # sym → 事件日冲击后收盘（次日 open 接力）
    out = []
    for r in rows:
        if r["symbol_id"] in _next_open:
            o = _next_open.pop(r["symbol_id"])           # B248/EM-10 次日 open 随动
            r = dict(r)
            r["open"] = round(o, 4)
            r["high"] = round(max(float(r["high"]), o, float(r["close"])), 4)
            r["low"] = round(min(float(r["low"]), o, float(r["close"])), 4)
        key = (r["symbol_id"], r["ts"])
        if key in by_key:
            r = dict(r)
            c = float(r["close"])
            for imp in by_key[key]:
                c *= 1.0 + imp
            r["close"] = round(c, 4)
            r["high"] = round(max(float(r["high"]), float(r["open"]), c), 4)
            r["low"] = round(min(float(r["low"]), float(r["open"]), c), 4)
            _next_open[r["symbol_id"]] = float(r["close"])   # 冲击后收盘（已 round）
        out.append(r)
    return out