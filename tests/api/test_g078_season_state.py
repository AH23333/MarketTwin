# tests/api/test_g078_season_state.py —— G078 赛季生命周期状态机（B151/D172 一期刀一）
# 判据：open 显式落行（隐式 RUNNING → RUNNING 行 + opened_at I4 + idempotent False）；
# open 幂等（已 RUNNING → 200 idempotent True + opened_at ⛔ 重写漂移）；
# settle 尾部转移（RUNNING → SETTLED + settled_at 落行 + GET /status 三键 + DB 行对拍）；
# 四闸面（SETTLED 后 trade/advance/settle/open 全 400——D172 ③ 400 归一）；
# 读面不闸（GET /account、/status 恒 200）；向后兼容（无行 = RUNNING——D172 ②：
# 未 open 直接 trade 成交 200 零破坏）；ARCHIVED 白盒臂（DB 直写 ⇒ 闸门/重开拒）。
# 拒面：401（缺/错 secret——open）、400（坏 sid——open/status）。
# 变异候选：闸门旁路（trade/advance/settle ⛔ 状态查）⇒ SETTLED 后四闸面臂红；
# settle 尾部不落行 ⇒ GET /status SETTLED 臂红；open 幂等重写 opened_at ⇒ 漂移臂红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D172"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（齐格——建仓/闸门臂）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=10000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _write_probes(root: Path):
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（leak_clean）。"""
    good = root / "b151-season-state"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-06", "close": "10.0"},
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-07", "close": "11.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-06", "close": "20.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-07", "close": "22.0"},
        ],
        "reveal_schedule": [["2026-01-06", 1]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "brute_force_guard_clean": True}),
                                      encoding="utf-8")


def _expected_metrics():
    """独立复算 settle claim（等权组合两日收益——settle 校验通过口径——G055 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    db = tmp_path / "g078.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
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


def test_g078_open_lifecycle(srv):
    """open 显式落行 + 幂等（opened_at ⛔ 重写漂移）+ GET /status + DB 行对拍。"""
    url, db = srv
    code, obj = _post(url + "/season/S2026Q1/open", {})
    assert code == 200
    assert obj["season_id"] == "S2026Q1" and obj["status"] == "RUNNING"
    assert obj["idempotent"] is False and obj["opened_at"]
    code, obj2 = _post(url + "/season/S2026Q1/open", {})
    assert code == 200 and obj2["idempotent"] is True
    assert obj2["opened_at"] == obj["opened_at"]        # ⛔ 重写漂移
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "RUNNING"
    assert st["opened_at"] == obj["opened_at"] and st["settled_at"] is None
    con = sqlite3.connect(str(db))
    row = con.execute("SELECT status, opened_at, settled_at FROM seasons"
                      " WHERE season_id='S2026Q1'").fetchone()
    con.close()
    assert row[0] == "RUNNING" and row[1] == obj["opened_at"] and row[2] is None


def test_g078_backcompat_implicit_running(srv):
    """D172 ② 向后兼容：无行 = RUNNING——未 open 直接 trade 成交 200 零破坏
    （G055 同款建仓对拍：100 万 − 1100 − 5.01 = 998894.99——exec 01-06 @11.0）。"""
    url, _ = srv
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "RUNNING"
    assert st["opened_at"] is None and st["settled_at"] is None   # 无行视图
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert D(obj["cash"]) == D("998894.99")


def test_g078_settle_transition_and_gates(srv):
    """settle 尾部 RUNNING → SETTLED（GET /status + DB 行对拍）+ 四闸面
    （trade/advance/settle/open 全 400）+ 读面不闸（GET /account 恒 200）。"""
    url, db = srv
    code, _obj = _post(url + "/season/S2026Q1/trade/buy",
                       {"symbol_id": "3000001", "qty": 100,
                        "trade_date": "2026-01-05"})
    assert code == 200                                    # RUNNING 基线（建仓成交）
    code, obj = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200
    code, st = _get(url + "/season/S2026Q1/status")
    assert code == 200 and st["status"] == "SETTLED" and st["settled_at"]
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 400 and "交易闸门" in obj["error"]
    code, obj = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-08"})
    assert code == 400 and "推进闸门" in obj["error"]
    code, obj = _post(url + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 400 and "结算闸门" in obj["error"]
    code, obj = _post(url + "/season/S2026Q1/open", {})
    assert code == 400 and "重开" in obj["error"]         # 重开 = 二期赛季循环
    assert _get(url + "/season/S2026Q1/account")[0] == 200   # 读面不闸
    con = sqlite3.connect(str(db))
    row = con.execute("SELECT status, settled_at FROM seasons"
                      " WHERE season_id='S2026Q1'").fetchone()
    con.close()
    assert row[0] == "SETTLED" and row[1]


def test_g078_open_and_status_rejects(srv):
    """拒面：open 401（缺/错 secret）、open/status 400（坏 sid）。"""
    url, _ = srv
    assert _post(url + "/season/S2026Q1/open", {}, secret=None)[0] == 401
    assert _post(url + "/season/S2026Q1/open", {}, secret="wrong")[0] == 401
    assert _post(url + "/season/bad/open", {})[0] == 400
    assert _get(url + "/season/bad/status")[0] == 400


def test_g078_archived_gate_honored(srv):
    """ARCHIVED 白盒臂（二期归档预留——本刀无转移端点）：DB 直写构造 ⇒
    闸门/重开拒（四态枚举服务端权威 ⛔ 只认三态）。"""
    url, db = srv
    code, _st = _get(url + "/season/S2026Q1/status")      # 触发 _ensure_schema
    assert code == 200
    con = sqlite3.connect(str(db))
    # D175 随动：seasons 加 archived_at 列（B154 二期）——显式列名（位置式
    # VALUES ⛔ 列数漂移炸点——K019 schema 随动——意图不变：构造 ARCHIVED 行）。
    con.execute("INSERT OR REPLACE INTO seasons"
                " (season_id, status, opened_at, settled_at, archived_at)"
                " VALUES (?,?,?,?,?)",
                ("S2026Q1", "ARCHIVED", None, None, None))
    con.commit()
    con.close()
    code, obj = _post(url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 400 and "ARCHIVED" in obj["error"] and "交易闸门" in obj["error"]
    code, obj = _post(url + "/season/S2026Q1/open", {})
    assert code == 400 and "重开" in obj["error"]
