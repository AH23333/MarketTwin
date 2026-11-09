# 揭示公平（G046；D46）：确定性调度表——同季同参数 ⇒ 逐项相等；
# 顺序逐日揭示（bar i 第 i+1 日）；rel_idx 与 blind.obfuscate 对齐（B-0001 形）。
# byok=True ⇒ raise（⛔ 加速揭示——BYOK 只影响数据源限额（D07），⛔ 触及揭示时序）。
def reveal_schedule(season_id: str, n_days: int, *, byok: bool = False) -> list:
    if byok:
        raise ValueError(
            "byok ⛔ 加速揭示（G046——BYOK 只影响数据源限额，⛔ 触及揭示时序；"
            "同季同盘同时刻同 bar）")
    if not season_id:
        raise ValueError("season_id ⛔ 空")
    if n_days < 1:
        raise ValueError(f"n_days={n_days} ⛔ <1")
    return [(f"B-{i + 1:04d}", i + 1) for i in range(n_days)]