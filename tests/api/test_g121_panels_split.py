"""G121（B219/D225）：panels.ts 拆分批棘轮——原 3300+ 行单文件 → barrel + 8 域模块。

四臂：
  ① barrel 纯转出：panels.ts 非注释/空行只含 export{...}from（零函数体/零语句）；
    main.ts import 面零改（仍 from "./panels.js"——路由键即契约延续，13 路由键不动）；
  ② 转出面双射：barrel 每名恰转出一次 ↔ 所指域模块必有其 export 定义
    （⛔ 引空 barrel——运行时炸）；
  ③ 域模块在位 + 面板渲染函数全族唯一定义：8 模块存在（core 共享态 + 7 域）；
    14 个 render* 异步面板函数各恰 1 处 export 定义（⛔ 双定义/丢定义）；
  ④ 治理面：tsc emit 产物逐文件入 .gitignore（K009 枚举制——8 模块各一条）
    + barrel 行数 ≤ 40（巨石回潮守门）。
变异候选：barrel 塞逻辑 ⇒ ①红；转出名删/模块引空 ⇒ ②红；域模块删/双定义 ⇒ ③红；
  .gitignore 撤锚 ⇒ ④红；单文件合回 ⇒ ①④红。
"""

from __future__ import annotations
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"
ROOT = Path(__file__).resolve().parents[2]
MODULES = ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
           "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")   # 域序 = barrel 转出序


def _barrel() -> str:
    return (SRC / "panels.ts").read_text(encoding="utf-8")


def _family() -> str:
    return "\n".join((SRC / f).read_text(encoding="utf-8") for f in MODULES)


def test_g121_1_barrel_pure_reexport() -> None:
    """① barrel 纯转出 + main.ts import 面零改。"""
    barrel = _barrel()
    body = [ln for ln in barrel.splitlines() if ln.strip() and not ln.strip().startswith("//")]
    assert body, "barrel 转出面为空"
    for ln in body:
        assert re.fullmatch(r'export \{ [^}]+ \} from "\./panels-\w+\.js";', ln), \
            f"barrel 应纯转出（零逻辑/零语句）：{ln}"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'from "./panels.js"' in main, "main.ts import 面零改（barrel 契约——路由键即契约延续）"


def test_g121_2_export_surface_bijection() -> None:
    """② 转出面双射——barrel 每名恰一次 + 所指模块必有定义。"""
    barrel = _barrel()
    pairs = re.findall(r'export \{ ([^}]+) \} from "\./(panels-\w+)\.js";', barrel)
    assert pairs, "barrel 无转出语句"
    names: list[str] = []
    for ns, _mod in pairs:
        names.extend(x.strip() for x in ns.split(","))
    assert len(names) == len(set(names)), f"barrel 重复转出：{[n for n in names if names.count(n) > 1]}"
    for ns, mod in pairs:
        text = (SRC / f"{mod}.ts").read_text(encoding="utf-8")
        for n in (x.strip() for x in ns.split(",")):
            assert re.search(rf"export (?:async )?(?:function|const) {n}\b", text), \
                f"{mod}.ts 缺 export {n}——barrel 引空（运行时炸）"


def test_g121_3_render_functions_unique_in_family() -> None:
    """③ 域模块在位 + 14 面板渲染函数全族恰 1 处 export 定义。"""
    for f in MODULES:
        assert (SRC / f).exists(), f"域模块缺：{f}"
    fam = _family()
    for fn in ("renderOverview", "renderMarket", "renderReveal", "renderTrade", "renderAccount",
               "renderLoan", "renderAuth", "renderTeaching", "renderManual", "renderBacktest",
               "renderML", "renderSettle", "renderGameConsole", "renderHealth"):
        n = len(re.findall(rf"export async function {fn}\(", fam))
        assert n == 1, f"{fn} 应全族恰 1 处 export 定义（现状 {n}）——双定义/丢定义"


def test_g121_4_governance_gates() -> None:
    """④ .gitignore 逐文件锚（K009 枚举制）+ barrel 行数守门。"""
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for stem in ("core", "overview", "market", "trade", "me", "teach", "lab", "admin"):
        assert f"apps/web/panels-{stem}.js" in gi, f".gitignore 缺 emit 产物锚：panels-{stem}.js"
    n_lines = len(_barrel().splitlines())
    assert n_lines <= 40, f"barrel 行数 {n_lines} > 40——巨石回潮守门"
