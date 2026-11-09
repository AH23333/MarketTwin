# 权威结算（G044；D44；I4：模型只出信号，服务端权威）。
# official 恒 = server_rerun（服务端权威重跑，Decimal 逐位）；client_claim 仅对照，
# 不一致 ⇒ divergence flag（⛔ 采纳自报）。变异臂 = 假实现 official=client_claim ⇒
# 证人断言 official 逐键等于 server_rerun 且 ≠ client_claim（G044）。
from decimal import Decimal


def settle(client_claim, server_rerun) -> dict:
    """client_claim：客户端自报 metrics（dict，值可为 float——JSON 口径）；
    server_rerun：服务端重跑 metrics（dict，Decimal）。"""
    if not server_rerun:
        raise ValueError("server_rerun ⛔ 空（权威结算必须有服务端重跑——I4）")
    official = dict(server_rerun)
    divergence = {}
    for k, sv in server_rerun.items():
        cv = client_claim.get(k) if isinstance(client_claim, dict) else None
        cv_d = Decimal(str(cv)) if cv is not None else None
        if cv_d != sv:
            divergence[k] = {"client": None if cv is None else str(cv),
                             "server": str(sv)}
    return {"official": official, "divergence": divergence,
            "diverged": bool(divergence)}