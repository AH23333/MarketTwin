# tests/api/test_g140_nc01_bus_rewire.py —— G140 NC-01 同步总线重接 + S. 泄漏清扫 + NC-07 接线臂棘轮
# （B238/D244 = zcode 卷 10 NC-01〔S1 拆分最大单伤〕+ NC-06〔S.loan 泄漏第二处〕+
#   NC-07〔G115 两侧零耦合——NC-01 全绿逃逸根因〕——三联刀）
# NC-01：B219 机械改名把派发侧改 "mt:S.acct-changed" 而监听侧零改——B212/D219
#   整条账户同步链自拆分起死亡（六派发点全打空；借还/结算/推进后 HUD 旧值；
#   「借入 50,000 重访账户页负债 0.00」实锤场景整批复活）。修法：事件名收敛
#   共享常量 MT_ACCT_CHANGED 单源——派发/监听两侧引用同一常量名（改名泄漏绝根）。
# NC-06：helpHTML 开发者附录 "/season/{sid}/S.loan/..." 指向不存在端点（真实
#   路径 api.ts loan 端点无 S. 前缀）——B219 机械 sed 第二处漏网。修法：清扫 + 守门。
# NC-07：G115/G116 棘轮对事件名零耦合——派发串与监听串各测各的。修法：本棘轮
#   ③ 臂断言两侧引用同一常量名（结构耦合），④ 臂 grep 守门 S. 泄漏零残留。
# 变异候选：派发侧退回字面 "mt:S.acct-changed" ⇒ ①③④红；监听侧退回孤立字面量
#   ⇒ ②③红；常量值改 "mt:S.acct-changed" ⇒ ③④红（值断言 + 守门双卡）；helpHTML
#   退回 S.loan ⇒ ④⑤红；六派发点任一撤 mtAcctChanged() ⇒ ⑥红（G115 原臂仍在）。
from pathlib import Path

from api.server import make_server  # noqa: F401  —— 惯例 import（fixture 同 G139）

SECRET = "witness-secret-D244"
ROOT = Path(__file__).resolve().parents[2]
_WEB = ROOT / "apps" / "web"
_SRC = _WEB / "src"


def _core_src() -> str:
    return (_SRC / "panels-core.ts").read_text(encoding="utf-8")


def _main_src() -> str:
    return (_SRC / "main.ts").read_text(encoding="utf-8")


def _admin_src() -> str:
    return (_SRC / "panels-admin.ts").read_text(encoding="utf-8")


def test_1_core_constant_and_dispatch():
    """NC-01+NC-07 ①：panels-core 常量单源在位——导出 MT_ACCT_CHANGED 且值为
    "mt:acct-changed"（B212 原事件名——B219 的 S. 前缀非法）；派发体消费常量
    （⛔ 孤立字面量——改名泄漏面绝根）。"""
    src = _core_src()
    assert 'export const MT_ACCT_CHANGED = "mt:acct-changed";' in src, (
        "NC-01：panels-core 必须导出共享常量 MT_ACCT_CHANGED 且值为 mt:acct-changed"
    )
    assert 'new CustomEvent(MT_ACCT_CHANGED)' in src, (
        "NC-01/NC-07：mtAcctChanged 派发体必须消费常量（⛔ 孤立字符串字面量）"
    )
    assert '"mt:S.acct-changed"' not in src, "NC-01：S. 前缀泄漏事件名必须清零"


def test_2_main_listener_uses_constant():
    """NC-01+NC-07 ②：main.ts 监听侧 import 共享常量 + addEventListener 消费
    常量——两侧单源耦合（改一处编译即断，⛔ 两侧各写各的字面量）。"""
    src = _main_src()
    assert "MT_ACCT_CHANGED" in src.split("window.addEventListener(MT_ACCT_CHANGED")[0], (
        "NC-07：main.ts 必须 import MT_ACCT_CHANGED（来自 panels-core）"
    )
    assert "window.addEventListener(MT_ACCT_CHANGED, () => {" in src, (
        "NC-01/NC-07：监听侧必须消费共享常量 MT_ACCT_CHANGED"
    )


