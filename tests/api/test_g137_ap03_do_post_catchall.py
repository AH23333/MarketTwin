# tests/api/test_g137_ap03_do_post_catchall.py —— G137 AP-03 do_POST 兜底 500（B235/D241）
# 判据（zcode-found 卷 04 AP-03 S2）：do_GET 有归一 500 而 do_POST 的 try 只包住
# Content-Length 解析——其后 ~1250 行路由体裸奔：任一未捕获异常冒泡 socketserver
# ⇒ 打栈 stderr 后连接重置（客户端无任何 HTTP 响应——故障黑盒化）。确证抛点：
# freeze `int(body["experiment_N"])`（ValueError）/SQLite database is locked
# （AP-09）/_read_liq_config 解析失败 raise/positions JSON 反解失败。
# 修法（D241 两分面）：① 兜底 catch-all——路由体任一未捕获异常归一 500 JSON
# （do_GET 同构——AP-02 改判出口 + DS-03 + MK-13 三条异常链同批收口〔top5④〕）；
# ② 用户输入面抛点归一 400（freeze experiment_N 类型闸——内错 500 / 外输 400）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

import api.server as srvmod
from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D241"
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g137.db",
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


# ---------------- 六臂（兜底 500 + 输入面 400 两分面全服务面） ----------------
def test_g137_freeze_experiment_n_non_int_400(srv, tmp_path):
    """① freeze experiment_N 非整数（确证抛点①）：原 `int("abc")` ValueError
    冒泡 ⇒ 连接重置；输入面归一 400「非整数」+ models 表零行（⛔ 兜底 500 误吞
    用户输入面——内错 500 / 外输 400 两分面）。"""
    code, obj = _post(srv + "/season/S2026Q1/freeze",
                      {"strategy_hash": "h1", "params_hash": "p1",
                       "feature_versions": ["f1"], "experiment_N": "abc"})
    assert code == 400 and "非整数" in obj["error"]
    import sqlite3
    con = sqlite3.connect(str(tmp_path / "g137.db"))
    srvmod._ensure_schema(con)   # 校验早于路由建表 ⇒ 测试侧补建后查
    assert con.execute("SELECT COUNT(*) FROM models").fetchone()[0] == 0
    con.close()


def test_g137_catchall_500_not_connection_reset(srv, monkeypatch):
    """② 兜底 catch-all：路由内未捕获异常（monkeypatch _season_status raise
    RuntimeError）⇒ 归一 500 {"error": "internal"}——客户端拿到 HTTP 响应
    （⛔ 断连黑盒化——拆兜底变异：urlopen 抛 URLError 非 HTTPError ⇒ 本臂红）。"""
    def _boom(con, sid):
        raise RuntimeError("witness-boom-D241")
    monkeypatch.setattr(srvmod, "_season_status", _boom)
    code, obj = _post(srv + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-06"})
    assert code == 500 and obj["error"] == "internal"


def test_g137_wrapper_transparent_normal_routes(srv):
    """③ wrapper 透明性：正常路由不受兜底影响——trade buy 200 + 同日 advance
    200（no-op——B234/D240 语义保持）+ account 现读 200（⛔ 兜底误吞正常路由）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200 and len(o1["fills"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})
    assert code == 200 and o2["fills"] == []            # B234 同日 no-op 保持
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200


def test_g137_unknown_post_route_404_intact(srv):
    """④ 尾 404 面保持：未知 POST 路由 ⇒ 404 not found（兜底 ⛔ 吞 404——
    路由分发与异常兜底两不相扰）。"""
    code, obj = _post(srv + "/season/S2026Q1/no-such-route", {})
    assert code == 404 and obj["error"] == "not found"


def test_g137_freeze_valid_n_still_works(srv):
    """⑤ freeze 正常路径回归：合法 experiment_N（整数）⇒ 200 idempotent=False
    （类型闸 ⛔ 误伤合法输入——int 语义零漂移）。"""
    code, obj = _post(srv + "/season/S2026Q1/freeze",
                      {"strategy_hash": "h2", "params_hash": "p2",
                       "feature_versions": ["f1"], "experiment_N": 7})
    assert code == 200 and obj["idempotent"] is False
    code, obj = _post(srv + "/season/S2026Q1/freeze",
                      {"strategy_hash": "h2", "params_hash": "p2",
                       "feature_versions": ["f1"], "experiment_N": 7})
    assert code == 200 and obj["idempotent"] is True   # 幂等继承（G045 语义）


def test_g137_source_catchall_wired():
    """⑥ 源码棘轮：兜底接线四锚（do_POST wrapper 调 _do_post_route + catch-all
    500 internal + freeze exp_n 类型闸 400）——拆兜底/拆类型闸变异的 grep 证人
    （B235/D241 接线锚 ⛔ 动）。"""
    src = Path(__file__).resolve().parents[2].joinpath(
        "packages", "api", "server.py").read_text(encoding="utf-8")
    assert "B235/AP-03（D241）：do_POST 兜底 catch-all" in src
    assert "return self._do_post_route(raw_body)" in src
    assert 'return self._json(500, {"error": "internal"})' in src
    assert "experiment_N ⛔ 非整数" in src
