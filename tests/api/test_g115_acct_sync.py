"""G115（B212）：账户数据同步总线棘轮——用户实测「严重的数据同步更新问题」收口。

复现实锤（b212_walk.py + 服务端 curl 对账）：
  ① twin 对照卡构建后永不更新——成交后 HUD 净值 999,989.98 vs twin 999,994.99 同屏对不上；
  ② HUD 只挂 first-fill——借入 50,000 后现金/净值旧值（toast 已到账 vs HUD 旧数）；
  ③ 数据面板懒加载旧态——借入后重访「我的账户」负债 0.00 vs 服务端 50,000（curl 证服务端一致）。

四臂：
  ① 派发面：panels.ts 单点 helper mtAcctChanged() + 四类变异点全接线（act/adv/doLoan/
    settle 三径——单结算/批量/主控台收口）；
  ② 监听面：main.ts mt:acct-changed → refreshHud + refreshTwin + 数据面板失效
    （p-account/p-loan/p-teach 非当前页失效——当前页 ⛔ 强刷表单防清）；
  ③ twin 刷新通道：refreshTwin 导出 + paintTwinMy/paintTwinGap 单点重绘 + twinRefs
    悬挂引用防（resetPanelsCache 写空）+ twinBlindRet 静态口径（快照会话内不重算）；
  ④ 身份径随动：refreshAfterIdentity 含 refreshTwin（对照卡随换人）。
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


def test_g115_1_dispatch_points() -> None:
    """① 派发面——四类账户变异点全接线。"""
    panels = _panels_family()
    assert "function mtAcctChanged(): void" in panels, "单点派发 helper"
    assert panels.count("mtAcctChanged();") >= 6, \
        f"派发点 ≥6（act/adv/doLoan/单结算/批量结算/主控台收口——实际 {panels.count('mtAcctChanged();')}）"
    # 每个派发点必在 acct 真值回刷之后（顺序语义——先回刷再广播）
    for anchor in ("acct = await api.account();",):
        assert anchor in panels
    idx_act = panels.find("mtAcctChanged();   // B212/D219：账户变动")
    assert 0 < panels.find("await renderSide();", 0, idx_act), "act 派发在回刷/重绘后"


def test_g115_2_listener() -> None:
    """② 监听面——HUD/twin/数据面板三随动（B238/G140 随动：监听侧消费共享常量
    MT_ACCT_CHANGED——事件名常量单源，NC-07 孤立字面量盲点封死后证人锚随重构）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "window.addEventListener(MT_ACCT_CHANGED" in main
    seg = main.split("window.addEventListener(MT_ACCT_CHANGED", 1)[1].split("});", 1)[0]
    assert "refreshHud()" in seg and "refreshTwin()" in seg, "HUD + 对照卡随动"
    for pid in ("p-account", "p-loan", "p-teach"):
        assert pid in seg, f"数据面板失效含 {pid}"
    assert "curTab !== pid" in seg, "当前页 ⛔ 强刷（表单输入防清）"


def test_g115_3_twin_channel() -> None:
    """③ twin 刷新通道——重绘单点 + 悬挂引用防。"""
    panels = _panels_family()
    assert "export async function refreshTwin" in panels
    assert "function paintTwinMy" in panels and "function paintTwinGap" in panels, "重绘单点"
    assert panels.count("paintTwinGap();") >= 2, "首绘+等权落位双径统一出口"
    assert "twinRefs = null;   // B212/D219" in panels, "resetPanelsCache 悬挂引用写空"
    assert "twinBlindRet" in panels, "等权静态口径（快照会话内不重算）"
    assert "对照一眼——你的成绩 vs 盲盘市场平均（展示派生）" in panels, "G103 卡头字符串保持"


def test_g115_4_identity_path() -> None:
    """④ 身份径随动——对照卡随换人。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    seg = main.split("function refreshAfterIdentity", 1)[1].split("}", 1)[0]
    assert "refreshTwin()" in seg, "身份切换 twin 随动"
