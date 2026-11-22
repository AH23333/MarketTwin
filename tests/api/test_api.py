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


def _write_probes(root: Path, synth: bool = True):
    good = root / "b028-blind-snapshot"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            # D71：2 symbols × 3 ts（settle 服务端重算可算——等权组合两日收益非退化）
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
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "bars": 1,
         "brute_force_guard_clean": True}), encoding="utf-8")
    dirty = root / "b999-dirty"
    dirty.mkdir()
    (dirty / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q4", "blind_bars": [], "reveal_schedule": []}), encoding="utf-8")
    (dirty / "audit.json").write_text(json.dumps(
        {"leak_clean": False, "hits": ["raw-symbol"]}), encoding="utf-8")
    nested = root / "b055-nested-audit"                       # B055：嵌套 leak_scan 形态兼容
    nested.mkdir()
    (nested / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q3", "blind_bars": [], "reveal_schedule": []}), encoding="utf-8")
    (nested / "audit.json").write_text(json.dumps(
        {"season_id": "S2026Q3", "leak_scan": {"clean": True, "hits": []},
         "brute_force_guard_clean": True}),
        encoding="utf-8")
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
    if synth:                                                  # D83：α 服务端重算注册面
        scan = root / "b055-alpha-scan"
        scan.mkdir()
        (scan / "synth_snapshot.json").write_text(json.dumps({
            "season_id": "S2026Q1",
            "synth_bars": [
                {"symbol_id": "SY0001", "ts": "SYNTH-0001", "close": "10.0"},
                {"symbol_id": "SY0001", "ts": "SYNTH-0002", "close": "10.5"},
                {"symbol_id": "SY0001", "ts": "SYNTH-0003", "close": "11.0"},
                {"symbol_id": "SY0002", "ts": "SYNTH-0001", "close": "20.0"},
                {"symbol_id": "SY0002", "ts": "SYNTH-0002", "close": "19.0"},
                {"symbol_id": "SY0002", "ts": "SYNTH-0003", "close": "21.0"},
            ],
        }), encoding="utf-8")
        (scan / "live_scan.json").write_text(json.dumps({
            "season_id": "S2026Q1",
            "window": ["2026-01-05", "2026-01-07"],
            "symbols": ["3000001", "3000002"],
        }), encoding="utf-8")


def _live_store(tmp_path, extended: bool = False):
    """D83：LIVE 盘只读数据源（tmp Store——2 syms × 3 ts ISO 日期，齐格非退化）。
    D104：extended=True 时 3000001 追加 01-08 bar（@13.0——挂单 advance 成交链
    推进目标——rank 用例走默认 False 零影响）。"""
    import datetime as dt
    from decimal import Decimal as D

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
    if extended:
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts="2026-01-08",
                         open=D("13.0"), high=D("13.0"), low=D("13.0"), close=D("13.0"),
                         volume=10000, amount=None, adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv_url2(tmp_path):
    """无 teaching 目录的 probes root（B041 404 路径——⛔ 与 srv_url 共用 tmp 隔离）。"""
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "m2.db", secret=SECRET)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture()
def srv_url_nosynth(tmp_path):
    """有 BLIND 快照 ⛔ 无 SYNTH 快照（D83 404 路径——⛔ 与 srv_url 共用 tmp 隔离）。"""
    _write_probes(tmp_path, synth=False)
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "m3.db", secret=SECRET)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture()
def srv_url(tmp_path):
    _write_probes(tmp_path)
    st = _live_store(tmp_path)                                 # D83：live_alpha 数据源
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "api_models.db",
                      secret=SECRET, live_store=st)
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


def test_snapshot_nested_leak_scan_200(srv_url):
    # B055：audit 嵌套形态（B043 重产版 leak_scan.clean）兼容——生产实测 503 咬点暴露
    code, obj = _get(srv_url + "/season/S2026Q3/snapshot")
    assert code == 200 and obj["season_id"] == "S2026Q3"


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

# ---------- D71：settle 服务端重算（B040 的 body 传 server_rerun 口径废止——证人随动改造） ----------


