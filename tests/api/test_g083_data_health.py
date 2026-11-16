# tests/api/test_g083_data_health.py —— G083 数据健康读端点
# （B166/差距③序二刀一——docs/02 §七 屏 3「数据健康页」（M1 优先级）服务面）。
# 判据：GET /data/health 每源聚合现读——每源 = bars.source_id × board（分组
# 维度两键——同源两盘两行 ⛔ 合并）；条数/标的数/min-max ts + freshness
# 三值分布（FRESH/DELAYED/STALE——I5 列现读 ⛔ 恒零）；⛔ secret 公开读面
# （health/snapshot 同款——D102 GET 先例）；live_store None ⇒ 503（rank D83
# 同族 ⛔ 静默空）；空库 ⇒ sources=[]（⛔ 虚构行——诚实缺省 D10）。
# 配额余量/故障转移日志 = ⛔ 数据未持久化——⛔ 假数据（诚实缺省——屏面注记）。
# 变异候选：聚合丢 freshness 分布（恒 0）⇒分布臂红；GROUP BY 丢 board（源×盘
# 合并）⇒分组臂红；live_store None 静默空 sources（⛔ 503）⇒注入臂红；secret
# 误加（公开面 401）⇒公开臂红；空库虚构行（⛔ []）⇒诚实臂红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B166"


def _bars(source_id: str, board: str, sym: str, ts: str, freshness: str) -> dict:
    c = D("10.00")
    return dict(board=board, season_id=None, symbol_id=sym, ts=ts,
                open=c, high=c, low=c, close=c, volume=10000, amount=None,
                adj_factor=D("1"), halted=False, limit_up=D("0"),
                limit_down=D("0"), source_id=source_id, as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc),
                freshness=freshness)


def _live_store(tmp_path):
    """多源 × 多盘 × 多 freshness tmp Store（聚合主臂数据底）。

    witness-a/LIVE：symA1 ×3 ts（FRESH/FRESH/DELAYED）+ symA2 ×2 ts
    （STALE/FRESH）⇒ bars 5/symbols 2/FRESH 3/DELAYED 1/STALE 1；
    witness-a/BLIND：symA1 ×1 ts（FRESH）⇒ bars 1/symbols 1/FRESH 1
    （同源两盘两行——分组臂）；
    witness-b/LIVE：symB1 ×2 ts（DELAYED ×2）⇒ bars 2/symbols 1/DELAYED 2。
    """
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = [
        _bars("witness-a", "LIVE", "symA1", "2026-01-05", "FRESH"),
        _bars("witness-a", "LIVE", "symA1", "2026-01-06", "FRESH"),
        _bars("witness-a", "LIVE", "symA1", "2026-01-07", "DELAYED"),
        _bars("witness-a", "LIVE", "symA2", "2026-01-06", "STALE"),
        _bars("witness-a", "LIVE", "symA2", "2026-01-07", "FRESH"),
        _bars("witness-a", "BLIND", "symA1", "2026-01-07", "FRESH"),
        _bars("witness-b", "LIVE", "symB1", "2026-01-05", "DELAYED"),
        _bars("witness-b", "LIVE", "symB1", "2026-01-06", "DELAYED"),
    ]
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g083.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


@pytest.fixture()
def srv_none(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g083n.db",
                       secret=SECRET)                     # live_store 缺省 None
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


@pytest.fixture()
def srv_empty(tmp_path):
    from store import Store
    st = Store(tmp_path / "empty.duckdb")                 # 空库（schema 初始化零行）
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g083e.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g083_source_health_aggregate(srv):
    """聚合主臂：每源 × 盘聚合逐值对拍（bars/symbols/min-max ts +
    freshness 三值分布——fixture 手算独立复算 ⛔ 硬编码响应复读）。"""
    code, obj = _get(srv + "/data/health")
    assert code == 200
    assert obj["ok"] is True
    assert obj["service"] == "markettwin-api"
    assert "generated_at" in obj                       # I4 服务端权威（存在性 ⛔ 值钉）
    rows = obj["sources"]
    assert [(r["source_id"], r["board"]) for r in rows] == [
        ("witness-a", "BLIND"), ("witness-a", "LIVE"), ("witness-b", "LIVE"),
    ]                                                  # (source_id, board) 字典序
    a_blind, a_live, b_live = rows
    assert a_live["bars"] == 5 and a_live["symbols"] == 2
    assert a_live["min_ts"] == "2026-01-05" and a_live["max_ts"] == "2026-01-07"
    assert a_live["freshness"] == {"FRESH": 3, "DELAYED": 1, "STALE": 1}
    assert a_blind["bars"] == 1 and a_blind["symbols"] == 1
    assert a_blind["min_ts"] == a_blind["max_ts"] == "2026-01-07"
    assert a_blind["freshness"] == {"FRESH": 1, "DELAYED": 0, "STALE": 0}
    assert b_live["bars"] == 2 and b_live["symbols"] == 1
    assert b_live["min_ts"] == "2026-01-05" and b_live["max_ts"] == "2026-01-06"
    assert b_live["freshness"] == {"FRESH": 0, "DELAYED": 2, "STALE": 0}


def test_g083_public_no_secret(srv):
    """公开读臂：⛔ secret 头（health/snapshot 同款公开语义——无头 200 ⛔ 401）。"""
    code, obj = _get(srv + "/data/health")
    assert code == 200
    assert obj["ok"] is True


def test_g083_live_store_missing_503(srv_none):
    """注入臂：live_store None ⇒ 503（rank D83 同族——⛔ 静默空 sources）。"""
    code, obj = _get(srv_none + "/data/health")
    assert code == 503
    assert "live_store" in obj["error"]


def test_g083_empty_store_honest(srv_empty):
    """诚实臂：空库 ⇒ 200 + sources=[]（⛔ 虚构行——诚实缺省 D10）。"""
    code, obj = _get(srv_empty + "/data/health")
    assert code == 200
    assert obj["sources"] == []


def test_g083_multi_board_grouping(srv):
    """分组臂：同源两盘两行（witness-a × BLIND/LIVE——board 分组维度 ⛔ 源合并）。"""
    code, obj = _get(srv + "/data/health")
    assert code == 200
    a_rows = [r for r in obj["sources"] if r["source_id"] == "witness-a"]
    assert sorted(r["board"] for r in a_rows) == ["BLIND", "LIVE"]
    assert {r["bars"] for r in a_rows} == {1, 5}       # ⛔ 合并成 6
