# sentiment/news.py —— 舆情 LIVE 源适配器（D90 二期——D75f 第二期「LIVE 舆情源 + 前视教学关」）。
# LIVE 源 = ak.stock_news_em（东财个股新闻——B062 可用性探测实锤：双股 rows=10/10；
# columns = 关键词/新闻标题/新闻内容/发布时间/文章来源/新闻链接——发布时间 = 当天实时流）。
# ⛔ 前视红线（D89 预埋兑现——G031 同款防线）：t 日消费只取发布时间 ≤ t 日收盘的新闻——
# filter_lookahead 纯函数证人钉住（tests/sentiment/test_news.py）。
# ⛔ 真网络 ⛔ pytest（fetch_news 真水实测走 pipelines 临时脚本；K013：单源暂无备源，
# 建源失败注记路径——D90 注记）。
import akshare as ak

# 字段映射钉（K016 家族对策——B062 探测现读列名映射 ⛔ 位置索引；漂移即 raise）
NEWS_COLUMNS = {"关键词": "symbol", "新闻标题": "title", "新闻内容": "content",
                "发布时间": "published", "文章来源": "source", "新闻链接": "url"}


def fetch_news(symbol: str) -> list[dict]:
    """东财个股新闻（真网络——⛔ pytest；真水实测走 pipelines 临时脚本）。
    列名动态映射（⛔ 位置索引——K016 教训）；列漂移 raise（K016 对策——照收无告警面禁）。"""
    df = ak.stock_news_em(symbol=str(symbol))
    missing = set(NEWS_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"stock_news_em 列名 ⛔ 漂移：缺 {sorted(missing)}（K016 对策）")
    rows = [{v: str(r[k]) for k, v in NEWS_COLUMNS.items()} for _, r in df.iterrows()]
    return sorted(rows, key=lambda x: x["published"])


def filter_lookahead(news: list[dict], as_of: str) -> list[dict]:
    """⛔ 前视过滤（D89 预埋红线兑现——G031 同款防线）：t 日消费只取发布时间 ≤ as_of 的新闻。
    as_of = t 日收盘时刻（ISO 形态——发布时间字符串按字典序对照即时间序——纯函数可证人）。"""
    return [n for n in news if n["published"] <= as_of]