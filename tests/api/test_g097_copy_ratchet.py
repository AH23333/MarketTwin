"""G097（B192/D197）：玩家文案层棘轮——loomy-found 卷 05（LF-文案-01/02/03/06）
+ 卷 11 深审 1 号建议的闸门化收口证人。

卷 05 小结原话：「建议新增 src/copy.ts（玩家文案唯一出处）+ 一条闸门证人（玩家面
字符串 ⛔ 出现 ⛔/幂等/定版/字段名正则）——延续项目闸门治理长项」。

四臂：
  ① String(e) 直显 = 0：panels.ts + main.ts 全文 `String(e)` 计数 = 0
    （errText()（src/copy.ts）为玩家面错误显示唯一出口——异常转储终结）；
  ② 禁词字面量 = 0：四 ts 文件字符串字面量（双/单引号 + 模板静态块）内
    治理词/内部编号/⛔ 记号/裸字段名 = 0（注释行豁免——治理面留代码注释）；
  ③ 文案层接线在位：panels/main 均 import errText，copy.ts 导出 errText；
  ④ 降级诚实锚在位：copy.ts 按码映射（401/403/404/503/0）+ cut() 截断兜底。

提取法（逃逸感知——_g097_dry.mjs 预演的 `", text: s.opened_at ??"` 跨引号
误报免疫）：行内双/单引号字面量用 `"(?:[^"\\\n]|\\.)*"` 转义感知正则（⛔
跨字面量吞代码）；模板字面量取 `` `(?:[^`\\]|\\.)*` `` 后按 ${...} 切静态块
（插值代码 ⛔ 扫——B192 嗅探锚 `仅定版后可读` 即静态块）。
"""

from __future__ import annotations

import re
from pathlib import Path

WEB_SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"
FILES = ["panels.ts", "main.ts", "api.ts", "copy.ts", "spotlight.ts",   # B199：spotlight 上屏面入棘轮
         "panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
         "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts"]   # B219/D225：拆分域模块入棘轮
DISPLAY_FILES = ["panels.ts", "main.ts",
                 "panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                 "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts"]

# 禁词表（字面量内容级——治理词 ⛔ 玩家面；卷 05 LF-文案-01/02/03 + 卷 11 回潮注记）
BANNED_SUB = [
    "幂等", "⛔", "account_states", "RUNNING 视图", "契约无",
    "sessionStorage", "localStorage", "Decimal 字符串", "红臂", "棘轮",
    "闸门", "opened_at", "archived_at", "settled_at",
    "跑数据管道",   # B227/G-09：运维话术 ⛔ 玩家面（玩家语 = 开赛生成行情）
]
BANNED_RE = [re.compile(r"[DBGKQE]\d{3}"),   # 账本内部编号（D103 类）⛔ 上屏
             # B227/G-09 升级：括号内技术词括注 ⛔ 上屏——（服务端重算/现读/缓存/记账/原样/权威…）
             # 权威口径人话化 = 平台/官方（玩家不知道也不需要知道「服务端」是什么机器）。
             re.compile(r"（服务端[^）]*(?:重算|现读|缓存|记账|原样|权威)[^）]*）")]


def _extract() -> list[tuple[str, int, str]]:
    """(file, line, literal) —— 注释行豁免 + 逃逸感知引号 + 模板静态块。"""
    out: list[tuple[str, int, str]] = []
    for fname in FILES:
        text = (WEB_SRC / fname).read_text(encoding="utf-8")
        for i, line in enumerate(text.splitlines(), 1):
            t = line.strip()
            if t.startswith("//") or t.startswith("*") or t.startswith("/*"):
                continue
            for m in re.finditer(r'"(?:[^"\\\n]|\\.)*"', line):
                out.append((fname, i, m.group(0)[1:-1]))
            for m in re.finditer(r"'(?:[^'\\\n]|\\.)*'", line):
                out.append((fname, i, m.group(0)[1:-1]))
            for m in re.finditer(r"`(?:[^`\\]|\\.)*`", line):
                tpl = m.group(0)[1:-1]
                for chunk in re.split(r"\$\{[^`}]*\}", tpl):
                    out.append((fname, i, chunk))
    return out


def test_g097_1_string_e_display_zero() -> None:
    """① String(e) 直显 = 0（panels/main——errText 唯一出口棘轮）。"""
    for fname in DISPLAY_FILES:
        text = (WEB_SRC / fname).read_text(encoding="utf-8")
        hits = [i + 1 for i, line in enumerate(text.splitlines())
                if "String(e)" in line]
        assert not hits, f"{fname} 残留 String(e) 直显 @行{hits}（改走 errText）"


def test_g097_2_banned_literals_zero() -> None:
    """② 玩家面禁词字面量 = 0（治理词/内部编号/⛔/裸字段名）。"""
    bad: list[str] = []
    for fname, line, lit in _extract():
        if not lit.strip():
            continue
        for w in BANNED_SUB:
            if w in lit:
                bad.append(f"{fname}:{line} [{w}] {lit[:60]}")
        for rex in BANNED_RE:
            if rex.search(lit):
                bad.append(f"{fname}:{line} [RE {rex.pattern}] {lit[:60]}")
    assert not bad, "禁词字面量残留（玩家面文案改走 copy.ts / 人话）：\n" + "\n".join(bad)


def test_g097_3_copy_layer_wired() -> None:
    """③ 文案层接线在位：用到 errText 的显示文件必 import + copy.ts 导出（B219 拆分随动——模块级接线义务）。"""
    for fname in DISPLAY_FILES:
        text = (WEB_SRC / fname).read_text(encoding="utf-8")
        if "errText(" not in text:
            continue   # 零错误显示路径的文件可零调用（接线义务 = 用到必接）
        assert 'from "./copy.js"' in text, f"{fname} 缺 errText import（文案层断链）"
    main = (WEB_SRC / "main.ts").read_text(encoding="utf-8")
    assert "errText(" in main, "main.ts errText 未调用"
    cts = (WEB_SRC / "copy.ts").read_text(encoding="utf-8")
    assert "export function errText" in cts, "copy.ts 缺 errText 导出"


def test_g097_4_errtext_fallback_arms() -> None:
    """④ 按码映射 + 截断兜底在位（401/403/404/503/0 五臂 + cut 90）。"""
    cts = (WEB_SRC / "copy.ts").read_text(encoding="utf-8")
    for arm in ("case 401:", "case 403:", "case 404:", "case 503:", "case 0:"):
        assert arm in cts, f"copy.ts 缺 {arm} 映射臂"
    assert "function cut(" in cts and "slice(0, 90)" in cts, "copy.ts 缺 cut() 截断兜底"
