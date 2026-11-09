# G039 证人：泄漏检查反例（D32；docs/07 §6.1）。
# 正件：shift(-1)/center=True/lead(/全样本 fit 各有红反例（R1–R4 各咬）。
# 变异臂：命中却 ⛔ 标红⇒红（shift(1)/center=False/X_train fit/切片 fit ⛔ 误杀）；
# 前视成交反例 = runner 可见性臂（D24 结构杜绝：策略 ⛔ 触达 bars[t+1]）。
from decimal import Decimal as D

from backtest.runner import run
from experiment.leak import leak_check
from kernel import Bar, FeeTable, MarketProfile

SRC_SHIFT = "y = df.close.shift(-1)"
SRC_SHIFT_KW = "y = df.close.shift(periods=-3)"
SRC_CENTER = "m = df.close.rolling(20, center=True).mean()"
SRC_LEAD = "x = lead(df.close, 1)"
SRC_FULLFIT = "sc = StandardScaler().fit(X)\nXs = sc.transform(X)"
SRC_OK_SHIFT = "y = df.close.shift(1)"
SRC_OK_CENTER = "m = df.close.rolling(20, center=False).mean()"
SRC_OK_TRAINFIT = "sc = StandardScaler().fit(X_train)\n"
SRC_OK_SLICEFIT = "sc = StandardScaler().fit(X_tr.iloc[:400])\n"

PROFILE = MarketProfile(market="CN_A", fees=FeeTable())


def _rule_hits(src):
    return [f.rule for f in leak_check(src)]


def test_r1_future_shift():
    assert "FUTURE_SHIFT" in _rule_hits(SRC_SHIFT)
    assert "FUTURE_SHIFT" in _rule_hits(SRC_SHIFT_KW)


def test_r2_centered_rolling():
    assert "CENTERED_ROLLING" in _rule_hits(SRC_CENTER)


def test_r3_lead():
    assert "LEAD_CALL" in _rule_hits(SRC_LEAD)


def test_r4_full_sample_fit():
    assert "FULL_SAMPLE_FIT" in _rule_hits(SRC_FULLFIT)


def test_mutation_arm_no_false_positive():
    # ⛔ 误杀臂：合法形态 ⛔ 标红
    assert _rule_hits(SRC_OK_SHIFT) == []
    assert _rule_hits(SRC_OK_CENTER) == []
    assert _rule_hits(SRC_OK_TRAINFIT) == []
    assert _rule_hits(SRC_OK_SLICEFIT) == []


def _bar(ts):
    return Bar(ts=ts, symbol_id="X", open=D("10"), high=D("11"), low=D("9"),
               close=D("10.5"), volume=1000)


def test_mutation_arm_runner_future_bars_unreachable():
    # 前视成交的输入面 = 未来 bar 数据触达。D24 visible_upto 截断 ⇒ 策略在最后可问时刻
    # 也只能看到 bars[:n-1]（⛔ bars[n-1]）——结构上 ⛔「用 bar t 数据成交于 t」的输入来源。
    bars = [_bar(f"2026-01-{d:02d}") for d in range(1, 6)]
    seen_last = [""]

    def snoop(state, visible):
        if visible:
            seen_last[0] = visible[-1].ts
        return []

    run(snoop, bars, PROFILE, universe_vintage="v1", survivorship_flag=False)
    assert seen_last[0] == bars[-2].ts          # 最后可问时刻的可见边界
    assert seen_last[0] != bars[-1].ts          # ⛔ 触达最后一根