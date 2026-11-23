# tests/api/test_g167_b265_nc08_nc12_gate.py —— G167 B265 二小刀守门（NC-08/NC-12/D271）
# NC-08（zcode 卷 10 :74-79）：behavior.py E017 基准转录错误——代码钉 Odean 1998
# 账户级平均 PGR 0.57/PLR 0.36（原文 :433 替代表口径——每账户各算再平均，小样
# 本账户膨胀），而正典对照 = Table I 聚合口径 PGR 0.148/PLR 0.098（RG 13,883/
# (13,883+PG 79,658)、RL 11,930/(11,930+PL 110,348)——全文池化）；且旧 PGR 分
# 母 = (盈利+亏损卖出) 非原文 :376 定义 RG/(RG+PG)——只改常量会把「flag 永不触
# 发」换成「恒触发」。修法：估计量 + 基准一起对齐原文（probes/b008-m0-closeout/
# b008_odean1998_text.txt 一手逐字）。
# NC-12（zcode 卷 10 :109-114）：advance 持玩家锁跑重 I/O（锁内逐挂单 symbol 双
# read_bars 含全史前收扫 + 两处 _event_store 构造）。修法：trade :2449 瞬态连
# 接先例——es 锁前构 + 挂单 symbol 预读（_load_account 纯读 peek——无行默认
# 态）；锁内权威 st 复读 + 预读缺席（peek→锁窗内并发加单窄窗）回退现读。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from backtest.runner import BacktestResult
from kernel.types import (AccountState, CostBreakdown, Fill, OrderIntent,
                          OrderType, Position, Side)
from report.behavior import (E017_PGR_BENCHMARK, E017_PLR_BENCHMARK,
                             behavior_metrics)

SECRET = "witness-secret-D271"
ROOT = Path(__file__).resolve().parents[2]


# ---------------- NC-08（B265/D271）：Odean 1998 基准对齐 ----------------
def test_g167_1_nc08_odean_table_i_benchmarks():
    """① NC-08 文献值锚：基准 = Table I 聚合口径 0.148/0.098（账户级平均
    0.57/0.36 ⛔ 对照——回潮即红）+ Table I 四计数逐字钉（13,883/79,658/
    11,930/110,348——文献值出处可溯）。"""
    assert E017_PGR_BENCHMARK == D("0.148")   # RG 13,883/(13,883+PG 79,658)
    assert E017_PLR_BENCHMARK == D("0.098")   # RL 11,930/(11,930+PL 110,348)
    src = (ROOT / "packages" / "report" / "behavior.py").read_text(encoding="utf-8")
    for pin in ("13,883", "79,658", "11,930", "110,348"):
        assert pin in src, f"Table I 计数 {pin} 未钉（文献值出处）"
    assert 'Decimal("0.57")' not in src       # 账户级平均 ⛔ 对照（回潮即红）
    assert 'Decimal("0.36")' not in src


def test_g167_2_nc08_pgr_odean_definition():
    """② NC-08 估计量形状：1 盈利卖出 + 1 账面收益持仓（last 25 > cost 20）⇒
    Odean PGR = RG/(RG+PG) = 1/(1+1) = 0.5（旧公式分母 (盈利+亏损卖出) ⇒ 1.0
    ——非原文口径）；paper_gains 键 additive 在位；flag 真（0.5 > 0.148）；
    场景无亏损卖出/账面亏损 ⇒ plr None 诚实。"""
    def _f(oid, sym, price, qty, ts, stamp="0"):
        return (ts, Fill(order_id=oid, ts=ts, qty=qty, price=D(price),
                         fill_ratio=D("1"), costs=CostBreakdown(stamp_tax=D(stamp))))

    fills = [_f("b1", "SYM1", "10", 100, "2026-01-05"),
             _f("s1", "SYM1", "12", 100, "2026-01-06", stamp="0.6")]
    orders = [("2026-01-05", OrderIntent(order_id="b1", symbol_id="SYM1",
                                         side=Side.BUY, type=OrderType.MARKET,
                                         qty=100)),
              ("2026-01-06", OrderIntent(order_id="s1", symbol_id="SYM1",
                                         side=Side.SELL, type=OrderType.MARKET,
                                         qty=100))]
    st = AccountState(account_id="A", season_id="S", cash=D("10000"),
                      positions=(Position(symbol_id="SYM2", qty=100,
                                          cost_basis=D("20")),),
                      last_price=(("SYM2", D("25")),))
    track = [(f"2026-01-0{d}", D("10000")) for d in range(1, 5)]
    m = behavior_metrics(BacktestResult(fills=fills, orders=orders, track=track,
                                        final_state=st, universe_vintage="v",
                                        survivorship_flag=False))
    assert m["realized_gains"] == 1 and m["realized_losses"] == 0
    assert m["paper_gains"] == 1 and m["paper_losses"] == 0
    assert m["pgr"] == D("0.5")                       # Odean RG/(RG+PG)（旧公式 1.0）
    assert m["plr"] is None                           # 零分母诚实
    assert m["flags"]["pgr_above_odean"] is True      # 0.5 > 0.148（Table I 口径）


