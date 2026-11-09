# G030 证人：可复现 sha（D35；docs/05 §5：同 seed + 同锚点 ⇒ 逐字节相同，⛔ 只比「看起来一样」）。
# 变异臂（正件对照）：换 seed ⇒ sha 必不同。
import pytest

from conftest import rows_to_RV
from synth.generate import generate, rows_sha

T_ANCHOR = "2024-12-31"



def test_same_seed_byte_identical(anchor_rows):
    rows, _ = anchor_rows
    a = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g030-a")
    b = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g030-a")
    assert rows_sha(a) == rows_sha(b)
    # 逐行逐字段硬比对（⛔ 只比 sha 的单点断言）
    assert len(a) == len(b)
    for ra, rb in zip(a, b):
        assert ra == rb


def test_mutation_arm_different_seed_differs(anchor_rows):
    rows, _ = anchor_rows
    a = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g030-a")
    c = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g030-c")
    assert rows_sha(a) != rows_sha(c)


def test_same_seed_different_anchor_window_differs(anchor_rows):
    rows, ts_list = anchor_rows
    a = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g030-a")
    t2 = ts_list[ts_list.index(T_ANCHOR) + 30]
    d = generate(rows, t_anchor=t2, n_days=100, seed="g030-a")   # 锚点变了 ⇒ 输出必变
    assert rows_sha(a) != rows_sha(d)