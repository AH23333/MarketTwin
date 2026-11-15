# G076 证人：T1 积木 DSL 白名单解释器（D167；docs/07 §一 T1）。
# 正件：白名单 15 算子注册表 / 类别链 / 参数域 / 因果窗口（None 诚实缺省）/
#   截面确定性（值降序 + 平局字典序首）/ top_k 端到端逐 bar 手算 / 确定性两跑。
# 变异臂：① eval/exec/__import__ 白名单外拒 ② 参数走私/域外拒（bool 陷阱）③ I6 键拒
#   ④ 结构上限拒（节点数/深度——DoS 防线）⑤ 非仓位根拒（I4）⑥ 类别链断裂拒
#   ⑦ 数据面防线（长度对齐/非正价/非有限）拒。
import math

import pytest

from experiment.dsl import (
    MAX_DEPTH, OP_NAMES, _eval_series, interpret_dsl, validate_dsl,
)


def _op(op, args=(), **params):
    return {"op": op, "args": list(args), "params": params}


def _top_k(inner, k=2, rp=1):
    return _op("top_k", [inner], k=k, rebalance_period=rp)


_TS = [f"B-{i:04d}" for i in range(6)]
_PX = {  # 3 symbol × 6 bar 手算盘（单调涨/震荡跌/缺 bar None）
    "SYM_A": [10.0, 11.0, 12.0, 13.0, 14.0, 15.0],
    "SYM_B": [20.0, 19.0, 21.0, 18.0, 22.0, 17.0],
    "SYM_C": [5.0, None, 6.0, 6.0, 7.0, 8.0],      # t=1 缺 bar ⇒ None 诚实传播
}


# ---------------- 白名单 / 参数域 ----------------

@pytest.mark.parametrize("evil", ["eval", "exec", "__import__", "open", "nonexistent_op"])
def test_mutation_arm_whitelist_rejects(evil):
    with pytest.raises(ValueError, match="白名单外"):
        validate_dsl(_op(evil))


def test_whitelist_first_batch_fifteen_ops():
    assert OP_NAMES == frozenset({
        "close", "const", "returns", "sma", "ema", "stdev", "cs_rank",
        "gt", "lt", "cross_above", "cross_below", "and", "or", "not", "top_k"})
    assert "seed" not in OP_NAMES and "hmac" not in OP_NAMES   # I6 面 ⛔ 算子名


@pytest.mark.parametrize("bad_n", [0, -1, 2.5, True, "3"])
def test_mutation_arm_param_domain(bad_n):
    with pytest.raises(ValueError, match="域外"):
        validate_dsl(_op("sma", [_op("close")], n=bad_n))


def test_mutation_arm_param_smuggling_rejected():
    tree = _op("sma", [_op("close")], n=3, center=True)   # rolling(center=True) ⛔——T1 层结构性杜绝
    with pytest.raises(ValueError, match="未声明"):
        validate_dsl(tree)


@pytest.mark.parametrize("bad_v", [float("nan"), float("inf"), "x", True])
def test_mutation_arm_const_nan_inf_rejected(bad_v):
    with pytest.raises(ValueError, match="域外"):
        validate_dsl(_op("const", v=bad_v))


def test_mutation_arm_i6_keys_rejected():
    for key in ("seed", "server_secret", "hmac_key"):
        with pytest.raises(ValueError, match="I6"):
            validate_dsl({**_top_k(_op("close")), "params": {
                "k": 1, "rebalance_period": 1, key: 1}})


# ---------------- 结构上限（DoS 防线） ----------------

def test_mutation_arm_node_cap_rejected():
    node = _op("gt", [_op("const", v=1), _op("const", v=0)])   # bool 叶（3 节点）
    for _ in range(5):   # 满二叉 or 树：31 or + 32 gt + 64 const = 127 节点、深度 7 ≤ 8
        node = _op("or", [node, node])
    with pytest.raises(ValueError, match="节点数"):
        validate_dsl(node)   # 深度合规 ⇒ 节点数上限爆


