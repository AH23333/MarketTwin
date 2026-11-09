# G036 证人：试验记账 N（D29；work/01 §4 Experiment 契约）。
# 正件：N 次 ⇒ 账上 N 条、record 返回记账后 N、(account, season) 分账独立。
# 变异臂：① 重置类途径 ⛔ 存在 + 重开连接 N 不归零（客户端 ⛔ 重置）② 非 purged 切分记账口拒绝
# ③ DSR 随 N 降（SR̂₀ 随 N 增 ⇒ DSR 降）。
import pytest

from experiment.dsr import dsr
from experiment.ledger import SPLIT_PURGED_EMBARGO, ExperimentLedger


def _rec(i, **over):
    base = dict(account_id="A", season_id="S1", strategy_hash="h", params_hash="p",
                train_window="2025-01..2025-06", valid_window="2025-07..2025-09",
                split=SPLIT_PURGED_EMBARGO, metrics={"sharpe": 1.0 + i / 100},
                created_at=f"2026-11-09T00:00:{i:02d}")
    base.update(over)
    return base


def test_record_n_times_count_n(tmp_path):
    lg = ExperimentLedger(tmp_path / "exp.sqlite")
    ns = [lg.record(**_rec(i)) for i in range(5)]
    assert ns == [1, 2, 3, 4, 5]
    assert lg.count("A", "S1") == 5


def test_accounts_partitioned(tmp_path):
    lg = ExperimentLedger(tmp_path / "exp.sqlite")
    lg.record(**_rec(0))
    lg.record(**_rec(1, account_id="B"))
    lg.record(**_rec(2, season_id="S2"))
    assert (lg.count("A", "S1"), lg.count("B", "S1"), lg.count("A", "S2")) == (1, 1, 1)


def test_no_reset_path_and_persistence(tmp_path):
    p = tmp_path / "exp.sqlite"
    lg = ExperimentLedger(p)
    for i in range(3):
        lg.record(**_rec(i))
    for m in ("delete", "reset", "clear", "wipe", "truncate"):
        assert not hasattr(lg, m), f"Ledger ⛔ 暴露 {m}（客户端 ⛔ 重置）"
    assert ExperimentLedger(p).count("A", "S1") == 3


def test_mutation_arm_nonpurged_split_rejected(tmp_path):
    lg = ExperimentLedger(tmp_path / "exp.sqlite")
    with pytest.raises(ValueError):
        lg.record(**_rec(0, split="RANDOM_KFOLD"))


def test_mutation_arm_reopen_does_not_reset(tmp_path):
    p = tmp_path / "exp.sqlite"
    ExperimentLedger(p).record(**_rec(0))
    assert ExperimentLedger(p).count("A", "S1") == 1


def test_dsr_decreases_with_n(tmp_path):
    lg = ExperimentLedger(tmp_path / "exp.sqlite")
    for i in range(5):
        lg.record(**_rec(i))
    n_small = lg.count("A", "S1")
    for i in range(5, 50):
        lg.record(**_rec(i))
    n_big = lg.count("A", "S1")
    assert (n_small, n_big) == (5, 50)
    d_small = dsr(2.5, 0.5, n_small, 1250, -3.0, 10.0)[0]
    d_big = dsr(2.5, 0.5, n_big, 1250, -3.0, 10.0)[0]
    assert d_big < d_small