# T1 积木 DSL 回测 runner（B147/D167 二期；G077）。
# 语义：interpret_dsl 逐 ts 目标仓位 w_t（只用 ≤t 收盘——G019 前视防线标准语义——
# dsl.py 滚动算子因果结构性保证）⇒ 组合收益 r_i = Σ_s w_i[s]·(p_{i+1,s}/p_{i,s} − 1)
# ——t_i 收盘算出的仓位吃 t_i→t_{i+1} 段收益（⛔ 前视：t 收盘仓位吃不到 ≤t 收益）。
# metrics = experiment.metrics 物理单源（D164——⛔ 第二套口径）。
# 仓位标度 = dsl.top_k 权重（每选中 1/k；候选不足 ⇒ 权重和 < 1 诚实留现金——
# 现金段零收益 ⛔ 杠杆）；缺格/空窗 raise（⛔ 假数据）。
import numpy as np

from experiment.dsl import interpret_dsl
from experiment.metrics import metrics_from_returns


def px_matrix(bars) -> tuple:
    """bars（dict 行：symbol_id/ts/close）→ (tss, syms, px)。
    B179 抽出（G077 run_backtest 原内联段——语义零漂移）：T2 ml_lab 重跑同款
    px/R 构造复用本函数 ⛔ 第二份矩阵构造（K016 复制漂移防线）。
    少于 2 ts / 缺格 / 非正价 raise ValueError（调用方归一 400/503）。
    B247/EM-09：非正价闸补位——docstring 承诺「非正价 raise」此前只在 dsl.py:277-279
    （DSL 路径）兑现，px_matrix 实现只查 NaN ⇒ T2 ml_lab weights 重跑路径零防御
    （零 close→inf→NaN Sharpe 入 ExperimentLedger）；闸落本函数 = 一处修两路
    （px_matrix 为 run_backtest/ml_lab 两路径唯一矩阵构造——K016 单源防线延伸）。"""
    tss = sorted({str(b["ts"]) for b in bars})
    syms = sorted({str(b["symbol_id"]) for b in bars})
    if len(tss) < 2:
        raise ValueError("bars ⛔ 少于 2 个 ts（收益序列空——回测前提）")
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("bars ⛔ 缺格（每 symbol×ts 必须齐——回测前提）")
    if (px <= 0).any():
        # B247/EM-09：非正价闸（docstring 承诺兑现——NaN Sharpe 入账本根除）。
        raise ValueError("bars ⛔ 非正价（px ≤ 0——回测前提）")
    return tss, syms, px


def run_backtest(tree, bars) -> dict:
    """DSL 树 + bars（dict 行：symbol_id/ts/close——SYNTH 快照面）→ 回测结果。

    返回 {"metrics": {sharpe, cum_ret, max_dd: Decimal}, "returns": list[float],
    "n_ts", "n_symbols", "window": (first_ts, last_ts)}。
    returns[i] = tss[i]→tss[i+1] 段组合收益（len == n_ts − 1）。
    树坏（validate_dsl）/bars 缺格/空窗/非正价 raise ValueError（调用方归一 400/503）。
    确定性（纯函数 + dsl 平局字典序）。"""
    tss, syms, px = px_matrix(bars)
    closes = {s: [float(px[i, j]) for i in range(len(tss))]
              for j, s in enumerate(syms)}
    weights = interpret_dsl(tree, closes, tss)     # list[dict[symbol, 1/k|0]]，len == n_ts
    R = px[1:] / px[:-1] - 1.0                     # R[i] = tss[i]→tss[i+1] 段逐 symbol 收益
    W = np.array([[float(weights[i].get(s, 0.0)) for s in syms]
                  for i in range(len(tss))])
    port = (W[:-1] * R).sum(axis=1)                # w_i 作用于段 i（前视防线语义）
    return {"metrics": metrics_from_returns(port),
            "returns": [float(x) for x in port],
            "n_ts": len(tss), "n_symbols": len(syms),
            "window": (tss[0], tss[-1])}
