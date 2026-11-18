# tests/api/test_g099_season_default.py —— G099 缺省赛季服务端权威推导
# （B195/D200——D14 选项 c 拍板「服务端权威推导」；web api 模式 SEASON 的唯一权威源）。
# 判据：GET /season/default 公开读面（⛔ secret）三态推导：
#   ① seasons 表 status='RUNNING' 行 ⇒ opened_at DESC（平局 season_id DESC——I2
#     确定性 tie-break）取最新；
#   ② 无 RUNNING 行 ⇒ season_id DESC 取最新任意态（赛季表非空即有缺省——定版/
#     归档季续玩历史面）；
#   ③ 空表 ⇒ 404 诚实（⛔ 虚构 S2026Q1——旧硬编码缺省语义废止；客户端自会兜底）。
#   响应形状 {season_id, status, source: "running"|"latest"}；「default」非
#   SEASON_RE sid——纯字面分支 ⛔ 与 /season/{sid}/... 系列冲突（len==2 各归各）。
# 变异候选：推导丢 opened_at 排序（仅字典序）⇒ ①时序变体臂红（S2026Q2 先开被
#   后开的 S2026Q1 压过）；fallback 恒虚构 S2026Q1 ⇒ ②③臂红；平局丢 season_id
#   tie-break ⇒ 平局臂红（不确定性暴露）；端点误加 secret 闸 ⇒ 全臂红。
import json
import sqlite3
import threading
import urllib.error
import urllib.request

import pytest

from api.server import make_server

SECRET = "witness-secret-B195"


@pytest.fixture()
def srv(tmp_path):
    db = tmp_path / "g099.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db, secret=SECRET)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db
    srv_.shutdown()


def _req(url, path, method="GET", body=None, secret=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g099_empty_table_404(srv):
    """③空表 404 诚实（⛔ 虚构缺省——error 面如实）。"""
    url, _ = srv
    code, obj = _req(url, "/season/default")
    assert code == 404, obj
    assert "error" in obj


def test_g099_running_latest_by_opened_at(srv):
    """①RUNNING 优先 + opened_at DESC：S2026Q1 先开、S2026Q2 后开 ⇒ 缺省 = Q2
    （后开季胜出——形状全拍 {season_id, status, source}）。"""
    url, _ = srv
    assert _req(url, "/season/S2026Q1/open", "POST", {}, SECRET)[0] == 200
    assert _req(url, "/season/S2026Q2/open", "POST", {}, SECRET)[0] == 200
    code, obj = _req(url, "/season/default")
    assert code == 200, obj
    assert obj == {"season_id": "S2026Q2", "status": "RUNNING",
                   "source": "running"}


def test_g099_opened_at_priority_over_season_id(srv):
    """①变体（时序 ⛔ 字典序）：S2026Q2 先开、S2026Q1 后开 ⇒ 缺省 = S2026Q1
    （opened_at 晚者优先——变异臂：推导仅 season_id DESC 即红）。"""
    url, _ = srv
    assert _req(url, "/season/S2026Q2/open", "POST", {}, SECRET)[0] == 200
    assert _req(url, "/season/S2026Q1/open", "POST", {}, SECRET)[0] == 200
    code, obj = _req(url, "/season/default")
    assert code == 200 and obj["season_id"] == "S2026Q1"
    assert obj["source"] == "running"


def test_g099_opened_at_tie_season_id_desc(srv):
    """①平局确定性（I2）：同 opened_at 双 RUNNING ⇒ season_id DESC 取大
    （时序无法区分时字典序兜底——确定性防线；直插同 opened_at 行造平局）。"""
    url, db = srv
    assert _req(url, "/season/S2026Q1/open", "POST", {}, SECRET)[0] == 200
    con = sqlite3.connect(str(db))
    row = con.execute("SELECT opened_at FROM seasons WHERE season_id='S2026Q1'").fetchone()
    con.execute("INSERT INTO seasons (season_id, status, opened_at)"
                " VALUES ('S2026Q2', 'RUNNING', ?)", (row[0],))
    con.commit()
    con.close()
    code, obj = _req(url, "/season/default")
    assert code == 200 and obj["season_id"] == "S2026Q2"


def test_g099_no_running_fallback_latest_any_status(srv):
    """②无 RUNNING ⇒ season_id DESC 取最新任意态：全季 sqlite 直置 SETTLED
    （模拟定版归档后状态面——服务端推导真路 ⛔ 只测 RUNNING 态）。"""
    url, db = srv
    assert _req(url, "/season/S2026Q1/open", "POST", {}, SECRET)[0] == 200
    assert _req(url, "/season/S2026Q2/open", "POST", {}, SECRET)[0] == 200
    con = sqlite3.connect(str(db))
    con.execute("UPDATE seasons SET status='SETTLED', settled_at='2026-04-01T00:00:00'")
    con.commit()
    con.close()
    code, obj = _req(url, "/season/default")
    assert code == 200, obj
    assert obj == {"season_id": "S2026Q2", "status": "SETTLED",
                   "source": "latest"}
