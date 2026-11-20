# tests/api/test_g106_copy_polish.py —— G106 文案清账棘轮（B204/D210 = C13/C20/W16 收口）
# 判据（design_review_b199 C20 + W16 + C13 尾清——玩家面开发者残余根除）：
#   ① 显示面禁词字面量 = 0（panels.ts 字符串字面量内）：「client_claim JSON」「additive：」
#     「verdict」「提交实验（POST」「本会话态——」「逐项对拍一致」「T1 工作台」「未设置（缺省 MVP 面）」
#     「RAISE_DIFFICULTY」——注释豁免（治理面留代码注释，提取法 G097 同构：逃逸感知引号 +
#     模板静态块）；
#   ② 时间人话正锚：ui.ts fmt.day/fmt.dateTime 双导出在位 + panels.ts 调用点 ≥ 5（ISO 微秒
#     串直出根除的构造证明——值面全走格式化出口）；
#   ③ 高级申报折叠正锚：panels.ts 在位「adv-claim」details 结构（client_claim 收进可选折叠，
#     ⛔ 玩家首屏面对 JSON 输入框）；
#   ④ 「T1 工作台」= 0（改名「策略工作台」——C20-6 路人可解性；B211 随动：正锚随 5+1
#     导航迁 main.ts PANEL_LABEL（二级页签名）+ panels.ts 面板头——index.html 只余 6 页签）。
# 变异候选：恢复任一字面量 ⇒ ①红；fmt.day 调用清零 ⇒ ②红；折叠拆回裸露 ⇒ ③红；tab 改回名 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"


def _panels_family() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (WEB / "src" / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )

BANNED_PANELS = [
    "client_claim JSON", "additive：", '"verdict"', "text: \"verdict\"",
    "提交实验（POST", "本会话态——", "逐项对拍一致", "T1 工作台",
    "未设置（缺省 MVP 面）", "RAISE_DIFFICULTY",
]


def _literals(text: str) -> list[str]:
    """字符串字面量提取（G097 同构——注释行豁免）。"""
    out: list[str] = []
    for line in text.splitlines():
        t = line.strip()
        if t.startswith("//") or t.startswith("*") or t.startswith("/*"):
            continue
        for m in re.finditer(r'"(?:[^"\\\n]|\\.)*"', line):
            out.append(m.group(0)[1:-1])
        for m in re.finditer(r"'(?:[^'\\\n]|\\.)*'", line):
            out.append(m.group(0)[1:-1])
        for m in re.finditer(r"`(?:[^`\\]|\\.)*`", line):
            tpl = m.group(0)[1:-1]
            for chunk in re.split(r"\$\{[^`}]*\}", tpl):
                out.append(chunk)
    return out


def test_g106_1_display_banned_zero() -> None:
    src = _panels_family()
    lits = _literals(src)
    joined = "\n".join(lits)
    for w in BANNED_PANELS:
        assert w not in joined, f"玩家面禁词回潮：{w}"


def test_g106_2_time_formatter_positive() -> None:
    ui = (WEB / "src" / "ui.ts").read_text(encoding="utf-8")
    assert "day(iso" in ui and "dateTime(iso" in ui, "fmt.day/dateTime 导出缺位"
    src = _panels_family()
    n = len(re.findall(r"fmt\.(day|dateTime)\(", src))
    assert n >= 5, f"时间格式化调用点不足：{n} < 5"


def test_g106_3_adv_claim_fold_present() -> None:
    src = _panels_family()
    assert 'className: "adv-claim"' in src, "高级申报折叠结构缺位"
    assert "高级申报（可选）" in src


def test_g106_4_tab_renamed() -> None:
    # B211 随动：tab 标签随 5+1 导航迁位——index.html 只余 6 页签（页内二级页签名在
    # main.ts PANEL_LABEL）；「策略工作台」正锚随之移至 main.ts + panels.ts 面板头。
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "T1 工作台" not in html
    main = (WEB / "src" / "main.ts").read_text(encoding="utf-8")
    assert "T1 工作台" not in main, "C20-6：main.ts 玩家面标签残留黑话「T1 工作台」"
    assert '"p-backtest": "策略工作台"' in main, "二级页签名应「策略工作台」（C20-6）"
    panels = _panels_family()
    assert 'panelShell("策略工作台"' in panels, "面板头应「策略工作台」（F4 黑话清账）"
