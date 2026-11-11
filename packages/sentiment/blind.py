# sentiment/blind.py —— 舆情信号 BLIND 抽象化（D93 四期——B048「I6 冲突裁决：抹身份留信号」）。
# I6 冲突本质：舆情信号天然绑定原始 symbol/真实日期——直接进 BLIND 面 = 泄漏原始身份（I6 ⛔）。
# 裁决 = 映射在混淆侧：secret_map 只用于映射过程（⛔ 出现在输出）——输出 = {rand_id, rel_idx,
# direction}（信号本体——⛔ 原始身份）。
# 对象 = LIVE 舆情信号（真实 symbol/发布日期——secret_map 映射链成立；三期 SYNTH day_idx
# 与 rel_idx 不同日历 ⛔ 混用）。
# 开关门控：sentiment_enabled False ⇒ []（false-only 现状语义——D89 延续）；映射核心拆
# _map_signals 纯函数（证人直测——门控与逻辑分离——B064 同款张力解法）。
# 未知 symbol/日期 raise（⛔ 静默丢弃——G049 家族精神）。
from sentiment import sentiment_enabled

# 信号形态钉：LIVE 舆情每日聚合方向（教学/演示级抽象——二期 news.py 的新闻按日聚合）
SIGNAL_KEYS = {"symbol", "day", "direction"}


def _map_signals(news_signals: list[dict], secret_map: dict) -> list[dict]:
    """映射核心（纯函数——证人直测）：真实身份 → rand_id/rel_idx + direction 保留。
    ⛔ secret_map 只用于映射过程（不出现在输出——I6）；未知 symbol/日期 raise。"""
    sym_map, date_map = secret_map["symbols"], secret_map["dates"]
    out = []
    for n in news_signals:
        missing = SIGNAL_KEYS - set(n)
        if missing:
            raise ValueError(f"舆情信号 ⛔ 缺键 {sorted(missing)}（形态钉 SIGNAL_KEYS）")
        if n["symbol"] not in sym_map:
            raise ValueError(f"舆情事件 symbol ⛔ 不在混淆映射（{n['symbol']}"
                             "——⛔ 静默丢弃——G049 家族精神）")
        if n["day"] not in date_map:
            raise ValueError(f"舆情事件日期 ⛔ 不在混淆映射（{n['day']}"
                             "——⛔ 静默丢弃——G049 家族精神）")
        out.append({"rand_id": sym_map[n["symbol"]],
                    "rel_idx": date_map[n["day"]],
                    "direction": n["direction"]})
    return out


def abstract_for_blind(news_signals: list[dict], secret_map: dict,
                       season_id: str, config_path=None) -> list[dict]:
    """门控入口（D101 设置驱动——sentiment_enabled 读用户设置（缺省 False——D89 现状
    语义零破坏）；开启后 = _map_signals 映射输出——⛔ 输出无原始身份；
    config_path = 可测性参数（证人 tmp 注入——D101）。"""
    if not sentiment_enabled(season_id, config_path=config_path):
        return []
    return _map_signals(news_signals, secret_map)