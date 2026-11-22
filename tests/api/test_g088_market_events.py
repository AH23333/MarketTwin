# tests/api/test_g088_market_events.py —— G088 游戏内市场事件端到端（B173/D184 序四）
# 判据：纯函数排程（roll_event (sid, day) 同参恒同果——I2 ⛔ 全局随机态；幅度
#   bp 600-1500 → factor ∈ [0.85, 0.94] ∪ [1.06, 1.15]——纯整数基点 ⛔ float 污染）；
#   opt-in 闸（open events_enabled 缺省 False——缺省季成交原价 + 揭晓恒空零漂移；
#   非布尔 400；幂等再开 ⛔ 旗标重写漂移）；black_swan 全场跳空（事件日成交价 =
#   open × factor——Decimal 精确对拍独立镜像；事件前 bar 原样；全场 symbol 波及；
#   次日 bar 同因子轨道维持）；sector_rally 子集（题材成员跳空 ×factor ∧ 未波及
#   symbol 原价）；两日事件累计乘积（次日成交价 = open × f₁×f₂——纯函数连乘
#   证人 ⛔ 单事件假象）；advance 揭晓面（events 键 additive——名称/描述 =
#   api.events.EVENTS 注册表单源 ⛔ 第二套文案；factor/symbols 纯函数对拍；
#   无事件日恒空列表）；open/reopen 旗标继承（reopen 缺省承接老季旗——游戏体验
#   随季延续；显式布尔覆盖；非布尔 400；DB 列白读 (1,1,0) 三季对拍）。
# fixture：动态年搜索（2027-2999 Q1——锚 = 年首 1/1；bars = 该年 1/5-1/7 三日：
#   3000001 [10/11/12] + 3000002 [20/21.5/25]——volume 500000 参与率 cap 5 万 ≥
#   重仓 + 封板配额 100 股仍全额 g079 同形）；模式年 = roll_event 现算搜索
#   （bs：全窗仅 1/6 一场黑天鹅；sr：仅 1/6 一场题材潮 ⊇ 3000001 ∌ 3000002；
#   2ev：3000001 两跳——1/5 前首跳 + 1/6 恰二跳 + 1/7 无跳）——测试自含纯函数
#   证人（常量改档自适应重搜）。
# 变异候选：EVENT_P 改 0 ⇒ 模式年搜索臂红；factor float 化 ⇒ Decimal 对拍臂红；
#   opt-in 闸丢（恒启用）⇒ 缺省季原价臂红；覆写丢（恒透传）⇒ 跳空臂红；volume
#   同缩放 ⇒ 量能不变臂红；揭晓面新掷（⛔ 复用 roll）⇒ 揭晓对拍臂红；reopen 承接
#   改恒 False ⇒ 旗标继承臂红；open 非布尔丢校验 ⇒ 400 臂红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.events import EVENTS, EventStore, roll_event
from api.server import make_server

SECRET = "witness-secret-D184"
UNIVERSE = ["3000001", "3000002"]


