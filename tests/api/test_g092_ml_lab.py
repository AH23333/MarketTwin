# tests/api/test_g092_ml_lab.py —— G092 T2 Pyodide 档服务端面
# （B179——docs/07 §一 T2/I4 + §六；D168 数据面/D164 metrics 单源/G036 记账）。
# 判据：① dataset 端点（公开读面 ⛔ secret）：全格行 + 金丝雀 f_aux_07 = t→t+1 段收益
# permille 手算对拍（末 ts None 诚实缺省）+ columns 契约；② experiment 端点：
# 干净 code + 信号 weights ⇒ 服务端权威重跑 metrics = 手算独立路径全等（纯 Python
# ⛔ numpy——D164 单源零漂移）+ eval 窗切片对拍 + 记账 N 递增（G036 ⛔ 重置）+
# 账行对拍（strategy_hash = sha256(code)、split=PURGED_EMBARGO、train/valid 窗分记）；
# ③ 泄漏静态扫描拒面（shift(-k)/lead/rolling(center=True)/金丝雀静态引用/语法坏——
# 命中 ⇒ 400 且 ⛔ 记账——成绩作废语义）；④ weights 校验拒面（域外 ts/sym 走私、
# w 越界、重复 (ts,sym)、单 ts 杠杆、空信号、eval 窗坏）；⑤ 确定性（I2 同参两次
# metrics 全等）；⑥ 边界分类：401（缺/错 secret）/404（缺 SYNTH 快照/未知路由）/
# 503（缺格快照——D71 归一）。
# 变异候选：扫描旁路（漏 shift(-1)）⇒ 泄漏臂红；记账旁路（N 不递增）⇒ G036 臂红；
# eval 切片 off-by-one ⇒ 窗口臂红；金丝雀缺席/错值 ⇒ 数据集臂红；px 构造第二份
# ⇒ 单源臂红（metrics 手算对拍兜底）。
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal

import pytest

from api.ml_lab import scan_code_leaks
from api.server import make_server

SECRET = "witness-secret-B179"

# 手算 fixture（G077 同款盘面——3 symbol × 6 bar 完整格）
_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}
_TSS = ["T01", "T02", "T03", "T04", "T05", "T06"]

CLEAN_CODE = "import numpy as np\ncoef = np.array([1.0, 2.0])\nRESULT_JSON = 'ok'\n"
# 段收益（T02 收盘仓 FAKE01 吃 T02→T03 段 102/101 − 1 = 1/101；其余段空仓 0）
_W = [{"ts": "T02", "sym": "FAKE01", "w": 1.0}]
_FULL_RETURNS = [0.0, 1.0 / 101, 0.0, 0.0, 0.0]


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
    """SYNTH 快照 + 显式试验账本路径工厂（G077 同款——证人 tmp 零外部依赖）。"""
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
        srv_ = make_server(probes_root=probes, db_path=base / "g092.db",
                           secret=SECRET, experiments_path=exp_path)
        made.append(srv_)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}", exp_path

    yield _make
    for s in made:
        s.shutdown()


