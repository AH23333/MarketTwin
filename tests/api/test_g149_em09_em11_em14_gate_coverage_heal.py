# tests/api/test_g149_em09_em11_em14_gate_coverage_heal.py —— G149 EM-09/11/14 三小刀棘轮
# B247/D253（zcode 卷 11 三条 S3 确证）：EM-09 px_matrix docstring 承诺「非正价 raise」
# 但实现只查 NaN——dsl.py 只覆盖 DSL 路径，ml_lab weights 重跑路径零 close→inf→
# NaN Sharpe 入 ExperimentLedger；EM-11 upsert_actions/upsert_trade_dates 不校验
# board/market 值域（upsert_bars 同款闸缺位——非法值 REPLACE 成功但读面永不可见的
# 幽灵行）+ export_parquet f-string 拼路径（含单引号即 SQL 断裂）；EM-14
# expand_universe 增量面只回补「新符号」——存量符号部分覆盖零修复路径（终审计
# gap_symbols 只报不修）。
# 加载：importlib 现读 pipelines/expand_universe.py（G138/G143/G146/G147/G148 先例）；
# 网络全桩（⛔ 真网络）+ tmp Store（seed 与回补同库）。
import datetime as dt
import importlib.util
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PIPE = ROOT / "pipelines"
PKG = ROOT / "packages"


def _load(alias, fname):
    if str(PIPE) not in sys.path:
        sys.path.insert(0, str(PIPE))
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))
    spec = importlib.util.spec_from_file_location(alias, PIPE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bar(sym, ts, close):
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=close, high=close + D("0.5"), low=close - D("0.5"),
                close=close, volume=1000, amount=D("10000"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="g149-seed", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc), freshness="DELAYED")


def test_g149_1_em09_px_gate_source_anchor():
    """① EM-09 源码锚：px_matrix 非正价闸 `(px <= 0).any()` 在场 + B247/EM-09
    批注锚 + ml_lab weights 路径消费 px_matrix（一处修两路结构锚）。"""
    src = (PKG / "experiment" / "runner.py").read_text(encoding="utf-8")
    assert "if (px <= 0).any():" in src                       # 非正价闸
    assert "bars ⛔ 非正价（px ≤ 0——回测前提）" in src        # 闸语
    assert "B247/EM-09" in src                                # 批注锚
    ml = (PKG / "api" / "ml_lab.py").read_text(encoding="utf-8")
    assert "from experiment.runner import px_matrix" in ml    # weights 路径同闸覆盖


def test_g149_2_em09_px_gate_whitebox():
    """② EM-09 白盒：px_matrix 三态——正常 2×2 矩阵通过；close ≤ 0 ⇒ ValueError
    「非正价」（原伤：只查 NaN ⇒ 零/负价过闸 → inf → NaN Sharpe）；缺格 ⇒ ValueError
    「缺格」（既有闸维持——语义零漂移）。"""
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))
    from experiment.runner import px_matrix
    ok = [dict(symbol_id="A", ts="2026-01-05", close=D("10")),
          dict(symbol_id="A", ts="2026-01-06", close=D("11")),
          dict(symbol_id="B", ts="2026-01-05", close=D("20")),
          dict(symbol_id="B", ts="2026-01-06", close=D("21"))]
    tss, syms, px = px_matrix(ok)
    assert tss == ["2026-01-05", "2026-01-06"] and syms == ["A", "B"]
    with pytest.raises(ValueError, match="非正价"):
        px_matrix(ok[:3] + [dict(symbol_id="B", ts="2026-01-06", close=D("0"))])
    with pytest.raises(ValueError, match="非正价"):
        px_matrix(ok[:3] + [dict(symbol_id="B", ts="2026-01-06", close=D("-1"))])
    with pytest.raises(ValueError, match="缺格"):
        px_matrix(ok[:3])                                     # B@01-06 缺（NaN 闸维持）


def test_g149_3_em11_board_market_gate_source_anchor():
    """③ EM-11 源码锚：upsert_actions board 值域闸 + upsert_trade_dates market
    值域闸（schema.MARKET_VALUES 单源）+ export_parquet COPY 参数化（旧 f-string
    路径拼接形退场）+ B247/EM-11 批注锚。"""
    src = (PKG / "store" / "db.py").read_text(encoding="utf-8")
    assert "raise ValueError(f\"非法 board：{r['board']}\")" in src   # actions 闸
    assert "raise ValueError(f\"非法 market：{market}\")" in src      # 日历闸
    assert 'from .schema import (BARS_COLUMNS, BARS_DDL, BOARD_VALUES, FRESHNESS_VALUES,\n                     MARKET_VALUES' in src  # 值域单源接线
    assert 'COPY {table} TO ? (FORMAT PARQUET)' in src               # 参数化
    assert "COPY {table} TO '" not in src                           # 旧拼接形退场
    assert "B247/EM-11" in src
    sch = (PKG / "store" / "schema.py").read_text(encoding="utf-8")
    assert 'MARKET_VALUES = ("CN_A", "US_EQ")' in sch                # 值域单源声明


