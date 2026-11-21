# tests/api/test_g150_em10_em12_event_continuity_migration_recovery.py —— G150
# EM-10/EM-12 二刀棘轮（B248/D254——zcode 卷 11 两条 S3 收官，EM 面 14 清 14）：
# EM-10 apply_events 只冲事件日 close/high/low——次日 open=未冲击旧 close ⇒ +0.08
# 事件制造次日 −7.4% 级人为隔夜回跳（合成盘系统性「事件后均值回归」伪形态）；
# EM-12 _ensure_schema 迁移序 RENAME→executescript（隐式 COMMIT）→搬运——
# RENAME/建表持久后搬运前崩溃 ⇒ 下轮新形在场 _legacy=False 永不重试，旧账户
# 孤儿化（D173 迁移崩溃窗口）。
# 加载：importlib/sys.path 直导（G149 先例）；白盒纯函数 + sqlite3 tmp 库
# （⛔ 真网络 ⛔ 真服务——_ensure_schema 白盒直调）。
import importlib.util
import sqlite3
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "packages"

# D102 旧形表（单列 PK season_id——test_g079 白盒臂同款实底）
_OLD_DDL = """
CREATE TABLE {name} (
  season_id TEXT NOT NULL PRIMARY KEY,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL, shorts TEXT NOT NULL DEFAULT '',
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  last_trade_date TEXT NOT NULL DEFAULT '',
  last_price TEXT NOT NULL DEFAULT '',
  pending_orders TEXT NOT NULL DEFAULT '',
  last_action_date TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL
);
"""


def _old_row(season, cash):
    return (season, "acct-" + season, cash, "[]", "", "0", "0", "", "", "", "",
            "2026-01-01T00:00:00+00:00")


def _pkg_on_path():
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))


def test_g150_1_em10_next_open_source_anchor():
    """① EM-10 源码锚：apply_events 次日 open 随动（_next_open 接线）+ docstring
    承诺 + B248/EM-10 批注 + generate.py 消费锚（synth ⛔ 顶层依赖 sentiment——
    延迟 import 同维持）。"""
    src = (PKG / "sentiment" / "events.py").read_text(encoding="utf-8")
    assert "_next_open" in src                                # 次日 open 接力接线
    assert "次日 open 随动事件日冲击后收盘" in src              # docstring 承诺
    assert "B248/EM-10" in src                                # 批注锚
    gen = (PKG / "synth" / "generate.py").read_text(encoding="utf-8")
    assert "apply_events" in gen                              # 消费锚（注入点唯一）


def test_g150_2_em10_next_open_whitebox():
    """② EM-10 白盒：apply_events 次日 open 接事件日冲击后收盘（⛔ 旧 close——
    原伤隔夜回跳面）+ 连日事件链式随动 + 同日多事件累乘 + 末事件日无次行不炸 +
    纯函数（⛔ 输入不变）+ OHLC 全程自洽。"""
    _pkg_on_path()
    from sentiment.events import apply_events

    def _rows():
        return [  # 4 日链（次日 open = 前日 close——generate 契约同款）
            {"symbol_id": "SY0001", "ts": "SYNTH-0001", "open": 9.8,
             "high": 10.2, "low": 9.6, "close": 10.0},
            {"symbol_id": "SY0001", "ts": "SYNTH-0002", "open": 10.0,
             "high": 10.4, "low": 9.8, "close": 10.2},
            {"symbol_id": "SY0001", "ts": "SYNTH-0003", "open": 10.2,
             "high": 10.6, "low": 10.0, "close": 10.4},
            {"symbol_id": "SY0001", "ts": "SYNTH-0004", "open": 10.4,
             "high": 10.8, "low": 10.2, "close": 10.6},
        ]

    snap = [dict(r) for r in _rows()]
    rows = _rows()
    # 单事件：day1 +0.08 ⇒ close 10.8；day2 open 接 10.8（⛔ 10.0——隔夜回跳根除）
    out = apply_events(rows, [{"symbol": "SY0001", "day_idx": 0,
                               "impact": 0.08}])
    assert rows == snap                                       # ⛔ 输入不变（同一 list）
    assert float(out[0]["close"]) == 10.8
    assert float(out[1]["open"]) == 10.8                      # 次日 open 随动
    assert float(out[1]["high"]) == 10.8                      # high 扩展含新 open
    assert float(out[1]["low"]) == 9.8
    assert float(out[1]["close"]) == 10.2                     # close 链 ⛔ 事件外溢
    assert out[2] == snap[2] and out[3] == snap[3]            # 单步随动其后不变
    # 连日事件：day1 +0.08 / day2 −0.05 ⇒ 链式随动（day3 open = day2 冲击后 close）
    out = apply_events(_rows(), [{"symbol": "SY0001", "day_idx": 0,
                                  "impact": 0.08},
                                 {"symbol": "SY0001", "day_idx": 1,
                                  "impact": -0.05}])
    assert float(out[1]["open"]) == 10.8
    assert float(out[1]["close"]) == 9.69                     # 10.2 × 0.95
    assert float(out[2]["open"]) == 9.69                      # 链式随动
    assert float(out[2]["close"]) == 10.4
    # 同日多事件累乘 + 次日 open 接累乘收盘
    out = apply_events(_rows(), [{"symbol": "SY0001", "day_idx": 0,
                                  "impact": 0.05},
                                 {"symbol": "SY0001", "day_idx": 0,
                                  "impact": 0.03}])
    assert float(out[0]["close"]) == 10.815                   # 10.0 × 1.05 × 1.03
    assert float(out[1]["open"]) == 10.815
    # 末事件日：无次行不炸（len 不变）
    out = apply_events(_rows(), [{"symbol": "SY0001", "day_idx": 3,
                                  "impact": 0.05}])
    assert len(out) == 4
    assert float(out[3]["close"]) == 11.13                    # 10.6 × 1.05
    assert float(out[3]["high"]) == 11.13
    # OHLC 全程自洽
    for r in out:
        o, h, l, c = (float(r["open"]), float(r["high"]),
                      float(r["low"]), float(r["close"]))
        assert l <= min(o, c) and max(o, c) <= h and l <= h


