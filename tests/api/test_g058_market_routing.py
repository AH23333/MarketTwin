# tests/api/test_g058_market_routing.py —— G058 多市场画像路由端到端（D153）
# 判据：server 单画像 CN_A 现状废除（D147 注记兑现）——symbol 形态路由画像
# （数字码 CN_A / 字母码 US.AAPL 形态 US_EQ）：费用（US 零佣金 + SEC 卖出单边
# + TAF / CN 七层）、税制（US 分红 30% NRA 预扣 / CN 差别化三档）、单位
# （US lot 1 股起 / CN 100 股整手）、封板（US 无涨跌幅 ⛔ CN 前缀表误派生）。
# 变异候选：单画像硬编码回退 ⇒ US 7 股 LOT_SIZE 红；CN 前缀表无 US 闸门
# ⇒ US.MOVE +10% 误封板部分成交红；US 跳过回退 ⇒ US.DIV 分红漏发红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"

# US 行动/费用冻结锚（D153 现读钉住）：
#   US 卖出 SEC = notional × 20.60/1e6（HALF_UP 到分）；TAF = min(qty×0.000195, 9.79)
#   US 分红预扣 = 30%（us_eq 画像 NRA 法定）；CN 主板分红 ≤30 日档 = 20%（D148）
#   600800 封板配额（vol=10000）：seal_quota(S2026Q1, 600800, 2026-01-06) = 792
Q_600800 = 792

