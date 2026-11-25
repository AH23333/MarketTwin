# tests/api/test_g180_b280_tri_board_compare.py —— G180
# B280/D284（C26④ 刀一）：T1 回测三盘对照只读卡——同树 LIVE/SYNTH/BLIND 对照臂
# （LIVE/SYNTH/BLIND 策略回测结果并排——只读不给成绩，绕开折算争议（GP-02 a
# 不做）；C26③「同树在 LIVE 窗口对照行」+ BLIND 臂 = C26④ 影子账户的前置展示刀）。
# 读码定性：回测端点（D168/G077）原只回 SYNTH 主跑；三盘数据源三件已备
# （D83 注册口径）：LIVE = live_scan 窗口注册 + live_store 现读（rank 重算同构）、
# SYNTH = synth 快照（主跑 res 复用 ⛔ 二跑）、BLIND = 盲盘快照混淆面
# （_load_snapshot 审计门 I6——树 symbol 无关 ⇒ 混淆面可跑；指标 = 聚合读数
# ⛔ 单标的身份信息——/data/index/BLIND 全池聚合同族）。
# 判据四臂：① 三臂 happy（在场三臂 + SYNTH 臂 == 主跑 metrics 单跑复用 +
#   BLIND/LIVE 臂独立路径对拍 + 记账 N 每 POST +1（臂 ⛔ 记账——一次 POST
#   N=1 非 3））② 诚实缺席与臂隔离（无 live_scan/无快照/脏审计（I6）/无
#   live_store 四面 ⇒ 对应臂 absent + note；主面 200 ⛔ 臂失败；LIVE 缺格 ⇒
#   物化在场 + 补格注记——B282/D286 主跑数据面统一随动（原诚实缺席翻案——
#   共用 _live_materialize 物化层）；
# ③ 契约锁（BacktestBoardArm 模型字段 + BacktestResult.boards + 生成 TS 对齐）；
# ④ 前端卡锚（panels-lab.ts 三盘对照卡 + types.ts 视图型 + 负锚：折算仅否定式
#   出现一次）+ js 产物 local 臂（panels-lab.js——缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA 臂进账本（record 三次）
# ⇒ ①记账红；MB 缺席臂造 0 假读数 ⇒ ②诚实缺席红；MC SYNTH 臂二跑 ⇒ ①复用
#   语义漂移（等值但浪费——锚 window/note 锁形）；MD 卡删「不给成绩」标注 ⇒ ④红。
import datetime as dt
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

SECRET = "witness-secret-B280"

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
LABJS = ROOT / "apps" / "web" / "panels-lab.js"

# ---- 三盘 fixture（三面价格互异 ⇒ 臂读数可区分）----
_TREE = {"op": "top_k",
         "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
         "params": {"k": 1, "rebalance_period": 1}}

_SYNTH_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
             "FAKE02": [50, 49, 51, 52, 50, 53],
             "FAKE03": [10, 11, 10, 12, 11, 13]}
_SYNTH_TS = ["T01", "T02", "T03", "T04", "T05", "T06"]

_BLIND_PX = {"BA0000001": [7.0, 7.4, 7.2, 7.6, 7.9],
             "BA0000002": [3.0, 3.1, 3.3, 3.2, 3.5],
             "BA0000003": [15.0, 14.6, 15.2, 15.5, 15.1]}
_BLIND_TS = ["B-01", "B-02", "B-03", "B-04", "B-05"]

_LIVE_PX = {"600100": [8.0, 8.3, 8.1, 8.5, 8.8],
            "600200": [12.0, 11.7, 12.3, 12.1, 12.6],
            "600300": [5.0, 5.1, 5.3, 5.2, 5.5]}
_LIVE_TS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]


def _synth_bars():
    return [{"board": "SYNTH", "symbol_id": s, "ts": t, "open": c, "high": c,
             "low": c, "close": c, "volume": 1000, "adj_factor": 1, "halted": False}
            for s, cs in sorted(_SYNTH_PX.items())
            for t, c in zip(_SYNTH_TS, cs)]