def test_g150_3_em10_generate_integration():
    """③ EM-10 generate 集成：事件次日 open 接冲击后收盘（生成链 close 不外溢）；
    负冲击同随动；末窗事件无越界行；其余行逐字段不变（D53 默认路径防线维持）。"""
    _pkg_on_path()
    from synth.generate import generate

    rows = []
    for sym, base in (("SY0001", 10.0), ("SY0002", 20.0)):
        for i in range(6):
            rows.append({"symbol_id": sym, "ts": "2026-01-%02d" % (5 + i),
                         "close": base + i * 0.1, "volume": 1_000_000})

    def _gen(**kw):
        return generate(rows, t_anchor="2026-01-10", n_days=8,
                        block=3, seed="ev-test", **kw)

    base = _gen()
    bidx = {(r["symbol_id"], r["ts"]): r for r in base}
    ev = [{"symbol": "SY0001", "day_idx": 1, "impact": 0.08}]
    out = _gen(events=ev)
    oidx = {(r["symbol_id"], r["ts"]): r for r in out}
    shocked = round(float(bidx[("SY0001", "SYNTH-0002")]["close"]) * 1.08, 4)
    assert float(oidx[("SY0001", "SYNTH-0002")]["close"]) == shocked
    assert float(oidx[("SY0001", "SYNTH-0003")]["open"]) == shocked   # 随动
    assert (oidx[("SY0001", "SYNTH-0003")]["close"]
            == bidx[("SY0001", "SYNTH-0003")]["close"])               # 链独立
    assert oidx[("SY0001", "SYNTH-0001")] == bidx[("SY0001", "SYNTH-0001")]
    for ts in ("SYNTH-%04d" % (i + 1,) for i in range(8)):            # 旁系符号零波及
        assert oidx[("SY0002", ts)] == bidx[("SY0002", ts)]
    # 负冲击：low 扩展含新 open
    out = _gen(events=[{"symbol": "SY0001", "day_idx": 1, "impact": -0.08}])
    oidx = {(r["symbol_id"], r["ts"]): r for r in out}
    dn = round(float(bidx[("SY0001", "SYNTH-0002")]["close"]) * 0.92, 4)
    assert float(oidx[("SY0001", "SYNTH-0003")]["open"]) == dn
    assert float(oidx[("SY0001", "SYNTH-0003")]["low"]) <= dn
    # 末窗事件：无 SYNTH-0009 越界行 + len 恒等 + 末窗行 close 生效
    out = _gen(events=[{"symbol": "SY0001", "day_idx": 7, "impact": 0.05}])
    oidx = {(r["symbol_id"], r["ts"]): r for r in out}
    assert len(out) == len(base)
    assert (float(oidx[("SY0001", "SYNTH-0008")]["close"])
            != float(bidx[("SY0001", "SYNTH-0008")]["close"]))  # 末窗事件生效
    assert ("SY0001", "SYNTH-0009") not in oidx                 # ⛔ 越界行
    for r in out:                                              # OHLC 自洽
        o, h, l, c = (float(r["open"]), float(r["high"]),
                      float(r["low"]), float(r["close"]))
        assert l <= min(o, c) and max(o, c) <= h and l <= h


def test_g150_4_em12_recovery_source_anchor():
    """④ EM-12 源码锚：搬运 INSERT OR REPLACE（幂等重试）+ legacy 表在场恢复检测
    （独立于本轮 RENAME——历史崩溃残留同路收口）+ 崩溃窗口 docstring + B248/EM-12
    批注锚。"""
    src = (PKG / "api" / "server.py").read_text(encoding="utf-8")
    assert "INSERT OR REPLACE INTO account_states" in src      # 幂等搬运
    assert "INSERT INTO account_states (season_id, player_id" not in src  # 旧形退场
    assert (" AND name='account_states_legacy'\").fetchone() is not None:"
            in src)                                           # 恢复检测
    assert "崩溃恢复面" in src and "迁移崩溃窗口" in src       # docstring 承诺
    assert "B248/EM-12" in src                                # 批注锚