# bars：symbol → {ts: (open, high, low, close)}；vol 统一（600800 除外）
PX = {
    "US.LOT": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (100, 100, 100, 100)},
    "US.FEE": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (100, 100, 100, 100),
               "2026-01-07": (200, 200, 200, 200)},
    "US.MOVE": {"2026-01-05": (10, 10, 10, 10), "2026-01-06": (11, 11, 10, 11)},
    "US.DIV": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (100, 100, 100, 100),
               "2026-01-07": (100, 100, 100, 100)},
    "US.SPL": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (100, 100, 100, 100),
               "2026-01-07": (50, 50, 50, 50)},
    "US.G": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (90, 95, 90, 95),
             "2026-01-07": (84, 90, 84, 90)},
    "US.MIX": {"2026-01-05": (100, 100, 100, 100), "2026-01-06": (100, 100, 100, 100)},
    "600100": {"2026-01-05": (10, 10, 10, 10), "2026-01-06": (10, 10, 10, 10)},
    "600700": {"2026-01-05": (10, 10, 10, 10), "2026-01-06": (10, 10, 10, 10)},
    "600800": {"2026-01-05": (10, 10, 10, 10), "2026-01-06": (11, 11, 11, 11)},
}
VOL = {s: (10000 if s == "600800" else 100000) for s in PX}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——10 syms bars + 4 行动行）。"""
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
        dict(board="LIVE", symbol_id="US.DIV", ts="2026-01-07", type="DIVIDEND",
             per_share_cash=D("1.000000"), split_ratio=None, source_id="witness"),
        dict(board="LIVE", symbol_id="US.SPL", ts="2026-01-07", type="SPLIT",
             per_share_cash=None, split_ratio=D("2.000000"), source_id="witness"),
        dict(board="LIVE", symbol_id="600700", ts="2026-01-08", type="DIVIDEND",
             per_share_cash=D("1.000000"), split_ratio=None, source_id="witness"),
        dict(board="LIVE", symbol_id="US.MIX", ts="2026-01-08", type="DIVIDEND",
             per_share_cash=D("1.000000"), split_ratio=None, source_id="witness"),
    ])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g058.db",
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


def _buy(srv, sym, qty, trade_date, **kw):
    body = {"symbol_id": sym, "qty": qty, "trade_date": trade_date}
    body.update(kw)
    return _post(srv + "/season/S2026Q1/trade/buy", body)


def _sell(srv, sym, qty, trade_date, **kw):
    body = {"symbol_id": sym, "qty": qty, "trade_date": trade_date}
    body.update(kw)
    return _post(srv + "/season/S2026Q1/trade/sell", body)


def _advance(srv, trade_date):
    return _post(srv + "/season/S2026Q1/trade/advance", {"trade_date": trade_date})


def test_g058_us_buy_lot1_zero_costs(srv):
    """US lot 1 股起（lot_size_buy=1）：7 股成交 ⛔ LOT_SIZE（CN 画像整手红臂）；
    零佣金/零印花/零过户 ⇒ costs_total = 0.00。"""
    code, obj = _buy(srv, "US.LOT", 7, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 7
    assert obj["fills"][0]["price"] == "100.00"
    assert obj["fills"][0]["costs_total"] == "0.00"
    assert obj["rejects"] == []
    assert obj["cash"] == "999300.00"


def test_g058_us_sell_sec_fee_anchor(srv):
    """US 卖出 SEC 费锚：2000 × 20.60/1e6 = 0.04（HALF_UP 到分）+ TAF 0.00
    （10 股 × 0.000195 = 0.00195 < 分位）；买入端全零。"""
    code, obj = _buy(srv, "US.FEE", 10, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "0.00"
    code, obj = _sell(srv, "US.FEE", 10, "2026-01-06")
    assert code == 200
    assert obj["fills"][0]["qty"] == 10
    assert obj["fills"][0]["price"] == "200.00"
    assert obj["fills"][0]["costs_total"] == "0.04"
    assert obj["cash"] == "1000999.96"


def test_g058_us_move_10pct_not_sealed(srv):
    """US ±10% 行情 ⛔ 封板派生（US 无涨跌幅制度——_derive_seal US 闸门）：
    全额成交 @open 11.00（无闸门 ⇒ CN 前缀表默认 10% 误派生 lu ⇒ 配额部分成交红）。"""
    code, obj = _buy(srv, "US.MOVE", 100, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert obj["fills"][0]["price"] == "11.00"
    assert obj["rejects"] == []


def test_g058_us_dividend_withholding_30(srv):
    """US 分红 30% NRA 预扣（us_eq 画像）：100 股 × $1 = gross 100.00 − tax 30.00
    ⇒ 净 +70.00；除息日卖出仍享（D147 登记日语义）——cash 精确闭环。"""
    code, obj = _buy(srv, "US.DIV", 100, "2026-01-05")
    assert code == 200
    code, obj = _sell(srv, "US.DIV", 100, "2026-01-06")
    assert code == 200
    assert obj["actions_applied"] == [{"type": "DIVIDEND", "symbol_id": "US.DIV",
                                       "ts": "2026-01-07"}]
    assert obj["cash"] == "1000069.77"


def test_g058_us_split_doubles_position(srv):
    """US 拆股 ×2：qty 100→200 / cost_basis 100→50；卖 100 后余 100 股
    cost_basis 50.00（拆前下单 qty 不随拆调整——模型语义注记）。"""
    code, obj = _buy(srv, "US.SPL", 100, "2026-01-05")
    assert code == 200
    code, obj = _sell(srv, "US.SPL", 100, "2026-01-06")
    assert code == 200
    assert obj["actions_applied"] == [{"type": "SPLIT", "symbol_id": "US.SPL",
                                       "ts": "2026-01-07"}]
    assert obj["positions"] == [{"symbol_id": "US.SPL", "qty": 100,
                                 "avail_qty": 100, "cost_basis": "50.00"}]


def test_g058_cn_fees_unchanged(srv):
    """CN 路径零漂移回归：1000 元 notional ⇒ 佣金 5.00（下限）+ 过户 0.01
    = 5.01（G012 经典 golden——路由不破 CN 费用面）。"""
    code, obj = _buy(srv, "600100", 100, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["costs_total"] == "5.01"
    assert obj["cash"] == "998994.99"


def test_g058_mixed_cn_us_dividends_advance(srv):
    """CN/US 混合账户：600700 CN 档 20% 税 +80.00 / US.MIX 30% 预扣 +70.00
    ——advance 窗口 (01-06, 01-08] 双行动逐 symbol 画像路由到账。"""
    code, obj = _buy(srv, "600700", 100, "2026-01-05")
    assert code == 200
    code, obj = _buy(srv, "US.MIX", 100, "2026-01-05")
    assert code == 200
    # B257/V-02（D263）：advance 禁跳日 ⇒ 先走格 01-07；双分红在 01-08 窗如实到账。
    code, _w = _advance(srv, "2026-01-07")
    assert code == 200
    code, obj = _advance(srv, "2026-01-08")
    assert code == 200
    assert obj["actions_applied"] == [
        {"type": "DIVIDEND", "symbol_id": "600700", "ts": "2026-01-08"},
        {"type": "DIVIDEND", "symbol_id": "US.MIX", "ts": "2026-01-08"}]
    assert obj["cash"] == "989144.99"


def test_g058_us_gtc_limit_advance_lot1(srv):
    """advance 逐 symbol 画像路由：US GTC 限价 85 续挂 → 次日触发 7 股
    @85（advance 循环 CN 画像 LOT_SIZE 红臂——7 % 100 ≠ 0）。"""
    code, obj = _buy(srv, "US.G", 7, "2026-01-05",
                     type="LIMIT", limit_price="85", tif="GTC")
    assert code == 200
    assert obj["fills"] == []
    assert obj["pending"][0]["qty"] == 7
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["fills"][0]["symbol_id"] == "US.G"
    assert obj["fills"][0]["qty"] == 7
    assert obj["fills"][0]["price"] == "85.00"
    # E106 随动（B130 US 滑点标定落账）：impact = 595 × 1 × σ_P(ln(90/84)) × √(7/1e5)
    # = 0.2063 → 0.21（LIMIT ⛔ 价差线；冲击线一切成交付——独立复算 50 位精度）。
    assert obj["fills"][0]["costs_total"] == "0.21"


def test_g058_cn_seal_regression(srv):
    """CN 封板派生零漂移回归：600800 +10% 恰封 ⇒ 配额 792 部分成交 @close 11.00
    + 剩余 208 LIMIT_UP_NO_FILL（US 闸门不破 CN 前缀派生面）。"""
    code, obj = _buy(srv, "600800", 1000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == Q_600800
    assert obj["fills"][0]["price"] == "11.00"
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"
    assert obj["rejects"][0]["attempted_qty"] == 1000 - Q_600800
