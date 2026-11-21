# tests/api/test_g148_em01_em02_em03_cross_pipeline.py —— G148 EM-01/02/03 跨管道三小刀棘轮
# B246/D252（zcode 卷 11 三条 S2 确证）：EM-01 ingest_us_eq 东财备源 fetch_east 用
# START 常量而非参数化 w_start——sina 瞬断触发备源时显式 2y 窗静默缩水 1y 整年丢失
# 无告警；EM-02 us_actions 去重键 (sid, ts) 类型不感知——同日已入库 DIVIDEND 行时
# SPLIT 腿被当 already 跳过（跨拆股日持仓假崩盘——D136 立刀背景复活）；EM-03
# bjb_expand.run() 东财模式成交量手 与 run_sina/run_eod 股并存——重跑同键 REPLACE
# 覆写回手单位 100× 漂移（B086/B088 修数同族）。
# 加载：importlib 现读 pipelines/*.py（G138/G143/G146/G147 先例）；fetch 全桩 +
# fake akshare 模块（⛔ 真网络）+ DATA/ROOT monkeypatch tmp（seed 与 run() 同库）。
import datetime as dt
import importlib.util
import sys
import types
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPE = ROOT / "pipelines"


def _load(alias, fname):
    if str(PIPE) not in sys.path:
        sys.path.insert(0, str(PIPE))
    if str(ROOT / "packages") not in sys.path:
        sys.path.insert(0, str(ROOT / "packages"))
    spec = importlib.util.spec_from_file_location(alias, PIPE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bar(sym, ts, close):
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=close, high=close + D("0.5"), low=close - D("0.5"),
                close=close, volume=1000, amount=D("10000"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="g148-seed", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc), freshness="DELAYED")


def test_g148_1_em01_backup_window_source_anchor():
    """① EM-01 源码锚：备源 fetch_east(ticker, w_start, end_fetch) 参数化在场 +
    START 常量旧形退场 + B246/EM-01 批注锚。"""
    src = (PIPE / "ingest_us_eq.py").read_text(encoding="utf-8")
    assert "fetch_east(ticker, w_start, end_fetch)" in src        # 备源窗参数化
    assert "fetch_east(ticker, START, end_fetch)" not in src      # 旧形退场
    assert "B246/EM-01" in src


def test_g148_2_em01_backup_window_e2e(tmp_path, monkeypatch):
    """② EM-01 e2e：ingest_us_eq run() 桩跑（sina 桩 raise 触发备源路径 + east 桩
    记参）——显式 start="2024-11-04"（2y）⇒ 全部 50 备源调用收到的窗起点 == 显式值
    （原伤：START 常量 "2025-11-03"（1y）⇒ 备源路径整年丢失）+ 窗过滤/复验段全通。"""
    mod = _load("ingest_us_eq_b246_g148", "ingest_us_eq.py")
    monkeypatch.setattr(mod, "DATA", tmp_path)

    def _sina_down(ticker):
        raise RuntimeError("sina down (g148 stub)")

    calls: list = []

    def _east(ticker, start, end):
        calls.append((ticker, start, end))
        return [{"ts": "2026-01-05", "open": 10.0, "high": 11.0, "low": 9.0,
                 "close": 10.5, "volume": 1000}], "akshare-us-east"

    monkeypatch.setattr(mod, "fetch_sina", _sina_down)
    monkeypatch.setattr(mod, "fetch_east", _east)
    rep = mod.run(start="2024-11-04")
    assert len(calls) == len(mod.UNIVERSE) == 50                  # 全宇宙走备源路径
    assert all(c[1] == "2024-11-04" for c in calls)               # EM-01 核心：备源窗 = 显式 w_start
    assert rep["totals"]["rows"] == 50                            # 50 只 × 1 行全入窗
    assert rep["totals"]["errors"] == 0
    assert rep["verification_g023_g027_us"]["resubmit_rejected"] == 0   # 复验段再过闸零拒


