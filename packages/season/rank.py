# 排名口径（G047；D47）：主分 = BLIND 盲测百分位（Decimal）；SYNTH/LIVE α 进 diagnostics
# ⛔ 混入 official。assert_rank_purity = purity 检查器（变异臂主人）：
# official.source ⛔ 非 BLIND（假实现 official=synth_alpha 必带错 source ⇒ 红）。
from decimal import Decimal


def official_rank(blind_percentile, synth_alpha, live_alpha) -> dict:
    bp = Decimal(str(blind_percentile))
    if not (Decimal("0") <= bp <= Decimal("1")):
        raise ValueError(f"blind_percentile={bp} ⛔ ∉ [0,1]")
    return {"official": {"value": bp, "source": "BLIND"},
            "diagnostics": {"synth_alpha": Decimal(str(synth_alpha)),
                            "live_alpha": Decimal(str(live_alpha))}}


def assert_rank_purity(result: dict) -> None:
    """purity 检查器（G047 变异臂主人）：official.source ⛔ 非 BLIND（⛔ 假实现
    official=synth_alpha 必带错 source/缺 source ⇒ 红）。值相等检查 ⛔ 加——
    blind_percentile 恰好等于 α 的合法巧合会误杀（D47 定形只钉来源）。"""
    off = result.get("official")
    if not isinstance(off, dict) or off.get("source") != "BLIND":
        src = off.get("source") if isinstance(off, dict) else None
        raise ValueError(
            f"排名 ⛔ 主分来源 {src!r} ≠ BLIND——SYNTH/LIVE α ⛔ 计正式排名（G047）")
    if "value" not in off:
        raise ValueError("排名 ⛔ official 缺 value（G047）")