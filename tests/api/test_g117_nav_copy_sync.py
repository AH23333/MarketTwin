"""G117（B214/D221）：页签名随动文案棘轮——B211 导航重构后的玩家面指路漂移清
（服务端 QUESTS 四任务 + web 十处旧指路——含 B209 口令迁移漏网 copy.ts 401 文案）。

四臂：
  ① 服务端 QUESTS：旧页签名/旧面板名（「账号」tab/「交易台」/「两融借款」tab/「结算排名」/
    「T1 工作台」（积木回测）= 0；新页签名（我的·账号/交易页/我的·两融借款/排行页/
    策略工作台）在位；
  ② web 旧指路 = 0：「账号」tab/「账号」页/「交易台」顶部（B209 口令迁移漏网）/「结算排名」
    在 panels/main/copy 三件玩家面文件；
  ③ 新指路在位：「我的·账号」≥7、「游戏主控台」口令位、「排行」毕业指路；
  ④ 跨语言一致性：teaching Q1/Q2 task 文案含 PANEL_LABEL 页签名（spotlight 去重语义
    ——tip.includes(label) 不重复包装的前提是文案与页签名同形）。
"""

from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"
PANELS_MODULES = ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")   # B219/D225 拆分域模块


def _panels_family() -> str:
    """B219/D225 拆分随动：域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join((SRC / f).read_text(encoding="utf-8") for f in PANELS_MODULES)


def test_g117_1_server_quests() -> None:
    """① teaching.py QUESTS 旧名清零 + 新页签名在位。"""
    text = (ROOT / "packages" / "api" / "teaching.py").read_text(encoding="utf-8")
    for stale in ("到「账号」tab", "到「交易台」", "到「两融借款」tab", "「结算排名」（盲池分位",
                  "「T1 工作台」（积木回测）"):
        assert stale not in text, f"QUESTS 旧指路残留：{stale}"
    for fresh in ("到「我的·账号」（或开局页）", "到「交易」页：挑一只标的", "到「我的·两融借款」：借入",
                  "「排行」页（盲池分位", "「策略工作台」积木回测", "「我的·教学关」——市场与回测陷阱问答"):
        assert fresh in text, f"新页签名指路缺：{fresh}"


def test_g117_2_web_stale_zero() -> None:
    """② web 玩家面旧指路清零（panels/main/copy）。"""
    for fname in ("panels.ts", "main.ts", "copy.ts", *PANELS_MODULES):   # B219：拆分模块入扫（barrel 无内容亦扫）
        text = (SRC / fname).read_text(encoding="utf-8")
        for stale in ("「账号」tab", "「账号」页", "「交易台」顶部", "去「结算排名」"):
            assert stale not in text, f"{fname} 旧指路残留：{stale}"


def test_g117_3_fresh_paths() -> None:
    """③ 新指路在位。"""
    panels = _panels_family()
    assert panels.count("「我的·账号」") >= 7, "panels 我的·账号 指路 ≥7"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "去「排行」看排行榜" in main, "grad 毕业指路随 B211 页签名"
    assert "回「交易」继续冲段位" in main
    copy_ts = (SRC / "copy.ts").read_text(encoding="utf-8")
    assert "管理口令在「游戏主控台」输入" in copy_ts, "B209 口令位随动（401 文案漏网收口）"


def test_g117_4_cross_language_label_sync() -> None:
    """④ 跨语言一致性——QUESTS task 页签名与 PANEL_LABEL 同形（spotlight 去重前提）。"""
    teaching = (ROOT / "packages" / "api" / "teaching.py").read_text(encoding="utf-8")
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    m = re.search(r'"p-auth": "([^"]+)"', main) if (re := __import__("re")) else None
    assert m and m.group(1) == "我的·账号", "PANEL_LABEL p-auth = 我的·账号"
    assert "到「我的·账号」（或开局页）" in teaching, "Q1 task 用同形页签名（⛔ 空格异形——includes 去重失效）"
    assert "到「交易」页：挑一只标的" in teaching, "Q2 task 用页签名「交易」"
    assert '"p-trade": "交易"' in main
