# G050 证人：缺口可补管道化（D31/K014）。判据主人 = work/05。
# 正件：主源缺行（主跑 gate 源视角合格——K014 痛点：主跑看不见缺口）→ cache 命中跑覆盖检查
#（gaps=实测非「没测」）→ 差集补取（fetch 全区间但 upsert 只缺口行，净变化=缺口数）
# → 复检 gaps=0 闭合 + 归因=备源 → 三跑全满 gaps=[]（测过=0）。
# 变异臂：① 全源 gap_recoverable=False ⇒ 缺口如实保留 + log 声明（⛔ 静默）
# ② 补取源挂 ⇒ failover + 缺口保留 ③ 未传 expected_trading_days ⇒ COVERAGE_NOT_CHECKED
#（⛔ 假装 0 缺口）④ 差集臂：upsert 行数 == 缺口数（⛔ 全量重 upsert，K014 8,610 vs 345）。
from decimal import Decimal as D

from data import (Capabilities, FeedKind, FakeProvider, IngestPipeline,
                  QuotaLedger, RawBar)
from store import Store

NEED = Capabilities(bars_eod=True, adj_factor=True, calendar=True,
                    feed_kind=FeedKind.EOD)
RECOVER = Capabilities(bars_eod=True, adj_factor=True, calendar=True,
                       feed_kind=FeedKind.EOD, gap_recoverable=True)

DAYS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
SYMS = ("600519", "000001")
GAPS = {("600519", "2026-01-07"), ("000001", "2026-01-06")}


def _bar(sym, ts):
    return RawBar(sym, ts, D("10"), D("11"), D("9.9"), D("10.5"), 1000, None, D("1"))


def _bars_missing_two():
    return ([_bar("600519", d) for d in DAYS if ("600519", d) not in GAPS]
            + [_bar("000001", d) for d in DAYS if ("000001", d) not in GAPS])


def _bars_full():
    return [_bar(s, d) for s in SYMS for d in DAYS]


def _mk(tmp_path):
    return Store(tmp_path / "m.duckdb"), QuotaLedger(str(tmp_path / "q.sqlite"))


class CountingStore:
    """差集臂用：数 upsert_bars 收到的行数。"""

    def __init__(self, store):
        self.store = store
        self.upserted = 0

    def read_bars(self, *a, **k):
        return self.store.read_bars(*a, **k)

    def upsert_bars(self, rows):
        self.upserted += len(rows)
        return self.store.upsert_bars(rows)

    def upsert_actions(self, rows):
        return self.store.upsert_actions(rows)


def _first_ingest(store, tmp_path):
    """主跑：缺 2 行落库（主跑 gate 源视角合格 = K014「主跑看不见缺口」形状）。"""
    main = FakeProvider("ak", NEED, bars=_bars_missing_two())
    r = IngestPipeline([main], store, QuotaLedger(str(tmp_path / "q0.sqlite")),
                       NEED, day="2026-01-09").bars(
        "LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09", "2026-01-09T21:00:00")
    assert r.quality is not None and r.quality.gaps == []      # ⛔ 主跑 gaps=0 非无缺口证据
    return main


def test_g050_cache_gap_detected_and_recovered(tmp_path):
    store, ledger = _mk(tmp_path)
    main = _first_ingest(store, tmp_path)
    backup = FakeProvider("bs", RECOVER, bars=_bars_full())
    pipe = IngestPipeline([main, backup], store, ledger, NEED, day="2026-01-09")
    r = pipe.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                  "2026-01-09T21:00:00", expected_trading_days=DAYS)
    assert r.source_id == "bs(gap-recover)"
    assert r.quality is not None and r.quality.gaps == []      # 复检闭合
    assert any("缺口 2 行" in x for x in r.transfer_log)
    assert any("闭合 2" in x for x in r.transfer_log)
    assert len(r.rows) == 2                                    # 差集行
    # 三跑：全满 ⇒ cache 命中 gaps=[]（测过=0，非没测）
    pipe3 = IngestPipeline([main, backup], store,
                           QuotaLedger(str(tmp_path / "q3.sqlite")), NEED, day="2026-01-09")
    r3 = pipe3.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                    "2026-01-09T21:00:00", expected_trading_days=DAYS)
    assert r3.source_id == "cache" and r3.quality.gaps == []


def test_g050_delta_upsert_only_gaps(tmp_path):
    store, _ = _mk(tmp_path)
    counting = CountingStore(store)
    main = _first_ingest(store, tmp_path)
    backup = FakeProvider("bs", RECOVER, bars=_bars_full())
    pipe = IngestPipeline([main, backup], counting,
                          QuotaLedger(str(tmp_path / "q4.sqlite")), NEED, day="2026-01-09")
    r = pipe.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                  "2026-01-09T21:00:00", expected_trading_days=DAYS)
    assert counting.upserted == 2          # 差集臂：upsert=缺口数（⛔ 全量 10 行重 upsert）


def test_mutation_arm_no_recoverable_source(tmp_path):
    store, ledger = _mk(tmp_path)
    main = _first_ingest(store, tmp_path)
    other = FakeProvider("ak2", NEED, bars=[])     # gap_recoverable=False
    pipe = IngestPipeline([main, other], store, ledger, NEED, day="2026-01-09")
    r = pipe.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                  "2026-01-09T21:00:00", expected_trading_days=DAYS)
    assert r.source_id == "cache"
    assert len(r.quality.gaps) == 2                # 缺口如实暴露（⛔ 假装完整）
    assert any("缺口保留" in x for x in r.transfer_log)


def test_mutation_arm_recover_source_down(tmp_path):
    store, ledger = _mk(tmp_path)
    main = _first_ingest(store, tmp_path)
    backup = FakeProvider("bs", RECOVER, bars=_bars_full(), fail_times=99)
    pipe = IngestPipeline([main, backup], store, ledger, NEED, day="2026-01-09")
    r = pipe.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                  "2026-01-09T21:00:00", expected_trading_days=DAYS)
    assert r.source_id == "cache" and len(r.quality.gaps) == 2
    assert any("failover from bs" in x for x in r.transfer_log)
    assert any("缺口保留" in x for x in r.transfer_log)


def test_mutation_arm_coverage_not_checked_warning(tmp_path):
    store, _ = _mk(tmp_path)
    main = _first_ingest(store, tmp_path)
    pipe = IngestPipeline([main], store,
                          QuotaLedger(str(tmp_path / "q5.sqlite")), NEED, day="2026-01-09")
    r = pipe.bars("LIVE", SYMS, "2026-01-05", "2026-01-09", "2026-01-09",
                  "2026-01-09T21:00:00")           # 未传 expected_trading_days
    assert r.source_id == "cache"
    assert any("COVERAGE_NOT_CHECKED" in w for w in r.quality.warnings)  # ⛔ 假装 0 缺口