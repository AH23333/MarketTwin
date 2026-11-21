# tests/api/test_g147_em08_em06_action_filter_anchor_complete.py —— G147 EM-08/EM-06 审计面双小刀棘轮
# B245/D251（zcode 卷 11 两条 S3 确证）：EM-08 deep_scan.py 自建 actions_dates 无 type
# 过滤——ST_HAT_ON/OFF 派生行（B134 source_id='derived:st_status'）的戴帽日跳变被计
# jump_on_action（除权预期）——与 D160 语义相反（db.read_action_dates 显式
# type IN ('DIVIDEND','SPLIT')）；EM-06 alpha_scan 锚点取「前 30 只」无完备覆盖过滤
# （任一根即入选）——停牌/次新缺行标的入选 ⇒ generate() _anchor_matrix 缺行 raise
# （快照无法重产）；对照 blind_snapshot.py complete_universe 防线（B224）未同步。
# 加载：importlib 现读 pipelines/*.py（G138/G143/G146 先例）；gate 桩 verdict OK
# （⛔ 真闸 8 项统计进桩面）；DATA/OUT monkeypatch tmp（⛔ 真库/真产物目录）。
import datetime as dt
import importlib.util
import sys
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPE = ROOT / "pipelines"


def _load(alias, fname):
    if str(PIPE) not in sys.path:
        sys.path.insert(0, str(PIPE))
    if str(ROOT / "packages") not in sys.path:
        sys.path.insert(0, str(ROOT / "packages"))
    spec = importlib.util.spec_from_file_location(alias, PIPE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bar(sym, ts, close):
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=close, high=close + D("0.5"), low=close - D("0.5"),
                close=close, volume=1000, amount=D("10000"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="g147-seed", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc), freshness="DELAYED")


def test_g147_1_em08_deep_scan_type_filter_anchor():
    """① EM-08 源码锚：deep_scan actions_dates 查询补 WHERE type IN ('DIVIDEND','SPLIT')
    （D160 口径）+ 无过滤旧直查形退场 + B245/EM-08 批注锚。"""
    src = (PIPE / "deep_scan.py").read_text(encoding="utf-8")
    assert "WHERE type IN ('DIVIDEND', 'SPLIT')" in src
    # 精确查询形（⛔ 子串弱锚——MUT-A 教训：'... OR type IN (ST_HAT...)' 逃逸）：
    exact = ('"SELECT symbol_id, ts FROM corporate_actions "\n'
             '        "WHERE type IN (\'DIVIDEND\', \'SPLIT\')").fetchall()')
    assert exact in src
    assert "B245/EM-08" in src
    assert '"SELECT symbol_id, ts FROM corporate_actions").fetchall()' not in src  # 旧形退场


def test_g147_2_em08_read_action_dates_parity(tmp_path):
    """② EM-08 对拍白盒（G071 族）：corporate_actions 造四类行（DIVIDEND/SPLIT/
    ST_HAT_ON/ST_HAT_OFF）⇒ db.read_action_dates（D160 type 过滤真函数）恰返
    DIVIDEND+SPLIT 集——ST_HAT ⛔ 混入；且 deep_scan 源码 type 谓词串与 db 侧
    口径一致（跨面一致性对拍）。"""
    from store import Store
    store = Store(tmp_path / "m2.duckdb")
    # B247/EM-11 随动：夹具 board 由越域 "CN_A"（market 名误用——BOARD_VALUES
    # = LIVE/SYNTH/BLIND——upsert_actions 值域闸如实拦截的幽灵行实证）修为 "LIVE"。
    rows = [
        dict(board="LIVE", symbol_id="600000", ts="2026-01-05", type="DIVIDEND",
             per_share_cash=D("0.5"), split_ratio=None, source_id="g147"),
        dict(board="LIVE", symbol_id="600000", ts="2026-02-05", type="SPLIT",
             per_share_cash=None, split_ratio=2, source_id="g147"),
        dict(board="LIVE", symbol_id="600000", ts="2026-03-05", type="ST_HAT_ON",
             per_share_cash=None, split_ratio=None, source_id="derived:st_status"),
        dict(board="LIVE", symbol_id="600000", ts="2026-04-05", type="ST_HAT_OFF",
             per_share_cash=None, split_ratio=None, source_id="derived:st_status"),
    ]
    store.upsert_actions(rows)
    got = store.read_action_dates("LIVE", ("600000",), "2025-01-01", "2027-01-01")
    assert got == {("600000", "2026-01-05"), ("600000", "2026-02-05")}  # ST_HAT ⛔（D160）
    db_src = (ROOT / "packages" / "store" / "db.py").read_text(encoding="utf-8")
    assert "DIVIDEND" in db_src and "SPLIT" in db_src               # db 侧口径在场
    ds_src = (PIPE / "deep_scan.py").read_text(encoding="utf-8")
    assert "type IN ('DIVIDEND', 'SPLIT')" in ds_src                # deep_scan 侧同谓词
    store.close()


