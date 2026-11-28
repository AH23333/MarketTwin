# tests/api/test_g183_b285_same_window.py —— G183
# B285（08 卷 GP-04/GP-03/GP-08 + B284 观察项②收口）：「对照同期诚实化 + 竞技同轴」批。
# 动机：GP-04——差值卡/对照卡「盲盘等权同期」实取快照全窗 27 日（blindEqualWeight
# 全量首尾），我方却为 k 日 NAV 收益（/account equity 按游标日 last_price 定价——
# 榜行窗末定价两口径分叉实读），「同期」标签中期系统性失真；GP-03——榜按 LIVE 净值
# 排而卖点盘 BLIND 与竞技面脱钩，落差不上榜。修法：k = LIVE 日轴 ≤ 游标
# （last_action_date）计数，盲盘等权截前 k 个对照日（同源同修 overview 差值卡 +
# trade 对照卡）；榜行窗末定价 ⇒ 配全窗基线同域自洽（落差列——两窗各配各基线均诚实
# 标注 ⛔ 口径混用）；距上一名并列/反超精确二分（原 diff<=0 归并句拆开）；toast
# aria-live 区 + err role=alert（GP-08 无障碍）。
# 判据五臂：① core 截断层（sameDays 参数 + keptDays 剔除 + gameDaysElapsed +
#   liveDayAxis 会话缓存 + ⟳ 复位 + twinRefs.blind 挂点型）② 消费面（overview
#   blindK 派生三分支文案 + trade fillTwinBlind 同源截断 + refreshTwin 随动重填）
#   ③ 榜列与二分（落差列头/格/口径注记 + ⛔ 重排序维持服务端序 + gapToAhead 三分）
#   ④ aria（holder aria-live=polite + err alert/status 分级）⑤ js 产物臂（tsc
#   编译面标记在位——改源不编译 = 线上零变）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA blindEqualWeight 弃
#   sameDays 截断（全窗直算）⇒ ②红（前缀文案锚断）+ ①红（参数锚断）；MB 榜行
#   落差基线误接同期截断值（口径混用）⇒ ③红（全窗基线注记断）；MC gapToAhead
#   恢复归并句 ⇒ ③红（===0/反超分支断）；MD refreshTwin 弃 blind 重填 ⇒ ②红
#   （随动锚断——推进后前缀不伸长）。
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
JS = ROOT / "apps" / "web"


def _core() -> str:
    return (SRC / "panels-core.ts").read_text(encoding="utf-8")


def _overview() -> str:
    return (SRC / "panels-overview.ts").read_text(encoding="utf-8")


def _trade() -> str:
    return (SRC / "panels-trade.ts").read_text(encoding="utf-8")


def _admin() -> str:
    return (SRC / "panels-admin.ts").read_text(encoding="utf-8")


def _ui() -> str:
    return (SRC / "ui.ts").read_text(encoding="utf-8")


def test_g183_1_core_truncation() -> None:
    """① core 截断层：sameDays 参数 + keptDays 剔除 + k 派生 + 日轴缓存 + 复位 + twinRefs.blind。"""
    core = _core()
    seg = core.split("export function blindEqualWeight", 1)[1].split("\n}", 1)[0]
    assert "sameDays?: number" in core, "B285/GP-04：同期截断参数（缺省全窗向后兼容）"
    assert "keptDays" in seg and "if (!keptDays.has(b.ts)) continue" in seg, "窗外日剔除（截断实质）"
    assert "totalDays" in seg, "totalDays 回带（消费方判截断态）"
    assert "export function gameDaysElapsed" in core, "k 派生单源导出"
    kseg = core.split("export function gameDaysElapsed", 1)[1].split("\n}", 1)[0]
    assert "liveDays.slice(-totalDays)" in kseg, "k 只计扫描窗内日（窗 = 日轴末盲盘窗长——b285 冒烟窗外史日实锤）"
    assert "export async function liveDayAxis" in core, "LIVE 日轴导出（会话缓存）"
    assert "_liveDayCache" in core, "日轴模块级缓存"
    assert "// B285/GP-04：LIVE 日轴随 ⟳ 复位" in core, "⟳ 复位清日轴缓存"
    assert "{ my: HTMLElement; gap: HTMLElement; blind: HTMLElement }" in core, "twinRefs.blind 挂点型"