def _expected_metrics():
    """独立复算对照（⛔ import server 实现——双实现对照防复制漂移；等权组合口径）。"""
    import numpy as np
    px = {"B4A71EB8E": [10.0, 11.0, 12.0], "BAAAA1111": [20.0, 22.0, 25.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(2)]
    r = [(R[0][0] + R[0][1]) / 2.0, (R[1][0] + R[1][1]) / 2.0]
    sd = float(np.std(r))
    sharpe = float(np.mean(r) / sd * np.sqrt(len(r))) if sd > 0 else 0.0
    cum = float(np.prod([1.0 + x for x in r]) - 1.0)
    eq = np.cumprod([1.0 + x for x in r])
    peak = np.maximum.accumulate(eq)
    mdd = float(((eq - peak) / peak).min())
    return {"sharpe": round(sharpe, 6), "cum_ret": round(cum, 6), "max_dd": round(mdd, 6)}


def test_settle_recompute_200(srv_url):
    exp = _expected_metrics()                                  # 独立复算（⛔ 复制 server 实现）
    claim = {k: float(v) for k, v in exp.items()}
    code, obj = _post(srv_url + "/season/S2026Q1/settle", {"client_claim": claim})
    assert code == 200 and obj["diverged"] is False
    assert obj["official"]["sharpe"] == str(exp["sharpe"])     # official = 服务端重算（I4）
    assert obj["official"]["cum_ret"] == str(exp["cum_ret"])
    assert obj["official"]["max_dd"] == str(exp["max_dd"])
    assert obj["recompute"].startswith("server-side")          # D71 口径标记


def test_settle_recompute_diverged(srv_url):
    exp = _expected_metrics()
    claim = {k: float(v) for k, v in exp.items()}
    claim["cum_ret"] = claim["cum_ret"] + 0.01                 # 自报偏差
    code, obj = _post(srv_url + "/season/S2026Q1/settle", {"client_claim": claim})
    assert code == 200 and obj["diverged"] is True
    assert "cum_ret" in obj["divergence"]
    assert obj["official"]["cum_ret"] == str(exp["cum_ret"])   # official ⛔ 采纳自报（I4）


def test_settle_requires_secret(srv_url):
    body = {"client_claim": {"sharpe": 1.0, "cum_ret": 0.05, "max_dd": -0.08}}
    code, obj = _post(srv_url + "/season/S2026Q1/settle", body, secret="")
    assert code == 401 and SECRET not in json.dumps(obj)


def test_settle_missing_key_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/settle", {})
    assert code == 400 and "client_claim" in obj["error"]


# ---------- D72：rank 服务端重算（B040 的 body 传 blind_percentile 口径废止——证人随动） ----------


def _expected_percentile():
    """独立复算对照（⛔ import server 实现——双实现对照防复制漂移；B033 season_e2e 池语义同构）。"""
    import numpy as np
    px = {"B4A71EB8E": [10.0, 11.0, 12.0], "BAAAA1111": [20.0, 22.0, 25.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(2)]

    def sharpe_of(w):
        r = [sum(w[j] / len(w) * R[i][j] for j in range(2)) for i in range(2)]
        sd = float(np.std(r))
        return float(np.mean(r) / sd * np.sqrt(len(r))) if sd > 0 else 0.0

    main = sharpe_of([1.0, 1.0])
    bench = [sharpe_of(np.random.default_rng(33000 + k).uniform(0.2, 1.8, 2)) for k in range(4)]
    below = sum(1 for v in bench if v < main)
    return round(min(max(below / len(bench), 0.0), 1.0), 4)


def _sharpe(px):
    """独立复算对照（⛔ import server 实现——等权组合 sharpe；D83 α 口径双实现对照）。"""
    import numpy as np
    cols = [px[s] for s in sorted(px)]
    R = [[cols[j][i + 1] / cols[j][i] - 1.0 for j in range(len(cols))]
         for i in range(len(cols[0]) - 1)]
    r = [sum(row) / len(row) for row in R]
    sd = float(np.std(r))
    return round(float(np.mean(r) / sd * np.sqrt(len(r))), 6) if sd > 0 else 0.0


def test_rank_alpha_recompute_200(srv_url):
    exp_pct = _expected_percentile()                           # 独立复算（⛔ 复制 server 实现）
    exp_sa = _sharpe({"SY0001": [10.0, 10.5, 11.0], "SY0002": [20.0, 19.0, 21.0]})
    exp_la = _sharpe({"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 22.0, 25.0]})
    code, obj = _post(srv_url + "/season/S2026Q1/rank", {})    # D83：body α 口径废止
    assert code == 200
    assert obj["official"]["source"] == "BLIND"                # G047：主分 ⛔ 非 BLIND
    assert obj["official"]["value"] == str(exp_pct)            # percentile = 服务端重算（D72）
    assert obj["diagnostics"]["synth_alpha"] == str(exp_sa)    # α = 服务端重算（D83）
    assert obj["diagnostics"]["live_alpha"] == str(exp_la)
    assert obj["recompute"].startswith("server-side")          # D72+D83 口径标记


def test_rank_synth_missing_404(srv_url_nosynth):
    code, obj = _post(srv_url_nosynth + "/season/S2026Q1/rank", {})
    assert code == 404 and "SYNTH" in obj["error"]


def test_rank_alpha_requires_secret(srv_url):
    code, _ = _post(srv_url + "/season/S2026Q1/rank", {}, secret="")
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


# ---------- D73：CORS 头 + 预检（api 模式跨源——浏览器实测留用户，本刀自动化部分） ----------


def test_cors_headers_on_get(srv_url):
    req = urllib.request.Request(srv_url + "/health",
                                 headers={"Origin": "http://127.0.0.1:5173"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 200
        assert r.headers.get("Access-Control-Allow-Origin") == "*"   # D73 MVP 通配——生产随 M4 收紧


def test_cors_preflight_options(srv_url):
    req = urllib.request.Request(srv_url + "/season/S2026Q1/settle", method="OPTIONS",
                                 headers={"Origin": "http://127.0.0.1:5173",
                                          "Access-Control-Request-Method": "POST",
                                          "Access-Control-Request-Headers": "content-type,x-server-secret"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 204
        assert r.headers.get("Access-Control-Allow-Origin") == "*"
        assert "X-Server-Secret" in r.headers.get("Access-Control-Allow-Headers", "")   # 预检放行 secret 头
        assert "POST" in r.headers.get("Access-Control-Allow-Methods", "")


def test_make_server_accepts_non_local_with_tls_paths(tmp_path):
    # TLS 路径加载失败（无证书文件）⇒ ssl 层 raise 而非绑定防线 raise——证明分支可达
    from ssl import SSLError
    with pytest.raises((SSLError, OSError, FileNotFoundError)):
        make_server(probes_root=tmp_path, db_path=tmp_path / "m.db",
                    secret=SECRET, host="0.0.0.0",
                    tls_cert=str(tmp_path / "no.pem"), tls_key=str(tmp_path / "no.key"))

# ---------- D98：贷款负债账本端点（B070 二期——kernel.loan 复用 ⛔ 第二套口径） ----------


def test_loan_borrow_200(srv_url):
    from decimal import Decimal as D
    code, obj = _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "500000"})
    assert code == 200
    assert obj["loan_principal"] == str(D("500000"))          # D98：负债账本（D39 Decimal→str）
    assert obj["interest_accrued"] == str(D("0"))


def test_loan_borrow_over_limit_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "1000001"})
    assert code == 400 and "额度" in obj["error"]             # D97：累计额度显式拒绝


def test_loan_repay_interest_first_200(srv_url):
    from decimal import Decimal as D
    _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    code, obj = _post(srv_url + "/season/S2026Q1/loan/repay", {"amount": "600"})
    assert code == 200
    assert obj["loan_principal"] == str(D("999400"))          # 无计息 → 还款全还本金


def test_loan_amount_missing_400(srv_url):
    code, _ = _post(srv_url + "/season/S2026Q1/loan/borrow", {})
    assert code == 400


def test_loan_borrow_401(srv_url):
    # D191（B183 恢复先玩后注册）：游客臂——pid 缺省 = mvp 演示账户免鉴权 200；
    # 显式玩家零凭证仍 401（后注册鉴权面 ⛔ 全局裸奔）。
    code, _ = _post(srv_url + "/season/S2026Q1/loan/borrow",
                    {"amount": "1"}, secret="")
    assert code == 200                                     # 游客臂（D191）：先玩
    code, _ = _post(srv_url + "/season/S2026Q1/loan/borrow",
                    {"amount": "1", "player_id": "alice"}, secret="")
    assert code == 401


def test_loan_settle_accrual_200(srv_url):
    """D98：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——⛔ body 传利息）。
    D249/MK-04：本 fixture 盲 ts 非日期形（B158 同族）⇒ 无窗锚 ⛔ 计息——0 诚实
    缺省（窗口计提正面 Coverage = G145 e2e/日期形 fixture）。"""
    from decimal import Decimal as D
    _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    code, obj = _post(srv_url + "/season/S2026Q1/settle",
                      {"client_claim": {"sharpe": 1.0, "cum_ret": 0.05, "max_dd": -0.08}})
    assert code == 200 and obj["loan"] is not None
    assert D(obj["loan"]["interest_accrued"]) == D("0")     # D249/MK-04：盲 ts 非日期形 ⇒ 无窗锚 ⛔ 计息

def test_loan_get_200(srv_url):
    """D100：GET /loan 状态读端点（⛔ secret——快照同款公开语义——B072 前端面板数据源）。"""
    _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "700000"})
    code, obj = _get(srv_url + "/season/S2026Q1/loan")
    assert code == 200
    assert obj["loan_principal"] == "700000"                  # D39 Decimal→str 精度语义
    assert obj["season_id"] == "S2026Q1"


def test_loan_get_default_200(srv_url):
    """D100：无行返回零贷默认（前端面板首载展示零贷——⛔ 404 复杂化——D100 裁决）。"""
    code, obj = _get(srv_url + "/season/S2026Q1/loan")
    assert code == 200
    assert obj["loan_principal"] == "0" and obj["interest_accrued"] == "0"
    assert obj["daily_rate"] == "0.0005" and obj["updated_at"] is None

@pytest.fixture()
def srv_db(tmp_path):
    """D102：srv_url + db_path 暴露（强平触发态测试基建——直改 DB 构造触发态——
    ⛔ API 无法构造亏损路径（无交易端点——positions 空态 nav = cash））。"""
    _write_probes(tmp_path)
    st = _live_store(tmp_path)
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "api_models.db",
                      secret=SECRET, live_store=st)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield {"url": f"http://127.0.0.1:{srv.server_address[1]}",
           "db": tmp_path / "api_models.db"}
    srv.shutdown()


@pytest.fixture()
def srv_ext(tmp_path):
    """D104：extended store（3000001 追加 01-08 bar @13.0——挂单 advance 成交链
    推进目标）+ db_path 暴露——⛔ rank 用例走默认 fixture 零影响。"""
    _write_probes(tmp_path)
    st = _live_store(tmp_path, extended=True)
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "api_models.db",
                      secret=SECRET, live_store=st)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield {"url": f"http://127.0.0.1:{srv.server_address[1]}",
           "db": tmp_path / "api_models.db"}
    srv.shutdown()


