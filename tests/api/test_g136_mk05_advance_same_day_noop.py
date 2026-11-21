# tests/api/test_g136_mk05_advance_same_day_noop.py —— G136 MK-05 advance 同日重入 no-op（B234/D240）
# 判据（zcode-found 卷 09 V-01）：同日 advance 重入对 pending GTC 同 bar 重撮合——
# 「同日幂等」原只是状态码幂等（G132 同日臂只断 200，未断效果零漂移——把非幂等
# 行为钉成「幂等」证人）。机理：matching 单 bar 无 per-(symbol, ts) 累计——
# participation cap（0.10 × volume = 1000/次）每次 step 重算 ⇒ GTC 剩余量逐次
# 再吃配额；seal_quota 同族（涨停封板 GTC 卖单 N 次同日推进逐次吃满封单配额——
# 封板稀缺性击穿）。修法：advance 同日（推进日 == 账户游戏日）⇒ no-op——0 成交
# 直返当前视图；效果幂等（非状态码幂等）。
# 契约面：no-op 响应键与正常 advance 逐键同构（fills/rejects/actions_applied/
# liquidations/bots/events/pending/cash/nav/shorts/positions）——events 揭晓
# （纯函数）保留；新日推进照常（⛔ 误杀）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D240"
P = cn_a_profile()


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14（每日 o=h=l=c）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, day in enumerate(["2026-01-05", "2026-01-06", "2026-01-07",
                             "2026-01-08", "2026-01-09"]):
        c = 10.0 + i
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts=day, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g136.db",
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


# ---------------- 六臂（同日 no-op 效果幂等全服务面） ----------------
def test_g136_same_day_reentry_zero_drift(srv):
    """① 同日重入效果零漂移（V-01 核心）：GTC LIMIT 买 5000 @exec 01-06——
    参与率 cap 1000（0.10×volume 10000）⇒ 首动作成交 1000 + 剩余 4000 续挂；
    同日再 advance ⇒ no-op：fills 空 + 现金/挂单零漂移（拆 no-op 变异：本臂红
    ——剩余 4000 再吃 1000 配额 = 同日推进逐次吃配额——封板稀缺性击穿同族）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 5000,
                      "trade_date": "2026-01-05", "type": "LIMIT",
                      "tif": "GTC", "limit_price": 20})
    assert code == 200
    assert len(o1["fills"]) == 1 and o1["fills"][0]["qty"] == 1000   # cap 1000
    assert len(o1["pending"]) == 1 and o1["pending"][0]["qty"] == 4000
    cash_after_trade = D(o1["cash"])
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})     # 同日（游戏日 == 01-06）
    assert code == 200
    assert o2["fills"] == [] and o2["rejects"] == []    # no-op：0 成交
    assert D(o2["cash"]) == cash_after_trade            # 现金零漂移
    assert len(o2["pending"]) == 1 and o2["pending"][0]["qty"] == 4000
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == cash_after_trade   # 账面同源零漂移


def test_g136_same_day_noop_response_contract(srv):
    """② no-op 响应契约：逐键与正常 advance 同构（fills/rejects/actions_applied/
    liquidations/bots/events/pending/cash/nav/shorts/positions 全在位）——
    前端消费面零漂移。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})     # 同日
    assert code == 200
    for k in ("season_id", "action", "trade_date", "fills", "rejects",
              "actions_applied", "liquidations", "bots", "events",
              "pending", "cash", "nav", "shorts", "positions"):
        assert k in o2, f"no-op 响应缺键 {k}"
    assert o2["action"] == "advance" and o2["trade_date"] == "2026-01-06"
    assert o2["bots"] == [] and o2["liquidations"] == []   # 同日无回合/强平面


def test_g136_next_day_advance_still_matches(srv):
    """③ 新日推进照常（⛔ 误杀臂）：同日 no-op 后推进 01-07——续挂 4000 GTC
    在 01-07 bar（@12）正常触发再吃 cap 1000 ⇒ 成交照常（no-op 只封同日重入，
    ⛔ 封前向推进）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 5000,
                      "trade_date": "2026-01-05", "type": "LIMIT",
                      "tif": "GTC", "limit_price": 20})
    assert code == 200 and len(o1["fills"]) == 1
    code, _ = _post(srv + "/season/S2026Q1/trade/advance",
                    {"trade_date": "2026-01-06"})      # 同日 no-op
    assert code == 200
    code, o3 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-07"})      # 新日
    assert code == 200
    assert len(o3["fills"]) == 1 and o3["fills"][0]["qty"] == 1000   # 照常成交
    assert len(o3["pending"]) == 1 and o3["pending"][0]["qty"] == 3000


def test_g136_fresh_first_advance_unaffected(srv):
    """④ fresh 账户首推进不受影响：无 last_trade_date（未交易未推进）⇒ no-op
    分支不触发（条件须 last_trade_date 在场）——首推进正常走撮合路径并把时钟
    落到推进日；随后同日再推进才 no-op。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})      # 首推进（时钟 None）
    assert code == 200 and o1["fills"] == []
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})      # 同日再推进
    assert code == 200 and o2["fills"] == []
    code, o3 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})      # 三连（恒 no-op）
    assert code == 200
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")   # 恒零漂移


def test_g136_kernel_same_bar_double_step_cap_reset(srv):
    """⑤ 内核白盒（V-01 机理钉）：同 bar 二次 step ⇒ participation cap 按调用
    重算（无 per-(symbol, ts) 累计）——剩余 GTC 再吃 1000 配额。机理证人
    （服务层 no-op 的存在理由——拆 no-op 变异时本臂恒绿：内核语义如实，
    修在服务层推进语义）。"""
    from kernel import AccountState, Bar, OrderIntent, OrderType, Side, Tif, step
    bar = Bar(symbol_id="3000001", ts="2026-01-06", open=D("11"), high=D("11"),
              low=D("11"), close=D("11"), volume=10000, halted=False,
              limit_up=False, limit_down=False, adj_factor=D("1"))
    o = OrderIntent(order_id="GTC-1", symbol_id="3000001", side=Side.BUY,
                    type=OrderType.LIMIT, qty=5000, tif=Tif.GTC,
                    limit_price=D("20"), stop_price=None)
    st0 = AccountState(account_id="A", season_id="S1", cash=D("1000000"))
    r1 = step(st0, bar, (o,), P)
    assert r1.fills[0].qty == 1000                   # cap 1000（0.10×10000）
    r2 = step(r1.new_state, bar, (), P)              # 同 bar 二次 step
    assert r2.fills[0].qty == 1000                   # cap 重算（再吃 1000）


def test_g136_source_noop_branch_wired():
    """⑥ 源码棘轮：no-op 分支在位（同日判 `==` + no-op 注释锚）——拆分支
    变异的 grep 证人（B234/D240 接线锚 ⛔ 动）。"""
    src = Path(__file__).resolve().parents[2].joinpath(
        "packages", "api", "server.py").read_text(encoding="utf-8")
    assert "B234/MK-05（D240/V-01）：同日重入 no-op" in src
    assert "adv_day.isoformat() == st.last_trade_date" in src
