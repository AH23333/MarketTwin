# tests/api/test_g153_t02_maintenance_gauge.py —— G153 空头维保比例回包刀 + 仪表
# 数据源（B251/T-02 · D158 · 卷 21 弹药包）。
# 判据：trade 四动作 / advance（主 + 同日 no-op）/ account 响应顶层
# maintenance_ratio（账户级标量 ⛔ 塞 _shorts_view）；空头 0 ⇒ None 透传
#（⛔ 伪 "1.00"）；价面 = es LIVE 最近收盘 ≤ as_of（advance 强平检查同闭包
# ——卷 21 雷②「两处同函数值」）；强平 ⇒ None + liquidations 回执交代
#（两者必居其一 ⛔ 既无预警又无回执——验收 1）；/account as_of = 账户游戏
# 前沿 last_trade_date（⛔ "2999" 未来价泄漏——arm 5 前沿钉）；money 两位
# 随 kernel（⛔ API 二轮格式化——逐字串验收 3）；advance 响应与 /account
# 同串（引擎单源三方一致——验收 4）。
# 变异候选：回包键漏接（trade/advance/account 任一）⇒ 对应臂红；空头 0
# 改 "1.00" 伪数 ⇒ arm 2/4 红；API 层 round/toFixed 二轮 ⇒ 逐字串臂红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server

SECRET = "witness-secret-G153"

