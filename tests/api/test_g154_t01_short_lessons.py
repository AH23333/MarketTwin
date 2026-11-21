# tests/api/test_g154_t01_short_lessons.py —— G154 做空教学双关（关 16/17）
# 数据源（B252/T-01 · 卷 20 成品——「做空四动作上线但教学零覆盖」收口）。
# 判据：关 16 体验关 = SHORT/COVER 全链亲手触发（skip ⛔ 过——纪律③）；关 17
# 判定关 = 130% 维保线三选项数字三验（仅 r16 过——explanation 含 "1.25" 与
# "130"）；LEVEL_ORDER 17 键（卷 20 雷② 资产沉睡防线）；g049 扩名册（卷 20
# 雷①：扩名单正解 ⛔ 放宽/删断言）；卷 19 §五互指回收（融券四条 lesson 解封
# 16/16/17/16 + B251 强平回执「去上课 → 关 17」延后欠账回收）；关 17 机检
# 同源直调 kernel.shorts（⛔ 重实现公式——K016 族防线，恰等 1.30 不触发白盒
# ——loan.check_margin_call 0.30 边界对称）。
# 变异候选：LEVEL_ORDER 漏加 16/17（资产沉睡）⇒ arm 1/4 红；copy.ts 融券
# lesson 回撤 ⇒ arm 5 红（G152⑤ 同咬）；check_17 重实现形（⛔ kernel 直调）
# ⇒ arm 6 红。
import json
import re
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-G154"
ROOT = Path(__file__).resolve().parents[2]
TEACHING_PY = (ROOT / "packages" / "api" / "teaching.py").read_text(encoding="utf-8")
CHECKS_PY = (ROOT / "packages" / "levels" / "checks.py").read_text(encoding="utf-8")
G049_PY = (ROOT / "tests" / "levels" / "test_g049_checks.py").read_text(encoding="utf-8")
G091_PY = (ROOT / "tests" / "api" / "test_g091_teaching_interactive.py").read_text(encoding="utf-8")
COPY_TS = (ROOT / "apps" / "web" / "src" / "copy.ts").read_text(encoding="utf-8")
TRADE_TS = (ROOT / "apps" / "web" / "src" / "panels-trade.ts").read_text(encoding="utf-8")
TEACH_TS = (ROOT / "apps" / "web" / "src" / "panels-teach.ts").read_text(encoding="utf-8")


@pytest.fixture()
def srv(tmp_path):
    # 教学面零库表零会话（B178 纪律——卷 20 雷③）：无需 live_store，纯教学端点。
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g154.db", secret=SECRET)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _post(url, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _attempt(srv, level, answer):
    return _post(srv + f"/teaching/level/{level}/attempt", {"answer": answer})


def test_g154_1_levels_list_17_chain_and_hygiene(srv):
    """① 验收 1：17 关顺序链 + 16/17 标题可读 + 公开面答案零泄漏。"""
    s, r = _get(srv + "/teaching/levels")
    assert s == 200
    lv = r["levels"]
    assert [x["level"] for x in lv] == list(range(1, 18)), \
        f"关卡链意外: {[x['level'] for x in lv]}"           # 卷 20 雷②：LEVEL_ORDER 沉睡防线
    by_no = {x["level"]: x for x in lv}
    assert by_no[16]["title"] == "先卖后买：倒着做一把"
    assert by_no[16]["kind"] == "action"
    assert by_no[17]["title"] == "130%：倒着做的安全绳"
    assert by_no[17]["kind"] == "choice"
    # 公开面卫生（G091 同款——⛔ 私键下发）
    for n in (16, 17):
        s, p = _get(srv + f"/teaching/level/{n}")
        assert s == 200
        assert set(p.keys()) == {"level", "kind", "title", "task", "scenario", "options"}
        for bad in ("_correct", "_wrong", "_explanation", "outcome"):
            assert bad not in repr(p), f"关 {n} 公开面泄私键 {bad}"
    s, _ = _get(srv + "/teaching/level/18")
    assert s == 404                                            # 18 未定义


