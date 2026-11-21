# tests/api/test_g138_ds01_ds03_gate_null_actions.py —— G138 DS-01 闸门接线 +
# DS-03 NULL 行动 no-op（B236/D242——zcode 卷 05 top5 队列⑤ 数据 S1 双小刀）
# DS-01：生产 SYNTH 快照管线（pipelines/alpha_scan）generate 后直接落盘——
#   stylized_facts_gate（D9「不达标 ⛔ 开盘」）全仓零生产调用。修法：落盘前
#   _gate_check——verdict 非 OK raise 拒落盘 synth_snapshot.json + audit 记键。
# DS-03：baostock SPLIT 落库 split_ratio=None（adapters「先记事件」——比例语义
#   M2 精化前）→ server 原样构造 CorporateAction → kernel `Decimal(None)` TypeError
#   → trade/advance/settle 行动窗口 500（行动现读现应用无 try/except）。修法：
#   kernel None no-op（SPLIT ratio None / DIVIDEND cash None = 信息面——ST_HAT 同族
#   ——持仓/净值/现金零变动；事件面可见性保留——_apply_due_actions applied 无条件
#   记录）。
import datetime as dt
import importlib.util
import json
import sys
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D242"
P = cn_a_profile()
ROOT = Path(__file__).resolve().parents[2]


def _live_store(tmp_path, actions):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14 + 可埋行动行。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, day in enumerate(["2026-01-05", "2026-01-06", "2026-01-07",
                             "2026-01-08", "2026-01-09"]):
        c = 10.0 + i
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts=day, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    if actions:
        st.upsert_actions(actions)
    return st


@pytest.fixture()
def _srv_factory(tmp_path):
    made = []

    def make(actions):
        st = _live_store(tmp_path, actions)
        srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g138.db",
                           secret=SECRET, live_store=st)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        url = f"http://127.0.0.1:{srv_.server_address[1]}"
        made.append(srv_)
        return url

    yield make
    for s in made:
        s.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# ---------------- 六臂（DS-03 NULL no-op + DS-01 闸门接线） ----------------
def test_g138_kernel_null_action_noop():
    """① 内核白盒（DS-03 核心）：SPLIT split_ratio=None / DIVIDEND
    per_share_cash=None ⇒ apply_action 原样返回（同对象——持仓/净值/现金零变动
    ⛔ Decimal(None) TypeError——拆 None 闸变异本臂红）。"""
    from kernel import AccountState
    from kernel.actions import apply_action
    from kernel.types import CorporateAction, Position
    st0 = AccountState(account_id="A", season_id="S1", cash=D("1000000"))
    st0 = st0.with_pos(Position(symbol_id="3000001", qty=100, avail_qty=100,
                                cost_basis=D("1100"), lots=(("2026-01-05", 100),)))
    act = CorporateAction(type="SPLIT", symbol_id="3000001", ts="2026-01-07",
                          split_ratio=None)          # baostock 形（先记事件）
    assert apply_action(st0, act, P) is st0          # no-op：同对象零变动
    act2 = CorporateAction(type="DIVIDEND", symbol_id="3000001",
                           ts="2026-01-07", per_share_cash=None)
    assert apply_action(st0, act2, P) is st0         # 对称族：cash None no-op