def test_mutation_arm_depth_cap_rejected():
    node = _op("close")
    for _ in range(MAX_DEPTH + 2):
        node = _op("stdev", [node], n=1)
    with pytest.raises(ValueError, match="深度"):
        validate_dsl(node)


# ---------------- 类别链 / 根语义（I4） ----------------

def test_mutation_arm_kind_chain_bool_required():
    with pytest.raises(ValueError, match="类别"):
        validate_dsl(_op("and", [_op("close"), _op("close")]))


def test_mutation_arm_kind_chain_num_required():
    with pytest.raises(ValueError, match="类别"):
        validate_dsl(_op("gt", [_op("and", [_op("const", v=1), _op("const", v=1)]),
                                _op("const", v=0)]))


def test_mutation_arm_top_k_nested_rejected():
    with pytest.raises(ValueError, match="类别"):
        validate_dsl(_top_k(_top_k(_op("close"))))   # weights ⛔ 作输入——top_k 必须根


def test_mutation_arm_non_weights_root_rejected():
    with pytest.raises(ValueError, match="top_k"):
        validate_dsl(_op("sma", [_op("close")], n=3))


# ---------------- 因果窗口 / None 传播（诚实缺省） ----------------

def test_sma_causal_window_all_none_keeps_cash():
    r = interpret_dsl(_top_k(_op("sma", [_op("close")], n=3), k=3, rp=6), _PX, _TS)
    # rp=6 ⇒ 仅 t=0 重选；sma(3) 在 t=0 无完整窗口 ⇒ 候选空 ⇒ 全现金（⛔ 假值选股）
    assert all(w == 0.0 for w in r[0].values())
    assert all(w == 0.0 for w in r[5].values())      # t=5 非重选 bar ⇒ 保持空仓


def test_returns_causal_none_propagation():
    out = _eval_series(_op("returns", [_op("close")], n=2), _PX, len(_TS))
    assert out["SYM_A"] == [None, None, 12 / 10 - 1, 13 / 11 - 1, 14 / 12 - 1, 15 / 13 - 1]
    assert out["SYM_C"][2] == pytest.approx(6 / 5 - 1)   # x[t-2]=x[0]=5 在 ⇒ 不断
    assert out["SYM_C"][3] is None                       # x[t-2]=x[1]=None ⇒ 断（⛔ 假值）


def test_gt_none_propagation_and_hand_calc():
    out = _eval_series(_op("gt", [_op("close"), _op("const", v=12)]), _PX, len(_TS))
    assert out["SYM_A"] == [False, False, False, True, True, True]
    assert out["SYM_C"][1] is None      # 缺 bar ⇒ None（⛔ 默认 False 假值）


def test_cross_above_hand_calc():
    px = {"S": [1.0, 2.0, 3.0, 2.5, 2.0, 1.0]}
    out = _eval_series(_op("cross_above", [_op("close"), _op("const", v=2.0)]), px, len(_TS))
    # t=1 价=阈未越（2>2 F）；t=2 越上（prev 2≤2 且 3>2）——仅 t=2 上穿
    assert out["S"] == [None, False, True, False, False, False]


def test_ema_causal_seed_equals_sma():
    span = 3
    out = _eval_series(_op("ema", [_op("close")], span=span), _PX, len(_TS))
    assert out["SYM_A"][0] is None and out["SYM_A"][1] is None    # 未 seed ⇒ None
    assert out["SYM_A"][2] == pytest.approx((10 + 11 + 12) / 3)   # seed = sma(span)
    a = 2.0 / (span + 1)
    assert out["SYM_A"][3] == pytest.approx(a * 13 + (1 - a) * out["SYM_A"][2])


def test_stdev_population_window():
    out = _eval_series(_op("stdev", [_op("close")], n=2), _PX, len(_TS))
    assert out["SYM_A"][0] is None
    assert out["SYM_A"][1] == pytest.approx(0.5)                  # |10-11|/2 总体 sd
    assert out["SYM_A"][2] == pytest.approx(0.5)