def test_g183_2_consumers() -> None:
    """② 消费面：overview 差值卡 + trade 对照卡同源截断；refreshTwin 随动重填。"""
    ov = _overview()
    seg = ov.split("export async function renderOverview", 1)[1].split("// P1 双盘行情", 1)[0]
    assert "liveDayAxis()" in seg and "gameDaysElapsed(cursor, liveDays, full.totalDays)" in seg, "k 派生在位（窗长单源切位）"
    assert "blindEqualWeight(s.blind_bars, blindK)" in seg, "截断参传递"
    assert "前 ${blind.days} 个对照日（同期——随你的游戏日推进）" in seg, "截断态文案（前缀可见）"
    assert "LIVE 日轴不可得——全窗对照" in seg, "降级态诚实标注（⛔ 假同期）"
    assert "尚未开局——首笔交易/推进后开始同期对照" in seg, "k=0 态（⛔ 假 0% 对照）"
    assert "首笔在对照窗前——推进至窗起后开始同期对照" in seg, "k=0 二分（B257 首笔全史任选——游标先于窗起）"
    tr = _trade()
    fb = tr.split("async function fillTwinBlind", 1)[1].split("\n}", 1)[0]
    assert "liveDayAxis()" in fb and "gameDaysElapsed(cursor, liveDays, full.totalDays)" in fb, "对照卡同源 k 派生（窗长单源切位）"
    assert "blindEqualWeight(snap.blind_bars, k)" in fb, "对照卡同源截断"
    assert "S.acct?.last_action_date ?? \"\"" in fb, "游标现读（/account additive 键）"
    rt = tr.split("export async function refreshTwin", 1)[1].split("\n}", 1)[0]
    assert "fillTwinBlind(S.twinRefs.blind)" in rt, "账户随动重填盲盘块（推进 ⇒ 前缀伸长）"


def test_g183_3_leaderboard_gap() -> None:
    """③ 榜列与二分：落差列（全窗基线同域自洽）+ ⛔ 重排序 + gapToAhead 精确三分。"""
    admin = _admin()
    assert 'heads.push("落差")' in admin, "落差列头（GP-03 竞技与卖点同轴）"
    assert "blindEqualWeight(bs.blind_bars)" in admin, "榜基线 = 全窗（⛔ 同期截断混用）"
    assert "INITIAL_CASH_FRONTEND * 100 - blindRet" in admin, "落差 = 权益收益率 − 全窗等权"
    assert "排序仍按权益" in admin, "展示派生注记（排名只认服务端重算）"
    assert "blindRet !== null) heads.push" in admin or "if (blindRet !== null) heads.push" in admin, \
        "快照不可得 ⇒ 列整体缺省（诚实缺席 ⛔ 假列）"
    assert "catch { /* 盲盘不可得——落差列缺省 */ }" in admin, "盲盘缺省容错在位"
    g = admin.split("const gapToAhead =", 1)[1].split("};", 1)[0]
    assert "if (diff > 0)" in g and "if (diff === 0)" in g, "并列/反超精确二分（B284 观察项②）"
    assert "完全并列" in g and "反超" in g, "两态分报（⛔ 归并句）"


def test_g183_4_toast_aria() -> None:
    """④ aria（GP-08）：holder aria-live=polite + err alert / 其余 status。"""
    ui = _ui()
    t = ui.split("export function toast", 1)[1].split("\n}", 1)[0]
    assert '"aria-live": "polite"' in t, "toast 区 live 语义（屏幕阅读器播报）"
    assert 'role: kind === "err" ? "alert" : "status"' in t, "分级 role（err 断言级打断）"


def test_g183_5_js_artifacts() -> None:
    """⑤ js 产物臂：tsc 编译面标记在位（改源不编译 = 线上零变）。"""
    assert "gameDaysElapsed" in (JS / "panels-core.js").read_text(encoding="utf-8"), "core 产物含 k 派生"
    assert "liveDayAxis" in (JS / "panels-core.js").read_text(encoding="utf-8"), "core 产物含日轴"
    assert "前 ${blind.days} 个对照日" in (JS / "panels-overview.js").read_text(encoding="utf-8"), \
        "overview 产物含截断文案"
    assert "fillTwinBlind(S.twinRefs.blind)" in (JS / "panels-trade.js").read_text(encoding="utf-8"), \
        "trade 产物含随动重填"
    assert 'heads.push("落差")' in (JS / "panels-admin.js").read_text(encoding="utf-8"), "admin 产物含榜列"
    assert 'aria-live' in (JS / "ui.js").read_text(encoding="utf-8"), "ui 产物含 aria"
