# 宇宙板别分层构造器（O8/E020 → G051）：板别判定=code 前缀（akshare/baostock 列表均无板别字段）；
# 默认显式配额 沪主 150/深主 90/创业板 40/科创板 20（=300，O2 大小不变；数值=产品假设
# ⛔ 假装市场等比——无一手分板构成数据）；每板保底 1 只（⛔ E020 板别覆盖真空重演）；
# 保底超预算 ⇒ 从配额最大板削减；total<板数/空列表 ⇒ raise；板内 code 序保序；
# 未知编码（B 股/北交所）进 unknown_codes ⛔ 静默混入宇宙。
from __future__ import annotations

DEFAULT_QUOTAS = {"沪主": 150, "深主": 90, "创业板": 40, "科创板": 20}


def board_of(code: str) -> str:
    c = str(code).strip()
    if c.startswith(("600", "601", "603", "605")):
        return "沪主"
    if c.startswith(("000", "001", "002", "003")):
        return "深主"
    if c.startswith(("300", "301", "302")):   # 302=创业板新编码段（B015 真水：302132 在册）
        return "创业板"
    if c.startswith("688"):
        return "科创板"
    if c.startswith(("8", "4", "92")):   # 北交所（83x/87x/88x/43x/920xxx——D114 一期识别；
        return "北交所"                   #  DEFAULT_QUOTAS ⛔ 不动——layered_universe 走 unknown 归档——数据拉取留二期）
    raise ValueError(f"code {code!r} ⛔ 非沪深 A 股主板/创业板/科创板编码（B 股 ⛔ 本宇宙）")


def layered_universe(codes, total: int = 300,
                     quotas: dict[str, int] | None = None) -> dict:
    if not codes:
        raise ValueError("codes ⛔ 空（上游列表端点挂 ⇒ ⛔ 假装分层成功，K013 教训）")
    qs = dict(quotas or DEFAULT_QUOTAS)
    if total < len(qs):
        raise ValueError(f"total={total} ⛔ < 板数 {len(qs)}（每板保底 1，O8）")
    if sum(qs.values()) > total:
        raise ValueError(f"配额合计 {sum(qs.values())} ⛔ 超 total={total}（O8）")
    by_board: dict[str, list[str]] = {b: [] for b in qs}
    unknown: list[str] = []
    for c in sorted({str(x).strip() for x in codes}):
        try:
            b = board_of(c)
        except ValueError:
            unknown.append(c)
            continue
        if b not in by_board:
            unknown.append(c)
            continue
        by_board[b].append(c)
    picked: dict[str, list[str]] = {}
    for b, q in qs.items():
        stock = by_board[b]
        n = min(max(q, 1), len(stock))     # 板有货但配额 0 ⇒ 保底 1（E020 教训）；板无货 ⇒ 0
        picked[b] = stock[:n]
    # 保底超预算 ⇒ 从配额最大板削减（保底优先于预算，⛔ 板别真空）
    universe = sorted(c for v in picked.values() for c in v)
    excess = len(universe) - total
    if excess > 0:
        for b in sorted(picked, key=lambda x: -len(picked[x])):
            while excess > 0 and len(picked[b]) > 1:
                picked[b].pop()

                excess -= 1
            if excess == 0:
                break
        universe = sorted(c for v in picked.values() for c in v)
    return {"universe": universe, "by_board": picked, "quotas": qs,
            "requested_total": total, "picked_total": len(universe),
            "unknown_codes": unknown}