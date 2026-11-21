# tests/api/test_g146_em05_em07_em13_pipeline_audit.py —— G146 EM-05/EM-07/EM-13 跨管道审计三小刀棘轮
# B244/D250（zcode 卷 11 三条 S3 确证）：EM-05 backfill 宇宙未剔北交所 920xxx（baostock
# 无 BJB——裸码入选 = 每批无效请求 + empty_want_days 噪声）；EM-07 bank_expand K016
# suspect 率报警接在 gate_rejected 键上（事故级信号对 suspect 永不触发——bjb_expand
# 正确形态对照）；EM-13 ingest_cn_a baostock 二次补取块丢弃 rep_g.rejected/suspect
# 计数且补后不复算 coverage_gap（补的过程不记账——DS-09「补了不检查」互补）。
# 加载：importlib 现读 pipelines/*.py（G138/G143 先例）；Provider/日历全桩
# （⛔ 真网络进 pytest）；DATA 模块变量 monkeypatch 重定向 tmp（⛔ 真库 market.duckdb）。
import datetime as dt
import importlib.util
import shutil
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PIPE = ROOT / "pipelines"
SCRATCH = "b244-g146-scratch"


def _load(alias, fname):
    if str(PIPE) not in sys.path:
        sys.path.insert(0, str(PIPE))
    if str(ROOT / "packages") not in sys.path:
        sys.path.insert(0, str(ROOT / "packages"))
    spec = importlib.util.spec_from_file_location(alias, PIPE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed_cal(store, dates):
    store.upsert_trade_dates(
        "CN_A", [(dt.date.fromisoformat(d), True) for d in dates], "g146-seed")


def _bar(sym, ts, close=D("10")):
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=D("10"), high=D("11"), low=D("9"), close=close,
                volume=100, amount=D("1000"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="g146-seed", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc), freshness="DELAYED")


@pytest.fixture
def scratch_cleanup():
    yield
    shutil.rmtree(ROOT / "probes" / SCRATCH, ignore_errors=True)


def test_g146_1_em05_backfill_universe_excludes_bjb(tmp_path, monkeypatch, scratch_cleanup):
    """① EM-05 e2e：backfill 宇宙剔北交所——920xxx 裸码 ⛔ 入选补取名单（BJB ⛔ 无效
    baostock 请求）；沪深 600000 照常入选；US.% 与含点码维持剔除断言面。"""
    from store import Store
    mod = _load("backfill_cn_a_b244_g146", "backfill_cn_a.py")
    store = Store(tmp_path / "market.duckdb")   # 与 run() 的 DATA/"market.duckdb" 同库
    _seed_cal(store, ["2026-01-05", "2026-01-06", "2099-12-31"])  # 尾未来 ⇒ ensure_calendar 短路零外呼
    for sym in ("600000", "920001", "US.AAPL"):
        store.upsert_bars([_bar(sym, "2026-01-05")])
    calls = []

    class _StubBao:
        def fetch_bars(self, symbols, start, end):
            calls.append((tuple(symbols), start, end))
            return []

    monkeypatch.setattr(mod, "DATA", tmp_path)
    monkeypatch.setattr(mod, "BaostockProvider", _StubBao)
    rep = mod.run(out_name=SCRATCH)
    assert rep["universe_n"] == 1                       # 只剩沪深（原伤：911 = 554+357 BJB 全入）
    assert calls and calls[0][0] == ("600000",)         # 920001 ⛔ 送 baostock（EM-05 核心面）
    store.close()


def test_g146_2_em05_source_anchors():
    """② EM-05 源码锚：宇宙查询 NOT GLOB '92*' 在场 + B244/EM-05 注释锚 +
    adapters _to_bs_code 920 兜底证据链在场（baostock 无 BJB 自证）。"""
    src = (PIPE / "backfill_cn_a.py").read_text(encoding="utf-8")
    assert "NOT GLOB '92*'" in src                      # 剔除谓词
    assert "B244/EM-05" in src                          # 批注锚
    assert src.index("NOT GLOB '92*'") > src.index("SELECT DISTINCT symbol_id")  # 在宇宙查询内
    ad = (ROOT / "packages" / "data" / "adapters.py").read_text(encoding="utf-8")
    assert 'def _to_bs_code' in ad                          # 兜底证据链（卷 11 实锤引）
    assert 'sym.startswith(("6", "9"))' in ad               # 920xxx 走 sh. 前缀 = 非法 baostock 码


