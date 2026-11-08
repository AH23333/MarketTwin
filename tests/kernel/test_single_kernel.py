# tests/kernel/test_single_kernel.py —— G010 单一内核（I1）静态 grep 证人 + 变异臂
# 判据（work/05 G010）：三盘 + 回测都 import kernel；写第二份成本实现 ⇒ grep 红。
# MVP 范围：仓库现只有 kernel/profiles/tests ⇒ 先钉「生产代码面 ⛔ 第二份成本实现」；
# 随 M1 模块增多（data/synth/blind/backtest/apps）扫描面自然扩大（本测试 glob 自动覆盖）。
# 口径：tests/** 内的变异体 = 仪器假实现，合法（白名单）；packages/(kernel|profiles) 是费率唯一主人。
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]

# 成本实现的指纹：函数名 + 费率字面量
FINGERPRINTS = [
    r"def\s+compute_costs",
    r"stamp_tax_rate\s*=\s*D?e?c?i?m?a?l?\(?['\"]0\.0005",
    r"handling_rate\s*=.*0\.0000341",
    r"regulatory_rate\s*=.*0\.00002",
    r"sec_fee_rate\s*=.*20\.60",
    r"finra_taf_per_share\s*=.*0\.000195",
]


def _scan_roots():
    """生产代码面：packages/**（⛔ kernel、profiles 两个合法主人）+ apps/** + pipelines/**。"""
    hits = []
    for base in ("packages", "apps", "pipelines"):
        d = ROOT / base
        if not d.exists():
            continue
        for f in d.rglob("*.py"):
            rel = f.relative_to(ROOT).as_posix()
            if rel.startswith("packages/kernel/") or rel.startswith("packages/profiles/"):
                continue
            hits.append(f)
    return hits


def _grep_second_impl(files):
    offenders = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        for pat in FINGERPRINTS:
            if re.search(pat, text):
                offenders.append((f.relative_to(ROOT).as_posix(), pat))
    return offenders


def witness_g010(files):
    offenders = _grep_second_impl(files)
    assert offenders == [], f"发现第二份成本实现（违反 I1）：{offenders}"


def test_g010_positive():
    witness_g010(_scan_roots())


def test_g010_mutation_second_impl(tmp_path):
    """变异臂：临时写一颗第二份成本实现 ⇒ grep 必须抓到（红在 I1 那一维）。"""
    fake = ROOT / "packages" / "_mutation_probe_pkg"
    fake.mkdir(exist_ok=True)
    probe = fake / "second_impl_probe.py"
    try:
        probe.write_text(
            "def compute_costs(notional, qty, side, profile):\n"
            "    stamp_tax_rate = Decimal('0.0005')\n"
            "    return 0\n",
            encoding="utf-8")
        files = _scan_roots()
        assert any("second_impl_probe" in str(f) for f in files), "扫描面没覆盖到变异体（假证人）"
        with pytest.raises(AssertionError):
            witness_g010(files)
    finally:
        # 清理变异体（⛔ 留在仓里 —— 它是仪器不是产品；try/finally 保证红过也删）
        probe.unlink(missing_ok=True)
        try:
            fake.rmdir()
        except OSError:
            pass