def _px(x):
    """成交价镜像舍入（kernel money() ROUND_HALF_UP → 0.01——D20 同口径
    ⛔ 第二套舍入）。"""
    return x.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def _live_store(tmp_path, year: int):
    """LIVE 盘只读数据源（tmp Store）：G087 同款双 symbol 三日 bar——年动态
    （模式年搜索配套）；volume 500000（参与率 cap 5 万 + 封板配额 g079 同形）。"""
    from store import Store
    st = Store(tmp_path / f"live-{year}.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 21.5, 25.0]}
    tss = [f"{year}-01-05", f"{year}-01-06", f"{year}-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=500000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _write_probes(root: Path, sid: str):
    """BLIND 快照（settle 服务端重算面——G087 同款）+ 干净 audit（leak_clean）。"""
    good = root / f"g088-{sid}"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": sid,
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
    """独立复算 settle claim（等权组合两日收益——G078/G079/G087 同款）。"""
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


@pytest.fixture()
def mk_srv(tmp_path):
    """年参数化服务工厂（每测试一台——模式年各异；teardown 统一 shutdown）。"""
    made = []

    def mk(year: int):
        st = _live_store(tmp_path, year)
        db = tmp_path / f"g088-{year}.db"
        srv_ = make_server(probes_root=tmp_path, db_path=db,
                           secret=SECRET, live_store=st)
        made.append(srv_)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}", db

    yield mk
    for s in made:
        s.shutdown()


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


def _scan_year(y: int):
    """模式年搜索镜像（锚 = 年首 1/1——Q1 季；7 日掷点 + 3000001 累计因子
    F5/F6/F7——独立连乘重算 ⛔ EventStore._factor 复用——真证人）。"""
    sid = f"S{y}Q1"
    days = [dt.date(y, 1, i).isoformat() for i in range(1, 8)]
    evs = [roll_event(sid, d, UNIVERSE) for d in days]
    fs = []
    f = D(1)
    for i, e in enumerate(evs, start=1):
        if e is not None and (e["symbols"] is None or "3000001" in e["symbols"]):
            f *= e["factor"]
        if i in (5, 6, 7):
            fs.append(f)
    return sid, evs, fs


def _find_bs():
    """黑天鹅模式年：全窗仅 1/6 一场黑天鹅（1/5 前 + 1/7 无——单事件净跳空）。"""
    for y in range(2027, 3000):
        sid, evs, _fs = _scan_year(y)
        if (sum(e is not None for e in evs) == 1 and evs[5] is not None
                and evs[5]["event_id"] == "black_swan"):
            return y, evs[5]
    raise AssertionError("black_swan 模式年 ⛔ 未找到（2027-2999 搜索窗）")


def _find_sr():
    """题材潮模式年：全窗仅 1/6 一场题材潮——3000001 ∈ symbols ∧ 3000002 ∉
    （子集波及 + 未波及原价双臂）。"""
    for y in range(2027, 3000):
        sid, evs, _fs = _scan_year(y)
        e = evs[5]
        if (sum(x is not None for x in evs) == 1 and e is not None
                and e["event_id"] == "sector_rally"
                and "3000001" in e["symbols"]
                and "3000002" not in e["symbols"]):
            return y, e
    raise AssertionError("sector_rally 模式年 ⛔ 未找到（2027-2999 搜索窗）")


def _find_2ev():
    """两跳模式年：3000001 累计因子 1/5 前首跳（F5≠1）+ 1/6 恰二跳（F6≠F5）+
    1/7 无跳（F7==F6）——真累计乘积证人（⛔ 单事件假象）。"""
    for y in range(2027, 3000):
        sid, evs, (f5, f6, f7) = _scan_year(y)
        if f5 != 1 and f6 != f5 and f7 == f6:
            return y, evs[5], f5, f6
    raise AssertionError("两跳模式年 ⛔ 未找到（2027-2999 搜索窗）")


def test_g088_roll_determinism_and_passthrough(tmp_path):
    """纯函数确定性（同参恒同果——I2）+ 幅度界（bp 600-1500 → factor ∈
    [0.85, 0.94]）+ EventStore 覆写/透传单源对拍（OHLC 缩放 ×factor、volume/
    halted ⛔ 改写、list_symbols/read_actions 透传）。"""
    y, ev = _find_bs()
    sid = f"S{y}Q1"
    day6 = f"{y}-01-06"
    assert roll_event(sid, day6, UNIVERSE) == roll_event(sid, day6, UNIVERSE) == ev
    assert ev["event_id"] == "black_swan" and ev["symbols"] is None
    assert D("0.85") <= ev["factor"] <= D("0.94")       # 幅度界（bp 整数区间）
    st = _live_store(tmp_path, y)
    es = EventStore(st, sid, UNIVERSE)
    raw = st.read_bars("LIVE", "3000001", day6, day6)[0]
    got = es.read_bars("LIVE", "3000001", day6, day6)[0]
    assert D(str(got["open"])) == D(str(raw["open"])) * ev["factor"]
    assert D(str(got["close"])) == D(str(raw["close"])) * ev["factor"]
    assert got["volume"] == raw["volume"]               # 量能 ⛔ 事件改写
    assert got["halted"] == raw["halted"]               # 停牌 ⛔ 事件改写
    assert es.list_symbols("LIVE") == st.list_symbols("LIVE")   # 透传
    assert es.read_actions("LIVE", "3000001", "1900-01-01",
                           "2999-12-31") == st.read_actions(
                               "LIVE", "3000001", "1900-01-01", "2999-12-31")


def test_g088_optout_zero_drift_and_open_validation(mk_srv):
    """opt-in 闸：open 缺省 False（响应回显）——同数据启用季跳空（黑天鹅模式年
    证人对照）缺省季成交原价 + 揭晓恒空（零漂移）；非布尔 400；幂等再开 ⛔ 旗标
    重写漂移。"""
    y, ev = _find_bs()
    url, db = mk_srv(y)
    sid = f"S{y}Q1"
    code, o = _post(url + f"/season/{sid}/open", {})
    assert code == 200 and o["events_enabled"] is False
    assert o["idempotent"] is False
    code, _e = _post(url + f"/season/{sid}/open", {"events_enabled": "yes"})
    assert code == 400                                   # 非布尔 400
    code, o2 = _post(url + f"/season/{sid}/open", {"events_enabled": True})
    assert code == 200 and o2["idempotent"] is True
    assert o2["events_enabled"] is False                 # 幂等 ⛔ 旗标重写
    code, obj = _post(url + f"/season/{sid}/trade/buy",  # 缺省季：exec 次日 bar
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": f"{y}-01-05"})
    assert code == 200 and obj["fills"]
    assert D(obj["fills"][0]["price"]) == D("11")        # 原价（⛔ 11×factor 跳空）
    code, adv = _post(url + f"/season/{sid}/trade/advance",
                      {"trade_date": f"{y}-01-06"})
    assert code == 200 and adv["events"] == []           # 揭晓恒空（禁用季）


def test_g088_black_swan_gap_and_carry(mk_srv):
    """black_swan 全场跳空：事件前 bar 原样（exec 1/5 = 10）；事件日成交 =
    open × factor（Decimal 精确独立镜像对拍）+ 全场 symbol 波及（3000002 同日
    同比例）；advance 揭晓面（无事件日空 + 事件日注册表单源名称/描述/factor/
    symbols None）；次日 bar 同因子轨道维持（exec 1/7 = 12 × factor——累计
    单事件全程）。"""
    y, ev = _find_bs()
    f = ev["factor"]
    url, db = mk_srv(y)
    sid = f"S{y}Q1"
    code, o = _post(url + f"/season/{sid}/open", {"events_enabled": True})
    assert code == 200 and o["events_enabled"] is True
    code, pre = _post(url + f"/season/{sid}/trade/buy",  # 事件前 bar 原样
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": f"{y}-01-04"})
    assert code == 200 and pre["fills"]
    assert D(pre["fills"][0]["price"]) == _px(D("10"))   # exec 1/5——事件未至
    code, gap = _post(url + f"/season/{sid}/trade/buy",  # 跳空日成交（exec 1/6）
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": f"{y}-01-05"})
    assert code == 200 and gap["fills"]
    assert D(gap["fills"][0]["price"]) == _px(D("11") * f)   # open × factor 精确
    code, gap2 = _post(url + f"/season/{sid}/trade/buy",  # 全场波及（3000002）
                       {"symbol_id": "3000002", "qty": 100,
                        "trade_date": f"{y}-01-05"})
    assert code == 200 and gap2["fills"]
    assert D(gap2["fills"][0]["price"]) == _px(D("21.5") * f)
    # B230/MK-02（D236）：推进须沿账户游戏时钟单调（历史重放闸）——exec 已至
    # 1/6（ltd=1/6）⇒ 事件日推进（1/6 == 游戏日）在前，无事件日改 1/7（> 游戏日）。
    code, adv6 = _post(url + f"/season/{sid}/trade/advance",
                       {"trade_date": f"{y}-01-06"})
    assert code == 200
    assert adv6["events"] == [{                          # 揭晓 = 纯函数对拍
        "event_id": "black_swan",
        "name": EVENTS["black_swan"][0],
        "description": EVENTS["black_swan"][1],
        "factor": str(f), "symbols": None}]
    code, adv7 = _post(url + f"/season/{sid}/trade/advance",
                       {"trade_date": f"{y}-01-07"})
    assert code == 200 and adv7["events"] == []          # 无事件日恒空（1/7——模式年搜索保证无跳）
    code, carry = _post(url + f"/season/{sid}/trade/buy",  # 轨道维持（exec 1/7）
                        {"symbol_id": "3000001", "qty": 100,
                         "trade_date": f"{y}-01-06"})
    assert code == 200 and carry["fills"]
    assert D(carry["fills"][0]["price"]) == _px(D("12") * f)   # 同因子持续（⛔ 漂回原价）


def test_g088_sector_rally_subset(mk_srv):
    """sector_rally 子集：题材成员跳空（3000001 × factor ∈ [1.06, 1.15]——
    封板配额 g079 同形 100 股全额）∧ 未波及 symbol 原价（3000002 = 21.5 原价
    ⛔ 全场误波及）；揭晓面 symbols 子集列表对拍。"""
    y, ev = _find_sr()
    f = ev["factor"]
    url, db = mk_srv(y)
    sid = f"S{y}Q1"
    assert D("1.06") <= f <= D("1.15")                   # 题材潮幅度界
    code, o = _post(url + f"/season/{sid}/open", {"events_enabled": True})
    assert code == 200 and o["events_enabled"] is True
    code, hit = _post(url + f"/season/{sid}/trade/buy",  # 题材成员跳空（exec 1/6）
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": f"{y}-01-05"})
    assert code == 200 and hit["fills"]
    assert D(hit["fills"][0]["price"]) == _px(D("11") * f)
    code, miss = _post(url + f"/season/{sid}/trade/buy",  # 未波及原价
                       {"symbol_id": "3000002", "qty": 100,
                        "trade_date": f"{y}-01-05"})
    assert code == 200 and miss["fills"]
    assert D(miss["fills"][0]["price"]) == _px(D("21.5"))     # 子集外 ⛔ 波及
    code, adv6 = _post(url + f"/season/{sid}/trade/advance",
                       {"trade_date": f"{y}-01-06"})
    assert code == 200
    assert adv6["events"] == [{
        "event_id": "sector_rally",
        "name": EVENTS["sector_rally"][0],
        "description": EVENTS["sector_rally"][1],
        "factor": str(f), "symbols": ev["symbols"]}]     # 子集列表对拍


def test_g088_two_event_cumulative_product(mk_srv):
    """两日事件累计乘积：1/5 前首跳 + 1/6 恰二跳——exec 1/5 = 10 × F5、
    exec 1/6 = 11 × F6（F6 = f₁×f₂ 连乘——真累计证人 ⛔ 单事件假象）；1/7
    无跳（F7 == F6 搜索条件——第三日不漂）。"""
    y, e6, f5, f6 = _find_2ev()
    url, db = mk_srv(y)
    sid = f"S{y}Q1"
    code, o = _post(url + f"/season/{sid}/open", {"events_enabled": True})
    assert code == 200 and o["events_enabled"] is True
    code, first = _post(url + f"/season/{sid}/trade/buy",  # 首跳后 bar（exec 1/5）
                        {"symbol_id": "3000001", "qty": 100,
                         "trade_date": f"{y}-01-04"})
    assert code == 200 and first["fills"]
    assert D(first["fills"][0]["price"]) == _px(D("10") * f5)
    code, second = _post(url + f"/season/{sid}/trade/buy",  # 二跳连乘（exec 1/6）
                         {"symbol_id": "3000001", "qty": 100,
                          "trade_date": f"{y}-01-05"})
    assert code == 200 and second["fills"]
    assert D(second["fills"][0]["price"]) == _px(D("11") * f6)
    assert f6 != f5                                      # 两事件因子确实相异
    code, adv6 = _post(url + f"/season/{sid}/trade/advance",
                       {"trade_date": f"{y}-01-06"})
    assert code == 200 and adv6["events"]                # 1/6 二跳揭晓非空
    assert adv6["events"][0]["event_id"] == e6["event_id"]
    assert D(adv6["events"][0]["factor"]) == e6["factor"]


def test_g088_open_reopen_flag_inherit(tmp_path, mk_srv):
    """旗标落列 + 继承：open True 落列（响应回显）；reopen 非布尔 400（校验
    先于老季闸门——RUNNING 期可验）；settle → reopen 缺省承接老季旗（True →
    True）；再结算 → reopen 显式 False 覆盖；DB 三季列白读 (1, 1, 0) 对拍。"""
    url, db = mk_srv(2026)
    _write_probes(tmp_path, "S2026Q1")
    _write_probes(tmp_path, "S2026Q2")
    code, o = _post(url + "/season/S2026Q1/open", {"events_enabled": True})
    assert code == 200 and o["events_enabled"] is True
    code, _r = _post(url + "/season/S2026Q1/reopen",
                     {"events_enabled": "yes"})
    assert code == 400                                   # 非布尔 400（老季 RUNNING）
    code, _s = _post(url + "/season/S2026Q1/settle",
                     {"client_claim": _expected_metrics()})
    assert code == 200
    code, r1 = _post(url + "/season/S2026Q1/reopen", {})  # 缺省 = 承接老季旗
    assert code == 200 and r1["new_season_id"] == "S2026Q2"
    assert r1["events_enabled"] is True                  # True → True（承接）
    code, _s2 = _post(url + "/season/S2026Q2/settle",
                      {"client_claim": _expected_metrics()})
    assert code == 200
    code, r2 = _post(url + "/season/S2026Q2/reopen",
                     {"events_enabled": False})           # 显式覆盖
    assert code == 200 and r2["new_season_id"] == "S2026Q3"
    assert r2["events_enabled"] is False
    con = sqlite3.connect(str(db))                       # DB 列白读对拍
    flags = dict(con.execute(
        "SELECT season_id, events_enabled FROM seasons").fetchall())
    con.close()
    assert flags == {"S2026Q1": 1, "S2026Q2": 1, "S2026Q3": 0}
