# tests/api/test_g090_auth.py —— G090 账号登录体系
# （B175 登录体系序一/D186——question 三拍板①一账号多档案 ②玩家操作免
# secret ③旧档案保留不迁移）。判据：注册/登录/登出生命周期（PBKDF2 幂等
# 口径——同账号同密码 200 idempotent/异密码 400 ⛔ 覆写）+ token 归属
# 档案注册/入季/借贷全免 secret（拍板②臂）+ 鉴权边界（无鉴权 401/异主
# token 401/劫持认领 403/登出即失效/secret 向后兼容 200）。
# 变异候选：login 误回 token 外带密码哈希 ⇒ 面臂红；_auth_write 丢 token
# 臂 ⇒ 免 secret 臂红；劫持防线丢 ⇒ 认领臂红（拍板③ ⛔ 认领）；logout
# 不删行 ⇒ 失效臂红；secret 兼容臂丢 ⇒ 向后兼容臂红。
import json
import threading
import urllib.error
import urllib.request

import pytest

from api.server import make_server

SECRET = "witness-secret-B175"


@pytest.fixture()
def srv(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g090.db",
                       secret=SECRET)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _call(base: str, method: str, path: str, body: dict | None = None,
          secret: str | None = None, token: str | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(base + path, method=method)
    req.add_header("Content-Type", "application/json")
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    if token is not None:
        req.add_header("X-Auth-Token", token)
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(req, data=data, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_g090_auth_lifecycle_idempotent(srv):
    # 生命周期臂：注册 → 幂等再注册（同密码 200/异密码 400 ⛔ 覆写）→
    # 错密码 401 → 登录发 token（⛔ 密码哈希/salt 回显）→ me 身份现读。
    s, r = _call(srv, "POST", "/auth/register",
                 {"username": "alice", "password": "pw123456"})
    assert s == 200 and r["idempotent"] is False
    s, r = _call(srv, "POST", "/auth/register",
                 {"username": "alice", "password": "pw123456"})
    assert s == 200 and r["idempotent"] is True        # 幂等臂（同密码）
    s, _ = _call(srv, "POST", "/auth/register",
                 {"username": "alice", "password": "other999"})
    assert s == 400                                     # 异密码 ⛔ 覆写
    s, _ = _call(srv, "POST", "/auth/login",
                 {"username": "alice", "password": "wrong99"})
    assert s == 401                                     # 错密码 401
    s, r = _call(srv, "POST", "/auth/login",
                 {"username": "alice", "password": "pw123456"})
    assert s == 200 and r["token"] and r["username"] == "alice"
    assert "password_hash" not in r and "salt" not in r   # ⛔ 敏感字段回显
    # me：token 闸（无 token 401；有 token = 身份 + 档案面）
    s, _ = _call(srv, "GET", "/auth/me")
    assert s == 401
    s, me = _call(srv, "GET", "/auth/me", token=r["token"])
    assert s == 200 and me["username"] == "alice" and me["profiles"] == []


def test_g090_token_player_ops_free_of_secret(srv):
    # 免 secret 臂（拍板②）：token 注册档案（owner 归属）→ me 档案面 →
    # 开赛（secret——管理面）→ token 入季/借贷全 200 无 secret。
    _, login = _call(srv, "POST", "/auth/login",
                     {"username": "alice", "password": "pw123456"})
    _call(srv, "POST", "/auth/register",
          {"username": "alice", "password": "pw123456"})   # 先注册（幂等）
    _, login = _call(srv, "POST", "/auth/login",
                     {"username": "alice", "password": "pw123456"})
    tok = login["token"]
    s, r = _call(srv, "POST", "/player/register",
                 {"player_id": "p-alice", "display_name": "爱丽丝"}, token=tok)
    assert s == 200 and r["owner_username"] == "alice"   # 归属落库
    s, me = _call(srv, "GET", "/auth/me", token=tok)
    assert s == 200 and [p["player_id"] for p in me["profiles"]] == ["p-alice"]
    s, _ = _call(srv, "POST", "/season/S2026Q1/open", {}, secret=SECRET)
    assert s == 200                                      # 开赛 = 管理面（secret）
    s, r = _call(srv, "POST", "/season/S2026Q1/join",
                 {"player_id": "p-alice"}, token=tok)
    assert s == 200 and r["idempotent"] is False         # token 入季免 secret
    s, r = _call(srv, "POST", "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "p-alice"}, token=tok)
    assert s == 200 and r["loan_principal"] == "1000"    # token 借贷免 secret


def test_g090_auth_boundaries_and_secret_compat(srv):
    # 边界臂（变异群）：无鉴权 401 / 异主 token 401 / 劫持认领 403
    # （拍板③ ⛔ 认领）/ logout 即失效 / secret 向后兼容 200。
    _call(srv, "POST", "/auth/register",
          {"username": "alice", "password": "pw123456"})
    _call(srv, "POST", "/auth/register",
          {"username": "bob", "password": "pw123456"})
    _, a = _call(srv, "POST", "/auth/login",
                 {"username": "alice", "password": "pw123456"})
    _, b = _call(srv, "POST", "/auth/login",
                 {"username": "bob", "password": "pw123456"})
    _call(srv, "POST", "/player/register",
          {"player_id": "p-alice", "display_name": "爱丽丝"}, token=a["token"])
    _call(srv, "POST", "/season/S2026Q1/open", {}, secret=SECRET)
    _call(srv, "POST", "/season/S2026Q1/join",
          {"player_id": "p-alice"}, token=a["token"])
    # 无鉴权（secret/token 皆无）⇒ 401
    s, _ = _call(srv, "POST", "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "p-alice"})
    assert s == 401
    # 异主 token（bob 不拥有 p-alice）⇒ 401
    s, _ = _call(srv, "POST", "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "p-alice"}, token=b["token"])
    assert s == 401
    # 劫持认领（bob token 再注册 alice 档案）⇒ 403（拍板③）
    s, _ = _call(srv, "POST", "/player/register",
                 {"player_id": "p-alice", "display_name": "爱丽丝"},
                 token=b["token"])
    assert s == 403
    # 借款 1000（alice token）→ secret 向后兼容还款 500（拍板②双鉴权——secret 全权臂）
    s, _ = _call(srv, "POST", "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "p-alice"}, token=a["token"])
    assert s == 200
    s, r = _call(srv, "POST", "/season/S2026Q1/loan/repay",
                 {"amount": "500", "player_id": "p-alice"}, secret=SECRET)
    assert s == 200 and r["loan_principal"] == "500"
    # logout ⇒ token 撤销（同 token 再操作 ⇒ 401）
    s, _ = _call(srv, "POST", "/auth/logout", {}, token=a["token"])
    assert s == 200
    s, _ = _call(srv, "POST", "/season/S2026Q1/loan/borrow",
                 {"amount": "1000", "player_id": "p-alice"}, token=a["token"])
    assert s == 401
