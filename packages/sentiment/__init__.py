# 舆情开关骨架（D89 一期——B048 D75f 四期分期之一期：false-only——关路径现状全通）。
# false = 舆情不参与合成/快照/任何路径（现状语义）；快照/账本记录开关状态（blind_snapshot 接线）。
# 二期接线点 = LIVE 舆情源 + 舆情前视偏差教学关（D75f 期次注记）；
# 三期 = SYNTH 事件驱动生成（舆情→价格脉冲耦合）；
# 四期 = BLIND 舆情抽象化（I6 冲突裁决：抹身份留信号）。各期独立 D 裁决。
# ⛔ 前视红线：舆情信号 ⛔ 使用 t 时刻之后的信息（二期落地时 G031 同款防线）。


def sentiment_enabled(season_id: str) -> bool:
    """舆情开关（D89 一期 false-only——恒 False：关路径现状全通）。
    season_id 参数 = 二期按季开关预留（当前无季差异化——⛔ 假接参漂移）。"""
    return False