# tests/api/test_g189_b291_read_bars_many.py —— G189 多标的一次读收口（B291/ENG）
# 背景：真实数据面 POST /rank 首查 **9.01s**（live_scan 517 标 × 逐标 read_bars = 517
# 查询；同 K032 逐标循环族）；boards LIVE 臂 / 影子现读同款。判据：
#   ① Store.read_bars_many 与逐标 read_bars 行集恒等（多 symbol/日期窗/行序无关）。
#   ② 空标的集 ⇒ []（⛔ 全表扫）。
#   ③ board/窗口过滤同源（窗内截断、窗首日边界）。
#   ④ /rank 集成：read_bars 全面禁用仍 200（逐标循环行为面根除——修前必炸）。
#   ⑤ 源码锚：三消费面接线 read_bars_many + 无 `for s in scan["symbols"]` 逐标读。
# 变异候选：改回逐标循环 ⇒ ④红；read_bars_many 丢 board 过滤 ⇒ ③红；空集全表扫 ⇒ ②红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B291"
_TSS = ["2026-01-05", "2026-01-06", "2026-01-07"]


def _bar(sym: str, ts: str, close: float) -> dict:
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=D(str(close)), high=D(str(close)), low=D(str(close)),
                close=D(str(close)), volume=10000, amount=None,
                adj_factor=D("1"), halted=False, limit_up=D("0"),
                limit_down=D("0"), source_id="witness", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc),
                freshness="DELAYED")


def _store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym, closes in {"3000001": [10.0, 11.0, 12.0],
                        "3000002": [20.0, 22.0, 25.0]}.items():
        rows += [_bar(sym, ts, c) for ts, c in zip(_TSS, closes)]
    rows.append(dict(_bar("3000003", "2026-01-05", 5.0), board="SYNTH"))
    st.upsert_bars(rows)
    return st


def _probes(tmp_path):
    root = tmp_path / "probes"
    good = root / "b028-blind-snapshot"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B1", "ts": "B-0001", "close": "10.0"},
            {"symbol_id": "B1", "ts": "B-0002", "close": "11.0"},
            {"symbol_id": "B2", "ts": "B-0001", "close": "20.0"},
            {"symbol_id": "B2", "ts": "B-0002", "close": "22.0"},
        ],
        "reveal_schedule": [["B-0001", 1]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "brute_force_guard_clean": True}), encoding="utf-8")
    scan = root / "b055-alpha-scan"
    scan.mkdir(parents=True)
    (scan / "synth_snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "synth_bars": [
            {"symbol_id": "SY1", "ts": "SYNTH-0001", "close": "10.0"},
            {"symbol_id": "SY1", "ts": "SYNTH-0002", "close": "10.5"},
            {"symbol_id": "SY2", "ts": "SYNTH-0001", "close": "20.0"},
            {"symbol_id": "SY2", "ts": "SYNTH-0002", "close": "19.0"},
        ],
    }), encoding="utf-8")
    (scan / "live_scan.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "window": ["2026-01-05", "2026-01-07"],
        "symbols": ["3000001", "3000002"],
    }), encoding="utf-8")
    return root


def test_g189_1_many_equals_per_symbol(tmp_path):
    """① 行集恒等（多 symbol/窗口/行序无关）。"""
    st = _store(tmp_path)
    many = st.read_bars_many("LIVE", ["3000002", "3000001", "3000002"],
                             "2026-01-05", "2026-01-07")
    one = []
    for sym in ("3000001", "3000002"):
        one += st.read_bars("LIVE", sym, "2026-01-05", "2026-01-07")

    def _k(r):
        return (r["symbol_id"], str(r["ts"]), str(r["close"]))

    assert sorted(map(_k, many)) == sorted(map(_k, one))
    assert len(many) == 6
    st.close()


def test_g189_2_empty_symbols(tmp_path):
    """② 空标的集 ⇒ []。"""
    st = _store(tmp_path)
    assert st.read_bars_many("LIVE", [], "2026-01-05", "2026-01-07") == []
    assert st.read_bars_many("LIVE", set(), "2026-01-05", "2026-01-07") == []
    st.close()


def test_g189_3_board_and_window_filter(tmp_path):
    """③ board/窗口过滤同源。"""
    st = _store(tmp_path)
    rows = st.read_bars_many("LIVE", ["3000001", "3000003"],
                             "2026-01-06", "2026-01-06")
    assert [(r["symbol_id"], str(r["ts"])) for r in rows] == [("3000001", "2026-01-06")]
    assert st.read_bars_many("SYNTH", ["3000003"], "2026-01-05", "2026-01-07")
    st.close()


@pytest.fixture()
def srv(tmp_path):
    st = _store(tmp_path)
    root = _probes(tmp_path)
    srv_ = make_server(probes_root=root, db_path=tmp_path / "g189.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", st
    srv_.shutdown()


def _post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("X-Server-Secret", SECRET)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_g189_4_rank_never_reads_per_symbol(srv):
    """④ /rank：read_bars 全面禁用仍 200（逐标循环根除）。"""
    base, st = srv

    def _ban(*a, **k):
        raise AssertionError("逐标 read_bars 复辟——G189/④")

    st.read_bars = _ban   # type: ignore[method-assign]
    code, body = _post(f"{base}/season/S2026Q1/rank", {})
    assert code == 200, body
    assert body["official"]["source"] == "BLIND"
    assert body["recompute"].startswith("server-side")


def test_g189_5_source_anchors():
    """⑤ 三消费面接线 + 无逐标循环。"""
    src = (Path(__file__).resolve().parents[2] / "packages" / "api"
           / "server.py").read_text(encoding="utf-8")
    assert src.count("read_bars_many(") == 3
    assert 'for s in scan["symbols"]' not in src
    db = (Path(__file__).resolve().parents[2] / "packages" / "store"
          / "db.py").read_text(encoding="utf-8")
    assert "def read_bars_many" in db
    assert "_bar_columns_locked" in db
