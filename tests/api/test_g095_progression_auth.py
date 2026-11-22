# tests/api/test_g095_progression_auth.py —— G095 进阶动作免口令端到端（B188/D193 = D13 拍板落地）
# 判据（用户拍板「rank/backtest 都免口令——按注册后的开户市场账户为准，而不是口令」）：
#   ① token 臂全通：注册账户登录（/auth/register + /auth/login ⇒ X-Auth-Token）
#     无 X-Server-Secret 头 POST rank ⇒ 200（official.source = BLIND）；
#     POST backtest ⇒ 200（experiment_N = 1 服务端记账 + 递增——G036 账本 token 臂照常）；
#   ② 游客仍 401（无 token 无 secret——D191「注册才算数」同族）：rank/backtest 双面；
#   ③ 伪凭证拒：错 secret 401 + 伪 token（auth_sessions 无行）401——零沾光；
#   ④ token ⛔ 管理权（D193 扩容 ⛔ 外溢）：token-only open/settle/archive 全 401
#     （_check_secret 独立闸零漂移）；B195/D200：ml/experiment 移出 ④（D13 延伸
#     拍板「同免口令：登录 token 也可用」——token 臂 200 对拍移交 G100）；
#   ⑤ secret 臂零破坏：X-Server-Secret 在手 rank/backtest 照 200（既有证人
#     G077/test_api 的 secret 语义 ⛔ 漂移——本臂只证并存，⛔ 重复其深度断言）。
# fixture：rank 三件（BLIND 快照 + SYNTH 快照 + live_scan）+ live_store（3000001
#   10/11/12 + 3000002 20/22/25）+ SYNTH 全格盘（G077 _PX 同款——backtest 200 与
#   rank synth_alpha 共用一快照）；experiments_path 显式（G036 账行可查）。
# 变异候选：_auth_progression 删 token 臂（只 _check_secret）⇒ ①臂红；
#   _auth_progression 误放宽（return True）⇒ ②臂红；管理面误换 _auth_progression
#   ⇒ ④臂红；_session_user 伪 token 不拒 ⇒ ③臂红；token 臂记账旁路 ⇒ N 递增臂红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B188"

# SYNTH 全格盘（G077 _PX 同款——backtest 可跑 + rank synth_alpha 可算共用）
_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}
_TREE = {"op": "top_k",
         "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
         "params": {"k": 1, "rebalance_period": 1}}


def _write_probes(root: Path):
    """rank 三件 + SYNTH 快照（test_api._write_probes / G077 形状同构——本证人不跨文件 import）。"""
    blind = root / "b095-blind"
    blind.mkdir(parents=True)
    (blind / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "B-0001", "open": "9.8000",
             "high": "10.1000", "low": "9.7000", "close": "10.0000", "volume": 100},
            {"symbol_id": "B4A71EB8E", "ts": "B-0002", "open": "10.0000",
             "high": "11.2000", "low": "10.9000", "close": "11.0000", "volume": 110},
            {"symbol_id": "B4A71EB8E", "ts": "B-0003", "open": "11.0000",
             "high": "12.3000", "low": "11.8000", "close": "12.0000", "volume": 120},
            {"symbol_id": "BAAAA1111", "ts": "B-0001", "open": "19.0000",
             "high": "20.2000", "low": "19.5000", "close": "20.0000", "volume": 200},
            {"symbol_id": "BAAAA1111", "ts": "B-0002", "open": "20.0000",
             "high": "22.5000", "low": "21.8000", "close": "22.0000", "volume": 220},
            {"symbol_id": "BAAAA1111", "ts": "B-0003", "open": "22.0000",
             "high": "25.6000", "low": "24.9000", "close": "25.0000", "volume": 250},
        ],
        "reveal_schedule": [["B-0001", 1], ["B-0002", 2]],
    }), encoding="utf-8")
    (blind / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "bars": 1, "brute_force_guard_clean": True}), encoding="utf-8")
    synth = root / "b095-synth"
    synth.mkdir()
    bars = [{"board": "SYNTH", "symbol_id": sym, "ts": f"T{i:02d}",
             "open": v, "high": v, "low": v, "close": v,
             "volume": 1000, "adj_factor": 1, "halted": False}
            for sym, vals in sorted(_PX.items())
            for i, v in enumerate(vals, start=1)]
    (synth / "synth_snapshot.json").write_text(
        json.dumps({"season_id": "S2026Q1", "synth_bars": bars}), encoding="utf-8")
    (synth / "live_scan.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "window": ["2026-01-05", "2026-01-07"],
        "symbols": ["3000001", "3000002"],
    }), encoding="utf-8")


