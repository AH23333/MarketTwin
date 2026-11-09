# G046 证人：揭示公平（D46）——确定性调度表、顺序逐日揭示、byok ⛔ 加速。
# 变异臂：byok=True ⇒ raise（BYOK ⛔ 触及揭示时序）；n_days<1 / season_id 空 ⇒ raise。
import pytest

from season.reveal import reveal_schedule


def test_schedule_deterministic_and_sequential():
    a = reveal_schedule("S1", 246)
    b = reveal_schedule("S1", 246)
    assert a == b                                          # 同季同参数 ⇒ 逐项相等
    assert a[0] == ("B-0001", 1) and a[-1] == ("B-0246", 246)
    assert [rel for rel, _ in a] == [f"B-{i + 1:04d}" for i in range(246)]
    assert [day for _, day in a] == list(range(1, 247))    # 顺序逐日揭示


def test_schedule_rel_idx_aligned_with_blind():
    # rel 格式与 blind.obfuscate 对齐（B-0001 形，同 schema 口径）
    a = reveal_schedule("S1", 3)
    assert [rel for rel, _ in a] == ["B-0001", "B-0002", "B-0003"]


def test_mutation_arm_byok_cannot_accelerate():
    with pytest.raises(ValueError):
        reveal_schedule("S1", 246, byok=True)              # ⛔ BYOK 加速揭示


def test_mutation_arm_invalid_params_raise():
    with pytest.raises(ValueError):
        reveal_schedule("S1", 0)
    with pytest.raises(ValueError):
        reveal_schedule("", 10)