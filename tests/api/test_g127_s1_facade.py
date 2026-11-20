"""G127（B225/卷12+13）：S1 门面四件棘轮——「点「排行」即见名单 / 三盘曲线失败自愈 /
首胜回执可见 / 移动顶栏不横拖」。

六臂（卷 12 游戏性走查 + 卷 13 静态三面审查 S1 工作单）：
  ① G-01 排行门面：page-rank 首面板 = p-leaderboard（自动加载 + 我的名次三分支 +
    行高亮 lb-me）——⛔ 落地面板复辟为「赛季结算」表单+红按钮（走查实锤全游戏
    最欺骗性一跳）；p-settle 让位次级页签改实名；总览快捷「看排行」随动；
  ② G-02 三盘曲线自愈：dataIndex 首败等 2s 重试 1 次（500 锁竞争实测 ~1s 自愈）+
    文案分因（忙 ≠ 空数据 ≠ 缺面——原 catch 归一「不可得」零重试吞错面 ⛔ 复辟）；
  ③ G-03 首胜回执可见：act/adv 两点 receipt.scrollIntoView + hidden 剥除钉
    （走查 receiptArea 伪空疑云：hidden 元素 inner_text 恒空——可见性裁决在走查）；
  ④ M-01 移动顶栏：.topbar flex-wrap（390×844 实测整页横拖 837px）+ HUD 双格式
    （hud-long/hud-short ≤760px 换显——净值 X.X万 紧凑段）；
  ⑤ 死链泛化防线：面板跳转目标（总览快捷四入口 + 教学关 goLabel 键）⊆ PAGES
    注册面板集——B219 拆分迁移损伤（p-S.loan 死键：两融按钮死链 + 标签恒落默认）
    这类「字符串漂移无编译错」静态可抓；
  ⑥ js 本臂：emit 产物在场 ⇒ 新字面在产物（src 改了忘 emit ⇒ 假同步——G125③ 族）。
"""

from __future__ import annotations
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"


def _panels_family() -> str:
    """B219/D225 拆分随动：域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (SRC / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def _registered_panels() -> set[str]:
    """PAGES panels 并集（main.ts 单源解析——路由注册面）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    seg = main.split("const PAGES: readonly PageDef[] = [", 1)[1].split("];", 1)[0]
    return set(re.findall(r'"(p-[A-Za-z.]+)"', seg))


