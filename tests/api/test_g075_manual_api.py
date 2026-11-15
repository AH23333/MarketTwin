# tests/api/test_g075_manual_api.py —— G075 生成器说明书 api 端到端（B144 二期；D163/D165）
# 判据：GET /season/{sid}/manual 七键形状（docs/02 屏 9 / docs/05 §4）；闸门读数 = audit
# 现读注入（D163 ⛔ 硬编码——改 audit 值 ⇒ median/gate_readings 随变）；threshold 正式
# 接线（D165 服务面常量 0.10——红利 0.5 > 0.10 ⇒ RAISE_DIFFICULTY 三建议）；缺 SYNTH/
# 缺读数/未知赛季 ⇒ 404；坏 sid ⇒ 400；oracle 完美前视支配性（> 全基准）。
# 变异候选：读数硬编码 ⇒ 现读背书臂红；threshold 漏传/魔法默认 ⇒ RAISE 臂红；
# 目录名特判替代键形扫描 ⇒ 形状臂红（b037 先例反面）。
import json
import threading
import urllib.error
import urllib.request

import pytest

from api.server import make_server
from season.manual import BASELINE_NAMES

SECRET = "witness-secret-D65"

# SYNTH 盘面 fixture：3 symbol × 6 bar 完整格（缺格即红——_price_matrix 前提）。
# oracle 逐 bar argmax（FAKE03 10%→FAKE02 4.08%→FAKE03 20%→FAKE01 1.98%→FAKE03 18.18%）。
_PX = {"FAKE01": [100, 101, 102, 101, 103, 104],
       "FAKE02": [50, 49, 51, 52, 50, 53],
       "FAKE03": [10, 11, 10, 12, 11, 13]}
_BARS = [{"board": "SYNTH", "symbol_id": sym, "ts": f"T{i:02d}",
          "open": px[i - 1], "high": px[i - 1], "low": px[i - 1],
          "close": px[i - 1], "volume": 1000, "adj_factor": 1, "halted": False}
         for sym, px in sorted(_PX.items()) for i in range(1, len(px) + 1)]


@pytest.fixture()
def srv_factory(tmp_path):
    """probes 两大 audit 形态 + SYNTH 快照工厂（b055/b033 键形——⛔ 目录名依赖）。"""
    made = []

    def _make(*, synth_audit=-1.246501, settle_sharpe="-0.951639",
              with_synth=True, with_audits=True):
        probes = tmp_path / "probes"
        (probes / "w-alpha").mkdir(parents=True, exist_ok=True)
        (probes / "w-e2e").mkdir(parents=True, exist_ok=True)
        if with_synth:
            (probes / "w-alpha" / "synth_snapshot.json").write_text(
                json.dumps({"season_id": "S2026Q1", "synth_bars": _BARS}),
                encoding="utf-8")
        if with_audits:
            (probes / "w-alpha" / "audit.json").write_text(json.dumps(
                {"season_id": "S2026Q1", "sharpe_synth_audit": synth_audit}),
                encoding="utf-8")
            (probes / "w-e2e" / "audit.json").write_text(json.dumps(
                {"season_id": "S2026Q1", "settle": {"sharpe": settle_sharpe}}),
                encoding="utf-8")
        srv_ = make_server(probes_root=probes, db_path=tmp_path / "g075.db",
                           secret=SECRET)
        made.append(srv_)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}"

    yield _make
    for s in made:
        s.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g075_manual_happy_path_shape(srv_factory):
    """七键形状 + Decimal→string 线格式（D20）+ oracle 支配性 + E110 同款 median 背书。"""
    code, obj = _get(srv_factory() + "/season/S2026Q1/manual")
    assert code == 200
    assert set(obj) == {"season_id", "generator_family", "noise_floor",
                        "baseline_suite", "oracle_upper_bound",
                        "generator_dividend", "gate_readings"}
    assert obj["season_id"] == "S2026Q1"
    assert obj["generator_family"] == "L1-bootstrap+L2-GARCH(MS)"   # D165 服务面常量
    assert obj["noise_floor"] is None
    assert set(obj["baseline_suite"]) == set(BASELINE_NAMES)
    for m in obj["baseline_suite"].values():
        assert set(m) == {"sharpe", "cum_ret", "max_dd"}
        assert all(isinstance(v, str) for v in m.values())   # Decimal→string（D20）
    oracle = obj["oracle_upper_bound"]
    assert oracle["picked"] == ["FAKE03", "FAKE02", "FAKE03", "FAKE01", "FAKE03"]
    # 完美前视支配性：oracle sharpe > 全部基准（同盘面语义自证）
    assert float(oracle["sharpe"]) > max(
        float(m["sharpe"]) for m in obj["baseline_suite"].values())
    gd = obj["generator_dividend"]
    assert gd["n_players"] == 1
    assert gd["median"] == "-0.294862"    # −1.246501 − (−0.951639)（E110 同款背书）
    assert gd["threshold"] == "0.1"       # D165 常量（Decimal("0.10") 线格式）
    assert gd["verdict"] == "OK"
    assert gd["suggestion"] == []
    assert obj["gate_readings"] == {"sharpe_synth_audit": -1.246501,
                                    "settle_sharpe": -0.951639}


