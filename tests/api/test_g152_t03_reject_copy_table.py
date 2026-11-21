"""G152（B250/T-03）：拒因翻译表棘轮——loomy-found 卷 26 未兑现首案 T-03 收口证人
（卷 19 成品弹药消费——「玩家每次被拒单都在看裸枚举」终结）。

六臂（纯源码锚/对拍——⛔ 真网络 ⛔ 真服务 ⛔ 浏览器）：
  ① 表 ⊇ 枚举恰等：kernel RejectReason 15 成员集 == copy.ts REJECT_COPY 键集
    （卷 19 尾注「服务端新增枚举时本表须随动——表 ⊇ 枚举做成证人臂」兑现）
    + REJECT_COPY/rejectCopy 导出在位；
  ② 卷 19 逐字对拍：15 行 title/why/next 与弹药包逐字一致（⛔ 自由发挥漂移）
    ——唯一文档化适配：SHORTING_DISABLED why 的「按市场画像开关」工程词剥除
    （卷 19 注记 ④ 纪律优先于表格笔误——「画像」⛔ 玩家面）；
  ③ panels-trade 消费锚：拒因卡查表渲染（title/why/next/lesson 按钮）+ 未匹配
    透传兜底分支在场（⛔ 白屏兜底）+ 旧裸枚举 join 单行形退场；
  ④ panels-teach 跳转机制锚：focusTeachLevel 导出（localStorage 焦点 + mt:goto-tab
    事件 + 已渲染直画）+ renderKnowledgeCorner 存-取-清焦点消费；
  ⑤ lesson 合法性：跳转目标 ⊆ teaching.py 现存关 + label 含实际关题（关号漂移防线）
    + 四条做空条目无 lesson（卷 19 注记 ②：新关 16/17 落地前先隐藏）+ 工程词
    ⛔ 入表（引擎/服务端/画像/闸——注记 ④）；
  ⑥ 裸码棘轮：DISPLAY_FILES 玩家面字面量 15 码归零（G097 提取法同款——注释豁免
    + 逃逸感知引号 + 模板静态块；copy.ts/types.ts ⛏ 扫描面——表本体/类型层合法）。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB_SRC = ROOT / "apps" / "web" / "src"
COPY_TS = (WEB_SRC / "copy.ts").read_text(encoding="utf-8")
TRADE_TS = (WEB_SRC / "panels-trade.ts").read_text(encoding="utf-8")
TEACH_TS = (WEB_SRC / "panels-teach.ts").read_text(encoding="utf-8")
KERNEL_TYPES = (ROOT / "packages" / "kernel" / "types.py").read_text(encoding="utf-8")
TEACHING_PY = (ROOT / "packages" / "api" / "teaching.py").read_text(encoding="utf-8")
VOL19 = (ROOT / "docs" / "loomy-found" / "19-拒因翻译表素材.md").read_text(encoding="utf-8")

# G097 同款玩家面文件集（display 层——copy.ts/types.ts 合法持有码，⛔ 入扫描面）
DISPLAY_FILES = ["panels.ts", "main.ts", "panels-core.ts", "panels-overview.ts",
                 "panels-market.ts", "panels-trade.ts", "panels-me.ts", "panels-teach.ts",
                 "panels-lab.ts", "panels-admin.ts"]


def _kernel_reject_members() -> set[str]:
    """kernel/types.py RejectReason 枚举成员集（class 块内 `NAME = "NAME"` 形）。"""
    block = re.search(r"class RejectReason\(str, Enum\):(.*?)(?:\n\n\n|\n@|\Z)", KERNEL_TYPES, re.S)
    assert block, "RejectReason 类块未定位"
    return set(re.findall(r'^\s{4}([A-Z][A-Z0-9_]*) = "', block.group(1), re.M))


def _copy_entries() -> dict[str, dict[str, str]]:
    """copy.ts REJECT_COPY 表解析——{code: {title,why,next,lesson_level,lesson_label}}。

    提取法：条目块 `"CODE": {` 起 `},`/`},`（无 lesson 条目）止；字段值反转义
    （\\" → "，\\\\ → \\——卷 19 含 ASCII 引号两条：LIMIT_DOWN_NO_FILL.next /
    LOT_SIZE.title）。
    """
    table = re.search(r"export const REJECT_COPY: Record<string, RejectCopy> = \{(.*?)\n\};", COPY_TS, re.S)
    assert table, "REJECT_COPY 表未定位"
    out: dict[str, dict[str, str]] = {}
    for m in re.finditer(r'^\s{2}"([A-Z][A-Z0-9_]*)": \{\n(.*?)^\s{2}\},?$', table.group(1), re.S | re.M):
        code, body = m.group(1), m.group(2)

        def field(name: str) -> str:
            fm = re.search(rf'{name}: "((?:[^"\\]|\\.)*)",', body)
            assert fm, f"{code} 缺 {name} 字段"
            return fm.group(1).replace('\\"', '"').replace("\\\\", "\\")

        entry: dict[str, str] = {"title": field("title"), "why": field("why"), "next": field("next")}
        lm = re.search(r'lesson: \{ level: (\d+), label: "([^"]+)" \}', body)
        if lm:
            entry["lesson_level"] = lm.group(1)
            entry["lesson_label"] = lm.group(2)
        out[code] = entry
    return out


def _vol19_rows() -> list[tuple[str, str, str, str]]:
    """卷 19 弹药表 15 行——(code, title, why, next) 逐字（lesson 列含积压注记 ⛏ 对拍）。"""
    rows: list[tuple[str, str, str, str]] = []
    for line in VOL19.splitlines():
        m = re.match(r"^\|\s*\d+\s*\|\s*`([A-Z][A-Z0-9_]*)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3), m.group(4)))
    return rows


def _teaching_titles() -> dict[int, str]:
    """teaching.py _LEVELS 关题映射（level→title——块限定：成就/示例舆情 ⛏ 计入；
    B252/T-01 后 17 关——显式关号解析 ⛏ 位置推导）。"""
    block = re.search(r"^_LEVELS: dict\[int, dict\] = \{\n(.*?)^\}", TEACHING_PY, re.S | re.M)
    assert block, "_LEVELS 块未定位"
    titles = {int(no): t for no, t in re.findall(
        r'^    (\d+): \{[^}]*?"title": "([^"]+)"', block.group(1), re.M)}
    assert len(titles) == 17, f"teaching 关题数意外: {len(titles)}"
    return titles


def _display_literals() -> list[tuple[str, str]]:
    """(file, literal)——G097 提取法同款（注释行豁免 + 逃逸感知引号 + 模板静态块）。"""
    out: list[tuple[str, str]] = []
    for fname in DISPLAY_FILES:
        text = (WEB_SRC / fname).read_text(encoding="utf-8")
        for line in text.splitlines():
            t = line.strip()
            if t.startswith("//") or t.startswith("*") or t.startswith("/*"):
                continue
            for m in re.finditer(r'"(?:[^"\\\n]|\\.)*"', line):
                out.append((fname, m.group(0)[1:-1]))
            for m in re.finditer(r"'(?:[^'\\\n]|\\.)*'", line):
                out.append((fname, m.group(0)[1:-1]))
            for m in re.finditer(r"`(?:[^`\\]|\\.)*`", line):
                tpl = m.group(0)[1:-1]
                for chunk in re.split(r"\$\{[^`}]*\}", tpl):
                    out.append((fname, chunk))
    return out


def test_g152_1_table_covers_enum_exactly() -> None:
    """① 表 ⊇ 枚举恰等（卷 19 尾注证人臂）+ 导出在位。"""
    members = _kernel_reject_members()
    entries = _copy_entries()
    assert len(members) == 15, f"kernel 枚举数意外: {sorted(members)}"
    assert set(entries) == members, (
        f"表-枚举漂移：缺 {sorted(members - set(entries))} / 多 {sorted(set(entries) - members)}")
    assert "export const REJECT_COPY: Record<string, RejectCopy>" in COPY_TS
    assert "export function rejectCopy(reason: string): RejectCopy | undefined" in COPY_TS
    assert "return REJECT_COPY[reason];" in COPY_TS   # 未匹配 ⇒ undefined（⛔ 白屏兜底语义）


def test_g152_2_verbatim_vs_volume19() -> None:
    """② 卷 19 逐字对拍（唯一文档化适配：SHORTING_DISABLED why 剥「画像」工程词）。"""
    rows = _vol19_rows()
    entries = _copy_entries()
    assert len(rows) == 15, f"卷 19 表行数意外: {len(rows)}"
    for code, title, why, next_ in rows:
        e = entries[code]
        assert e["title"] == title, f"{code} title 漂移: {e['title']!r} ≠ {title!r}"
        assert e["next"] == next_, f"{code} next 漂移: {e['next']!r} ≠ {next_!r}"
        if code == "SHORTING_DISABLED":
            # 注记 ④ 适配：原 why「融券功能按市场画像开关——…」——「画像」为工程词
            # ⛔ 玩家面，改「融券不是每个盘都开」+ 尾段逐字维持。
            assert e["why"] == "融券不是每个盘都开——当前这个盘（造境盘/面具盘）没有券源可借。", \
                f"{code} why 适配形漂移: {e['why']!r}"
        else:
            assert e["why"] == why, f"{code} why 漂移: {e['why']!r} ≠ {why!r}"


def test_g152_3_trade_receipt_consumption() -> None:
    """③ panels-trade 消费锚：查表渲染 + lesson 按钮 + 透传兜底 + 旧裸枚举形退场。"""
    assert 'import { errText, rejectCopy } from "./copy.js";' in TRADE_TS
    assert 'import { focusTeachLevel } from "./panels-teach.js";' in TRADE_TS
    assert "const c = rejectCopy(x.reason);" in TRADE_TS
    assert "拒单：${c.title}（×${qty}）" in TRADE_TS
    assert "为什么：${c.why}" in TRADE_TS
    assert "下一步：${c.next}" in TRADE_TS
    assert "去上课 → ${c.lesson.label}" in TRADE_TS
    assert "focusTeachLevel(c.lesson!.level)" in TRADE_TS
    # ⛔ 白屏兜底：未匹配码保持现状透传（服务端新枚举而表未随动 ⇒ 玩家仍见原始码）
    assert "拒单：${x.reason} ×${qty}" in TRADE_TS
    # 旧裸枚举 join 单行形退场（B250 前唯一形——裸枚举上屏原伤）
    assert "${x.reason} ×${fmt.int(x.attempted_qty)}" not in TRADE_TS
    assert "r.rejects.map(x =>" not in TRADE_TS


def test_g152_4_teach_jump_mechanism() -> None:
    """④ panels-teach 跳转机制锚：focusTeachLevel 三件套 + 焦点存-取-清消费。"""
    assert 'const TEACH_FOCUS_KEY = "mt.teach.focus";' in TEACH_TS
    assert "export function focusTeachLevel(level: number): void" in TEACH_TS
    assert "localStorage.setItem(TEACH_FOCUS_KEY, String(level))" in TEACH_TS
    assert 'window.dispatchEvent(new CustomEvent("mt:goto-tab", { detail: { panel: "p-teach" } }));' in TEACH_TS
    # 已渲染直画（懒加载面板重访不重渲染——goto-tab 单发不足）
    assert "if (cornerHost && cornerRender) void cornerRender(cornerHost);" in TEACH_TS
    assert "cornerHost = cbox;" in TEACH_TS
    assert "cornerRender = renderKnowledgeCorner;" in TEACH_TS
    # renderKnowledgeCorner 焦点消费：存-取-清 + 目标关在场校验（跳转优先于顺序缺省）
    assert "localStorage.getItem(TEACH_FOCUS_KEY)" in TEACH_TS
    assert "localStorage.removeItem(TEACH_FOCUS_KEY)" in TEACH_TS
    assert "levels.some(l => l.level === focus)" in TEACH_TS


def test_g152_5_lesson_targets_and_discipline() -> None:
    """⑤ lesson 合法性：目标 ⊆ 现存关 + label 含实际关题 + 融券四条解封指向（B252 随动）
    + 工程词 ⛔ 入表。"""
    entries = _copy_entries()
    titles = _teaching_titles()
    with_lesson = {c: e for c, e in entries.items() if "lesson_level" in e}
    assert len(with_lesson) == 12, f"有 lesson 条目数意外: {sorted(with_lesson)}"
    for code, e in with_lesson.items():
        level = int(e["lesson_level"])
        assert level in titles, f"{code} lesson 指向不存在的关 {level}（关号漂移）"
        assert titles[level] in e["lesson_label"], \
            f"{code} lesson label 不含实际关题「{titles[level]}」: {e['lesson_label']!r}"
    # B252/T-01 兑现：新关 16/17 落地 ⇒ 融券四条解封（卷 19 注记 ② 原隐藏态退场
    # ——卷 20 §五互指：SHORTING_DISABLED/BORROW/SHORT→16，INSUFFICIENT_MARGIN→17）
    expect = {"SHORTING_DISABLED": 16, "INSUFFICIENT_SHORT": 16,
              "INSUFFICIENT_MARGIN": 17, "INSUFFICIENT_BORROW": 16}
    for code, lv in expect.items():
        assert "lesson_level" in entries[code], f"{code} 应有 lesson（关 16/17 已落地）"
        assert int(entries[code]["lesson_level"]) == lv, \
            f"{code} lesson 应指关 {lv}: {entries[code]['lesson_level']}"
    # 注记 ④：工程词 ⛔ 入表（引擎/服务端/画像/闸——工程面留代码注释）
    for code, e in entries.items():
        for field in ("title", "why", "next"):
            for word in ("引擎", "服务端", "画像", "闸"):
                assert word not in e[field], f"{code}.{field} 工程词「{word}」入表"


def test_g152_6_raw_code_ratchet_zero() -> None:
    """⑥ 裸码棘轮：DISPLAY_FILES 玩家面字面量 15 码归零（表本体/类型层 ⛏ 扫描面）。"""
    codes = _kernel_reject_members()
    hits: list[str] = []
    for fname, lit in _display_literals():
        for code in codes:
            if code in lit:
                hits.append(f"{fname}: {code} in {lit[:60]!r}")
    assert not hits, "玩家面裸枚举字面量残留:\n" + "\n".join(hits)
