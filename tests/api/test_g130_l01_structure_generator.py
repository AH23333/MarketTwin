"""G130（B228/卷13 L-01）：T1 策略工作台「结构生成器」——名实不符收口。

拍板链：卷 13 L-01「承诺积木、交付 JSON textarea」——用户拍板③「结构生成器单独批」
（退一步修法：下拉选算子 → 自动填树 + 帮助面「积木」措辞改实——⛔ 宣传超前于实现）。

六臂：
  ① 生成器 UI 在位：GEN_OPS 六信号算子（ops ⊆ OPS_REF 白名单）+ 下拉/参数/k/rp 控件
    + 「生成并填入」按钮 + 切换算子 syncGen（参数禁用 + 缺省回填）；
  ② 生成树合法形态：CLOSE_NODE 三键原子 + top_k 根（k/rebalance_period）+ paramKey
    参数注入 + 正整数闸（k/rp/param 三面）+ JSON.stringify(tree, null, 2) 缩进可读；
  ③ 帮助面措辞改实：helpHTML「结构生成器」新措辞在位 + 「白名单积木」旧宣传 = 0；
  ④ 面板副题对齐：「结构生成器搭树回测」在位 + 「积木回测：」旧副题 = 0；
  ⑤ 旧路径不破：示例树按钮 + SAMPLE_DSL + JSON 校验提示 + 拒面四态 404 解译
    + OPS_REF 15 算子注册表（生成器是增量，高级编辑/注册表路径原样）；
  ⑥ js 本臂：emit 产物在场 ⇒ 新字面在产物（src 改忘 emit ⇒ 假同步——G125③ 族）。

变异候选：撤 GEN_OPS 任一算子 ⇒ ①红；生成树换手拼 JSON 串 ⇒ ②红；帮助面回「积木」⇒ ③红；
副题回「积木回测」⇒ ④红；撤示例树/注册表 ⇒ ⑤红；改 src 忘 emit ⇒ ⑥红。
"""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web"
SRC = WEB / "src"


def _read(fname: str) -> str:
    return (SRC / fname).read_text(encoding="utf-8")


def test_g130_1_generator_ui() -> None:
    """① 生成器 UI 在位——六算子下拉 + 控件 + 按钮字面 + syncGen 切换逻辑。"""
    lab = _read("panels-lab.ts")
    # 六信号算子（ops ⊆ 算子注册表 OPS_REF 白名单——双源同册）
    for op in ("returns", "sma", "ema", "stdev", "cs_rank", "close"):
        assert f'op: "{op}"' in lab, f"GEN_OPS 缺算子 {op}"
        assert f'["{op}",' in lab, f"{op} 不在 OPS_REF 注册表（生成器与注册表双源漂移）"
    assert 'text: "结构生成器（下拉选算子，自动搭树）"' in lab, "生成器卡题头"
    assert '"aria-label": "选信号算子"' in lab, "算子下拉 aria 标签"
    assert '"aria-label": "算子参数"' in lab, "参数输入 aria 标签"
    assert '"aria-label": "持仓数 k"' in lab, "k 输入 aria 标签"
    assert '"aria-label": "调仓间隔"' in lab, "rp 输入 aria 标签"
    assert 'text: "生成并填入", className: "btn"' in lab, "生成按钮字面"
    # 切换算子：无参算子禁用参数框 + 缺省回填（参数语义随算子变）
    assert "paramIn.disabled = !g.paramKey;" in lab, "无参算子参数框禁用"
    assert "paramIn.value = g.paramDefault;" in lab, "切换算子回缺省"


def test_g130_2_generated_tree_shape() -> None:
    """② 生成树合法形态——三键原子 + top_k 根 + 参数注入 + 正整数闸。"""
    lab = _read("panels-lab.ts")
    assert "const CLOSE_NODE: DslNode = { op: \"close\", args: [], params: {} };" in lab, \
        "close 叶节点三键原子（生成树唯一叶子）"
    assert "const tree: DslNode = { op: \"top_k\", args: [signal], params: { k, rebalance_period: rp } };" in lab, \
        "根恒 top_k（k/rebalance_period 参数面）"
    assert "params[g.paramKey] = p;" in lab, "算子参数键注入（n/span 按算子键名）"
    assert "JSON.stringify(tree, null, 2)" in lab, "生成树缩进可读（⛔ 手拼 JSON 串）"
    # 正整数闸三面（k / rp / 算子参数——非整数或 <1 拒生成）
    assert 'if (!Number.isInteger(k) || k < 1)' in lab, "k 正整数闸"
    assert 'if (!Number.isInteger(rp) || rp < 1)' in lab, "rp 正整数闸"
    assert "if (!Number.isInteger(p) || p < 1)" in lab, "算子参数正整数闸"


def test_g130_3_help_copy_aligned() -> None:
    """③ 帮助面措辞改实——「结构生成器」在位 + 「白名单积木」旧宣传 = 0。"""
    admin = _read("panels-admin.ts")
    assert "下拉选算子自动搭树（结构生成器）一键回测" in admin, "帮助面新措辞（承诺对齐交付）"
    assert "白名单积木" not in admin, "帮助面旧宣传残留（⛔ 宣传超前于实现复辟）"


def test_g130_4_panel_subtitle() -> None:
    """④ 面板副题对齐——生成器为主路径 + 旧「积木回测」副题 = 0。"""
    lab = _read("panels-lab.ts")
    assert "结构生成器搭树回测：下拉选算子自动生成策略树" in lab, "副题新措辞（生成器主路径）"
    assert "积木回测：" not in lab, "旧副题「积木回测：」残留（名实不符主账 ⛔ 复辟）"


def test_g130_5_advanced_path_intact() -> None:
    """⑤ 旧路径不破——示例树 + JSON 校验 + 拒面解译 + 15 算子注册表原样。"""
    lab = _read("panels-lab.ts")
    assert 'text: "填入示例树（动量 top_k）"' in lab, "示例树按钮保留（生成器为增量 ⛔ 取代高级路径）"
    assert "const SAMPLE_DSL: string = [" in lab, "示例树常量在位"
    assert '"编辑器内容不是合法 JSON——请先修正"' in lab, "JSON 合法性校验提示保留"
    assert "SYNTH 快照不可得——前置未跑" in lab, "拒面 404 解译保留（卷 13 L-04 表扬面）"
    assert 'el("h2", { text: "算子注册表" })' in lab, "15 算子注册表在位"
    assert "根必须 top_k" in lab, "根算子约束注记保留"


def test_g130_6_js_products_local() -> None:
    """⑥ emit 产物在场 ⇒ 新字面在产物（src↔js 假同步防线——G125③ 族）。"""
    checks = [
        ("panels-lab.js", "结构生成器（下拉选算子，自动搭树）"),
        ("panels-lab.js", "生成并填入"),
        ("panels-lab.js", "top_k"),
        ("panels-admin.js", "结构生成器"),
    ]
    if not all((WEB / f).exists() for f, _ in checks):
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红）
    for fname, lit in checks:
        assert lit in (WEB / fname).read_text(encoding="utf-8"), \
            f"{fname} 缺新字面「{lit}」——src 改后忘 emit（假同步）"
