# tests/api/test_g165_b263_nc_fe_trio.py —— G165 zcode 卷 10 NC FE 三小刀棘轮
# （B263/D269 = NC-10 ML RESULT_JSON 跨 run 残留 + NC-13 教学关进度键全季共享 +
#   NC-15 renderActive 竞态窗 curTab 漂移——三刀皆 src/emit 双锚）。
# 变异候选：删 run B 前清 ⇒ ①红；键还原裸串 ⇒ ③红；delete 还原 curTab ⇒ ④红；
#   改 src 忘 emit ⇒ ⑤红（emit 臂 local 判 ⛔ 假红——G158④ 同款）。
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_WEB = ROOT / "apps" / "web"
_SRC = _WEB / "src"


def _src(name: str) -> str:
    return (_SRC / name).read_text(encoding="utf-8")


def test_g165_1_nc10_runs_clear_result_json():
    """① NC-10：两 run 前各清 RESULT_JSON（恰 2 ⛔ 多余/遗漏）+ 每 run
    「DATA → 清 RESULT → run」顺序窗——用户代码未设 RESULT_JSON 时旧 run 值
    泄漏被当本 run 结果（run A）/ canary 假等（run B）。"""
    s = _src("panels-lab.ts")
    assert s.count('py.globals.set("RESULT_JSON", "");') == 2, \
        "两 run 前各清一处——恰 2（多清/漏清皆红）"
    i_a = s.index('py.globals.set("DATA_JSON", origJson)')
    r_a = s.index('py.globals.set("RESULT_JSON", "");', i_a)
    run_a = s.index("await py.runPythonAsync(code);", i_a)
    assert i_a < r_a < run_a, "run A 顺序窗：DATA → 清 RESULT → run"
    i_b = s.index('py.globals.set("DATA_JSON", JSON.stringify(permuteCanaryRows(dataset.rows)))')
    r_b = s.index('py.globals.set("RESULT_JSON", "");', i_b)
    run_b = s.index("await py.runPythonAsync(code);", i_b)
    assert i_b < r_b < run_b, "run B 顺序窗：DATA → 清 RESULT → run（run A 值泄漏 ⇒ canary 假等）"


def test_g165_2_nc10_empty_result_throws():
    """② NC-10 语义闭环：清后空串 ⇒ parseWeightsResult throw（!raw 闸在场）——
    残留泄漏若被吞 = 空跑假绿；本臂钉 throw 判据字面（清 → throw → 拒收，缺一即红）。"""
    s = _src("panels-lab.ts")
    assert 'if (typeof raw !== "string" || !raw) {' in s, "空/非串 RESULT_JSON throw 闸缺位"
    assert "代码未产出结果" in s, "throw 文案缺位（用户可读约定提示）"


def test_g165_3_nc13_teach_key_season_scoped():
    """③ NC-13：教学关进度键季隔离——`mt.teach.progress.${SEASON}`（panels-market
    reveal.seen 同款先例）；旧全季共享键清零——跨季误承（归档再开新季教学关全跳过）根除。"""
    s = _src("panels-teach.ts")
    assert "const TEACH_PROGRESS_KEY = `mt.teach.progress.${SEASON}`;" in s, \
        "键未带季隔离"
    assert '"mt.teach.progress"' not in s, "旧全季共享键字面残留"
    assert "localStorage.getItem(TEACH_PROGRESS_KEY)" in s, "读面未走单源常量"
    assert "localStorage.setItem(TEACH_PROGRESS_KEY" in s, "写面未走单源常量"


def test_g165_4_nc15_render_active_tab_snapshot():
    """④ NC-15：renderActive 起手快照 tab——await fn(host) 竞态窗内切页 ⇒
    curTab 漂移（delete 误删新页懒加载锁 + 旧页 wire 滞留）；体内 tabWire 三操作
    全走快照 tab ⛔ 漂移读。"""
    s = _src("main.ts")
    i = s.index("async function renderActive(rebuild = false): Promise<void> {")
    body = s[i:i + 1500]
    assert "const tab = curTab;" in body, "起手快照缺位"
    assert "document.getElementById(tab)" in body, "host 须取自快照 tab"
    assert "tabWire.get(tab)" in body, "懒加载去重须读快照 tab"
    assert "tabWire.set(tab, true);" in body, "懒加载锁须写快照 tab"
    assert "tabWire.delete(tab);" in body, "失败解锁须删快照 tab"
    assert "tabWire.delete(curTab)" not in body, "竞态漂移删新页锁——残留即红"
    assert "tabWire.get(curTab)" not in body, "竞态漂移读——残留即红"


def test_g165_5_js_products_local():
    """⑤ js 产物本臂（G158④/G126⑦ 同款 local 判）：emit 产物在场 ⇒ 三刀新字面
    已 emit（改 src 忘 tsc ⇒ 本臂红）；缺场 ⇒ 本臂不判 ⛔ 假红。"""
    for name, lit in (
        ("panels-lab.js", 'py.globals.set("RESULT_JSON", "");'),
        ("panels-teach.js", "mt.teach.progress.${"),
        ("main.js", "tabWire.delete(tab);"),
    ):
        f = _WEB / name
        if f.exists():
            t = f.read_text(encoding="utf-8")
            assert lit in t, f"{name} 缺 {lit} 字面——src 已改 emit 未随"


def test_g165_6_annotation_anchors():
    """⑥ 注记锚：三刀 B263/D269 注记串在场（抽注记不抽语义——含刀位/卷号/轴号）。"""
    assert "B263/NC-10（D269）" in _src("panels-lab.ts"), "NC-10 注记缺位"
    assert "B263/NC-13（D269）" in _src("panels-teach.ts"), "NC-13 注记缺位"
    assert "B263/NC-15（D269）" in _src("main.ts"), "NC-15 注记缺位"
