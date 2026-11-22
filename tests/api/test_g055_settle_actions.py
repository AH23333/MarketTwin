# tests/api/test_g055_settle_actions.py —— G055 settle 尾部行动应用（D150/D146 ④）
# 判据：建仓后不再交易直接 settle ⇒ (cursor, 盲盘窗末] 窗内 DIVIDEND 到账
# （现金可见 + 持久化（GET /account 独立读端点对照）+ actions_applied 响应键）；
# 窗外行动 ⛔ 补发（盲盘窗末边界）；二连 settle = 结算闸门 400（D172 状态机随动改判
# ——原 200 幂等 noop 语义废止——双发防线升级为闸门拒）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 flat 3 ts + DIVIDEND ex 2026-01-07
    每股 0.5（窗内行动——settle 到账目标）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0]}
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
    st.upsert_actions([
        dict(board="LIVE", symbol_id="3000001", ts="2026-01-07", type="DIVIDEND",
             per_share_cash=D("0.500000"), split_ratio=None, source_id="witness"),
    ])
    return st


def _write_probes(root: Path):
    """BLIND 快照（盲盘窗末 = 2026-01-07——settle 行动窗口端）+ 干净 audit。"""
    good = root / "b122-settle-actions"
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
    """独立复算 settle claim（等权组合两日收益——settle 校验通过口径）。"""
    import numpy as np
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g055.db",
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


def test_g055_settle_tail_dividend_lands(srv):
    """D150：建仓（游标起算 01-06）→ 不再交易 → settle ⇒ (01-06, 盲盘窗末 01-07]
    DIVIDEND 到账：20% 档（01-06 买入 → 01-07 除息 = 1 日 ≤30）净额 40.00——
    响应 actions_applied + 持久化（GET /account 对照）+ 二连 settle ⛔ 双发。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert D(obj["cash"]) == D("998894.99")            # 100 万 − 1100 − 5.01（exec 01-06 @11.0）
    code, obj = _post(srv + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200
    assert obj["actions_applied"] == [{"type": "DIVIDEND",
                                       "symbol_id": "3000001",
                                       "ts": "2026-01-07"}]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert D(acc["cash"]) == D("998934.99")            # 998894.99 + 100×0.5×(1−20%) = +40.00
    # D172 状态机随动：一结算落 SETTLED ⇒ 二连 settle = 结算闸门 400（原 200 幂等
    # noop 语义废止——双发防线升级为闸门拒；settle() 内核幂等语义仍留）。
    code, obj = _post(srv + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 400 and "结算闸门" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert D(acc["cash"]) == D("998934.99")            # 双发防线


def test_g055_settle_no_account_noop(srv):
    """D150：无账户行（从未交易）⇒ settle 行动面 no-op（游标 '' 首触窗空 ⛔ 追溯
    ——D147 语义在 settle 路径继承）。"""
    code, obj = _post(srv + "/season/S2026Q1/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200 and obj["actions_applied"] == []
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")   # 默认初始态 ⛔ 落账漂移
