# tests/api/test_g179_b279_session_semantics.py —— G179
# B279/D283（W12 会话语义卫生）：「先玩后注册」承诺链诚实化 + 演示账户「公共
# 共享」语义统一 + 登录态标签卫生。读码定性：①「随时保留战绩」句误导（读作
# 「游客战绩注册后保留」——实况：公共演示账户操作不带入新档案，B270 教学事实
# 「游客演示账户的操作不计入」；D191 先玩后注册不翻案，改的是承诺措辞非流程）
# ②「演示账户」标注缺「公共」前缀（共享语义丢失 ⇒ 游客读作「我的专属账户」）
# ③ 登录态游客按钮标签错上下文（B270/P2② 只修 toast「已进入」，标签本体仍
# 「游客直接玩（演示账户）」——对已登录玩家撒谎：点击不切演示账户）。
# 判据四臂：① 承诺诚实锚（main.ts：reg-nudge/entry-tag/isNew toast 新句在场 +
# 旧句负锚三连）② 公共演示账户统一锚（五面板标注 + 共享语义 hint + 旧标注
# 负锚）③ 登录态标签卫生锚（relabel + 登出还原 + W6 撤绿/B270 toast 保留）
# ④ js 产物 local 臂（main.js——entryGate 编译归属，缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA 撤 guestBtn relabel
# ⇒ ③红；MB reg-nudge 回「想保留战绩」旧句 ⇒ ①红；MC panels-core hint 撤
# 「共享累积」共享语义 ⇒ ②红；MD tsc emit 不跑 ⇒ ④skip（local 臂 ⛔ CI 假红）。
# 随动面：G178 ①②（定位句/游客按钮串随动——本批同改）、G116:51（ov-quest）、
# G170:60（guest toast 串）——G179 ⛔ 重复断言 G178 ① 已锚的定位句全串。
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
MAINJS = ROOT / "apps" / "web" / "main.js"


def _src(name: str) -> str:
    return (SRC / name).read_text(encoding="utf-8")


def test_g179_1_promise_honesty_anchor() -> None:
    """① 承诺诚实锚：注册引导/注册回执不再许诺「保留（游客）战绩」——旧句负锚三连。"""
    main = _src("main.ts")
    # reg-nudge coachMark（B279 刀①）：「注册即得专属档案」+「操作不带入」预期管理
    assert "第一单成交！注册即得专属战绩档案（游客账户的操作不带入）：到「我的·账号」注册，再入季领 100 万初始资金" in main, \
        "reg-nudge 诚实句（B295：游客账户话术）"
    # isNew 注册回执（B279 刀③）：预期管理（游客常把共享账户操作读作「我的战绩」）
    assert "已就绪（游客账户的操作不带入），去「交易台」买第一只股票" in main, "注册回执「不带入」预期管理"
    # 旧句负锚三连：承诺链上「保留战绩」式许诺全部退场
    assert "想保留战绩" not in main, "负锚：reg-nudge 旧句（想保留战绩）"
    assert "先玩后注册，随时保留战绩" not in main, "负锚：entry-tag 旧句（随时保留战绩）"
    assert "战绩随时保留" not in main, "负锚：承诺措辞全家（战绩随时保留）"
    # 先玩后注册流程不翻案（D191）：诚实化 ≠ 撤承诺——两段式仍在
    assert "先玩后注册：游客账户试玩，建档后战绩归你" in main, "D191 先玩后注册保留（诚实形态——B295 游客账户话术）"