def test_g150_5_em12_normal_migration_idempotent(tmp_path):
    """⑤ EM-12 e2e 正常迁移：D102 旧形单列 PK 表 + 双赛季行 ⇒ _ensure_schema 后
    复合 PK + player_id=MVP + cash 逐字无损 + legacy 已 drop + 二跑幂等（数据
    恒等——原 D173 语义零漂移）。"""
    _pkg_on_path()
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    con = sqlite3.connect(str(tmp_path / "mig.db"))
    con.executescript(_OLD_DDL.format(name="account_states"))
    con.execute("INSERT INTO account_states VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                _old_row("S2026Q1", "123456.78"))
    con.execute("INSERT INTO account_states VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                _old_row("S2025Q4", "888.88"))
    con.commit()
    _ensure_schema(con)
    cols = {r[1]: r[5] for r in con.execute(
        "PRAGMA table_info(account_states)").fetchall()}
    assert "player_id" in cols                                # 新形列
    assert cols["season_id"] == 1 and cols["player_id"] == 2  # 复合 PK
    got = con.execute("SELECT season_id, player_id, cash FROM account_states"
                      " ORDER BY season_id").fetchall()
    assert got == [("S2025Q4", MVP_ACCOUNT_ID, "888.88"),
                   ("S2026Q1", MVP_ACCOUNT_ID, "123456.78")]  # 逐字无损
    assert con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='account_states_legacy'").fetchone() is None
    _ensure_schema(con)                                       # 二跑幂等
    got2 = con.execute("SELECT season_id, player_id, cash FROM account_states"
                       " ORDER BY season_id").fetchall()
    assert got2 == got
    con.close()


def test_g150_6_em12_crash_residue_recovery(tmp_path):
    """⑥ EM-12 e2e 崩溃残留恢复：残留形 a（仅 legacy 在场——RENAME 持久后建表前
    崩溃）⇒ 建表 + 回填 + drop 收口；残留形 b（新形已建 + 陈旧行 + legacy 残留）
    ⇒ OR REPLACE 覆盖陈旧行（原伤：_legacy=False 永不重试——旧账户孤儿化）。"""
    _pkg_on_path()
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    # 残留形 a：只有 legacy（account_states 不存在）
    con = sqlite3.connect(str(tmp_path / "crash_a.db"))
    con.executescript(_OLD_DDL.format(name="account_states_legacy"))
    con.execute("INSERT INTO account_states_legacy VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                _old_row("S2026Q1", "123456.78"))
    con.commit()
    assert con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='account_states'").fetchone() is None
    _ensure_schema(con)                                       # 恢复面收口
    row = con.execute("SELECT player_id, cash FROM account_states WHERE"
                      " season_id='S2026Q1'").fetchone()
    assert row is not None and row[0] == MVP_ACCOUNT_ID and D(row[1]) == D("123456.78")
    assert con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='account_states_legacy'").fetchone() is None
    _ensure_schema(con)                                       # 收口后二跑 no-op
    assert con.execute("SELECT cash FROM account_states WHERE"
                       " season_id='S2026Q1'").fetchone()[0] == "123456.78"
    con.close()
    # 残留形 b：新形已建 + 陈旧行 + legacy 残留（旧码崩溃态升级场景）
    con = sqlite3.connect(str(tmp_path / "crash_b.db"))
    _ensure_schema(con)                                       # 新形
    con.execute("INSERT INTO account_states (season_id, player_id, account_id,"
                " cash, positions, shorts, loan_principal, loan_interest_accrued,"
                " last_trade_date, last_price, pending_orders, last_action_date,"
                " updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("S2026Q1", MVP_ACCOUNT_ID, "acct-stale", "999", "[]", "", "0",
                 "0", "", "", "", "", "2026-01-01T00:00:00+00:00"))
    con.commit()
    con.executescript(_OLD_DDL.format(name="account_states_legacy"))
    con.execute("INSERT INTO account_states_legacy VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                _old_row("S2026Q1", "123456.78"))
    con.commit()
    _ensure_schema(con)                                       # OR REPLACE 收口
    row = con.execute("SELECT account_id, cash FROM account_states WHERE"
                      " season_id='S2026Q1'").fetchone()
    assert row == ("acct-S2026Q1", "123456.78")               # 陈旧行已覆盖 ⛔ 999
    assert con.execute("SELECT 1 FROM sqlite_master WHERE type='table'"
                       " AND name='account_states_legacy'").fetchone() is None
    con.close()
