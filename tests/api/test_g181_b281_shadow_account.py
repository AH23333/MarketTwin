# tests/api/test_g181_b281_shadow_account.py —— G181
# B281/D285（C26④ 刀二·方案 A 拍板）：LIVE 影子账户·游戏日同步——注册策略挂
# 「上场影子」：评估窗 = [live_scan 窗起, min(窗末, 玩家游戏日)]（游戏日 =
# account_states.last_action_date 单源——'' = 首动作前）；推进/交易 ⇒ 影子
# 多走一天（W10 推进可见变化兑现）；读时重算 ⛔ 增量状态（rank D83 同构）；
# 游戏日超窗末 ⇒ 封口窗末（note 诚实披露）。
# LIVE 缺格物化 = LIVE 物化层（_live_materialize——B282/D286 三面共用；B281
# 时影子私有）：停牌/缺行/非正价日
# 按前收盘补格（0 收益段——无假信号）+ 窗首日无价标的剔除（诚实计数入
# note）——生产 LIVE 盘 517 标的全部 <25 行（停牌 = 缺行非标志行）实锤
# D284 ④ 为此而设。
# ⛔ 记账（ExperimentLedger 零涉）/⛔ 成绩/⛔ 折算（GP-02 a 不做）。
# 端点三件：POST /season/{sid}/shadow（注册/换树覆写——闸 _auth_write +
# RUNNING + _joined）+ POST /season/{sid}/shadow/unregister（幂等撤销）+
# GET /season/{sid}/shadow[/{pid}]（公开读面 account 同款 D173 路径形）。
# 判据五臂：① 注册+演化 happy（pending → 推进窗口伸长 → 窗末封口 → 换树
#   覆写 → 撤销幂等）② 物化层锚（缺格前收补格对拍 + 晚起标的剔除注记）
# ③ 禁地面（ledger 零触碰 + 源级负锚 + 「保留战绩」许诺 ⛔ 复辟）
# ④ 契约锁（ShadowAccount 字段形 + 生成 TS + 前端视图型——WIRE_MODELS 22
#   计数主人 = G008 ⛔ 重复计数断言）⑤ js 产物 local 臂（缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA 影子写 experiments
# 行 ⇒ ③ledger 红；MB 缺格直喂 ⛔ 物化（删 _live_materialize 调用）⇒
# ②ok 臂红（absent/缺格）；MC 游戏日不封窗（end = game_day 越窗末）⇒
# ①窗末封口红；MD 换树 INSERT ⛔ REPLACE（双行/旧树滞留）⇒ ①dsl_json 红。
import datetime as dt
import hashlib
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from contracts import models as C
from experiment.runner import run_backtest

SECRET = "witness-secret-B281"

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
LABJS = ROOT / "apps" / "web" / "panels-lab.js"

_TREE = {"op": "top_k",
         "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
         "params": {"k": 1, "rebalance_period": 1}}
_TREE2 = {"op": "top_k",
          "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 2}}],
          "params": {"k": 1, "rebalance_period": 2}}

_LIVE_TS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]

# ① 干净盘：两标的全 5 日（无缺格——演化臂主面）
_SPEC1 = {"600100": (0, [8.0, 8.3, 8.1, 8.5, 8.8]),
          "600200": (0, [12.0, 11.7, 12.3, 12.1, 12.6])}
# ② 物化盘：600300 末日缺行（停牌缺格）+ 600400 晚起（首日无价 ⇒ 剔除）
_SPEC2 = {"600100": (0, [8.0, 8.3, 8.1, 8.5, 8.8]),
          "600200": (0, [12.0, 11.7, 12.3, 12.1, 12.6]),
          "600300": (0, [5.0, 5.1, 5.3, 5.2]),
          "600400": (2, [9.0, 9.1, 9.2])}


