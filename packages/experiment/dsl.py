# T1 积木 DSL 白名单解释器（docs/07 §一 T1；D167；G076）。
# 形态 = JSON IR 算子树（前端拖拽积木 → 结构化 AST；⛔ eval/编译/执行任意代码）。
# 静态闸门 validate_dsl：白名单 / 类别链 / 参数域 / 结构上限 / I6 键扫描
#   ——leak.py R1–R4 是 Python 源码 AST 面；T1 面规则在本模块（白名单结构性杜绝
#   shift(-k)/center=True/lead：注册表根本不含此类算子/参数）。
# 解释器 interpret_dsl：逐 symbol 因果归约（窗口未满 ⇒ None 诚实缺省 ⛔ 假值）+
#   截面算子（cs_rank / top_k——值降序、平局 symbol 字典序首，确定性）。
# I4 语义：根算子必须 top_k——输出目标仓位序列，⛔ 输出成交价（docs/07 §一）。
# 回测 runner（走同一 kernel）/ API 端点 / 前端工作台 = 二期三期分期（D167）。
import math
from dataclasses import dataclass

MAX_NODES = 64    # DoS 防线（docs/03 §7 配额精神）
MAX_DEPTH = 8

_I6_KEYS = ("seed", "secret", "hmac")   # I6 泄漏键扫描（manual.py _assert_no_secret_leak 同构）


def _pos_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 1


def _finite_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


@dataclass(frozen=True)
class OpSpec:
    arity: int                          # args 定长
    arg_kinds: tuple[str, ...]          # 每位输入类别：'num' | 'bool'（'weights' ⛔ 作输入——top_k 必须根）
    out_kind: str                       # 'num' | 'bool' | 'weights'
    params: dict                        # param 名 → 校验器（未声明键 ⇒ 拒——参数走私防线）


# 白名单注册表（首批 15 算子——覆盖规则策略 80% 玩家，docs/07 §一 T1 行）。
# 滚动算子均因果（窗口 [t-n+1, t]），⛔ center / 未来 shift（结构性不存在）。
_OPS: dict[str, OpSpec] = {
    "close":       OpSpec(0, (), "num", {}),
    "const":       OpSpec(0, (), "num", {"v": _finite_num}),
    "returns":     OpSpec(1, ("num",), "num", {"n": _pos_int}),
    "sma":         OpSpec(1, ("num",), "num", {"n": _pos_int}),
    "ema":         OpSpec(1, ("num",), "num", {"span": _pos_int}),
    "stdev":       OpSpec(1, ("num",), "num", {"n": _pos_int}),
    "cs_rank":     OpSpec(1, ("num",), "num", {}),      # 截面降序名次 0=最大（平局字典序）
    "gt":          OpSpec(2, ("num", "num"), "bool", {}),
    "lt":          OpSpec(2, ("num", "num"), "bool", {}),
    "cross_above": OpSpec(2, ("num", "num"), "bool", {}),
    "cross_below": OpSpec(2, ("num", "num"), "bool", {}),
    "and":         OpSpec(2, ("bool", "bool"), "bool", {}),
    "or":          OpSpec(2, ("bool", "bool"), "bool", {}),
    "not":         OpSpec(1, ("bool",), "bool", {}),
    "top_k":       OpSpec(1, ("num",), "weights", {"k": _pos_int, "rebalance_period": _pos_int}),
}

OP_NAMES = frozenset(_OPS)


def _walk_strs(node) -> "list[str]":
    """收集树内全部 str 键与 str 值（I6 扫描面）。"""
    out: list[str] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(k, str):
                out.append(k)
            out.extend(_walk_strs(v))
    elif isinstance(node, list):
        for it in node:
            out.extend(_walk_strs(it))
    elif isinstance(node, str):
        out.append(node)
    return out