@pytest.fixture()
def srv_liq(tmp_path):
    """D104：强平 auto_repay=False 配置注入（liq_config_path tmp——⛔ 全局副作用——
    D101 config_path 先例——用户拍板「做成开关」的关闭态证人）。"""
    _write_probes(tmp_path)
    st = _live_store(tmp_path)
    cfg = tmp_path / "liq.json"
    cfg.write_text(json.dumps({"auto_repay": False}), encoding="utf-8")
    srv = make_server(probes_root=tmp_path, db_path=tmp_path / "api_models.db",
                      secret=SECRET, live_store=st, liq_config_path=cfg)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield {"url": f"http://127.0.0.1:{srv.server_address[1]}",
           "db": tmp_path / "api_models.db"}
    srv.shutdown()


def test_account_get_default_200(srv_url):
    """D102：GET /account 读端点（无行 = 默认初始态 cash 100 万/loan 零——D102 裁决）。"""
    from decimal import Decimal as D
    code, obj = _get(srv_url + "/season/S2026Q1/account")
    assert code == 200
    assert obj["cash"] == "1000000"                       # 默认初始态（AccountState 默认）
    assert obj["loan_principal"] == "0"
    assert D(obj["nav"]) == D("1000000")                  # nav 走 money() 精度（D20——尾零）
    assert obj["positions"] == []


