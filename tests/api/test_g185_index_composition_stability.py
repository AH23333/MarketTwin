# tests/api/test_g185_index_composition_stability.py —— G185 等权指数组合稳定性（B286/D287）
# 背景（真实数据实锤——2026-09-25 CN 休市只剩 50 只美股：avg_close 31→256；
# 2026-09-07 缺 50 只：32.29→19.99——三盘曲线出现 8 倍假尖峰，玩家读作「游戏坏了」）：
#   ① 新标的断档入场：首日无前收 ⇒ 当日零收益（指数持平 ⛔ 价格水平跳变）；
#     跨市场日历（CN 10 元档 / US 250 元档）同日不同轨——收益链不受价位污染。
#   ② 标的退出：当日只剩部分标的有配对 ⇒ 等权平均只算有配对标的（⛔ 补 0 稀释）。
#   ③ 源码锚：收益链 LAG 窗口 + 无 AVG(close) 价格水平面复辟。
# 变异候选：改回 AVG(close) ⇒ ①②手算红；配对过滤删（prev NULL 计 0）⇒ ①②红。
import datetime as dt
from decimal import Decimal as D
from pathlib import Path

from store import Store


def _bar(sym: str, ts: str, close: float) -> dict:
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=D(str(close)), high=D(str(close)), low=D(str(close)),
                close=D(str(close)), volume=10000, amount=None,
                adj_factor=D("1"), halted=False, limit_up=D("0"),
                limit_down=D("0"), source_id="witness", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc),
                freshness="DELAYED")


def test_g185_1_new_symbols_no_level_jump(tmp_path):
    """① 跨市场价位 + 断档入场：指数只随配对收益走。"""
    st = Store(tmp_path / "g185a.duckdb")
    st.upsert_bars([
        _bar("600001", "2026-01-05", 10), _bar("600001", "2026-01-06", 11),
        _bar("600001", "2026-01-09", 12),                       # CN 档（10 元）
        _bar("600002", "2026-01-07", 250), _bar("600002", "2026-01-08", 260),
    ])                                                          # US 档（250 元）
    pts = st.equal_weight_index("LIVE", 5)
    assert [p["ts"] for p in pts] == ["2026-01-05", "2026-01-06", "2026-01-07",
                                      "2026-01-08", "2026-01-09"]
    assert [p["index"] for p in pts] == ["100.0000", "110.0000", "110.0000",
                                         "114.4000", "124.8000"], pts
    assert [p["symbols"] for p in pts] == [1, 1, 1, 1, 1]
    st.close()


def test_g185_2_symbol_exit_paired_mean(tmp_path):
    """② 标的中途退出：配对标的不全 ⇒ 只按有配对者等权（⛔ 补 0）。"""
    st = Store(tmp_path / "g185b.duckdb")
    st.upsert_bars([
        _bar("600001", "2026-01-05", 10), _bar("600001", "2026-01-06", 11),
        _bar("600002", "2026-01-05", 100), _bar("600002", "2026-01-06", 100),
        _bar("600002", "2026-01-07", 110),
    ])
    pts = st.equal_weight_index("LIVE", 3)
    # 01-06：A +10% / B 0% ⇒ 等权 +5% → 105；01-07：仅 B +10% → 115.5
    assert [p["index"] for p in pts] == ["100.0000", "105.0000", "115.5000"], pts
    assert [p["symbols"] for p in pts] == [2, 2, 1]
    st.close()


def test_g185_3_source_anchor():
    """③ 源码锚：LAG 收益链在位 + 价格均价口径退场。"""
    src = (Path(__file__).resolve().parents[2] / "packages" / "store"
           / "db.py").read_text(encoding="utf-8")
    seg = src.split("def equal_weight_index", 1)[1].split("def first_bar_date", 1)[0]
    assert "LAG(close)" in seg
    assert "AVG(close)" not in seg
    assert "AVG(CASE WHEN prev" in seg
