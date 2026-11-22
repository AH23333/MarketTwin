# tests/api/test_g159_v02_no_day_skip.py —— G159 V-02 跳日闸（B257/D263·产品拍板修法②）
# 判据：处理日游标（last_action_date——trade/advance 每请求单调前进）已起 ⇒
# trade exec bar 须 ≤ 游标后全市场首个有 bar 交易日（相邻）；advance 推进日须在
# [游标, 该日] 窗内（跳过已知交易日 + 重入已处理日双拒）。「通关式单程最优收割」
# 链（首笔全史任选 → 每笔跳下一已知极值——V-02）双面封死：trade 面（exec 跳日
# 400）+ advance 面（GTC 挂单择日触发 = 剩余跳板 + 无单追赶跳传锚）。
# 维持面：首笔前游标 '' = 无锚自由；exec == 游标/游戏日（同日续单——B230 语义）；
# B230 倒拨 400 / B234 同日 no-op 在前零漂移；停牌标的走格后复牌日买入合法
# （全市场相邻口径——复牌日 == 走格后的下一交易日）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

import api.server as srv_mod
from api.server import make_server
from store import Store

SECRET = "witness-secret-D263"
SRC = Path(srv_mod.__file__).read_text(encoding="utf-8")


def _live_store(tmp_path):
    """LIVE 盘（tmp Store）：3000001 五日 flat 10→14（每日 o=h=l=c）；
    3000002 停牌面——仅 01-05/01-06/01-09 三根（01-07/01-08 停牌、01-09 复牌）。"""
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
    for day, c in [("2026-01-05", 20.0), ("2026-01-06", 23.0),
                   ("2026-01-09", 25.0)]:
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000002",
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g159.db",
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


def _buy(url, trade_date, qty=100, **extra):
    body = {"symbol_id": "3000001", "qty": qty, "trade_date": trade_date}
    body.update(extra)
    return _post(url + "/season/S2026Q1/trade/buy", body)


def _adv(url, trade_date):
    return _post(url + "/season/S2026Q1/trade/advance", {"trade_date": trade_date})


def test_g159_trade_exec_beyond_next_day_400(srv):
    """①trade 跳日拒：首买（exec 01-06 ⇒ 游标/游戏日 01-06）后 exec 01-08
    （> 下一交易日 01-07）⇒ 400 跳日 + 账户现金零漂移 + 源码闸锚在场。"""
    code, o1 = _buy(srv, "2026-01-05")
    assert code == 200
    assert D(o1["cash"]) == D("998894.99")            # exec 01-06 @11.0（G055/G132 同款锚）
    code, obj = _buy(srv, "2026-01-07")               # exec = 01-08（跳过 01-07）
    assert code == 400 and "跳日" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("998894.99")   # 拒单零漂移
    assert any("跳日" in ln and not ln.strip().startswith("#")
               for ln in SRC.splitlines())            # 源码闸锚（G158 js 臂同族）


def test_g159_trade_adjacent_next_day_ok(srv):
    """②相邻 trade 放：exec == 下一交易日（01-07）⇒ 200 真成交——逐日走格
    是合法推进路径（正常玩法零影响）。"""
    code, _ = _buy(srv, "2026-01-05")                 # 游标 01-06
    assert code == 200
    code, o2 = _buy(srv, "2026-01-06")                # exec 01-07 == 下一交易日
    assert code == 200 and len(o2["fills"]) == 1
    assert D(o2["cash"]) < D("998894.99")             # 真成交（exec 01-07 @12.0）


def test_g159_trade_same_processed_day_continuation_ok(srv):
    """③同日续单维持：同信号日二单（exec 同 01-06 == 游标/游戏日）⇒ 200——
    B230 同 bar 续单既有语义零漂移（闸判跳日 ⛔ 判续单）。"""
    code, o1 = _buy(srv, "2026-01-05")
    assert code == 200
    code, o2 = _buy(srv, "2026-01-05")
    assert code == 200 and len(o2["fills"]) == 1      # 加仓同价续作 ⫌ 拒
    assert D(o2["cash"]) < D(o1["cash"])              # 真成交（非空过）


