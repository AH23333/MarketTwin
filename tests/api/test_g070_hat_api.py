# tests/api/test_g070_hat_api.py —— G070 戴帽/摘帽事件 API 面（D160）
# 判据：端到端链路 st_status 正行 → kernel.actions.derive_hat_events →
# upsert_actions（corporate_actions ST_HAT_ON/OFF 行）→ trade/advance
# (last_action_date, as_of] 窗现读现应用——actions_applied 可见（玩家持有期
# 跨转换日 ⇒ 事件流可见——entitlement = 信息面）；账户面零漂移（hat no-op——
# cash/nav/qty 与无事件基线全等）；幂等 ⛔ 双发（游标）；未持有 symbol 事件
# ⛔ 可见（持有面过滤——_apply_due_actions 只读持仓 syms）；同日 DIVIDEND +
# ST_HAT_ON（(ts, type) 排序 DIVIDEND 先）+ 分红金独到账（hat 行 ⛔ 混入金面）。
# 变异候选：apply 误动现金 ⇒ 零漂移臂红；游标缺失 ⇒ 双发红（幂等臂）；
# 持有过滤摘除 ⇒ 未持有臂红（全 symbol 事件轰炸）。
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server
from kernel.actions import derive_hat_events

SECRET = "witness-secret-D160"

TSS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]


def _bar_rows(sym, tss, close="10"):
    import datetime as dt
    c = D(close)
    return [dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                 open=c, high=c, low=c, close=c, volume=10000, amount=None,
                 adj_factor=D("1"), halted=False, limit_up=D("0"),
                 limit_down=D("0"), source_id="witness", as_of=None,
                 ingested_at=dt.datetime.now(dt.timezone.utc),
                 freshness="DELAYED") for ts in tss]


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：600100/600200 各 5 平盘 bar + 各自
    2026-01-07 单日 ST 态（01-06 非 → 01-07 ST 戴帽 / 01-08 非 摘帽）+ 派生
    ST_HAT_ON @01-07 / ST_HAT_OFF @01-08 行（derive_hat_events 真链路派生——
    600200 为未持有面证人）。"""
    import datetime as dt
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for sym in ("600100", "600200"):
        rows.extend(_bar_rows(sym, TSS))
    st.upsert_bars(rows)
    ing = dt.datetime.now(dt.timezone.utc)
    for sym in ("600100", "600200"):
        st.upsert_st_status([
            dict(board="LIVE", symbol_id=sym, ts="2026-01-07", is_st=True,
                 source_id="witness", ingested_at=ing)])
        st.upsert_actions([
            dict(board="LIVE", symbol_id=sym, ts=d, type=typ,
                 per_share_cash=None, split_ratio=None,
                 source_id="derived:st_status", ingested_at=ing)
            for d, typ in derive_hat_events(TSS, {"2026-01-07"})])
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g070.db",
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


def test_g070_hat_events_end_to_end_no_drift_and_idempotent(srv):
    """端到端：建仓（游标起算 ⛔ 追溯）→ advance 01-08 窗 (01-06, 01-08] ⇒
    ST_HAT_ON @01-07 + ST_HAT_OFF @01-08 双事件可见——账户面零漂移（hat
    no-op：cash/nav/qty 与无事件基线全等）——同日再 advance 幂等 ⛔ 双发。"""
    # 建仓：100 股 600100 @10（trade_date 01-05 → exec 01-06——首触游标起算）
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "600100", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    assert obj["actions_applied"] == []                   # 游标 '' ⇒ ⛔ 追溯
    assert D(obj["cash"]) == D("998994.99")               # 100 万 − 1000 − 5.01（佣 5.00 + 过户 0.01）
    # B257/V-02（D263）：advance 禁跳日 ⇒ 逐日走格 01-07 → 01-08（窗随推进
    # 分段：(01-06,01-07] ⇒ 戴帽；(01-07,01-08] ⇒ 摘帽——合并 = 原单跳窗
    # (01-06, 01-08] 双事件同流，语义零漂移）。
    code, adv7 = _post(srv + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-07"})
    assert code == 200
    assert adv7["actions_applied"] == [
        {"type": "ST_HAT_ON", "symbol_id": "600100", "ts": "2026-01-07"}]
    code, adv = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-08"})
    assert code == 200
    assert adv["actions_applied"] == [
        {"type": "ST_HAT_OFF", "symbol_id": "600100", "ts": "2026-01-08"}]
    assert adv7["actions_applied"] + adv["actions_applied"] == [
        {"type": "ST_HAT_ON", "symbol_id": "600100", "ts": "2026-01-07"},
        {"type": "ST_HAT_OFF", "symbol_id": "600100", "ts": "2026-01-08"}]
    # 账户面零漂移：hat no-op——cash 恒 998,994.99（无成交无计提无金面）；
    # nav = cash + 100×10 = 999,994.99；qty 100 不动
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert D(acc["cash"]) == D("998994.99")
    assert D(acc["nav"]) == D("999994.99")
    assert acc["positions"][0]["qty"] == 100
    # 幂等：同日再 advance ⇒ 窗 (01-08, 01-08] = ∅ ⛔ 双发
    code, adv2 = _post(srv + "/season/S2026Q1/trade/advance",
                       {"trade_date": "2026-01-08"})
    assert code == 200
    assert adv2["actions_applied"] == []
    assert D(adv2["cash"]) == D("998994.99")


def test_g070_unheld_symbol_events_invisible(srv):
    """未持有面：只持 600100——600200 同日转换事件 ⛔ actions_applied
    （entitlement = 持有面过滤——_apply_due_actions 只读持仓 syms）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "600100", "qty": 100,
                       "trade_date": "2026-01-05"})
    assert code == 200
    seen = set()
    # B257/V-02（D263）：advance 禁跳日 ⇒ 逐日走格（合并窗 = 原单跳窗 (01-06, 01-09]）。
    for _day in ("2026-01-07", "2026-01-08", "2026-01-09"):
        code, adv = _post(srv + "/season/S2026Q1/trade/advance",
                          {"trade_date": _day})
        assert code == 200
        seen |= {(a["symbol_id"], a["type"]) for a in adv["actions_applied"]}
    assert ("600200", "ST_HAT_ON") not in seen            # 未持有 ⛔ 可见
    assert ("600200", "ST_HAT_OFF") not in seen
    assert ("600100", "ST_HAT_ON") in seen                # 持有 ✓ 可见
    assert ("600100", "ST_HAT_OFF") in seen


