# tests/api/test_g077_dsl_backtest.py —— G077 T1 DSL 回测端到端（B147/D167 二期；D164）
# 判据：POST /season/{sid}/backtest 八键形状（BacktestResult 契约——contracts 双轨 G008；
# B280 +boards 三盘对照只读臂）；
# metrics = 手算独立路径对拍（纯 Python ⛔ numpy——sharpe=mean/sd×√len population、
# cum、max_dd——experiment.metrics 物理单源 D164 数值零漂移）；
# 前视防线：末 bar 价格改动 ⇒ returns[:−1] 逐位不变（w_t 只用 ≤t 收盘——G019）；
# 记账 N（G036）：每 POST 落 Experiment、N 递增 ⛔ 重置；split=PURGED_EMBARGO 强制；
# 拒面：401（缺/错 secret）、400（坏 sid/坏 JSON/缺 dsl/白名单外/超深/I6 键）、
# 404（缺 SYNTH 快照/未知路由）、503（缺格快照——D71 数据面归一）。
# 变异候选：runner 内联 metrics（抄第 5 处）⇒ D164 单源臂红；w_t 吃 t 段收益（前视）
# ⇒ lookahead 臂红；记账旁路（N 不递增）⇒ G036 臂红；validate 后置 ⇒ 400/503 分类臂红。
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal

import pytest

from api.server import make_server
from experiment.runner import run_backtest

SECRET = "witness-secret-B147"

# 手算 fixture（G075 同款盘面——3 symbol × 6 bar 完整格）。
# returns(n=1) 逐 bar top-1 动量链（段收益 = 次段 p_{i+1}/p_i − 1 ⛔ 信号收益混淆）：
# T02 选 FAKE03（信号 +10%）→ 吃 T03 段 −1/11；T03 选 FAKE02 → 吃 T04 段 +1/51；
# T04 选 FAKE03（信号 +20%）→ 吃 T05 段 −1/12；T05 选 FAKE01 → 吃 T06 段 +1/103；
# T01 无候选（空仓 0）。
_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}

_TREE = {"op": "top_k",
         "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
         "params": {"k": 1, "rebalance_period": 1}}
_TREE2 = {"op": "top_k",
          "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
          "params": {"k": 2, "rebalance_period": 1}}       # 异树（k=2——hash 区分臂）
_HAND_RETURNS = [0.0, -1.0 / 11, 1.0 / 51, -1.0 / 12, 1.0 / 103]


def _bars(px=None):
    px = px or _PX
    return [{"board": "SYNTH", "symbol_id": sym, "ts": f"T{i:02d}",
             "open": v, "high": v, "low": v, "close": v,
             "volume": 1000, "adj_factor": 1, "halted": False}
            for sym, vals in sorted(px.items())
            for i, v in enumerate(vals, start=1)]


def _hand_metrics(r):
    """手算独立路径（纯 Python ⛔ numpy——D164 单源数值零漂移对拍臂）。"""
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


@pytest.fixture()
def srv_factory(tmp_path):
    """SYNTH 快照 + 显式试验账本路径工厂（证人 tmp 零外部依赖——⛔ 读 data/ 实物；
    每 _make 独立子目录（同测试多工厂调用 ⛔ 快照串台——B147 咬点）。"""
    made = []
    seq = [0]

    def _make(*, with_synth=True, gap=False):
        seq[0] += 1
        base = tmp_path / f"srv{seq[0]}"
        probes = base / "probes"
        probes.mkdir(parents=True, exist_ok=True)
        if with_synth:
            bars = _bars()
            if gap:
                bars = bars[:-1]                     # 删末行 ⇒ 缺格（503 臂）
            (probes / "w-alpha" / "synth_snapshot.json").parent.mkdir(
                parents=True, exist_ok=True)
            (probes / "w-alpha" / "synth_snapshot.json").write_text(
                json.dumps({"season_id": "S2026Q1", "synth_bars": bars}),
                encoding="utf-8")
        exp_path = base / "exp.sqlite"
        srv_ = make_server(probes_root=probes, db_path=base / "g077.db",
                           secret=SECRET, experiments_path=exp_path)
        made.append(srv_)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}", exp_path

    yield _make
    for s in made:
        s.shutdown()


def _post(url, obj, secret=SECRET, raw=None):
    data = raw if raw is not None else json.dumps(obj).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g077_runner_hand_calc():
    """runner 手算对拍：returns 逐位 + metrics Decimal 全等 + 诊断字段。"""
    res = run_backtest(_TREE, _bars())
    assert res["returns"] == pytest.approx(_HAND_RETURNS, rel=1e-12, abs=1e-15)
    assert res["metrics"] == _hand_metrics(_HAND_RETURNS)
    assert res["n_ts"] == 6 and res["n_symbols"] == 3
    assert res["window"] == ("T01", "T06")


def test_g077_runner_lookahead():
    """前视防线：改末 bar（T06）close ⇒ w_{0..4} 不变 ⇒ returns[:4] 逐位不变；
    仅末段收益变（T06 价进 R[4]）——w_t 只用 ≤t 收盘（G019）。"""
    base = run_backtest(_TREE, _bars())
    px2 = {s: list(v) for s, v in _PX.items()}
    px2["FAKE01"][5] = 200.0                       # T06 close 104 → 200
    alt = run_backtest(_TREE, _bars(px2))
    assert alt["returns"][:4] == pytest.approx(base["returns"][:4], rel=1e-12, abs=1e-15)
    assert alt["returns"][4] != pytest.approx(base["returns"][4])


