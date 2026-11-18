# tests/api/test_g100_ml_token_auth.py —— G100 ml/experiment 免口令端到端
# （B195/D200——D13 延伸拍板「同免口令：登录 token 也可用」；G095 ④ 原
# 「token-only 401」边界证人随拍板废止——本 G 接棒）。
# 判据：① token 臂：注册登录后无 secret 头 POST ml/experiment ⇒ 200 + metrics
#   手算对拍（G092 同款 _W 段收益）+ experiment_N 服务端记账递增（G036——token
#   臂照常 ⛔ 旁路）+ experiments 账行落账；② 游客 401（无 token 无 secret——
#   D191「注册才算数」同族）；③ 伪 token 401（auth_sessions 无行——零沾光）+
#   错 secret 401（双闸各自拒面）；④ secret 臂并存（X-Server-Secret 照 200——
#   G092 secret 语义 ⛔ 漂移，本臂只证并存 ⛔ 重复深度断言）。
# 变异候选：闸误回 _check_secret ⇒ ①臂红；_auth_progression 误放宽（游客放行）
#   ⇒ ②臂红；token 臂记账旁路 ⇒ N 递增臂红；管理面误换 _auth_progression ⇒
#   G095 ④红（接棒面防线）。
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal

import pytest

from api.server import make_server

SECRET = "witness-secret-B195"

# 手算 fixture（G092 同款盘面——3 symbol × 6 bar 完整格；本证人不跨文件 import）
_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}
CLEAN_CODE = "import numpy as np\ncoef = np.array([1.0, 2.0])\nRESULT_JSON = 'ok'\n"
_W = [{"ts": "T02", "sym": "FAKE01", "w": 1.0}]      # T02 收盘 FAKE01 吃 102/101 − 1


def _bars():
    return [{"board": "SYNTH", "symbol_id": sym, "ts": f"T{i:02d}",
             "open": v, "high": v, "low": v, "close": v,
             "volume": 1000, "adj_factor": 1, "halted": False}
            for sym, vals in sorted(_PX.items())
            for i, v in enumerate(vals, start=1)]


@pytest.fixture()
def srv(tmp_path):
    probes = tmp_path / "probes"
    probes.mkdir(parents=True)
    (probes / "w-alpha" / "synth_snapshot.json").parent.mkdir(parents=True)
    (probes / "w-alpha" / "synth_snapshot.json").write_text(
        json.dumps({"season_id": "S2026Q1", "synth_bars": _bars()}),
        encoding="utf-8")
    exp_path = tmp_path / "exp.sqlite"
    srv_ = make_server(probes_root=probes, db_path=tmp_path / "g100.db",
                       secret=SECRET, experiments_path=exp_path)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", exp_path
    srv_.shutdown()


def _req(url, path, body=None, secret=None, token=None, method="POST"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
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
    code, obj = _req(url, "/auth/register",
                     {"username": "witness", "password": "pw-b195"})
    assert code == 200, obj
    code, obj = _req(url, "/auth/login",
                     {"username": "witness", "password": "pw-b195"})
    assert code == 200, obj
    return obj["token"]


def test_g100_token_arm_200_and_ledger(srv):
    """①token 臂：无 secret 头 POST ml/experiment ⇒ 200 + metrics 手算对拍 +
    N 记账递增（G036 token 臂照常）+ 账行落账（strategy_hash = sha256(code)）。"""
    url, exp_path = srv
    token = _register_and_login(url)
    code, r = _req(url, "/season/S2026Q1/ml/experiment",
                   {"code": CLEAN_CODE, "weights": _W}, token=token)
    assert code == 200, r
    assert r["experiment_N"] == 1
    hm = _hand_metrics([0.0, 1.0 / 101, 0.0, 0.0, 0.0])   # 段收益手算（G092 同款）
    assert r["metrics"] == {"sharpe": str(hm["sharpe"]),
                            "cum_ret": str(hm["cum_ret"]),
                            "max_dd": str(hm["max_dd"])}
    code, r2 = _req(url, "/season/S2026Q1/ml/experiment",
                    {"code": CLEAN_CODE, "weights": _W}, token=token)
    assert code == 200 and r2["experiment_N"] == 2          # N ⛔ 重置（服务端记账）
    assert r2["metrics"] == r["metrics"]                    # I2 确定性
    import hashlib
    con = sqlite3.connect(str(exp_path))
    rows = con.execute("SELECT account_id, season_id, strategy_hash FROM experiments"
                       " ORDER BY id").fetchall()
    con.close()
    assert len(rows) == 2
    assert {x[0] for x in rows} == {"mvp-player"}           # MVP 缺省账户记账面（G092 同构）
    assert {x[1] for x in rows} == {"S2026Q1"}
    assert rows[0][2] == hashlib.sha256(CLEAN_CODE.encode()).hexdigest()


def test_g100_guest_and_bogus_credentials_401(srv):
    """②③游客/伪凭证拒：无凭证 401 + 错 secret 401 + 伪 token 401（auth_sessions
    无行——零沾光）。"""
    url, _ = srv
    body = {"code": CLEAN_CODE, "weights": _W}
    code, obj = _req(url, "/season/S2026Q1/ml/experiment", body)
    assert code == 401, obj
    code, obj = _req(url, "/season/S2026Q1/ml/experiment", body, secret="wrong")
    assert code == 401, obj
    code, obj = _req(url, "/season/S2026Q1/ml/experiment", body,
                     token="bogus-token-not-in-sessions")
    assert code == 401, obj


def test_g100_secret_arm_coexists(srv):
    """④secret 臂并存：X-Server-Secret 在手照 200（G092 secret 语义 ⛔ 漂移）。"""
    url, _ = srv
    code, r = _req(url, "/season/S2026Q1/ml/experiment",
                   {"code": CLEAN_CODE, "weights": _W}, secret=SECRET)
    assert code == 200, r
    assert r["experiment_N"] == 1


def _hand_metrics(r):
    """手算独立路径（纯 Python ⛔ numpy——D164 单源数值零漂移对拍臂，G092 同款）。"""
    n = len(r)
    mean = sum(r) / n
    sd = (sum((x - mean) ** 2 for x in r) / n) ** 0.5
    sharpe = mean / sd * n ** 0.5 if sd > 0 else 0.0
    cum = 1.0
    eq = []
    for x in r:
        cum *= (1.0 + x)
        eq.append(cum)
    mdd = 0.0
    peak = eq[0]
    for v in eq:
        peak = max(peak, v)
        mdd = min(mdd, (v - peak) / peak)
    return {"sharpe": Decimal(str(round(sharpe, 6))),
            "cum_ret": Decimal(str(round(cum - 1.0, 6))),
            "max_dd": Decimal(str(round(mdd, 6)))}
