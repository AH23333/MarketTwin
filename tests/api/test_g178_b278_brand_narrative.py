# tests/api/test_g178_b278_brand_narrative.py —— G178
# B278/D282（W5/LF-文案-05 品牌叙事）：B276 help 链接解决了「怎么玩」，开局页仍缺
# 「这是什么游戏/为什么值得玩」——首屏只有标题 + 操作按钮，品牌叙事为零（B275
# 走查观察项：新访客三秒内答不出「这游戏量什么」）。主刀：开局页一句话定位
# （entry-tag 重写——「放榜那天，量出你的收益是真本事还是运气」）+ 三卖点卡
# （entry-points：真实行情/盲盘考试/赛季档案——文案全部对齐已验证事实：真历史
# 标的、盲盘结算才揭晓、入季领 100 万 + 名次/段位/奖牌）。
# 判据四臂：① main.ts 源码锚（定位句 + 三卡文案 + 挂载 + 游客主按钮单绿不破）
# ② 叙事序锚（tag → 卖点卡 → help 链接 → CTA——DOM 序即阅读序）③ styles.css
# 锚（.entry-points 五类 + .entry-cta/.entry-help 原样式零漂移）④ js 产物
# local 臂（main.js——entryGate 归属 main.ts 编译，缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA main.ts 撤 box.append
# (points) ⇒ ①②红；MB styles.css 撤 .entry-points 块 ⇒ ③红；MC entry-tag 定位
# 句回旧文案（撤「真本事还是运气」）⇒ ①红；MD tsc emit 不跑 ⇒ ④skip（local 臂
# 语义 ⛔ CI 假红）。
# B279/W12 随动：定位句后半段「先玩后注册，随时保留战绩」→「先玩后注册：公共
# 演示账户试玩，建档后战绩归你」（游客战绩不转移——承诺诚实化，W12 主刀面）；
# 游客按钮「演示账户」→「公共演示账户」（共享语义统一）——①②④锚随动，语义不变。
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
STYLES = ROOT / "apps" / "web" / "styles.css"
MAINJS = ROOT / "apps" / "web" / "main.js"

POSITIONING = "真实 · 合成 · 盲盘三盘对照——放榜那天，量出你的收益是真本事还是运气；先玩后注册：公共演示账户试玩，建档后战绩归你"


def test_g178_1_entry_source_anchor() -> None:
    """① main.ts 源码锚：定位句 + 三卖点卡文案 + entry-points 挂载 + 主按钮单绿不破。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    # 一句话定位（B278/W5——「为何玩」先于操作项）
    assert POSITIONING in main, "开局页定位句（放榜见真章叙事）"
    # 三卖点卡：结构与文案（entry-points 容器 + 三卡逐枚）
    assert 'el("div", { className: "entry-points" })' in main, "entry-points 容器创建"
    assert "{ ico: \"🏛\", k: \"真实行情\"" in main, "卖点卡①真实行情"
    assert "{ ico: \"🎲\", k: \"盲盘考试\"" in main, "卖点卡②盲盘考试"
    assert "{ ico: \"🏆\", k: \"赛季档案\"" in main, "卖点卡③赛季档案"
    for frag in (
        "A 股 + 美股真实历史价格——费用、涨跌停、除权都算数",
        "没见过的行情才是考题——放榜才揭晓它的真面目",
        "入季领 100 万初始资金，放榜定名次/段位/奖牌，战绩跨季累积",
    ):
        assert frag in main, f"卖点卡文案在场：{frag[:12]}…"
    assert "box.append(points);" in main, "卖点卡挂载（⛔ 创建不入树 = 白写）"
    # 先玩后注册承诺保留（D191 不翻案——B279 诚实化形态）+ 游客主按钮单绿（W6/B208 不破）
    assert "先玩后注册：公共演示账户试玩，建档后战绩归你" in main
    assert 'el("button", { className: "btn btn-accent entry-cta", text: "游客直接玩（公共演示账户）" })' in main


def test_g178_2_narrative_order_anchor() -> None:
    """② 叙事序锚：定位句 → 卖点卡 → help 链接 → 游客 CTA（DOM 序即阅读序）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    i_tag = main.index(POSITIONING)
    i_points = main.index('el("div", { className: "entry-points" })')
    i_help = main.index("❓ 这游戏怎么玩？——玩法与模式说明")
    i_cta = main.index("游客直接玩（公共演示账户）")
    assert i_tag < i_points < i_help < i_cta, \
        "叙事序：定位（为何玩）→ 卖点（玩什么）→ help（怎么玩）→ CTA（开始玩）"


def test_g178_3_styles_anchor() -> None:
    """③ styles.css 锚：三卖点卡五类样式 + 开局页原样式零漂移。"""
    css = STYLES.read_text(encoding="utf-8")
    for cls in (".entry-points", ".entry-point ", ".entry-point-ico", ".entry-point-k", ".entry-point-d"):
        assert cls in css, f"卖点卡样式类在场：{cls.strip()}"
    # 弱于主 CTA 的视觉纪律：卖点卡 = 弱边框/弱底色（⛔ accent 抢主按钮视觉）
    pts_block = css[css.index(".entry-points"):css.index(".entry-point-d") + 400]
    assert "var(--line-1)" in pts_block and "var(--bg-1)" in pts_block, "卖点卡弱视觉（line-1 边框 + bg-1 底）"
    # 原样式零漂移（B189/B276 锚不破）
    assert ".entry-cta { display: block; width: 100%; padding: 13px 0; font-size: 16px; margin-top: 16px; }" in css
    assert "text-decoration: underline dotted;" in css, "help 链接虚线下划线弱化（B276）"


@pytest.mark.skipif(not MAINJS.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g178_4_js_product_local_arm() -> None:
    """④ js 产物 local 臂：main.js 含定位句 + 三卖点卡文案（entryGate 编译归属）。"""
    js = MAINJS.read_text(encoding="utf-8")
    assert "放榜那天，量出你的收益是真本事还是运气" in js, "定位句编译在场"
    for frag in ("真实行情", "盲盘考试", "赛季档案"):
        assert frag in js, f"卖点卡编译在场：{frag}"
