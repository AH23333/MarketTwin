"""G124（B222/D228）：W14 运维面深化——数据健康页玩家影响解释。
判据（zcode-found W14「数据健康 tab 是运维仪表盘且『滞后』徽章无影响解释」
——B211 管理 区归组部分缓解后余项）：
  ① 三灯影响图例：每灯一句玩家影响（新鲜/滞后/过期——滞后 = 快照停在较早日期
    非故障）+ 与你何干公平句（同季同库——灯色只影响行情新旧 ⛔ 公平）；
  ② 运维列头 title 悬停：十列列名零变化，只加人话悬停（max ts → 行情页/交易页
    看到的行情就停在这里——运维仪表盘→玩家可读）；
  ③ 零破坏复验：十列标签/healthLight 灯标/panelShell 标题副题/天数规则 hint
    （B167 语义）+ G121 拆分口径（renderHealth 导出面）不变。"""

from __future__ import annotations
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def _health_body() -> str:
    pa = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    return pa.split("export async function renderHealth", 1)[1].split("\n}", 1)[0]


def test_g124_1_legend_impact() -> None:
    """① 三灯影响图例 + 与你何干公平句（滞后徽章影响解释——W14 主诉）。"""
    body = _health_body()
    assert "灯色对你的影响：" in body, "影响图例题头在位"
    for label, impact in [
        ("新鲜", "行情接近真实世界此刻"),
        ("滞后", "行情快照停在较早的日期"),
        ("过期", "该源长期未更新"),
    ]:
        i_label = body.find(f'"{label}"', body.find("impactRows"))
        assert i_label != -1, f"图例灯标 {label} 在位"
        assert impact in body, f"{label} 影响句缺：{impact}"
    assert "非故障" in body, "滞后定性：免费数据源常态非故障"
    assert "同一赛季所有玩家吃同一份数据库" in body, "同季同库前提"
    assert "不影响公平" in body, "公平句（核心影响解释）"
    assert "以库内数据为准" in body, "下单/持仓/结算口径锚定"
    # 图例灯样式与 healthLight 同源类名（同灯系统 ⛔ 第二套灯）
    for cls in ("light light-green", "light light-yellow", "light light-red"):
        assert cls in body, f"图例灯样式 {cls}（healthLight 同款）"


def test_g124_2_header_titles() -> None:
    """② 运维列头 title 悬停（十列人话——max ts 影响句）。"""
    body = _health_body()
    assert "headCells" in body, "列头表在位"
    assert 'attrs: { title }' in body, "title 悬停接线（el attrs）"
    for col in ("状态", "源", "盘", "条数", "标的数", "min ts", "max ts",
                "FRESH", "DELAYED", "STALE"):
        assert f'["{col}", ' in body, f"列 {col} 悬停缺"
    assert "库内最新数据时间戳——行情页/交易页看到的行情就停在这里" in body, \
        "max ts 影响句（玩家可读核心）"


def test_g124_3_zero_break_regression() -> None:
    """③ 零破坏复验（十列标签/灯标/标题副题/天数规则/G121 导出面）。"""
    pa = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    body = _health_body()
    # 十列标签零变化（列结构 ⛔ 动）
    for col in ('"状态"', '"源"', '"盘"', '"条数"', '"标的数"',
                '"min ts"', '"max ts"', '"FRESH"', '"DELAYED"', '"STALE"'):
        assert f"[{col}," in body or f"el(\"th\", {{ text: x }})" not in body
    assert len([1 for c in ("状态", "源", "盘", "条数", "标的数", "min ts",
                            "max ts", "FRESH", "DELAYED", "STALE")
                if f'["{c}", ' in body]) == 10, "十列恰齐"
    # healthLight 灯标零变化（B167 语义）
    for line in ('return { cls: "light light-green", label: "新鲜" }',
                 'return { cls: "light light-yellow", label: "滞后" }',
                 'return { cls: "light light-red", label: "过期" }',
                 'return { cls: "light light-grey", label: "未知" }'):
        assert line in pa, f"healthLight 灯标零破坏：{line}"
    # panelShell 标题副题 + 天数规则 hint（B167 透明度语义零破坏）
    assert 'panelShell("数据健康", "免费数据源必然过期/挂掉：透明展示比藏起来更诚实")' in body
    assert "状态灯 = 该源最新数据距读数时刻的日历日数" in body
    # G121 拆分口径（导出面不变）
    assert "export async function renderHealth" in pa
