# tests/api/test_g191_b293_rank_hero.py —— G191 总览实时名次块棘轮（B293/游戏性）
# 背景：竞技目标只藏在排行页——总览首屏看不到「我现在第几、离上一名多远」。
# 判据：
#   ① 拉取闸：仅已入季玩家（`if (pid && joined)` + api.leaderboard(SEASON)）——
#      游客不拉（不入榜）；拉取后二次 ovRenderSeq 竞态检查。
#   ② 名次徽章：`第 ${my.rank} 名 / 共 ${lb.count} 人` + title 诚实注记
#      （实时含 AI / 定版以放榜成绩单为准）。
#   ③ 落差：上一名 = rank === my.rank - 1；差 = ahead.equity − my.equity；
#      并列/第 1 名分支（⛔ 负差假文案）。
#   ④ 诚实缺省：lb 不可得/未上榜 ⇒ 整块省略（⛔ 假名次）；跳转按钮 goto p-leaderboard。
#   ⑤ 证据档：scratch 走查（第 7 名/共 12 人 + 并列 + 跳排行 + 移动 390）。
# 变异候选：游客也拉榜 ⇒ ①红；差式方向反 ⇒ ③红；缺省改假名次 ⇒ ④红。
import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SRC = (_ROOT / "apps" / "web" / "src" / "panels-overview.ts").read_text(encoding="utf-8")


def test_g191_1_fetch_gate_joined_only():
    """① 仅已入季玩家拉榜 + 二次竞态检查（B295 随动：canRank 追加 !isGuestPlayer——
    游客账户服务端不入榜，⛔ 白拉）。"""
    assert "const canRank = !!pid && joined && !isGuestPlayer();" in _SRC
    assert 'if (canRank) {\n    try { lb = await api.leaderboard(SEASON); }' in _SRC
    seg = _SRC.split("let lb: LeaderboardView | null = null;", 1)[1]
    assert "if (mySeq !== ovRenderSeq) return;   // 名次拉取后二次竞态检查" in seg


def test_g191_2_rank_badge_honest_title():
    """② 名次徽章 + 实时/定版口径注记。"""
    assert "第 ${my.rank} 名 / 共 ${lb.count} 人" in _SRC
    assert "实时排名（含 AI 对手）——定版以放榜成绩单为准" in _SRC


def test_g191_3_gap_direction_and_branches():
    """③ 距上一名方向 + 并列/第 1 分支。"""
    assert "lb.entries.find((e) => e.rank === my.rank - 1)" in _SRC
    assert "const gap = aheadEq - myEq;" in _SRC
    assert "与上一名并列——下一笔交易就可能反超" in _SRC
    assert "暂列第 1 名——守住" in _SRC


def test_g191_4_no_fake_and_nav():
    """④ 不可得/未上榜整块省略 + 跳转排行。"""
    assert "if (lb) {\n      const my = lb.entries.find((e) => e.player_id === pid);" in _SRC
    assert 'goRank.addEventListener("click", () => goto("p-leaderboard"));' in _SRC
    assert "看完整排行 →" in _SRC


def test_g191_5_evidence_report():
    """⑤ 走查证据档（第 7 名/共 12 人 + 并列 + 移动 390 + 零 pageerror）。"""
    rep = _ROOT / "probes" / "b293-rank-hero" / "report.json"
    data = json.loads(rep.read_text(encoding="utf-8"))
    w = data["walkthrough"]
    assert w["rank_line"][0].startswith("第 7 名 / 共 12 人")
    assert w["view_rank_btn"] is True
    assert w["mobile_scroll_width"] == 390
    assert w["pageerrors"] == []
