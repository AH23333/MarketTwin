# tests/api/test_g068_borrow_pool_api.py —— G068 融券池容量 API 接线（D159）
# 判据：真实 CN 画像 pool 1,000,000/标的 端到端；占用 = 空头 qty 派生
# （SHORT 占用/COVER 释放/同 bar 累计）；超池 INSUFFICIENT_BORROW 整单拒
# （trade 响应 rejects 面）；每标的独立池；持久化 roundtrip。
# 变异候选：matching 池检查漏接 ⇒ 全臂红（放行面）；占用冻结（⛔ 台账派生）
# ⇒ 释放/累计臂红；contracts Literal 漏随动 ⇒ G008 值集对拍红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D67"

# PX 冻结锚：600300/600400 量能 10,000,000（大额全额成交面——参与率 cap 100 万）；
# 600100 量能 100,000；flat ⇒ σ_P=0 ⇒ 滑点双零。CN 卖边费锚（线性缩放 G066
# 3,000,000 → 2,280.00 冻结锚）：SHORT 600,000 → 4,560.00 / SHORT 100,000 →
# 760.00 / SHORT 1,000,000 → 7,600.00；COVER 买边 200,000 → 520.00（佣 500 +
# 过户 20——印花买边免）；融券费 0.00025/日（同日链路 days=0 零计提）；
# 保证金 0.80；池 1,000,000/标的（D159 教学统一值）。
PX = {
    "600100": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600300": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600400": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
}
VOL = {s: (10_000_000 if s in ("600300", "600400") else 100_000) for s in PX}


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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g068.db",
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


def _trade(srv, action, sym, qty, trade_date="2026-01-05"):
    return _post(srv + f"/season/S2026Q1/trade/{action}",
                 {"symbol_id": sym, "qty": qty, "trade_date": trade_date})


def test_g068_over_pool_reject_end_to_end(srv):
    """超池端到端：SHORT 600300 1,100,000（available 1,000,000）⇒ 200 响应
    fills [] + rejects [INSUFFICIENT_BORROW / attempted 1,100,000]；状态零漂移
    （cash/shorts 不动）+ 持久化 roundtrip 同判。"""
    code, obj = _trade(srv, "short", "600300", 1_100_000)
    assert code == 200
    assert obj["fills"] == []
    assert obj["rejects"] == [{"order_id": obj["rejects"][0]["order_id"],
                               "reason": "INSUFFICIENT_BORROW",
                               "attempted_qty": 1_100_000}]
    assert obj["cash"] == "1000000"
    assert obj["shorts"] == []
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert acc["cash"] == "1000000"
    assert acc["shorts"] == []


def test_g068_occupancy_lifecycle_golden(srv):
    """占用生命周期 golden（同日链路——计提 days=0 零费）：SHORT 600,000 成交
    （占用 600,000；卖边 4,560.00 ⇒ cash 6,995,440.00）⇒ SHORT 500,000 判拒
    （available 400,000）⇒ COVER 200,000 释放（买边 520.00 ⇒ 4,994,920.00）⇒
    SHORT 100,000 再成交（available 600,000；卖边 760.00 ⇒ 5,994,160.00）——
    占用派生台账（释放臂 + 累计臂）。"""
    code, obj = _trade(srv, "short", "600300", 600_000)
    assert code == 200
    assert obj["fills"][0]["qty"] == 600_000
    assert obj["fills"][0]["costs_total"] == "4560.00"
    assert obj["cash"] == "6995440.00"
    assert obj["shorts"][0]["qty"] == 600_000
    code, obj = _trade(srv, "short", "600300", 500_000)
    assert code == 200
    assert obj["fills"] == []
    assert obj["rejects"][0]["reason"] == "INSUFFICIENT_BORROW"
    assert obj["rejects"][0]["attempted_qty"] == 500_000
    assert obj["cash"] == "6995440.00"
    code, obj = _trade(srv, "cover", "600300", 200_000)
    assert code == 200
    assert obj["fills"][0]["qty"] == 200_000
    assert obj["fills"][0]["costs_total"] == "520.00"
    assert obj["shorts"][0]["qty"] == 400_000
    assert obj["cash"] == "4994920.00"
    code, obj = _trade(srv, "short", "600300", 100_000)
    assert code == 200
    assert obj["fills"][0]["qty"] == 100_000
    assert obj["fills"][0]["costs_total"] == "760.00"
    assert obj["shorts"][0]["qty"] == 500_000
    assert obj["cash"] == "5994160.00"
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert acc["shorts"][0]["qty"] == 500_000
    assert acc["cash"] == "5994160.00"
    assert acc["nav"] == "994160.00"                # cash − 空头 mv 5,000,000


def test_g068_per_symbol_independence_persisted(srv):
    """每标的独立池 + 持久化：600300 SHORT 1,000,000（恰边界 == pool 放行）
    ⇒ 600400 同额放行（独立池）；GET /account 双空头 + short_margin_used
    16,000,000.00（Σ entry × 0.80）+ nav 984,800.00。"""
    code, obj = _trade(srv, "short", "600300", 1_000_000)
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "7600.00"
    assert obj["cash"] == "10992400.00"
    code, obj = _trade(srv, "short", "600400", 1_000_000)
    assert code == 200
    assert obj["fills"][0]["qty"] == 1_000_000
    assert obj["cash"] == "20984800.00"
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert [(s["symbol_id"], s["qty"]) for s in acc["shorts"]] \
        == [("600300", 1_000_000), ("600400", 1_000_000)]
    assert acc["short_margin_used"] == "16000000.00"
    assert acc["cash"] == "20984800.00"
    assert acc["nav"] == "984800.00"                # cash 20,984,800 − 空头 mv 20,000,000
