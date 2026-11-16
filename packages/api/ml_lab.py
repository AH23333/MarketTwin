# packages/api/ml_lab.py —— B179 T2 Pyodide 档服务端面（docs/07 §一 T2/I4 + §六 泄漏防线）。
# 形态（docs/07 §一：服务端 ⛔ 执行用户 Python）：玩家代码在自家浏览器 Pyodide 里训练，
# 只向服务端提交「源码 + 信号（目标仓位 weights）」——I4 信号-only（⛔ 输出成交价）；
# 服务端三件：
#   build_ml_dataset(synth_bars)  数据集构造（close/volume + 金丝雀 f_aux_07——docs/07 §6.2）
#   scan_code_leaks(code)         提交时 AST 静态扫描（shift(-k)/lead/rolling(center=True)/
#                                 金丝雀列静态引用——docs/07 §6.1 命中 ⇒ 成绩作废 ⛔ 记账）
#   run_weights_experiment(...)   权威重跑：W·R 同款语义（runner G019——t 收盘仓位吃
#                                 t→t+1 段收益）+ metrics 物理单源（D164）⛔ 第二套口径。
# 数据面 = SYNTH 快照（D168 同族 ⛔ BLIND/LIVE）；记账 = ExperimentLedger（G036）在
# server.py 路由层（本模块 ⛔ 取时钟/⛔ 落库——与 ledger.created_at 调用方注入纪律一致）。
import ast
import json
import math

import numpy as np

from experiment.metrics import metrics_from_returns
from experiment.runner import px_matrix

CANARY = "f_aux_07"          # docs/07 §6.2 中性名金丝雀（每赛季换构造 ⛔ 复用——MVP 构造见下）
MAX_CODE_CHARS = 65536       # 提交源码上限（64 KB——⛔ 无界接收）
MAX_WEIGHT_ENTRIES = 50000   # weights 行数上限（域校验前先挡无界列表）


def build_ml_dataset(synth_bars) -> dict:
    """SYNTH bars → ML 数据集行（ts/symbol_id/close/volume + 金丝雀 f_aux_07）。
    金丝雀构造（docs/07 §6.2「只在 t+1 才可知」意图形态）：f_aux_07[t] = t→t+1 段收益
    permille（round 6）——真实世界里 t 时刻 ⛔ 可知（未来信息陷阱列）；末 ts 无 t+1 ⇒
    None（诚实缺省 ⛔ 假数据）。与可见列（≤t 收盘族）相关 ≈ 0（收益近鞅）——训练时
    误用它 = 直接偷看下一段收益 ⇒ 权重/置换重要性显著（客户端 harness 自检 + 本模块
    静态引用扫描双防线）。"""
    by_pair: dict = {}
    for b in synth_bars:
        by_pair[(str(b["ts"]), str(b["symbol_id"]))] = b
    tss, syms, px = px_matrix(synth_bars)          # 缺格/空窗 raise（路由层 503——D71 归一）
    rows = []
    for i, t in enumerate(tss):
        for j, s in enumerate(syms):
            canary = (None if i + 1 >= len(tss)
                      else round(float(px[i + 1, j] / px[i, j] - 1.0) * 1000.0, 6))
            rows.append({"ts": t, "symbol_id": s,
                         "close": float(px[i, j]),
                         "volume": int(by_pair[(t, s)].get("volume", 0)),
                         CANARY: canary})
    return {"rows": rows, "n_ts": len(tss), "n_symbols": len(syms),
            "window": (tss[0], tss[-1]), "canary": CANARY}


def scan_code_leaks(code: str) -> "str | None":
    """提交源码 AST 静态扫描 → 违规描述（None = 干净）。
    docs/07 §6.1 命中族：shift(-k)（未来函数）/ lead（未来函数）/ rolling(center=True)
    （居中窗口用未来）/ 金丝雀列名静态引用（CANARY——中性名陷阱列 ⛔ 显式取用）。
    语法坏 = 违规（提交面前置——⛔ 半截代码进重跑）。"""
    if not isinstance(code, str) or not code.strip():
        return "code ⛔ 空源码"
    if len(code) > MAX_CODE_CHARS:
        return f"code ⛔ 超 {MAX_CODE_CHARS} 字符上限"
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"code ⛔ 语法错误（line {e.lineno}）"
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute):
            if f.attr == "shift" and node.args:
                try:
                    v = ast.literal_eval(node.args[0])   # -1 解析为 UnaryOp(USub, Constant)——literal_eval 归一
                except Exception:
                    v = None
                if isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0:
                    return f"shift({v}) ⛔ 未来函数（shift(-k) 用了未来——docs/07 §6.1）"
            if f.attr == "rolling":
                for kw in node.keywords:
                    if kw.arg == "center" and isinstance(kw.value, ast.Constant) \
                            and kw.value.value is True:
                        return "rolling(center=True) ⛔ 居中窗口用了未来（docs/07 §6.1）"
        if isinstance(f, ast.Name) and f.id == "lead":
            return "lead() ⛔ 未来函数（docs/07 §6.1）"
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and CANARY in node.value:
            return f"金丝雀列 {CANARY} ⛔ 静态引用（中性名陷阱列——误用即未来信息实锤）"
    return None


