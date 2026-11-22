# tests/api/test_g060_short_api.py —— G060 融券做空 API 接线（D154）
# 判据：POST /trade/short + /trade/cover 四动作扩（buy/sell 分支同源）；
# 融券费 checkpoint 计提（trade/advance 先行）；响应 shorts 视图（money 两位）；
# GET /account short_margin_used 仪表；持久化 roundtrip（shorts 列）；US/CN
# 双画像（SEC 卖边 0.04 / CN 印花卖边 0.50）；保证金三步拒（INSUFFICIENT_MARGIN）。
# 变异候选：_accrue_short_fees 漏接 advance ⇒ 融券费漏计提红（fee_paid 0.50 锚）；
# _save/_load shorts 列漏 ⇒ GET /account 空头丢失红；COVER 误走 SELL 分支
# ⇒ INSUFFICIENT_POSITION 误拒红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"

# D154 冻结锚（现读钉住）：
#   CN 开仓卖边费用 = 5.51（佣金 5.00 下限 + 印花 0.50 + 过户 0.01）；
#   CN 融券费率 0.00025/日（2 日 100 股 @10 = 0.50）；保证金 0.80；
#   US SEC 卖边 = notional × 20.60/1e6；US 融券费率 0.0001/日；保证金 0.50。
PX = {
    "600100": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600300": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600400": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600700": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600900": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "US.FEE": {f"2026-01-0{d}": (200, 200, 200, 200) for d in range(5, 8)},
    "US.L1": {f"2026-01-0{d}": (100, 100, 100, 100) for d in range(5, 9)},
}
VOL = {s: (3_000_000 if s in ("600300", "600400") else 100_000) for s in PX}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——7 syms bars + 2 行动行）。"""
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
    st.upsert_actions([
        dict(board="LIVE", symbol_id="600700", ts="2026-01-08", type="DIVIDEND",
             per_share_cash=D("1.000000"), split_ratio=None, source_id="witness"),
        dict(board="LIVE", symbol_id="600900", ts="2026-01-08", type="SPLIT",
             per_share_cash=None, split_ratio=D("2.000000"), source_id="witness"),
    ])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g060.db",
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


def test_g060_short_opens_cash_anchor(srv):
    """CN 开仓现金锚：SHORT 100 @10 ⇒ 卖边 5.51 ⇒ cash 1,000,994.49 /
    nav 999,994.49；shorts 视图（avg/fee_paid money 两位 + fee_last_date=成交日）。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert obj["fills"][0]["price"] == "10.00"
    assert obj["fills"][0]["costs_total"] == "5.51"
    assert obj["rejects"] == []
    assert obj["cash"] == "1000994.49"
    assert obj["nav"] == "999994.49"
    assert obj["shorts"] == [{"symbol_id": "600100", "qty": 100,
                              "avg_entry_price": "10.00", "fee_paid": "0.00",
                              "fee_last_date": "2026-01-06"}]


def test_g060_cover_roundtrip_anchor(srv):
    """cover 往返闭环：short +994.49 → cover（2 日融券费 0.50 先行 + 买边
    5.01）⇒ 999,988.98（往返总成本 11.02 实证）；清仓 shorts []。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 先走格 01-07（融券费 0.25 计提）；
    # cover exec 01-08 == 走格后下一交易日——计提合计 2 日 0.50 与原跳窗同值。
    code, _w = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _trade(srv, "cover", "600100", 100, "2026-01-07")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert obj["fills"][0]["costs_total"] == "5.01"
    assert obj["cash"] == "999988.98"
    assert obj["shorts"] == []
    assert obj["positions"] == []          # ⛔ 空头污染多仓


def test_g060_fee_accrual_advance_anchor(srv):
    """advance 计提锚：01-06 开仓 → advance 01-08 两日融券费 0.50（计提即扣
    + fee_paid 仪表 + 游标推进 01-08）。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 先走格 01-07（融券费 0.25 计提）；
    # advance 01-08 计提再 0.25——合计 2 日 0.50 与原单跳窗同值。
    code, _w = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _advance(srv, "2026-01-08")
    assert code == 200
    assert obj["cash"] == "1000993.99"
    assert obj["shorts"][0]["fee_paid"] == "0.50"
    assert obj["shorts"][0]["fee_last_date"] == "2026-01-08"