def test_loan_borrow_cash_linkage_200(srv_url):
    """D102：borrow cash 真联动（D98 cash 占位 bypass 收缩注记兑现——D102 真联动）。"""
    from decimal import Decimal as D
    code, obj = _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "500000"})
    assert code == 200
    assert obj["cash"] == str(D("1500000"))               # 100 万初始 + 50 万贷款
    code, obj = _get(srv_url + "/season/S2026Q1/account")
    assert obj["cash"] == str(D("1500000"))               # 持久化联动（独立读端点对照）
    assert obj["loan_principal"] == str(D("500000"))


def test_loan_repay_cash_linkage_200(srv_url):
    from decimal import Decimal as D
    _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    code, obj = _post(srv_url + "/season/S2026Q1/loan/repay", {"amount": "600"})
    assert code == 200
    assert obj["cash"] == str(D("1999400"))               # 200 万 - 600（cash 真扣款——D102）


def test_loan_settle_margin_call_200(srv_db):
    """D102：settle 强平检查接线（margin_call True——测试基建直改 DB 构造触发态——
    ⚠ 自动强平执行留交易端点后（D102 注记）——margin_call = 警告字段）。"""
    import sqlite3
    from decimal import Decimal as D
    _post(srv_db["url"] + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    con = sqlite3.connect(str(srv_db["db"]))
    con.execute("UPDATE account_states SET cash='50000' WHERE season_id='S2026Q1'")
    con.commit()
    con.close()
    code, obj = _post(srv_db["url"] + "/season/S2026Q1/settle",
                      {"client_claim": {"sharpe": 1.0, "cum_ret": 0.05, "max_dd": -0.08}})
    assert code == 200
    assert obj["margin_call"] is True                     # ratio ≈ 0.05 < 0.30 强平报警
    assert D(obj["loan"]["interest_accrued"]) == D("0")   # D249/MK-04：盲 ts 非日期形 ⇒ 无窗锚 ⛔ 计息

# ---------- D103：交易端点一期（B075 四期分期——用户拍板：市价单 MVP + 信号日次日 open 口径） ----------


def test_trade_buy_200(srv_url):
    """D103：市价买入——成交价 = 信号日次日 bar open（G019 前视防线——用户拍板口径）；
    T+1 锚持久化（last_trade_date 落库——跨请求 bought_today 锁定可见）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 200
    assert obj["exec_date"] == "2026-01-06"               # G019：t 收盘后下单 → t+1 成交
    assert obj["fills"][0]["price"] == "11.00"            # 次日 bar open（fixture O=H=L=C）
    assert obj["fills"][0]["qty"] == 100
    assert obj["fills"][0]["costs_total"] == "5.01"       # 佣金 5 下限（G012）+ 过户 0.01
    assert obj["cash"] == "998894.99"                     # 100 万 − 1100 − 5.01
    assert obj["nav"] == "999994.99"                      # cash + 100 × close 11.0（D20）
    assert obj["positions"][0]["qty"] == 100
    assert obj["positions"][0]["avail_qty"] == 0          # T+1 锁定（bought_today=100）
    assert obj["rejects"] == []


def test_trade_sell_t1_restrict(srv_url):
    """D103：当日买入即卖 → T1_RESTRICT（G015——T+1 锚跨请求持久化验证：buy 落
    last_trade_date → sell 加载后不解锁 → avail=0）。"""
    _post(srv_url + "/season/S2026Q1/trade/buy",
          {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    code, obj = _post(srv_url + "/season/S2026Q1/trade/sell",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 200 and obj["fills"] == []
    assert obj["rejects"][0]["reason"] == "T1_RESTRICT"
    assert obj["cash"] == "998894.99"                     # 拒绝路径 cash 不变


def test_trade_sell_next_day_200(srv_url):
    """D103：次日卖出成功（信号 t+1 → 成交 t+2——T+1 解锁跨请求生效——清仓回款精算）。"""
    _post(srv_url + "/season/S2026Q1/trade/buy",
          {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    code, obj = _post(srv_url + "/season/S2026Q1/trade/sell",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-06"})
    assert code == 200
    assert obj["exec_date"] == "2026-01-07"
    assert obj["fills"][0]["price"] == "12.00"
    assert obj["fills"][0]["costs_total"] == "5.61"       # 佣金 5 + 印花 0.60（G013）+ 过户 0.01
    assert obj["cash"] == "1000089.38"                    # 998894.99 + 1200 − 5.61
    assert obj["positions"][0]["qty"] == 0


def test_trade_no_next_bar_400(srv_url):
    """D103：信号日 = 最新日 → 无次日 bar → 400 显式拒绝（⛔ 拿最新 bar close 充成交价——前视禁区）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-07"})
    assert code == 400 and "次日" in obj["error"]


def test_trade_unknown_symbol_400(srv_url):
    """B197/F3：查无此标的 → 400 人话分臂（「查无行情数据」——⛔ 「无次日 bar」黑话糊脸）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "FAKE999", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 400 and "查无行情" in obj["error"]


def test_trade_bad_date_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "20260105"})
    assert code == 400 and "trade_date" in obj["error"]


def test_trade_insufficient_cash(srv_db):
    """D103：现金不足 → INSUFFICIENT_CASH（直改 DB cash=50 构造约束态——B074 srv_db 先例）。"""
    import sqlite3
    _post(srv_db["url"] + "/season/S2026Q1/trade/buy",
          {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})   # 建行
    con = sqlite3.connect(str(srv_db["db"]))
    con.execute("UPDATE account_states SET cash='50' WHERE season_id='S2026Q1'")
    con.commit()
    con.close()
    code, obj = _post(srv_db["url"] + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 200 and obj["fills"] == []
    assert obj["rejects"][0]["reason"] == "INSUFFICIENT_CASH"
    assert obj["cash"] == "50"                            # 拒绝路径不扣款


def test_trade_lot_size_reject(srv_url):
    """D103：非最小单位整数倍 → LOT_SIZE（150 % 100 ≠ 0——G015 制度检查）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 150, "trade_date": "2026-01-05"})
    assert code == 200 and obj["fills"] == []
    assert obj["rejects"][0]["reason"] == "LOT_SIZE"