def test_g127_1_rank_facade() -> None:
    """① 排行门面：点「排行」即见名单（自动加载 + 我的名次 + 行高亮）。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<section id="p-leaderboard" class="panel" role="tabpanel" hidden></section>' in html, \
        "p-leaderboard section 挂点"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert '{ id: "page-rank", label: "排行", panels: ["p-leaderboard", "p-settle"] }' in main, \
        "page-rank 首面板 = p-leaderboard（门面 ⛔ 结算表单复辟）"
    assert '["p-leaderboard", async (h) => { await renderLeaderboard(h); }],' in main, "panels map 注册"
    assert '"p-leaderboard": "排行榜"' in main, "PANEL_LABEL 门面名"
    assert '"p-settle": "盲池分位 · 结算"' in main, "p-settle 让位改实名"
    admin = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    assert "export async function renderLeaderboard" in admin, "renderLeaderboard 导出面"
    assert "lbBtn.click();   // 进面板自动加载" in admin, "进面板自动加载（点排行即见名单 ⛔ 先见空表+按钮）"
    for lit in ("我的名次", "已登录但未入季", "游客走公共演示账户"):
        assert lit in admin, f"我的名次三分支诚实缺省字面「{lit}」"
    assert 'tr.className = "lb-me"' in admin, "当前玩家行高亮"
    assert "renderLeaderboard" in (SRC / "panels.ts").read_text(encoding="utf-8"), "barrel 转出"
    ov = (SRC / "panels-overview.ts").read_text(encoding="utf-8")
    assert '["🏆 看排行", "p-leaderboard"' in ov, "总览快捷「看排行」随动门面"


def test_g127_2_tri_curve_retry() -> None:
    """② 三盘曲线自愈重试 + 文案分因（⛔ 吞错归一复辟）。"""
    ov = (SRC / "panels-overview.ts").read_text(encoding="utf-8")
    seg = ov.split("async function loadTriCurve", 1)[1]
    assert "for (let attempt = 0; attempt < 2 && r === null; attempt++)" in seg, "首败重试 1 次结构"
    assert "setTimeout(res, 2000)" in seg, "重试窗 ~2s（锁竞争 ~1s 自愈实测）"
    assert "服务正忙（已自动重试）" in seg, "忙类分因文案"
    assert "三盘还没数据——开赛生成行情后出现在这里" in seg, "200 空盘玩家话文案（B227/G-09 随动——跑数据管道 ⛔ 上屏）"
    assert "已自动重试一次" in seg, "全忙终文（重试过仍忙如实说）"
    assert "b.label} 不可得" not in seg, "旧「一律不可得」归一吞错面 ⛔ 复辟"


def test_g127_3_receipt_visible() -> None:
    """③ 首胜回执可见：scrollIntoView 两点 + hidden 剥除钉 + 回执独占期（spotlight 抢滚修）。"""
    trade = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert trade.count('receipt.scrollIntoView({ block: "nearest" });') == 2, \
        "act/adv 两点回执滚进视口（首胜 3 秒）"
    assert 'receipt.removeAttribute("hidden")' in trade, "回执卡 hidden 剥除（探针伪空防线）"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "receiptGraceUntil = performance.now() + 3200" in main, \
        "首胜回执 3.2s 独占窗置位（mt:first-fill 处）"
    assert "if (performance.now() < receiptGraceUntil) { spotlightClear(); return; }" in main, \
        "独占窗内 syncSpotlight 让位——走查实锤：first-fill 后新步骤 scrollIntoView(center) " \
        "15ms 内把窗口抢滚回页签、回执卡顶出视口（t=595 滚进 → t=610 抢回 → 终态 y=1079）"
    assert "}, 3300);" in main, "窗尽延迟 refreshGuide 接力亮注册步骤（⛔ 引导断线）"


def test_g127_4_topbar_wrap() -> None:
    """④ 移动顶栏不横拖 + HUD 双格式。"""
    styles = (WEB / "styles.css").read_text(encoding="utf-8")
    top = styles.split(".topbar {", 1)[1].split("}", 1)[0]
    assert "flex-wrap: wrap" in top and "row-gap: 8px" in top, "顶栏换行让位（390px 横拖修）"
    assert ".hud-long { display: inline-flex" in styles, "HUD 宽屏全量段"
    assert ".hud-short { display: none; }" in styles, "HUD 紧凑段默认藏"
    assert ".hud-long { display: none; }" in styles and ".hud-short { display: inline-flex" in styles, \
        "≤760px 断点换显"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    seg = main.split("async function refreshHud", 1)[1].split("chip.hidden = false;", 1)[0]   # 函数体终锚（内嵌 catch ⛔ 早切）
    assert '"hud-long"' in seg and '"hud-short"' in seg, "双格式段同源同刷"
    assert "${(navNum / 10000).toFixed(1)}万" in seg, "短格式净值 X.X万"
    assert ".tbl-wrap tr.lb-me" in styles, "排行榜当前玩家行高亮样式"


def test_g127_5_goto_targets_registered() -> None:
    """⑤ 面板跳转目标 ⊆ 注册面板集（B219 p-S.loan 死键类损伤泛化防线）。"""
    registered = _registered_panels()
    assert "p-leaderboard" in registered and "p-settle" in registered, "排行双面板注册"
    ov = (SRC / "panels-overview.ts").read_text(encoding="utf-8")
    assert '"p-S.loan"' not in _panels_family(), "B219 迁移损伤残留（p-S.loan 死键）"
    m = re.search(r"for \(const \[label, panel, anchor\] of \[\[(.*?)\]\] as const\)", ov, re.S)
    assert m, "总览快捷四入口元组在位"
    targets = re.findall(r'"(p-[A-Za-z.]+)"', m.group(1))
    assert len(targets) == 4, "快捷入口四目标"
    for t in targets:
        assert t in registered, f"快捷入口目标 {t} 未注册（死链）"
    teach = (SRC / "panels-teach.ts").read_text(encoding="utf-8")
    m2 = re.search(r"goLabel: Record<string, string> = \{(.*?)\}", teach, re.S)
    assert m2, "教学关 goLabel 映射在位"
    for k in re.findall(r'"(p-[A-Za-z.]+)":', m2.group(1)):
        assert k in registered, f"goLabel 键 {k} 未注册（死键）"


def test_g127_6_js_products_local() -> None:
    """⑥ emit 产物在场 ⇒ 新字面在产物（src↔js 假同步防线——G125③ 族）。"""
    checks = [
        ("main.js", "p-leaderboard"), ("main.js", "hud-short"),
        ("main.js", "receiptGraceUntil"),
        ("panels-overview.js", "服务正忙"), ("panels-admin.js", "我的名次"),
    ]
    if not all((WEB / f).exists() for f, _ in checks):
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红）
    for fname, lit in checks:
        assert lit in (WEB / fname).read_text(encoding="utf-8"), \
            f"{fname} 缺新字面「{lit}」——src 改后忘 emit（假同步）"
