# PBO（Bailey, Borwein, López de Prado, Zhu；docs/07 §5 CSCV Alg 2.3 转录定形）。
# ⛔ 论文 p.11 印刷 "S=16 ⇒ 12,780" 为其自身 typo：#C_S = C(S, S/2)，S=16 ⇒ 12,870（实现按公式）。
# 绩效度量（D27 定形）：片内收益均值（列均值；片内 σ 近常数时与 Sharpe 等序）。
# rank 升序 1..N（越大越好）：ω̄ = r̄/(N+1)，λ = ln(ω̄/(1−ω̄))，φ = #{λ<0}/#C_S（∫_{−∞}^0 f(λ)dλ）。
import math
from itertools import combinations


def n_combinations(n_splits: int) -> int:
    """#C_S = C(S, S/2)。S=4⇒6（论文 Figure 1 逐位）；S=16⇒12,870。"""
    if n_splits < 2 or n_splits % 2 != 0:
        raise ValueError(f"S={n_splits} ⛔ 非 ≥2 偶数（CSCV 要求偶数片）")
    return math.comb(n_splits, n_splits // 2)


def _slice_bounds(n_rows: int, n_splits: int):
    base, rem = divmod(n_rows, n_splits)
    bounds, start = [], 0
    for i in range(n_splits):
        size = base + (1 if i < rem else 0)
        bounds.append((start, start + size))
        start += size
    return bounds


def pbo(matrix, n_splits: int) -> float:
    """matrix：T×N 收益矩阵（行=时间同步对齐，列=策略/配置）⇒ φ ∈ [0,1]。
    ① 按行切 S 偶数片（余数给前片）② 全 C(S,S/2) 训练/测试对半组合
    ③ 训练半绩效均值挑冠军（平手取小列序，确定性）④ 测试半冠军相对排名 ω̄=r̄/(N+1)
    ⑤ λ=ln(ω̄/(1−ω̄)) ⑥ φ = #{λ_c<0}/#C_S。"""
    rows = tuple(tuple(float(x) for x in r) for r in matrix)
    if not rows:
        raise ValueError("matrix ⛔ 空")
    n_col = len(rows[0])
    if n_col < 2:
        raise ValueError("策略数 ⛔ <2（单策略无「选择过程」，PBO 无定义）")
    if any(len(r) != n_col for r in rows):
        raise ValueError("matrix ⛔ 参差（各行同列数，T×N）")
    if n_splits < 2 or n_splits % 2 != 0:
        raise ValueError(f"S={n_splits} ⛔ 非 ≥2 偶数")
    if len(rows) < n_splits:
        raise ValueError(f"T={len(rows)} ⛔ < S={n_splits}")
    bounds = _slice_bounds(len(rows), n_splits)
    lams = []
    for train_idx in combinations(range(n_splits), n_splits // 2):
        train_set = set(train_idx)
        tr = [r for i, seg in enumerate(bounds) if i in train_set
              for r in rows[seg[0]:seg[1]]]
        te = [r for i, seg in enumerate(bounds) if i not in train_set
              for r in rows[seg[0]:seg[1]]]
        is_perf = [sum(r[c] for r in tr) / len(tr) for c in range(n_col)]
        oos_perf = [sum(r[c] for r in te) / len(te) for c in range(n_col)]
        champ = max(range(n_col), key=lambda c: (is_perf[c], -c))
        order = sorted(range(n_col), key=lambda c: (oos_perf[c], c))
        rank = order.index(champ) + 1
        omega = rank / (n_col + 1)
        lams.append(math.log(omega / (1.0 - omega)))
    return sum(1 for lam in lams if lam < 0) / len(lams)