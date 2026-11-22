"""G127（B225/卷12+13 + B255/卷23）：S1 门面四件棘轮——「点「排行」即见名单 / 三盘曲线失败自愈 /
首胜回执可见 / 移动顶栏不横拖」。

七臂（卷 12 游戏性走查 + 卷 13 静态三面审查 S1 工作单 + 卷 23 R-06 后半）：
  ① G-01 排行门面：page-rank 首面板 = p-leaderboard（自动加载 + 我的名次三分支 +
    行高亮 lb-me）——⛔ 落地面板复辟为「赛季结算」表单+红按钮（走查实锤全游戏
    最欺骗性一跳）；p-settle 让位次级页签改实名；总览快捷「看排行」随动；
  ② G-02 三盘曲线自愈：dataIndex 首败等 2s 重试 1 次（500 锁竞争实测 ~1s 自愈）+
    文案分因（忙 ≠ 空数据 ≠ 缺面——原 catch 归一「不可得」零重试吞错面 ⛔ 复辟）；
  ③ G-03 首胜回执可见：act/adv 两点 receipt.scrollIntoView center + hidden 剥除钉
    （走查 receiptArea 伪空疑云：hidden 元素 inner_text 恒空——可见性裁决在走查）
    + B255/R-06 后半修法①②③：可见期让位语义（3.2s 起且回执可见期间——
    receiptInView 判定）+ 3.3s 接力守卫（回执仍可见 ⇒ armGuideRelay 推迟——
    ⛔ refreshGuide 原样抢滚复辟，t=4s scrollY 398→0 走查实锤）；
  ④ M-01 移动顶栏：.topbar flex-wrap（390×844 实测整页横拖 837px）+ HUD 双格式
    （hud-long/hud-short ≤760px 换显——净值 X.X万 紧凑段）；
  ⑤ 死链泛化防线：面板跳转目标（总览快捷四入口 + 教学关 goLabel 键）⊆ PAGES
    注册面板集——B219 拆分迁移损伤（p-S.loan 死键：两融按钮死链 + 标签恒落默认）
    这类「字符串漂移无编译错」静态可抓；
  ⑥ js 本臂：emit 产物在场 ⇒ 新字面在产物（src 改了忘 emit ⇒ 假同步——G125③ 族）；
  ⑦ R-06 后半行为臂（B255/卷 23 棘轮升级）：headless Edge CDP 真跑——游客真实
    UI 下单首胜后 3.3s 接力点 ⛔ 抢滚（scrollY 稳住 + 末采样回执仍在视口 +
    center 滚动场景在场）；node/浏览器/emit 产物任一缺 ⇒ skip（⛔ 假红）。
"""

from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from api.server import make_server

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"

SECRET = "witness-secret-B255"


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
    """③ 首胜回执可见：center 滚两点 + hidden 剥除钉 + 可见期让位语义（B255/R-06 后半修法①②③）。"""
    trade = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert trade.count('receipt.scrollIntoView({ block: "center" });') == 2, \
        "act/adv 两点回执滚进视口——center 全卡居中（卷 23 取证：nearest 对含费用分项的高卡只露头半截 ⛔ 复辟）"
    assert 'receipt.removeAttribute("hidden")' in trade, "回执卡 hidden 剥除（探针伪空防线）"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "receiptGraceUntil = performance.now() + 3200" in main, \
        "首胜回执 3.2s 独占窗置位（mt:first-fill 处）"
    assert "if (performance.now() < receiptGraceUntil || receiptInView()) { spotlightClear(); return; }" in main, \
        "可见期让位（修法③）：3.2s 只是下限——回执可见期间 spotlight 全让位 " \
        "（卷 23 走查实锤：t=4s 接力 refreshGuide 抢滚 scrollY 398→0、回执整卡出视口）"
    seg = main.split("function receiptInView", 1)[1].split("\n}", 1)[0]
    assert 'document.getElementById("fill-receipt")' in seg and "el.hidden" in seg, \
        "可见期判定源：fill-receipt 在 DOM + 非 hidden"
    assert "const r = el.getBoundingClientRect();" in seg and \
        "return r.bottom > 0 && r.top < window.innerHeight;" in seg, \
        "视口相交判据（零盒 = 面板切走/未渲染 ⇒ 不可见——无假阳）"
    assert "if (receiptInView()) { armGuideRelay(); return; }" in main, \
        "3.3s 接力守卫（修法②）：回执仍可见 ⇒ 推迟接力（⛔ refreshGuide 原样抢滚复辟）"
    relay_seg = main.split("function armGuideRelay", 1)[1].split("\n}", 1)[0]
    assert 'window.removeEventListener("pointerdown", relay)' in relay_seg and \
        'window.removeEventListener("keydown", relay)' in relay_seg, \
        "玩家首次交互触发接力（一次性——监听同撤 ⛔ 泄漏）"
    assert "guideRelayArmed" in relay_seg, "单飞钉（多 fill 并发 ⛔ 重复武装双弹）"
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
        ("main.js", "receiptGraceUntil"), ("main.js", "armGuideRelay"),
        ("main.js", "receiptInView"),
        ("panels-overview.js", "服务正忙"), ("panels-admin.js", "我的名次"),
    ]
    if not all((WEB / f).exists() for f, _ in checks):
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红）
    for fname, lit in checks:
        assert lit in (WEB / fname).read_text(encoding="utf-8"), \
            f"{fname} 缺新字面「{lit}」——src 改后忘 emit（假同步）"


