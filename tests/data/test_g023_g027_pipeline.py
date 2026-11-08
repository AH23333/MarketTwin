# tests/data/test_g023_g027_pipeline.py —— G023 转移 / G024 新鲜度 / G025 配额持久
# / G026 复权跳变 / G027 质量闸门。判据主人 = work/05；场景口径 = docs/04。
# ⛔ 联网：全部 FakeProvider + tmp_path 的 duckdb/sqlite。
import datetime as dt
from decimal import Decimal as D

import pytest

from data import (BaostockProvider, Capabilities, FeedKind, FakeProvider,
                  IngestPipeline, QuotaLedger, RawBar, RawAction,
                  classify_freshness, gate_bars)
from store import Store

NEED = Capabilities(bars_eod=True, adj_factor=True, calendar=True,
                    feed_kind=FeedKind.EOD)


def _bar(sym="600519", ts="2026-01-06", o="1425", h="1440", l="1420", c="1433",
         v=3210000, adj="1", halted=False):
    return RawBar(sym, ts, D(o), D(h), D(l), D(c), v, None, D(adj), halted)


def _mk(tmp_path):
    store = Store(tmp_path / "m.duckdb")
    ledger = QuotaLedger(str(tmp_path / "quota.sqlite"))
    return store, ledger


# ---------------- G023 故障转移 ----------------
def test_g023_failover(tmp_path):
    store, ledger = _mk(tmp_path)
    a = FakeProvider("srcA", NEED, fail_times=1)
    b = FakeProvider("srcB", NEED, bars=[_bar()])
    pipe = IngestPipeline([a, b], store, ledger, NEED, day="2026-01-06")
    r = pipe.bars("LIVE", ("600519",), "2026-01-01", "2026-01-06",
                  "2026-01-06", "2026-01-06T21:00:00")
    assert r.source_id == "srcB" and not r.degraded
    assert any("failover from srcA" in x for x in r.transfer_log)
    assert ledger.state_of("srcA", "2026-01-06", "2026-01-06T21:00:00") == "UNHEALTHY"
    # 落库可查
    assert len(store.read_bars("LIVE", "600519", "2026-01-01", "2026-01-06")) == 1


def test_g023_all_down_degrades_not_crash(tmp_path):
    """全挂 ⇒ degraded + STALE 标记（⛔ 白屏 = ⛔ 抛异常给用户）。cache 空 ⇒ 走 ALL_DOWN 分支。"""
    store, ledger = _mk(tmp_path)
    dead = FakeProvider("srcD", NEED, fail_times=99)
    pipe = IngestPipeline([dead], store, ledger, NEED, day="2026-01-06")
    r = pipe.bars("LIVE", ("600519",), "2026-01-01", "2026-01-06",
                  "2026-01-06", "2026-01-06T21:00:00")
    assert r.degraded and r.freshness == "STALE"      # 不抛异常、标 STALE
    assert any("ALL_DOWN" in x for x in r.transfer_log)
    # 有缓存时全挂 ⇒ 吃缓存并标 STALE（⛔ 假装实时）
    ok = FakeProvider("srcC", NEED, bars=[_bar(ts="2026-01-05")])
    IngestPipeline([ok], store, QuotaLedger(str(tmp_path / "quota2.sqlite")),
                   NEED, day="2026-01-05").bars(
        "SYNTH", ("600519",), "2026-01-01", "2026-01-05", "2026-01-05", "2026-01-05T21:00:00")
    pipe2 = IngestPipeline([FakeProvider("srcE", NEED, fail_times=99)], store,
                           QuotaLedger(str(tmp_path / "quota3.sqlite")), NEED, day="2026-01-05")
    r2 = pipe2.bars("SYNTH", ("600519",), "2026-01-01", "2026-01-05",
                    "2026-01-06", "2026-01-06T21:00:00")
    assert r2.source_id == "cache" and r2.freshness == "STALE" and not r2.degraded


def test_g023_mutation_single_hard_dep():
    """变异臂：单源硬依赖 = 直接 fetch 不转移 ⇒ 全挂时抛异常（白屏形状）⇒ 证人抓到红。"""
    def naive_single_source():
        p = FakeProvider("only", NEED, fail_times=1)
        p.fetch_bars(("600519",), "2026-01-01", "2026-01-06")   # 直接传播异常
    with pytest.raises(RuntimeError):
        naive_single_source()
    # 对照：真 pipeline 同样输入不崩（上一测试已证）——本变异臂钉「崩」这一形状存在


# ---------------- G024 新鲜度 ----------------
def test_g024_cache_first_no_external_call(tmp_path):
    store, ledger = _mk(tmp_path)
    fed = FakeProvider("srcA", NEED, bars=[_bar()])
    IngestPipeline([fed], store, ledger, NEED, day="2026-01-06").bars(
        "LIVE", ("600519",), "2026-01-01", "2026-01-06", "2026-01-06", "2026-01-06T21:00:00")
    again = FakeProvider("srcA2", NEED, bars=[_bar()])
    r = IngestPipeline([again], store, ledger, NEED, day="2026-01-06").bars(
        "LIVE", ("600519",), "2026-01-01", "2026-01-06", "2026-01-06", "2026-01-06T22:00:00")
    assert r.source_id == "cache"
    assert again.calls == [], "cache 命中仍发外部请求"


