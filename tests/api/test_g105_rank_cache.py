# tests/api/test_g105_rank_cache.py —— G105 rank 按季缓存端到端（B203/D209 = W2 体验修复）
# 判据（loomy-found 卷 10/交接 B202 队列实锤：盲池分位首查 13.4-14.5s × 前端 15s abort
#   多数静默失败——毕业动线唯一排名入口等于坏的）：
#   ① 一致性与缓存语义：首查 200 cache_hit=False → 复查 200 cache_hit=True 且
#     official/diagnostics 逐键全等（分位与玩家无关——同季全等值 D209 前提）；
#   ② 缓存不旁路鉴权：缓存已热后游客（无 secret 无 token）POST rank 仍 401
#     （闸序 = _auth_progression 先于缓存查——⛔ 缓存旁路权限）；
#   ③ 缓存体 purity 复验：cache_hit=True 响应仍过 assert_rank_purity 语义
#     （official.source ∈ {BLIND} + value 0-1 Decimal 字符串——G047 服务面同构）。
# 失效口径注记（D209）：进程生命周期内不自动失效——重产注册快照须重启服务方见新值
#   （本地 MVP 演示可接受；跨 sid 键隔离由 SEASON_RE + dict 键天然保证）。
# fixture：G095 同构三件（BLIND 快照 + SYNTH 快照 + live_scan + live_store）——
#   本证人不跨文件 import（G095/G096 先例）。
# 变异候选：缓存查放闸前 ⇒ ②臂红；cache_hit 恒 False ⇒ ①臂红；
#   缓存返回可变引用被就地改写 ⇒ ①等值臂红（本实现返回 {**cached, "cache_hit": True}
#   解构新对象——⛔ 就地污染缓存体）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B203"

_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}


def _write_probes(root: Path):
    blind = root / "b105-blind"
    blind.mkdir(parents=True)
    (blind / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "B-0001", "open": "9.8",
             "high": "10.1", "low": "9.7", "close": "10.0", "volume": 100},
            {"symbol_id": "B4A71EB8E", "ts": "B-0002", "open": "10.0",
             "high": "11.2", "low": "10.9", "close": "11.0", "volume": 110},
            {"symbol_id": "B4A71EB8E", "ts": "B-0003", "open": "11.0",
             "high": "12.3", "low": "11.8", "close": "12.0", "volume": 120},
            {"symbol_id": "BAAAA1111", "ts": "B-0001", "open": "19.0",
             "high": "20.2", "low": "19.5", "close": "20.0", "volume": 200},
            {"symbol_id": "BAAAA1111", "ts": "B-0002", "open": "20.0",
             "high": "22.5", "low": "21.8", "close": "22.0", "volume": 220},
            {"symbol_id": "BAAAA1111", "ts": "B-0003", "open": "22.0",
             "high": "25.6", "low": "24.9", "close": "25.0", "volume": 250},
        ],
        "reveal_schedule": [["B-0001", 1], ["B-0002", 2]],
    }), encoding="utf-8")
    (blind / "audit.json").write_text(
        json.dumps({"leak_clean": True, "bars": 1,
                    "brute_force_guard_clean": True}), encoding="utf-8")
    synth = root / "b105-synth"
    synth.mkdir()
    bars = [{"board": "SYNTH", "symbol_id": sym, "ts": f"T{i:02d}",
             "open": v, "high": v, "low": v, "close": v,
             "volume": 1000, "adj_factor": 1, "halted": False}
            for sym, vals in sorted(_PX.items())
            for i, v in enumerate(vals, start=1)]
    (synth / "synth_snapshot.json").write_text(
        json.dumps({"season_id": "S2026Q1", "synth_bars": bars}), encoding="utf-8")
    (synth / "live_scan.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "window": ["2026-01-05", "2026-01-07"],
        "symbols": ["3000001", "3000002"],
    }), encoding="utf-8")


def _live_store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)), close=D(str(c)),
                             volume=10000, amount=None, adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    _write_probes(tmp_path)
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g105.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _rank(url, secret=None, token=None):
    req = urllib.request.Request(url + "/season/S2026Q1/rank", data=b"{}", method="POST",
                                 headers={"Content-Type": "application/json"})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    if token is not None:
        req.add_header("X-Auth-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g105_cache_hit_and_consistency(srv):
    """①首查 False → 复查 True，official/diagnostics 逐键全等（分位与玩家无关 D209）。"""
    code, first = _rank(srv, secret=SECRET)
    assert code == 200, first
    assert first.get("cache_hit") is False, first
    code, second = _rank(srv, secret=SECRET)
    assert code == 200, second
    assert second.get("cache_hit") is True, second
    assert second["official"] == first["official"]
    assert second["diagnostics"] == first["diagnostics"]


def test_g105_cache_no_auth_bypass(srv):
    """②缓存热后游客仍 401（闸序 = _auth_progression 先于缓存——⛔ 缓存旁路权限）。"""
    code, _ = _rank(srv, secret=SECRET)
    assert code == 200
    code2, obj2 = _rank(srv)                      # 无 secret 无 token
    assert code2 == 401, (code2, obj2)


def test_g105_cached_body_purity(srv):
    """③缓存体 purity：复查响应仍满足 G047 服务面语义（source=BLIND + 0≤value≤1）。"""
    _rank(srv, secret=SECRET)
    code, obj = _rank(srv, secret=SECRET)
    assert code == 200 and obj["cache_hit"] is True
    v = D(obj["official"]["value"])
    assert D("0") <= v <= D("1")
    assert obj["official"]["source"] == "BLIND"
