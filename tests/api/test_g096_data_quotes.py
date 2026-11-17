# tests/api/test_g096_data_quotes.py —— G096 交易台标的点选数据面（B190/D195 = 游戏外壳批二）
# 判据（用户痛点「股票代码还要自己找，来回切换麻烦的要死」→ 批二 = LIVE 可交易
# 标的最新行情公开读面 GET /data/quotes——点选列表「代码/最新价/涨跌」实底）：
#   ① 形状与最新性：quotes 每标的 = 最新一根（ts/close/volume）+ 前收 prev_close
#     （rn<=2 窗口——ORDER BY ts DESC 判序）；close/prev_close 字符串（Decimal CAST）；
#     字典序排序；
#   ② 公开语义：无任何凭证头 GET ⇒ 200（⛔ secret——data/health 同款只读观测面）；
#   ③ 诚实缺省 + board 隔离：仅一根 bar 标的 prev_close=None（涨跌 web 派生
#     ⛔ 服务端代算）；SYNTH/BLIND 板行 ⛔ 混入（LIVE 面单点）；prev_ts（B191/LF3-04）
#     = 次新 bar 日期（次新 ≠ 上一交易日——长停牌间隔失真判定原料，web dayPct 降级）；
#   ④ live_store None ⇒ 503（rank D83 同族——⛔ 裸 500）。
# 变异候选：latest_quotes 删 ORDER BY ts DESC ⇒ latest/prev 倒置①红；
#   WHERE board= 删 ⇒ ③隔离臂红；503 分支删 ⇒ ④裸 500 红；路由误加
#   _check_secret ⇒ ②公开臂红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B190"


def _live_store(tmp_path):
    """LIVE 盘（3 标的：齐格 2 + 单根 1）+ SYNTH/BLIND 污染行（隔离臂证人）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)), close=D(str(c)),
                             volume=10000, amount=None, adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    # 单根标的（prev_close=None 诚实缺省臂）
    rows.append(dict(board="LIVE", season_id=None, symbol_id="3000003",
                     ts="2026-01-07", open=D("5"), high=D("5"), low=D("5"), close=D("5"),
                     volume=700, amount=None, adj_factor=D("1"), halted=False,
                     limit_up=D("0"), limit_down=D("0"), source_id="witness",
                     as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                     freshness="DELAYED"))
    # 污染行：SYNTH/BLIND 板同库（⛔ 混入 LIVE quotes）
    for board in ("SYNTH", "BLIND"):
        rows.append(dict(board=board, season_id=None, symbol_id="3000001",
                         ts="2026-01-08", open=D("99"), high=D("99"), low=D("99"),
                         close=D("99"), volume=1, amount=None, adj_factor=D("1"),
                         halted=False, limit_up=D("0"), limit_down=D("0"),
                         source_id="witness", as_of=None,
                         ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g096.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


@pytest.fixture()
def srv_no_live(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g096n.db",
                       secret=SECRET, live_store=None,
                       experiments_path=tmp_path / "expn.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(url):
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g096_quotes_latest_prev_shape(srv):
    """①形状与最新性：最新一根 + 前收（字符串 Decimal）+ 字典序。"""
    code, obj = _get(srv + "/data/quotes")
    assert code == 200, obj
    assert obj["ok"] is True and obj["service"] == "markettwin-api"
    assert isinstance(obj["generated_at"], str) and obj["generated_at"]
    q = obj["quotes"]
    assert [x["symbol_id"] for x in q] == ["3000001", "3000002", "3000003"]
    a, b = q[0], q[1]
    assert a["ts"] == "2026-01-07" and float(a["close"]) == 12.0
    assert float(a["prev_close"]) == 11.0 and a["volume"] == 10000
    assert a["prev_ts"] == "2026-01-06"    # B191/LF3-04：次新 bar 日期随发（间隔降级原料）
    assert b["ts"] == "2026-01-07" and float(b["close"]) == 25.0
    assert float(b["prev_close"]) == 22.0 and b["volume"] == 10000
    assert b["prev_ts"] == "2026-01-06"


def test_g096_public_read_no_credentials(srv):
    """②公开语义：无任何凭证头 GET ⇒ 200（⛔ secret 读面）。"""
    code, obj = _get(srv + "/data/quotes")
    assert code == 200 and len(obj["quotes"]) == 3


def test_g096_single_bar_prev_null_and_board_isolation(srv):
    """③诚实缺省 + board 隔离：单根标的 prev_close=None；SYNTH/BLIND ⛔ 混入。"""
    code, obj = _get(srv + "/data/quotes")
    assert code == 200
    q = {x["symbol_id"]: x for x in obj["quotes"]}
    assert q["3000003"]["prev_close"] is None          # 诚实缺省——涨跌 web 派生
    assert q["3000003"]["prev_ts"] is None              # B191/LF3-04：单根 ⇒ 无次新日期
    assert float(q["3000003"]["close"]) == 5.0 and q["3000003"]["volume"] == 700
    assert q["3000001"]["ts"] == "2026-01-07"          # 2026-01-08 污染行未抬最新（board 隔离）
    assert float(q["3000001"]["close"]) == 12.0        # 99 污染价未入
    assert len(obj["quotes"]) == 3                     # ⛔ SYNTH/BLIND 增行


def test_g096_no_live_store_503(srv_no_live):
    """④live_store None ⇒ 503（rank D83 同族——⛔ 裸 500）。"""
    code, obj = _get(srv_no_live + "/data/quotes")
    assert code == 503, (code, obj)
    assert "live_store" in obj["error"]
