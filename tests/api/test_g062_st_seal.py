# tests/api/test_g062_st_seal.py —— G062 ST 动态段位封板派生（D155——B128）
# 判据：主板段位 ∧ ts < CN_A_ST_UNIFY_DATE（2026-07-06 施行——E013）∧ is_st（正行
# st_status 表）⇒ 幅率 0.05（旧规 ±5% 补洞——2025-12 600165 *ST ±5% 一字板实证族）；
# 施行日后主板 ST 统一 ±10%（新规——is_st 查而不改幅率）；创 ST ±20% 同板位（⛔
# 主板 ST 分支误挂 0.05 ⇒ 300163 +20% 漏封红）；缺行 ⇒ False 保守缺省；trade 端到端
# seal_quota 部分成交 + LIMIT_UP/DOWN_NO_FILL（G056/G057 同源语义）。
# 变异候选：施行日界丢（< 改 ≤ / 删日期闸）⇒ 000691 新规 +5% 假封红；is_st 反转
# （缺行 True）⇒ 600170 全量段位假封红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-D155"

# 冻结锚（公式同 test_g056——vol 恒 10000 → (season, symbol, ts) → quota）
ANCHORS = {
    ("S2026Q1", "600165", "2025-12-02"): 34,   # 旧规 ST +5% 封（本批核心面）
    ("S2026Q1", "600165", "2026-07-07"): 87,   # 新规 ST +10% 封（施行日后）
    ("S2026Q1", "300163", "2025-12-02"): 28,   # 创 ST +20% 封
    ("S2026Q1", "000615", "2025-12-02"): 442,  # 旧规 ST −5% 跌停卖面
}

PX = {
    # 旧规窗（施行日前）：主板 ST +5% 恰封 / 非 ST 同涨幅 ⛔ 封
    "600165": {"2025-12-01": "10.00", "2025-12-02": "10.50",   # ST：+5% ⇒ up 10.50 封
               "2026-07-06": "10.00", "2026-07-07": "11.00"},   # 新规日：+10% ⇒ up 11.00 封
    "600170": {"2025-12-01": "10.00", "2025-12-02": "10.50"},   # 非 ST：+5% < up 11.00 ⛔ 封
    # 新规窗（施行日后）：主板 ST +5% ⛔ 封（统一 10%）
    "000691": {"2026-07-06": "10.00", "2026-07-07": "10.50"},   # ST 施行日后 +5% ⛔ 封
    # 创 ST：板位 20%（⛔ ST 分支误挂 0.05 ⇒ +20% 漏封）
    "300163": {"2025-12-01": "10.00", "2025-12-02": "12.00"},   # ST 创板 +20% ⇒ up 12.00 封
    # 旧规 ST 跌停卖面 + 缺行缺省（11-28 无 ST 行 ⇒ +5% ⛔ 封）
    "000615": {"2025-11-27": "10.00", "2025-11-28": "10.50",    # 缺行日：+5% ⛔ 封（缺省）
               "2025-12-01": "10.00", "2025-12-02": "9.50"},    # ST 日：−5% ⇒ dn 9.50 封
}

