# tests/api/test_g110_tab_groups.py —— G110 tab 六组归并棘轮（B207/D214 = C14 + W8 收口）
# 判据（design_review_b199 C14 P1 + W8；04 队列区 B207 行方案）：
#   ① 六组结构与成员映射：index.html nav 内恰好六个 .tab-group 组标（玩/盘面/赛季/研究/学习/
#     系统——C14 方案），且各组内 data-panel 键与映射严格一致（玩=trade,loan /
#     盘面=market,reveal / 赛季=settle,account / 研究=backtest,ml,manual / 学习=teach,help /
#     系统=auth,health,console——组标前出现 tab 即红：首组缺标防线）；
#   ② 路由键保全：nav 内 data-panel 键恰 14 个零重键（重排零丢键）+ panel section 恰 14 个
#     在位（index.html 重排 ⛔ 动 section——渲染函数零改前提）；
#   ③ W8 溢出提示接线：styles.css .tabs-wrap::after 右缘渐隐 + .at-end 淡出双规则在位；
#     main.ts wireTabsOverflow（scroll 监听 + at-end 切换 + tabs-wrap 锚）在位；
#   ④ 导航交互保全：main.ts 键盘导航（ArrowLeft/ArrowRight）与 button[data-panel] 点击监听
#     仍在（重排 ⛔ 顺手拆既有导航——B187 滚动条可见不在本臂但在位不破）。
# 变异候选：删任一组标 ⇒ ①红；tab 挪错组 ⇒ ①红；删键/重键 ⇒ ②红；删 section ⇒ ②红；
#   删渐隐规则/删 scroll 监听 ⇒ ③红；删键盘导航/点击监听 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"

EXPECTED_GROUPS: dict[str, list[str]] = {
    "玩": ["p-trade", "p-loan"],
    "盘面": ["p-market", "p-reveal"],
    "赛季": ["p-settle", "p-account"],
    "研究": ["p-backtest", "p-ml", "p-manual"],
    "学习": ["p-teach", "p-help"],
    "系统": ["p-auth", "p-health", "p-console"],
}


def _nav_html(html: str) -> str:
    m = re.search(r'<nav class="tabs" id="tabs" role="tablist">(.*?)</nav>', html, re.S)
    assert m, "nav 结构缺位（B207 归组壳被拆）"
    return m.group(1)


def _parse_groups(nav: str) -> dict[str, list[str]]:
    tokens = re.findall(r'class="tab-group"[^>]*>([^<]+)</span>|data-panel="([^"]+)"', nav)
    groups: dict[str, list[str]] = {}
    cur: str | None = None
    for label, panel in tokens:
        if label:
            cur = label.strip()
            groups.setdefault(cur, [])
        else:
            assert cur is not None, "组标前出现 tab——首组缺标"
            groups[cur].append(panel)
    return groups


def test_g110_1_group_structure_and_members() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    groups = _parse_groups(_nav_html(html))
    assert groups == EXPECTED_GROUPS, f"六组结构/成员映射漂移：{groups}"


def test_g110_2_route_keys_and_sections_intact() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    nav = _nav_html(html)
    keys = re.findall(r'data-panel="([^"]+)"', nav)
    assert len(keys) == 14, f"nav 路由键应恰 14 个，现 {len(keys)}"
    assert len(set(keys)) == 14, "nav 路由键出现重复"
    sections = re.findall(r'<section id="(p-[^"]+)"', html)
    assert len(sections) == 14, f"panel section 应恰 14 个，现 {len(sections)}"
    assert set(sections) == set(keys), "section 与 nav 路由键不一一对应"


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
    assert 'button[data-panel]' in src, "tab 点击监听选择器被拆"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "overflow-x: auto" in css, "横向滚动被拆（W8 提示前提）"
    assert "scrollbar-width: thin" in css, "B187 滚动条可见规则被拆"
