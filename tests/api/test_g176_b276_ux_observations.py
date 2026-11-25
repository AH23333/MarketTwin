# tests/api/test_g176_b276_ux_observations.py —— G176
# B276/D280（玩家旅程 UX 走查——低危观察项收口）：B275 走查登记三项观察
# ① help 入口可发现性（主刀）：开局页 .entry 全屏遮罩（z-index 150）盖住顶栏
#   「帮助」钮——用户第一屏无任何玩法说明入口（首访只能盲点「游客直接玩」）；
#   且 .overlay（help 浮层）层级 100 < 150——即使开局页加链接浮层也被盖住。
#   修法：开局页补「玩法说明」链接（复用 showHelpOverlay——helpHTML 单源零改）
#   + .overlay 层级抬至 200 > 150（浮层恒在常驻层之上——toast 90/spotlight 95
#   /entry 150 原序保留）；⛔ 关开局页（看完关闭仍在原地）。
# ② 移动端 tab 紧凑度：6 页签 + 二级页签在 390px 溢出横滚（B207 渐隐提示在场）
#   ——≤760px 紧凑字号/内距/图标让更多页签首屏可见（横滚语义保留 ⛔ 撤）。
# ③ 视觉间距细审：B275 走查截图 recognize 全轴（entry 桌面/移动、mobile trade/
#   rank、help overlay）无高危视觉缺陷——记录在案不改（E123/probes 落档）。
# 判据四臂：① FE 锚（开局页 help 链接 + showHelpOverlay 复用接线）② styles
#   层级锚（overlay z-index 200 > entry 150 程序化对拍 + .entry-help 在场）
#   ③ 移动端紧凑锚（≤760px 块 tabs/subtabs 紧凑规则）④ js 产物 local 臂
#   （缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA main.ts 撤 helpLink
#   append ⇒ ①红；MB styles 撤 .overlay 抬层（回 100）⇒ ②红；MC styles 撤
#   ≤760px tabs 紧凑块 ⇒ ③红；MD styles 撤 .entry-help ⇒ ①/②红。
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
WEB = ROOT / "apps" / "web"


def _zindex(css: str, selector: str) -> int:
    """选择器块内 z-index 数值抽取（层级对拍用——⛔ 纯字符串在场断言）。"""
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, f"{selector} 块缺场"
    z = re.search(r"z-index:\s*(\d+)", m.group(1))
    assert z, f"{selector} 块无 z-index"
    return int(z.group(1))


def test_g176_1_entry_help_fe_anchors() -> None:
    """① FE 锚：开局页「玩法说明」链接 + showHelpOverlay 复用接线。"""
    mt = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'const helpLink = el("button", { className: "entry-help"' in mt, \
        "开局页 help 链接创建（B276/走查观察项①）"
    assert "helpLink.addEventListener(\"click\", showHelpOverlay);" in mt, \
        "help 链接接线 showHelpOverlay（helpHTML 单源复用 ⛔ 第二套帮助内容）"
    assert "box.append(helpLink);" in mt, "help 链接挂载（⛔ 关开局页——看完关闭仍在原地）"
    assert "这游戏怎么玩？——玩法与模式说明" in mt, "链接文案（玩家话术）"
    # showHelpOverlay 单源锚（顶栏钮同款——两入口一实现）
    assert "function showHelpOverlay(): void {" in mt
    assert 'document.getElementById("btn-guide")?.addEventListener("click", showHelpOverlay);' in mt, \
        "顶栏帮助钮原接线保留"
    # helpHTML 复用锚（B211 撤 tab 后常驻形态——零改）
    assert "modal.innerHTML = helpHTML();" in mt


def test_g176_2_overlay_layer_anchors() -> None:
    """② styles 层级锚：overlay 200 > entry 150（程序化对拍）+ .entry-help 在场。"""
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    z_overlay = _zindex(css, ".overlay")
    z_entry = _zindex(css, ".entry")
    assert z_overlay > z_entry, \
        f"help 浮层层级须在开局页之上（实得 overlay={z_overlay} entry={z_entry}）"
    assert z_entry == 150, "开局页遮罩层级 150（B189 原值零改）"
    assert ".entry-help {" in css, ".entry-help 样式块在场"
    assert "text-decoration: underline dotted;" in css, \
        "次路径弱化样式（⛔ 抢主按钮视觉）"
    assert ".help-modal {" in css, "help 浮层宽体样式保留（B211）"


def test_g176_3_mobile_compact_anchors() -> None:
    """③ 移动端紧凑锚：≤760px 块 tabs/subtabs 紧凑规则（横滚语义保留）。"""
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    # 紧凑规则落在 ≤760px 块内（跨块并集断言——规则与断言块序解耦）
    joined = "\n".join(re.findall(
        r"@media \(max-width: 760px\) \{(.*?)\n\}", css, flags=re.S))
    assert ".tabs button { font-size: 12.5px;" in joined, "页签紧凑字号（14px → 12.5px）"
    assert ".tabs button { font-size: 12.5px; padding: 10px 10px 8px; gap: 5px; }" in joined, \
        "页签紧凑内距/间距"
    assert ".tab-ico { width: 15px; height: 15px; }" in joined, "页签图标收紧（18px → 15px）"
    assert ".subtabs button { font-size: 11.5px; padding: 4px 9px; }" in joined, \
        "二级页签紧凑"
    assert ".entry { padding: 18px; }" in joined, "小屏开局页留白收紧（28px → 18px）"
    # 横滚语义保留 ⛔ 撤（B207/W8 溢出提示 + tabs overflow-x 在场）
    assert "overflow-x: auto;" in css, "tabs 横滚语义保留（紧凑只增可见数）"
    assert ".tabs-wrap::after {" in css, "B207/W8 右缘渐隐提示保留"


def test_g176_4_js_product_local() -> None:
    """④ js 产物 local 臂（缺场 skip ⛔ 假红——tsc emit 产物锚）。"""
    js = WEB / "main.js"
    if not js.exists():
        pytest.skip("main.js 缺场（tsc emit 未跑）——local 臂跳过")
    c = js.read_text(encoding="utf-8")
    assert "entry-help" in c, "js：开局页 help 链接"
    assert "这游戏怎么玩？——玩法与模式说明" in c, "js：链接文案"
    assert "showHelpOverlay" in c, "js：help 浮层复用"
