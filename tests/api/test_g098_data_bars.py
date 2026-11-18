# tests/api/test_g098_data_bars.py —— G098 核心循环一屏数据面（B193/D198 = 游戏外壳批三）
# 判据（用户痛点「来回切换麻烦的要死」→ 批三 = 行情/下单/持仓/推进同屏闭环——
# 交易台行情速览卡迷你 K 线实底 GET /data/bars/{symbol}/{days}）：
#   ① 形状与「最近 N 根」语义：bars = 单标的最近 N 根 ts 升序（倒序 LIMIT N 子查询
#     再正序外排——「最近 N」⛔「头 N」）；OHLC 字符串（Decimal CAST）+ volume 整数；
#   ② 公开语义：无任何凭证头 GET ⇒ 200（⛔ secret——data/quotes 同款只读观测面）；
#   ③ board 隔离 + 未知标的 404：SYNTH/BLIND 板行 ⛔ 泄入（LIVE 面单点——污染行
#     ts 更晚也 ⛔ 抬入）；无行标的 404（⛔ 空 200 假面）；
#   ④ 参数防线：days 非数字 / 越界（0、251）⇒ 400；代码格式非法（特殊字符）⇒ 400；
#     live_store None ⇒ 503（⛔ 裸 500——rank D83 同族）。
# 变异候选：recent_bars 子查询 ORDER BY ts DESC 删 ⇒ ①「头 N」红；board= 删 ⇒
#   ③隔离臂红；404 分支删 ⇒ ③空 200 红；days 越界校验删 ⇒ ④裸面红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B193"


def _live_store(tmp_path):
    """LIVE 盘（2 标的 × 5 日 + 单根标的）+ SYNTH/BLIND 污染行（隔离臂证人）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    px = {"3000001": [10.0, 11.0, 12.0, 11.5, 13.0],
          "3000002": [20.0, 22.0, 25.0, 24.0, 26.0]}
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c + 0.5)), low=D(str(c - 0.5)),
                             close=D(str(c)), volume=10000 + i, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    # 单根标的（404 反证位——LIVE 有行 ⇒ ⛔ 404）
    rows.append(dict(board="LIVE", season_id=None, symbol_id="3000003",
                     ts="2026-01-07", open=D("5"), high=D("5"), low=D("5"),
                     close=D("5"), volume=700, amount=None, adj_factor=D("1"),
                     halted=False, limit_up=D("0"), limit_down=D("0"),
                     source_id="witness", as_of=None,
                     ingested_at=dt.datetime.now(dt.timezone.utc),
                     freshness="DELAYED"))
    # 污染行：SYNTH/BLIND 板（⛔ 泄入 LIVE bars——3000009 仅异板有行）
    for board in ("SYNTH", "BLIND"):
        rows.append(dict(board=board, season_id=None, symbol_id="3000001",
                         ts="2026-01-10", open=D("99"), high=D("99"), low=D("99"),
                         close=D("99"), volume=1, amount=None, adj_factor=D("1"),
                         halted=False, limit_up=D("0"), limit_down=D("0"),
                         source_id="witness", as_of=None,
                         ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
        for ts in ["2026-01-06", "2026-01-07"]:
            rows.append(dict(board=board, season_id=None, symbol_id="3000009",
                             ts=ts, open=D("7"), high=D("7"), low=D("7"),
                             close=D("7"), volume=1, amount=None, adj_factor=D("1"),
                             halted=False, limit_up=D("0"), limit_down=D("0"),
                             source_id="witness", as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g098.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


@pytest.fixture()
def srv_no_live(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g098n.db",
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


def test_g098_recent_n_ascending_shape(srv):
    """①形状与「最近 N 根」：N=3 ⇒ 最后 3 根 ts 升序（⛔ 头 3 根）。"""
    code, obj = _get(srv + "/data/bars/3000001/3")
    assert code == 200, obj
    assert obj["ok"] is True and obj["service"] == "markettwin-api"
    assert obj["symbol_id"] == "3000001" and obj["days"] == 3
    assert isinstance(obj["generated_at"], str) and obj["generated_at"]
    bars = obj["bars"]
    assert [b["ts"] for b in bars] == ["2026-01-07", "2026-01-08", "2026-01-09"]  # 尾 3 根 ⛔ 头 3 根
    b9 = bars[2]
    assert float(b9["open"]) == 13.0 and float(b9["high"]) == 13.5
    assert float(b9["low"]) == 12.5 and float(b9["close"]) == 13.0
    assert b9["volume"] == 10004                     # volume 随日递增——尾行证人


def test_g098_public_read_no_credentials(srv):
    """②公开语义：无任何凭证头 GET ⇒ 200（⛔ secret 读面）。"""
    code, obj = _get(srv + "/data/bars/3000002/60")
    assert code == 200 and len(obj["bars"]) == 5     # 全量 5 根 < 60 上限
    assert [b["ts"] for b in obj["bars"]][0] == "2026-01-05"


def test_g098_board_isolation_and_unknown_404(srv):
    """③board 隔离 + 未知 404：SYNTH/BLIND 污染 ⛔ 泄；无行标的 404 ⛔ 空 200。"""
    code, obj = _get(srv + "/data/bars/3000001/250")
    assert code == 200
    assert len(obj["bars"]) == 5                     # 2026-01-10 污染行 ⛔ 抬入（隔离）
    assert obj["bars"][4]["ts"] == "2026-01-09"      # 最新仍 LIVE 尾行（99 污染价 ⛔ 入）
    code, obj = _get(srv + "/data/bars/3000009/60")  # 仅异板有行 ⇒ LIVE 无行
    assert code == 404, (code, obj)
    assert "无行情" in obj["error"]


def test_g098_param_guards_and_503(srv, srv_no_live):
    """④参数防线：days 非数字/越界 ⇒ 400；代码格式 ⇒ 400；live_store None ⇒ 503。"""
    for bad in ("/data/bars/3000001/abc", "/data/bars/3000001/0",
                "/data/bars/3000001/251", "/data/bars/30000%201/5"):
        code, obj = _get(srv + bad)
        assert code == 400, (bad, code, obj)
        assert "⛔" in obj["error"]
    code, obj = _get(srv + "/data/bars/NO_SUCH/5")   # 合式但无行 ⇒ 404（⛔ 400 混淆）
    assert code == 404, (code, obj)
    code, obj = _get(srv_no_live + "/data/bars/3000001/5")
    assert code == 503, (code, obj)
    assert "live_store" in obj["error"]
