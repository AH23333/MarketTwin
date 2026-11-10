# 画像完备性闸（G022/D66）：画像未填（None）⇒ 拒绝正式排名；全填 ⇒ 放行。
# 判据（名册 G022/G004）：US_EQ 画像有 None ⇒ 拒绝正式排名——「留一个 None ⇒ 该市场拒绝排名」。
# None 扫描 = dataclass fields 反射（顶层 + fees 全字段）；0/False/() 合法值 ⛔ 误杀
#   （commission_rate=0、odd_lot_sell_ok=False 均为真实市场事实——E012）。
# read_date 另加非空检查（B007 时效教训——空串 = 没现读 = 未填）。
from dataclasses import fields

from kernel.types import MarketProfile


def assert_rank_allowed(*profiles: MarketProfile) -> None:
    """G022 闸主人：任一字段 None ⇒ raise（⛔ 该市场拒绝正式排名）；全填 ⇒ 静默放行。"""
    for p in profiles:
        if not isinstance(p, MarketProfile):
            raise ValueError(f"G022 ⛔ 非 MarketProfile：{type(p)!r}")
        for f in fields(p):
            if getattr(p, f.name) is None:
                raise ValueError(
                    f"G022 画像未填：{p.market}.{f.name} ⛔ 正式排名（名册 G022/G004）")
        for f in fields(p.fees):
            if getattr(p.fees, f.name) is None:
                raise ValueError(
                    f"G022 画像未填：{p.market}.fees.{f.name} ⛔ 正式排名（名册 G022/G004）")
        if not str(p.read_date):
            raise ValueError(
                f"G022 画像未填：{p.market}.read_date 空 ⛔ 正式排名（B007 时效戳纪律）")