def _req(base: str, method: str, path: str, body: "dict | None" = None,
         secret: "str | None" = SECRET):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(base: str, path: str):
    req = urllib.request.Request(base + path, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# ---------- ① 扫描器单元（干净/泄漏双臂——纯函数直测） ----------

def test_g092_scan_clean_and_leaks():
    assert scan_code_leaks(CLEAN_CODE) is None
    assert scan_code_leaks("import pandas as pd\nx = df['c'].shift(1)\n") is None      # 正向 shift 合法
    assert scan_code_leaks("import pandas as pd\nx = df['c'].shift(0)\n") is None
    assert scan_code_leaks("import pandas as pd\nx = df['c'].rolling(3).mean()\n") is None
    assert "shift" in scan_code_leaks("import pandas as pd\nx = df['c'].shift(-1)\n")
    assert "lead" in scan_code_leaks("x = lead(y)\n")
    assert "center" in scan_code_leaks(
        "import pandas as pd\nx = df['c'].rolling(3, center=True).mean()\n")
    assert "f_aux_07" in scan_code_leaks("col = 'f_aux_07'\nuse = df[col]\n")
    assert "语法错误" in scan_code_leaks("def broken(:\n")
    assert scan_code_leaks("") is not None                                    # 空源码拒
    assert scan_code_leaks("x = 1\n" * 40000) is not None                     # 超长拒


# ---------- ② dataset 端点：全格行 + 金丝雀手算对拍 ----------

def test_g092_dataset_canary(srv_factory):
    url, _ = srv_factory()
    s, ds = _get(url, "/season/S2026Q1/ml/dataset")
    assert s == 200                                                    # 公开读面 ⛔ secret
    assert ds["season_id"] == "S2026Q1"
    assert ds["n_ts"] == 6 and ds["n_symbols"] == 3
    assert ds["window"] == "SYNTH:T01..T06"
    assert ds["columns"] == ["ts", "symbol_id", "close", "volume", "f_aux_07"]
    assert len(ds["rows"]) == 18                                       # 6 ts × 3 sym 全格
    by = {(r["ts"], r["symbol_id"]): r for r in ds["rows"]}
    # 金丝雀手算对拍：f_aux_07[t] = (close[t+1]/close[t] − 1) × 1000（permille round 6）
    for j, (sym, vals) in enumerate(sorted(_PX.items())):
        for i in range(5):
            expect = round((vals[i + 1] / vals[i] - 1.0) * 1000.0, 6)
            assert by[(f"T{i + 1:02d}", sym)]["f_aux_07"] == pytest.approx(expect)
        assert by[("T06", sym)]["f_aux_07"] is None                    # 末 ts 无 t+1 ⇒ 诚实缺省
    assert by[("T01", "FAKE01")]["close"] == 100 and by[("T01", "FAKE01")]["volume"] == 1000
    # 拒面：坏 sid 400 / 缺快照 404 / 缺格 503（D71 归一）/ 未知路由 404
    assert _get(url, "/season/bad/ml/dataset")[0] == 400
    url_nosynth, _ = srv_factory(with_synth=False)
    assert _get(url_nosynth, "/season/S2026Q1/ml/dataset")[0] == 404
    url_gap, _ = srv_factory(gap=True)
    assert _get(url_gap, "/season/S2026Q1/ml/dataset")[0] == 503
    assert _get(url, "/season/S2026Q1/ml/nonexist")[0] == 404


# ---------- ③ experiment 端到端：重跑手算对拍 + 记账 + 账行 ----------

def test_g092_experiment_happy_and_ledger(srv_factory):
    url, exp_path = srv_factory()
    s, r = _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W})
    assert s == 200
    assert set(r) == {"season_id", "experiment_N", "metrics",
                      "n_ts", "n_symbols", "window", "eval_window"}
    assert r["season_id"] == "S2026Q1" and r["experiment_N"] == 1
    assert r["n_ts"] == 6 and r["n_symbols"] == 3
    assert r["window"] == "SYNTH:T01..T06"
    assert r["eval_window"] == "SYNTH:T01..T06"                        # 缺省 = 全窗（T1 同口径）
    hm = _hand_metrics(_FULL_RETURNS)
    assert r["metrics"] == {"sharpe": str(hm["sharpe"]),
                            "cum_ret": str(hm["cum_ret"]),
                            "max_dd": str(hm["max_dd"])}               # D164 单源全等
    # 同参再跑 ⇒ N 递增（G036 ⛔ 重置）+ I2 确定性（metrics 全等）
    s, r2 = _req(url, "POST", "/season/S2026Q1/ml/experiment",
                 {"code": CLEAN_CODE, "weights": _W})
    assert s == 200 and r2["experiment_N"] == 2
    assert r2["metrics"] == r["metrics"]
    # 异信号 ⇒ N 递增
    s, r3 = _req(url, "POST", "/season/S2026Q1/ml/experiment",
                 {"code": CLEAN_CODE,
                  "weights": [{"ts": "T03", "sym": "FAKE03", "w": 1.0}]})
    assert s == 200 and r3["experiment_N"] == 3
    # 账行对拍：strategy_hash = sha256(code)（源码面）；split 唯一合法（D28）
    import hashlib
    con = sqlite3.connect(str(exp_path))
    rows = con.execute("SELECT account_id, season_id, strategy_hash, params_hash,"
                       " train_window, valid_window, split, metrics FROM experiments"
                       " ORDER BY id").fetchall()
    con.close()
    assert len(rows) == 3
    assert {x[0] for x in rows} == {"mvp-player"}
    assert {x[1] for x in rows} == {"S2026Q1"}
    assert rows[0][2] == hashlib.sha256(CLEAN_CODE.encode()).hexdigest()
    assert rows[0][3] != rows[2][3]                                    # 信号面异 ⇒ params_hash 异
    assert rows[0][4] == rows[0][5] == "SYNTH:T01..T06"                # 缺省全窗 = 双窗同面
    assert {x[6] for x in rows} == {"PURGED_EMBARGO"}
    assert json.loads(rows[0][7]) == r["metrics"]                      # 落账 == 响应


# ---------- ④ eval 窗切片：metrics 只取窗内段收益（purged 验证面） ----------

