# G038 证人：切分 ⛔ 泄漏（purged+embargoed CV，D28）。
# 正件：逐折 train∩test=∅、purge/embargo 边界、按日期数定折、日期恰好各入一 test 段。
# 变异臂：交替取样（随机 K-fold 退化形状）在 label_horizon>0 场景必泄漏而 purged_kfold 不泄漏；
#         参数不合法/乱序重复/折训练集吃空 ⇒ raise。
from hypothesis import given, settings, strategies as st
import pytest

from backtest.split import purged_kfold


def test_folds_partition_and_no_overlap():
    dates = list(range(10))
    plans = purged_kfold(dates, 2, label_horizon=1, embargo=1)
    assert [len(p.test_dates) for p in plans] == [5, 5]
    for p in plans:
        assert not (set(p.train_dates) & set(p.test_dates))
    assert 4 not in plans[1].train_dates and set(plans[1].train_dates) == {0, 1, 2, 3}
    assert 5 not in plans[0].train_dates and set(plans[0].train_dates) == {6, 7, 8, 9}


def test_dates_assigned_exactly_once():
    dates = list(range(7))
    plans = purged_kfold(dates, 3)
    all_test = [d for p in plans for d in p.test_dates]
    assert sorted(all_test) == dates


@pytest.mark.parametrize("kwargs", [
    dict(dates=[3, 1, 2], n_splits=2),
    dict(dates=[1, 2, 2, 3], n_splits=2),
    dict(dates=[1, 2, 3], n_splits=1),
    dict(dates=[1, 2, 3], n_splits=4),
    dict(dates=[1, 2, 3], n_splits=2, label_horizon=-1),
])
def test_invalid_inputs_raise(kwargs):
    with pytest.raises(ValueError):
        purged_kfold(**kwargs)


def test_train_eaten_by_purge_raises():
    with pytest.raises(ValueError):
        purged_kfold(list(range(4)), 2, label_horizon=10)


@settings(max_examples=100, deadline=None)
@given(n=st.integers(min_value=4, max_value=60),
       k=st.integers(min_value=2, max_value=6),
       h=st.integers(min_value=0, max_value=3),
       e=st.integers(min_value=0, max_value=3))
def test_property_partition_no_overlap_no_label_leak(n, k, h, e):
    if n < k:
        return
    try:
        plans = purged_kfold(list(range(n)), k, label_horizon=h, embargo=e)
    except ValueError:
        return  # purge/embargo 吃空折训练集 ⇒ 实现 raise（正确行为，由 raise 测试覆盖）
    seen = []
    for p in plans:
        assert p.test_dates and p.train_dates
        assert not (set(p.train_dates) & set(p.test_dates))
        test_set = set(p.test_dates)
        for t in p.train_dates:
            assert not any((t + i) in test_set for i in range(1, h + 1))
        seen.extend(p.test_dates)
    assert sorted(seen) == list(range(n))


def test_mutation_arm_naive_split_leaks():
    # 「随机 K-fold」退化形状：按行交替取样（train=奇数位，test=偶数位）⇒ ts 交错。
    # 标签窗口 1 日 ⇒ train 日期 0 的标签 {1} 落进 test ⇒ 泄漏成立；该形状 ⛔ 进平台（D28）。
    dates = list(range(6))
    test_dates = {0, 2, 4}
    train_dates = {1, 3, 5}
    horizon = 1
    assert any((t + i) in test_dates for t in train_dates for i in range(1, horizon + 1))
    # 同数据 purged_kfold（带 horizon）：逐折标签窗口与 test 恒不相交
    plans = purged_kfold(dates, 3, label_horizon=horizon)
    for p in plans:
        assert not any((t + i) in set(p.test_dates)
                       for t in p.train_dates for i in range(1, horizon + 1))