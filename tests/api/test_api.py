# M4 API 层 MVP 证人（D65；新目录首跑——执行计数约束：一次绿即收 ⛔ 反复重跑）。
# 正件：health/snapshot（结构 + 脏快照拒服务 I6 + season 白名单）/reveal 确定性/
#   freeze secret 校验（401 无回显）+ 幂等 N 继承（G045）。
# 变异臂：secret 缺失 raise（D55——⛔ 硬编码）+ 错 secret 401 + 脏快照 503。
# tmp 构造零外部依赖（⛔ 证人读 data//probes 实物——I2）。
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from api.server import make_server, server_secret

SECRET = "witness-secret-D65"


def _write_probes(root: Path):
    good = root / "b028-blind-snapshot"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [{"symbol_id": "B4A71EB8E", "ts": "B-0001", "open": "11.5700",
                        "high": "11.8700", "low": "11.5400", "close": "11.7800",
                        "volume": 1481686}],
        "reveal_schedule": [["B-0001", 1], ["B-0002", 2]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "bars": 1}), encoding="utf-8")
    dirty = root / "b999-dirty"
    dirty.mkdir()
    (dirty / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q4", "blind_bars": [], "reveal_schedule": []}), encoding="utf-8")
    (dirty / "audit.json").write_text(json.dumps(
        {"leak_clean": False, "hits": ["raw-symbol"]}), encoding="utf-8")
    teach = root / "b037-teaching-demo"                      # B041：teaching 端点 fixture
    teach.mkdir(parents=True)
    (teach / "audit.json").write_text(json.dumps({
        "n_scenarios": 2, "n_match": 2, "n_failures": 0,
        "level9_raise_caught": True, "self_assessment_clean": True,
        "levels_covered": [1, 2],
        "results": [
            {"level": 1, "scenario": "s1", "expected_passed": True, "passed": True,
             "match": True, "evidence_echo": {}},
            {"level": 2, "scenario": "s2", "expected_passed": True, "passed": True,
             "match": True, "evidence_echo": {}},
        ],
        "verdict": "ALL-SCENARIOS-MATCH",
    }), encoding="utf-8")


@pytest.fixture()
def srv_url2(tmp_path):
    """无 teaching 目录的 probes root（B041 404 路径——⛔ 与 srv_url 共用 tmp 隔离）。"""
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "m2.db", secret=SECRET)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture()
def srv_url(tmp_path):
    _write_probes(tmp_path)
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "api_models.db",
                      secret=SECRET)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_health_200(srv_url):
    code, obj = _get(srv_url + "/health")
    assert code == 200 and obj["ok"] is True


def test_snapshot_200_shape(srv_url):
    code, obj = _get(srv_url + "/season/S2026Q1/snapshot")
    assert code == 200
    assert obj["season_id"] == "S2026Q1"
    assert obj["blind_bars"][0]["symbol_id"] == "B4A71EB8E"   # 混淆面（I6 服务面）
    assert len(obj["reveal_schedule"]) == 2


def test_snapshot_dirty_503(srv_url):
    code, obj = _get(srv_url + "/season/S2026Q4/snapshot")
    assert code == 503 and "leak_clean" in obj["error"]


def test_snapshot_missing_404(srv_url):
    code, _ = _get(srv_url + "/season/S2026Q2/snapshot")
    assert code == 404


def test_snapshot_bad_format_400(srv_url):
    code, _ = _get(srv_url + "/season/hack/../etc/snapshot")
    assert code in (400, 404)                                  # 白名单/404——⛔ 路径穿越


def test_reveal_deterministic(srv_url):
    a = _get(srv_url + "/season/S2026Q1/reveal/2")
    b = _get(srv_url + "/season/S2026Q1/reveal/2")
    assert a == b and a[0] == 200
    assert a[1]["schedule"][0] == ["B-0001", 1]


def test_freeze_requires_secret_no_leak(srv_url):
    body = {"strategy_hash": "h1", "params_hash": "p1",
            "feature_versions": {"bars": "v2"}, "experiment_N": 1}
    c1, o1 = _post(srv_url + "/season/S2026Q1/freeze", body, secret="")
    c2, o2 = _post(srv_url + "/season/S2026Q1/freeze", body, secret="wrong-secret")
    assert c1 == 401 and c2 == 401
    assert SECRET not in json.dumps(o1) + json.dumps(o2)       # ⛔ secret 回显