def test_g148_3_em02_type_aware_dedup_source_anchor():
    """③ EM-02 源码锚：existing_splits 类型感知去重集（type='SPLIT' 查询）在场 +
    会员判 (sid, ts) in existing_splits + 无类型旧形 `in existing:` 退场 +
    B246/EM-02 批注锚。"""
    src = (PIPE / "us_actions.py").read_text(encoding="utf-8")
    assert "existing_splits" in src                               # 类型感知去重集
    assert "type='SPLIT' AND symbol_id LIKE 'US.%'" in src        # SPLIT-only 查询口径
    assert "if (sid, ts) in existing_splits:" in src              # 会员判接线
    assert "if (sid, ts) in existing:" not in src                 # 无类型旧形退场
    assert "B246/EM-02" in src


def test_g148_4_em02_type_aware_dedup_e2e(tmp_path, monkeypatch):
    """④ EM-02 e2e：us_actions run() 桩跑（fake akshare qfq 桩 + DATA/ROOT tmp）——
    同日已入库 DIVIDEND 行（原伤：SPLIT 腿被当 already 吞）⇒ SPLIT 腿照常补录
    （upserted==1 + SPLIT 行落库）——拆股跳变跨日持仓假崩盘防线复活。"""
    mod = _load("us_actions_b246_g148", "us_actions.py")
    monkeypatch.setattr(mod, "DATA", tmp_path)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    fake_ak = types.ModuleType("akshare")

    def _qfq(symbol, adjust):
        assert adjust == "qfq"
        return {"date": ["2026-01-05", "2026-01-06"], "close": [10.0, 10.0]}

    fake_ak.stock_us_daily = _qfq
    monkeypatch.setitem(sys.modules, "akshare", fake_ak)
    from store import Store
    store = Store(tmp_path / "market.duckdb")
    store.upsert_bars([_bar("US.TEST", "2026-01-05", D(1000)),   # 拆股形：raw 1000→100
                       _bar("US.TEST", "2026-01-06", D(100))])
    store.upsert_actions([dict(board="LIVE", symbol_id="US.TEST", ts="2026-01-06",
                               type="DIVIDEND", per_share_cash=D("0.5"),
                               split_ratio=None, source_id="g148-seed")])
    store.close()
    rep = mod.run(out_name="g148-em02")
    assert rep["existing_us_action_dates"] == 1                   # (sid, ts) 碰撞日确在（DIVIDEND 行）
    assert rep["totals"]["splits"] == 1                           # SPLIT 腿检出
    assert rep["totals"]["already"] == 0                          # ⛔ 误判 already 吞腿（EM-02 核心）
    assert rep["totals"]["upserted"] == 1                         # SPLIT 腿照常补录
    store = Store(tmp_path / "market.duckdb")
    n = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id='US.TEST' "
        "AND type='SPLIT'").fetchone()[0]
    store.close()
    assert n == 1


def test_g148_5_em03_volume_unit_source_anchor():
    """⑤ EM-03 源码锚：东财 hist 手→股归一 `* 100` 在场 + 归一 docstring 注 +
    头注口径更新 + B246/EM-03 批注锚。"""
    src = (PIPE / "bjb_expand.py").read_text(encoding="utf-8")
    assert "volume=int(r[\"成交量\"]) * 100," in src              # 手→股归一
    assert "B246/EM-03" in src
    assert "×100 股归一 B246/EM-03" in src                        # 头注口径更新


def test_g148_6_em03_volume_unit_whitebox():
    """⑥ EM-03 白盒 + 家族对照：_row_to_raw（东财 hist）volume ×100 手→股（123→
    12300）vs _sina_row_to_raw（sina）volume 股原生 ⛔ ×100（456→456）——两适配器
    单位异构如实在场（B086/B088 修数同族——库内主口径 = 股）。"""
    mod = _load("bjb_expand_b246_g148", "bjb_expand.py")
    r = {"日期": "2026-01-05", "开盘": "10.0", "最高": "11.0", "最低": "9.0",
         "收盘": "10.5", "成交量": 123, "成交额": "1000.0"}
    x = mod._row_to_raw("920001", r)
    assert x.volume == 12300                                      # 东财 hist 手→股 ×100
    assert str(x.close) == "10.5"
    s = {"date": "2026-01-05", "open": "10.0", "high": "11.0", "low": "9.0",
         "close": "10.5", "volume": 456, "amount": "1000.0"}
    y = mod._sina_row_to_raw("920001", s)
    assert y.volume == 456                                        # sina 股原生 ⛔ ×100（家族对照）
