# tests/api/test_g114_nav_refactor_batch.py —— G114 导航重构批棘轮（B211/D218 = 卷09「14 页签 → 5 玩家页 + 1 管理区」
# + C14 六组归并升级 + F3 认知过载收口；用户 question 三拍板：T1/ML 独立玩家页「实验室」/
# 教学关归「我的」二级页签/「玩法与模式」撤 tab 改顶栏帮助浮层）：
#   ① index.html 结构：顶级 6 页签（data-page ×6——赛季总览/交易/排行/我的/实验室/管理区）、
#     零顶级 data-panel 残留、零 tab-group 组标、p-help section 撤、#subtabs 二级条挂点在位；
#   ② main.ts 页面归组层：PAGES 6 页定义在位、panels 覆盖恰 13 路由键全集（双射——
#     p-help 除名）、panels 路由表无 p-help、selectTab 页解析 + paintSubtabs 二级条；
#   ③ 跨模块契约保留：服务端 teaching.py 任务 target ⊆ 13 路由键（服务端零改——契约面）；
#     awards.ts 成就横幅 mt:goto-tab p-console；panels.ts 入季卡 p-trade goto +
#     教学任务卡 q.target 走 mt:goto-tab（⛔ 旧 #tabs button[data-panel] 死选择器）；
#     btn-guide → showHelpOverlay（⛔ selectTab("p-help")——帮助已撤 tab）；
#   ④ 样式与浮层形态：styles.css .subtabs/.help-modal 在位；main.ts helpHTML 浮层
#     （overlay-root 挂载 + 遮罩点击收起）；PANEL_LABEL 名册无 p-help。
# 变异候选：删任一页签/组标回潮 ⇒ ①红；PAGES 漏面板或多面板 ⇒ ②红；任务卡改回死选择器或
#   删 goto 事件 ⇒ ③红；删 .subtabs/.help-modal 样式或浮层挂点 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"


def _panels() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (WEB / "src" / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )

# 13 路由键全集（p-help 撤 tab 除名——B211 终态）
PANEL_KEYS = {
    "p-overview", "p-market", "p-reveal", "p-trade", "p-settle", "p-account", "p-loan",
    "p-auth", "p-teach", "p-backtest", "p-ml", "p-console", "p-health", "p-manual",
}   # B213：+p-overview 总览路由键（additive——D220；13 → 14）
PANEL_KEYS.add("p-leaderboard")   # B225/卷12 G-01：排行门面面板（additive——14 → 15）
PAGE_IDS = ["page-home", "page-trade", "page-rank", "page-me", "page-lab", "page-admin"]


def _main() -> str:
    return (WEB / "src" / "main.ts").read_text(encoding="utf-8")


def test_g114_1_index_six_page_tabs() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for pid in PAGE_IDS:
        assert f'data-page="{pid}"' in html, f"①顶级页签缺 {pid}——5+1 结构断"
    page_btns = len(re.findall(r'<button role="tab" data-page="', html))
    assert page_btns == 6, f"①顶级页签应恰 6（现状 {page_btns}）"
    assert 'data-panel="' not in html, "①index.html 残留顶级 data-panel——旧 14 tab 结构回潮"
    assert "tab-group" not in html, "①tab-group 组标残留——B207 纯视觉归组应随 B211 撤"
    assert 'id="p-help"' not in html, "①p-help section 应撤（帮助改顶栏浮层）"
    assert 'id="subtabs"' in html, "①#subtabs 二级页签条挂点缺"
    sections = len(re.findall(r'role="tabpanel"', html))
    assert sections == 15, f"①面板 section 应恰 15（现状 {sections}）——p-help 撤后 + B213 p-overview + B225 p-leaderboard"


