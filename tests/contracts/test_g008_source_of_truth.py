# G008 证人：契约单一出处（D30）。
# 正件：contracts（pydantic）字段集合 == kernel dataclass 字段集合（逐型对拍）
# + Enum/Literal 值集对拍 + 生成器复跑逐型含 interface 与字段 + TS 映射规则单测
# + 真实仓单一出处闸绿。
# 变异臂：① 手写第二份 TS（白名单外 export interface Bar）⇒ 检查闸红（try/finally 清理，G010 教训）
# ② 本地假模型字段漂移 ⇒ 对拍函数红。
import dataclasses
from decimal import Decimal
from pathlib import Path
from typing import Literal, get_args

import pytest
from pydantic import BaseModel

from contracts import models as C
from contracts.generate import (assert_fields_aligned, check_single_source,
                                generate, ts_type)
from kernel import types as K

_PAIRS = [
    (K.Bar, C.Bar), (K.OrderIntent, C.OrderIntent), (K.CostBreakdown, C.CostBreakdown),
    (K.Fill, C.Fill), (K.Reject, C.Reject), (K.Position, C.Position),
    (K.ShortPosition, C.ShortPosition), (K.AccountState, C.AccountState),
    (K.StepResult, C.StepResult),
    (K.CorporateAction, C.CorporateAction), (K.FeeTable, C.FeeTable),
    (K.MarketProfile, C.MarketProfile),
]


def test_field_sets_aligned_with_kernel():
    for kcls, ccls in _PAIRS:
        assert_fields_aligned(kcls, ccls)


def test_enum_literal_value_sets_aligned():
    for enum_cls, lit in [(K.Side, C.Side), (K.OrderType, C.OrderType),
                          (K.Tif, C.Tif), (K.RejectReason, C.RejectReason)]:
        assert {m.value for m in enum_cls} == set(get_args(lit))


def test_generated_ts_covers_all_models():
    ts = generate()
    for ccls in C.WIRE_MODELS:
        assert f"export interface {ccls.__name__} " in ts, f"⛔ 生成物缺 {ccls.__name__}"
        for name in ccls.model_fields:
            assert name in ts
    assert "AUTO-GENERATED" in ts
    assert len(C.WIRE_MODELS) == 18   # B144：+ManualMetrics/OracleUpperBound/GeneratorDividend/GeneratorManual（14→18——二期 D163/D165；无 kernel 对应 = Experiment/ModelRegistry 先例）


def test_ts_mapping_rules():
    assert ts_type(Decimal, frozenset()) == "string"
    assert ts_type(Decimal | None, frozenset()) == "string | null"
    assert ts_type(list[str], frozenset()) == "string[]"
    assert ts_type(dict[str, float], frozenset()) == "Record<string, number>"
    assert ts_type(list[tuple[str, Decimal]], frozenset()) == "[string, string][]"
    assert ts_type(tuple[str, int], frozenset()) == "[string, number]"
    assert ts_type(Literal["BUY", "SELL"], frozenset()) == '"BUY" | "SELL"'
    assert ts_type(tuple[str, ...], frozenset()) == "string[]"


def test_real_repo_single_source_green():
    check_single_source(root=Path(__file__).resolve().parents[2])


def test_mutation_arm_second_handwritten_ts_red(tmp_path):
    fake = tmp_path / "fake_root" / "apps" / "web"
    fake.mkdir(parents=True)
    (fake / "manual.ts").write_text("export interface Bar { fake: string }\n",
                                    encoding="utf-8")
    try:
        with pytest.raises(AssertionError):
            check_single_source(root=tmp_path / "fake_root")
    finally:
        pass  # tmp_path 由 pytest 清理；伪造树不入真实仓


def test_mutation_arm_field_drift_red():
    class DriftFill(BaseModel):
        order_id: str
        ts: str
        qty: int

    with pytest.raises(AssertionError):
        assert_fields_aligned(K.Fill, DriftFill)