def test_g147_3_em06_alpha_scan_anchor_complete_e2e(tmp_path, monkeypatch):
    """③ EM-06 e2e：alpha_scan run() 桩跑（gate verdict OK + DATA/OUT tmp）——
    满格 2 只 + 缺行 1 只（缺 04-05）⇒ 锚点完备过滤只选满格（原伤：缺行标的入选 ⇒
    generate _anchor_matrix 缺格 raise 快照无法重产）；N_ANCHOR_SYMS=30 不足 ⇒
    kept=2 如实缩量落账；run() 全流程完成 + synth_snapshot.json 落盘。"""
    mod = _load("alpha_scan_b245_g147", "alpha_scan.py")
    monkeypatch.setattr(mod, "DATA", tmp_path)
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")

    def _fake_gate(anchor_rows, **kw):
        return {"verdict": "OK", "items": {}}

    monkeypatch.setattr(mod, "stylized_facts_gate", _fake_gate)
    from store import Store
    store = Store(tmp_path / "market.duckdb")
    d0 = dt.date(2026, 4, 1)
    anchor_ts = [(d0 + dt.timedelta(days=i)).isoformat() for i in range(35)] + ["2026-06-30"]
    bars = []
    for i, ts in enumerate(anchor_ts):
        bars.append(_bar("600001", ts, D(10) + D("0.1") * i))       # 满格 36 天
        bars.append(_bar("600002", ts, D(20) + D("0.2") * i))       # 满格 36 天
        if ts != "2026-04-05":
            bars.append(_bar("600003", ts, D(30) + D("0.3") * i))   # 缺行（原伤入选即炸）
    for i in range(8):                                               # live 段（盲期窗 [b0≈10-06, ...]）
        bars.append(_bar("600001", (dt.date(2026, 10, 6) + dt.timedelta(days=i)).isoformat(),
                         D(40) + D("0.1") * i))
    store.upsert_bars(bars)
    store.close()
    audit = mod.run()
    assert audit["anchor_syms"] == 2                                 # 缺行标的剔除（EM-06 核心）
    assert audit["stylized_gate_verdict"] == "OK"
    assert audit["synth_bars"] > 0
    assert (tmp_path / "out" / "synth_snapshot.json").exists()       # 快照落盘（原伤：raise 无落盘）
    snap = (tmp_path / "out" / "synth_snapshot.json").read_text(encoding="utf-8")
    assert "600003" not in snap                                      # 缺行标的 ⛔ 进合成盘


def test_g147_4_em06_source_anchors():
    """④ EM-06 源码锚：满格 HAVING count(DISTINCT ts) = ? 谓词 + anchor_complete 步
    want/kept 如实缩量落账 + 旧 LIMIT-only「任一根即入选」形退场。"""
    src = (PIPE / "alpha_scan.py").read_text(encoding="utf-8")
    assert "HAVING count(DISTINCT ts) = ?" in src                    # 满格谓词
    assert '"step": "anchor_complete"' in src                        # 缩量落账步
    assert '"want": N_ANCHOR_SYMS, "kept": len(syms)' in src
    assert "B245/EM-06" in src
    assert "ORDER BY symbol_id LIMIT ?\",\n        [ANCHOR_START, TRAIN_END, N_ANCHOR_SYMS]" not in src  # 旧形退场


def test_g147_5_em06_family_form_anchor():
    """⑤ EM-06 家族对照锚：blind_snapshot complete_universe 防线在场（B224 先例——
    sparse_dropped 落账键）——两管道同族满格语义 = 跨管道一致性锚。"""
    src = (PIPE / "blind_snapshot.py").read_text(encoding="utf-8")
    assert '"step": "complete_universe"' in src
    assert "sparse_dropped" in src


def test_g147_6_em08_st_days_semantics_kept():
    """⑥ EM-08 ST 语义维持锚：deep_scan st_days（st_status 正行 ST 日集——D161/E104）
    查询原样在场（type 过滤只限 actions 面 ⛔ 误伤 ST 物理约束审计面）+ G071 族
    证人在场（tests/data/test_g071_st_limit_audit.py）。"""
    src = (PIPE / "deep_scan.py").read_text(encoding="utf-8")
    assert "FROM st_status" in src                                   # ST 日集照常供审计
    assert (ROOT / "tests" / "data" / "test_g071_st_limit_audit.py").exists()