def test_g138_e2e_null_split_advance_survives(_srv_factory):
    """② e2e（DS-03 服务面）：NULL-ratio SPLIT 行在库 + 持仓 ⇒ 跨除权日 advance
    200 ⛔ 500（原 Decimal(None) TypeError→AP-03 兜底后 500——本体修封死）+
    持仓原样 + actions_applied 含 SPLIT 信息行（「先记事件」可见性保留）。"""
    srv = _srv_factory([dict(board="LIVE", symbol_id="3000001",
                             ts="2026-01-07", type="SPLIT",
                             per_share_cash=None, split_ratio=None,
                             source_id="witness")])
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200 and len(o1["fills"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-07"})   # 跨 NULL-ratio SPLIT 除权日
    assert code == 200, f"NULL SPLIT advance 应 200 非 {code}（DS-03 崩溃面）"
    assert o2["actions_applied"], "行动信息面应可见（先记事件语义）"
    assert any(a["type"] == "SPLIT" for a in o2["actions_applied"])
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    pos = next(p for p in acc["positions"] if p["symbol_id"] == "3000001")
    assert pos["qty"] == 100                        # no-op：持仓原样 ⛔ 拆缩


def test_g138_e2e_real_split_still_applies(_srv_factory):
    """③ 真拆股回归（⛔ 误杀臂）：split_ratio 在场（2.0——10送10）⇒ advance 跨
    除权日照常 qty ×2 + cost_basis ÷2（None 闸 ⛔ 误伤合法 SPLIT——拆闸变异
    时本臂红：真拆股被吞）。"""
    srv = _srv_factory([dict(board="LIVE", symbol_id="3000001",
                             ts="2026-01-07", type="SPLIT",
                             per_share_cash=None, split_ratio=D("2"),
                             source_id="witness")])
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05"})
    assert code == 200 and len(o1["fills"]) == 1
    code, acc0 = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    pos0 = next(p for p in acc0["positions"] if p["symbol_id"] == "3000001")
    before_cost = D(pos0["cost_basis"])
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-07"})
    assert code == 200
    assert any(a["type"] == "SPLIT" for a in o2["actions_applied"])
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    pos = next(p for p in acc["positions"] if p["symbol_id"] == "3000001")
    assert pos["qty"] == 200                        # 10送10：qty ×2 照常
    from kernel.types import money
    assert D(pos["cost_basis"]) == money(before_cost / D("2"))   # 成本摊薄 ÷2


def test_g138_gate_check_void_rejects_ok_passes(monkeypatch):
    """④ DS-01 闸门白盒（D9「不达标 ⛔ 开盘」函数级证人）：monkeypatch
    stylized_facts_gate 返 VOID ⇒ _gate_check raise RuntimeError（拒落盘）；
    返 OK ⇒ 原样返回 gate dict（放行）。"""
    pipe = ROOT / "pipelines"
    if str(pipe) not in sys.path:
        sys.path.insert(0, str(pipe))
    spec = importlib.util.spec_from_file_location(
        "alpha_scan_b236_g138", pipe / "alpha_scan.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    anchors = [{"symbol_id": "3000001", "ts": "2026-01-05",
                "close": "10", "volume": 1000}]

    def _void(*a, **k):
        return {"verdict": "VOID",
                "items": {"F1_tail": {"passed": False},
                          "F2_vol_acf": {"passed": True}}}

    monkeypatch.setattr(mod, "stylized_facts_gate", _void)
    with pytest.raises(RuntimeError, match="VOID"):
        mod._gate_check(anchors)                    # 任一 FAIL ⇒ 整批作废

    monkeypatch.setattr(mod, "stylized_facts_gate",
                        lambda *a, **k: {"verdict": "OK", "items": {}})
    gate = mod._gate_check(anchors)
    assert gate["verdict"] == "OK"                  # 8 项全过 ⇒ 放行


def test_g138_gate_wiring_source_anchors():
    """⑤ DS-01 接线源码锚：_gate_check 在 run() 内先于 synth_snapshot.json
    落盘（idx 排序证——闸门后置即红）+ audit stylized_gate_verdict 键 +
    VOID raise 文案锚。"""
    src = (ROOT / "pipelines" / "alpha_scan.py").read_text(encoding="utf-8")
    assert "from synth.gate import stylized_facts_gate" in src   # import 锚
    assert 'gate["verdict"] != "OK"' in src                      # 判据锚
    assert "D9 不达标 ⛔ 开盘" in src                             # 文案锚
    assert '"stylized_gate_verdict": gate["verdict"]' in src     # audit 键锚
    i_gate = src.index("gate = _gate_check(anchor_rows)")
    i_write = src.index('synth_snapshot.json").write_text')
    assert i_gate < i_write, "闸门必须先于快照落盘（D9 不达标 ⛔ 开盘）"


def test_g138_kernel_adapters_source_anchors():
    """⑥ 源码锚汇总：kernel None 闸 ×2（B236/DS-03 注释锚——拆闸变异 grep
    证人）+ adapters「先记事件」语义保留锚（事件面入库维持——可见性载体）。"""
    ksrc = (ROOT / "packages" / "kernel" / "actions.py").read_text(
        encoding="utf-8")
    assert "B236/DS-03（D242）" in ksrc                       # 注释锚 ×2 同串
    assert ksrc.count("B236/DS-03（D242）") >= 2              # DIVIDEND + SPLIT
    assert "action.per_share_cash is None" in ksrc            # DIVIDEND 闸
    assert "action.split_ratio is None" in ksrc               # SPLIT 闸
    asrc = (ROOT / "packages" / "data" / "adapters.py").read_text(
        encoding="utf-8")
    assert "先记事件" in asrc                                 # 事件面语义保留
