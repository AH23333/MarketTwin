# tests/api/test_g158_fe02_remaining_debounce.py —— G158 FE-02 余量收口棘轮
# （B256/D262 = zcode 卷 06 FE-02「余量在册」四面：借还/回测/ML 训练+提交/
#   主控台开赛·归档——B237/D243/G139 已落 trade 四动作 + 推进 + admin 结算双钮）
# 范式：in-flight 置 disabled + finally 复位（⛔ 异常卡死）——B237 同款。
# 幂等 GET/本地钮（刷新状态/拉数据集/示例模板/填示例树）⛔ 加防抖——过度防抖不在案。
# 变异候选：撤借还防抖 ⇒ ①红；撤回测/ML 防抖 ⇒ ②红；撤主控台防抖 ⇒ ③红；
#   改 src 忘 emit ⇒ ④红；撤任一写钮 disabled ⇒ ⑤红（全域归零臂）。
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_WEB = ROOT / "apps" / "web"
_SRC = _WEB / "src"

# FE-02 写面全域清单（trade setBusy busy 形 / 其余直 true 形皆认）：
# trade 5 + admin 4 + me 2 + lab 3 = 14 钮。
WRITE_BUTTONS = {
    "panels-trade.ts": ["buyBtn", "sellBtn", "shortBtn", "coverBtn", "advBtn"],
    "panels-admin.ts": ["settleAllBtn", "settleOneBtn", "openBtn", "archiveBtn"],
    "panels-me.ts": ["bBtn", "rBtn"],
    "panels-lab.ts": ["runBtn", "trainBtn", "submitBtn"],
}


def _src(name: str) -> str:
    return (_SRC / name).read_text(encoding="utf-8")


def test_g158_1_borrow_repay_debounce_source():
    """① 借还防抖源码锚：doLoan 双钮 in-flight 同禁 + finally 复位
    （撤防抖变异本臂红——双击借入 = 双请求双记账面）。"""
    s = _src("panels-me.ts")
    assert 'void doLoan("borrow", amt, st, bBtn, rBtn)' in s, "借入接线未传双钮"
    assert 'void doLoan("repay", amt, st, bBtn, rBtn)' in s, "还款接线未传双钮"
    assert ('async function doLoan(kind: "borrow" | "repay", amt: HTMLInputElement, '
            "st: HTMLElement, bBtn: HTMLButtonElement, rBtn: HTMLButtonElement): Promise<void>") in s, \
        "doLoan 签名未收双钮参"
    assert "bBtn.disabled = true;" in s, "借入钮飞行置 disabled 缺位"
    assert "rBtn.disabled = true;" in s, "还款钮飞行置 disabled 缺位"
    assert "finally { bBtn.disabled = false; rBtn.disabled = false; }" in s, \
        "借还 finally 复位缺位（⛔ 异常卡死）"


def test_g158_2_backtest_ml_debounce_source():
    """② 回测 + ML 训练/提交防抖源码锚：runBtn（双击回测 = 试验 N 虚增）+
    trainBtn（双击训练 = 双 Pyodide 重跑）+ submitBtn in-flight 段置 disabled
    （双击提交 = experiment_N 双记账）——三钮 finally 复位。"""
    s = _src("panels-lab.ts")
    assert "runBtn.disabled = true;" in s, "回测钮飞行置 disabled 缺位"
    assert 'runBtn.disabled = false;\n      runBtn.textContent = "运行回测";' in s, \
        "回测 finally 复位缺位（⛔ 异常卡死）"
    assert "trainBtn.disabled = true;" in s, "训练钮飞行置 disabled 缺位"
    assert 'trainBtn.disabled = false;\n      trainBtn.textContent = "训练（浏览器内）";' in s, \
        "训练 finally 复位缺位（⛔ 异常卡死）"
    # submitBtn.disabled = true 在训练段既有（canary 闸）——in-flight 段须在「提交中…」后钉
    i_go = s.index('submitBtn.textContent = "提交中…"')
    assert "submitBtn.disabled = true;" in s[i_go:i_go + 250], \
        "提交钮 in-flight 段置 disabled 缺位（提交中… 后 250 字符窗）"
    assert 'submitBtn.disabled = false;\n      submitBtn.textContent = "提交实验";' in s, \
        "提交 finally 复位缺位（⛔ 异常卡死）"


def test_g158_3_console_open_archive_debounce_source():
    """③ 主控台开赛/归档防抖源码锚：openBtn/archiveBtn in-flight 置 disabled +
    finally 复位（归档 confirmModal 拒 ⇒ 不置——disabled 须在确认之后）。"""
    s = _src("panels-admin.ts")
    assert "openBtn.disabled = true;" in s, "开赛钮飞行置 disabled 缺位"
    assert 'finally { openBtn.disabled = false; openBtn.textContent = "开赛"; }' in s, \
        "开赛 finally 复位缺位（⛔ 异常卡死）"
    assert "archiveBtn.disabled = true;" in s, "归档钮飞行置 disabled 缺位"
    assert 'finally { archiveBtn.disabled = false; archiveBtn.textContent = "归档"; }' in s, \
        "归档 finally 复位缺位（⛔ 异常卡死）"
    i_conf = s.index('confirmModal("确认归档该赛季？"')
    i_dis = s.index("archiveBtn.disabled = true;")
    assert i_conf < i_dis, "归档 disabled 须在确认弹窗之后（confirm 拒 ⇒ 不置不飞）"


def test_g158_4_js_products_local():
    """④ js 产物本臂（G126⑦/G139⑥ 同款 local 判）：emit 产物在场 ⇒ 新防抖字面
    已 emit（改 src 忘 tsc ⇒ 本臂红）；缺场 ⇒ 本臂不判 ⛔ 假红。"""
    for name, lit in (
        ("panels-me.js", "rBtn.disabled"),
        ("panels-lab.js", "runBtn.disabled"),
        ("panels-lab.js", "trainBtn.disabled"),
        ("panels-admin.js", "openBtn.disabled"),
        ("panels-admin.js", "archiveBtn.disabled"),
    ):
        f = _WEB / name
        if f.exists():
            t = f.read_text(encoding="utf-8")
            assert lit in t, f"{name} 缺 {lit} 字面——src 已改 emit 未随"


def test_g158_5_write_face_completeness():
    """⑤ FE-02 全域归零臂：写面 14 钮逐一在防抖集（trade setBusy busy 形/
    其余直 true 形皆认）——卷 06「余量在册」四面清零判定；撤任一 ⇒ 本臂红。"""
    for fname, btns in WRITE_BUTTONS.items():
        s = _src(fname)
        for b in btns:
            assert (f"{b}.disabled = true;" in s) or (f"{b}.disabled = busy;" in s), \
                f"{fname}:{b} 未入防抖集——FE-02 余量未清"
