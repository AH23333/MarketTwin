"""G104（B202）：顶栏 HUD 棘轮——双代理走查 C16/C5 收口（资金锚常驻——切到任意页不失锚）。

三臂：
  ① 挂点与样式：index.html #hud-chip（hidden 起手）+ styles.css .hud-chip（[hidden] 显式
    防压——B194 同款坑防）；
  ② refreshHud 本体：account() 现读 + dataHealth LIVE max_ts + 慢回包竞态防（hudSeq——
    guideSeq 同族）+ 不可得 ⇒ 徽章隐藏（⛔ 半真半假）+ fmt.money 格式；
  ③ 更新四面接线：boot / ⟳ 刷新 / refreshAfterIdentity（D207 单点）/ mt:first-fill——
    ⛔ 只挂一处（操作后面板局部刷新不触发 HUD 的死角面）。
"""

from __future__ import annotations
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"


def test_g104_1_mount() -> None:
    """① 挂点 + 样式。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="hud-chip"' in html and "hidden" in html, "HUD 挂点在位（hidden 起手）"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".hud-chip {" in css
    assert ".hud-chip[hidden] { display: none; }" in css, "[hidden] 显式（压 UA 坑防）"


def test_g104_2_refresh_hud() -> None:
    """② refreshHud 本体（数据面 + 竞态防 + 诚实降级）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "async function refreshHud" in main
    body = main.split("async function refreshHud", 1)[1].split("\n}", 1)[0]
    assert "await api.account()" in body, "账户现读"
    assert 's.board === "LIVE"' in body, "行情日 = dataHealth LIVE max_ts"
    assert "hudSeq" in body, "慢回包竞态防（guideSeq 同族）"
    assert "chip.hidden = true" in body, "不可得 ⇒ 隐藏（⛔ 半真半假）"
    assert "fmt.money" in body, "货币格式单源"


def test_g104_3_call_sites() -> None:
    """③ 更新四面接线。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    n = main.count("void refreshHud()")
    assert n >= 4, f"HUD 更新点应 ≥4（boot/⟳/身份/首单——实际 {n}）"
    assert main.count("void refreshHud();     // B202/C16") + main.count("void refreshHud();           // B202/C16") >= 3, \
        "调用点带批注（⟳/boot/首单三处）"
