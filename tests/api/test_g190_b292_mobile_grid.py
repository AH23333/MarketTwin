# tests/api/test_g190_b292_mobile_grid.py —— G190 移动端 grid 溢出棘轮（B292/ENG）
# 背景（390×844 真实走查实锤）：交易台 document.scrollWidth **627 vs 390**——持仓表
# min-content（8 列 ≈607px）经 grid 子项 `min-width:auto` 把 `.grid-32` 的 1fr 列
# 撑到 608px，整页横向滚动、下单表单被截。判据：
#   ① `.grid-2 > *, .grid-32 > * { min-width: 0; }` 在位（列可收缩）。
#   ② `.tbl-wrap` 横滚保留（overflow:auto——宽表在容器内滚，⛔ 撑破页面）。
#   ③ ≤1100px 单列折叠规则保留（B207/D214 语义不破）。
#   ④ 修后行为证据：390 移动端 document.scrollWidth == 390（probes/b292-mobile）。
# 变异候选：删 min-width:0 ⇒ ①③红（页面再次 627）；把 .tbl-wrap overflow 改 visible
#   ⇒ ②红。
from pathlib import Path

_CSS = (Path(__file__).resolve().parents[2] / "apps" / "web"
        / "styles.css").read_text(encoding="utf-8")


def test_g190_1_grid_item_min_width_zero():
    """① grid 子项 min-width:0 在位。"""
    assert ".grid-2 > *, .grid-32 > * { min-width: 0; }" in _CSS


def test_g190_2_tbl_wrap_scrolls():
    """② 宽表在 .tbl-wrap 内部横滚（⛔ 撑破页面）。"""
    seg = _CSS.split(".tbl-wrap {", 1)[1].split("}", 1)[0]
    assert "overflow: auto" in seg


def test_g190_3_mobile_collapse_kept():
    """③ ≤1100px 单列折叠规则保留。"""
    assert "@media (max-width: 1100px) { .grid-2, .grid-32 { grid-template-columns: 1fr; } }" in _CSS


def test_g190_4_evidence_report():
    """④ 移动端走查证据档（390×844 scrollWidth 390 + pageerrors=0）。"""
    import json
    rep = (Path(__file__).resolve().parents[2] / "probes" / "b292-mobile"
           / "report.json")
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["viewport"] == "390x844"
    after = data["after"]
    assert after["trade"]["scroll_width"] == 390
    assert after["home"]["scroll_width"] == 390
    assert after["rank"]["scroll_width"] == 390
    assert data["pageerrors"] == []