def test_g075_gate_readings_injected_not_hardcoded(srv_factory):
    """D163 现读注入 ⛔ 硬编码变异臂：改 audit 读数 ⇒ median/gate_readings 双随动。"""
    code, obj = _get(srv_factory(synth_audit=-2.0, settle_sharpe="-1.0")
                     + "/season/S2026Q1/manual")
    assert code == 200
    assert obj["gate_readings"] == {"sharpe_synth_audit": -2.0,
                                    "settle_sharpe": -1.0}
    assert obj["generator_dividend"]["median"] == "-1.0"
    assert obj["generator_dividend"]["verdict"] == "OK"    # −1.0 ≤ 0.10


def test_g075_dividend_above_threshold_raises_difficulty(srv_factory):
    """threshold 正式接线（D165）：红利 0.5 > 0.10 ⇒ RAISE_DIFFICULTY + 三建议
    （docs/05 §4.2 闭环——漏传/魔法默认 ⇒ 本臂红）。"""
    code, obj = _get(srv_factory(synth_audit=-0.5, settle_sharpe="-1.0")
                     + "/season/S2026Q1/manual")
    assert code == 200
    gd = obj["generator_dividend"]
    assert gd["median"] == "0.5"
    assert gd["verdict"] == "RAISE_DIFFICULTY"
    assert len(gd["suggestion"]) == 3


def test_g075_server_constants_pinned_d165():
    """服务面常量钉（D165）：family/threshold 正式接线值 ⛔ 漂移。"""
    from api.server import GENERATOR_DIVIDEND_THRESHOLD, GENERATOR_FAMILY
    assert GENERATOR_FAMILY == "L1-bootstrap+L2-GARCH(MS)"
    assert str(GENERATOR_DIVIDEND_THRESHOLD) == "0.10"


def test_g075_missing_gate_readings_404(srv_factory):
    code, obj = _get(srv_factory(with_audits=False) + "/season/S2026Q1/manual")
    assert code == 404
    assert "闸门读数" in obj["error"]


def test_g075_missing_synth_snapshot_404(srv_factory):
    code, obj = _get(srv_factory(with_synth=False) + "/season/S2026Q1/manual")
    assert code == 404
    assert "SYNTH" in obj["error"]


def test_g075_unknown_season_404(srv_factory):
    code, _ = _get(srv_factory() + "/season/S2099Q4/manual")
    assert code == 404


def test_g075_bad_season_id_400(srv_factory):
    code, _ = _get(srv_factory() + "/season/2026Q1/manual")
    assert code == 400