def run_weights_experiment(weights, synth_bars, eval_from=None, eval_to=None) -> dict:
    """I4 权威重跑：weights（[{ts, sym, w}]——客户端模型输出的目标仓位信号）+ SYNTH bars
    → 正式成绩。语义 = runner G019 同款：W[i]（tss[i] 收盘仓位）× R[i]（tss[i]→tss[i+1]
    段收益）；px/R 构造复用 px_matrix ⛔ 第二份矩阵构造。
    eval_from/eval_to（可选、须成对）：验证窗端点（ts ∈ 快照域）——metrics 只取窗内
    段收益（purged 切分的验证面——docs/07 §三；缺省 = 全窗，T1 同口径）。
    校验拒（ValueError → 路由层 400）：结构坏/域外走私/w 越界/重复 (ts,sym)/窗端点坏。
    返回 {"metrics", "returns", "n_ts", "n_symbols", "window", "eval_window"}。"""
    tss, syms, px = px_matrix(synth_bars)
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    if not isinstance(weights, list) or not weights:
        raise ValueError("weights ⛔ 非空列表（I4 信号面——模型输出目标仓位）")
    if len(weights) > MAX_WEIGHT_ENTRIES:
        raise ValueError(f"weights ⛔ 超 {MAX_WEIGHT_ENTRIES} 行上限")
    W = np.zeros((len(tss), len(syms)))
    seen = set()
    sums = np.zeros(len(tss))
    for e in weights:
        if not isinstance(e, dict) or not {"ts", "sym", "w"} <= set(e):
            raise ValueError("weights 行 ⛔ 结构（须含 ts/sym/w 三键）")
        t, s = str(e["ts"]), str(e["sym"])
        if t not in tp:
            raise ValueError(f"weights ts {t!r} ⛔ 域外（不在 SYNTH 快照窗口内——走私拒）")
        if s not in sp:
            raise ValueError(f"weights sym {s!r} ⛔ 域外（不在 SYNTH 快照标的域内——走私拒）")
        w = e["w"]
        if isinstance(w, bool) or not isinstance(w, (int, float)) \
                or not math.isfinite(w):
            raise ValueError(f"weights w ⛔ 非有限数值（ts={t} sym={s}）")
        if w < 0.0 or w > 1.0:
            raise ValueError(f"weights w={w} ⛔ 越界 [0,1]（目标仓位占比——做多现金兜底）")
        if (t, s) in seen:
            raise ValueError(f"weights ⛔ 重复 (ts={t}, sym={s})")
        seen.add((t, s))
        W[tp[t], sp[s]] = float(w)
        sums[tp[t]] += float(w)
    over = [tss[i] for i in range(len(tss)) if sums[i] > 1.0 + 1e-9]
    if over:
        raise ValueError(f"weights ⛔ 单 ts 杠杆（仓位和 > 1：{over[:3]}——T1 同口径 ⛔ 杠杆）")
    R = px[1:] / px[:-1] - 1.0
    port = (W[:-1] * R).sum(axis=1)                 # w_i 作用于段 i（前视防线语义）
    i0, i1 = 0, len(tss) - 1
    if (eval_from is None) != (eval_to is None):
        raise ValueError("eval_from/eval_to ⛔ 须成对出现（验证窗两端点）")
    if eval_from is not None:
        if eval_from not in tp or eval_to not in tp:
            raise ValueError("eval 窗端点 ⛔ 域外（须为快照窗口内 ts）")
        i0, i1 = tp[eval_from], tp[eval_to]
        if i1 - i0 < 1:
            raise ValueError("eval 窗 ⛔ 过窄（至少跨 2 个 ts——段收益前提）")
    seg = port[i0:i1]                               # [i0, i1) 段——窗内收益切片
    return {"metrics": metrics_from_returns(seg),
            "returns": [float(x) for x in seg],
            "n_ts": len(tss), "n_symbols": len(syms),
            "window": (tss[0], tss[-1]),
            "eval_window": (tss[i0], tss[i1])}


def weights_canon_hash(weights, eval_from, eval_to) -> str:
    """params_hash 面：weights + eval 窗 canonical JSON sha256（code 与信号双面分记——
    DSL 无独立超参面同源双记先例不同：ML 的 code/weights 本就是两张面）。"""
    import hashlib
    canon = json.dumps({"weights": weights,
                        "eval_window": [eval_from, eval_to]},
                       sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()
