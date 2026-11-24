# tests/api/test_g169_b269_p1_trio.py —— G169
# B269 P1 三刀棘轮（B267 走查发现池 P1×3——04 队列区 B268 建队条序二）：
# ① 速览/点选行陈旧标记——停牌或数据滞后标的（920305 停牌近 4 月）涨跌榜高悬
#   无标记，新玩家按引导点选首单必拒；修法 = 标的最新 bar 落后全盘最新日
#   > 10 自然日（LF3-04 同阈值）⇒ 行内「止于 YYYY-MM-DD」badge + 选中提示拒单预警
#   （⛔ 前端拦截下单——服务端 D103 权威校验兜底维持；全日期 ⛔ 跨年歧义——
#   「12-31」读似近期——首版 MM-DD 形态复放咬出后升级）。
# ② 盲盘揭示 ⚠ 常态假阳——rv = 前 25 截断前缀（S2026Q4 快照调度实底 27 项），
#   原全长相等对拍 27 ≠ 25 恒 mismatch ⇒「⚠ 揭示调度与快照记录不一致——以服务端
#   为准」RUNNING 常态出现（信任侵蚀）；修法 = 前缀逐项对拍（rv ⊆ rs 按构造
#   ——长度不入场）。
# ③ 拒单后推进回执/toast 假话——买入被拒玩家推进后见「你的市价单已在下单当时
#   成交——推进只处理挂单」（事实未成交）；修法 = 两态皆真中性句（成交或拒单在
#   下单当时已定）。
# 变异候选：删 stale badge/阈值还原 ⇒ ①红；还原全长相等对拍 ⇒ ②红；还原旧断言
#   句 ⇒ ③红。
# 白盒源码/产物锚（G158④ js 产物 local 臂——skip-if-missing ⛔ 假红）。
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"


def test_g169_1_stale_marker_source_anchor():
    """① 速览/点选行陈旧标记源码锚：staleQuote 判定（maxQuoteTs 全盘最新日 +
    > 10 自然日阈值——LF3-04 同款）+ 行内 badge ×2（点选下拉行 + 速览榜行——
    全日期 ⛔ 跨年歧义）+ symHint 拒单预警 + styles .stale-badge 规则 +
    B269/P1① 批注锚。"""
    tr = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert "const maxQuoteTs = quotes.reduce((m, q) => (q.ts > m ? q.ts : m), \"\");" in tr
    assert "function staleQuote(q: LiveQuote): boolean {" in tr
    # 阈值判定与 dayPct 的 LF3-04 判定同款但锚串独立（maxQuoteTs 前缀唯一）
    assert "Date.parse(maxQuoteTs + \"T00:00:00Z\") - Date.parse(q.ts + \"T00:00:00Z\");" in tr
    assert "gap > 10 * 86400000" in tr
    # badge ×2：sym-row（点选下拉）+ mk-row（速览榜）——全日期 ⛔ 跨年歧义
    assert tr.count("`止于 ${q.ts}`") == 2
    # 选中陈旧标的 = 拒单预警（symHint——hint 通道 ⛔ badge 长文）
    assert "——按此下单可能被拒" in tr
    assert "B269/P1①" in tr
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert ".stale-badge {" in css
    assert "border: 1px solid var(--warn);" in css   # badge-warn 同色系
    assert "B269（P1①）" in css


def test_g169_2_reveal_prefix_compare_anchor():
    """② 揭示调度前缀对拍锚：rv（前 25 截断前缀）逐项对拍快照调度——长度不入场
    （原 rv.length === rs.length 全长相等 ⇒ 27 ≠ 25 恒 mismatch 常态假阳）+
    B269（P1②）批注锚。"""
    mk = (SRC / "panels-market.ts").read_text(encoding="utf-8")
    assert "mismatch = !rv.every((p, i) => p[0] === rs[i]?.[0] && p[1] === rs[i]?.[1]);" in mk
    assert "rv.length === rs.length" not in mk          # 全长相等对拍退场（负锚）
    assert "B269（P1②）" in mk


def test_g169_3_advance_receipt_neutral_wording_anchor():
    """③ 推进回执/toast 两态皆真锚：市价单断言「已成交」退场（负锚 ×2——toast 短句 +
    回执长句旧形）+ 中性句在位（toast「已定——不经过推进」+ 回执「即时定案（成交或
    拒单）」）+ B269/P1③ 批注锚。"""
    tr = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    # toast 中性句（0 成交 0 拒单分叉）
    assert "推进完成：无挂单撮合（市价单在下单当时已定——不经过推进）" in tr
    # 回执语境行中性句
    assert ("市价单在下单当时已即时定案（成交或拒单）——推进只处理挂单（GTC/限价/止损）"
            in tr)
    # 旧断言句退场（负锚——被拒玩家见之 = 假话）
    assert "你的市价单已在下单当时成交" not in tr
    assert "市价单在下单时已成交" not in tr
    assert "B269/P1③" in tr


def test_g169_4_js_product_local_arm():
    """④ js 产物 local 臂（G158④ 同款）：emit 产物含三刀新字面——产物缺场 skip
    （⛔ 假红）；在场则回潮即咬（源码改而未编译 = 产物陈旧防线）。"""
    def _local(name: str, *lits: str) -> None:
        p = WEB / name
        if not p.exists():
            return
        js = p.read_text(encoding="utf-8")
        for lit in lits:
            assert lit in js, f"{name} 缺字面：{lit}"
    _local("panels-trade.js", "止于 ", "下单当时已定", "按此下单可能被拒", "stale-badge")
    _local("panels-market.js", "rv.every((p, i) => p[0] === rs[i]?.[0] && p[1] === rs[i]?.[1])")
