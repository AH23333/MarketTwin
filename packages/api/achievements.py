# -*- coding: utf-8 -*-
# D183（B172 游戏系统续期序三）：成就系统注册表单源（纯常量 ⛔ I/O——I2）。
# 语义：成就 = per-season 里程碑（achievements 表 PK (player_id, achievement_id,
# season_id)——同季幂等 INSERT OR IGNORE；达成时刻落账 achieved_at 服务端权威
# I4——事件驱动检测面 = trade 成交/advance 净值/settle 定版三入口（server 接线）
# ⛔ 读面现算（达成时刻留档语义）；档案展示 = GET /player achievements 键跨季
# 全集（D171 ③ 奖牌留档累积延伸）；隐式 mvp-player ⛔ players 行 ⇒ ⛔ 落行
# （无主成就 ⛔——GET /player 404 面自然不可见）。
ACHIEVEMENTS: dict[str, tuple[str, str]] = {
    # id: (名称, 描述)——MVP 五成就（检测点三入口对应）
    "first_trade": ("赛季首笔交易", "本季第一笔成交（trade 四动作任意一边）"),
    "first_profit": ("首次盈利", "本季净值首次超过初始资金 100 万（advance 检测）"),
    "survivor": ("赛季完成", "参与赛季批量结算定版（season_results 落表）"),
    "medalist": ("奖牌得主", "赛季定版名次前三（金/银/铜——D176）"),
    "tier_legend": ("传奇段位", "赛季定版收益率 ≥ +10%（LEGEND——D176 四档绝对收益）"),
}
