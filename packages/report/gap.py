# 落差恒等式（G034；D39；docs/02 §1.1）：α_syn−α_live = (α_syn−α_blind)+(α_blind−α_live)。
# ⛔ float——舍入破坏恒等式；全 Decimal 逐位。α MVP 简化口径 = nav_final/nav_init −
# bench_final/bench_init（bench = 该盘宇宙等权买入持有；几何/对数超额随 M3 报告页细化）。
# verify_identity = 独立复核器（变异臂主人）：任何「漏一段」的实现传进来必 raise。
from decimal import Decimal


def excess_alpha(nav_final, nav_init, bench_final, bench_init) -> Decimal:
    """α MVP 简化口径（D39）：简单超额，全 Decimal。"""
    nf, ni = Decimal(str(nav_final)), Decimal(str(nav_init))
    bf, bi = Decimal(str(bench_final)), Decimal(str(bench_init))
    if ni <= 0 or bi <= 0:
        raise ValueError("nav_init/bench_init ⛔ ≤0")
    return nf / ni - bf / bi


def gap_decomposition(alpha_syn, alpha_blind, alpha_live) -> dict:
    """三盘 α ⇒ {total, seg1, seg2}（Decimal 逐位；⛔ 漏一段/float 污染）。"""
    s, b, l = (Decimal(str(alpha_syn)), Decimal(str(alpha_blind)),
               Decimal(str(alpha_live)))
    d = {"total": s - l, "seg1": s - b, "seg2": b - l}
    verify_identity(d)
    return d


def verify_identity(decomp: dict) -> bool:
    """独立复核器（G034 变异臂主人）：total == seg1 + seg2 逐位；
    缺键（漏一段）⇒ raise；⛔ float 输入（D39：舍入破坏恒等式——Decimal(str(x)) 往返
    会把 float 污染「洗白」成精确比较，B018 证人咬出）⇒ raise。"""
    for k in ("total", "seg1", "seg2"):
        if k not in decomp:
            raise ValueError(f"落差分解 ⛔ 漏段：缺 {k}（G034）")
        if not isinstance(decomp[k], Decimal):
            raise ValueError(
                f"恒等式 ⛔ float 污染：{k} 必须为 Decimal（D39——float 舍入破坏恒等式）")
    return decomp["total"] == decomp["seg1"] + decomp["seg2"]