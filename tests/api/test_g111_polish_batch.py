# tests/api/test_g111_polish_batch.py —— G111 细节打磨批棘轮（B208/D215 = C21 + W6 + C25 + C6 收口；
# 判据（design_review_b199 候选池 04 队列区）：4 臂序列化 B208 行方案）：
#   ① C21 涨跌箭头：panels.ts arrowTxt helper 在位且恰 9 处调用（B208 原 8 处：标的列表两列/
#     主图最新行/交易台 twin 盈亏/代码下拉行/代码提示/速览涨跌榜/账户 twin + B210/C27 开箱卡
#     收盘较前日位 +1——色弱可读：方向不止靠红绿；判据与颜色类同构 >= 0 ▲）；图例 chip 箭头尾缀在位（chip 方向原仅 chip-up/down 色标）；
#     dayPct null 诚实缺省分支（"—"）不破（LF3-04 降级 ⛔ 假 0——恰 2 处守恒）；
#   ② W6 开局页单绿：main.ts entryGate 内「注册并进入」撤 btn-accent（注册 = 次路径，
#     主按钮 = 游客直进）；登录态（/auth/me 通过）guestBtn 撤 btn-accent——续玩为唯一主按钮
#     （双绿并存易误点）；「继续游戏」仍 btn-accent（主按钮不降级）；
#   ③ C25 排行榜自动现读：进主控台即拉榜单——sid 就绪（SEASON_RE_FRONTEND）lbBtn.click()
#     自动触发在位；未就绪走静默提示（⛔ 进面板弹格式错 toast）；
#   ④ C6 档案自动现读：进主控台即拉当前玩家档案——getPlayerId() 已设 profileBtn.click()
#     自动触发在位；未设静默提示（手动查询按钮不撤——刷新路径保留）。
# 变异候选：删 arrowTxt 任一处 → ①红；chip 尾缀删 → ①红；regBtn 回 btn-accent → ②红；
#   删 guestBtn 撤绿 → ②红；删 lbBtn.click() 自动触发 → ③红；删 profileBtn.click() → ④红。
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


def test_g111_1_c21_arrows_on_change_displays() -> None:
    src = _panels()
    assert "const arrowTxt = (v: number, s: string): string" in src, "C21：arrowTxt helper 缺位（B208 声明既丢）"
    uses = len(re.findall(r"arrowTxt\(", src))   # 定义行为 `arrowTxt = (` 不入此计
    assert uses == 12, f"C21：arrowTxt 调用应恰 12 处（9 + B213 总览页 twin 两处 + B226/G-07 揭示开盒马甲涨跌榜一处；现状 {uses}）——涨跌显示位箭头覆盖面漂移"
    # dayPct null 诚实缺省分支守恒（LF3-04——箭头不吞缺省语义）
    guards = len(re.findall(r'd1 === null \? "—" : arrowTxt\(d1, fmt\.pct\(d1\)\)', src))
    assert guards == 2, f"C21：dayPct null→— 诚实缺省分支应恰 2 处（现状 {guards}）"
    # 图例 chip 箭头尾缀（chip 原仅 chip-up/down 色标——色盲不可读）
    assert re.search(
        r'text: `\$\{m\.sym\.replace\("B4", "…"\)\} \$\{m\.chg >= 0 \? "▲" : "▼"\}`', src
    ), "C21：图例 chip 箭头尾缀缺位"


def test_g111_2_w6_single_accent_entry_gate() -> None:
    src = _main()
    # 注册按钮撤绿（开局页双绿之一——注册是次路径）
    assert re.search(
        r'const regBtn = el\("button", \{ text: "注册并进入", className: "btn" \}', src
    ), "W6：「注册并进入」应撤 btn-accent（开局页单绿）"
    assert 'text: "注册并进入", className: "btn btn-accent"' not in src, "W6：注册按钮回绿——双绿复活"
    # 登录态游客按钮撤绿（续玩 = 唯一主按钮）
    assert "guestBtn.classList.remove(\"btn-accent\")" in src, "W6：登录态 guestBtn 撤绿缺位（续玩非唯一主按钮）"
    # 继续游戏仍为主按钮（不降级）
    assert 'const contBtn = el("button", { className: "btn btn-accent entry-cta", text: "继续游戏" })' in src, \
        "W6：「继续游戏」主按钮 accent 丢失"


def test_g111_3_c25_leaderboard_autoload() -> None:
    src = _panels()
    assert "if (SEASON_RE_FRONTEND.test(curSid())) lbBtn.click();" in src, \
        "C25：排行榜进面板自动现读触发缺位"
    assert "赛季编号未就绪——填好后点「刷新排行榜」" in src, "C25：sid 未就绪静默提示缺位"


def test_g111_4_c6_profile_autoload() -> None:
    src = _panels()
    assert "if (getPlayerId()) profileBtn.click();" in src, "C6：档案进面板自动现读触发缺位"
    assert "未设当前玩家——注册/登录后自动展示，或点上方按钮查询" in src, "C6：未设玩家静默提示缺位"