def _live_rows(spec):
    """spec = {symbol: (start_idx, [closes])}——start_idx = 首行 ts 下标（晚起 >0）。
    G180 fixture 同款行形（Store.upsert_bars 直喂）。"""
    rows = []
    for s, (start, closes) in sorted(spec.items()):
        for i, c in enumerate(closes):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=s,
                             ts=_LIVE_TS[start + i],
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=9000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"),
                             source_id="witness", as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    return rows


@pytest.fixture()
def srv_factory(tmp_path):
    """影子盘工厂（live_scan + live_store 两件即备——SYNTH/BLIND ⛔ 影子面依赖；
    每 _make 独立子目录 ⛔ 串台）。"""
    made = []
    seq = [0]

    def _make(*, spec=None):
        seq[0] += 1
        base = tmp_path / f"srv{seq[0]}"
        probes = base / "probes"
        tri = probes / "w-shadow"
        tri.mkdir(parents=True, exist_ok=True)
        use_spec = spec if spec is not None else _SPEC1
        (tri / "live_scan.json").write_text(
            json.dumps({"season_id": "S2026Q1",
                        "window": [_LIVE_TS[0], _LIVE_TS[-1]],
                        "symbols": sorted(use_spec)}), encoding="utf-8")
        from store import Store
        live_store = Store(base / "live.duckdb")
        live_store.upsert_bars(_live_rows(use_spec))
        exp_path = base / "exp.sqlite"
        srv_ = make_server(probes_root=probes, db_path=base / "g181.db",
                           secret=SECRET, live_store=live_store,
                           experiments_path=exp_path)
        made.append((srv_, live_store))
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}", exp_path

    yield _make
    for s, st in made:
        s.shutdown()
        if st is not None:
            st.close()


def _post(url, obj, secret=SECRET):
    req = urllib.request.Request(url, data=json.dumps(obj).encode(), method="POST")
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    """公开读面（⛔ secret——account 同款 GET 先例）。"""
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _exp_rows(exp_path):
    """ledger 行数（惰性建库——无回测 = 无文件/无表 = 零行）。"""
    p = Path(exp_path)
    if not p.exists():
        return 0
    con = sqlite3.connect(str(p))
    try:
        return con.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