def test_g070_same_day_dividend_hat_order(tmp_path):
    """同日 DIVIDEND + ST_HAT_ON：(ts, type) 排序 DIVIDEND 先（D125 口径稳）
    ——分红金独到账（20% 档：01-06 买入 → 01-07 除息 = 1 日 ⇒ gross 50.00 −
    税 10.00 = 净 40.00）；hat 行金面零混入（cash 恰 +40.00）。"""
    import datetime as dt
    from store import Store
    st = Store(tmp_path / "live3.duckdb")
    try:
        st.upsert_bars(_bar_rows("600300", TSS[:4]))
        ing = dt.datetime.now(dt.timezone.utc)
        st.upsert_actions([
            dict(board="LIVE", symbol_id="600300", ts="2026-01-07",
                 type="DIVIDEND", per_share_cash=D("0.500000"),
                 split_ratio=None, source_id="witness", ingested_at=ing),
            dict(board="LIVE", symbol_id="600300", ts="2026-01-07",
                 type="ST_HAT_ON", per_share_cash=None, split_ratio=None,
                 source_id="derived:st_status", ingested_at=ing),
        ])
        srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g070b.db",
                           secret=SECRET, live_store=st)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        url = f"http://127.0.0.1:{srv_.server_address[1]}"
        try:
            code, obj = _post(url + "/season/S2026Q1/trade/buy",
                              {"symbol_id": "600300", "qty": 100,
                               "trade_date": "2026-01-05"})
            assert code == 200
            assert D(obj["cash"]) == D("998994.99")
            code, adv = _post(url + "/season/S2026Q1/trade/advance",
                              {"trade_date": "2026-01-07"})
            assert code == 200
            assert adv["actions_applied"] == [
                {"type": "DIVIDEND", "symbol_id": "600300",
                 "ts": "2026-01-07"},
                {"type": "ST_HAT_ON", "symbol_id": "600300",
                 "ts": "2026-01-07"}]                     # DIVIDEND 先（type 序）
            code, acc = _get(url + "/season/S2026Q1/account")
            assert code == 200
            assert D(acc["cash"]) == D("999034.99")       # +40.00 分红净恰等——hat 零混入
            assert acc["positions"][0]["qty"] == 100      # ⛔ 拆股面误动
        finally:
            srv_.shutdown()
    finally:
        st.close()
