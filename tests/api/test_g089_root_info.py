# tests/api/test_g089_root_info.py —— G089 根路由友好提示
# （B174 体验反馈批/序一刀一——D185）。判据：GET / 200 公开自述
# （⛔ secret——观测面 health 同款 D102 先例；401/403 ⇒ 公开臂红）+
# service/hint/routes_sample 字段齐（hint 含 web 入口指引——丢 hint ⇒
# 提示臂红）+ 与 GET /health 服务名逐字一致（双真源漂移 ⇒ 一致臂红）。
# 变异候选：root 误加 secret 闸 ⇒ 公开臂红；hint 丢「src=api」入口 ⇒
# 提示臂红；root/health service 名漂移 ⇒ 一致臂红；mvp 旗丢 ⇒ 旗臂红。
import json
import threading
import urllib.request

import pytest

from api.server import make_server

SECRET = "witness-secret-B174"


@pytest.fixture()
def srv(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g089.db",
                       secret=SECRET)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(base: str, path: str) -> tuple[int, dict]:
    with urllib.request.urlopen(base + path, timeout=5) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def test_g089_root_info_public_200(srv):
    status, body = _get(srv, "/")
    assert status == 200
    assert body["service"] == "markettwin-api"
    assert body["mvp"] is True
    # 提示臂：hint 必须给 web 客户端入口（用户直访 API 端口的困惑点）
    assert "src=api" in body["hint"]
    assert "apps/web" in body["hint"]
    # 样例路由非空且均为真实存在路由（/health /data/health /seasons
    # /season/default /season/<sid>——B195/D200 缺省赛季端点随入样例）
    assert body["routes_sample"] == ["GET /health", "GET /data/health",
                                     "GET /seasons", "GET /season/default",
                                     "GET /season/<sid>", "GET /data/index/<board>/<days>"]


def test_g089_root_health_service_consistent(srv):
    _, root = _get(srv, "/")
    _, health = _get(srv, "/health")
    assert root["service"] == health["service"]      # 双真源 ⛔ 漂移
    assert root["mvp"] == health["mvp"]
