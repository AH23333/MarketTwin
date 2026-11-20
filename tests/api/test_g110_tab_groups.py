# tests/api/test_g110_tab_groups.py —— G110 tab 导航结构与行为棘轮（B207/D214 建档；
# B211/D218 随动重写：B207「六组归并（纯视觉 .tab-group 组标）」被 5+1 页面归组层整体取代
# ——组标臂由 G114 接棒（6 页签/路由键双射/跨模块契约），本件保「玩家可见标签序 + section
# 对应 + 工程行为」三面；W8 溢出提示臂原样）：
#   ① 6 页签玩家可见标签序（赛季总览→交易→排行→我的→实验室→管理区——卷09 §1 IA）；
#   ② section ↔ 路由键一一对应：main section 恰 13 个、与 main.ts PAGES 归组面板全集一致
#     （p-help 撤 tab 除名——渲染函数零改前提：13 路由键全保留）；
#   ③ W8 溢出提示接线：styles.css .tabs-wrap::after 右缘渐隐 + .at-end 淡出双规则在位；
#     main.ts wireTabsOverflow（scroll 监听 + at-end 切换 + tabs-wrap 锚）在位；
#   ④ 导航交互保全：键盘导航（ArrowLeft/ArrowRight）+ button[data-page] 点击监听 +
#     横向滚动/滚动条可见（重排 ⛔ 顺手拆既有导航工程行为）。
# 变异候选：改标签序/删页签 ⇒ ①红；删 section/多面板漂移 ⇒ ②红；删渐隐规则/删 scroll
#   监听 ⇒ ③红；删键盘导航/点击监听/滚动条 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"

PAGE_LABELS = ["赛季总览", "交易", "排行", "我的", "实验室", "管理区"]


def test_g110_1_page_tab_labels_in_order() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    nav = re.search(r'<nav class="tabs" id="tabs" role="tablist">(.*?)</nav>', html, re.S)
    assert nav, "顶级导航 nav 结构缺位"
    labels = re.findall(r'<span class="tab-ico">[^<]*</span>([^<]+)</button>', nav.group(1))
    assert [x.strip() for x in labels] == PAGE_LABELS, f"6 页签标签序漂移：{labels}"


def test_g110_2_sections_match_grouped_panels() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    sections = re.findall(r'<section id="(p-[^"]+)"', html)
    assert len(sections) == 15, f"main section 应恰 15 个（p-help 撤后 + B213 p-overview + B225 p-leaderboard），现 {len(sections)}"
    main = (WEB / "src" / "main.ts").read_text(encoding="utf-8")
    block = main[main.index("const PAGES: readonly PageDef[] = ["):main.index("const PAGE_OF_PANEL")]
    panels = re.findall(r'"(p-[a-z-]+)"', block)
    assert len(panels) == 15, f"PAGES 归组面板应恰 15 个（B213 +p-overview / B225 +p-leaderboard），现 {len(panels)}"
    assert set(panels) == set(sections), "section 与 PAGES 归组面板不一一对应（渲染宿主漂移）"
    assert "p-help" not in set(panels) | set(sections), "p-help 应撤 tab（帮助浮层形态）"


def test_g110_3_overflow_hint_wired() -> None:
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".tabs-wrap::after" in css, "W8 右缘渐隐规则缺位"
    assert "linear-gradient(90deg, transparent, var(--bg-1))" in css, "渐隐方向/底色锚漂移"
    assert ".tabs-wrap.at-end::after" in css, "at-end 淡出规则缺位"
    src = (WEB / "src" / "main.ts").read_text(encoding="utf-8")
    assert "function wireTabsOverflow" in src, "wireTabsOverflow 缺位"
    assert 'getElementById("tabs-wrap")' in src, "溢出提示 tabs-wrap 锚缺位"
    assert 'addEventListener("scroll"' in src, "scroll 监听缺位（at-end 恒假——渐隐永不消失）"
    assert "at-end" in src, "at-end 切换逻辑缺位"


def test_g110_4_navigation_behaviors_kept() -> None:
    src = (WEB / "src" / "main.ts").read_text(encoding="utf-8")
    assert "ArrowRight" in src and "ArrowLeft" in src, "键盘导航被拆"
    assert 'button[data-page]' in src, "页签点击监听选择器缺位（B211：data-page 取代 data-panel）"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "overflow-x: auto" in css, "横向滚动被拆（W8 提示前提）"
    assert "scrollbar-width: thin" in css, "B187 滚动条可见规则被拆"
