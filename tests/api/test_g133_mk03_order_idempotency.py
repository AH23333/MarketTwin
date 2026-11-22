# tests/api/test_g133_mk03_order_idempotency.py —— G133 MK-03 order_id 幂等去重（B231/D237）
# 判据：显式 order_id = 幂等键——同键重放返回首笔回执（逐键深等）+ 恰一执行
#（⛔ 双扣款/双持仓/双卖）；claim-first（INSERT OR IGNORE 先占键）：并发双发
# 恰一执行；闸拒绝路径（校验 400）在 claim 前 ⇒ 键不烧；claim 后崩溃 = NULL
# 回执行 ⇒ 同键再 POST 409「正在处理中」（毫秒级窗——运维 DELETE response
# IS NULL 可恢复——残余如实留档 D237）。
# 缺省派生 oid = 非幂等（每 POST = 独立新单——同 bar 加仓语义既有测试零漂移）。
# 卖侧幂等（T+1）：sell 信号日 = buy 成交日 ⇒ exec 新日 step 先解锁 T+1 再卖。
# B261/V-07+V-08（D267/G163——G133 八臂扩十一臂）：⑨ claim 后闸拒 = 占键回滚
#（跳日 400 带 oid ⇒ 同 oid 相邻日重试 200——close 不 commit 实证）；⑩ 跨玩家
# 同 oid 独立成交（PK 含 player_id——零 squatting DoS 零证人的补证）；⑪ 注记锚
#（409 依赖单进程假设 + 回执保留策略 = 首笔回执永久——跨 settle/archive/reopen
# ⛔ archive 清退（reopen 循环旧 oid 复用双执行风险））。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D237"
P = cn_a_profile()


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14（每日 o=h=l=c）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, day in enumerate(["2026-01-05", "2026-01-06", "2026-01-07",
                             "2026-01-08", "2026-01-09"]):
        c = 10.0 + i
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts=day, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g133.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# ---------------- 八臂（全服务面——trade 端点幂等语义）+ B261 三臂 ----------------
def test_g133_buy_replay_returns_first_receipt(srv):
    """① 买入重放返回首笔回执：同 order_id 二连 POST ⇒ 二回执逐键深等 +
    恰一扣款（现金锚 998894.99——exec 01-06 @11.0，G055/G132 同款锚）。"""
    body = {"symbol_id": "3000001", "qty": 100,
            "trade_date": "2026-01-05", "order_id": "B1"}
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy", body)
    assert code == 200 and len(o1["fills"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy", body)   # 网络重放面
    assert code == 200 and o2 == o1                       # 首笔回执逐键深等
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("998894.99")   # 恰一扣款（⛔ 双扣）


def test_g133_concurrent_double_fire_single_charge(srv):
    """② 并发双发恰一执行：双线程同 order_id 同时 POST——后到者阻塞至先到者
    commit 后取回首笔回执（claim-first 并发安全实锤）。"""
    out = {}
    bar = threading.Barrier(2)

    def _fire(tag):
        bar.wait()
        out[tag] = _post(srv + "/season/S2026Q1/trade/buy",
                         {"symbol_id": "3000001", "qty": 100,
                          "trade_date": "2026-01-05", "order_id": "C1"})

    ts = [threading.Thread(target=_fire, args=(i,)) for i in (1, 2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)
    (c1, o1), (c2, o2) = out[1], out[2]
    assert c1 == 200 and c2 == 200
    assert o1 == o2                                      # 双回执深等（首笔回执）
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("998894.99")   # 恰一扣款


def test_g133_distinct_order_ids_both_execute(srv):
    """③ 异 order_id 各自成交：A1/A2 同信号日各买 100 ⇒ 两笔独立成交
    （显式键 ≠ 去重一切——恰一键恰一单；持仓 200）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05", "order_id": "A1"})
    assert code == 200 and len(o1["fills"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05", "order_id": "A2"})
    assert code == 200 and len(o2["fills"]) == 1
    assert D(o2["cash"]) < D(o1["cash"])                 # 真二笔独立成交
    assert sum(p["qty"] for p in o2["positions"]) == 200


def test_g133_no_order_id_each_post_distinct_order(srv):
    """④ 缺省 oid 非幂等：不传 order_id 二连 POST ⇒ 各自独立成交（持仓 200
    ——每 POST = 新单——同 bar 加仓语义既有测试零漂移）。"""
    body = {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"}
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy", body)
    assert code == 200 and len(o1["fills"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy", body)
    assert code == 200 and len(o2["fills"]) == 1
    assert sum(p["qty"] for p in o2["positions"]) == 200  # 各自独立成交


def test_g133_sell_replay_no_double_sell(srv):
    """⑤ 卖单重放不双卖：buy（无 oid——exec 01-06 锁 T+1）→ sell order_id="S1"
    信号 01-06（exec 01-07 新日先解锁 T+1 再卖）→ 重放同 order_id ⇒ 回执深等
    + 现金零漂移（⛔ 二次卖出）。"""
    code, _ = _post(srv + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-05"})
    assert code == 200
    code, o1 = _post(srv + "/season/S2026Q1/trade/sell",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-06", "order_id": "S1"})
    assert code == 200 and len(o1["fills"]) == 1
    assert D(o1["cash"]) > D("998894.99")                # 真卖出（exec 01-07 @12.0）
    assert sum(p["qty"] for p in o1["positions"]) == 0
    code, o2 = _post(srv + "/season/S2026Q1/trade/sell",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-06", "order_id": "S1"})
    assert code == 200 and o2 == o1                       # 回执深等（⛔ 二次卖出）
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D(o1["cash"])   # 现金零漂移


def test_g133_reject_replay_same_reject_zero_drift(srv):
    """⑥ 拒单回执同幂等：无持仓 sell（order_id="R1"）⇒ 200 拒单回执；重放 ⇒
    同拒单深等 + 现金零漂移（拒单也是回执——重放 ⛔ 重执行）。"""
    body = {"symbol_id": "3000001", "qty": 100,
            "trade_date": "2026-01-05", "order_id": "R1"}
    code, o1 = _post(srv + "/season/S2026Q1/trade/sell", body)
    assert code == 200 and o1["fills"] == [] and len(o1["rejects"]) == 1
    code, o2 = _post(srv + "/season/S2026Q1/trade/sell", body)
    assert code == 200 and o2 == o1                       # 同拒单深等
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")   # 零漂移


def test_g133_validation_400_not_burning_key(srv):
    """⑦ 校验失败不烧键：qty 非整数（claim 前 400——校验先于主连接）后同
    order_id 合法 POST ⇒ 200 照常成交（验证失败 = 键未占）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": "abc",
                       "trade_date": "2026-01-05", "order_id": "V1"})
    assert code == 400 and "qty" in obj["error"]
    code, o = _post(srv + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-05", "order_id": "V1"})
    assert code == 200 and len(o["fills"]) == 1            # 键未烧——正常成交


def test_g133_stuck_pending_claim_409(srv, tmp_path):
    """⑧ 卡死占键 409（白盒）：claim 后崩溃 = NULL 回执行 ⇒ 同 order_id 再
    POST 409「正在处理中」+ 账户零漂移（毫秒级窗——运维 DELETE response IS
    NULL 可恢复——残余如实留档 D237）。"""
    import sqlite3
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    con = sqlite3.connect(str(tmp_path / "g133.db"))
    _ensure_schema(con)
    con.execute("INSERT INTO trade_receipts VALUES (?,?,?,NULL,?)",
                ("S2026Q1", MVP_ACCOUNT_ID, "STUCK-1", "2026-01-01T00:00:00"))
    con.commit()
    con.close()
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "order_id": "STUCK-1"})
    assert code == 409 and "正在处理中" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")   # 零漂移


