# tests/api/test_g112_secret_card_migration.py —— G112 口令卡迁移批棘轮（B209/D216 = W7 收口；
# 判据（design_review_b199 候选池 W7「管理口令卡迁主控台」——C19 同族）：4 臂序列化 B209 行方案）：
#   ① W7 卡迁移落位：panels.ts 管理口令卡（card-k「管理口令（本地单机口径——仅存本页内存，刷新即清）」
#     + secIn/secSave 声明）恰一套且位于 renderGameConsole 内（index 夹逼：> "export async function
#     renderGameConsole" 且 < "段一：赛季运营"）——交易台（renderTrade）不再持有口令卡；
#     「仅本会话内存」真话保留（G102 臂 64 同判据 ⛔ 误伤）；
#   ② 指路文案全迁：panels.ts + main.ts 旧指路「交易台」顶部 计 0 处（原 11 处全清）；
#     面外指路「游戏主控台」输入 ≥ 6 处（结算排名×3/分位/回测×2/ML/帮助）在位；
#   ③ 主控台本面板指路：needSecret 守卫「请在本面板上方输入」+ needAuth「本面板上方输入管理口令」
#     + main.ts tabCoach console「本面板上方输入」在位（口令卡已在主控台——指路就近）；
#   ④ 迁移不破链：getSecret/setSecret 仍自 ./api.js 导入（主控台卡消费）；「保存到本会话」按钮恰 1 处
#     （原交易台按钮随卡迁走 ⛔ 双卡并存）。
# 变异候选：卡搬回交易台 ⇒ ①红；任一旧指路文案回潮 ⇒ ②红；needSecret/coach 指路删 ⇒ ③红；
#   删 import 或按钮复制 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"


def _panels() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (WEB / "src" / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def _main() -> str:
    return (WEB / "src" / "main.ts").read_text(encoding="utf-8")


def test_g112_1_secret_card_in_console_not_trade() -> None:
    src = _panels()
    card_k = src.count("管理口令（本地单机口径——仅存本页内存，刷新即清）")
    assert card_k == 1, f"W7：口令卡 card-k 应恰 1 处（现状 {card_k}）——双卡或丢卡"
    sec_in = src.count("const secIn = el(")
    assert sec_in == 1, f"W7：secIn 声明应恰 1 处（现状 {sec_in}）——交易台残留或双声明"
    console_start = src.index("export async function renderGameConsole")
    sec_pos = src.index("const secIn = el(")
    duan1 = src.index("段一：赛季运营")
    assert console_start < sec_pos < duan1, "W7：口令卡应位于 renderGameConsole 内（段一前）——迁移落位漂移"
    assert "仅本会话内存" in src, "G102 真话保留：仅本会话内存 话术丢（⛔ 误伤 G102 臂 64）"
    # 交易台 renderTrade 内无口令卡（renderTrade 起止夹逼）
    trade_start = src.index("export async function renderTrade")
    trade_end = src.index("export async function renderLoan")
    trade_body = src[trade_start:trade_end]
    assert "管理口令（本地单机口径" not in trade_body, "W7：交易台仍持口令卡——迁移未完成"
    assert "const secIn" not in trade_body, "W7：交易台残留 secIn 声明"


def test_g112_2_stale_signposts_cleared() -> None:
    panels = _panels()
    main = _main()
    stale = panels.count("「交易台」顶部") + main.count("「交易台」顶部")
    assert stale == 0, f"W7：旧指路「交易台」顶部 应清零（现状 {stale} 处残留）"
    # B211 随动：helpHTML 指路随 5+1 导航改路径形「管理区 → 游戏主控台」（语义不变——
    # 去掉前导「后两形态同计；B073 旧证人随动先例）
    new_ptrs = len(re.findall(r"游戏主控台」输入管理口令|到「游戏主控台」输入", panels))
    assert new_ptrs >= 6, f"W7：面外新指路应 ≥ 6 处（现状 {new_ptrs}）——指路覆盖面漂移"


def test_g112_3_console_local_signposts() -> None:
    src = _panels()
    assert "请在本面板上方输入" in src, "W7：needSecret 本面板指路缺位"
    assert "本面板上方输入管理口令" in src, "W7：needAuth 本面板指路缺位"
    main = _main()
    assert "需管理口令，本面板上方输入" in main, "W7：tabCoach console 本面板指路缺位"


def test_g112_4_wiring_intact() -> None:
    src = _panels()
    assert 'getSecret, setSecret' in src or re.search(r"getSecret,\s*setSecret", src), \
        "W7：getSecret/setSecret 导入链断（主控台卡消费）"
    save_btn = src.count('"保存到本会话"')
    assert save_btn == 1, f"W7：「保存到本会话」应恰 1 处（现状 {save_btn}）——双卡并存"
    assert "开赛/结算/归档/种 AI 对手为管理操作——需管理口令（本卡输入）" in src, \
        "W7：主控台口令卡提示文案（管理操作清单+玩家免口令）缺位"
