# tests/api/test_g182_b282_live_unify.py —— G182
# B282/D286：主跑 LIVE 数据面统一——_shadow_materialize 影子私有层提升为
# _live_materialize 三面共用（boards LIVE 臂 / rank live_alpha / 影子账户）。
# 动机（B280/B281 双登记余项——用户 B282 拍板）：生产 LIVE 盘注册窗 517 标的
# 全部 <25 行（停牌 = 缺行——D284 ④ 实锤）⇒ 主跑两面（三盘对照 LIVE 臂生产
# 诚实缺席 + rank live_alpha 潜伏缺格-400）与影子面同一数据病灶；一次清两条
# 潜伏项。物化语义单一（B281 定案零变）：轴 = 实际 ts 并集（⛔ 发明日历）/
# universe = 首首日有价（晚起剔除入 note）/ 停牌缺行非正价 = 前收补格
# （0 收益段——⛔ 假信号）。
# 判据五臂：① 三面共用源级锚（def 在 + 三调用点 + 旧名退场 + 影子段禁地面
#   复验——共用化 ⛔ 带入记账）② rank live_alpha 物化臂（缺格盘 200 ⛔ 400 +
#   等权 sharpe 对拍）③ 影子面零漂移臂（共用化后影子行为不变——缺格盘 ok +
#   补格注记 + 物化面本地对拍）④ 恒等零影响臂（全格面三面读数 = 直读等值 +
#   无物化注记——物化层全格面 = 恒等变换）⑤ FE note 直通源级锚（三盘卡
#   arm.note 兜底渲染在场——物化注记可上屏 ⛔ FE 改动）+ js 产物 local 臂。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA rank 绕物化直读
# （恢复旧映射）⇒ ②红（缺格 400/对拍不等）；MB boards 臂缺格回缺席（删物化
# 调用）⇒ G180 ② E 随动红（B282 随动面）；MC 物化层全格面伪造补格（filled
# 误计）⇒ ④红（note None 断言）；MD 影子面弃共用层复制第二套 ⇒ ①红（三调用
#   计数 3→2）。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from experiment.runner import run_backtest

SECRET = "witness-secret-B282"

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
LABJS = ROOT / "apps" / "web" / "panels-lab.js"

_TREE = {"op": "top_k",
         "args": [{"op": "returns", "args": [{"op": "close"}], "params": {"n": 1}}],
         "params": {"k": 1, "rebalance_period": 1}}

_TS = ["2026-01-05", "2026-01-06", "2026-01-07"]

# 全格盘（恒等臂——物化 = 恒等变换零影响）
_SPEC_FULL = {"3000001": (0, [10.0, 11.0, 12.0]),
              "3000002": (0, [20.0, 22.0, 25.0])}
_SPEC_FULL_T = {s: cs for s, (start, cs) in _SPEC_FULL.items()}
# 缺格盘（物化臂——3000003 末日缺行 ⇒ 前收 5.2 补格 1 格）
_SPEC_GAP = {"3000001": (0, [10.0, 11.0, 12.0]),
             "3000002": (0, [20.0, 22.0, 25.0]),
             "3000003": (0, [5.0, 5.2])}

_BLIND_PX = {"BA0000001": [10.0, 11.0, 12.0], "BA0000002": [20.0, 22.0, 25.0]}
_SYNTH_PX = {"SY0001": [10.0, 10.5, 11.0], "SY0002": [20.0, 19.0, 21.0]}


def _bars(px, ts):
    return [{"symbol_id": s, "ts": t, "close": c}
            for s, cs in sorted(px.items()) for t, c in zip(ts, cs)]