def test_g179_2_shared_demo_account_anchor() -> None:
    """② 公共演示账户统一锚：五面板标注「公共」前缀 + 共享语义说透 + 旧标注负锚。"""
    core = _src("panels-core.ts")
    me = _src("panels-me.ts")
    admin = _src("panels-admin.ts")
    teach = _src("panels-teach.ts")
    overview = _src("panels-overview.ts")
    # playerBadge 空 pid hint（B279 刀②核心）：共享语义说透（多游客共用累积）
    assert "未选玩家——本面板显示公共演示账户（持仓/操作为所有游客共享累积，非你专属）" in core, \
        "playerBadge 共享语义 hint"
    # 「公共」前缀统一（游客误读「我的专属账户」防线）
    assert "未选择（正在用公共演示账户）" in me, "panels-me 当前玩家卡"
    assert "当前玩家：未选择（正在用公共演示账户）" in admin, "panels-admin 玩家 chip"
    assert "已清空当前玩家——现在用的是公共演示账户" in admin, "panels-admin 清空 toast"
    assert teach.count("游客（公共演示账户）") == 2, "panels-teach ctxText 两处（渲染 + 现读刷新）"
    # 原有共享语义标注不破（B268/B270 锚回归）
    assert "游客模式（公共演示账户）" in overview, "overview hero 标注（B268）"
    assert "游客走公共演示账户（不入榜）" in admin, "G127 我的名次三分支（B270）"
    # 旧标注负锚：无「公共」前缀的「演示账户」玩家面标注全部退场
    assert "正在用演示账户）" not in me + admin, "负锚：panels-me/admin 旧标注"
    assert "游客（演示账户）" not in teach, "负锚：panels-teach 旧标注"
    assert "（战绩随时保留）" not in overview, "负锚：ov-quest 旧句"


def test_g179_3_logged_in_label_hygiene_anchor() -> None:
    """③ 登录态标签卫生：authMe 成功 → relabel「直接进入」；登出 → 还原；单绿/上下文锚不破。"""
    main = _src("main.ts")
    # relabel（B279 刀③）：已登录玩家见「直接进入（保持当前账号）」——如实（点击
    # 不切演示账户，玩家上下文不变；「游客直接玩」标签对其撒谎）
    assert 'guestBtn.textContent = "直接进入（保持当前账号）";' in main, "登录态游客按钮 relabel"
    # 登出还原（B279 刀③）：token 清空后标签还原游客语义（⛔ 残留「保持当前账号」；
    # B295：per-session 游客账户——标签不再宣称「公共演示账户」）
    assert 'guestBtn.textContent = "游客直接玩（无需注册）";' in main, "登出标签还原"
    # 顺序锚：relabel 在 authMe 成功分支（contCard 显示后）、还原在登出 handler
    i_cont = main.index("contCard.hidden = false;")
    i_relabel = main.index('guestBtn.textContent = "直接进入（保持当前账号）";')
    i_logout = main.index('setAuthToken("");')
    i_revert = main.index('guestBtn.textContent = "游客直接玩（无需注册）";')
    assert i_cont < i_relabel, "relabel 挂 authMe 成功分支"
    assert i_logout < i_revert, "还原挂登出 handler"
    # 不破锚：W6/B208 登录态撤绿 + B270/P2② toast 上下文修正（B295：已登录臂
    # 保持「已进入」——游客臂改为会话签发后 toast）
    assert 'guestBtn.classList.remove("btn-accent")' in main, "W6（B208）登录态单绿撤绿保留"
    assert 'if (getAuthToken()) {' in main and 'toast("已进入", "info")' in main, \
        "B270/P2② 已登录 toast 上下文修正保留（B295 结构随动）"


@pytest.mark.skipif(not MAINJS.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g179_4_js_product_local_arm() -> None:
    """④ js 产物 local 臂：main.js 含 relabel/诚实句/统一标注（entryGate 编译归属）。"""
    js = MAINJS.read_text(encoding="utf-8")
    assert "直接进入（保持当前账号）" in js, "relabel 编译在场"
    assert "游客账户的操作不带入" in js, "承诺诚实句编译在场"
    assert "游客直接玩（无需注册）" in js, "游客按钮统一标注编译在场"
    assert "想保留战绩" not in js, "负锚：旧句编译退场"