def test_g077_runner_rejects():
    """数据面前提拒：缺格 / 少于 2 ts / 坏树（白名单外）——ValueError 诚实 raise。"""
    with pytest.raises(ValueError):
        run_backtest(_TREE, _bars()[:-1])          # 缺格
    with pytest.raises(ValueError):
        run_backtest(_TREE, _bars()[:1])           # 仅 1 ts（收益序列空）
    bad = {"op": "future_shift", "args": [{"op": "close"}], "params": {}}
    with pytest.raises(ValueError):
        run_backtest(bad, _bars())


def test_g077_api_happy_and_ledger(srv_factory):
    """端到端：八键形状（B280 +boards）+ metrics 手算全等 + 记账 N 递增（G036
    ⛔ 重置）+ 账行对拍 + 对照臂诚实缺席（本 fixture 无 live_store/盲盘快照）。"""
    url, exp_path = srv_factory()
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    assert set(obj) == {"season_id", "experiment_N", "metrics",
                        "n_ts", "n_symbols", "window", "boards"}
    assert obj["season_id"] == "S2026Q1" and obj["experiment_N"] == 1
    assert obj["n_ts"] == 6 and obj["n_symbols"] == 3
    assert obj["window"] == "SYNTH:T01..T06"
    # B280/C26④ 刀一：boards 三臂在场（本 fixture 无 live_store/盲盘快照 ⇒
    # LIVE/BLIND 诚实缺席 ⛔ 假线；SYNTH 臂 = 主跑复用——metrics 全等单跑语义）
    boards = obj["boards"]
    assert [b["board"] for b in boards] == ["LIVE", "SYNTH", "BLIND"]
    synth_arm = boards[1]
    assert synth_arm["status"] == "ok" and synth_arm["window"] == "SYNTH:T01..T06"
    assert synth_arm["metrics"] == obj["metrics"] and synth_arm["note"] is None
    for absent_arm in (boards[0], boards[2]):
        assert absent_arm["status"] == "absent"
        assert absent_arm["metrics"] is None and absent_arm["note"]
    hm = _hand_metrics(_HAND_RETURNS)
    assert obj["metrics"] == {"sharpe": str(hm["sharpe"]),
                              "cum_ret": str(hm["cum_ret"]),
                              "max_dd": str(hm["max_dd"])}
    code, obj2 = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200 and obj2["experiment_N"] == 2      # 同树再跑 ⇒ N 递增
    code, obj3 = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE2})
    assert code == 200 and obj3["experiment_N"] == 3      # 异树 ⇒ N 递增
    con = sqlite3.connect(str(exp_path))
    rows = con.execute("SELECT account_id, season_id, strategy_hash, params_hash,"
                       " train_window, valid_window, split, metrics FROM experiments"
                       " ORDER BY id").fetchall()
    con.close()
    assert len(rows) == 3
    assert {r[0] for r in rows} == {"mvp-player"}
    assert {r[1] for r in rows} == {"S2026Q1"}
    assert rows[0][2] == rows[1][2] and rows[0][2] != rows[2][2]   # 树 hash：同树等/异树异
    assert rows[0][3] == rows[0][2]                  # params_hash 同源（DSL 无独立超参面）
    assert rows[0][4] == rows[0][5] == "SYNTH:T01..T06"
    assert {r[6] for r in rows} == {"PURGED_EMBARGO"}   # D28 平台唯一合法切分
    stored = json.loads(rows[0][7])
    assert stored == obj["metrics"]                  # 落账 metrics == 响应 metrics


def test_g077_api_determinism(srv_factory):
    """确定性（I2）：同树两次回测 metrics 全等。"""
    url, _ = srv_factory()
    _, a = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    _, b = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert a["metrics"] == b["metrics"]


def test_g077_api_errors(srv_factory):
    """拒面分类：401/400/404/503。"""
    url, _ = srv_factory()
    # 401：缺 secret / 错 secret
    assert _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE},
                 secret=None)[0] == 401
    assert _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE},
                 secret="wrong")[0] == 401
    # 400：坏 sid / 坏 JSON / 缺 dsl / 白名单外 / 超深 / I6 键
    assert _post(url + "/season/bad/backtest", {"dsl": _TREE})[0] == 400
    assert _post(url + "/season/S2026Q1/backtest", None,
                 raw=b"{not-json")[0] == 400
    assert _post(url + "/season/S2026Q1/backtest", {})[0] == 400
    assert _post(url + "/season/S2026Q1/backtest",
                 {"dsl": {"op": "eval", "args": []}})[0] == 400
    deep = {"op": "const", "params": {"v": 1}}
    for _ in range(9):                               # 深度 10 > MAX_DEPTH 8
        deep = {"op": "not", "args": [deep]}
    assert _post(url + "/season/S2026Q1/backtest", {"dsl": deep})[0] == 400
    leak = {"op": "top_k", "args": [{"op": "close"}],
            "params": {"k": 1, "rebalance_period": 1, "seed": 1}}   # I6 + 走私参数
    assert _post(url + "/season/S2026Q1/backtest", {"dsl": leak})[0] == 400
    # 404：缺 SYNTH 快照 / 未知路由
    url_nosynth, _ = srv_factory(with_synth=False)
    assert _post(url_nosynth + "/season/S2026Q1/backtest", {"dsl": _TREE})[0] == 404
    assert _post(url + "/season/S2026Q1/nonexist", {"dsl": _TREE})[0] == 404
    # 503：缺格快照（数据面归一——D71 同族）
    url_gap, _ = srv_factory(gap=True)
    assert _post(url_gap + "/season/S2026Q1/backtest", {"dsl": _TREE})[0] == 503
