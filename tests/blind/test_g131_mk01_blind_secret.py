# G131 证人：B229/MK-01 收口——BLIND 混淆 secret ⛔ 硬编码进 git（zcode 卷 03 S1）。
# 正件：load_or_make_blind_secret 三级协议（env 优先 → secrets/ 文件复用 → token_hex
#   生成落盘——D55 serve.py 同款）+ brute_force_guard 暴举复原检测（正用检出/错钥零命中/
#   空名册）。
# 源码棘轮臂：pipelines/blind_snapshot.py ⛔ SECRET 字面量赋值（MK-01 在库 demo secret
#   ⇒ 517/517 全量复原实证——盲属性失效）；管道接 guard 闸；demo 字面量仅存于
#   COMPROMISED 名册行（暴举检测向量——git 史公共知识）。
# 变异臂：源码回退字面量赋值 ⇒ 棘轮红；env/文件双缺 ⇒ 生成落盘可复用。
# B258/V-04 随动：loader 弱钥闸（<16 字符 raise）——env 值换 20 字符合格钥。
import re
from pathlib import Path

import pytest

from blind.obfuscate import (
    brute_force_guard, load_or_make_blind_secret, obfuscate)

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_SRC = (ROOT / "pipelines" / "blind_snapshot.py").read_text(encoding="utf-8")
OBFUSCATE_SRC = (ROOT / "packages" / "blind" / "obfuscate.py").read_text(encoding="utf-8")
DEMO_LEAKED = "demo-server-secret-B028"   # MK-01 已泄露值（git 史公共知识——检测向量）


def _bars():
    return [
        {"symbol_id": "600519", "ts": "2026-01-05", "close": 10.5},
        {"symbol_id": "600519", "ts": "2026-01-06", "close": 10.6},
        {"symbol_id": "000001", "ts": "2026-01-05", "close": 20.2},
    ]


def test_g131_secret_env_priority(tmp_path, monkeypatch):
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    monkeypatch.setenv("MARKETTWIN_BLIND_SECRET", "env-wins-G131-strong")
    f = tmp_path / "s.txt"
    assert load_or_make_blind_secret(f) == "env-wins-G131-strong"  # env 优先
    assert not f.exists()                                    # env 命中 ⛔ 触文件


def test_g131_secret_file_reuse_and_generate(tmp_path, monkeypatch):
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    f = tmp_path / "s.txt"
    v1 = load_or_make_blind_secret(f)
    assert v1.startswith("mt-blind-") and f.exists()         # 双缺 ⇒ token_hex 生成落盘
    assert load_or_make_blind_secret(f) == v1                # 复用（本地免重产）


def test_g131_secret_empty_file_regen(tmp_path, monkeypatch):
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    f = tmp_path / "s.txt"
    f.write_text("   \n", encoding="utf-8")                  # 空白文件 = 无钥
    v = load_or_make_blind_secret(f)
    assert v.startswith("mt-blind-") and f.read_text(encoding="utf-8").strip() == v


def test_g131_brute_force_guard_detects_compromised_secret():
    bars = _bars()
    blind, _ = obfuscate(bars, season_id="S1", secret="prod-secret-G131")
    report = brute_force_guard(blind, ("600519", "000001"), "S1",
                               ["prod-secret-G131"])
    assert report == {"prod-secret-G131": 2}                 # 正用：真钥全量复原计数
    wrong = brute_force_guard(blind, ("600519", "000001"), "S1",
                              [DEMO_LEAKED, "another-wrong"])
    assert wrong == {DEMO_LEAKED: 0, "another-wrong": 0}     # 错钥零命中
    assert brute_force_guard(blind, ("600519", "000001"), "S1", []) == {}  # 空名册


def test_g131_pipeline_secret_source_ratchet():
    # ⛔ SECRET 字面量赋值（MK-01 原缺陷形态——回退即红）
    assert not re.search(r'^SECRET\s*=\s*["\']', PIPELINE_SRC, re.M)
    # V-05 收紧（B259）：旧负锚被括号/间接/重赋值形态绕过（`SECRET=("…")`
    # 后写覆盖——旧臂 5/5 全绿旁路实证）——凡 SECRET 赋值行非 load_or_make
    # 单源形即红（逐行判，含 `SECRET: T =` 注解形/`SECRET, x =` 解包形）。
    for ln in PIPELINE_SRC.splitlines():
        if re.match(r'\s*SECRET\b[^=]*=', ln):
            assert "load_or_make_blind_secret" in ln, \
                f"SECRET 非单源赋值形态（V-05）: {ln}"
    # 协议换源 + guard 闸接线
    assert re.search(r'^SECRET\s*=\s*load_or_make_blind_secret\(\)', PIPELINE_SRC, re.M)
    assert "brute_force_guard(" in PIPELINE_SRC
    assert "COMPROMISED" in PIPELINE_SRC                     # 已泄露名册（检测向量）
    # demo 字面量仅存于名册行（git 史公共知识——正用为暴举向量，⛔ 作生产钥）
    lines = [ln for ln in PIPELINE_SRC.splitlines() if DEMO_LEAKED in ln]
    assert len(lines) == 1 and "COMPROMISED" in lines[0]
    # 混淆模块自身零 demo 字面量 + env 名与服务端 secret 分轴
    assert DEMO_LEAKED not in OBFUSCATE_SRC
    assert "MARKETTWIN_BLIND_SECRET" in OBFUSCATE_SRC
    assert "MARKETTWIN_SERVER_SECRET" not in OBFUSCATE_SRC   # 盲盘钥 ⫌ 服务端鉴权钥
