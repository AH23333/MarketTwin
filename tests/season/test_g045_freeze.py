# G045 证人：模型冻结（D45）——幂等键三元组、N 继承、⛔ 旧模型复活。
# 正件：新冻结 idempotent=False + 同键再冻结 idempotent=True 且 experiment_N 继承（⛔ 覆盖）。
# 变异臂：params_hash 变 ⇒ 新条目（旧条目原样）；store ⛔ update/delete/drop/unfreeze；
# experiment_N=0 ⇒ raise。
import pytest

from conftest_season import SEASON, HASH1, HASH2, PARAMS1, PARAMS2, PARAMS3
from season.registry import ModelStore, assert_immutable_api


def _freeze(store, *, ph=PARAMS1, n=3, at="2026-11-09T00:00:00", sh=HASH1):
    return store.freeze(strategy_hash=sh, params_hash=ph,
                        feature_versions=["fv1"], season_id=SEASON,
                        experiment_N=n, frozen_at=at)


def test_freeze_new_and_get(tmp_path):
    store = ModelStore(tmp_path / "m.sqlite")
    rec = _freeze(store, n=3)
    assert rec["idempotent"] is False and rec["experiment_N"] == 3
    got = store.get(HASH1, PARAMS1, SEASON)
    assert got is not None and got["experiment_N"] == 3


def test_idempotent_refreeze_inherits_n(tmp_path):
    store = ModelStore(tmp_path / "m.sqlite")
    _freeze(store, n=3)
    again = _freeze(store, n=99)                            # 调用方传新 N
    assert again["idempotent"] is True
    assert again["experiment_N"] == 3                       # N 继承（服务端权威 ⛔ 覆盖）


def test_mutation_arm_params_change_creates_new_model(tmp_path):
    store = ModelStore(tmp_path / "m.sqlite")
    _freeze(store, ph=PARAMS1, n=3)
    new = _freeze(store, ph=PARAMS2, n=7)                   # 改参 ⇒ 新 model
    assert new["idempotent"] is False and new["experiment_N"] == 7
    old = store.get(HASH1, PARAMS1, SEASON)
    assert old is not None and old["experiment_N"] == 3     # 旧条目原样（⛔ 复活/修改）
    assert store.get(HASH1, PARAMS3, SEASON) is None


def test_mutation_arm_immutable_api(tmp_path):
    store = ModelStore(tmp_path / "m.sqlite")
    assert_immutable_api(store)                             # ⛔ update/delete/drop/unfreeze


def test_mutation_arm_unledgered_freeze_raise(tmp_path):
    store = ModelStore(tmp_path / "m.sqlite")
    with pytest.raises(ValueError):
        _freeze(store, n=0)                                 # ⛔ 未记账冻结