def _live_rows(spec):
    rows = []
    for s, (start, closes) in sorted(spec.items()):
        for i, c in enumerate(closes):
            rows.append(dict(board="LIVE", season_id=None, symbol_id=s,
                             ts=_TS[start + i],
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=9000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None,
                             ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    return rows


def _eq_sharpe(bars):
    """独立复算对照（⛔ import server 实现——等权组合 sharpe；rank live_alpha
    口径双实现对照——test_api.py _sharpe 同族）。"""
    import numpy as np
    tss = sorted({b["ts"] for b in bars})
    syms = sorted({b["symbol_id"] for b in bars})
    px = np.full((len(tss), len(syms)), np.nan)
    for b in bars:
        px[tss.index(b["ts"]), syms.index(b["symbol_id"])] = float(b["close"])
    assert not np.isnan(px).any(), "对拍前提：严格网格"
    R = px[1:] / px[:-1] - 1.0
    r = R.mean(axis=1)
    sd = float(r.std())
    return round(float(r.mean() / sd * np.sqrt(len(r))), 6) if sd > 0 else 0.0


@pytest.fixture()
def srv_factory(tmp_path):
    """统一面工厂（rank 三件 + boards 三件 + 影子件全备——spec 控 LIVE 缺格面；
    每 _make 独立子目录 ⛔ 串台）。"""
    made = []
    seq = [0]

    def _make(*, spec=None):
        seq[0] += 1
        base = tmp_path / f"srv{seq[0]}"
        probes = base / "probes"
        uni = probes / "w-unify"
        uni.mkdir(parents=True, exist_ok=True)
        use_spec = spec if spec is not None else _SPEC_FULL
        (uni / "snapshot.json").write_text(
            json.dumps({"season_id": "S2026Q1",
                        "blind_bars": _bars(_BLIND_PX, _TS)}),
            encoding="utf-8")
        (uni / "audit.json").write_text(
            json.dumps({"leak_clean": True, "brute_force_guard_clean": True}),
            encoding="utf-8")
        (uni / "synth_snapshot.json").write_text(
            json.dumps({"season_id": "S2026Q1",
                        "synth_bars": _bars(_SYNTH_PX, _TS)}),
            encoding="utf-8")
        (uni / "live_scan.json").write_text(
            json.dumps({"season_id": "S2026Q1",
                        "window": [_TS[0], _TS[-1]],
                        "symbols": sorted(use_spec)}), encoding="utf-8")
        from store import Store
        live_store = Store(base / "live.duckdb")
        live_store.upsert_bars(_live_rows(use_spec))
        srv_ = make_server(probes_root=probes, db_path=base / "g182.db",
                           secret=SECRET, live_store=live_store,
                           experiments_path=base / "exp.sqlite")
        made.append((srv_, live_store))
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}"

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
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g182_1_shared_source_anchor():
    """① 三面共用源级锚：_live_materialize def 在 + 三调用点（boards/rank/影子
    段各一）+ 旧名退场 + 影子段禁地面复验（共用化 ⛔ 带入记账）。"""
    srvsrc = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    assert "def _live_materialize(" in srvsrc, "共用物化层 def 在场"
    # 三调用点（boards 臂/影子视图/rank live_alpha——三处同文本调用）
    n_calls = srvsrc.count('_live_materialize(rows, scan["symbols"])')
    assert n_calls == 3, f"三面共用恰三调用（实际 {n_calls}——弃共用/复制第二套红）"
    # 旧名退场（B281 影子私有名 ⛔ 残留——共用化单源）
    assert "_shadow_materialize" not in srvsrc, "旧名退场（单源——第二套物化 ⛔）"
    # 三面各归位：boards 段/rank 接线锚/影子段
    boards_seg = srvsrc[srvsrc.index("def _backtest_board_arms"):
                        srvsrc.index("def _live_materialize")]
    assert '_live_materialize(rows, scan["symbols"])' in boards_seg, "boards LIVE 臂接线"
    assert "la_bars, _la_note = _live_materialize(" in srvsrc, "rank live_alpha 接线锚"
    shadow_seg = srvsrc[srvsrc.index("def _shadow_view"):
                        srvsrc.index("def _load_manual_readings")]
    assert '_live_materialize(rows, scan["symbols"])' in shadow_seg, "影子视图接线"
    # 影子段禁地面复验（共用层提升 ⛔ 带入记账——G181 ③ 同族）
    assert "ExperimentLedger" not in shadow_seg and "experiments" not in shadow_seg, \
        "共用化后影子面源级 ⛔ 记账触碰"


def test_g182_2_rank_live_alpha_materialized(srv_factory):
    """② rank live_alpha 物化臂：缺格盘 rank 200 ⛔ 400（潜伏缺格-400 根除）
    + live_alpha = 物化面等权 sharpe 独立复算对拍。"""
    url = srv_factory(spec=_SPEC_GAP)
    code, obj = _post(url + "/season/S2026Q1/rank", {})
    assert code == 200, "缺格盘 rank 照算（物化层——原潜伏缺格-400 根除）"
    assert obj["official"]["source"] == "BLIND", "G047：主分 ⛔ 非 BLIND"
    # 物化面（3000003 末日缺行 ⇒ 前收 5.2 补格——0 收益段）等权 sharpe 对拍
    mat_bars = [{"symbol_id": s, "ts": t, "close": c}
                for s, cs in (("3000001", [10.0, 11.0, 12.0]),
                              ("3000002", [20.0, 22.0, 25.0]),
                              ("3000003", [5.0, 5.2, 5.2]))
                for t, c in zip(_TS, cs)]
    exp_la = _eq_sharpe(mat_bars)
    assert obj["diagnostics"]["live_alpha"] == str(exp_la), "live_alpha = 物化面等权 sharpe"
    assert obj["diagnostics"]["synth_alpha"] == str(_eq_sharpe(
        _bars(_SYNTH_PX, _TS))), "synth_alpha 不受 LIVE 物化影响"


def test_g182_3_shadow_zero_drift(srv_factory):
    """③ 影子面零漂移臂：共用化后影子行为不变（缺格盘注册→推进→ok + 补格注记
    + 物化面本地 run_backtest 对拍——G181 ② 同形关键断言）。"""
    url = srv_factory(spec=_SPEC_GAP)
    code, v = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE})
    assert code == 200 and v["status"] == "pending", "注册即挂影（游戏日未起）"
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": _TS[-1]})
    assert code == 200
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert code == 200 and v["status"] == "ok", "缺格盘 ⇒ 物化后 ok（行为零变）"
    assert v["n_ts"] == 3 and v["n_symbols"] == 3
    assert "前收盘补格" in v["note"] and "1 格" in v["note"], "补格注记（口径披露）"
    mat_bars = [{"symbol_id": s, "ts": t, "close": c}
                for s, cs in (("3000001", [10.0, 11.0, 12.0]),
                              ("3000002", [20.0, 22.0, 25.0]),
                              ("3000003", [5.0, 5.2, 5.2]))
                for t, c in zip(_TS, cs)]
    m = run_backtest(_TREE, mat_bars)["metrics"]
    assert v["metrics"] == {"sharpe": str(m["sharpe"]), "cum_ret": str(m["cum_ret"]),
                            "max_dd": str(m["max_dd"])}, "物化面本地对拍"
    assert v["window"] == "LIVE:2026-01-05..2026-01-07"