def test_g149_4_em11_board_market_gate_e2e(tmp_path):
    """④ EM-11 e2e：非法 board/market 写入口 ValueError（且零行入库——闸在写前）；
    合法值照常；export_parquet 含单引号路径不断裂（参数化 COPY——原伤 f-string
    拼 SQL 断裂）。"""
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))
    from store import Store
    st = Store(tmp_path / "g149.duckdb")
    # 非法 board：闸在 executemany 前 ⇒ 幽灵行零入库（fail-fast 全拒）
    with pytest.raises(ValueError, match="非法 board"):
        st.upsert_actions([
            dict(board="LIVE", symbol_id="000403", ts="2025-06-04", type="SPLIT",
                 per_share_cash=None, split_ratio=None, source_id="g149"),
            dict(board="TYPO", symbol_id="000403", ts="2025-06-05", type="DIVIDEND",
                 per_share_cash=D("0.1"), split_ratio=None, source_id="g149")])
    assert st.con.execute("SELECT count(*) FROM corporate_actions").fetchone()[0] == 0
    # 合法 board 照常入库
    n = st.upsert_actions([
        dict(board="LIVE", symbol_id="000403", ts="2025-06-04", type="SPLIT",
             per_share_cash=None, split_ratio="1.4", source_id="g149")])
    assert n == 1
    # 非法 market：日历闸（原伤：拼错 market REPLACE 成功 ⇒ 日历读面永不可见）
    with pytest.raises(ValueError, match="非法 market"):
        st.upsert_trade_dates("CN_A_TYPO",
                              [(dt.date(2026, 1, 5), True)], "g149")
    assert st.con.execute("SELECT count(*) FROM trade_dates").fetchone()[0] == 0
    n = st.upsert_trade_dates("CN_A", [(dt.date(2026, 1, 5), True)], "g149")
    assert n == 1 and st.is_trading_day("CN_A", "2026-01-05") is True
    # export_parquet 单引号路径（参数化 COPY——原伤 f-string 断裂）
    out = tmp_path / "qu'o"
    written = st.export_parquet(out)
    assert len(written) == 4 and all(Path(w).exists() for w in written)
    st.close()


def test_g149_5_em14_heal_path_source_anchor():
    """⑤ EM-14 源码锚：rebuild_symbol 抽出（delta/heal 共用单源）+ heal_syms
    判定（0 < 行数 < exp_days）+ heal 循环/heal_totals 落账 + B247/EM-14 批注锚。"""
    src = (PIPE / "expand_universe.py").read_text(encoding="utf-8")
    assert "def rebuild_symbol(" in src                          # 回补单源抽出
    assert ("heal_syms = [s for s in syms if 0 < row_counts.get(s, 0) < exp_days]"
            in src)                                              # 存量缺口判定
    assert 'rep["heal_totals"] = heal_agg' in src                # heal 落账
    assert 'heal_agg["residual_gaps"] += rec.get("residual", 0)' in src
    assert "B247/EM-14" in src                                   # 批注锚
    assert 'rec = rebuild_symbol(store, pipe, sym, START, last_exp)' in src  # 双循环共用


def test_g149_6_em14_rebuild_symbol_e2e(tmp_path, monkeypatch):
    """⑥ EM-14 e2e：rebuild_symbol 桩跑（akshare 桩零新增 + baostock 桩补缺口）——
    存量 3/5 覆盖符号 gap_before==2 ⇒ 差集补取 bs_delta==2 ⇒ residual==0 全窗愈合
    （原伤：存量部分覆盖零修复路径——终审计只报不修）。"""
    mod = _load("expand_universe_b247_g149", "expand_universe.py")
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))
    from data.provider import RawBar
    from store import Store

    days = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    st = Store(tmp_path / "g149heal.duckdb")
    st.upsert_trade_dates("CN_A",
                          [(dt.date.fromisoformat(d), True) for d in days], "g149")
    st.upsert_bars([_bar("600000", d, D("10")) for d in days[:3]])   # 3/5 部分覆盖

    class _FakePipe:                                                  # akshare 桩：零新增
        def bars(self, *a, **k):
            return None

    class _FakeBs:                                                    # baostock 桩：补 2 缺口
        def fetch_bars(self, syms, start, end):
            return [RawBar(symbol_id="600000", ts=d, open=D("10"), high=D("10.5"),
                           low=D("9.5"), close=D("10"), volume=1000, amount=D("10000"))
                    for d in days[3:]]

    monkeypatch.setattr(mod, "BaostockProvider", _FakeBs)
    rec = mod.rebuild_symbol(st, _FakePipe(), "600000", days[0], days[-1])
    assert rec["gap_before"] == 2                # 缺口显式（3/5 覆盖 → 差集 2 日）
    assert rec["bs_delta"] == 2                  # D31 差集只落缺口
    assert rec["residual"] == 0                  # 残差复算归零（愈合）
    assert len(st.read_bars("LIVE", "600000", days[0], days[-1])) == 5  # 库内 5/5
    assert mod.missing_days(st, "600000", days[0], days[-1]) == []
    st.close()
