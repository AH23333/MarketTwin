# tests/api/test_g066_liquidation_api.py —— G066 自动强平空头 API 接线（D158）
# 判据：advance 唯一 checkpoint（计提/撮合后存账前）；维保 < 1.30 触发全平
# （字典序）；响应 liquidations 键 + shorts 清空 + 现金透支如实 + 持久化
# roundtrip；健康空头 advance 不触发；费用锚 COVER 买边 780.00（佣 750.00
# + 过户 30.00——印花买边免）；计提先行锚（750.00 × 2）。
# 变异候选：checkpoint 漏接 advance ⇒ 触发臂红（liquidations 键缺失）；
# 计提/强平顺序倒置 ⇒ cash 锚漂移红；恰等边界改 ≤ ⇒ 边界语义红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"

# PX 冻结锚：600300/600400 量能 3,000,000（30 万股全额成交面）；flat ⇒ σ_P=0
# ⇒ 滑点双零。CN 费率锚：SHORT 卖边 2280.00（佣 750.00 + 印花 1500.00 +
# 过户 30.00）/ COVER 买边 780.00（佣 750.00 + 过户 30.00）；融券费
# 0.00025/日；保证金 0.80。
PX = {
    "600100": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600300": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600400": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
}
VOL = {s: (3_000_000 if s in ("600300", "600400") else 100_000) for s in PX}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——3 syms bars）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym, bars_ in sorted(PX.items()):
        for ts, (o, h, l, c) in sorted(bars_.items()):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(o), high=D(h), low=D(l), close=D(c),
                             volume=VOL[sym], amount=None, adj_factor=D("1"),
                             halted=False, limit_up=D("0"), limit_down=D("0"),
                             source_id="witness", as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g066.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _trade(srv, action, sym, qty, trade_date, **kw):
    body = {"symbol_id": sym, "qty": qty, "trade_date": trade_date}
    body.update(kw)
    return _post(srv + f"/season/S2026Q1/trade/{action}", body)


def _advance(srv, trade_date):
    return _post(srv + "/season/S2026Q1/trade/advance", {"trade_date": trade_date})


def test_g066_liquidation_trigger_chain(srv):
    """触发链路 golden：双 30 万股空头（各卖边 2280.00）⇒ cash 6,995,440.00
    ⇒ advance 01-07（计提 750.00 × 2 先行）⇒ ratio money(6,993,940/6,000,000)
    = 1.17 < 1.30 ⇒ 全平双 symbol（字典序）COVER 买边 780.00 × 2 ⇒ cash
    992,380.00；liquidations 键 + shorts 清空 + nav 随动。"""
    code, obj = _trade(srv, "short", "600300", 300000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 300000
    assert obj["fills"][0]["costs_total"] == "2280.00"
    assert obj["cash"] == "3997720.00"
    code, obj = _trade(srv, "short", "600400", 300000, "2026-01-05")
    assert code == 200
    assert obj["cash"] == "6995440.00"
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["liquidations"] == [
        {"symbol_id": "600300", "qty": 300000, "price": "10.00",
         "costs_total": "780.00"},
        {"symbol_id": "600400", "qty": 300000, "price": "10.00",
         "costs_total": "780.00"}]
    assert obj["shorts"] == []
    assert obj["cash"] == "992380.00"
    assert obj["nav"] == "992380.00"
    assert obj["fills"] == []
    assert obj["rejects"] == []
    assert obj["actions_applied"] == []


def test_g066_healthy_short_no_liquidation(srv):
    """健康不触发：100 股空头 advance 01-07（1 日融券费 0.25 先行）⇒
    ratio ≈ 1000.99 ⇒ liquidations [] + shorts 保全。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["liquidations"] == []
    assert obj["shorts"][0]["qty"] == 100
    assert obj["cash"] == "1000994.24"


def test_g066_liquidation_persisted(srv):
    """强平持久化 roundtrip：触发链路后 GET /account——cash/shorts/
    short_margin_used 归零面（强平落账跨请求）。"""
    _trade(srv, "short", "600300", 300000, "2026-01-05")
    _trade(srv, "short", "600400", 300000, "2026-01-05")
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert obj["cash"] == "992380.00"
    assert obj["shorts"] == []
    assert obj["short_margin_used"] == "0.00"
    assert obj["nav"] == "992380.00"