def _live_store(tmp_path):
    """LIVE 盘只读数据源（test_api._live_store 同款：2 syms × 3 ts 齐格非退化）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)), close=D(str(c)),
                             volume=10000, amount=None, adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    _write_probes(tmp_path)
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g095.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _req(url, body=None, secret=None, token=None):
    """双凭证请求器：secret/token 各自可选——臂隔离的本体（全空 = 游客）。"""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET",
                                 headers={"Content-Type": "application/json"}
                                 if data else {})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    if token is not None:
        req.add_header("X-Auth-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _register_and_login(url):
    """注册 + 登录 ⇒ token（D186 开放注册面——进阶动作的「开户账户」本体）。"""
    code, obj = _req(url + "/auth/register",
                     {"username": "witness", "password": "pw-b095"})
    assert code == 200, obj
    code, obj = _req(url + "/auth/login",
                     {"username": "witness", "password": "pw-b095"})
    assert code == 200, obj
    return obj["token"]


def test_g095_rank_token_arm_200(srv):
    """①token 臂：无 secret 头 POST rank ⇒ 200 + 主分 BLIND（D193 免口令真路）。"""
    url = srv
    token = _register_and_login(url)
    code, obj = _req(url + "/season/S2026Q1/rank", {}, token=token)
    assert code == 200, obj
    assert obj["official"]["source"] == "BLIND"
    code, obj2 = _req(url + "/season/S2026Q1/rank", {}, secret=SECRET)   # ⑤secret 臂并存
    assert code == 200 and obj2["official"]["source"] == "BLIND"


def test_g095_backtest_token_arm_200_and_ledger(srv):
    """①token 臂：无 secret 头 POST backtest ⇒ 200 + N 记账递增（G036 token 臂照常）。"""
    url = srv
    token = _register_and_login(url)
    code, obj = _req(url + "/season/S2026Q1/backtest", {"dsl": _TREE}, token=token)
    assert code == 200, obj
    assert obj["experiment_N"] == 1
    code, obj2 = _req(url + "/season/S2026Q1/backtest", {"dsl": _TREE}, token=token)
    assert code == 200 and obj2["experiment_N"] == 2          # N ⛔ 重置（服务端记账）


def test_g095_guest_and_bogus_credentials_401(srv):
    """②③游客/伪凭证拒：无凭证 401 + 错 secret 401 + 伪 token 401（rank/backtest 双面）。"""
    url = srv
    for path, body in [("/season/S2026Q1/rank", {}),
                       ("/season/S2026Q1/backtest", {"dsl": _TREE})]:
        code, obj = _req(url + path, body)                     # 游客（全空）
        assert code == 401, (path, code, obj)
        code, obj = _req(url + path, body, secret="wrong")
        assert code == 401, (path, code, obj)
        code, obj = _req(url + path, body, token="bogus-token-not-in-sessions")
        assert code == 401, (path, code, obj)


def test_g095_token_not_admin_zero_spillover(srv):
    """④token ⛔ 管理权：token-only open/settle/archive 全 401（_check_secret
    独立闸 ⛔ _auth_progression 沾光）。B195/D200：ml/experiment 移出本臂——
    D13 延伸拍板「同免口令：登录 token 也可用」（token 臂 200 由 G100 接棒
    对拍）；管理面三臂维持 ⛔ 漂移。"""
    url = srv
    token = _register_and_login(url)
    for path, body in [("/season/S2026Q1/open", {}),
                       ("/season/S2026Q1/settle", {}),
                       ("/season/S2026Q1/archive", {})]:
        code, obj = _req(url + path, body, token=token)
        assert code == 401, (path, code, obj)
