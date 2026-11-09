# G031 证人：锚点 ⛔ 前视（D35；docs/05 §2.3：未来 bar 注入生成器可见范围 ⇒ ⛔ 改变输出）。
# generate 显式过滤 ts > t_anchor（G031 防线）⇒ 注入未来行输出逐字节不变；防线后空锚点 raise。
import pytest

from conftest import rows_to_RV
from synth.generate import generate, rows_sha

T_ANCHOR = "2024-12-31"


def test_future_rows_do_not_change_output(anchor_rows):
    rows, _ = anchor_rows
    base = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g031")
    poisoned = rows + [{"ts": "9999-12-31", "symbol_id": s, "close": 99999.0,
                        "volume": 1.0} for s in ("SYM00", "SYM01")]
    out = generate(poisoned, t_anchor=T_ANCHOR, n_days=100, seed="g031")
    assert rows_sha(base) == rows_sha(out)                 # 未来行 ⛔ 影响
    assert len(out) == 100 * 8                             # n_days × N_SYM 全量 bar（⚠ 收益行数=(n_days-1)×8，口径在 rows_to_RV）


def test_mutation_arm_anchor_filter_empties(anchor_rows):
    rows, _ = anchor_rows
    with pytest.raises(ValueError):
        generate(rows, t_anchor="2000-01-01", n_days=10, seed="g031")  # 全部被防线滤掉


def test_mutation_arm_future_ts_inside_anchor_range_filtered(anchor_rows):
    # 未来行混进锚点「窗口内日期段」的尾部（ts > t_anchor 但不越界到 9999）⇒ 同样被滤
    rows, ts_list = anchor_rows
    base = generate(rows, t_anchor=T_ANCHOR, n_days=100, seed="g031")
    idx = ts_list.index(T_ANCHOR)
    extra = rows[-100:] + [{"ts": ts, "symbol_id": "SYM00", "close": 1.0,
                            "volume": 1.0} for ts in ts_list[idx + 1:idx + 6]]
    out = generate(rows + extra, t_anchor=T_ANCHOR, n_days=100, seed="g031")
    assert rows_sha(base) == rows_sha(out)