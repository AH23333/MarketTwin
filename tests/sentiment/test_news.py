# tests/sentiment/test_news.py —— D91 舆情二期适配器证人（B063 新形态首跑）。
# 判据：filter_lookahead 前视过滤（⛔ D89 预埋红线——发布时间 > as_of ⛔ 消费）+
# 关 11 机检 check_11_sentiment_lookahead（独立对照 ⛔ import 适配器同错——双实现对照）。
# ⛔ 联网：纯函数单元（fetch_news 真水实测走 pipelines 临时脚本——⛔ pytest）。
from datetime import datetime

from levels.checks import check_11_sentiment_lookahead
from sentiment.news import filter_lookahead, fetch_news

NEWS = [
    {"published": "2026-01-05T10:00:00", "title": "t-day-morning"},
    {"published": "2026-01-05T18:00:00", "title": "t-day-after-close"},
    {"published": "2026-01-06T09:00:00", "title": "t+1-morning"},
]


def test_filter_lookahead_drops_after_close():
    out = filter_lookahead(NEWS, "2026-01-05T15:00:00")   # t 日收盘消费
    assert [n["title"] for n in out] == ["t-day-morning"]  # ⛔ 盘后/t+1 新闻全滤


def test_filter_lookahead_boundary_inclusive():
    out = filter_lookahead(NEWS, "2026-01-05T18:00:00")   # 边界含发布=收盘时刻
    assert [n["title"] for n in out] == ["t-day-morning", "t-day-after-close"]


def test_filter_lookahead_empty_and_identity():
    assert filter_lookahead([], "2026-01-05T15:00:00") == []
    out = filter_lookahead(NEWS, "2026-12-31T23:59:59")   # 全部 ≤ as_of 恒等
    assert [n["title"] for n in out] == ["t-day-morning", "t-day-after-close",
                                         "t+1-morning"]


def test_check_11_sentiment_lookahead():
    ok = check_11_sentiment_lookahead(
        news_used=[{"published": "2026-01-05T10:00:00", "title": "n1"}],
        as_of="2026-01-05T15:00:00")
    assert ok.passed is True and ok.level == 11
    bad = check_11_sentiment_lookahead(
        news_used=[{"published": "2026-01-06T09:00:00", "title": "n2"}],
        as_of="2026-01-05T15:00:00")
    assert bad.passed is False                            # ⛔ t+1 新闻 = 前视违规
    # 独立对照（⛔ import 适配器同错——双实现语义一致）
    assert (bad.passed is False) == (
        datetime.fromisoformat("2026-01-06T09:00:00")
        > datetime.fromisoformat("2026-01-05T15:00:00"))


def test_fetch_news_column_contract():
    """列映射契约钉（K016 家族对策——B062 探测现读六列——⛔ 位置索引）。"""
    from sentiment.news import NEWS_COLUMNS
    assert set(NEWS_COLUMNS.values()) == {"symbol", "title", "content",
                                          "published", "source", "url"}
    assert fetch_news.__doc__ is not None                 # 真网络注记钉（⛔ pytest 实测）