# ---------------- B261/V-07+V-08（D267/G163）：⑨⑩⑪ 三臂 ----------------
def test_g133_gate_reject_rolls_back_claim_same_oid_retry_ok(srv):
    """⑨ claim 后闸拒 = 占键回滚（V-07①——原八臂零覆盖面）：跳日 400（claim
    后闸——close 不 commit）带 oid ⇒ 400 键不烧；同 oid 相邻日重试 ⇒ 200 真成交
    （闸拒路径 ⛔ 烧键烧回执——claim INSERT 随事务回滚实证）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-05", "order_id": "ADV-1"})
    assert code == 200 and len(o1["fills"]) == 1   # exec 01-06——游戏日/游标 01-06
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-08", "order_id": "G-1"})
    assert code == 400 and "跳日" in obj["error"]  # exec 01-09 > 下一交易日 01-07
    code, o2 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": "2026-01-06", "order_id": "G-1"})
    assert code == 200 and len(o2["fills"]) == 1   # 同 oid 重试 200（键未烧）
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and sum(p["qty"] for p in acc["positions"]) == 200


def test_g133_cross_player_same_oid_independent(srv):
    """⑩ 跨玩家同 oid 独立成交（V-07②——PK 含 player_id：零 squatting DoS 但
    零证人的补证）：alice/bob 各自注册入季后同 oid "SHARED-1" 各买 ⇒ 双 200
    各自成交各自持仓（⛔ 撞键 409/吃到他方回执）；alice 重放 ⇒ alice 首笔回执。"""
    for p in ("alice", "bob"):
        code, obj = _post(srv + "/player/register",
                          {"player_id": p, "display_name": p})
        assert code == 200, (p, code, obj)
        code, obj = _post(srv + "/season/S2026Q1/join", {"player_id": p})
        assert code == 200, (p, code, obj)
    first = {}
    for p in ("alice", "bob"):
        code, o = _post(srv + "/season/S2026Q1/trade/buy",
                        {"symbol_id": "3000001", "qty": 100,
                         "trade_date": "2026-01-05", "order_id": "SHARED-1",
                         "player_id": p})
        assert code == 200 and len(o["fills"]) == 1, (p, code, o)
        first[p] = o
        code, acc = _get(srv + f"/season/S2026Q1/account/{p}")
        assert code == 200 and sum(q["qty"] for q in acc["positions"]) == 100, p
    code, o = _post(srv + "/season/S2026Q1/trade/buy",
                    {"symbol_id": "3000001", "qty": 100,
                     "trade_date": "2026-01-05", "order_id": "SHARED-1",
                     "player_id": "alice"})
    assert code == 200 and o == first["alice"]    # alice 重放 = alice 首笔（深等）


def test_g133_v07_v08_note_anchors():
    """⑪ 注记锚（V-07③/V-08——账本准确性防线）：409 依赖单进程假设注记（claim
    位）+ 回执保留策略 = 首笔回执永久（DDL SQL 注释——跨 settle/archive/reopen
    ⛔ archive 清退）在位（MC 变异锚）。"""
    src = (Path(__file__).resolve().parents[2] / "packages" / "api" / "server.py"
           ).read_text(encoding="utf-8")
    assert "409 语义依赖单进程假设" in src        # V-07③（claim 位注记）
    assert "-- B261/V-08（D267）" in src          # V-08 DDL 保留策略注记
    assert "首笔回执永久" in src                   # 保留策略口径（DDL 注）
    assert "reopen 循环" in src                    # archive 清退否决理由