# ---------------- ⑦ R-06 后半行为臂（B255/卷 23：headless 真跑——静态臂护「写了」，行为臂护「真发生」） ----------------

def _live_store(tmp_path):
    """LIVE 盘数据源（tmp Store）：g155/g156 同款（3000001 10/11/12 + 3000002
    20/21.5/25；volume 500000——100 股买入全额成交）。"""
    from store import Store
    import datetime as dt
    from decimal import Decimal as D
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 21.5, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=500000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _browser_path() -> Path | None:
    """headless 驱动目标：Edge 优先（Windows 常备），Chrome 次之。"""
    cands = []
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var, "")
        if base:
            cands.append(Path(base) / "Microsoft/Edge/Application/msedge.exe")
            cands.append(Path(base) / "Google/Chrome/Application/chrome.exe")
    for p in cands:
        if p.is_file():
            return p
    return None


def test_g127_7_relay_behavior(tmp_path) -> None:
    """⑦ R-06 后半行为臂：headless Edge CDP 真跑——游客真实 UI 下单首胜后，
    3.3s 接力点 ⛔ 抢滚复辟（scrollY 稳住 + 末采样回执仍在视口 + center 滚动
    场景在场 scrollY>0）；node/浏览器/emit 产物任一缺 ⇒ skip（⛔ fresh clone 假红）。"""
    node = shutil.which("node")
    if not node:
        pytest.skip("node 不在场——行为臂不判（⛔ 假红）")
    if not (WEB / "main.js").exists():
        pytest.skip("emit 产物缺（fresh clone）——行为臂不判（⛔ 假红）")
    browser = _browser_path()
    if browser is None:
        pytest.skip("Edge/Chrome 均不在场——行为臂不判（⛔ 假红）")
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g127.db",
                       secret=SECRET, live_store=st)
    threading.Thread(target=srv_.serve_forever, daemon=True).start()
    web = ThreadingHTTPServer(("127.0.0.1", 0),
                              partial(SimpleHTTPRequestHandler, directory=str(WEB)))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        page = (f"http://127.0.0.1:{web.server_address[1]}/index.html"
                f"?src=api&port={srv_.server_address[1]}")
        env = {**os.environ, "MT_EDGE_PATH": str(browser), "MT_PAGE_URL": page,
               "MT_TRADE_SYM": "3000001", "MT_TRADE_DATE": "2026-01-05"}
        r = subprocess.run([node, str(Path(__file__).parent / "_g127_relay_probe.mjs")],
                           capture_output=True, text=True, encoding="utf-8",
                           timeout=180, env=env)
        assert r.returncode == 0, f"行为臂驱动异常：{(r.stderr or '')[-600:]}"
        verdict = json.loads(r.stdout.strip().splitlines()[-1])
        assert verdict.get("ok"), \
            f"行为臂未过：{verdict.get('why')}（status={verdict.get('status', '')}）"
        samples = verdict["samples"]
        assert samples[0]["scrollY"] > 30, \
            f"回执未触发滚动——场景不在场（修法① center 存疑）：{samples[0]}"
        ys = [s["scrollY"] for s in samples]
        assert max(ys) - min(ys) <= 40, \
            f"3.3s 接力抢滚复辟（scrollY 漂移 {max(ys) - min(ys)}px）：{samples}"
        assert samples[-1]["inView"], f"末采样回执出视口：{samples[-1]}"
    finally:
        web.shutdown()
        srv_.shutdown()