def test_g114_2_pages_grouping_bijective() -> None:
    main = _main()
    block = main[main.index("const PAGES: readonly PageDef[] = ["):main.index("const PAGE_OF_PANEL")]
    covered = set(re.findall(r'"(p-[a-z-]+)"', block))
    assert covered == PANEL_KEYS, f"②PAGES 覆盖面漂移：缺 {PANEL_KEYS - covered} / 多 {covered - PANEL_KEYS}"
    # 页缺省面板（panels[0]）——api 落地页 p-trade（B201/C3 裁决不翻案）
    assert '"page-trade", label: "交易", panels: ["p-trade"]' in main, "②交易页缺省面板应 p-trade——落地页裁决漂移"
    assert '"page-me", label: "我的", panels: ["p-account", "p-loan", "p-auth", "p-teach"]' in main, \
        "②「我的」页面板序漂移（教学关归此——用户拍板）"
    assert '"page-lab", label: "实验室", panels: ["p-backtest", "p-ml"]' in main, \
        "②「实验室」页 = T1+ML（用户拍板：独立玩家页）"
    assert '"page-admin"' in main and '"p-console"' in block, "②管理区页应含游戏主控台"
    assert '["p-help"' not in main, "②p-help 仍占路由位——帮助已撤 tab 改浮层"
    assert "function paintSubtabs(page: PageDef)" in main, "②paintSubtabs 二级条绘制缺"
    # B298/GW-06：定义 ≠ 调用——删调用点会导致二级条「建而永不绘」而全绿。
    assert "paintSubtabs(page);" in main, "②paintSubtabs 调用点缺（二级条建而不绘）"
    assert 'PAGE_OF_PANEL.get(panelId)' in main, "②selectTab 页解析缺——路由键无归组"


def test_g114_3_cross_module_contracts() -> None:
    # 服务端 teaching.py 任务 target ⊆ 13 路由键（服务端零改——路由键即契约）
    teaching = (ROOT / "packages" / "api" / "teaching.py").read_text(encoding="utf-8")
    targets = set(re.findall(r'"target": "(p-[a-z-]+)"', teaching)) - {""}
    assert targets, "③teaching.py 无任务 target——契约面读取失败"
    assert targets <= PANEL_KEYS, f"③服务端 target 越界：{targets - PANEL_KEYS}——路由键契约断"
    awards = (WEB / "src" / "awards.ts").read_text(encoding="utf-8")
    assert '"p-console"' in awards and "mt:goto-tab" in awards, "③awards.ts 成就横幅 goto 契约断"
    panels = _panels()
    assert 'detail: { panel: "p-trade" }' in panels, "③panels 入季卡 p-trade goto 断"
    assert 'detail: { panel: q.target }' in panels, "③教学任务卡 q.target 应走 mt:goto-tab 事件"
    assert "#tabs button[data-panel" not in panels, "③panels.ts 残留旧 tab 死选择器（data-panel 已撤顶级）"
    main = _main()
    assert 'getElementById("btn-guide")?.addEventListener("click", showHelpOverlay)' in main, \
        "③btn-guide 应开帮助浮层（⛔ 跳 p-help tab）"
    assert 'selectTab("p-help")' not in main, "③p-help 撤 tab 后仍被 selectTab——浮层形态被旁路"


def test_g114_4_subtab_bar_and_help_overlay_styles() -> None:
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    for cls in (".subtabs", ".subtabs button[aria-selected=\"true\"]", ".help-modal"):
        assert cls in css, f"④styles.css 缺 {cls}——二级条/帮助浮层无样式（B200/W1 不可见教训）"
    assert ".tab-group" not in css, "④.tab-group 组标样式应随 B211 撤"
    main = _main()
    assert "function showHelpOverlay(): void" in main, "④帮助浮层函数缺"
    assert "modal help-modal" in main, "④浮层应复用 .modal 基类 + help-modal 宽体"
    assert 'getElementById("overlay-root")?.append(overlay)' in main, "④浮层挂载点漂移（overlay-root）"
    assert '"p-help"' not in re.search(
        r"const PANEL_LABEL: Record<string, string> = \{.*?\}", _main(), re.S).group(0), \
        "④PANEL_LABEL 名册仍含 p-help——撤 tab 后死条目"