# ---------------- NC-12（B265/D271）：advance 重 I/O 移锁外 ----------------
def test_g167_3_nc12_prefetch_outside_lock():
    """③ NC-12 结构锚：预读块在锁前（peek/_pref 均先于「推进闸门（D172）」
    ——advance 锁内首闸）+ 锁内回退守卫（`if sym not in _pref:`——预读缺席
    窄窗兜底）+ advance 锁内 _event_store 构造删（全服 `es = _event_store(
    con, ...)` 仅余 trade 外两处瞬态构造——服务面 ratchet）。"""
    src = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    assert "B265/NC-12（D271）" in src
    assert "_st_peek = _load_account(con, sid, pid)" in src
    assert "_pref[sym] = Bar(" in src
    i_peek = src.index("_st_peek = _load_account(con, sid, pid)")
    i_pref_bar = src.index("_pref[sym] = Bar(")
    i_gate = src.index("推进闸门（D172）")
    assert i_peek < i_gate and i_pref_bar < i_gate   # 预读在锁前（锁内首闸前）
    assert "if sym not in _pref:" in src             # 锁内回退守卫在位
    assert src.index("if sym not in _pref:") > i_gate   # 回退在锁内
    assert src.count("es = _event_store(con, live_store, sid)") == 2   # 锁内两处删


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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g167.db",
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


def test_g167_4_nc12_advance_pending_e2e(srv):
    """④ NC-12 e2e 行为臂：GTC 挂单经锁外预读路径连续两日 advance 正常触发
    （重构零行为漂移）：LIMIT 买 5000 @01-05（cap 1000 + 续挂 4000；成交次日
    bar ⇒ 游戏日 == 01-06——G136① 同款）→ 推进 01-06 同日 no-op（hoisted es
    消费面——_leaderboard_equity 同走锁前 es）→ 推进 01-07 预读 bar @12 触发
    再 1000（pending 3000）→ 推进 01-08 预读 bar @13 再 1000（pending 2000）
    ——每挂单 symbol 必经预读/回退其一（⛔ 漏处理）。"""
    code, o1 = _post(srv + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 5000,
                      "trade_date": "2026-01-05", "type": "LIMIT",
                      "tif": "GTC", "limit_price": 20})
    assert code == 200 and len(o1["fills"]) == 1 and o1["fills"][0]["qty"] == 1000
    code, o2 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-06"})
    assert code == 200 and o2["fills"] == []          # 同日 no-op（B234——hoist es 消费）
    code, o3 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-07"})
    assert code == 200
    assert len(o3["fills"]) == 1 and o3["fills"][0]["qty"] == 1000   # 预读 bar 触发
    assert len(o3["pending"]) == 1 and o3["pending"][0]["qty"] == 3000
    code, o4 = _post(srv + "/season/S2026Q1/trade/advance",
                     {"trade_date": "2026-01-08"})
    assert code == 200
    assert len(o4["fills"]) == 1 and o4["fills"][0]["qty"] == 1000   # 连续两日预读消费
    assert len(o4["pending"]) == 1 and o4["pending"][0]["qty"] == 2000


def test_g167_5_note_anchor():
    """⑤ 注记锚（B265/D271 双源钉）：behavior.py（NC-08）+ server.py（NC-12）
    注记在位——拆注释变异 grep 证人。"""
    b = (ROOT / "packages" / "report" / "behavior.py").read_text(encoding="utf-8")
    s = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    for k in ("B265", "NC-08", "D271"):
        assert k in b, f"behavior.py 缺注记 {k}"
    for k in ("B265", "NC-12", "D271"):
        assert k in s, f"server.py 缺注记 {k}"
