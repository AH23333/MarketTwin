# tests/api/test_g172_b272_loop_wiring.py —— G172
# B272/D276（GP-02 文案诚实化 + GP-05 回流卡 + GP-06 定版池排除 bot）四臂：
# 08 卷「最值得下一刀三件事」余两项收口——② N/DSR 与成绩关系二选一收敛
# （本刀取 b 选项：文案诚实化——N 只展示、暂不折算正式成绩；真折算/冻结期
# 盲测为待拍板项 ⛔ 代拍）+ ③ SETTLED 后回流卡（reopen 服务端 D182 完整、
# UI 零接线——本刀 FE 接线收口）+ bot 退出定版奖牌池（GP-06 首选一刀）。
# ① e2e：注册+入季+种 bot+批量结算 → season_results 仅真玩家（bot 排除——
#    final_rank/medal/tier 人类池定版）+ 成就面（真玩家 survivor/medalist；
#    bot 零成就）+ bot 结算照走（players_out 计息诚实）。
# ② 服务端源码锚：定版池排除锚（bots.is_system_bot 单源）+ GP-02 文案诚实化
#    锚（panels-admin 术语速查——新诚实文案在场 + 旧失真文案 ⛔ 在场）+
#    docs/02 设计承诺现状注记锚。
# ③ FE 源码锚（GP-05）：api.ts reopenSeason + types.ts ReopenResultView +
#    panels-admin 续开钮 + panels-overview 回流卡 + panels-core switchSeason。
# ④ js 产物 local 臂（缺场 skip ⛔ 假红）。
# 变异候选：MA server 撤定版池排除 ⇒ ①红（bot 入 season_results + 零成就断言
# 咬）；MB panels-admin 复旧失真文案 ⇒ ②红；MC api.ts 撤 reopenSeason ⇒ ③红；
# MD panels-overview 撤回流卡 ⇒ ③红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"

SECRET = "witness-secret-D276"


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001/3000002 × 3 ts（定价/种 bot 面）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 23.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
                             close=D(str(c)), volume=10000, amount=None,
                             adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


