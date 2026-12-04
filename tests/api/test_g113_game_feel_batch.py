# tests/api/test_g113_game_feel_batch.py —— G113 游戏感增强批棘轮（B210/D217 = C11+C27+C10 收口；
# 判据（design_review_b199 候选池 C11 成就通知 + C27 盲盘揭示开箱 + C10 音效——用户批的
# 设计稿三件）：4 臂序列化 B210 行方案）：
#   ① C11 成就通知链：src/awards.ts 在位（notifyAchievements/checkAchievements/seedAchievements
#     三导出 + mt.ach.seen 键 + 🏆 横幅 + mt:goto-tab p-console 跳档案 + 排队 pump）；
#     panels.ts 挂点 ≥ 4（成交 fills/推进/批量结算/单结算 checkAchievements + 档案现读
#     notifyAchievements）；main.ts boot/登录双播种；⛔ 前端第二套成就名（awards.ts 无硬编码
#     注册表名——名称单源 GET /player a.name，G87 纪律）；
#   ② C27 开箱：panels.ts renderReveal 内（index 夹逼）mt.reveal.seen 键 + 首访静默播种 +
#     🔒 覆盖卡 + sfx("unbox") + 乱序开箱取 max；
#   ③ C10 音效：src/audio.ts 在位（四音 kind + isMuted 先闸于 new AudioContext（🔇 零 ctx 创建）
#     + mt.muted 键 + toggleMuted/isMuted 导出）；index.html topbar btn-mute + main.ts 接线
#     （paintMute）+ panels.ts sfx 挂点 ≥ 4（fill×2/settle×2/unbox×1）；
#   ④ 样式与 toast 通道不破链：styles.css .toast-ach/.unbox-strip/.unbox-card 在位；
#     awards.ts 横幅复用 .toast 基类（toast-ach 进 #toasts 通道）；ui.ts toast 原样。
# 变异候选：删 awards.ts 或任一挂点/播种 ⇒ ①红；开箱键删/搬出 renderReveal ⇒ ②红；
#   删 isMuted 先闸（🔇 仍建 AudioContext）或删 btn-mute ⇒ ③红；删样式/横幅基类 ⇒ ④红。
from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"


def _panels() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (WEB / "src" / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def _main() -> str:
    return (WEB / "src" / "main.ts").read_text(encoding="utf-8")


def test_g113_1_achievement_notify_chain() -> None:
    awards = (WEB / "src" / "awards.ts").read_text(encoding="utf-8")
    for needle in (
        "export function notifyAchievements",
        "export async function checkAchievements",
        "export async function seedAchievements",
        "mt.ach.seen.",
        "🏆 达成成就：",
        '"p-console"',
    ):
        assert needle in awards, f"C11：awards.ts 缺 {needle}——成就通知链断"
    # ⛔ 前端第二套成就名（服务端注册表单源——G87 纪律）
    for name in ("首笔交易", "首次盈利", "赛季完成", "奖牌得主", "传奇段位"):
        assert name not in awards, f"C11：awards.ts 硬编码成就名「{name}」——⛔ 前端第二套（名称单源 GET /player）"
    panels = _panels()
    hooks = len(re.findall(r"void checkAchievements\(\)", panels))
    assert hooks >= 4, f"C11：panels.ts checkAchievements 挂点应 ≥ 4（现状 {hooks}）——事件驱动检测面漂移"
    assert "notifyAchievements(r.achievements)" in panels, "C11：档案现读 diff 挂点缺（含 C6 自动现读路径）"
    main = _main()
    seeds = len(re.findall(r"void seedAchievements\(\)", main))
    assert seeds >= 2, f"C11：main.ts 播种点应 ≥ 2（boot + 登录；现状 {seeds}）——老成就假庆祝面回潮"


def test_g113_2_unbox_in_reveal() -> None:
    panels = _panels()
    # B298/GW-09：先断言切片边界存在——漂移时给明确判据，而非 ValueError/错段误导。
    assert "export async function renderReveal" in panels, "renderReveal 定义缺"
    assert "P6 教学关" in panels, "renderReveal 后界 P6 教学关缺"
    start = panels.index("export async function renderReveal")
    end = panels.index("P6 教学关")
    assert start < end, "renderReveal / P6 顺序漂移——切片不再覆盖揭示面板"
    body = panels[start:end]
    for needle in (
        "mt.reveal.seen.",
        "首访播种",
        "🔒 第",
        'sfx("unbox")',
        "unbox-strip",
    ):
        assert needle in body, f"C27：renderReveal 内缺 {needle}——开箱仪式链断"
    assert "Math.max(i + 1, cur)" in body, "C27：乱序开箱 seen 取 max 缺——回访覆盖卡永久丢失面"


def test_g113_3_audio_module_and_toggle() -> None:
    audio = (WEB / "src" / "audio.ts").read_text(encoding="utf-8")
    for k in ('"fill"', '"ach"', '"unbox"', '"settle"'):
        assert k in audio, f"C10：audio.ts 缺音 {k}"
    assert "export function isMuted" in audio, "C10：isMuted 导出缺"
    assert "export function toggleMuted" in audio, "C10：toggleMuted 导出缺"
    assert 'localStorage.getItem(MUTE_KEY) === "1"' in audio, "C10：mt.muted 持久读缺"
    # isMuted 先闸于 AudioContext 创建——🔇 状态零 ctx 创建
    assert audio.index("if (isMuted()) return;") < audio.index("new AudioContext("), \
        "C10：isMuted 先闸漂移——🔇 状态仍建 AudioContext"
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="btn-mute"' in html, "C10：顶栏 btn-mute 缺"
    main = _main()
    assert "paintMute" in main and "toggleMuted()" in main, "C10：main.ts 静音钮接线断"
    panels = _panels()
    sfx_calls = len(re.findall(r'sfx\("(?:fill|settle|unbox)"\)', panels))
    assert sfx_calls >= 4, f"C10：panels.ts sfx 挂点应 ≥ 4（现状 {sfx_calls}）——音效覆盖面漂移"


def test_g113_4_styles_and_toast_intact() -> None:
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    for cls in (".toast-ach", ".unbox-strip", ".unbox-card"):
        assert cls in css, f"B210：styles.css 缺 {cls}——横幅/开箱无样式（B200/W1 不可见教训）"
    awards = (WEB / "src" / "awards.ts").read_text(encoding="utf-8")
    assert "toast toast-ach" in awards, "C11：横幅未复用 .toast 基类——toast 通道旁路"
    ui = (WEB / "src" / "ui.ts").read_text(encoding="utf-8")
    assert "export function toast(" in ui, "B210：ui.ts toast 通道被误动（ach 横幅仅复用 ⛔ 改基类）"