def _canon(tree):
    return json.dumps(tree, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def _metrics_wire(m):
    return {"sharpe": str(m["sharpe"]), "cum_ret": str(m["cum_ret"]),
            "max_dd": str(m["max_dd"])}


def test_g181_1_register_and_evolution_happy(srv_factory):
    """① 注册+演化 happy：none → pending（游戏日未起）→ 推进窗口伸长 → 窗末
    封口 → 换树覆写 → 撤销幂等；GET 公开读面 + 路径形 + 坏树 400。"""
    url, _ = srv_factory()
    # 初始态：GET 公开读面（无 secret 头）⇒ none（未挂影）
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert code == 200
    assert v["registered"] is False and v["status"] == "none"
    assert v["as_of"] == "" and v["metrics"] is None
    # 注册 ⇒ pending（游戏日未起——注册即挂影）
    code, v = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE})
    assert code == 200
    assert v["registered"] is True and v["status"] == "pending"
    assert "游戏日未起" in v["note"]
    assert json.loads(v["dsl_json"]) == _TREE
    assert v["tree_hash"] == hashlib.sha256(_canon(_TREE).encode("utf-8")).hexdigest()
    _reg_at_1 = v["registered_at"]
    # GET 同形（公开读面 = 注册响应同 view）+ D173 路径形
    code, g = _get(url + "/season/S2026Q1/shadow")
    assert code == 200 and g == v
    code, g2 = _get(url + "/season/S2026Q1/shadow/mvp-player")
    assert code == 200 and g2["player_id"] == "mvp-player" and g2["status"] == "pending"
    # 坏树 400（validate_dsl 先验——B147 同族）
    code, _ = _post(url + "/season/S2026Q1/shadow", {"dsl": {"op": "no-such-op"}})
    assert code == 400
    # 推进一天 ⇒ 窗口伸长（游戏日 2026-01-06——影子多走一天）
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": _LIVE_TS[1]})
    assert code == 200
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert v["status"] == "ok" and v["as_of"] == _LIVE_TS[1]
    assert v["window"] == "LIVE:2026-01-05..2026-01-06"
    assert v["n_ts"] == 2 and v["n_symbols"] == 2
    bars2 = [{"symbol_id": s, "ts": t, "close": c}
             for s, cs in (("600100", [8.0, 8.3]), ("600200", [12.0, 11.7]))
             for t, c in zip(_LIVE_TS[:2], cs)]
    assert v["metrics"] == _metrics_wire(run_backtest(_TREE, bars2)["metrics"])
    # 推进到窗末 ⇒ 全窗（5 ts）——逐日推进（跳日闸 B257/V-02：已知交易日
    # ⛔ 跳过——游标 '' 首跳放行后逐日走）
    for day in _LIVE_TS[2:]:
        code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": day})
        assert code == 200
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert v["window"] == "LIVE:2026-01-05..2026-01-09" and v["n_ts"] == 5
    bars5 = [{"symbol_id": s, "ts": t, "close": c}
             for s, cs in sorted(_SPEC1.items())
             for t, c in zip(_LIVE_TS, cs[1])]
    full_local = _metrics_wire(run_backtest(_TREE, bars5)["metrics"])
    assert v["metrics"] == full_local
    # 窗末封口：数据前沿外推进（2026-01-12 无 bar——跳日闸自然放行，游标照进）
    # ⇒ as_of 前进、窗口封窗末 ⛔ 越界、note 披露封口
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": "2026-01-12"})
    assert code == 200
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert v["as_of"] == "2026-01-12"
    assert v["window"] == "LIVE:2026-01-05..2026-01-09", "窗末封口（cap 窗末）"
    assert "窗末封口" in v["note"]
    assert v["metrics"] == full_local, "封口后读数 = 全窗（窗未变）"
    # 换树覆写（一玩家一影子——dsl_json/tree_hash/registered_at 重置）
    code, v = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE2})
    assert code == 200 and v["registered"] is True
    assert json.loads(v["dsl_json"]) == _TREE2
    assert v["tree_hash"] == hashlib.sha256(_canon(_TREE2).encode("utf-8")).hexdigest()
    assert v["registered_at"] >= _reg_at_1
    # 撤销 ⇒ none（幂等——再撤同形 200 ⛔ 报错）
    code, v = _post(url + "/season/S2026Q1/shadow/unregister", {})
    assert code == 200 and v["registered"] is False and v["status"] == "none"
    assert v["dsl_json"] is None and v["tree_hash"] is None
    code, v2 = _post(url + "/season/S2026Q1/shadow/unregister", {})
    assert code == 200 and v2["status"] == "none", "撤销幂等（再撤 200 none）"


def test_g181_2_materialization_anchor(srv_factory):
    """② 物化层锚：缺格前收补格对拍 + 晚起标的剔除注记（影子私有数据层——
    生产 LIVE 盘停牌 = 缺行实锤 D284 ④ 为此而设）。"""
    url, _ = srv_factory(spec=_SPEC2)
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": _LIVE_TS[-1]})
    assert code == 200
    code, v = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE})
    assert code == 200 and v["status"] == "ok", "缺格盘 ⇒ 物化后 ok（⛔ absent 假缺席）"
    assert v["n_ts"] == 5 and v["n_symbols"] == 3, "晚起标的剔除后 3 标的"
    assert "前收盘补格" in v["note"], "补格注记（口径披露）"
    assert "剔除 1 个" in v["note"] and "600400" in v["note"], "晚起标的剔除注记"
    # 对拍：物化面本地直跑（600300 末日缺行 ⇒ 前收 5.2 补格——0 收益段）
    exp_bars = [{"symbol_id": s, "ts": t, "close": c}
                for s, cs in (("600100", [8.0, 8.3, 8.1, 8.5, 8.8]),
                              ("600200", [12.0, 11.7, 12.3, 12.1, 12.6]),
                              ("600300", [5.0, 5.1, 5.3, 5.2, 5.2]))
                for t, c in zip(_LIVE_TS, cs)]
    assert v["metrics"] == _metrics_wire(run_backtest(_TREE, exp_bars)["metrics"])
    assert v["window"] == "LIVE:2026-01-05..2026-01-09"