def test_g154_2_level16_action_skip_not_pass(srv):
    """② 验收 2 + 纪律③：关 16 skip ⇒ passed=false；short-cover ⇒ 过 + 引擎证据。"""
    s, r = _attempt(srv, 16, "skip")
    assert s == 200 and r["passed"] is False                   # ⛔ 跳过不算会
    assert "开仓回补没有发生" in r["outcome"]
    s, r = _attempt(srv, 16, "short-cover")
    assert s == 200 and r["passed"] is True
    assert "SHORT 成交" in r["outcome"] and "COVER 成交" in r["outcome"]
    assert "维保比例一直在 130% 线上" in r["outcome"]
    assert r["engine"]["check_passed"] is True                # 双成交 + 零拒单 fixture
    assert r["engine"]["evidence"]["fills_short"] == "1"
    assert r["engine"]["evidence"]["fills_cover"] == "1"
    assert r["engine"]["evidence"]["rejects"] == "0"


def test_g154_3_level17_three_options_only_r16(srv):
    """③ 验收 3：三选项各打一次仅 r16 过；explanation 含 "1.25" 与 "130"。"""
    s, r = _attempt(srv, 17, "r14")
    assert s == 200 and r["passed"] is False
    assert "1.43 还在 1.30 上方三毛" in r["explanation"]        # 贴线焦虑 ⛔ 触发条件
    s, r = _attempt(srv, 17, "neg")
    assert s == 200 and r["passed"] is False
    assert "远早于爆仓触发" in r["explanation"]
    s, r = _attempt(srv, 17, "r16")
    assert s == 200 and r["passed"] is True
    assert "1.25" in r["explanation"] and "130" in r["explanation"]   # 验收 3 逐字
    assert "恰等 1.30 不触发" in r["explanation"]                 # 边界语义（loan 对称）
    assert r["engine"]["check_passed"] is True
    assert r["engine"]["evidence"]["ratio"] == "1.25"
    assert r["engine"]["evidence"]["line"] == "1.30"
    assert r["engine"]["evidence"]["liquidated"] == "1"


def test_g154_4_source_anchors_registry_and_order():
    """④ 源码锚：_LEVELS 16/17 卷 20 逐字 + LEVEL_ORDER 17 键 + 证据/回执文案
    + 注册表 + g049 扩名册 + g091 扩链 + QUESTS「知识角 17 关」随动。"""
    # teaching.py：关 16/17 注册（kind/title/_correct——卷 20 成品锚）
    assert '"kind": "action", "title": "先卖后买：倒着做一把"' in TEACHING_PY
    assert '"kind": "choice", "title": "130%：倒着做的安全绳"' in TEACHING_PY
    assert '"_correct": "short-cover"' in TEACHING_PY
    assert '"_correct": "r16"' in TEACHING_PY
    # LEVEL_ORDER 显式名单含 16/17（卷 20 雷②）
    m = re.search(r"LEVEL_ORDER = \[(.*?)\]", TEACHING_PY, re.S)
    assert m, "LEVEL_ORDER 未定位"
    order = [int(x) for x in re.findall(r"\d+", m.group(1))]
    assert order == list(range(1, 18)), f"LEVEL_ORDER 意外: {order}"
    # _ENGINE_EVIDENCE 16/17 + _OUTCOME_TEXT 16（fixture B 路 + 配套行逐字）
    assert '16: dict(fills_short=' in TEACHING_PY
    assert '17: dict(cash="200000", short_qty="10000", short_entry="10.00", price="16.00")' in TEACHING_PY
    assert '"short-cover": "SHORT 成交（借券卖出——先拿现金）' in TEACHING_PY
    # checks.py：注册表 16/17
    assert "16: check_16_short_cover_roundtrip," in CHECKS_PY
    assert "17: check_17_short_liquidation_line," in CHECKS_PY
    # g049 扩名册（卷 20 雷①：扩名单正解 ⛔ 放宽成 >= 或删断言）
    assert "assert sorted(LEVELS.keys()) == [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 16, 17]" in G049_PY
    # g091 顺序链随动
    assert "list(range(1, 18))" in G091_PY
    # QUESTS 毕业指路随动（玩家面 ⛏ 15 关残留）
    assert "知识角 17 关" in TEACHING_PY