# PX 冻结锚：600100 flat 10（100 股小额臂——佣 5.00 最低档）；600300/600400
# flat 10 量能 3,000,000（g066 同锚——30 万股全额成交面）；600500 涨价梯
# 01-05/06 @10 → 01-07 @16 → 01-08 @20（arm 5/6 价升面；01-08 @20 = 前沿钉
# 诱饵——/account 读 "2999" 最新价 ⇒ "5.50" ≠ 前沿基 "6.87" 红线）。
# CN 费率锚：SHORT 卖边（佣 0.00025 最低 5 + 印花 0.0005 + 过户 0.00001）/
# COVER 买边（佣 0.00025 + 过户 0.00001——印花买边免）；融券费 0.00025/日
#（〔开仓日, 推进日〕窗口 1 日——g066 750.00×2 同源）；维保线 1.30。
PX = {
    "600100": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600300": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600400": {f"2026-01-0{d}": (10, 10, 10, 10) for d in range(5, 10)},
    "600500": {"2026-01-05": (10, 10, 10, 10), "2026-01-06": (10, 10, 10, 10),
               "2026-01-07": (16, 16, 16, 16), "2026-01-08": (20, 20, 20, 20)},
}
VOL = {s: (3_000_000 if s in ("600300", "600400", "600500") else 100_000)
       for s in PX}


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——4 syms bars）。"""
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g153.db",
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


def test_g153_1_trade_short_carries_ratio(srv):
    """trade 四动作臂（short）：回包顶层 maintenance_ratio = money(
    1,000,994.49/1,000) = "1000.99"（逐字串 ⛔ toFixed 二番——验收 3；
    成本锚 = 佣 5.00 最低 + 印花 0.50 + 过户 0.01 = 5.51——g066 健康臂
    1,000,994.24 同源〔该锚扣 1 日融券费 0.25〕）。"""
    code, obj = _trade(srv, "short", "600100", 100, "2026-01-05")
    assert code == 200
    assert obj["cash"] == "1000994.49"
    assert obj["maintenance_ratio"] == "1000.99"
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["cash"] == "1000994.24"      # g066 健康臂锚交叉
    assert obj["maintenance_ratio"] == "1000.99"   # 推进后同串（flat 价稳态）


def test_g153_2_no_shorts_null(srv):
    """无空头 ⇒ None 透传（⛔ 伪 "1.00"）：trade（buy）/ advance / account
    三面 null（验收 2——面板零行数据源）。"""
    code, obj = _trade(srv, "buy", "600100", 100, "2026-01-05")
    assert code == 200
    assert obj["maintenance_ratio"] is None
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["maintenance_ratio"] is None
    code, obj = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert obj["maintenance_ratio"] is None


def test_g153_3_advance_yellow_band_133(srv):
    """advance 预警臂（黄档 1.30~1.50）：30 万股空头（g066 同锚 cash
    3,997,720.00）⇒ 计提 750.00 ⇒ ratio = money(3,996,970/3,000,000) =
    "1.33" ≥ 1.30 不触发（liquidations []——「贴线」可见带）；同日重入
    no-op 分支同串（主分支同形——B251 四面刀完整性）。"""
    code, obj = _trade(srv, "short", "600300", 300000, "2026-01-05")
    assert code == 200
    assert obj["cash"] == "3997720.00"
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["maintenance_ratio"] == "1.33"
    assert obj["liquidations"] == []
    code, obj = _advance(srv, "2026-01-07")   # 同日重入 no-op
    assert code == 200
    assert obj["maintenance_ratio"] == "1.33"


def test_g153_4_liquidation_null_and_receipt(srv):
    """强平臂（g066 触发链同锚）：双 30 万股空头 ⇒ advance ratio 1.17 < 1.30
    全平——响应 maintenance_ratio is None（强平后空头 0 ⇒ None 透传
    ⛔ 伪数）+ liquidations 回执在场（验收 1「两者必居其一」强平事件侧——
    ⛔ 既无预警又无回执）。"""
    _trade(srv, "short", "600300", 300000, "2026-01-05")
    _trade(srv, "short", "600400", 300000, "2026-01-05")
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["liquidations"] == [
        {"symbol_id": "600300", "qty": 300000, "price": "10.00",
         "costs_total": "780.00"},
        {"symbol_id": "600400", "qty": 300000, "price": "10.00",
         "costs_total": "780.00"}]
    assert obj["maintenance_ratio"] is None
    assert obj["shorts"] == []
    assert obj["cash"] == "992380.00"        # g066 锚交叉


def test_g153_5_account_frontier_and_same_string(srv):
    """/account 臂（验收 4 三方同源）：10,000 股 @10 空头 ⇒ advance 01-07
    （价 16 不触发：money(1,099,899/160,000) = "6.87"）⇒ /account
    maintenance_ratio == "6.87"（advance 响应同串）；前沿钉：as_of =
    last_trade_date（01-07 ⇒ 价 16）——读 "2999" 最新价 ⇒ 01-08 @20 ⇒
    "5.50" ≠ 同串红线（⛔ 未来价泄漏）。"""
    code, obj = _trade(srv, "short", "600500", 10000, "2026-01-05")
    assert code == 200
    assert obj["cash"] == "1099924.00"
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["maintenance_ratio"] == "6.87"
    code, obj = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert obj["maintenance_ratio"] == "6.87"


def test_g153_6_acceptance_price_rise_disjunction(srv):
    """验收 1 臂（卷 21 §五）：开空 100,000 股 @10、advance 至价 16——
    trade 回包预警先行（money(1,999,240/1,000,000) = "2.00"）；推进检查
    money(1,998,990/1,600,000) = 1.25 档 < 1.30 ⇒ 引擎当场全平（两者
    必居其一：强平事件 + maintenance_ratio None——回执交代 ⛔ 无声改台账）。
    强平价 "16.00" + COVER 费用 416.00（佣 400 + 过户 16——印花买边免）。"""
    code, obj = _trade(srv, "short", "600500", 100000, "2026-01-05")
    assert code == 200
    assert obj["cash"] == "1999240.00"
    assert obj["maintenance_ratio"] == "2.00"
    code, obj = _advance(srv, "2026-01-07")
    assert code == 200
    assert obj["liquidations"] == [
        {"symbol_id": "600500", "qty": 100000, "price": "16.00",
         "costs_total": "416.00"}]
    assert obj["maintenance_ratio"] is None
    assert obj["shorts"] == []
