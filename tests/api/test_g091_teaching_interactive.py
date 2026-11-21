# tests/api/test_g091_teaching_interactive.py —— G091 教学关互动化
# （B178/D188——question 拍板「互动化重做」）。判据：关卡链 13 关元数据
# （1-13 顺序 + kind 三类合法）+ 单关公开面答案零泄漏（⛔ _correct/_wrong/
# explanation/outcome 私键——attempt 前答案不下发）+ 体验关触发即过（L1 涨停
# 拒单 LIMIT_UP_NO_FILL/L2 T+1 T1_RESTRICT/L4 停牌挂起 HALTED_PENDING——
# 引擎证据随判定下发）+ 判定关对拍（L3 拆股连续 jump 0.005/L7 过拟合对错双臂
# ——机检判 FAIL 与玩家预期一致/L8 金丝雀/L11 前视 violations=1/L12 强平
# margin-call/L13 成本侵蚀 cost-drag）+ 阅读关诚实缺省（L9 check_passed=None
# ——G049：关 9 = 诊断展示 ⛔ 机检范围）+ 边界（缺 answer 400/非法选项 400/
# 未知关 404/未知关 payload 404/非数字关 400）+ 公开面（⛔ secret——教学无状态）。
# 变异候选：level_payload 泄 _correct ⇒ 泄漏臂红；attempt 判定丢引擎同源
# （另立逻辑）⇒ 引擎证据臂红；体验关 passed 恒 True（skip 也过）⇒ 触发臂红；
# L9 伪装机检（check_passed 非 None）⇒ 阅读关诚实臂红。
import json
import threading
import urllib.error
import urllib.request

import pytest

from api.server import make_server

SECRET = "witness-secret-B178"


@pytest.fixture()
def srv(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g091.db",
                       secret=SECRET)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _call(base: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(base + path, method=method)
    req.add_header("Content-Type", "application/json")
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(req, data=data, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_g091_levels_list_and_payload_hygiene(srv):
    # 关卡链 + 公开面答案零泄漏 + 未知关/坏关号（⛔ secret——教学公开面）
    s, r = _call(srv, "GET", "/teaching/levels")
    assert s == 200
    lv = r["levels"]
    assert [x["level"] for x in lv] == list(range(1, 18))       # 1-17 顺序链（B179 +L14/L15；B252/T-01 +L16/L17 做空双关——卷 20）
    assert all(x["kind"] in ("action", "choice", "read") for x in lv)
    s, p = _call(srv, "GET", "/teaching/level/1")
    assert s == 200
    assert set(p.keys()) == {"level", "kind", "title", "task", "scenario", "options"}
    leak = repr(p)
    for bad in ("_correct", "_wrong", "_explanation", "outcome"):
        assert bad not in leak, f"公开面泄私键 {bad}"               # ⛔ 答案下发
    assert p["options"] and all("id" in o and "label" in o for o in p["options"])
    s, _ = _call(srv, "GET", "/teaching/level/99")
    assert s == 404                                              # 未知关
    s, _ = _call(srv, "GET", "/teaching/level/abc")
    assert s == 400                                              # 坏关号


def test_g091_action_levels_trigger_engine(srv):
    # 体验关：亲手触发即过（skip/wait 臂不过——触发是课）+ 引擎证据随判定下发
    s, r = _call(srv, "POST", "/teaching/level/1/attempt", {"answer": "buy"})
    assert s == 200 and r["passed"] is True
    assert "LIMIT_UP_NO_FILL" in r["outcome"]
    assert r["engine"]["check_passed"] is True                   # 机检正确处置拒单
    assert r["engine"]["evidence"]["fills"] == "0" and r["engine"]["evidence"]["cash_delta"] == "0"
    s, r = _call(srv, "POST", "/teaching/level/1/attempt", {"answer": "skip"})
    assert s == 200 and r["passed"] is False                     # ⛔ 不触发也过
    s, r = _call(srv, "POST", "/teaching/level/2/attempt", {"answer": "sell-today"})
    assert s == 200 and r["passed"] is True and "T1_RESTRICT" in r["outcome"]
    s, r = _call(srv, "POST", "/teaching/level/4/attempt", {"answer": "buy"})
    assert s == 200 and r["passed"] is True and "HALTED_PENDING" in r["outcome"]


def test_g091_choice_levels_verdict_match(srv):
    # 判定关：玩家预期与引擎判决对拍（对错双臂）+ 阅读关诚实缺省
    s, r = _call(srv, "POST", "/teaching/level/3/attempt", {"answer": "flat"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["evidence"]["jump"] == "0.005"            # 拆股日跨日连续
    s, r = _call(srv, "POST", "/teaching/level/7/attempt", {"answer": "overfit"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["check_passed"] is False                  # 机检判 FAIL 一致
    s, r = _call(srv, "POST", "/teaching/level/7/attempt", {"answer": "alpha"})
    assert s == 200 and r["passed"] is False                     # 错臂
    s, r = _call(srv, "POST", "/teaching/level/8/attempt", {"answer": "fail"})
    assert s == 200 and r["passed"] is True and r["engine"]["check_passed"] is False
    s, r = _call(srv, "POST", "/teaching/level/11/attempt", {"answer": "fail"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["evidence"]["lookahead_violations"] == "1"
    s, r = _call(srv, "POST", "/teaching/level/12/attempt", {"answer": "call"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["evidence"]["risk"] == "margin-call"
    s, r = _call(srv, "POST", "/teaching/level/13/attempt", {"answer": "drag"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["evidence"]["verdict"] == "cost-drag"
    # L14（B179）：正式成绩只认服务端重跑（对错双臂 + 引擎证据 I4 信号-only）
    s, r = _call(srv, "POST", "/teaching/level/14/attempt", {"answer": "server"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["evidence"]["authority"] == "server"
    s, r = _call(srv, "POST", "/teaching/level/14/attempt", {"answer": "client"})
    assert s == 200 and r["passed"] is False
    s, r = _call(srv, "POST", "/teaching/level/9/attempt", {"answer": "read"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["check_passed"] is None                   # 阅读关诚实缺省
    # L15（B179）：T2 边界指路阅读关——诚实缺省同 L9
    s, r = _call(srv, "POST", "/teaching/level/15/attempt", {"answer": "read"})
    assert s == 200 and r["passed"] is True
    assert r["engine"]["check_passed"] is None


def test_g091_attempt_boundaries(srv):
    # 边界：缺 answer 400 / 非法选项 400 / 未知关 404 / 坏 body 400
    s, r = _call(srv, "POST", "/teaching/level/5/attempt", {})
    assert s == 400 and "answer" in r["error"]
    s, r = _call(srv, "POST", "/teaching/level/5/attempt", {"answer": "bogus"})
    assert s == 400 and "非法选项" in r["error"]
    s, _ = _call(srv, "POST", "/teaching/level/99/attempt", {"answer": "x"})
    assert s == 404
    s, _ = _call(srv, "POST", "/teaching/level/abc/attempt", {"answer": "x"})
    assert s == 400