def test_freeze_200_and_idempotent_inherits_n(srv_url):
    body = {"strategy_hash": "h1", "params_hash": "p1",
            "feature_versions": {"bars": "v2"}, "experiment_N": 7}
    c1, o1 = _post(srv_url + "/season/S2026Q1/freeze", body)
    assert c1 == 200 and o1["idempotent"] is False and "frozen_at" in o1
    c2, o2 = _post(srv_url + "/season/S2026Q1/freeze",
                   dict(body, experiment_N=99))                # ⛔ 覆盖——N 必须继承
    assert c2 == 200 and o2["idempotent"] is True and o2["experiment_N"] == 7


def test_secret_env_missing_raises(monkeypatch):
    monkeypatch.delenv("MARKETTWIN_SERVER_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        server_secret()                                        # D55：⛔ 硬编码——env 缺失拒起

# ---------- D67：settle/rank 端点（M4 续刀） ----------

SETTLE_BODY = {
    "client_claim": {"sharpe": 1.23, "cum_ret": 0.05, "max_dd": -0.08},
    "server_rerun": {"sharpe": 1.23, "cum_ret": 0.05, "max_dd": -0.08},
}


def test_settle_200_same_path(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/settle", SETTLE_BODY)
    assert code == 200 and obj["diverged"] is False
    assert obj["official"]["sharpe"] == "1.23"                 # official 恒 = server_rerun（I4）
    assert obj["official"]["cum_ret"] == "0.05"


def test_settle_200_diverged_path(srv_url):
    body = json.loads(json.dumps(SETTLE_BODY))
    body["client_claim"]["cum_ret"] = 0.06                     # 自报偏差 0.01
    code, obj = _post(srv_url + "/season/S2026Q1/settle", body)
    assert code == 200 and obj["diverged"] is True
    assert "cum_ret" in obj["divergence"]
    assert obj["official"]["cum_ret"] == "0.05"                # official ⛔ 采纳自报（I4）


def test_settle_requires_secret(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/settle", SETTLE_BODY, secret="")
    assert code == 401 and SECRET not in json.dumps(obj)


def test_settle_missing_key_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/settle", {"client_claim": {}})
    assert code == 400 and "server_rerun" in obj["error"]


RANK_BODY = {"blind_percentile": 0.75, "synth_alpha": 0.12, "live_alpha": 0.05}


def test_rank_200_blind_source(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/rank", RANK_BODY)
    assert code == 200
    assert obj["official"]["source"] == "BLIND"                # G047：主分 ⛔ 非 BLIND
    assert obj["official"]["value"] == "0.75"
    assert obj["diagnostics"]["synth_alpha"] == "0.12"         # α ⛔ 混入 official


def test_rank_out_of_range_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/rank",
                      dict(RANK_BODY, blind_percentile=1.5))
    assert code == 400                                         # official_rank 值域 raise → 400


def test_rank_requires_secret(srv_url):
    code, _ = _post(srv_url + "/season/S2026Q1/rank", RANK_BODY, secret="")
    assert code == 401


def test_make_server_refuses_non_local_without_tls(tmp_path):
    with pytest.raises(ValueError, match="⛔ 无 TLS"):
        make_server(probes_root=tmp_path, db_path=tmp_path / "m.db",
                    secret=SECRET, host="0.0.0.0")             # D67 生产防线


def test_teaching_demo_200(srv_url):
    code, obj = _get(srv_url + "/probes/teaching-demo")
    assert code == 200
    assert obj["verdict"] == "ALL-SCENARIOS-MATCH"
    assert len(obj["results"]) == 2                            # fixture 最小审计——形状校验


def test_teaching_demo_missing_404(srv_url2):
    code, obj = _get(srv_url2 + "/probes/teaching-demo")
    assert code == 404 and "teaching_demo" in obj["error"]


def test_make_server_accepts_non_local_with_tls_paths(tmp_path):
    # TLS 路径加载失败（无证书文件）⇒ ssl 层 raise 而非绑定防线 raise——证明分支可达
    from ssl import SSLError
    with pytest.raises((SSLError, OSError, FileNotFoundError)):
        make_server(probes_root=tmp_path, db_path=tmp_path / "m.db",
                    secret=SECRET, host="0.0.0.0",
                    tls_cert=str(tmp_path / "no.pem"), tls_key=str(tmp_path / "no.key"))