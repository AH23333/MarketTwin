# G044 证人：权威结算（D44/I4）——客户端自报 ⛔ 采纳，正式 = 服务端重跑。
# 正件：official 逐键 == server_rerun（Decimal）+ diverged flag 正确。
# 变异臂：谎报场景下 official 仍 = server_rerun 且 ≠ client_claim（⛔ 采纳自报的实证）。
from decimal import Decimal

import pytest

from season.settlement import settle

SERVER = {"sharpe": Decimal("1.25"), "ret": Decimal("0.0830"),
          "costs": Decimal("102.50")}
CLIENT_HONEST = {"sharpe": 1.25, "ret": 0.083, "costs": 102.50}     # JSON 口径
CLIENT_LIED = {"sharpe": 9.99, "ret": 0.99, "costs": 0.01}          # 自报美化


def test_honest_claim_no_divergence():
    r = settle(CLIENT_HONEST, SERVER)
    assert r["diverged"] is False and r["divergence"] == {}
    assert r["official"] == SERVER                                     # 逐键 Decimal


def test_mutation_arm_lying_claim_still_server_authoritative():
    r = settle(CLIENT_LIED, SERVER)
    assert r["diverged"] is True
    assert "sharpe" in r["divergence"] and "costs" in r["divergence"]
    # ⛔ 采纳自报：official 恒 = 服务端重跑（谎报键上 official ≠ client_claim）
    assert r["official"]["sharpe"] == SERVER["sharpe"]
    assert r["official"]["sharpe"] != Decimal(str(CLIENT_LIED["sharpe"]))
    assert r["official"]["costs"] == SERVER["costs"]


def test_mutation_arm_partial_lying_records_only_diverged_keys():
    client = {"sharpe": 1.25, "ret": 0.083, "costs": 1.23}   # 仅 costs 谎报
    r = settle(client, SERVER)
    assert list(r["divergence"].keys()) == ["costs"]         # ⛔ 误伤诚实键
    assert r["diverged"] is True


def test_mutation_arm_missing_claim_key_flagged():
    client = {"sharpe": 1.25}                                # 缺 ret/costs（自报不全）
    r = settle(client, SERVER)
    assert set(r["divergence"].keys()) == {"ret", "costs"}


def test_mutation_arm_empty_server_rerun_raise():
    with pytest.raises(ValueError):
        settle(CLIENT_HONEST, {})