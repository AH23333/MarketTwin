# tests/api/test_g192_b294_mobile_density.py —— G192 移动端图面密度 + 定价口径标注（B294）
# 背景（390×844 实测）：K 线 x 轴固定 6 个 ISO 日期标签在移动端重叠且左缘裁掉
# 「2026」；入场默认图取榜首极值（920305 长期停牌样式 -95%）观感差；总览权益与
# 榜单权益定价口径不同但未标注。判据：
#   ① x 轴标签：按绘图宽自适应数量（76px/标签）+ 等距分布 + 中心夹在绘图区
#      （半宽 34）——3 个标签完整不重叠。
#   ② 默认图：取首只「最新交易日」行情的标的（⛔ 榜首停牌极值）；全陈旧回落榜首。
#   ③ 定价口径标注：总览「按游戏日 X 定价（榜行按最新行情——口径不同均有标注）」；
#      榜单注记「榜行权益按最新行情定价，总览…按你的游戏日定价」。
#   ④ 等权指数帮助文案与 B286 收益链口径一致（⛔ 旧「当天收盘价平均」复辟）。
#   ⑤ 证据档：移动 390 scrollWidth=390、默认图非 920305、pageerrors=[]。
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_CHART = (_ROOT / "apps" / "web" / "src" / "chart.ts").read_text(encoding="utf-8")
_TRADE = (_ROOT / "apps" / "web" / "src" / "panels-trade.ts").read_text(encoding="utf-8")
_OV = (_ROOT / "apps" / "web" / "src" / "panels-overview.ts").read_text(encoding="utf-8")
_ADMIN = (_ROOT / "apps" / "web" / "src" / "panels-admin.ts").read_text(encoding="utf-8")


def test_g192_1_kline_label_density():
    """① 标签数量自适应 + 等距分布 + 中心夹取。"""
    assert "Math.floor(g.plotW / 76)" in _CHART
    assert "Math.round((k * (slice.length - 1)) / (nLab - 1))" in _CHART
    assert "Math.max(g.plotX + 34, Math.min(g.plotX + g.plotW - 34, xOf(i)))" in _CHART


def test_g192_2_default_chart_fresh_symbol():
    """② 默认图取最新交易日标的 + 全陈旧回落榜首。"""
    assert "const liveMaxTs = quotes.reduce((m, q) => (q.ts > m ? q.ts : m), \"\")" in _TRADE
    assert "mkRanked.find((q) => q.ts === liveMaxTs) ?? mkRanked[0]" in _TRADE


def test_g192_3_pricing_labels():
    """③ 两处权益定价口径标注（B297 随动：账户实际按游戏日收盘盯市 + 基准键）。"""
    assert "按游戏日 ${acctNow.pricing_as_of} 收盘盯市（榜行按最新行情——口径不同均有标注）" in _OV
    assert "榜行权益按最新行情定价，总览「你的盈亏」按你的游戏日定价" in _ADMIN


def test_g192_4_index_help_copy():
    """④ 帮助文案 = 收益链口径（⛔ 旧价格均价复辟）。"""
    assert "每日收益等权平均" in _ADMIN
    assert "链式累乘" in _ADMIN
    assert "所有股票当天收盘价平均" not in _ADMIN


def test_g192_5_evidence_report():
    """⑤ 移动端证据档。"""
    rep = _ROOT / "probes" / "b294-mobile-density" / "report.json"
    data = json.loads(rep.read_text(encoding="utf-8"))
    assert data["viewport"] == "390x844"
    assert data["kline"]["default_symbol"] != "920305"
    assert data["kline"]["stale_default_removed"] is True
    assert data["scroll_width"] == 390
    assert data["pageerrors"] == []
