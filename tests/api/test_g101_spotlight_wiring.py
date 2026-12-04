"""G101（B199/D206）：新手引导 spotlight 接线棘轮——B198 移交首要工作项
（用户实测反馈：引导轨只说「做什么」没把「哪里」亮出来——玩家不知道点哪里）。

四臂：
  ① spotlight 模块本体：src/spotlight.ts 存在且导出 show/clear/active 三件；
    evenodd 挖孔 + 孔内点击穿透（path pointer-events: auto + svg none）在位；
  ② main.ts 接线：import spotlight.js + syncSpotlight 在游客步①/步②与任务链三径
    调用 + 收轨/毕业/数据不可得三撤径 clear + 「我知道了」按步骤记忆（spotDismissedKeys）；
  ③ 样式层：#spotlight-root 层级 95（guide-rail 90 与开局页 100 之间）+ [hidden] 显式
    （display:flex 压 UA hidden 坑防——B194 同款）+ 脉冲动画 + reduced-motion 停；
  ④ 指位锚点 id 在位：trade-sym / trade-qty / loan-amt / auth-reg-u / console-join
    （PANEL_KEY_CTRL 引用的控件必须有稳定 id——锚点漂移即 spotlight 指空）。
"""

from __future__ import annotations
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"


def _panels_family() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（barrel 不入拼——防 re-export 行首现夹逼漂移）。"""
    return "\n".join(
        (SRC / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def test_g101_1_spotlight_module() -> None:
    """① spotlight.ts 本体在位——导出面 + evenodd 挖孔 + 点击穿透语义。"""
    text = (SRC / "spotlight.ts").read_text(encoding="utf-8")
    for fn in ("export function spotlightShow", "export function spotlightClear",
               "export function spotlightActive"):
        assert fn in text, f"缺导出 {fn}"
    assert 'setAttribute("fill-rule", "evenodd")' in text, "挖孔必须 evenodd（孔内不填充 = 点击穿透）"
    assert "scrollIntoView" in text, "目标须滚入视口"
    assert "Escape" in text, "ESC 收起"
    # 孔内穿透：svg 容器 none、path auto（filled 区域拦截、孔放行）——CSS 由 ③ 断言


def test_g101_2_main_wiring() -> None:
    """② main.ts 三亮径 + 三撤径 + 步骤记忆。"""
    text = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'from "./spotlight.js"' in text, "main.ts 须 import spotlight"
    assert 'import { spotlightShow, spotlightClear }' in text
    assert 'syncSpotlight("guest-first", curTab === "p-overview" ? "p-overview" : "p-trade"' in text,         "游客步①总览在屏亮快捷去交易（B213）⧸在交易页亮下单卡"
    assert "syncSpotlight(\"guest-reg\", \"p-auth\"" in text, "游客步②亮账号"
    assert re.search(r"syncSpotlight\(`quest-\$\{cur\.no\}`, cur\.target, `「\$\{cur\.title\}」的入口`\)", text), \
        "任务链亮 quest target（B227/G-08 指位化——轨载任务文案，spotlight 只指哪里）"
    assert text.count("spotlightClear()") >= 4, "收轨/毕业/数据不可得/入口开着——撤径须齐"
    assert "spotDismissedKeys" in text and "spotDismissedKeys.add(key)" in text, \
        "「我知道了」按步骤记忆（同步骤不重弹）"
    assert "spotDismissedKeys.delete(key)" in text, "步骤切换重置记忆（新步骤重新亮）"
    assert 'onDismiss: () => spotDismissedKeys.add(key)' in text
    assert '"p-trade": ["#trade-form-card"]' in text and '"p-console": ["#console-join"]' in text, \
        "面板关键控件映射在位（卡级目标——⛔ 单控件挡死表单流，b199b 走查 S3 实锤）"


def test_g101_3_styles() -> None:
    """③ 样式层：层级夹缝 + 显式 hidden + 动画。"""
    text = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "#spotlight-root" in text
    m = re.search(r"#spotlight-root\s*\{[^}]*z-index:\s*(\d+)", text)
    assert m and 90 < int(m.group(1)) < 100, "spotlight 层须夹在 guide-rail(90) 与开局页(100) 之间"
    assert "#spotlight-root[hidden] { display: none; }" in text, "[hidden] 须显式（压 UA hidden 坑防）"
    assert "#spotlight-root svg" in text, "svg 容器规则在位"
    assert "pointer-events: auto" in text.split("#spotlight-root path {")[1][:80], "path auto——孔外拦截点击"
    assert "@keyframes spot-pulse" in text, "高亮环脉冲"
    assert re.search(r"@media \(prefers-reduced-motion: reduce\)[^{]*\{[^}]*\.spotlight-ring", text, re.S), \
        "reduced-motion 停脉冲"


def test_g101_4_anchor_ids() -> None:
    """④ 指位锚点 id 在位——PANEL_KEY_CTRL 引用的控件必须有稳定 id。"""
    text = _panels_family()
    for anchor in ("trade-sym", "trade-qty", "loan-amt", "auth-reg-u", "console-join", "auth-join",
                   "trade-form-card", "auth-join-row", "auth-reg-card", "loan-row"):
        assert f'id: "{anchor}"' in text, f"缺锚点 id: {anchor}"
    assert '["⚡ 去交易", "p-trade", "ov-go-trade"]' in text,         "总览快捷去交易锚（元组形——B213 快捷入口批量构建）"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    # B298/GW-08：只提取 PANEL_KEY_CTRL 配置块内的选择器——旧法扫 main.ts 全部
    # "#..." 字面量，querySelector("#subtabs button") 等无关选择器会误红。
    cfg = main.split("const PANEL_KEY_CTRL", 1)[1].split("\n};", 1)[0]
    refs = set(re.findall(r'"(#[a-z-]+)"', cfg))
    for ref in refs:
        # B213：总览快捷钮锚经元组批量构建（["⚡ 去交易", "p-trade", "ov-go-trade"]）——
        # 接受「显式 id: 形」或「元组形 + attrs 应用点」两种在位形态
        ok = f'id: "{ref[1:]}"' in text or (f'"{ref[1:]}"' in text and "anchor ? { id: anchor }" in text)
        assert ok, f"PANEL_KEY_CTRL 引用 {ref} 但 panels 家族无此锚（两形态皆缺）"
