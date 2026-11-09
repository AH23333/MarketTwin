# 金丝雀（G042/G043；D34；docs/07 §6.2 定形）。
# 构造：t+1 收盘秩 → season 种子伪随机**置换**（双射可逆：信息全保留=模型可偷看真实未来，
# 外观随机=与可见列相关≈0）⇒ 每季换构造（G043「每季换构造」）。
# gate：落盘前相关性闸门（与当前可见列相关 ≈0，命中 ⇒ raise 换构造）。
# verdict：|corr(ŷ, canary)| > threshold ⇒ VOID（成绩作废）；否则 OK（⛔ 误杀，G042）。
# threshold=0.1 = 产品假设（O 级可翻案，D34）。
import hashlib
import random
from math import sqrt

DEFAULT_THRESHOLD = 0.1
MIN_SAMPLES = 8


def _pearson(a, b) -> float:
    n = len(a)
    if n != len(b) or n < 2:
        raise ValueError("相关系数 ⛔ 空数组/长度不齐/样本 <2")
    ma = sum(a) / n
    mb = sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va == 0 or vb == 0:
        return 0.0
    return cov / (sqrt(va) * sqrt(vb))


def build_canary(next_close, season_id: str) -> list[float]:
    """金丝雀列：next_close = t+1 收盘价序列（⛔ 时钟依赖：调用方给）。"""
    vals = [float(x) for x in next_close]
    n = len(vals)
    if n < MIN_SAMPLES:
        raise ValueError(f"样本数 {n} ⛔ <{MIN_SAMPLES}（相关性闸门无统计意义）")
    order = sorted(range(n), key=lambda i: (vals[i], i))
    rank = [0] * n
    for r, i in enumerate(order):
        rank[i] = r
    seed = int(hashlib.sha256(f"canary:{season_id}".encode()).hexdigest()[:16], 16)
    perm = list(range(n))
    random.Random(seed).shuffle(perm)          # 双射置换：可逆（保信息）+ 外观随机
    return [perm[r] / n for r in rank]


def canary_gate(canary, visible_cols: dict, threshold: float = DEFAULT_THRESHOLD) -> dict:
    """与每个当前可见列的相关性闸门：|ρ|>threshold ⇒ raise（换构造，G043）。"""
    if not visible_cols:
        raise ValueError("visible_cols ⛔ 空（相关性闸门 ⛔ 假装检查过）")
    out = {}
    for name, col in visible_cols.items():
        rho = _pearson([float(x) for x in canary], [float(x) for x in col])
        out[name] = rho
        if abs(rho) > threshold:
            raise ValueError(
                f"金丝雀闸门 ⛔：与可见列 {name} 相关 ρ={rho:.3f} 超阈值 {threshold} "
                f"⇒ 换构造（G043/docs/07 §6.2）")
    return out


def canary_verdict(pred, canary, threshold: float = DEFAULT_THRESHOLD) -> str:
    """使用判定（G042）：模型预测 ŷ 与金丝雀显著相关 ⇒ VOID；否则 OK（⛔ 误杀）。"""
    rho = abs(_pearson([float(x) for x in pred], [float(x) for x in canary]))
    return "VOID" if rho > threshold else "OK"