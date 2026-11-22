"""G123（B221）：C5 余量刻度收官——HUD 赛季余量徽章（顶栏常驻游戏时钟第二块）。
判据（zcode-found C5「游戏时钟不可见」候选余项——B202 已落「行情至」第一块）：
  ① seasonQuarterEnd 纯派生：SYYYYQN 季度末映射（Q1→3-31/Q2→6-30/Q3→9-30/Q4→12-31）
    + SEASON_RE_FRONTEND 校验单源（panels-core——⛔ 第二套正则）+ 非法 ⇒ null（⛔ 假刻度）；
  ② refreshHud 余量段：季末 − 行情至（世界今天）+ UTC 锚（日期纯串面 ⛔ 时区——B183 同款）
    + 日毫秒换算 + 过季「季末已过」如实分支 + 展示派生标注（⛔ 语义计算口径）；
  ③ 降级链：双前提闸 liveMax && qEnd（行情日缺 ⇒ 刻度缺——与「行情至」同降级 ⛔ 半真半假）
    + 余量段在「行情至」段之后（同依赖序）+ G104 既有断言零破坏（HUD 四面/隐藏/竞态防）。"""

from __future__ import annotations
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def _hud_body() -> str:
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    return main.split("async function refreshHud", 1)[1].split("\n}", 1)[0]


def test_g123_1_quarter_end_fn() -> None:
    """① seasonQuarterEnd 纯派生（季号校验单源 + 四季映射 + 非法 null）。
    B253/T-07 随动：函数自 main.ts 迁居 panels-core.ts（放榜横幅「季末」标签
    同源消费——单实现多导入 ⛔ 第二套派生）；main.ts 经 panels-core 导入。"""
    core = (SRC / "panels-core.ts").read_text(encoding="utf-8")
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "function seasonQuarterEnd" in core, "余量派生函数在位（panels-core——B253 迁居）"
    assert "seasonQuarterEnd" in main and 'from "./panels-core.js"' in main, \
        "main 经 panels-core 同源导入（季号校验单源 ⛔ 第二套正则）"
    body = core.split("function seasonQuarterEnd", 1)[1].split("\n}", 1)[0]
    assert "SEASON_RE_FRONTEND.test(sid)" in body, "校验接线"
    for md in ("03-31", "06-30", "09-30", "12-31"):
        assert md in body, f"季度末映射缺 {md}"
    assert "return null" in body, "非法季号 ⇒ null（⛔ 假刻度）"


def test_g123_2_hud_remaining_seg() -> None:
    """② 余量段本体（UTC 锚 + 日毫秒 + 过季分支 + 展示派生标注）。"""
    body = _hud_body()
    assert 'seg("赛季余 "' in body, "余量段标签在位"
    assert "seasonQuarterEnd(SEASON)" in body, "季末派生接线（缺省季单源）"
    assert "T00:00:00Z" in body, "UTC 锚（日期纯串面 ⛔ 时区——B183 同款）"
    assert "86400000" in body, "日毫秒换算"
    assert "季末已过" in body, "过季如实分支（⛔ 负数天）"
    assert "展示派生" in body, "口径标注（⛔ 语义计算）"


def test_g123_3_degradation_and_g104_regression() -> None:
    """③ 降级链（双前提闸 + 段序）+ G104 既有断言零破坏。"""
    body = _hud_body()
    assert "liveMax && qEnd" in body, "双前提闸（世界今天 + 季末皆得才显）"
    i_live = body.find('seg("行情至 "')
    i_rem = body.find('seg("赛季余 "')
    assert i_live != -1 and i_rem != -1 and i_live < i_rem, \
        "余量段在「行情至」后（同依赖序——行情日缺两段同缺）"
    # G104 既有断言复验（HUD 本体零破坏）
    assert "await api.account()" in body
    assert 's.board === "LIVE"' in body
    assert "hudSeq" in body
    assert "chip.hidden = true" in body
    assert "fmt.money" in body
