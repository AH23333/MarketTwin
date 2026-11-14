# tests/api/test_g057_derive_seal.py —— G057 live 封板标记盘层派生（D152）
# 判据：DB flag 恒 False（ingest ⛔ 置位——G016 二值封锁在 live 盘从未生效的补救）
# ⇒ 盘层从前收 × 板位前缀幅率派生 limit_up/limit_down（涨停价 HALF_UP 到分）；
# 封板 ⇔ close 越限价；无前收 ⇒ (False, False)（新股/首日近似）；除权除息参考价
# 校正（(前收−红利)/拆股比 ⛔ 假跌停/漏涨停）；trade/advance 双端点接线；
# kernel seal_quota 端到端（G056 单元面的 API 侧钉住——冻结锚同源）。
# 变异候选：幅率按 segment 复用（300xxx → main 10%）⇒ 300200 假封板红。
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"

# 冻结锚（与 tests/kernel/test_g056 同源——vol 恒 10000 → (season, symbol, ts) → quota）
ANCHORS = {
    ("S2026Q1", "600100", "2026-01-06"): 80,
    ("S2026Q1", "300100", "2026-01-06"): 36,
    ("S2026Q1", "920100", "2026-01-06"): 54,
    ("S2026Q1", "688100", "2026-01-06"): 18,
    ("S2026Q1", "600300", "2026-01-07"): 451,
    ("S2026Q1", "600500", "2026-01-05"): 12,
}

