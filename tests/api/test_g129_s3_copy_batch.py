"""G129（B227/卷12+13 S3 文案批）：G-05 推进语境 / G-06 英雄区分因 / G-08 双引导降噪 /
G-09 话术残留清零 + 禁词升级 / H-01 三盘对照命名裁决——六臂棘轮。

拍板链：卷 12 工作单 S3 批（G-05/06/08/09 并入文案批）+ 卷 13 H-01 命名裁决
（用户拍板「改三盘对照」——index.html title / brand-sub / 开局页 tag / helpHTML 首句
四处同改；helpHTML 首句 B211 帮助浮层重做时已无「双盘」残留，本批实证收口）。
G-09 禁词升级 = test_g097 BANNED 随批扩（「跑数据管道」子串 + （服务端…重算/现读/缓存/
记账/原样/权威…）括注正则）；「（服务端重跑…）」ML 规则信任锚（卷 13 H-03 表扬面）豁免。

六臂：
  ① H-01 三盘对照：品牌位全改 + 「双盘对照」残留 = 0（index.html / main.ts / panels 家族全文）；
  ② G-06 英雄区分因：ApiError 404 判据 + 空表人话「还没有开赛的赛季」+ 真不可得分因
    （⛔ 旧「（服务端未启动？）」误诊面复辟）；
  ③ G-05 推进语境：0 成交 0 拒单回执语境行（市价单下单当时已成交——推进只处理挂单）
    + toast 分叉（无挂单撮合）；
  ④ G-09 残留清零：抽样三族新文案在场（查询盲池分位按钮 / 平台重算 / 行情生成后出现）
    + 旧串 = 0（（服务端重算 / 现读 / 按季缓存 / 原样 / 记账 / 不采纳 + 跑数据管道——家族全文）；
  ⑤ G-09 闸门升级本体在位：test_g097 禁词表含新正则 + 「跑数据管道」子串（回潮即红）；
  ⑥ G-08 双引导降噪：spotAutoTimer 一次性指位（7.5s 自动收 + 步骤记忆）+ 三径指位化 tip
    + 复读全量指令文案 = 0 + 引导轨常驻指令面保留（① 买第一单（游客可玩））。
"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"
FAMILY = ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
          "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")


def _read(fname: str) -> str:
    return (SRC / fname).read_text(encoding="utf-8")


def _family_code() -> str:
    """panels 家族代码面拼接（注释行豁免——治理注释 ⛔ 误咬；模板内行保留——helpHTML 全覆盖）。"""
    out: list[str] = []
    for f in FAMILY:
        for line in _read(f).splitlines():
            t = line.strip()
            if t.startswith("//") or t.startswith("*") or t.startswith("/*"):
                continue
            out.append(line)
    return "\n".join(out)


def test_g129_1_brand_three_boards() -> None:
    """① H-01：三盘对照命名裁决四处落位 + 双盘对照品牌残留 = 0。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "<title>MarketTwin · 三盘对照</title>" in html, "浏览器标签页标题"
    assert 'class="brand-sub">三盘对照投资游戏</span>' in html, "顶栏品牌副标"
    assert "双盘对照" not in html, "index.html 双盘对照残留（H-01 主账 ⛔ 复辟）"
    main = _read("main.ts")
    assert 'text: "三盘对照投资游戏"' in main, "开局页标题（四处之三）"
    assert "双盘对照" not in main, "main.ts 双盘对照残留"
    assert "双盘对照" not in _family_code(), "panels 家族双盘对照残留"
    admin = _read("panels-admin.ts")
    assert "三个盘之间的落差" in admin and "盘 1 · 真实盘 LIVE" in admin, \
        "helpHTML 三盘正文语义保持（H-01 收口 = 品牌名与正文同频，非删正文）"


def test_g129_2_hero_season_404_split() -> None:
    """② G-06：空表 ≠ 服务没开——分因文案 + 判据（B254/T-06·R-01 随动：hero 跟随
    ?season= 共用状态源——seasonDefault 404 判据退场，空表判据 = SEASON === ""）。"""
    ov = _read("panels-overview.ts")
    assert ': SEASON === ""' in ov, "空表判据（SEASON 未解析——B254/R-01 随动）"
    assert "还没有开赛的赛季——管理员开赛后自动出现" in ov, "空表人话（⛔ 误诊成服务端问题）"
    assert "赛季状态不可得——服务端可能未启动或正忙，⟳ 刷新重试" in ov, "真不可得分因文案"
    assert "服务端未启动？" not in ov, "旧误诊面（走查实锤：新库无赛季行被指「检查服务端」）⛔ 复辟"
    assert "getPlayerId, getSecret, isGuestPlayer }" in ov, "api import 收口（R-01：ApiError 404 判据退场随动——B264/NC-11 死名大扫再收口；B272/D276 随动：回流卡 getSecret 入列；B295：isGuestPlayer 入列）"
    assert "api.seasonDefault()" not in ov, "R-01 负锚：hero ⛔ seasonDefault 第二套现读"