def test_g092_eval_window_slice(srv_factory):
    url, _ = srv_factory()
    s, r = _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W,
                 "eval_from": "T02", "eval_to": "T04"})
    assert s == 200
    assert r["eval_window"] == "SYNTH:T02..T04"
    assert r["window"] == "SYNTH:T01..T06"                             # 数据窗不变
    hm = _hand_metrics([1.0 / 101, 0.0])                               # 段 T02→T03、T03→T04
    assert r["metrics"] == {"sharpe": str(hm["sharpe"]),
                            "cum_ret": str(hm["cum_ret"]),
                            "max_dd": str(hm["max_dd"])}


# ---------- ⑤ 泄漏拒面：命中 ⇒ 400 且 ⛔ 记账（成绩作废语义） ----------

def test_g092_leak_codes_rejected_no_ledger(srv_factory):
    url, exp_path = srv_factory()
    leaks = [
        "import pandas as pd\nx = df['c'].shift(-1)\n",
        "x = lead(y)\n",
        "import pandas as pd\nx = df['c'].rolling(3, center=True).mean()\n",
        "col = 'f_aux_07'\nuse = df[col]\n",
        "def broken(:\n",
    ]
    for code in leaks:
        s, r = _req(url, "POST", "/season/S2026Q1/ml/experiment",
                    {"code": code, "weights": _W})
        assert s == 400, code
        assert "error" in r
    con = sqlite3.connect(str(exp_path))
    # 账本表随首条 record 懒建——表缺席 = 零账行（作废语义同判）
    has = con.execute("SELECT COUNT(*) FROM sqlite_master"
                      " WHERE type='table' AND name='experiments'").fetchone()[0]
    n = con.execute("SELECT COUNT(*) FROM experiments").fetchone()[0] if has else 0
    con.close()
    assert n == 0                                                      # ⛔ 记账（作废语义）


# ---------- ⑥ weights 校验拒面（走私/越界/重复/杠杆/空/坏窗） ----------

def test_g092_weights_validation(srv_factory):
    url, _ = srv_factory()
    bad_bodies = [
        {"code": CLEAN_CODE, "weights": []},                                          # 空信号
        {"code": CLEAN_CODE, "weights": [{"ts": "T99", "sym": "FAKE01", "w": 1.0}]},  # ts 域外走私
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "NOPE", "w": 1.0}]},    # sym 域外走私
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01", "w": 1.5}]},  # w > 1
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01", "w": -0.1}]},  # w < 0
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01", "w": "1"}]},   # w 非数值
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01", "w": 1.0},
                                         {"ts": "T01", "sym": "FAKE01", "w": 0.5}]},   # 重复 (ts,sym)
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01", "w": 1.0},
                                         {"ts": "T01", "sym": "FAKE02", "w": 0.5}]},   # 单 ts 杠杆（和 > 1）
        {"code": CLEAN_CODE, "weights": [{"ts": "T01", "sym": "FAKE01"}]},             # 缺 w 键
        {"code": CLEAN_CODE, "weights": "not-a-list"},                                 # 结构坏
        {"code": CLEAN_CODE, "weights": _W, "eval_from": "T02"},                       # eval 窗不成对
        {"code": CLEAN_CODE, "weights": _W, "eval_from": "T99", "eval_to": "T04"},     # eval 端点域外
        {"code": CLEAN_CODE, "weights": _W, "eval_from": "T03", "eval_to": "T03"},     # eval 窗过窄
    ]
    for body in bad_bodies:
        s, _ = _req(url, "POST", "/season/S2026Q1/ml/experiment", body)
        assert s == 400, body
    # 缺键 body 拒
    assert _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE})[0] == 400
    assert _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"weights": _W})[0] == 400


# ---------- ⑦ 边界分类：401/404/503/400 ----------

def test_g092_errors(srv_factory):
    url, _ = srv_factory()
    # 401：缺 secret / 错 secret（写面——实验提交记账）
    assert _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W}, secret=None)[0] == 401
    assert _req(url, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W}, secret="wrong")[0] == 401
    # 400：坏 sid
    assert _req(url, "POST", "/season/bad/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W})[0] == 400
    # 404：缺 SYNTH 快照 / 未知路由
    url_nosynth, _ = srv_factory(with_synth=False)
    assert _req(url_nosynth, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W})[0] == 404
    assert _req(url, "POST", "/season/S2026Q1/ml/nonexist",
                {"code": CLEAN_CODE, "weights": _W})[0] == 404
    # 503：缺格快照（数据面归一——D71 同族）
    url_gap, _ = srv_factory(gap=True)
    assert _req(url_gap, "POST", "/season/S2026Q1/ml/experiment",
                {"code": CLEAN_CODE, "weights": _W})[0] == 503