# ST 正行（施行日分界双窗实证——600165 跨施行日戴帽连续）
ST_ROWS = {
    "600165": ["2025-12-02", "2026-07-07"],
    "000691": ["2026-07-07"],
    "300163": ["2025-12-02"],
    "000615": ["2025-12-02"],           # 2025-11-28 无行（缺行缺省面）
}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——5 syms flat bars vol=10000 + ST 正行）。"""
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
    ing = dt.datetime.now(dt.timezone.utc)
    st.upsert_st_status([
        dict(board="LIVE", symbol_id=sym, ts=d, is_st=True,
             source_id="witness", ingested_at=ing)
        for sym, days in ST_ROWS.items() for d in days])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g062.db",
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


def test_g062_pre_unify_st_main_5pct_sealed(srv):
    """旧规核心面：施行日前（2025-12-02）主板 ST +5% 恰封——up = round(10×1.05)=10.50
    ⇒ 派生 lu ⇒ 配额 34 部分成交 + 剩余 LIMIT_UP_NO_FILL（无 ST 感知 ⇒ up 11.00
    ⇒ 漏封全额成交红——D155 洞的正面钉住）。"""
    q = ANCHORS[("S2026Q1", "600165", "2025-12-02")]
    code, obj = _buy(srv, "600165", 1000, "2025-12-01")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("10.50")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"
    assert obj["rejects"][0]["attempted_qty"] == 1000 - q


def test_g062_pre_unify_non_st_same_move_not_sealed(srv):
    """同窗同涨幅对照：非 ST 600170 +5% ⇒ up 11.00 > 10.50 ⇒ ⛔ 封全额成交
    （is_st 反转变异——缺行 True ⇒ 假封红）。"""
    code, obj = _buy(srv, "600170", 100, "2025-12-01")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert D(obj["fills"][0]["price"]) == D("10.50")
    assert obj["rejects"] == []


def test_g062_post_unify_st_main_5pct_not_sealed(srv):
    """施行日界：2026-07-07（施行日后）主板 ST +5% ⇒ 新规统一 10% ⇒ up 11.00
    > 10.50 ⇒ ⛔ 封全额成交（日界丢/反 ⇒ 000691 假封红）。"""
    code, obj = _buy(srv, "000691", 100, "2026-07-06")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert D(obj["fills"][0]["price"]) == D("10.50")
    assert obj["rejects"] == []


def test_g062_post_unify_st_main_10pct_sealed(srv):
    """施行日后主板 ST +10% 恰封：up = round(10×1.10)=11.00 ⇒ 派生 lu ⇒ 配额 87
    （旧幅率残留变异 ⇒ up 10.50 < 11.00 漏封红）。"""
    q = ANCHORS[("S2026Q1", "600165", "2026-07-07")]
    code, obj = _buy(srv, "600165", 1000, "2026-07-06")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("11.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"


def test_g062_chinext_st_20pct_sealed(srv):
    """创 ST 板位 20%：+20% ⇒ up 12.00 ⇒ 配额 28（⛔ 主板 ST 0.05 分支误挂创板
    ⇒ 12.00 > round(10×1.05)=10.50 漏封全额红）。"""
    q = ANCHORS[("S2026Q1", "300163", "2025-12-02")]
    code, obj = _buy(srv, "300163", 1000, "2025-12-01")
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("12.00")
    assert obj["rejects"][0]["reason"] == "LIMIT_UP_NO_FILL"


def test_g062_st_row_missing_day_not_sealed(srv):
    """缺行缺省：000615 2025-11-28 无 ST 正行 ⇒ is_st False ⇒ 主板 10% ⇒ +5%
    ⛔ 封全额成交（缺行 True 保守反转 ⇒ 假封红——D155 正行存储语义）。"""
    code, obj = _buy(srv, "000615", 100, "2025-11-27")
    assert code == 200
    assert obj["fills"][0]["qty"] == 100
    assert D(obj["fills"][0]["price"]) == D("10.50")
    assert obj["rejects"] == []


def test_g062_pre_unify_st_limit_down_sell_partial(srv):
    """旧规跌停卖面：施行日前 ST −5% ⇒ dn = round(10×0.95)=9.50 ⇒ 派生 ld ⇒
    先建仓（12-01 平日全额）→ 12-02 卖 1000 ⇒ 配额 442 + 剩余 LIMIT_DOWN_NO_FILL
    （无 ST 感知 ⇒ dn 9.00 ⇒ 漏封全额卖出红——D82 *ST 跌停族对称面）。"""
    q = ANCHORS[("S2026Q1", "000615", "2025-12-02")]
    code, obj = _buy(srv, "000615", 1000, "2025-11-28")       # exec 12-01 @10.00 平日
    assert code == 200
    assert obj["fills"][0]["qty"] == 1000
    code, obj = _sell(srv, "000615", 1000, "2025-12-01")      # exec 12-02（ST 跌停日）
    assert code == 200
    assert obj["fills"][0]["qty"] == q
    assert D(obj["fills"][0]["price"]) == D("9.50")
    assert obj["rejects"][0]["reason"] == "LIMIT_DOWN_NO_FILL"
    assert obj["rejects"][0]["attempted_qty"] == 1000 - q