def test_cs_rank_desc_tie_dict_order():
    px = {"A": [1.0] * 6, "B": [3.0] * 6, "C": [3.0] * 6}
    out = _eval_series(_op("cs_rank", [_op("close")]), px, len(_TS))
    # 值降序名次：B/C 平 3.0 ⇒ 平局字典序 B=0, C=1；A 最小 = 2
    assert out["A"][5] == 2.0 and out["B"][5] == 0.0 and out["C"][5] == 1.0


def test_bool_ops_and_or_not_hand_calc():
    g = _op("gt", [_op("close"), _op("const", v=12)])   # SYM_A [F,F,F,T,T,T]
    l = _op("lt", [_op("close"), _op("const", v=11)])   # SYM_A [T,F,F,F,F,F]
    assert _eval_series(_op("and", [g, l]), _PX, len(_TS))["SYM_A"] == \
        [False, False, False, False, False, False]
    assert _eval_series(_op("or", [g, l]), _PX, len(_TS))["SYM_A"] == \
        [True, False, False, True, True, True]
    not_g = _eval_series(_op("not", [g]), _PX, len(_TS))
    assert not_g["SYM_A"] == [True, True, True, False, False, False]
    assert not_g["SYM_C"][1] is None


# ---------------- top_k 端到端（I4 目标仓位） ----------------

def test_top_k_end_to_end_hand_calc():
    # returns(1)：t=1 起 A=+10%,B=−5%,C=None；rp=2 ⇒ t=0/2/4 重选，间隔保持
    r = interpret_dsl(_top_k(_op("returns", [_op("close")], n=1), k=2, rp=2), _PX, _TS)
    w0 = {"SYM_A": 0.0, "SYM_B": 0.0, "SYM_C": 0.0}       # t=0：候选全空（returns 需 t≥1）⇒ 空仓
    assert r[0] == w0
    assert r[1] == w0                                     # rp=2 保持（非重选 bar）
    # t=2 重选：A=12/11−1≈+9.09% B=21/19−1≈+10.53% C=None（t=1 缺 bar断链）⇒ 前二 = B,A
    assert r[2] == {"SYM_A": 0.5, "SYM_B": 0.5, "SYM_C": 0.0}
    assert r[3] == r[2]                                   # 间隔保持
    # t=4 重选：A≈+7.69% B≈+22.2% C≈+16.7% ⇒ 前二 = B,C
    assert r[4] == {"SYM_A": 0.0, "SYM_B": 0.5, "SYM_C": 0.5}
    assert r[5] == r[4]


def test_top_k_fewer_candidates_leaves_cash_honest():
    # k=3 但 t=2 候选仅 2（SYM_C 缺 bar断链）⇒ 每选中 1/3、权重和 2/3（现金余量诚实 ⛔ 凑满）
    r = interpret_dsl(_top_k(_op("returns", [_op("close")], n=1), k=3, rp=1), _PX, _TS)
    assert r[2] == {"SYM_A": 1 / 3, "SYM_B": 1 / 3, "SYM_C": 0.0}
    assert sum(r[2].values()) == pytest.approx(2 / 3)
    assert sum(r[5].values()) == pytest.approx(1.0)       # t=5 三候选齐 ⇒ 满仓


def test_determinism_two_runs_identical():
    tree = _top_k(_op("cs_rank", [_op("returns", [_op("close")], n=2)]), k=1, rp=1)
    assert interpret_dsl(tree, _PX, _TS) == interpret_dsl(tree, _PX, _TS)


# ---------------- 数据面防线 ----------------

def test_mutation_arm_bad_closes_rejected():
    tree = _top_k(_op("close"))
    with pytest.raises(ValueError, match="对齐"):
        interpret_dsl(tree, {"S": [1.0, 2.0]}, _TS)              # 长度失配
    with pytest.raises(ValueError, match="非正价格"):
        interpret_dsl(tree, {"S": [1.0, 0.0, 1.0, 1.0, 1.0, 1.0]}, _TS)
    with pytest.raises(ValueError, match="非有限"):
        interpret_dsl(tree, {"S": [1.0, math.inf, 1.0, 1.0, 1.0, 1.0]}, _TS)
    with pytest.raises(ValueError, match="非空"):
        interpret_dsl(tree, {}, _TS)
