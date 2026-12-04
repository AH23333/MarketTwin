"""G116（B213/D220）：赛季总览页棘轮——用户令「游戏性仍不显著」主菜（卷 09 §2 三区）。

四臂：
  ① 路由与落地：index.html p-overview section 首位 + PAGES page-home 前置 p-overview +
    panels map 注册 + api 模式落地 = p-overview（C3 演进——D220）；
  ② 三区结构：英雄区（赛季身份 + 档案/游客引导）+ 落差区（盘间落差三数——blindEqualWeight
    复用展示派生口径）+ 行动区（当前任务 + 快捷四入口 mt:goto-tab）；
  ③ 独立容错：seasonDefault/player/tutorialQuest/account/ensureSnapshot 五源各自 try——
    ⛔ 一源炸全屏炸（诚实缺省逐块标注）；
  ④ 新鲜度：mt:acct-changed 失效面含 p-overview（每次进页全量现读——B212 总线同源）。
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


def test_g116_1_route_and_landing() -> None:
    """① 路由与落地。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert '<section id="p-overview" class="panel" role="tabpanel" hidden></section>' in html, \
        "p-overview section 挂点"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert '{ id: "page-home", label: "赛季总览", panels: ["p-overview", "p-market", "p-reveal"] }' in main, \
        "page-home 首面板 = p-overview"
    assert '["p-overview", async (h) => { await renderOverview(h); }],' in main, "panels map 注册"
    assert 'let curTab = SRC === "api" ? "p-overview" : "p-market";' in main, "api 落地 = 总览"
    assert '"p-overview": "赛季总览"' in main, "PANEL_LABEL 入表"


def test_g116_2_three_zones() -> None:
    """② 三区结构。"""
    panels = _panels_family()
    assert "export async function renderOverview" in panels
    assert "一区 · 英雄：赛季身份 + 你的档案" in panels, "英雄区"
    assert "二区 · 落差：对照三数（展示派生——同交易台对照卡口径）" in panels, "落差区"
    assert "三区 · 行动：当前任务 + 快捷入口" in panels, "行动区"
    assert "const goto = (panel: string): void => {" in panels, "行动区跳转单点 helper（mt:goto-tab 事件契约）"
    assert '"⚡ 去交易"' in panels and '"🏆 看排行"' in panels and '"🎭 盲盘揭示"' in panels, "快捷入口"
    assert "先玩后注册：游客账户试玩，建档后战绩归你" in panels, "游客行动卡（B295：per-session 游客账户话术；B279/W12 诚实化随动）"
    assert "任务链已毕业 🎓" in panels, "毕业态行动卡"


def test_g116_3_independent_faults() -> None:
    """③ 五源独立容错（B254/T-06·R-01 随动：赛季源 = syncSeasonStatus 共用单源——
    seasonDefault 第二套现读退场）。"""
    panels = _panels_family()
    seg = panels.split("export async function renderOverview", 1)[1].split("// P1 双盘行情", 1)[0]
    for call in ("await syncSeasonStatus()", "await api.player(pid)",
                 "await api.tutorialQuest(SEASON, pid)", "await api.account()"):
        assert call in seg, f"数据源 {call}"
    assert "api.seasonDefault()" not in seg, "R-01：总览赛季卡跟随 ?season=（seasonDefault 退场）"
    assert seg.count("try {") >= 5, "五源独立容错（⛔ 一源炸全屏炸）"
    assert "blindEqualWeight(s.blind_bars, blindK)" in seg, "盲盘等权复用（展示派生口径同源；B285/GP-04 同期截断参随动）"
    assert "liveDayAxis()" in seg and "gameDaysElapsed(cursor, liveDays, full.totalDays)" in seg, "B285/GP-04：k 派生在位（扫描窗内 ≤ 游标计数）"


def test_g116_4_freshness() -> None:
    """④ 新鲜度——账户事件失效面含总览（B238/G140 随动：监听侧常量锚——同 G115②）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    seg = main.split("window.addEventListener(MT_ACCT_CHANGED", 1)[1].split("});", 1)[0]
    assert '"p-overview"' in seg, "总览入账户事件失效面（B212 总线同源）"
