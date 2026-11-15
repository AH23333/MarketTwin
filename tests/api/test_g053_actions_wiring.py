# tests/api/test_g053_actions_wiring.py —— G053 企业行动到账接线（D147）
# 判据：trade/advance 端点 (last_action_date, exec/推进日] 窗口现读现应用——
# 游标 '' ⇒ ⛔ 追溯（历史行动不补发）；as_of ≤ cursor ⇒ ⛔ 回退；幂等（同窗 ⛔ 双发）；
# actions_applied 可见性；存量行（无游标列值/无 lots 键）向后兼容。
# 变异候选：游标缺失 ⇒ 双发红（幂等断言钉住）。
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D65"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store——2 syms × 4 ts + 双行动行：3000001 DIVIDEND
    ex 2026-01-07 每股 0.5 / 3000002 SPLIT ex 2026-01-07 ×2）。
    D152 随动：符号→创业板（20% 幅率——10→11 恰主板涨停不再误触派生封锁）；
    3000002 ex 日价随拆腰斩（22 → 11.5——除权日 close vs 前收 22 无校正 ⇒
    假跌停封锁——D152 参考价校正的 fixture 侧前提）。"""
    import datetime as dt
    from decimal import Decimal as D

    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0, 12.5], "3000002": [20.0, 22.0, 11.5, 12.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]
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
        dict(board="LIVE", symbol_id="3000002", ts="2026-01-07", type="SPLIT",
             per_share_cash=None, split_ratio=D("2.000000"), source_id="witness"),
    ])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g053.db",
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


def test_g053_dividend_wiring_and_idempotence(srv):
    """D147：买入建仓（游标起算 ⛔ 追溯）→ 次日卖出触发窗内 DIVIDEND 到账
    （10% 档：持仓 1 日？非——2026-01-06 买入 → 除息 01-07 = 1 日 ≤30 → 20% 档）
    → 同 exec 日再交易 ⛔ 双发（幂等）。"""
    from decimal import Decimal as D
    # 建仓：100 股 @11.0（exec 2026-01-06）——首触游标起算（actions_applied 空）
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert obj["actions_applied"] == []                 # 游标 '' ⇒ ⛔ 追溯（窗口空）
    assert D(obj["cash"]) == D("998894.99")             # 100 万 − 1100 − 5.01
    # 卖出：exec 2026-01-07 ∈ (cursor 01-06, 01-07] ⇒ DIVIDEND 到账（20% 档：
    # 01-06 买入 → 01-07 除息 = 1 日 → 税 10.00）+ 卖出回款
    code, obj = _post(srv + "/season/S2026Q1/trade/sell",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-06"})
    assert code == 200
    assert obj["actions_applied"] == [{"type": "DIVIDEND",
                                       "symbol_id": "3000001",
                                       "ts": "2026-01-07"}]
    # 998894.99 + 分红净额 40.00（100×0.5×(1−20%)）+ 卖出 1200 − 5.61
    assert D(obj["cash"]) == D("1000129.38")
    # 幂等：同 exec 日（as_of == cursor）再交易 ⇒ 窗口空 ⛔ 双发
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000002", "qty": 100,
                       "trade_date": "2026-01-06"})
    assert code == 200
    assert obj["actions_applied"] == []                 # (01-07, 01-07] = ∅
    assert D(obj["cash"]) == D("998974.37")             # 1000129.38 − 1150 − 5.01（exec 01-07 @11.5——SPLIT 除权价）


def test_g053_split_via_advance(srv):
    """D147：advance 推进日窗内 SPLIT 到账（qty ×2、cost ÷2、台账随拆）。"""
    from decimal import Decimal as D
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000002", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert D(obj["positions"][0]["cost_basis"]) == D("22.05")   # (2200+5.02)/100
    code, obj = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07"})
    assert code == 200
    assert obj["actions_applied"] == [{"type": "SPLIT",
                                       "symbol_id": "3000002",
                                       "ts": "2026-01-07"}]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert acc["positions"][0]["qty"] == 200            # 100 × 2
    assert D(acc["positions"][0]["cost_basis"]) == D("11.03")   # 22.05/2 HALF_UP


def test_g053_legacy_row_no_retroactive(tmp_path):
    """存量行兼容：无游标列值（ALTER DEFAULT ''）+ 无 lots 键（旧 positions JSON）
    ⇒ 首触窗口空 ⛔ 追溯（历史行动不补发）——旧账户语义钉住。"""
    from decimal import Decimal as D
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g053b.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    url = f"http://127.0.0.1:{srv_.server_address[1]}"
    try:
        # GET /account 先建 schema（_ensure_schema——⚠ 无行 = 默认初始态 ⛔ 落库）
        _get(url + "/season/S2026Q1/account")
        # 预插存量行（旧 schema 形态：无 last_action_date/无 lots 键；
        # D173 随动：player_id='mvp-player' 复合 PK 新形——缺省玩家行同语义）
        con = sqlite3.connect(str(tmp_path / "g053b.db"))
        con.execute(
            "INSERT OR REPLACE INTO account_states (season_id, player_id,"
            " account_id, cash, positions, loan_principal, loan_interest_accrued,"
            " updated_at)"
            " VALUES ('S2026Q1', 'mvp-player', 'acct-S2026Q1', '500000', ?,"
            " '0', '0', 'x')",
            (json.dumps([{"symbol_id": "3000001", "qty": 100, "avail_qty": 100,
                          "bought_today": 0, "cost_basis": "10.00"}]),))
        con.commit()
        con.close()
        code, obj = _post(url + "/season/S2026Q1/trade/sell",
                          {"symbol_id": "3000001", "qty": 100,
                           "trade_date": "2026-01-06"})
        assert code == 200
        # 游标 '' ⇒ 窗口空：2026-01-07 DIVIDEND 不补发（⛔ 追溯——entitlement 不可考）
        assert obj["actions_applied"] == []
        assert D(obj["cash"]) == D("501194.39")        # 500000 + 1200 − 5.61（零分红）
    finally:
        srv_.shutdown()