def test_g181_3_forbidden_ground_and_negative_anchors(srv_factory):
    """③ 禁地面：全流程后 ledger 零行（影子 ⛔ 记账）+ 源级负锚（影子面
    ⛔ ExperimentLedger/experiments）+ 前端负锚（不折算不进成绩在 +
    「保留战绩」式许诺 ⛔ 复辟——G179 ① 负锚三连同族）。"""
    url, exp_path = srv_factory()
    # 全流程（注册 + 推进 + 现读 + 换树 + 撤销）
    code, _ = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE})
    assert code == 200
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": _LIVE_TS[2]})
    assert code == 200
    code, _ = _get(url + "/season/S2026Q1/shadow")
    assert code == 200
    code, _ = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE2})
    assert code == 200
    code, _ = _post(url + "/season/S2026Q1/shadow/unregister", {})
    assert code == 200
    assert _exp_rows(exp_path) == 0, "影子全流程 ledger 零行（⛔ 记账）"
    # 源级负锚：server.py 影子段（_live_materialize → _load_manual_readings 前）
    # ⛔ ExperimentLedger/experiments 触碰（B282 共用化随动——段名 _shadow→_live）
    srvsrc = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    seg = srvsrc[srvsrc.index("def _live_materialize"):
                 srvsrc.index("def _load_manual_readings")]
    assert "ExperimentLedger" not in seg and "experiments" not in seg, \
        "影子面源级 ⛔ 记账触碰"
    # 前端负锚：影子卡「不折算不进成绩」在 + 「保留战绩」式许诺 ⛔ 复辟
    lab = (SRC / "panels-lab.ts").read_text(encoding="utf-8")
    assert "影子不折算、不进成绩" in lab, "影子卡口径注记（不折算不进成绩）"
    assert "保留战绩" not in lab, "负锚：「随时保留战绩」式许诺 ⛔ 复辟（G179 ①）"


def test_g181_4_wire_contract_lock():
    """④ 契约锁：ShadowAccount 字段形 + 生成 TS 对齐 + 前端视图型
    （ShadowAccountView = 契约名 + View 惯例——BacktestResult→ResultView 同款；
    WIRE_MODELS 22 计数主人 = G008 ⛔ 重复计数断言）。"""
    fields = set(C.ShadowAccount.model_fields)
    assert fields == {"season_id", "player_id", "registered", "status",
                      "dsl_json", "tree_hash", "registered_at", "as_of",
                      "window", "metrics", "n_ts", "n_symbols", "note"}
    ts = (ROOT / "packages" / "contracts" / "generated" / "contracts.ts"
          ).read_text(encoding="utf-8")
    assert "export interface ShadowAccount " in ts
    assert "dsl_json: string | null;" in ts
    assert "metrics: BacktestMetrics | null;" in ts
    types = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "interface ShadowAccountView" in types
    assert "dsl_json: string | null;" in types


@pytest.mark.skipif(not LABJS.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g181_5_js_product_local_arm():
    """⑤ js 产物 local 臂：panels-lab.js 含影子账户卡编译产物（缺场 skip）。"""
    js = LABJS.read_text(encoding="utf-8")
    assert "影子账户（LIVE · 游戏日同步 · 只读对照）" in js, "影子卡标题编译在场"
    assert "挂上/换树（当前编辑器树）" in js, "挂影按钮编译在场"
    assert "撤销影子" in js, "撤影按钮编译在场"
    assert "影子不折算、不进成绩" in js, "口径注记编译在场"
    assert "保留战绩" not in js, "负锚：许诺式编译退场"