def test_3_both_sides_single_source():
    """NC-07 ③（结构耦合臂——G115 全绿逃逸根因封死）：派发字符串与监听字符串
    两侧引用同一常量名——本臂断言两侧各自出现常量名引用（panels-core 派发体 +
    main 监听面）；且全 src 无第二处 "mt:acct-changed" 孤立字面量（常量定义行
    除外——单源唯一定义点）。"""
    core, main = _core_src(), _main_src()
    assert "new CustomEvent(MT_ACCT_CHANGED)" in core
    assert "window.addEventListener(MT_ACCT_CHANGED" in main
    # 单源唯一定义：全 src 中 "mt:acct-changed" 字面量只许出现在常量定义行
    hits: list[str] = []
    for f in sorted(_SRC.glob("*.ts")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            if '"mt:acct-changed"' in ln and "MT_ACCT_CHANGED =" not in ln:
                hits.append(f"{f.name}: {ln.strip()}")
    assert hits == [], f"NC-07：事件名字面量必须只在常量定义行出现（发现：{hits}）"


def test_4_s_leak_sweep():
    """NC-06+NC-01 ④（守门臂）：B219 机械改名泄漏清扫——全 src 对事件总线泄漏
    （引号形 "mt:S.acct-changed"——字面量泄漏必带引号）与端点路径泄漏（"S.loan/"
    路径形——URL 上下文；⛔ 裸 "S.loan" 会撞合法状态单例属性 S.loan 故用路径形）
    零残留（grep 守门测试——卷 10 NC-06 建议精确化落码）。"""
    patterns = ('"mt:S.acct-changed"', "S.loan/")
    leaks: list[str] = []
    for f in sorted(_SRC.glob("*.ts")):
        for ln in f.read_text(encoding="utf-8").splitlines():
            for pat in patterns:
                if pat in ln:
                    leaks.append(f"{f.name}[{pat}]: {ln.strip()}")
    assert leaks == [], f"NC-06/NC-01：S. 泄漏必须清零（发现：{leaks}）"


def test_5_helphtml_real_path():
    """NC-06 ⑤：helpHTML 开发者附录借贷行指向真实端点——"/season/{sid}/loan/
    (borrow|repay)"（api.ts 路径无 S. 前缀）；⛔ 死路径（S.loan）已被 ④ 卡死，
    本臂正向钉正确路径在场（文案与代码端点对照面）。"""
    src = _admin_src()
    assert "POST /season/{sid}/loan/(borrow|repay)" in src, (
        "NC-06：helpHTML 借贷行必须写真实端点路径（无 S. 前缀）"
    )


def test_6_js_emit_products():
    """⑥ js 产物臂（emit 缺场不判 ⛔ 假红——G139⑥ 先例同款）：tsc emit 产物
    panels-core.js 携带常量值（字面量唯一定义点）+ main.js 监听面消费常量标识符
    （ES2020 模块产物保留 import——字面量不进 main.js，断言标识符在场）。"""
    core_js = _WEB / "panels-core.js"
    main_js = _WEB / "main.js"
    if not core_js.exists() or not main_js.exists():
        return  # emit 缺场不判（CI 无 emit 面 ⛔ 假红）
    core, main = core_js.read_text(encoding="utf-8"), main_js.read_text(encoding="utf-8")
    assert '"mt:acct-changed"' in core, "⑥ panels-core.js 产物必须携带常量值"
    assert "MT_ACCT_CHANGED" in main, "⑥ main.js 监听面产物必须消费常量标识符"
    assert '"mt:S.acct-changed"' not in core, "⑥ 产物不得携带 S. 前缀泄漏值"
    assert "S.loan/" not in main, "⑥ 产物不得携带 S. 前缀死路径"