def _blind_bars():
    return [{"symbol_id": s, "ts": t, "open": c, "high": c, "low": c,
             "close": c, "volume": 800}
            for s, cs in sorted(_BLIND_PX.items())
            for t, c in zip(_BLIND_TS, cs)]


def _live_rows(gap=False):
    rows = []
    for s, cs in sorted(_LIVE_PX.items()):
        for i, (t, c) in enumerate(zip(_LIVE_TS, cs)):
            if gap and s == "600300" and i == len(_LIVE_TS) - 1:
                continue                      # 末格缺 ⇒ 缺格臂
            rows.append(dict(board="LIVE", season_id=None, symbol_id=s, ts=t,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=9000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    return rows


@pytest.fixture()
def srv_factory(tmp_path):
    """三盘全备工厂（诚实缺席臂经旗标裁面——每 _make 独立子目录 ⛔ 串台）。"""
    made = []
    seq = [0]

    def _make(*, with_blind=True, blind_dirty=False, with_scan=True,
              with_live_store=True, live_gap=False):
        seq[0] += 1
        base = tmp_path / f"srv{seq[0]}"
        probes = base / "probes"
        tri = probes / "w-tri"
        tri.mkdir(parents=True, exist_ok=True)
        (tri / "synth_snapshot.json").write_text(
            json.dumps({"season_id": "S2026Q1", "synth_bars": _synth_bars()}),
            encoding="utf-8")
        if with_blind:
            (tri / "snapshot.json").write_text(
                json.dumps({"season_id": "S2026Q1", "blind_bars": _blind_bars(),
                            "reveal_schedule": []}), encoding="utf-8")
            audit = {"leak_clean": not blind_dirty,
                     "brute_force_guard_clean": not blind_dirty}
            (tri / "audit.json").write_text(json.dumps(audit), encoding="utf-8")
        if with_scan:
            (tri / "live_scan.json").write_text(
                json.dumps({"season_id": "S2026Q1",
                            "window": [_LIVE_TS[0], _LIVE_TS[-1]],
                            "symbols": sorted(_LIVE_PX)}), encoding="utf-8")
        live_store = None
        if with_live_store:
            from store import Store
            live_store = Store(base / "live.duckdb")
            live_store.upsert_bars(_live_rows(gap=live_gap))
        exp_path = base / "exp.sqlite"
        srv_ = make_server(probes_root=probes, db_path=base / "g180.db",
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
        return e.code, json.loads(r.read())


def _exp_rows(exp_path):
    con = sqlite3.connect(str(exp_path))
    rows = con.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
    con.close()
    return rows


def test_g180_1_tri_arms_happy(srv_factory):
    """① 三臂 happy：在场三臂 + SYNTH 臂 == 主跑（单跑复用）+ BLIND/LIVE 独立
    路径对拍 + 记账 N 每 POST +1（对照臂 ⛔ 记账——一次 POST N=1 非 3）。"""
    url, exp_path = srv_factory()
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    boards = obj["boards"]
    assert [b["board"] for b in boards] == ["LIVE", "SYNTH", "BLIND"]
    assert all(b["status"] == "ok" for b in boards), "三盘全备 ⇒ 三臂在场"
    # SYNTH 臂 = 主跑 res 复用（单跑语义）：metrics/window 全等 + note None
    synth_arm = boards[1]
    assert synth_arm["metrics"] == obj["metrics"]
    assert synth_arm["window"] == obj["window"] == "SYNTH:T01..T06"
    assert synth_arm["note"] is None and synth_arm["n_ts"] == 6
    # BLIND 臂独立路径对拍（混淆面 bars 本地直跑）
    blind_local = run_backtest(_TREE, _blind_bars())["metrics"]
    blind_arm = boards[2]
    assert blind_arm["metrics"] == {"sharpe": str(blind_local["sharpe"]),
                                    "cum_ret": str(blind_local["cum_ret"]),
                                    "max_dd": str(blind_local["max_dd"])}
    assert blind_arm["window"] == "BLIND:B-01..B-05"
    # LIVE 臂独立路径对拍（注册窗行本地直跑——rank D83 同构映射）
    live_rows = [{"symbol_id": s, "ts": t, "close": c}
                 for s, cs in sorted(_LIVE_PX.items())
                 for t, c in zip(_LIVE_TS, cs)]
    live_local = run_backtest(_TREE, live_rows)["metrics"]
    live_arm = boards[0]
    assert live_arm["metrics"] == {"sharpe": str(live_local["sharpe"]),
                                   "cum_ret": str(live_local["cum_ret"]),
                                   "max_dd": str(live_local["max_dd"])}
    assert live_arm["window"] == "LIVE:2026-01-05..2026-01-09"
    # 记账 N：一次 POST = 一行（对照臂 ⛔ 记账——三臂进账本 ⇒ N=3 红）
    assert _exp_rows(exp_path) == 1
    code, obj2 = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200 and obj2["experiment_N"] == 2
    assert _exp_rows(exp_path) == 2
    # 三盘互异 ⇒ BLIND/LIVE 臂读数 ≠ SYNTH 主跑（臂可区分面）
    assert blind_arm["metrics"] != obj["metrics"]
    assert live_arm["metrics"] != obj["metrics"]


def test_g180_2_honest_absence_and_arm_isolation(srv_factory):
    """② 诚实缺席与臂隔离：四缺席面各归位 + 主面 200 ⛔ 臂失败（缺席 = absent +
    note ⛔ 假读数——三盘曲线 D222 同族）；LIVE 缺格面 = 物化在场 + 补格注记
    （B282/D286 主跑数据面统一——共用 _live_materialize，原「缺格 ⇒ 缺席」
    有意翻案——B280 登记 fix 候选兑现）。"""
    # A：无 live_scan ⇒ LIVE 臂缺席（SYNTH/BLIND 在场）
    url, _ = srv_factory(with_scan=False)
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    live_arm = obj["boards"][0]
    assert live_arm["status"] == "absent" and "live_scan 注册不可得" in live_arm["note"]
    assert live_arm["metrics"] is None
    assert obj["boards"][1]["status"] == "ok" and obj["boards"][2]["status"] == "ok"
    # B：无盲盘快照 ⇒ BLIND 臂缺席
    url, _ = srv_factory(with_blind=False)
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    blind_arm = obj["boards"][2]
    assert blind_arm["status"] == "absent" and "盲盘快照不可得" in blind_arm["note"]
    # C：脏审计（I6）⇒ BLIND 臂缺席（审计门拒面透传——B258/V-04 同族）
    url, _ = srv_factory(blind_dirty=True)
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    blind_arm = obj["boards"][2]
    assert blind_arm["status"] == "absent" and "不可用" in blind_arm["note"]
    # D：live_store 未注入 ⇒ LIVE 臂缺席
    url, _ = srv_factory(with_live_store=False)
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    live_arm = obj["boards"][0]
    assert live_arm["status"] == "absent" and "live_store ⛔ 未注入" in live_arm["note"]
    # E：LIVE 缺格 ⇒ LIVE 臂物化在场 + 补格注记（B282/D286 随动——共用
    # _live_materialize：600300 末日缺行 ⇒ 前收 5.2 补格 1 格；原「诚实缺席」
    # 有意翻案——B280 登记 fix 候选兑现；主面 200 + SYNTH/BLIND 不受影响）
    url, _ = srv_factory(live_gap=True)
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    live_arm = obj["boards"][0]
    assert live_arm["status"] == "ok", "缺格盘 ⇒ 物化后在场（⛔ 假缺席）"
    assert "前收盘补格" in live_arm["note"] and "1 格" in live_arm["note"]
    # 对拍：物化面本地直跑（600300 末日缺行 ⇒ 前收 5.2 补格——0 收益段）
    gap_bars = [{"symbol_id": s, "ts": t, "close": c}
                for s, cs in (("600100", [8.0, 8.3, 8.1, 8.5, 8.8]),
                              ("600200", [12.0, 11.7, 12.3, 12.1, 12.6]),
                              ("600300", [5.0, 5.1, 5.3, 5.2, 5.2]))
                for t, c in zip(_LIVE_TS, cs)]
    assert live_arm["metrics"] == {"sharpe": str(run_backtest(_TREE, gap_bars)["metrics"]["sharpe"]),
                                   "cum_ret": str(run_backtest(_TREE, gap_bars)["metrics"]["cum_ret"]),
                                   "max_dd": str(run_backtest(_TREE, gap_bars)["metrics"]["max_dd"])}
    assert live_arm["window"] == "LIVE:2026-01-05..2026-01-09"
    assert obj["boards"][1]["status"] == "ok" and obj["boards"][2]["status"] == "ok"


def test_g180_3_wire_contract_lock():
    """③ 契约锁：BacktestBoardArm 字段形 + BacktestResult.boards + 生成 TS 对齐
    （WIRE_MODELS 21 计数主人 = G008——本臂锚新模型形状 ⛔ 重复计数断言）。"""
    fields = set(C.BacktestBoardArm.model_fields)
    assert fields == {"board", "status", "metrics", "n_ts", "n_symbols",
                      "window", "note"}
    assert "boards" in C.BacktestResult.model_fields
    ts = (ROOT / "packages" / "contracts" / "generated" / "contracts.ts"
          ).read_text(encoding="utf-8")
    assert "export interface BacktestBoardArm " in ts
    assert "boards: BacktestBoardArm[];" in ts
    assert "metrics: BacktestMetrics | null;" in ts


def test_g180_4_frontend_card_anchor():
    """④ 前端卡锚：三盘对照只读卡（panels-lab.ts）+ 视图型（types.ts）+ 负锚
    （折算仅否定式出现——「不折算」一次；承诺式折算 ⛔ 出现）。"""
    lab = (SRC / "panels-lab.ts").read_text(encoding="utf-8")
    types = (SRC / "types.ts").read_text(encoding="utf-8")
    # 卡标题与只读语义标注
    assert "三盘对照（只读 · 不给成绩）" in lab, "对照卡标题（只读不给成绩——刀一定性）"
    assert "同一棵树在 LIVE/SYNTH/BLIND 三盘的对照读数" in lab, "同树三盘对照副题"
    assert "对照读数（不进成绩）" in lab, "在场臂说明（不进成绩）"
    assert "缺席盘诚实注明" in lab, "缺席诚实口径注记（⛔ 假线——D222 同族）"
    # 三盘标签 + 在场/缺席状态列
    for label in ("真实盘 LIVE", "合成盘 SYNTH", "盲盘 BLIND"):
        assert label in lab, f"盘标签 {label}"
    assert '"在场"' in lab and '"缺席"' in lab, "状态列在场/缺席"
    # 视图型（types.ts——BacktestBoardArmView + boards 字段）
    assert "interface BacktestBoardArmView" in types
    assert "boards: BacktestBoardArmView[];" in types
    # 负锚：折算仅否定式出现（GP-02 a 不做——承诺式折算 ⛔ 复辟；
    # B281 刀二影子账户卡加「影子不折算」⇒ count 1→2 随动——两处均否定式）
    assert lab.count("折算") == 2 and "不折算" in lab, "折算仅否定式（三盘对照 + 影子账户两处）"
    assert "折算为成绩" not in lab and "折算成段位" not in lab, "负锚：承诺式折算"


@pytest.mark.skipif(not LABJS.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g180_5_js_product_local_arm():
    """⑤ js 产物 local 臂：panels-lab.js 含对照卡编译产物（缺场 skip ⛔ CI 假红）。"""
    js = LABJS.read_text(encoding="utf-8")
    assert "三盘对照（只读 · 不给成绩）" in js, "对照卡标题编译在场"
    assert "同一棵树在 LIVE/SYNTH/BLIND 三盘的对照读数" in js, "同树三盘副题编译在场"
    assert "折算为成绩" not in js, "负锚：承诺式折算编译退场"