def test_g129_3_advance_zero_context() -> None:
    """③ G-05：推进 0 成交 0 拒单语境——回执行 + toast 分叉。"""
    tr = _read("panels-trade.ts")
    assert 'if (!r.fills.length && !r.rejects.length && dir === "推进撮合")' in tr, \
        "语境行判据（推进回执 + 0 成交 0 拒单）"
    # B269/P1③ 随动（锚收窄——意图不变）：原断言句「你的市价单已在下单当时成交」对被拒
    # 玩家 = 假话（B267 P1③ 走查实锤）；改两态皆真中性句（成交或拒单在下单当时已定）。
    assert "市价单在下单当时已即时定案（成交或拒单）——推进只处理挂单（GTC/限价/止损）" in tr, "回执语境文案"
    assert "推进完成：无挂单撮合（市价单在下单当时已定——不经过推进）" in tr, "toast 分叉文案"
    assert "你的市价单已在下单当时成交" not in tr, "旧断言句退场（B269/P1③——被拒玩家见之 = 假话）"
    assert "推进完成：成交 ${r.fills.length} / 拒单 ${r.rejects.length}" in tr, "非零路径原 toast 保持"


def test_g129_4_dev_speak_swept() -> None:
    """④ G-09：话术残留清零——新文案在场 + 旧串 = 0（panels 家族代码面——注释豁免）。"""
    fam = _family_code()
    # 新文案在场（抽样点位）
    assert 'text: "查询盲池分位", className: "btn"' in _read("panels-admin.ts"), "分位按钮去括注"
    assert "平台重算净值" in fam and "（平台重算，非自报）" in fam, "平台/官方口径人话化"
    assert "家族命名由平台登记" in fam, "lab 家族卡副标"
    assert "行情生成后出现" in fam, "LIVE 空标的玩家语"
    assert "下单以平台校验为准" in fam, "校验权威人话化"
    assert "开赛生成行情后出现在这里" in fam and "（生成后 ⟳ 刷新）" in fam, "三盘曲线空/缺分因"
    assert "（原样数值）" in fam, "lab 回测指标副标去括注"
    # 旧串 = 0（家族代码面——注释豁免：治理注释可留「服务端现读」工程口径，玩家面 ⛔）
    for old in ("（服务端重算", "（服务端现读", "（服务端按季缓存", "（服务端原样",
                "（服务端记账", "（服务端不采纳", "（服务端权威）", "跑数据管道"):
        assert old not in fam, f"G-09 旧话术残留：{old}"


def test_g129_5_banned_gate_upgraded() -> None:
    """⑤ G-09 闸门升级本体在位——test_g097 禁词表含新子串 + 括注正则（回潮即红）。"""
    g097 = (Path(__file__).resolve().parent / "test_g097_copy_ratchet.py").read_text(encoding="utf-8")
    assert '"跑数据管道"' in g097, "禁词表缺「跑数据管道」子串（B227/G-09 升级）"
    assert "（服务端[^）]*(?:重算|现读|缓存|记账|原样|权威)[^）]*）" in g097, "缺括注技术词正则"
    # 豁免面实证：ML 规则信任锚（服务端重跑——卷 13 H-03 表扬面）不在禁词正则内
    rx_line = next(l for l in g097.splitlines() if "重算|现读" in l)
    assert "重跑" not in rx_line, "重跑 ⛔ 入禁（信任锚误伤）"


def test_g129_6_spotlight_one_shot_pointer() -> None:
    """⑥ G-08：双引导降噪——spotlight 一次性指位 + 轨常驻指令面。"""
    main = _read("main.ts")
    # 一次性指位：7.5s 自动收 + 步骤记忆（复亮 = 噪音回潮）
    assert "spotAutoTimer" in main, "自动收计时器在位"
    assert "}, 7500);" in main, "一次性指位 ~7.5s 自动收"
    assert "spotDismissedKeys.add(key);\n    spotlightClear();" in main, "自动收同记步骤（不复弹）"
    # 三径指位化 tip（轨载指令、spotlight 只指哪里）
    assert '"买第一单的入口"' in main, "游客步① 指位 tip"
    assert '"去注册的入口"' in main, "游客步② 指位 tip"
    assert "「${cur.title}」的入口" in main, "任务链指位 tip"
    # 复读全量指令文案 = 0（走查实锤：轨 + 气泡同屏双份「买第一单」）
    assert "买第一单（游客就能玩）——选代码、填数量、点买入" not in main, "步① 复读面 ⛔ 复辟"
    assert "注册一个账号——战绩才保留得下来" not in main, "步② 复读面 ⛔ 复辟"
    # 引导轨常驻指令面保留（降噪 ≠ 撤轨）
    assert '"① 买第一单（游客可玩）"' in main, "轨步① 指令文案（常驻唯一指令源）"
    assert '"② 注册保留战绩"' in main, "轨步② 指令文案"
