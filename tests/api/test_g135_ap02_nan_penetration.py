# tests/api/test_g135_ap02_nan_penetration.py —— G135 AP-02 NaN/Infinity 穿透拒收（B233/D239）
# 判据（卷 09 实跑改判后真面）：原「NaN 落库」机理证伪——Decimal NaN 有序
# 比较抛 InvalidOperation（⛔ float 恒 False 语义不适用）⇒ 逃 except
# ValueError 即断连（AP-03 簇——连接重置非 4xx）；Infinity 有序可比较 =
# 真穿透：inf 限价 bar.low < inf 恒 True ⇒ 无限价成交 现金 −∞ 落库
# （zcode-found AP-02 改判 S2 + 卷 10 NC-14 收口要求）。三层防线归一 400：
# ① 门卫（parse_constant=_reject_json_constant——JSON 裸字面量拒收）
# ② 值闸（limit/stop_price is_finite——Infinity 形本修真增量）
# ③ 内核闸（loan.py apply_borrow/apply_repay is_finite——money 数学最终防线）
# 字符串形穿透面：`{"amount": "nan"}` 合法 JSON 绕门卫直达 Decimal——三层缺一即有洞。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D239"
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g135.db",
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


# ---------------- 八臂（三层防线全服务面） ----------------
def test_g135_nan_literal_rejected_at_door(srv):
    """① JSON 裸字面量门卫：`NaN`（amount 位）与无值闸字段位（extra）裸
    NaN 全 body 拒收 400（通用「body ⛔ JSON」面——16 位点归一 except）。
    拆门卫变异：extra 臂红（NaN 放行 ⛔ 值闸消费 ⇒ trade 200）；amount 臂
    仍绿（内核兜底）——双层独立防线互证（extra 臂 = 门卫专属棘轮）。"""
    code, obj = _post(srv + "/season/S2026Q1/loan/borrow",
                      {"amount": float("nan")})
    assert code == 400 and "JSON" in obj["error"]      # 门卫面（通用消息）
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "extra": float("nan")})
    assert code == 400 and "JSON" in obj["error"]      # 无值闸字段位同拦
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")    # 零漂移


def test_g135_borrow_nan_string_rejected_by_kernel(srv):
    """② 借款 "nan" 字符串形：合法 JSON 绕门卫直达 kernel——is_finite 内核闸
    400 + 现金零漂移（拆内核闸变异：NaN 有序比较抛 InvalidOperation 逃
    except ValueError ⇒ 断连——本臂即红〔卷 04 AP-02 改判实害面〕）。"""
    code, obj = _post(srv + "/season/S2026Q1/loan/borrow",
                      {"amount": "nan"})
    assert code == 400 and "非有限数" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")    # ⛔ NaN 落库


def test_g135_repay_nan_string_rejected_by_kernel(srv):
    """③ 还款 "nan" 字符串形：min(NaN, …) 传播 NaN ⇒ cash−NaN = NaN——
    is_finite 内核闸 400 + 零漂移。"""
    code, obj = _post(srv + "/season/S2026Q1/loan/repay",
                      {"amount": "nan"})
    assert code == 400 and "非有限数" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")


def test_g135_limit_nan_string_no_pending(srv, tmp_path):
    """④ LIMIT "nan" 限价：NaN 形原由 except (ValueError, ArithmeticError)
    半防线捕 400（E3 实跑——InvalidOperation 系 ArithmeticError）；本臂 =
    回归棘轮（防半防线退化）+ 值闸归一面——挂单零驻留（DB 直读）。"""
    import sqlite3
    from api.server import MVP_ACCOUNT_ID
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "type": "LIMIT",
                       "limit_price": "nan"})
    assert code == 400 and "非有限" in obj["error"]
    con = sqlite3.connect(str(tmp_path / "g135.db"))
    row = con.execute("SELECT pending_orders FROM account_states"
                      " WHERE season_id=? AND player_id=?",
                      ("S2026Q1", MVP_ACCOUNT_ID)).fetchone()
    con.close()
    assert row is None or not row[0]                    # 无行或零挂单（⛔ NaN 挂单永驻）


def test_g135_limit_infinity_string_no_infinite_fill(srv):
    """⑤ LIMIT "Infinity" 限价：inf 有序可比较 ⇒ ≤0 闸 False 放行 →
    bar.low < inf 恒 True = 无限价成交 ⇒ 现金 −∞ 落库（本修真增量——
    G135 变异③实锤：拆价格闸本臂即红）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "type": "LIMIT",
                       "limit_price": "Infinity"})
    assert code == 400 and "非有限" in obj["error"]
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200 and D(acc["cash"]) == D("1000000")    # ⛔ −∞ 落库


def test_g135_stop_nan_string_rejected(srv):
    """⑥ STOP "nan" 触发价同族：值闸 400（STOP_LIMIT 双价同闸——族面单一
    证位）。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/sell",
                      {"symbol_id": "3000001", "qty": 100,
                       "trade_date": "2026-01-05", "type": "STOP",
                       "stop_price": "nan"})
    assert code == 400 and "非有限" in obj["error"]


def test_g135_kernel_loan_is_finite_unit():
    """⑦ 内核单元白盒：apply_borrow/apply_repay 直调 "nan"/Decimal("nan")/
    "Infinity" 全 raise ValueError（字符串形与 Decimal 形同拦——money 数学
    最终防线与门卫/值闸独立存在）。"""
    from kernel.loan import apply_borrow, apply_repay
    from kernel.types import AccountState
    st = AccountState(account_id="acct-t", season_id="S2026Q1")
    for bad in ("nan", "NaN", "Infinity", "-Infinity", D("nan"), D("inf")):
        with pytest.raises(ValueError):
            apply_borrow(st, bad)
        with pytest.raises(ValueError):
            apply_repay(st, bad)


def test_g135_source_ratchet_three_layers():
    """⑧ 源码棘轮（三层接线在位——任一层拆 ⇒ 本臂红）：
    门卫 `_reject_json_constant` 定义 + 16 raw_body 位全接 parse_constant；
    值闸 limit/stop is_finite；内核闸 loan.py apply_borrow/apply_repay
    is_finite 各一。"""
    srv_src = open("packages/api/server.py", encoding="utf-8").read()
    loan_src = open("packages/kernel/loan.py", encoding="utf-8").read()
    assert "def _reject_json_constant" in srv_src           # 门卫定义
    assert srv_src.count("parse_constant=_reject_json_constant") >= 16
    assert "not limit_price.is_finite()" in srv_src          # 值闸 ①
    assert "not stop_price.is_finite()" in srv_src           # 值闸 ②
    assert loan_src.count("if not amount.is_finite():") == 2  # 内核闸 ×2
