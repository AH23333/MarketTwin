# tests/api/test_g143_em04_calendar_refresh.py —— G143 EM-04 trade_dates 日历缺尾补拉棘轮
# B241/D247（zcode 卷 11 EM-04〔S2 慢性失效〕）：ensure_calendar count>0 短路 = 一次性快照
# 永不刷新——日历尾耗尽后 last_expected_trading_day/coverage_gap/backfill want_days 全依赖
# 本历 ⇒ 缺口补取体系期望基准死亡（backfill 永报 NO-GAP/二次补取永不触发）。
# 修法：缺尾补拉（max_d < today 即重拉全量 upsert 幂等）+ backfill 接线先于 want_days。
# 加载：importlib 现读 pipelines/ingest_cn_a.py（G138 alpha_scan 先例）；akshare 全程
# monkeypatch 桩（⛔ 真网络进 pytest）。
import datetime as dt
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_ingest():
    pipe = ROOT / "pipelines"
    if str(pipe) not in sys.path:
        sys.path.insert(0, str(pipe))
    spec = importlib.util.spec_from_file_location(
        "ingest_cn_a_b241_g143", pipe / "ingest_cn_a.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _FakeAkshare:
    """akshare 桩：tool_trade_date_hist_sina 返固定日历（ISO 串列表——真 df 同形取数）。"""

    def __init__(self, dates):
        self._dates = dates
        self.calls = 0

    def tool_trade_date_hist_sina(self):
        self.calls += 1
        return {"trade_date": self._dates}


def _seed(store, dates):
    store.upsert_trade_dates(
        "CN_A", [(dt.date.fromisoformat(d), True) for d in dates], "test-seed")


def test_g143_1_needs_refresh_pure_whitebox():
    """① calendar_needs_refresh 纯函数白盒：空表首拉/尾耗尽（EM-04 死亡场景）/尾盖今天
    （恰等不需要）/尾在未来（不需要）——count>0 时代「有行即不刷」判据废弃。"""
    mod = _load_ingest()
    today = dt.date(2027, 1, 5)
    assert mod.calendar_needs_refresh(None, today)                       # 空表首拉
    assert mod.calendar_needs_refresh(dt.date(2026, 12, 31), today)      # 尾耗尽（2027 起）
    assert not mod.calendar_needs_refresh(today, today)                  # 尾恰盖今天
    assert not mod.calendar_needs_refresh(dt.date(2027, 6, 30), today)   # 尾盖未来
    assert mod.calendar_needs_refresh("2026-12-31", today)               # str 形防御同判


def test_g143_2_fresh_tail_short_circuits_no_fetch(tmp_path, monkeypatch):
    """② 尾盖今天 ⇒ already-present 短路 + 零外呼（akshare 桩 calls==0 证）——
    新鲜日历不重复拉（幂等面 ⛔ 每跑必拉）。"""
    from store import Store
    mod = _load_ingest()
    store = Store(tmp_path / "cal2.duckdb")
    future = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    _seed(store, ["2026-01-05", future])
    fake = _FakeAkshare(["2099-01-01"])
    monkeypatch.setitem(sys.modules, "akshare", fake)
    rep = mod.ensure_calendar(store, None)
    assert rep["cal_rows"] == "already-present"
    assert rep["cal_max"] == future
    assert fake.calls == 0                                    # ⛔ 新鲜尾外呼
    store.close()


def test_g143_3_stale_tail_refreshes_and_upserts(tmp_path, monkeypatch):
    """③ 缺尾补拉（EM-04 核心复活面）：日历尾落后于今天 ⇒ 重拉全量 upsert（幂等 PK
    去重）——DB max 推进 + 旧行保留 + cal_max 如实上报。"""
    from store import Store
    mod = _load_ingest()
    store = Store(tmp_path / "cal3.duckdb")
    stale_max = (dt.date.today() - dt.timedelta(days=20)).isoformat()
    _seed(store, ["2026-01-05", stale_max])
    new_max = (dt.date.today() + dt.timedelta(days=40)).isoformat()
    fake_dates = ["2026-01-05", stale_max, dt.date.today().isoformat(), new_max]
    fake = _FakeAkshare(fake_dates)
    monkeypatch.setitem(sys.modules, "akshare", fake)
    rep = mod.ensure_calendar(store, None)
    assert fake.calls == 1
    assert rep["cal_rows"] == len(fake_dates)                  # upsert 全量幂等去重前计数
    assert rep["cal_max"] == new_max
    db_max = str(store.con.execute(
        "SELECT max(d) FROM trade_dates WHERE market='CN_A'").fetchone()[0])
    assert db_max == new_max                                   # DB 尾已推进（原伤：永不刷新）
    n_rows = store.con.execute(
        "SELECT count(*) FROM trade_dates WHERE market='CN_A'").fetchone()[0]
    assert n_rows == len(set(fake_dates))                      # PK 去重恰等
    store.close()


def test_g143_4_empty_table_first_pull_kept(tmp_path, monkeypatch):
    """④ 空表首拉（B011 原语义保持）：无行 ⇒ 全量入历——首跑行为零漂移。"""
    from store import Store
    mod = _load_ingest()
    store = Store(tmp_path / "cal4.duckdb")
    fake_dates = ["2026-01-05", "2026-01-06", "2026-01-07"]
    fake = _FakeAkshare(fake_dates)
    monkeypatch.setitem(sys.modules, "akshare", fake)
    rep = mod.ensure_calendar(store, None)
    assert fake.calls == 1
    assert rep["cal_rows"] == 3
    assert rep["cal_max"] == "2026-01-07"
    n = store.con.execute(
        "SELECT count(*) FROM trade_dates WHERE market='CN_A'").fetchone()[0]
    assert n == 3
    store.close()


def test_g143_5_backfill_wiring_anchor():
    """⑤ backfill_cn_a 接线源码锚：ensure_calendar 导入（ingest 单源 ⛔ 复制第二套）
    + 调用先于 want_days（期望基准先活后用——顺序结构性守门）。"""
    src = (ROOT / "pipelines" / "backfill_cn_a.py").read_text(encoding="utf-8")
    assert "from ingest_cn_a import ensure_calendar" in src    # 单源导入
    assert 'rep["cal"] = ensure_calendar(store, None)' in src  # 调用锚
    call_i = src.index('rep["cal"] = ensure_calendar')
    want_i = src.index("want_days = [")
    assert call_i < want_i                                     # 先补拉后算缺口


def test_g143_6_ingest_source_anchors():
    """⑥ ingest_cn_a 源码锚：旧 count>0 短路形退场（fetchone()[0] > 0 ⛔ 回潮）
    + 新消费锚在场（needs_refresh 门控 already-present）+ run() 内 cal 先于
    last_expected（freshness 期望基准先活后用）。"""
    src = (ROOT / "pipelines" / "ingest_cn_a.py").read_text(encoding="utf-8")
    assert "def calendar_needs_refresh" in src
    assert "calendar_needs_refresh(max_d, dt.date.today())" in src   # 消费锚
    assert "already-present" in src                                  # 短路保持但由新判据门控
    assert "fetchone()[0] > 0" not in src                            # 旧短路形 ⛔ 回潮
    assert '"cal_max"' in src                                        # 尾如实上报
    assert 'rep["cal"] = ensure_calendar(store, mode)' in src        # run() 接线
    assert (src.index('rep["cal"] = ensure_calendar(store, mode)')
            < src.index("last_exp = last_expected_trading_day"))     # 先历后期望
