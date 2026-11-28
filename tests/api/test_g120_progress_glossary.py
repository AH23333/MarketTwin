"""G120（B217/D224）：进度可见 + 术语速查棘轮——C8 演进 + C9 候选池（候选池批序批四）。

三臂（零服务端改动——quest/snapshot 现读面既有）：
  ① 总览进度行：英雄区注册态「本季进度：任务 X/N 完成 · 成就 X 枚」——任务完成数 =
    tutorialQuest passed 现读（完成 = 事实的函数 ⛔ 本地打卡口径保持）；
  ② 术语速查：helpHTML「术语速查」details 在位 + 八条高频术语（信号日/盲盘/等权指数/
    维持担保比例/盲池分位/试验计数 N/揭示日程/管理口令）人话稿——知识角人话风格延伸；
  ③ 治理记号出玩家面：新增术语稿 ⛔ 字符 = 0（G097 同族自查锚——LF-文案纪律）。
"""

from __future__ import annotations
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"


def _panels_family() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (SRC / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def test_g120_1_overview_progress() -> None:
    """① 总览进度行——任务完成数服务端现读（B284/游戏性：文案随进度条批演进
    ——「本季任务 X/N · 成就 X 枚」+ .bar 可视化；passed 现读口径不变）。"""
    panels = _panels_family()
    assert "本季任务 ${passedN}/${questN} · 成就 ${prof.achievements.length} 枚" in panels, \
        "进度行在位（任务 X/N + 成就——B284 进度条批新锚）"
    seg = panels.split("const passedN = quest ?", 1)[1].split(";", 1)[0]
    assert "q.passed" in seg, "完成数 = quest passed 现读（事实函数口径保持）"


def test_g120_2_glossary() -> None:
    """② 术语速查 details——八条高频术语人话稿。"""
    panels = _panels_family()
    assert "术语速查（路人友好——看不懂的词都在这）" in panels
    for term in ("信号日 / 次日成交", "盲盘 BLIND", "等权指数 / 对照日",
                 "维持担保比例 / 强平线", "盲池分位", "试验计数 N / Deflated Sharpe / PBO",
                 "揭示日程", "管理口令"):
        assert f"<b>{term}</b>" in panels, f"术语缺：{term}"
    assert "在「管理区 · 游戏主控台」输入" in panels, "口令位指路随 B214 正字表"


def test_g120_3_no_governance_marks() -> None:
    """③ 治理记号出玩家面（新增术语稿自查锚——G097 同族）。"""
    panels = _panels_family()
    seg = panels.split("术语速查（路人友好", 1)[1].split("</details>", 1)[0]
    assert "⛔" not in seg, "术语稿 ⛔ 治理记号 = 0（玩家面纪律）"
    assert "提前偷看不可能" in panels, "确定性调度人话在位"