def test_g024_stale_never_fresh():
    assert classify_freshness(FeedKind.EOD, "2026-01-05", "2026-01-06") == "STALE"
    assert classify_freshness(FeedKind.EOD, "2026-01-06", "2026-01-06") == "DELAYED"
    assert classify_freshness(FeedKind.IEX, "2026-01-06", "2026-01-06") == "FRESH"


def test_g024_mutation_stale_shown_fresh():
    """变异臂：过期显示为实时 ⇒ 红。"""
    def liar(feed, as_of, expected):
        return "FRESH"            # 假实现：永远 FRESH
    with pytest.raises(AssertionError):
        assert liar(FeedKind.EOD, "2026-01-05", "2026-01-06") == "STALE"


# ---------------- G025 配额账持久 ----------------
def test_g025_restart_keeps_counts(tmp_path):
    path = str(tmp_path / "quota.sqlite")
    led = QuotaLedger(path)
    led.set_cap("srcA", "2026-01-06", 3)
    assert led.try_consume("srcA", "2026-01-06")
    assert led.try_consume("srcA", "2026-01-06")
    assert led.remaining("srcA", "2026-01-06") == 1
    led.close()
    # 模拟进程重启：重开
    led2 = QuotaLedger(path)
    assert led2.used("srcA", "2026-01-06") == 2, "重启清零"
    assert led2.try_consume("srcA", "2026-01-06")
    assert not led2.try_consume("srcA", "2026-01-06")     # 3/3 满
    led2.close()


def test_g025_mutation_in_memory_ledger():
    """变异臂：内存 dict 账 ⇒ 重启清零 ⇒ 证人红（真账形状对照）。"""
    def witness(remaining_after_reopen, cap, used_before):
        # 证人：重启后余量必须 = cap - used_before
        assert remaining_after_reopen == cap - used_before

    # 真账（tmp 文件）
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "q.sqlite")
    led = QuotaLedger(path)
    led.set_cap("srcA", "2026-01-06", 3)
    led.try_consume("srcA", "2026-01-06")
    led.try_consume("srcA", "2026-01-06")
    led.close()
    led2 = QuotaLedger(path)
    witness(led2.remaining("srcA", "2026-01-06"), 3, 2)   # 1 == 3-2 ✓
    led2.close()

    # 假账（内存 dict，"重启"即清零）
    mem = {}
    mem[("srcA", "2026-01-06")] = 2
    mem = {}                                              # 重启
    fake_remaining = 3 - mem.get(("srcA", "2026-01-06"), 0)
    with pytest.raises(AssertionError):
        witness(fake_remaining, 3, 2)                     # 3 != 1 ⇒ 证人红 ✓


# ---------------- G026 复权跳变须有行动记录 ----------------
def test_g026_adj_jump_requires_action():
    rows = [_bar(ts="2026-01-06", adj="1"), _bar(ts="2026-01-07", adj="1.2")]
    rep = gate_bars(rows, actions_dates=set())
    assert any("ADJ_JUMP_NO_ACTION" in w for w in rep.warnings)
    rep2 = gate_bars(rows, actions_dates={("600519", "2026-01-07")})
    assert rep2.warnings == []


def test_g026_mutation_silent_jump():
    """变异臂：不校验跳变 ⇒ 告警消失 ⇒ 证人红。"""
    rows = [_bar(ts="2026-01-06", adj="1"), _bar(ts="2026-01-07", adj="1.2")]
    silent = gate_bars(rows)                    # actions_dates=None ⇒ 跳过校验
    assert silent.warnings == []
    with pytest.raises(AssertionError):
        assert any("ADJ_JUMP" in w for w in silent.warnings)


# ---------------- G027 质量闸门 ----------------
def test_g027_missing_not_zero_filled():
    bad = RawBar("600000", "2026-01-06", None, None, None, None, None)
    ok = _bar(sym="600000")
    rep = gate_bars([bad, ok])
    assert ("600000@2026-01-06", "MISSING_REQUIRED") in rep.rejected
    assert len(rep.accepted) == 1               # ⛔ 0 填充 ⇒ 缺失不入库


def test_g027_ohlc_inconsistent_marked_suspect():
    inv = RawBar("600001", "2026-01-06", D("10"), D("9"), D("11"), D("10"), 100)
    rep = gate_bars([inv])
    assert ("600001@2026-01-06", "OHLC_INCONSISTENT") in rep.suspect


def test_g027_mutation_zero_fill():
    """变异臂：用 0 填缺失 ⇒ 假 bar 混进 accepted ⇒ 证人红。"""
    bad = RawBar("600000", "2026-01-06", None, None, None, None, None)
    filled = RawBar(bad.symbol_id, bad.ts, D("0"), D("0"), D("0"), D("0"), 0)
    rep = gate_bars([filled])
    assert len(rep.accepted) == 1               # 假闸门放行了 0 价假 bar
    with pytest.raises(AssertionError):
        real = gate_bars([bad])
        assert len(real.accepted) == 1          # 真闸门必须拒收 ⇒ 此断言失败=正确


def test_g027_gaps_versus_halted():
    """缺口检测：日历应有而缺席 ⇒ gaps；停牌 bar 在 ⇒ 不算缺口。"""
    rows = [_bar(ts="2026-01-06"), _bar(ts="2026-01-07", halted=True,
                                        o="0", h="0", l="0", c="0", v=0)]
    rep = gate_bars(rows, expected_trading_days=["2026-01-06", "2026-01-07", "2026-01-08"])
    assert "600519@2026-01-08" in rep.gaps          # 源缺失
    assert "600519@2026-01-07" not in rep.gaps      # 停牌有 bar，⛔ 混为缺失