def _shape_check(node, depth: int, stats: list) -> str:
    """形校验 + 结构统计 + I6 扫描（递归）；返回根 op。"""
    if depth > MAX_DEPTH:
        raise ValueError(f"DSL 深度 {depth} > 上限 {MAX_DEPTH}（DoS 防线，D167）")
    if not isinstance(node, dict):
        raise ValueError(f"DSL 节点必须是 dict（算子树 IR），got {type(node).__name__}")
    stats[0] += 1
    if stats[0] > MAX_NODES:
        raise ValueError(f"DSL 节点数 > 上限 {MAX_NODES}（DoS 防线，D167）")
    for s in _walk_strs(node):
        low = s.lower()
        if any(k in low for k in _I6_KEYS):
            raise ValueError(f"DSL 树含 I6 泄漏键 {s!r}（seed/secret/hmac ⛔——G076）")
    op = node.get("op")
    if not isinstance(op, str):
        raise ValueError(f"DSL 节点缺 str 'op' 键，got {op!r}")
    args = node.get("args", [])
    if not isinstance(args, list):
        raise ValueError(f"算子 {op} 的 args 必须是 list，got {type(args).__name__}")
    params = node.get("params", {})
    if not isinstance(params, dict):
        raise ValueError(f"算子 {op} 的 params 必须是 dict，got {type(params).__name__}")
    for a in args:
        _shape_check(a, depth + 1, stats)
    return op


def validate_dsl(tree) -> None:
    """静态闸门：白名单 / 类别链 / 参数域 / 结构上限 / I6。命中 ⇒ ValueError（⛔ 上榜，docs/07 §6.1）。"""
    stats = [0]
    root_op = _shape_check(tree, 1, stats)

    def check(node, expected_kind: str | None) -> str:
        op = node["op"]
        spec = _OPS.get(op)
        if spec is None:
            raise ValueError(f"算子 {op!r} ⛔ 白名单外（T1 白名单 = {sorted(OP_NAMES)}，D167）")
        args = node.get("args", [])
        if len(args) != spec.arity:
            raise ValueError(f"算子 {op} 需要 {spec.arity} 个参数，got {len(args)}")
        params = node.get("params", {})
        declared = spec.params
        for k in params:
            if k not in declared:
                raise ValueError(f"算子 {op} 参数 {k!r} 未声明（⛔ 参数走私，D167）")
        for k, validator in declared.items():
            if k not in params:
                raise ValueError(f"算子 {op} 缺必填参数 {k!r}")
            if not validator(params[k]):
                raise ValueError(f"算子 {op} 参数 {k}={params[k]!r} 域外（D167）")
        for a, kind in zip(args, spec.arg_kinds):
            check(a, kind)
        if expected_kind is not None and spec.out_kind != expected_kind:
            raise ValueError(
                f"算子 {op} 输出类别 {spec.out_kind} ⛔ 此处需要 {expected_kind}（类别链检查，D167）")
        return spec.out_kind

    check(tree, None)
    if _OPS[root_op].out_kind != "weights":
        raise ValueError(
            f"根算子 {root_op!r} 必须输出目标仓位（top_k）——I4：模型只输出信号/仓位 "
            f"⛔ 价格（docs/07 §一）")


def _sma(xs: list, n: int, t: int):
    if t < n - 1:
        return None
    window = xs[t - n + 1:t + 1]
    if any(v is None for v in window):
        return None
    return sum(window) / n


