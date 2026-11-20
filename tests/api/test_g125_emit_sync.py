"""G125（B223/D229）：数据同步一致性审计棘轮——emit 产物计数钉 + contracts 新鲜度钉。
审计批产线（用户令「检查是否有数据同步、一致性问题」——五大同步面全过后守门补位）：
  ① parity_pin：apps/web/src/*.ts 件数（19）== work/02 顶部快照「emit 产物 N 件」声明
    （账面漂移防线——本批 9→19 勘误实证：B219 拆分后模板沿用拆分前口径未随动）；
  ② contracts_freshness：已提交 packages/contracts/generated/contracts.ts ==
    generate() 现跑（G008 缺口补位——生成器改后忘重生 ⇒ 静默漂移防线）；
  ③ js_products_local：emit 产物在场 ⇒ src↔js 逐名对齐（X.ts → X.js 恰 19 对——
    gitignored 工作树产物；缺场 ⇒ 本臂不判 ⛔ 假红（fresh clone 无产物场景））。"""

from __future__ import annotations
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
WEB = ROOT / "apps" / "web"
SRC_COUNT = 19   # B219 拆分后口径（19 src → 19 js）


def test_g125_1_parity_pin() -> None:
    """① src 件数 == 02 顶部快照声明（账面计数钉）。"""
    ts = sorted(SRC.glob("*.ts"))
    assert len(ts) == SRC_COUNT, f"src/*.ts 件数漂移：{len(ts)} ≠ {SRC_COUNT}"
    doc = (ROOT / "work" / "02-交接文档.md").read_text(encoding="utf-8")
    m = re.search(r"emit 产物 (\d+) 件", doc)
    assert m, "02 顶部快照「emit 产物 N 件」声明在位"
    assert int(m.group(1)) == len(ts), \
        f"02 声明 {m.group(1)} 件 ≠ src 实际 {len(ts)} 件（账面漂移）"


def test_g125_2_contracts_freshness() -> None:
    """② committed contracts.ts == generate() 现跑（生成物新鲜度钉）。"""
    from contracts.generate import generate
    committed = (ROOT / "packages" / "contracts" / "generated" / "contracts.ts").read_text(encoding="utf-8")
    assert committed == generate(), "contracts.ts 漂移——重生：python packages/contracts/generate.py（write_generated）"


def test_g125_3_js_products_local() -> None:
    """③ emit 产物在场 ⇒ src↔js 逐名对齐（本地工作树臂）。"""
    js = sorted(p.name for p in WEB.glob("*.js"))
    if not js:
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红）
    expect = sorted(p.name[:-3] + ".js" for p in SRC.glob("*.ts"))
    assert js == expect, f"src↔js 逐名不对齐：{set(js) ^ set(expect)}"