PX = {
    "600100": {"2026-01-05": "10.00", "2026-01-06": "11.00"},   # 主板 +10% 恰封
    "600200": {"2026-01-05": "10.00", "2026-01-06": "10.99"},   # 差一分 ⛔ 封
    "300100": {"2026-01-05": "10.00", "2026-01-06": "12.00"},   # 创业板 +20% 封
    "300200": {"2026-01-05": "10.00", "2026-01-06": "11.50"},   # 创业板 +15% ⛔ 封
    "920100": {"2026-01-05": "10.00", "2026-01-06": "13.00"},   # 北交所 +30% 封
    "688100": {"2026-01-05": "10.00", "2026-01-06": "12.00"},   # 科创板 +20% 封
    "600300": {"2026-01-05": "10.00", "2026-01-06": "10.50",
               "2026-01-07": "11.55"},                          # advance 路径（+10% 恰封）
    "600400": {"2026-01-04": "10.00", "2026-01-05": "10.00",
               "2026-01-06": "9.00"},                           # 除息日 −10%（无校正 ⇒ 假跌停）
    "600500": {"2026-01-04": "10.00", "2026-01-05": "5.50"},    # 拆股日腰斩（校正后恰涨停）
    "600600": {"2026-01-03": "10.00", "2026-01-04": "10.00",
               "2026-01-05": "5.00"},                           # 拆股日腰斩（校正后非跌停）
    "600900": {"2026-01-06": "10.00"},                          # 无前收（新股近似）
}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——11 syms flat bars vol=10000 + 3 行动行）。"""
    import datetime as dt

    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym, bars_ in sorted(PX.items()):
        for ts, c in sorted(bars_.items()):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(c), high=D(c), low=D(c), close=D(c), volume=10000,
                             amount=None, adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    st.upsert_actions([
        dict(board="LIVE", symbol_id="600400", ts="2026-01-06", type="DIVIDEND",
             per_share_cash=D("1.000000"), split_ratio=None, source_id="witness"),
        dict(board="LIVE", symbol_id="600500", ts="2026-01-05", type="SPLIT",
             per_share_cash=None, split_ratio=D("2.000000"), source_id="witness"),
        dict(board="LIVE", symbol_id="600600", ts="2026-01-05", type="SPLIT",
             per_share_cash=None, split_ratio=D("2.000000"), source_id="witness"),
    ])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g057.db",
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


def test_g057_main_board_seal_partial(srv):
    """主板 +10% 恰封：close 11.00 = round(10×1.10, 2) ⇒ 派生 lu ⇒ 配额 80
    部分成交 @close + 剩余 LIMIT_UP_NO_FILL（无派生 ⇒ 全额 1000 成交红）。"""
    q = ANCHORS[("S2026Q1", "600100", "2026-01-06")]
    code, obj = _buy(srv, "600100", 1000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("11.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"
    assert obj["rejects"][0]["attempted_qty"] == 1000 - q


def test_g057_one_tick_below_limit_full_fill(srv):
    """差一分 ⛔ 封：10.99 < 11.00 ⇒ 无派生封锁 ⇒ 全额成交（边界精度钉住）。"""
    code, obj = _buy(srv, "600200", 100, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert D(obj["fills"][0]["price"]) == D("10.99")
    assert obj["rejects"] == []


def test_g057_chinext_20pct_seal(srv):
    """创业板前缀幅率 20%：+20% 封（配额 36）/+15% ⛔ 封（⛔ segment 复用 10%
    ⇒ 300200 假封板红）。"""
    q = ANCHORS[("S2026Q1", "300100", "2026-01-06")]
    code, obj = _buy(srv, "300100", 1000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("12.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"
    code, obj = _buy(srv, "300200", 100, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert D(obj["fills"][0]["price"]) == D("11.50")
    assert obj["rejects"] == []


def test_g057_bjb_30pct_seal(srv):
    """北交所前缀 92 幅率 30%：13.00 = round(10×1.30, 2) ⇒ 派生 lu ⇒ 配额 54。"""
    q = ANCHORS[("S2026Q1", "920100", "2026-01-06")]
    code, obj = _buy(srv, "920100", 1000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("13.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"


def test_g057_star_20pct_seal(srv):
    """科创板前缀 688 幅率 20%：12.00 ⇒ 派生 lu ⇒ 配额 18（lot 200 起约束并存）。"""
    q = ANCHORS[("S2026Q1", "688100", "2026-01-06")]
    code, obj = _buy(srv, "688100", 1000, "2026-01-05")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("12.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"


def test_g057_dividend_exdate_sell_not_sealed(srv):
    """除息日卖出：参考价 = 前收 − 红利 = 9.00 ⇒ 跌停价 8.10 > close 9.00 ⇒
    ⛔ 封锁（无校正 ⇒ dn 9.00 ⇒ 假跌停封锁卖单红）；DIVIDEND 窗内到账。"""
    code, obj = _buy(srv, "600400", 100, "2026-01-04")      # exec 01-05 @10.00
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    code, obj = _sell(srv, "600400", 100, "2026-01-05")     # exec 01-06（除息日）
    assert code == 200
    assert obj["actions_applied"] == [{"type": "DIVIDEND", "symbol_id": "600400",
                                       "ts": "2026-01-06"}]
    assert obj["fills"][0]["qty"] == 100                    # 参考价校正 ⇒ 全额卖出
    assert D(obj["fills"][0]["price"]) == D("9.00")
    assert obj["rejects"] == []


def test_g057_split_exdate_buy_sealed(srv):
    """拆股除权日买入：参考价 = 前收/2 = 5.00 ⇒ 涨停价 5.50 = close ⇒ 派生 lu ⇒
    配额 12 部分成交（无校正 ⇒ 涨停价 11.00 ⇒ 漏封全额成交红）。"""
    q = ANCHORS[("S2026Q1", "600500", "2026-01-05")]
    code, obj = _buy(srv, "600500", 1000, "2026-01-04")     # exec 01-05（除权日）
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("5.50")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"
    assert obj["rejects"][0]["attempted_qty"] == 1000 - q


def test_g057_split_exdate_sell_not_sealed(srv):
    """拆股除权日卖出：SPLIT 窗内到账（qty 100→200）+ 参考价 5.00 ⇒ dn 4.50 ⇒
    ⛔ 封锁 ⇒ 200 股全额卖出（无校正 ⇒ dn 9.00 ⇒ 假跌停封锁红）。"""
    code, obj = _buy(srv, "600600", 100, "2026-01-03")      # exec 01-04 @10.00
    assert code == 200
    code, obj = _sell(srv, "600600", 200, "2026-01-04")     # exec 01-05（除权日）
    assert code == 200
    assert obj["actions_applied"] == [{"type": "SPLIT", "symbol_id": "600600",
                                       "ts": "2026-01-05"}]
    assert obj["fills"][0]["qty"] == 200
    assert D(obj["fills"][0]["price"]) == D("5.00")
    assert obj["rejects"] == []


def test_g057_advance_sealed_day_partial(srv):
    """advance 路径：STOP GTC 01-06 未触发续挂 → 01-07 派生 lu（10.50→11.55）⇒
    触发 + 配额 451 部分成交 @close + 剩余续挂（advance prev = 前一日最后 bar）。"""
    q = ANCHORS[("S2026Q1", "600300", "2026-01-07")]
    code, obj = _buy(srv, "600300", 1000, "2026-01-05",
                     type="STOP", stop_price="10.80", tif="GTC")
    assert code == 200
    assert obj["fills"] == [] and obj["pending"][0]["qty"] == 1000
    code, obj = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07"})
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("11.55")
    assert obj["pending"][0]["qty"] == 1000 - q      # GTC 剩余续挂（无 reject 落账）


def test_g057_no_prev_bar_no_seal(srv):
    """无前收（新股/首日）⇒ (False, False) ⇒ 派生休眠全额成交（首日无涨跌幅近似）。"""
    code, obj = _buy(srv, "600900", 100, "2026-01-05")      # exec 01-06（唯一 bar）
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert obj["rejects"] == []