def test_g159_advance_skip_day_400_then_walk_ok(srv):
    """④advance 跳日拒 + 走格放：首买（游标 01-06）后推进 01-08（跳过有
    bar 的 01-07）⇒ 400 跳日；逐日走格 01-07 → 01-08 ⇒ 200/200。"""
    code, _ = _buy(srv, "2026-01-05")
    assert code == 200
    code, obj = _adv(srv, "2026-01-08")
    assert code == 400 and "跳日" in obj["error"]
    code, o1 = _adv(srv, "2026-01-07")                # == 下一交易日
    assert code == 200
    code, o2 = _adv(srv, "2026-01-08")                # 走格后 == 新下一交易日
    assert code == 200


def test_g159_gtc_chosen_day_fill_route_closed(srv):
    """⑤V-02 端到端收割链断——GTC 择日触发路线封死：首买锚定（游标 01-06）
    → GTC 限价挂单（exec 尝试 01-07 == 下一交易日、限价远离不成交挂起）→
    直接推进到已知极值日 01-09（跳过 01-07/01-08）⇒ 400（旧形 = 挂单在
    01-09 bar 触发成交 = 择日收割）。"""
    code, _ = _buy(srv, "2026-01-05")
    assert code == 200
    code, g = _buy(srv, "2026-01-06", qty=100,
                   type="LIMIT", limit_price="5.0", tif="GTC")
    assert code == 200 and g["fills"] == [] and len(g["pending"]) == 1
    code, obj = _adv(srv, "2026-01-09")               # 择日触发尝试（跳两日）
    assert code == 400 and "跳日" in obj["error"]
    code, a1 = _adv(srv, "2026-01-07")                # 逐日走格（限价未中挂单保留）
    assert code == 200
    code, a2 = _adv(srv, "2026-01-08")
    assert code == 200
    code, a3 = _adv(srv, "2026-01-09")
    assert code == 200 and len(a3["pending"]) == 1    # 走格到 01-09 挂单如实保留


def test_g159_halted_symbol_buy_requires_walk(srv):
    """⑥全市场相邻口径——停牌标的复牌日买入须先走格：3000002 停牌 01-07/
    01-08、01-09 复牌。游标 01-06 时 exec 01-09（> 下一交易日 01-07——
    跨标的跳传锚）⇒ 400 跳日；走格到 01-08 后 exec 01-09 == 下一交易日
    ⇒ 200 复牌日买入合法。"""
    code, _ = _buy(srv, "2026-01-05")
    assert code == 200
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000002", "qty": 100,
                       "trade_date": "2026-01-06"})   # exec = 01-09（复牌日）
    assert code == 400 and "跳日" in obj["error"]
    assert _adv(srv, "2026-01-07")[0] == 200          # 走格（无单——游标前进）
    assert _adv(srv, "2026-01-08")[0] == 200
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000002", "qty": 100,
                      "trade_date": "2026-01-06"})    # exec 01-09 == 走格后下一交易日
    assert code == 200 and len(o2["fills"]) == 1      # 复牌日买入合法


def test_g159_advance_into_processed_day_400(srv):
    """⑦已处理日重入拒：无单推进不推游戏日（clock 冻结 01-06）但游标前进
    （01-07 → 01-08）⇒ 推进 01-07（> 游戏日、< 游标 = 已处理日）⇒ 400——
    V-01 同族残留面（游标前重撮合）封死；== 游戏日（B234 no-op）不受扰。"""
    code, _ = _buy(srv, "2026-01-05")
    assert code == 200
    assert _adv(srv, "2026-01-07")[0] == 200          # 游标 01-07（clock 仍 01-06）
    assert _adv(srv, "2026-01-08")[0] == 200          # 游标 01-08
    code, obj = _adv(srv, "2026-01-07")               # 已处理日重入
    assert code == 400 and "已处理日" in obj["error"]
    code, o2 = _adv(srv, "2026-01-06")                # == 游戏日：B234 no-op 维持
    assert code == 200 and o2["fills"] == []
