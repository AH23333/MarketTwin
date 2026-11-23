# tests/api/test_g166_b264_nc11_dead_import_gate.py —— G166 zcode 卷 10 NC-11 死 import 大扫守门
# （B264/D270 = NC-11 tsc noUnusedLocals 大扫——354 死名 + clearSpotlightStep 遗孤连根拔；
#   tsconfig noUnusedLocals 开关常驻 = 此后任何死 import 回潮在构建期即爆 ⛔ 测试期漏网）。
# 变异候选：撤 tsconfig 开关 ⇒ ①红（守门失效逃逸）；重新引入死 import ⇒ ②红（tsc 非零）；
#   加回 clearSpotlightStep ⇒ ③④红；node/tsc 缺场 ⇒ ② skip ⛔ 假红（G158④/G165⑤ 同款纪律）。
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_WEB = ROOT / "apps" / "web"
_SRC = _WEB / "src"
_TSC = ROOT / "node_modules" / "typescript" / "lib" / "tsc.js"


def test_g166_1_tsconfig_gate_switches():
    """① 开关锚：noUnusedLocals + noEmitOnError 双开关在位（B264 前死 import 静默
    穿过构建——开关即守门本体；撤开关 = 守门失效逃逸）。"""
    t = (_WEB / "tsconfig.json").read_text(encoding="utf-8")
    assert '"noUnusedLocals": true' in t, "noUnusedLocals 开关缺位——死 import 守门失效"
    assert '"noEmitOnError": true' in t, "noEmitOnError 开关缺位——报错照 emit 回潮"


def test_g166_2_tsc_no_unused_locals_gate():
    """② tsc 主守门臂：node tsc --noEmit 全量零错（EXIT=0）——任何死 import/死名/
    死局部回潮 ⇒ TS6133/TS6192/TS6196 ⇒ 非零 ⇒ 红；node/tsc 缺场 skip ⛔ 假红。"""
    node = shutil.which("node")
    if node is None or not _TSC.exists():
        pytest.skip("node/tsc 缺场——本臂不判（⛔ 假红）")
    try:
        cp = subprocess.run(
            [node, str(_TSC), "--noEmit", "-p", "apps/web"],
            cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=300,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("tsc 守门超时（>300s）——构建期守门不可用")
    assert cp.returncode == 0, (
        f"tsc --noEmit 非零（{cp.returncode}）——死 import/死名回潮或新引入未用名：\n"
        f"{cp.stdout}\n{cp.stderr}"
    )


def test_g166_3_dead_function_uprooted():
    """③ 死函数不回潮锚：clearSpotlightStep（B199 遗孤——TS6133 在案 0 引用）
    全 src 连根拔——任何回潮即红（②同红——本臂钉源面防『撤开关+回潮』双逃逸）。"""
    for f in sorted(_SRC.glob("*.ts")):
        assert "clearSpotlightStep" not in f.read_text(encoding="utf-8"), \
            f"{f.name}：clearSpotlightStep 回潮——B264 已连根拔"


def test_g166_4_js_products_local():
    """④ js 产物本臂（G158④/G165⑤ 同款 local 判）：emit 产物在场 ⇒ 死函数已从
    产物消失（改 src 忘 emit ⇒ 本臂红）；缺场 ⇒ 本臂不判 ⛔ 假红。"""
    f = _WEB / "main.js"
    if f.exists():
        assert "clearSpotlightStep" not in f.read_text(encoding="utf-8"), \
            "main.js 仍含 clearSpotlightStep——src 已拔 emit 未随"
