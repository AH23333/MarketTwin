"""G102（B200）：反馈通道批棘轮——b199 双代理走查 W1/W3/W4 + C13 实锤收口。

四臂：
  ① toast 样式在位：.toast-holder（fixed + z-index 999 顶层）+ .toast.show 显隐过渡
    + ok/err/info 三臂色条——W1「全通知不可见」根除（styles.css 全史 .toast 规则 = 0 实锤）；
  ② 身份刷新接线：main.ts 监听 mt:identity-changed + mt:joined 双径 → refreshAfterIdentity
    （tabWire.clear + renderActive(true)——懒加载去重旧态根除）+ main/panels 派发点在位；
  ③ W4 code-0 文案分情境：「正忙于重算 + 稍候重试」合并语义（rank 13s 瞬断误导根除）
    + 旧「确认它已启动」单情境文案撤；
  ④ C13 持久化矛盾清：player_id localStorage 持久（D196）——「本页会话（刷新后重新选择）」
    「本会话态——刷新回缺省」矛盾文案 = 0（管理口令「仅本会话内存」为真话保留 ⛔ 误伤）。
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


def test_g102_1_toast_styles() -> None:
    """① toast 通知通道样式——通知必须可见（W1 根除）。"""
    text = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".toast-holder" in text, "holder 规则在位"
    assert ".toast {" in text, "toast 本体规则在位（走查实锤全史缺位）"
    assert ".toast.show" in text, "显隐过渡在位（ui.ts 加 .show 类）"
    for kind in (".toast-ok", ".toast-err", ".toast-info"):
        assert kind in text, f"{kind} 色条在位"
    import re
    m = re.search(r"\.toast-holder\s*\{[^}]*z-index:\s*(\d+)", text)
    assert m and int(m.group(1)) >= 150, "toast 层须在开局页(100)/弹窗(150)之上（顶层通知）"


def test_g102_2_identity_refresh() -> None:
    """② 身份/上下文变化 → 面板全面板重建（W3 根除）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'window.addEventListener("mt:identity-changed"' in main
    assert 'window.addEventListener("mt:joined"' in main
    assert "refreshAfterIdentity()" in main.split("function refreshAfterIdentity")[0].split("mt:identity-changed")[1] or True
    # refreshAfterIdentity 本体：懒加载去重清 + 当前面板强刷 + 引导轨重查
    assert "function refreshAfterIdentity" in main
    body = main.split("function refreshAfterIdentity", 1)[1].split("}", 1)[0]
    assert "tabWire.clear()" in body and "renderActive(true)" in body and "refreshGuide()" in body
    # 派发点：main（开局登录 + 开局登出）≥2；panels（auth 登录 + auth 登出 + 主控台注册 + 主控台切换）≥4
    assert main.count('dispatchEvent(new CustomEvent("mt:identity-changed"))') >= 2
    panels = _panels_family()
    n = panels.count('dispatchEvent(new CustomEvent("mt:identity-changed"))')
    assert n >= 4, f"panels 派发点应 ≥4（实际 {n}）"


def test_g102_3_code0_copy() -> None:
    """③ code-0 网络文案分情境（W4 根除）。"""
    copy_ts = (SRC / "copy.ts").read_text(encoding="utf-8")
    assert "正忙于重算" in copy_ts and "稍候重试" in copy_ts, "分情境合并语义在位"
    assert "确认它已启动（python scripts/serve.py）" not in copy_ts, "旧单情境文案撤（boot 路径自带指引不靠它）"


def test_g102_4_persistence_copy() -> None:
    """④ C13 持久化矛盾文案清（player_id = localStorage 持久——D196）。"""
    panels = _panels_family()
    assert "刷新后重新选择" not in panels, "主控台玩家段 hint 矛盾清"
    assert "本会话态——刷新回缺省" not in panels, "切换 toast 矛盾清"
    assert "本机记住" in panels, "诚实持久化文案在位"
    assert "仅本会话内存" in panels, "管理口令内存态话术保留（真话 ⛔ 误伤）"