def test_trade_secret_401(srv_url):
    # D191（B183 恢复先玩后注册）：游客臂——pid 缺省 = mvp 演示账户免鉴权 200；
    # 显式玩家零凭证仍 401（写端点鉴权防线——loan 分支同款）。
    code, _ = _post(srv_url + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"},
                    secret="")
    assert code == 200                                     # 游客臂（D191）：先玩
    code, _ = _post(srv_url + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
                     "player_id": "alice"}, secret="")
    assert code == 401                                     # 显式玩家写面鉴权防线

# ---------- D104：交易端点二期（B076——限价/挂单 pending_orders + 完整强平自动变现） ----------


def test_trade_limit_gtc_pending_200(srv_url):
    """D104：LIMIT GTC 买单未触发（01-06 low 11 > 10.50）→ 挂单持久化（pending 响应可见）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
                       "type": "LIMIT", "tif": "GTC", "limit_price": "10.50"})
    assert code == 200 and obj["fills"] == []
    assert obj["pending"][0]["type"] == "LIMIT"
    assert obj["pending"][0]["limit_price"] == "10.50"
    assert obj["pending"][0]["tif"] == "GTC"
    assert obj["cash"] == "1000000"                       # 未成交现金不动


def test_trade_pending_persist_account(srv_url):
    """D104：挂单跨请求持久化（trade 挂 → 独立 GET /account 对照读——pending_orders 字段）。"""
    _post(srv_url + "/season/S2026Q1/trade/buy",
          {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
           "type": "LIMIT", "tif": "GTC", "limit_price": "10.50"})
    code, obj = _get(srv_url + "/season/S2026Q1/account")
    assert code == 200
    assert obj["pending_orders"][0]["type"] == "LIMIT"
    assert obj["pending_orders"][0]["qty"] == 100


def test_trade_stop_advance_fill_200(srv_url):
    """D104：STOP 买单挂单 → advance 推进触发成交（01-07 high 12 ≥ stop 11.5 →
    max(open 12, sp 11.5) = 12.00——kernel _trigger_price 语义——默认 3 bar 链）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
                       "type": "STOP", "tif": "GTC", "stop_price": "11.50"})
    assert code == 200 and obj["fills"] == []             # 01-06 high 11 < 11.5 未触发
    code, obj = _post(srv_url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07"})
    assert code == 200
    assert obj["fills"][0]["price"] == "12.00"
    assert obj["fills"][0]["qty"] == 100
    assert obj["pending"] == []                           # 成交后挂单清


def test_trade_limit_advance_fill_200(srv_ext):
    """D104：SELL GTC 限价挂单 → advance 推进成交（01-08 high 13 > 12.5 → 以 lp 12.50
    成交——extended fixture 第 4 根 bar——GTC 完整链路）。"""
    _post(srv_ext["url"] + "/season/S2026Q1/trade/buy",
          {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    code, obj = _post(srv_ext["url"] + "/season/S2026Q1/trade/sell",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-06",
                       "type": "LIMIT", "tif": "GTC", "limit_price": "12.50"})
    assert code == 200 and obj["fills"] == []             # 01-07 high 12 < 12.5 未触发
    assert obj["pending"][0]["side"] == "SELL"
    code, obj = _post(srv_ext["url"] + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-08"})
    assert code == 200
    assert obj["fills"][0]["price"] == "12.50"            # SELL 触发 → 以限价成交（G019）
    assert obj["positions"][0]["qty"] == 0


def test_trade_advance_no_pending_200(srv_url):
    """D104：无挂单 advance = 空推进（幂等——无请求语义下挂单面为空）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-06"})
    assert code == 200 and obj["fills"] == [] and obj["pending"] == []


def test_trade_bad_type_400(srv_url):
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
                       "type": "FOO"})
    assert code == 400 and "type" in obj["error"]


def test_trade_limit_missing_price_400(srv_url):
    """D104：LIMIT ⛔ 缺 limit_price（type 语义必填——⛔ 静默 0 价）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05",
                       "type": "LIMIT"})
    assert code == 400 and "limit_price" in obj["error"]


def test_settle_liquidation_200(srv_db):
    """D104：完整强平自动变现（D102 注记兑现——直改 DB 构造触发态——B074 先例）：
    执行价 = live_store 最新 bar close（用户拍板）+ auto_repay 缺省 True（卖券还款专项）。"""
    import sqlite3
    from decimal import Decimal as D
    _post(srv_db["url"] + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    con = sqlite3.connect(str(srv_db["db"]))
    con.execute("UPDATE account_states SET cash=?, positions=?, loan_principal=?"
                " WHERE season_id='S2026Q1'",
                ("40000", json.dumps([{"symbol_id": "3000001", "qty": 100,
                                       "avail_qty": 100, "bought_today": 0,
                                       "cost_basis": "10.00"}]), "150000"))
    con.commit()
    con.close()
    code, obj = _post(srv_db["url"] + "/season/S2026Q1/settle",
                      {"client_claim": {"sharpe": 1.0, "cum_ret": 0.05, "max_dd": -0.08}})
    assert code == 200
    liq = obj["liquidation"]
    assert liq["triggered"] is True                       # ratio ≈ 0.273 < 0.30
    assert liq["sold"][0]["price"] == "12.00"             # 01-07 最新 close（用户拍板口径）
    assert liq["sold"][0]["costs_total"] == "5.61"        # 佣金 5 + 印花 0.60 + 过户 0.01
    assert liq["auto_repay"] is True                      # 缺省（无 config 文件）
    assert liq["repaid"]["amount"] == "1194.39"           # 1200 − 5.61（卖券还款专项）
    assert D(obj["loan"]["loan_principal"]) == D("148805.61")   # 150000 − 1194.39（无窗锚 ⛔ 计息——还款全抵本金 D249/MK-04）
    assert D(obj["loan"]["interest_accrued"]) == D("0")   # 无计息（盲 ts 非日期形——D20 尾零——B074 断言精度先例）
    assert liq["ratio_after"] is not None
    assert obj["margin_call"] is True                     # ratio ≈ 0.269 仍触发——如实暴露


def test_settle_liquidation_no_repay_200(srv_liq):
    """D104：auto_repay=False（用户拍板「做成开关」——config 注入关闭态）——只变现负债不动。"""
    import sqlite3
    from decimal import Decimal as D
    _post(srv_liq["url"] + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    con = sqlite3.connect(str(srv_liq["db"]))
    con.execute("UPDATE account_states SET cash=?, positions=?, loan_principal=?"
                " WHERE season_id='S2026Q1'",
                ("40000", json.dumps([{"symbol_id": "3000001", "qty": 100,
                                       "avail_qty": 100, "bought_today": 0,
                                       "cost_basis": "10.00"}]), "150000"))
    con.commit()
    con.close()
    code, obj = _post(srv_liq["url"] + "/season/S2026Q1/settle",
                      {"client_claim": {"sharpe": 1.0, "cum_ret": 0.05, "max_dd": -0.08}})
    assert code == 200
    liq = obj["liquidation"]
    assert liq["triggered"] is True and liq["auto_repay"] is False
    assert liq["repaid"] is None                          # 只变现负债不动
    assert liq["sold"][0]["price"] == "12.00"
    assert D(obj["loan"]["loan_principal"]) == D("150000")   # ⛔ 未自动还贷
    assert D(obj["loan"]["interest_accrued"]) == D("0")      # D249/MK-04：盲 ts 非日期形 ⇒ 无窗锚 ⛔ 计息

def test_check_13_trade_cost_drag():
    """D105：关 13 机检（交易成本侵蚀——B077 三期——D99 关 12 先例照抄——证人归域
    B071 先例：交易机检归 api 域）。"""
    from decimal import Decimal as D
    from levels.checks import check_13_trade_cost_drag
    ok = check_13_trade_cost_drag(turnover="1000000", costs="1500")
    assert ok.passed is True and ok.level == 13         # ratio 0.0015 ≤ 0.02 健康
    bad = check_13_trade_cost_drag(turnover="20000", costs="1000")
    assert bad.passed is False                          # ratio 0.05 > 0.02 成本侵蚀报警
    # 独立对照（⛔ import kernel.fees 同错——双实现语义一致——手算 1000/20000 = 0.05）
    assert D("1000") / D("20000") > D("0.02")
    # threshold 显式传参（教学面数值显式 ⛔ 魔法数）
    strict = check_13_trade_cost_drag(turnover="1000000", costs="1500",
                                      threshold="0.001")
    assert strict.passed is False                       # 0.0015 > 0.001 ⇒ 报警
    # turnover ≤ 0 ⇒ raise（⛔ 静默除零/假装通过——D97 borrow 同族显式拒绝）
    with pytest.raises(ValueError):
        check_13_trade_cost_drag(turnover="0", costs="100")

def test_account_margin_ratio_200(srv_url):
    """D106：GET /account margin_ratio 字段（服务端权威——前端 ⛔ 重算净值口径——
    D100 强平仪表假接线注记兑现基础——负债 0 ⇒ None（D97 语义）。"""
    from decimal import Decimal as D
    code, obj = _get(srv_url + "/season/S2026Q1/account")
    assert code == 200 and obj["margin_ratio"] is None       # 无负债 ⇒ None
    _post(srv_url + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    code, obj = _get(srv_url + "/season/S2026Q1/account")
    assert code == 200
    assert D(obj["margin_ratio"]) == D("2.00")               # nav 200 万/负债 100 万（D20 尾零）

# ---------- D110：IOC/FOK 订单类型白名单兑现（B081——D104 注记——kernel TIF 语义全支持） ----------


def test_trade_fok_reject(srv_url):
    """D110：FOK 语义（全额成交或全部取消——G018 参与率 cap 切割 ⇒ NOT_FOK reject——
    kernel matching FOK 分支语义端点实证）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 2000, "trade_date": "2026-01-05",
                       "tif": "FOK"})
    assert code == 200 and obj["fills"] == []
    assert obj["rejects"][0]["reason"] == "NOT_FOK"       # filled 1000 < qty 2000 ⇒ 全单取消
    assert obj["cash"] == "1000000"                       # 拒绝路径不扣款


def test_trade_ioc_partial(srv_url):
    """D110：IOC 语义（立即成交剩余取消——可成交部分立即成交 + NOT_IOC_REMAINDER——
    kernel matching IOC 分支语义端点实证）。"""
    code, obj = _post(srv_url + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 2000, "trade_date": "2026-01-05",
                       "tif": "IOC"})
    assert code == 200
    assert obj["fills"][0]["qty"] == 1000                 # cap = int(0.10 × 10000) = 1000
    assert obj["fills"][0]["price"] == "11.00"
    assert obj["fills"][0]["costs_total"] == "5.11"       # 佣金 5 下限 + 过户 0.11
    assert obj["rejects"][0]["reason"] == "NOT_IOC_REMAINDER"   # 剩余 1000 取消
    assert obj["cash"] == "988994.89"                     # 100 万 − 11000 − 5.11
    assert obj["nav"] == "999994.89"                      # cash + 1000 × close 11.0（D20）
    assert obj["positions"][0]["avail_qty"] == 0          # T+1 锁定（bought_today=1000）