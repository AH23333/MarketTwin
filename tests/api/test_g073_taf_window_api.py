# tests/api/test_g073_taf_window_api.py —— G073 TAF 暂停窗 api 端到端（D162——E012）
# 判据：SR-FINRA-2026-021 即时生效 2026-10-01~12-31——窗内 US 卖出端到端 TAF 免征
# （costs_total = SEC 0.21——TAF 0）；窗外恢复征收（0.21 + TAF 0.02 = 0.23）；
# 窗两端恰界（exec bar 10-01/12-31 含）；SHORT 融券卖出边同免征；买入边恒零。
# ⚠ trade 语义：下单日 → 次一 bar 执行（G058 卖 @01-06 成交 @200 = 01-07 bar 实证）
# ⇒ 测试日历按「下单日 + exec bar」成对设计（exec bar ts 进 TAF 窗判别）。
# 变异候选：matching 接漏（不传 bar.ts）⇒ 窗内 exec costs_total 0.23 红；us_eq 窗
# 字段回退空串 ⇒ 差距复发红；窗比较丢端 ⇒ 边界 exec 0.23 红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"

# bars：US.WIN 单标的跨暂停窗日历（价格恒 100 ⇒ SEC = 10000×20.6/1e6 → 0.21；
# TAF = min(100×0.000195, 9.79) = 0.0195 → 0.02）。
PX = {
    "US.WIN": {"2026-09-29": (100, 100, 100, 100), "2026-09-30": (100, 100, 100, 100),
               "2026-10-01": (100, 100, 100, 100), "2026-10-05": (100, 100, 100, 100),
               "2026-12-30": (100, 100, 100, 100), "2026-12-31": (100, 100, 100, 100),
               "2027-01-04": (100, 100, 100, 100)},
}
VOL = 100_000


def _live_store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym, bars_ in sorted(PX.items()):
        for ts, (o, h, l, c) in sorted(bars_.items()):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(o), high=D(h), low=D(l), close=D(c),
                             volume=VOL, amount=None, adj_factor=D("1"),
                             halted=False, limit_up=D("0"), limit_down=D("0"),
                             source_id="witness", as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g073.db",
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


def _action(srv, action, sym, qty, trade_date, **kw):
    body = {"symbol_id": sym, "qty": qty, "trade_date": trade_date}
    body.update(kw)
    return _post(srv + f"/season/S2026Q1/trade/{action}", body)


def test_g073_sell_exec_window_start_inclusive(srv):
    """exec bar 窗首日恰界（2026-10-01 含）：卖单 @09-30 → exec 10-01 ⇒ costs 0.21
    （纯 SEC——TAF 免征；接漏 ⇒ 0.23 红）+ cash 精确闭环。"""
    code, obj = _action(srv, "buy", "US.WIN", 100, "2026-09-29")
    assert code == 200 and obj["fills"][0]["costs_total"] == "0.00"
    code, obj = _action(srv, "sell", "US.WIN", 100, "2026-09-30")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.21"
    assert obj["cash"] == "999999.79"


def test_g073_sell_exec_window_end_inclusive(srv):
    """exec bar 窗末日恰界（2026-12-31 含）：买 @10-05（exec 12-30）+ 卖 @12-30
    （exec 12-31）⇒ costs 0.21（TAF 免征）。"""
    code, obj = _action(srv, "buy", "US.WIN", 100, "2026-10-05")
    assert code == 200
    code, obj = _action(srv, "sell", "US.WIN", 100, "2026-12-30")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.21"


def test_g073_sell_exec_after_window_taf_resumed(srv):
    """exec bar 窗后（2027-01-04）恢复征收：卖 @12-31（exec 01-04）⇒ SEC 0.21
    + TAF 0.02 = 0.23。"""
    code, obj = _action(srv, "buy", "US.WIN", 100, "2026-12-30")
    assert code == 200
    code, obj = _action(srv, "sell", "US.WIN", 100, "2026-12-31")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.23"
    assert obj["cash"] == "999999.77"


def test_g073_short_exec_in_window_taf_suspended(srv):
    """SHORT 融券卖出边（D154 卖边语义）exec 10-01 同免征：卖单 @09-30 → exec
    窗首日 ⇒ 融券所得 10,000 − costs 0.21 ⇒ cash 1,009,999.79。"""
    code, obj = _action(srv, "short", "US.WIN", 100, "2026-09-30")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.21"
    assert obj["cash"] == "1009999.79"


def test_g073_short_exec_before_window_taf_charged(srv):
    """窗前对照臂：SHORT @09-29 → exec 09-30（窗外）⇒ costs 0.23（名义 TAF 征收面）。"""
    code, obj = _action(srv, "short", "US.WIN", 100, "2026-09-29")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.23"
    assert obj["cash"] == "1009999.77"