def test_g146_3_em07_bank_expand_alarm_key():
    """③ EM-07 源码锚：suspect 率 = gate_suspect/fetched（⛔ gate_rejected 键接错
    回潮）+ suspect_rate 落账 + 事故级 alarm 键保持。"""
    src = (PIPE / "bank_expand.py").read_text(encoding="utf-8")
    assert 'rate = agg["gate_suspect"] / max(agg["fetched"], 1)' in src
    assert 'agg["suspect_rate"] = round(rate, 6)' in src
    assert "suspect_rate_alarm" in src                  # K016 事故级信号键保持
    assert "B244/EM-07" in src
    assert 'agg["gate_rejected"] > len(raw) * 0.01' not in src   # 旧键接错形退场


def test_g146_4_em07_family_form_anchor():
    """④ EM-07 家族对照锚：bjb_expand 正确形态在场（卷 11 实锤对照源）——两管道
    同族键形 = 跨管道一致性锚（EM 总评「跨管道一致性弱」对策）。"""
    src = (PIPE / "bjb_expand.py").read_text(encoding="utf-8")
    assert 'rate = agg["gate_suspect"] / max(agg["fetched"], 1)' in src
    assert "suspect_rate_alarm" in src


def test_g146_5_em13_backfill_ledger_anchors():
    """⑤ EM-13 源码锚：补取拒收并账（for _, reason in rep_g.rejected）+ suspect 并账
    + 补后复算 rec["gap_after"]（⛔ 计数丢弃/补了不检查回潮）。"""
    src = (PIPE / "ingest_cn_a.py").read_text(encoding="utf-8")
    assert "for _, reason in rep_g.rejected" in src     # 拒收并账（原伤：rep_g.rejected 零引用）
    assert 'agg["suspect"] += len(rep_g.suspect)' in src
    assert 'rec["gap_after"] = coverage_gap(store, sym, last_exp)' in src  # 补后复算 residual
    assert "B244/EM-13" in src


def test_g146_6_em13_backfill_ledger_e2e(tmp_path, monkeypatch):
    """⑥ EM-13 e2e：pilot 跑真 run()（IngestPipeline/BaostockProvider 桩 + DATA 重定向
    tmp）——主路径 quality=None 隔离 ⇒ agg 计数全来自补取块：拒收并账 reason 逐只 +1、
    suspect 并账、rec["gap_after"] 补后复算 residual 落账（EM-13 核心面）。"""
    from data import IngestResult
    from store import Store
    mod = _load("ingest_cn_a_b244_g146", "ingest_cn_a.py")
    monkeypatch.setattr(mod, "DATA", tmp_path)
    calls = []

    class _StubPipe:
        def __init__(self, providers, store, ledger, need, day=None):
            self.store = store

        def bars(self, board, symbols, start, end, last_expected, as_of):
            return IngestResult(rows=[], freshness="DELAYED",
                                source_id="cache", degraded=False, quality=None)

    class _StubBao:
        def fetch_bars(self, symbols, start, end):
            from data import RawBar
            calls.append(tuple(symbols))
            s = symbols[0]
            return [
                RawBar(s, "2025-11-03", D("10"), D("11"), D("9"), D("10"), 100),   # accepted
                RawBar(s, "2025-11-04", D("10"), D("11"), D("9"), None, 100),      # MISSING_REQUIRED 拒收
                RawBar(s, "2026-01-05", D("10"), D("5"), D("9"), D("10"), 100),    # OHLC suspect 但入库
            ]

    store = Store(tmp_path / "market.duckdb")
    _seed_cal(store, ["2025-11-03", "2026-01-05", "2099-12-31"])   # exp=2（窗 [START,last_exp]）
    store.close()
    monkeypatch.setattr(mod, "IngestPipeline", _StubPipe)
    monkeypatch.setattr(mod, "BaostockProvider", _StubBao)
    rep = mod.run("pilot")
    n_pilot = 10
    assert len(calls) == n_pilot                         # 逐只补取（主路径零入库 ⇒ gap>0 全触发）
    tot = rep["totals"]
    assert tot["rejected"] == {"MISSING_REQUIRED": n_pilot}   # 补取拒收并账（原伤：rep_g 丢弃）
    assert tot["suspect"] == n_pilot                     # suspect 并账
    rec0 = rep["results"][0]
    assert rec0["bs_backfill"] == 2                      # accepted 2 根入库
    assert rec0["gap_after"] == 0                        # 补后复算 residual（原伤：不复算）