def test_g060_us_short_sec_anchor(srv):
    """US short 卖边 SEC 锚：2000 × 20.60/1e6 = 0.04（HALF_UP 到分）；US
    保证金 0.50 × 2000 = 1000 通过。"""
    code, obj = _trade(srv, "short", "US.FEE", 10, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.04"
    assert obj["cash"] == "1001999.96"
    assert obj["shorts"][0]["avg_entry_price"] == "200.00"


def test_g060_margin_reject_big_short(srv):
    """三步保证金拒：short 100,000（+999,240）→ buy 199,000 排干现金
    （8,722.60）→ 再 short ⇒ req 1,600,000 > cash_after ⇒ INSUFFICIENT_MARGIN
    （计提先行 250.00 实证——状态保全 shorts/fills 零）。"""
    code, obj = _trade(srv, "short", "600300", 100000, "2026-01-05")
    assert code == 200 and obj["cash"] == "1999240.00"
    code, obj = _trade(srv, "buy", "600400", 199000, "2026-01-05")
    assert code == 200 and obj["cash"] == "8722.60"
    code, obj = _trade(srv, "short", "600300", 100000, "2026-01-06")
    assert code == 200
    assert obj["rejects"][0]["reason"] == "INSUFFICIENT_MARGIN"
    assert obj["fills"] == []
    assert obj["cash"] == "8472.60"        # 1 日融券费 250 先行扣
    assert obj["shorts"][0]["qty"] == 100000
    assert obj["shorts"][0]["fee_paid"] == "250.00"


def test_g060_dividend_compensation_advance(srv):
    """空头分红补偿：600700 DIVIDEND 1.00/股 × 100 = 100.00 扣减（税前全额）
    + 融券费 0.50 ⇒ 1,000,893.99；actions_applied 可见性。"""
    code, obj = _trade(srv, "short", "600700", 100, "2026-01-05")
    assert code == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 先走格 01-07；分红在 01-08 窗如实到账。
    code, _w = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _advance(srv, "2026-01-08")
    assert code == 200
    assert obj["actions_applied"] == [{"type": "DIVIDEND",
                                       "symbol_id": "600700",
                                       "ts": "2026-01-08"}]
    assert obj["cash"] == "1000893.99"


def test_g060_split_scales_short(srv):
    """空头拆股：600900 SPLIT ×2 ⇒ qty 200 / avg 5.00（entry notional 守恒）。"""
    code, obj = _trade(srv, "short", "600900", 100, "2026-01-05")
    assert code == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 先走格 01-07；拆股在 01-08 窗如实生效。
    code, _w = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _advance(srv, "2026-01-08")
    assert code == 200
    assert obj["actions_applied"] == [{"type": "SPLIT",
                                       "symbol_id": "600900",
                                       "ts": "2026-01-08"}]
    assert obj["shorts"][0]["qty"] == 200
    assert obj["shorts"][0]["avg_entry_price"] == "5.00"


def test_g060_account_view_shorts_margin_used(srv):
    """GET /account：shorts 视图持久化回读（新连接/新 DB 读）+ short_margin_used
    仪表 = 10×100×0.80 = 800.00。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    code, obj = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert obj["shorts"] == [{"symbol_id": "600100", "qty": 100,
                              "avg_entry_price": "10.00", "fee_paid": "0.00",
                              "fee_last_date": "2026-01-06"}]
    assert obj["short_margin_used"] == "800.00"
    assert obj["cash"] == "1000994.49"
    assert obj["nav"] == "999994.49"


def test_g060_cover_insufficient_short(srv):
    """COVER 无空头 ⇒ INSUFFICIENT_SHORT（⛔ 误走 SELL 分支 INSUFFICIENT_
    POSITION 变异臂）。"""
    code, obj = _trade(srv, "cover", "600100", 100, "2026-01-05")
    assert code == 200
    assert obj["rejects"][0]["reason"] == "INSUFFICIENT_SHORT"
    assert obj["fills"] == []
    assert obj["shorts"] == []


def test_g060_us_short_cover_lot1(srv):
    """US lot 1：short 7 股（SEC 0.01）→ cover 7 股往返（1 日融券费 0.07 +
    cover 零费）⇒ 999,999.92。"""
    code, obj = _trade(srv, "short", "US.L1", 7, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 7
    assert obj["fills"][0]["costs_total"] == "0.01"
    assert obj["cash"] == "1000699.99"
    code, obj = _trade(srv, "cover", "US.L1", 7, "2026-01-06")
    assert code == 200
    assert obj["fills"][0]["qty"] == 7
    assert obj["fills"][0]["costs_total"] == "0.00"
    assert obj["cash"] == "999999.92"
    assert obj["shorts"] == []
