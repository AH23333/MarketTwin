# G033 证人：保留期 ⛔ 重叠（D38；docs/07 §3 末条「含 embargo」）。
# 正件：blind_period 切分 + assert_no_overlap 通过（BLIND 与 train/valid 无交集）。
# 变异臂：embargo≤0 / holdout_len≤0 / valid_end<train_end / 构造重叠区间 ⇒ 各自 raise。
import pytest

from blind.split import assert_no_overlap, blind_period

TRAIN = ("2026-01-01", "2026-06-30")
VALID = ("2026-07-01", "2026-09-30")


def test_blind_period_starts_after_embargo():
    b0, b1 = blind_period(TRAIN[1], VALID[1], embargo=5, holdout_len=60)
    assert b0 == "2026-10-06"          # valid_end(09-30) + embargo(5) + 1 天
    assert b1 == "2026-12-04"          # + 60 天保留期（含首日）


def test_no_overlap_passes():
    blind = blind_period(TRAIN[1], VALID[1], embargo=5, holdout_len=60)
    assert_no_overlap(TRAIN, VALID, blind)      # ⛔ raise 才算过


@pytest.mark.parametrize("embargo,holdout", [(0, 60), (-1, 60), (5, 0)])
def test_mutation_arm_invalid_params_raise(embargo, holdout):
    with pytest.raises(ValueError):
        blind_period(TRAIN[1], VALID[1], embargo=embargo, holdout_len=holdout)


def test_mutation_arm_valid_before_train_raise():
    with pytest.raises(ValueError):
        blind_period("2026-09-30", "2026-06-30", embargo=5, holdout_len=60)


def test_mutation_arm_overlap_detected():
    blind = ("2026-09-01", "2026-12-31")        # 与 valid [07-01..09-30] 重叠
    with pytest.raises(ValueError):
        assert_no_overlap(TRAIN, VALID, blind)