def test_g182_4_identity_full_grid(srv_factory):
    """④ 恒等零影响臂：全格面物化 = 恒等变换——三面读数与直读等值 + 无物化注记
    （rank live_alpha = 直读等权 sharpe；boards LIVE 臂 note None；影子无补格注记）。"""
    url = srv_factory(spec=_SPEC_FULL)
    # rank：live_alpha = 直读等权 sharpe（无补格——恒等）
    code, obj = _post(url + "/season/S2026Q1/rank", {})
    assert code == 200
    direct = _eq_sharpe(_bars(_SPEC_FULL_T, _TS))
    assert obj["diagnostics"]["live_alpha"] == str(direct), "全格面恒等（直读等值）"
    # boards：LIVE 臂在场 + note None（无补格注记——恒等）
    code, obj = _post(url + "/season/S2026Q1/backtest", {"dsl": _TREE})
    assert code == 200
    live_arm = obj["boards"][0]
    assert live_arm["status"] == "ok" and live_arm["note"] is None, "恒等 ⇒ 无物化注记"
    direct_rows = [{"symbol_id": s, "ts": t, "close": c}
                   for s, (start, cs) in sorted(_SPEC_FULL.items())
                   for t, c in zip(_TS, cs)]
    m = run_backtest(_TREE, direct_rows)["metrics"]
    assert live_arm["metrics"] == {"sharpe": str(m["sharpe"]),
                                   "cum_ret": str(m["cum_ret"]),
                                   "max_dd": str(m["max_dd"])}, "恒等 ⇒ 直读等值"
    # 影子：全格面无补格注记（恒等）
    code, _ = _post(url + "/season/S2026Q1/shadow", {"dsl": _TREE})
    assert code == 200
    code, _ = _post(url + "/season/S2026Q1/trade/advance", {"trade_date": _TS[-1]})
    assert code == 200
    code, v = _get(url + "/season/S2026Q1/shadow")
    assert code == 200 and v["status"] == "ok"
    assert v["note"] is None, "全格面影子无物化注记（恒等）"


def test_g182_5_fe_note_passthrough_anchor():
    """⑤ FE note 直通源级锚：三盘卡 arm.note 兜底渲染在场（物化注记可上屏
    ⛔ FE 改动——`arm.note ?? "对照读数（不进成绩）"`——源级恒跑）。"""
    lab = (SRC / "panels-lab.ts").read_text(encoding="utf-8")
    assert 'arm.note ?? "对照读数（不进成绩）"' in lab, \
        "三盘卡 note 兜底渲染（物化注记直通上屏——B282 FE 零改实证锚）"


@pytest.mark.skipif(not LABJS.exists(), reason="js 产物缺场（tsc emit 后重跑——local 臂 ⛔ CI 假红）")
def test_g182_6_js_product_local_arm():
    """⑤ 附属 js local 臂：panels-lab.js note 兜底编译在场（缺场 skip ⛔ CI 假红）。"""
    js = LABJS.read_text(encoding="utf-8")
    assert 'arm.note ?? "对照读数（不进成绩）"' in js, "note 兜底编译在场"