def test_g154_5_vol19_crossref_and_fe_recovery():
    """⑤ 卷 19 §五互指 + FE 欠账回收：融券四条 lesson 解封（G152⑤ 守门——本臂
    消费锚）+ B251 强平回执「去上课 → 关 17」+ 知识角 17 关文案 + 15 关残留归零。"""
    # copy.ts 四条解封指向（16/16/17/16——卷 20 §五映射；目标合法性 G152⑤ 守门）
    assert 'lesson: { level: 16, label: "关 16「先卖后买：倒着做一把」" }' in COPY_TS
    assert COPY_TS.count('level: 16, label: "关 16「先卖后买：倒着做一把」"') == 3   # SHORTING_DISABLED/SHORT/BORROW
    assert 'lesson: { level: 17, label: "关 17「130%：倒着做的安全绳」" }' in COPY_TS   # INSUFFICIENT_MARGIN
    # B251 延后欠账回收：强平回执 lesson 按钮（focusTeachLevel(17)——B251/G152⑤ 纪律）
    assert 'text: "去上课 → 关 17「130%：倒着做的安全绳」"' in TRADE_TS
    assert "focusTeachLevel(17)" in TRADE_TS
    # panels-teach 知识角折叠区文案随动（玩家面）
    assert "17 关问答" in TEACH_TS
    # 15 关玩家面残留归零（panels-teach 玩家串；历史注释 ⛏ 扫描面）
    assert "15 关问答" not in TEACH_TS


def test_g154_6_engine_samesource_and_boundary():
    """⑥ 引擎同源锚 + 边界白盒：check_17 直调 kernel.shorts（⛔ 重实现——K016
    族防线）；恰等 1.30 不触发（loan.check_margin_call 0.30 边界对称）；三验表
    复算（14.00→1.43 / 15.00→1.33 / 16.00→1.25）；check_16 fixture 键形白盒。"""
    # 同源锚：关 17 段 kernel 直调三入口（⛔ 独立重算形）
    seg = re.search(r"def check_17_short_liquidation_line.*?(?=\n\n\n|\nLEVELS|\Z)",
                    CHECKS_PY, re.S)
    assert seg, "check_17 段未定位"
    body17 = seg.group(0)
    assert "from kernel.shorts import" in body17
    assert "short_maintenance_ratio(st, price_for)" in body17
    assert "liquidate_shorts(st, price_for, profile_for)" in body17
    assert "SHORT_MAINTENANCE_RATIO" in body17
    assert re.search(r"assets\s*/\s*liab|cash\s*/\s*", body17) is None, \
        "⛔ 关 17 段出现独立重算形（同源直调防线——K016）"
    # 白盒：三验表复算（卷 20 §三——对 short_maintenance_ratio money 两位手工复算）
    from levels.checks import check_16_short_cover_roundtrip, check_17_short_liquidation_line
    r16 = check_17_short_liquidation_line(cash="200000", short_qty="10000",
                                          short_entry="10.00", price="16.00")
    assert r16.passed is True and r16.evidence["ratio"] == "1.25"
    r14 = check_17_short_liquidation_line(cash="200000", short_qty="10000",
                                          short_entry="10.00", price="14.00")
    assert r14.passed is False and r14.evidence["ratio"] == "1.43"      # 安全
    r15 = check_17_short_liquidation_line(cash="200000", short_qty="10000",
                                          short_entry="10.00", price="15.00")
    assert r15.passed is False and r15.evidence["ratio"] == "1.33"      # 贴线仍安全
    # 恰等不触发边界（ratio == 1.30 恰等 ⇒ 无强平——loan 0.30 边界对称）
    eq = check_17_short_liquidation_line(cash="130000", short_qty="10000",
                                         short_entry="10.00", price="10.00")
    assert eq.passed is False and eq.evidence["ratio"] == "1.30"
    assert eq.evidence["liquidated"] == 0
    # check_16 白盒：双成交零拒单 ⇒ True；skip 臂（rejects 非空）⇒ False
    ok = check_16_short_cover_roundtrip(
        fills_short=[{"sym": "600165", "qty": 500, "side": "SHORT"}],
        fills_cover=[{"sym": "600165", "qty": 500, "side": "COVER"}], rejects=[])
    assert ok.passed is True
    bad = check_16_short_cover_roundtrip(fills_short=[], fills_cover=[], rejects=["X"])
    assert bad.passed is False
