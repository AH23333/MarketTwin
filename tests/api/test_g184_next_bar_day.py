# tests/api/test_g184_next_bar_day.py —— G184 /account 慢查询修复（B286/D287）
# 判据（真实数据面 /account 6.65s 实测——_next_bar_day 逐标 901 标 × 2 查询/标）：
#   ① Store.first_bar_date 语义：跨标的 >= start 的最早 ts（含首日边界——首日
#     有 bar 即返回首日；与修前「逐标首行取最小 ts」恒等）。
#   ② _next_bar_day 接线：start = after+1 日进 store 一次（spy 白盒——修前
#     list_symbols+read_bars 循环零调用 first_bar_date）。
#   ③ 非日期形 ⇒ None 且零查询（B158 防御语义零漂移）。
#   ④ 无数据面（es=None）⇒ None（诚实放行——修前 AttributeError 500 潜伏面）。
#   ⑤ /account 集成：游标已起 + read_bars 全面禁用仍 200 且 next_trade_day 正确
#     （逐标循环行为面根除——修前必炸；G175 next_trade_day 语义零漂移）。
#   ⑥ 源码锚：_next_bar_day 无 list_symbols/read_bars 逐标循环（防复辟）。
# 变异候选：store 循环改回逐标 ⇒ ⑤ 红；start +1 日删 ⇒ ② 红；非日期防御删 ⇒ ③ 红。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server, _next_bar_day

SECRET = "witness-secret-B286"
_TS = ["2026-01-05", "2026-01-06", "2026-01-08"]


def _bar(sym: str, ts: str, close: float) -> dict:
    return dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                open=D(str(close)), high=D(str(close)), low=D(str(close)),
                close=D(str(close)), volume=10000, amount=None,
                adj_factor=D("1"), halted=False, limit_up=D("0"),
                limit_down=D("0"), source_id="witness", as_of=None,
                ingested_at=dt.datetime.now(dt.timezone.utc),
                freshness="DELAYED")


def _live_store(tmp_path):
    """A 标的三日全有；B 标的缺 01-06——跨标的 MIN 语义证人。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = [_bar("600001", ts, 10.0) for ts in _TS]
    rows += [_bar("600002", ts, 20.0) for ts in ("2026-01-05", "2026-01-08")]
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    st = _live_store(tmp_path)
    db = tmp_path / "g184.db"
    # 预置游戏日游标（直接落行——join 建户不推进游标，无法覆盖 _next_bar_day 路径）
    from api.server import _ensure_schema
    con = sqlite3.connect(str(db))
    _ensure_schema(con)
    con.execute(
        "INSERT OR REPLACE INTO account_states VALUES"
        " ('S2026Q1','mvp-player','acct-S2026Q1','1000000','[]','',"
        " '0','0','','','','','2026-01-05','2026-01-05T00:00:00Z')")
    con.commit()
    con.close()
    srv_ = make_server(probes_root=tmp_path, db_path=db, secret=SECRET,
                       live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", st
    srv_.shutdown()


def _get(url):
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g184_1_store_first_bar_date_semantics(tmp_path):
    """① 跨标的最早 ts + 首日边界 + 无行 None。"""
    st = _live_store(tmp_path)
    assert st.first_bar_date("LIVE", "2026-01-05") == "2026-01-05"  # 首日命中
    assert st.first_bar_date("LIVE", "2026-01-06") == "2026-01-06"  # A 标的在场
    assert st.first_bar_date("LIVE", "2026-01-07") == "2026-01-08"  # 跨过缺日
    assert st.first_bar_date("LIVE", "2026-01-09") is None          # 前沿外
    assert st.first_bar_date("SYNTH", "2026-01-05") is None         # board 隔离
    st.close()


def test_g184_2_next_bar_day_single_query(tmp_path):
    """② _next_bar_day ⇒ first_bar_date 一次（start=after+1），⛔ 逐标读。"""
    class _Spy:
        def __init__(self):
            self.calls = []
        def first_bar_date(self, board, start):
            self.calls.append((board, start))
            return "2026-01-06"

    spy = _Spy()
    assert _next_bar_day(spy, object(), "2026-01-05") == "2026-01-06"
    assert spy.calls == [("LIVE", "2026-01-06")], spy.calls


def test_g184_3_bad_date_no_query():
    """③ 非日期形 ⇒ None 且零查询（B158 防御零漂移）。"""
    class _Spy:
        def __init__(self):
            self.calls = 0
        def first_bar_date(self, board, start):
            self.calls += 1
            return "x"

    spy = _Spy()
    assert _next_bar_day(spy, object(), "") is None
    assert _next_bar_day(spy, object(), "not-a-date") is None
    assert spy.calls == 0


def test_g184_4_no_store_honest_none():
    """④ 无数据面 ⇒ None（诚实放行 ⛔ 500——修前 AttributeError 潜伏面）。"""
    assert _next_bar_day(None, None, "2026-01-05") is None


def test_g184_5_account_never_reads_per_symbol(srv):
    """⑤ /account：read_bars 全面禁用仍 200 + next_trade_day 正确。"""
    base, st = srv

    def _ban(*a, **k):
        raise AssertionError("逐标 read_bars 复辟——G184/⑤")

    st.read_bars = _ban   # type: ignore[method-assign]
    code, body = _get(f"{base}/season/S2026Q1/account")
    assert code == 200, body
    assert body["last_action_date"] == "2026-01-05"
    assert body["next_trade_day"] == "2026-01-06", body["next_trade_day"]


def test_g184_6_source_anchor():
    """⑥ 源码锚：_next_bar_day 单查询接线（⛔ list_symbols/read_bars 循环）。"""
    src = (Path(__file__).resolve().parents[2] / "packages" / "api"
           / "server.py").read_text(encoding="utf-8")
    seg = src.split("def _next_bar_day", 1)[1].split("def _profile_for", 1)[0]
    assert "first_bar_date" in seg
    assert "list_symbols" not in seg
    assert "read_bars" not in seg