def _eval_series(node, closes: dict, ts_len: int) -> dict:
    """递归求值 → dict[symbol] -> list[float|bool|None]（逐 symbol 独立算子；cs_rank 截面特判）。"""
    op = node["op"]
    args = node.get("args", [])
    params = node.get("params", {})
    syms = sorted(closes)

    if op == "close":
        return {s: list(closes[s]) for s in syms}
    if op == "const":
        v = float(params["v"])
        return {s: [v] * ts_len for s in syms}
    if op == "cs_rank":
        inner = _eval_series(args[0], closes, ts_len)
        out = {s: [None] * ts_len for s in syms}
        for t in range(ts_len):
            vals = [(inner[s][t], s) for s in syms if inner[s][t] is not None]
            if not vals:
                continue
            vals.sort(key=lambda p: (-p[0], p[1]))   # 值降序、平局字典序——确定性
            rank_of = {s: float(r) for r, (_, s) in enumerate(vals)}
            for s in syms:
                if inner[s][t] is not None:
                    out[s][t] = rank_of[s]
        return out

    subs = [_eval_series(a, closes, ts_len) for a in args]
    out: dict = {}
    for s in syms:
        seq: list = []
        xs = subs[0][s] if subs else []
        if op == "returns":
            n = params["n"]
            for t in range(ts_len):
                if t < n or xs[t] is None or xs[t - n] is None or xs[t - n] == 0:
                    seq.append(None)
                else:
                    seq.append(xs[t] / xs[t - n] - 1.0)
        elif op == "sma":
            n = params["n"]
            seq = [_sma(xs, n, t) for t in range(ts_len)]
        elif op == "ema":
            span = params["span"]
            alpha = 2.0 / (span + 1)
            prev = None
            for t in range(ts_len):
                seed = _sma(xs, span, t)
                if t == span - 1 and seed is not None:
                    prev = seed
                    seq.append(seed)
                elif xs[t] is None or prev is None:
                    seq.append(None)   # 因果：未 seed / 缺值 ⇒ None（⛔ 用未来补）
                else:
                    prev = alpha * xs[t] + (1.0 - alpha) * prev
                    seq.append(prev)
        elif op == "stdev":
            n = params["n"]
            for t in range(ts_len):
                m = _sma(xs, n, t)
                if m is None:
                    seq.append(None)
                else:
                    window = xs[t - n + 1:t + 1]
                    seq.append(math.sqrt(sum((v - m) ** 2 for v in window) / n))   # 总体 sd（窗口语义自洽）
        elif op == "gt":
            ys = subs[1][s]
            seq = [None if (xs[t] is None or ys[t] is None) else xs[t] > ys[t] for t in range(ts_len)]
        elif op == "lt":
            ys = subs[1][s]
            seq = [None if (xs[t] is None or ys[t] is None) else xs[t] < ys[t] for t in range(ts_len)]
        elif op == "cross_above":
            ys = subs[1][s]
            for t in range(ts_len):
                if t == 0 or xs[t] is None or ys[t] is None or xs[t - 1] is None or ys[t - 1] is None:
                    seq.append(None)
                else:
                    seq.append(xs[t - 1] <= ys[t - 1] and xs[t] > ys[t])
        elif op == "cross_below":
            ys = subs[1][s]
            for t in range(ts_len):
                if t == 0 or xs[t] is None or ys[t] is None or xs[t - 1] is None or ys[t - 1] is None:
                    seq.append(None)
                else:
                    seq.append(xs[t - 1] >= ys[t - 1] and xs[t] < ys[t])
        elif op == "and":
            ys = subs[1][s]
            seq = [None if (xs[t] is None or ys[t] is None) else (xs[t] and ys[t]) for t in range(ts_len)]
        elif op == "or":
            ys = subs[1][s]
            seq = [None if (xs[t] is None or ys[t] is None) else (xs[t] or ys[t]) for t in range(ts_len)]
        elif op == "not":
            seq = [None if xs[t] is None else (not xs[t]) for t in range(ts_len)]
        else:
            raise ValueError(f"算子 {op!r} 非序列类（内部一致性——validate_dsl 应已拦截）")
        out[s] = seq
    return out


def _eval_top_k(node, closes: dict, ts_len: int) -> "list[dict]":
    params = node["params"]
    k = params["k"]
    rp = params["rebalance_period"]
    inner = _eval_series(node["args"][0], closes, ts_len)
    syms = sorted(closes)
    result: list[dict] = []
    held: list = []
    for t in range(ts_len):
        if t % rp == 0:
            cands = [(inner[s][t], s) for s in syms if inner[s][t] is not None]
            cands.sort(key=lambda p: (-p[0], p[1]))   # 值降序、平局字典序首（manual.py _signal_picks 同构）
            held = [s for _, s in cands[:k]]
        result.append({s: (1.0 / k if s in held else 0.0) for s in syms})
    return result


def interpret_dsl(tree, closes: dict, ts_order: list) -> "list[dict]":
    """解释执行：closes = {symbol: list[float|None]}（按 ts_order 对齐），返回逐 ts 目标仓位
    {symbol: weight}（每选中 1/k；候选不足 k ⇒ 权重和 < 1 诚实留现金）。
    ⛔ eval/执行任意代码；确定性（纯函数 + 字典序平局）。"""
    validate_dsl(tree)
    ts_len = len(ts_order)
    if not isinstance(closes, dict) or not closes:
        raise ValueError("closes 必须是非空 dict[symbol, list]（D167）")
    for s, seq in closes.items():
        if not isinstance(s, str) or not isinstance(seq, list) or len(seq) != ts_len:
            raise ValueError(f"closes[{s!r}] 必须是长度 {ts_len} 的 list（与 ts_order 对齐，D167）")
        for v in seq:
            if v is None:
                continue
            if not _finite_num(v):
                raise ValueError(f"closes[{s!r}] 含非有限数值 {v!r}（D167）")
            if v <= 0:
                raise ValueError(f"closes[{s!r}] 含非正价格 {v!r}（数据面防线，D167）")
    return _eval_top_k(tree, closes, ts_len)