def _write_probes(root: Path):
    """BLIND 快照（settle 服务端重算面）+ 干净 audit（G086 同款）。"""
    good = root / "b272-loop"
    good.mkdir(parents=True)
    (good / "snapshot.json").write_text(json.dumps({
        "season_id": "S2026Q1",
        "blind_bars": [
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-06", "close": "10.0"},
            {"symbol_id": "B4A71EB8E", "ts": "2026-01-07", "close": "11.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-06", "close": "20.0"},
            {"symbol_id": "BAAAA1111", "ts": "2026-01-07", "close": "22.0"},
        ],
        "reveal_schedule": [["2026-01-06", 1]],
    }), encoding="utf-8")
    (good / "audit.json").write_text(json.dumps(
        {"leak_clean": True, "brute_force_guard_clean": True}),
                                      encoding="utf-8")


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    _write_probes(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g172.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", tmp_path / "g172.db"
    srv_.shutdown()


def _post(url, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": SECRET})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _expected_metrics():
    px = {"B4A71EB8E": [10.0, 11.0], "BAAAA1111": [20.0, 22.0]}
    closes = [px["B4A71EB8E"], px["BAAAA1111"]]
    R = [[closes[j][i + 1] / closes[j][i] - 1.0 for j in range(2)] for i in range(1)]
    r = [(R[0][0] + R[0][1]) / 2.0 for i in range(1)]
    return {"sharpe": 0.0, "cum_ret": round(r[0], 6), "max_dd": 0.0}


def test_g172_1_settle_pool_excludes_bot_e2e(srv):
    """① e2e：种 bot + 批量结算 → 定版池仅真玩家（GP-06）：season_results
    bot ⛔ 行 + 真玩家 final_rank=1/GOLD/STEADY（100 万零交易——_tier_for(0%)
    =STEADY）+ 成就面真玩家 survivor/medalist、bot 零成就 + bot 结算照走。"""
    url, db = srv
    assert _post(url + "/season/S2026Q1/open", {})[0] == 200
    assert _post(url + "/player/register",
                 {"player_id": "alice", "display_name": "Alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/join", {"player_id": "alice"})[0] == 200
    assert _post(url + "/season/S2026Q1/bots",
                 {"strategy": "momentum", "count": 1,
                  "symbols": ["3000001", "3000002"]})[0] == 200
    code, s = _post(url + "/season/S2026Q1/settle",
                    {"client_claim": _expected_metrics()})
    assert code == 200, f"批量结算失败：{s}"
    # bot 结算照走（计息/强平诚实——仅定版名次/奖牌/成就面退出人类池）
    assert "bot-momentum-01" in s["players"], "bot 结算面 ⛔ 随排除消失"
    con = sqlite3.connect(str(db))
    rows = con.execute(
        "SELECT player_id, final_rank, medal, tier FROM season_results"
        " WHERE season_id='S2026Q1' ORDER BY player_id").fetchall()
    bot_res = con.execute(
        "SELECT COUNT(*) FROM season_results WHERE season_id='S2026Q1'"
        " AND player_id='bot-momentum-01'").fetchone()[0]
    human_ach = con.execute(
        "SELECT achievement_id FROM achievements WHERE season_id='S2026Q1'"
        " AND player_id='alice' ORDER BY achievement_id").fetchall()
    bot_ach = con.execute(
        "SELECT COUNT(*) FROM achievements WHERE season_id='S2026Q1'"
        " AND player_id='bot-momentum-01'").fetchone()[0]
    status = con.execute("SELECT status FROM seasons"
                         " WHERE season_id='S2026Q1'").fetchone()[0]
    con.close()
    assert status == "SETTLED"
    assert bot_res == 0, "GP-06 咬点：系统 bot ⛔ 定版池（变异 MA 撤排除 ⇒ 红）"
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [
        ("alice", 1, "GOLD", "STAR")], "人类池定版：唯一真玩家 rank1 金牌"
    assert [r[0] for r in human_ach] == ["medalist", "survivor"], \
        "真玩家定版成就（参与 + 奖牌）"
    assert bot_ach == 0, "GP-06 咬点：bot ⛔ 定版成就（survivor/medalist/tier_legend）"


def test_g172_2_gp02_copy_honesty_anchors():
    """② GP-02 文案诚实化源码锚：术语速查新诚实文案在场（N 只展示、暂不折算）
    + 旧失真文案 ⛔ 在场（「偷偷记账」「扣得越狠」——失真承诺根除）+ docs/02
    设计承诺现状注记（目标张力 vs 实现现状两分——⛔ 冒充已实现）。"""
    a = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    assert "暂不折算成绩" in a, "诚实文案锚：N 只展示、暂不折算正式成绩"
    assert "警惕「多试几次总有一次好看」" in a, "诚实文案锚：运气分警示人话"
    assert "偷偷记账" not in a, "旧失真文案根除（GP-02 主咬点——变异 MB ⇒ 红）"
    assert "扣得越狠" not in a, "旧失真承诺根除（正式成绩 ⛔ N 折算冒充）"
    d = (ROOT / "docs" / "02-玩法与产品设计.md").read_text(encoding="utf-8")
    assert "实现现状注记（B272）" in d, "docs/02 设计承诺现状注记在场"
    assert "尚未折算正式成绩" in d, "注记诚实：目标张力 ⛔ 冒充实现"


def test_g172_3_gp05_reopen_wiring_anchors():
    """③ GP-05 FE 源码锚：api.ts reopenSeason + types.ts ReopenResultView +
    panels-admin 续开钮 + panels-overview 回流卡 + panels-core switchSeason
    （服务端 reopen D182 完整、此前 UI 零接线——本刀接线收口）。"""
    a = (SRC / "api.ts").read_text(encoding="utf-8")
    assert "reopenSeason(sid: string): Promise<ReopenResultView>" in a, \
        "api.reopenSeason 端点词汇（变异 MC ⇒ 红）"
    assert "/season/${sid}/reopen" in a, "reopen 路径锚"
    t = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "export interface ReopenResultView" in t, "ReopenResultView 类型"
    m = (SRC / "panels-admin.ts").read_text(encoding="utf-8")
    assert '"续开下一季"' in m, "主控台续开钮"
    assert "api.reopenSeason(curSid())" in m, "主控台续开接线"
    o = (SRC / "panels-overview.ts").read_text(encoding="utf-8")
    assert "本季已收口——下一季从这里回来" in o, "总览回流卡标题（变异 MD ⇒ 红）"
    assert "api.reopenSeason(SEASON)" in o, "回流卡续开接线"
    c = (SRC / "panels-core.ts").read_text(encoding="utf-8")
    assert "export function switchSeason(newSid: string): void" in c, \
        "switchSeason 保参换季单源"
    s = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    assert "if not _bots.is_system_bot(row[0])" in s, \
        "定版池 bot 排除单源锚（GP-06 刀——变异 MA ⇒ 红）"
    assert "B272/D276（GP-06 刀）" in s, "GP-06 刀注释锚"


def test_g172_4_js_artifacts_local():
    """④ js 产物 local 臂（缺场 skip ⛔ 假红）：回流卡/续开钮/reopenSeason/
    switchSeason/诚实文案编译产物在场。"""
    for rel, needle in [
        ("panels-overview.js", "本季已收口——下一季从这里回来"),
        ("panels-admin.js", "续开下一季"),
        ("panels-admin.js", "暂不折算成绩"),
        ("api.js", "reopenSeason"),
        ("panels-core.js", "switchSeason"),
    ]:
        p = WEB / rel
        if not p.exists():
            continue
        assert needle in p.read_text(encoding="utf-8"), f"{rel} 产物缺锚：{needle}"
