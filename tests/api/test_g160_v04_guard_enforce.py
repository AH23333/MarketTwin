# tests/api/test_g160_v04_guard_enforce.py —— G160 B258/V-04 收口（zcode 卷 09）：
# brute_force_guard 服务面执法（原伤：键只写不查——blind_snapshot.py 写键、
# _load_snapshot 零消费方）+ 弱钥强度闸（原伤：load_or_make_blind_secret env
# 值 "1" 也能全链绿——盲属性纸糊）。
# 判据（服务闸 fail-closed）：audit 缺 brute_force_guard_clean 键（B229 前形）⇒ 503；
# 键 False（破防）⇒ 503；无 audit.json（未检）⇒ 503；top-level True（重钥/手戳形）
# ⇒ 200；嵌套 audit.brute_force_guard_clean True（B229 后管道产物形）⇒ 200。
# 判据（弱钥闸）：env "1" ⇒ ValueError；env 15 字符 ⇒ raise / 16 字符 ⇒ 过（边界）；
# file 弱值 ⇒ raise / 合格值 ⇒ 过。源码锚：服务闸双形态读数 + 强度常量接线在位。
# 变异候选：服务闸旁路（bf_clean ⛔ 查）⇒ 缺键/False 臂红；无 audit 分支旁路 ⇒
# 未检臂红；强度闸旁路（<16 ⛔ raise）⇒ 弱钥/边界/file 臂红。
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from api.server import make_server
from blind.obfuscate import load_or_make_blind_secret

SECRET = "witness-secret-B258"
ROOT = Path(__file__).resolve().parents[2]
SERVER_SRC = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
OBFUSCATE_SRC = (ROOT / "packages" / "blind" / "obfuscate.py").read_text(encoding="utf-8")

SNAP = {
    "season_id": "S2026Q1",
    "blind_bars": [
        {"symbol_id": "B4A71EB8E", "ts": "B-0001", "close": "10.0"},
        {"symbol_id": "BAAAA1111", "ts": "B-0001", "close": "20.0"},
    ],
    "reveal_schedule": [],
}


@pytest.fixture()
def serve(tmp_path):
    """建服工厂：audit_dict=None ⇒ 不写 audit.json（未检形态——B258 连坐收口面）。"""
    made = []

    def _make(audit_dict):
        d = tmp_path / f"p{len(made)}-g160"
        d.mkdir(parents=True)
        (d / "snapshot.json").write_text(json.dumps(SNAP), encoding="utf-8")
        if audit_dict is not None:
            (d / "audit.json").write_text(json.dumps(audit_dict), encoding="utf-8")
        srv_ = make_server(probes_root=tmp_path, db_path=d / "g160.db",
                           secret=SECRET)
        made.append(srv_)
        th = threading.Thread(target=srv_.serve_forever, daemon=True)
        th.start()
        return f"http://127.0.0.1:{srv_.server_address[1]}"

    yield _make
    for s in made:
        s.shutdown()


def _get_snapshot(url):
    try:
        with urllib.request.urlopen(url + "/season/S2026Q1/snapshot",
                                    timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g160_missing_guard_key_refuses(serve):
    """V-04 ①原伤复现：audit 只盖 leak_clean（B229 前形）——guard 键缺 ⇒ ⛔ 服务。"""
    code, obj = _get_snapshot(serve({"leak_clean": True}))
    assert code == 503 and "brute_force_guard_clean" in obj["error"]


def test_g160_guard_false_refuses(serve):
    """guard 破防形态（False = 暴举命中面）⇒ 503。"""
    code, obj = _get_snapshot(
        serve({"leak_clean": True, "brute_force_guard_clean": False}))
    assert code == 503 and "brute_force_guard_clean" in obj["error"]


def test_g160_top_level_true_serves(serve):
    """合格戳（重钥/手戳 top-level 形）⇒ 200 服务 + 快照回声。"""
    code, obj = _get_snapshot(
        serve({"leak_clean": True, "brute_force_guard_clean": True}))
    assert code == 200 and obj["season_id"] == "S2026Q1"


def test_g160_nested_pipeline_form_serves(serve):
    """B229 后管道产物形（rep["audit"]["brute_force_guard_clean"] 嵌套）⇒ 200。"""
    code, obj = _get_snapshot(
        serve({"leak_clean": True, "audit": {"brute_force_guard_clean": True}}))
    assert code == 200 and obj["season_id"] == "S2026Q1"


def test_g160_no_audit_refuses(serve):
    """未检形态（snapshot 无 audit.json）⇒ 503——无审计 = 未检 ⛔ 服务。"""
    code, obj = _get_snapshot(serve(None))
    assert code == 503 and "audit" in obj["error"]


def test_g160_weak_env_secret_rejected(tmp_path, monkeypatch):
    """V-04 ②原伤复现：env "1"（原全链绿）⇒ 弱钥闸 raise。"""
    monkeypatch.setenv("MARKETTWIN_BLIND_SECRET", "1")
    with pytest.raises(ValueError, match="弱钥"):
        load_or_make_blind_secret(tmp_path / "s.txt")


def test_g160_secret_min_len_boundary(tmp_path, monkeypatch):
    """边界：<16 raise / =16 过（BLIND_SECRET_MIN_LEN 精确执法）。"""
    monkeypatch.setenv("MARKETTWIN_BLIND_SECRET", "a" * 15)
    with pytest.raises(ValueError, match="弱钥"):
        load_or_make_blind_secret(tmp_path / "s.txt")
    monkeypatch.setenv("MARKETTWIN_BLIND_SECRET", "b" * 16)
    assert load_or_make_blind_secret(tmp_path / "s.txt") == "b" * 16


def test_g160_weak_file_secret_rejected(tmp_path, monkeypatch):
    """file 注入弱值 ⇒ raise；合格值（16+）⇒ 原样返回。"""
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    f = tmp_path / "s.txt"
    f.write_text("short", encoding="utf-8")
    with pytest.raises(ValueError, match="弱钥"):
        load_or_make_blind_secret(f)
    ok = "file-secret-g160-strong"
    f.write_text(ok, encoding="utf-8")
    assert load_or_make_blind_secret(f) == ok


def test_g160_source_anchors():
    """源码棘轮：服务闸 bf_clean 双形态读数 + 无审计拒 + 弱钥闸常量/接线在位。"""
    assert 'audit.get("brute_force_guard_clean") is True' in SERVER_SRC
    assert "暴举未检/破防快照 ⛔ 服务" in SERVER_SRC
    assert "无 audit.json——未检快照 ⛔ 服务" in SERVER_SRC
    assert "BLIND_SECRET_MIN_LEN = 16" in OBFUSCATE_SRC
    assert "_assert_secret_strength(env)" in OBFUSCATE_SRC
    assert "_assert_secret_strength(v)" in OBFUSCATE_SRC
