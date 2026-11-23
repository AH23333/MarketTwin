# tests/api/test_g168_b268_p0_blind_index_and_legacy_recovery.py —— G168
# B268 P0 双修棘轮（B267 走查发现池 P0a/P0b + 附刀 D272）：
# P0b：fillTwinBlind 直赋 S.snap 绕过 indexSnapshot ⇒ 入季后盲盘行情永久空载
#   （「24,327 bars / 0 只 × 0 日」——⟳ 刷新才恢复）——修法 = 改走 ensureSnapshot
#   索引路径单源 + panels-core snap getter/setter 不变式（S.snap 在场 ⇒ 必已索引
#   ——直赋即失效索引旗标，ensureSnapshot 见 false 补索引）。
# P0a：EM-12 恢复面原显式 13 列 SELECT——历史崩溃残留缺列 legacy（生产库实锤：
#   缺 shorts/last_action_date）⇒ no such column 每调必炸三端点 500 零日志。
#   修法 = 目标列 ∩ legacy 实有列搬运（PRAGMA table_info 求交；缺列落 DEFAULT ''
#   诚实降级）+ D272 catch-all 500 加 stderr 全栈日志（GET/POST 双点——⛔ 栈入
#   响应体，对客户端仍归一 {"error":"internal"}——AP-03 语义零漂移）。
# 变异候选：fillTwinBlind 还原直赋 ⇒ ①红；列交集还原全列硬编码 ⇒ ②③④红
#   （③④ no such column 复现原伤）；撤 GET 落痕 ⇒ ⑤红。
# 加载：sys.path 直导（G149/G150 先例）；白盒 sqlite3 tmp 库
# （⛔ 真网络 ⛔ 真服务——_ensure_schema 白盒直调）。
import sqlite3
import sys
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "packages"
WEB = ROOT / "apps" / "web" / "src"


def _pkg_on_path():
    if str(PKG) not in sys.path:
        sys.path.insert(0, str(PKG))


# 生产残留实底形态（B267 走查 P0a——D173 迁移中断任一代际缺列形）：shorts/
# last_action_date/loan_interest_last_date 不在场——原 13 列硬编码 SELECT 抛
# no such column: shorts。
_RESIDUE_DDL = """
CREATE TABLE account_states_legacy (
  season_id TEXT NOT NULL PRIMARY KEY,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL,
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  last_trade_date TEXT NOT NULL DEFAULT '',
  last_price TEXT NOT NULL DEFAULT '',
  pending_orders TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL
);
"""

# 最古 D102 基础形：仅 5 列（ALTER 代列全不在场）。
_BASE_DDL = """
CREATE TABLE account_states_legacy (
  season_id TEXT NOT NULL PRIMARY KEY,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""


def test_g168_1_p0b_ensure_snapshot_single_source_anchor():
    """① P0b 源码锚：fillTwinBlind 改走 ensureSnapshot 索引路径单源（原伤直赋
    S.snap 绕过 indexSnapshot ⇒ symSeries 永空）+ 直赋负锚（panels-trade 全域
    退场）+ panels-core getter/setter 不变式（直赋即失效旗标 + 见 false 补索引 +
    索引完成落旗）+ B268/P0b 批注锚。"""
    tr = (WEB / "panels-trade.ts").read_text(encoding="utf-8")
    assert "const snap = await ensureSnapshot();" in tr       # 索引路径单源
    assert "S.snap = await api.snapshot()" not in tr          # 直赋退场（负锚）
    assert "ensureQuotes, ensureSnapshot, panelShell" in tr   # panels-core import 接线
    assert "B268/P0b" in tr                                  # 批注锚
    core = (WEB / "panels-core.ts").read_text(encoding="utf-8")
    assert "let _snap: Snapshot | null = null;" in core       # 私有态
    assert "let snapIndexed = false;" in core                 # 索引旗标
    assert "get snap(): Snapshot | null { return _snap; }" in core
    assert ("set snap(v: Snapshot | null) { _snap = v; snapIndexed = false; }"
            in core)                                         # 直赋即失效旗标（不变式单点）
    assert "if (!snapIndexed) {" in core                     # 见 false 补索引（⛔ 永跳）
    assert "snapIndexed = true;" in core                     # 索引完成落旗
    assert "B268/P0b" in core                                # 批注锚


def test_g168_2_p0a_em12_column_intersection_source_anchor():
    """② P0a 源码锚：EM-12 恢复面列交集搬运（PRAGMA table_info(account_states_legacy)
    求交 + 动态列名 INSERT OR REPLACE 幂等维持）+ loan_interest_last_date 入目标列
    （D249 代列——交集形天然承接）+ B268/P0a 批注锚。"""
    src = (PKG / "api" / "server.py").read_text(encoding="utf-8")
    assert "PRAGMA table_info(account_states_legacy)" in src  # 列交集求交
    assert '_sel = ", ".join(c if c in _lcols else "\'\'" for c in _want)' in src  # 缺列补 '' 选择
    assert "NOT NULL 无 DEFAULT 列硬缺省" in src              # IntegrityError 咬出注记
    assert ("INSERT OR REPLACE INTO account_states (season_id, player_id, "
            in src)                                          # 幂等搬运维持（G150④ 兼容）
    assert '"loan_interest_last_date", "updated_at"' in src   # D249 代列入目标列
    assert "B268/P0a" in src                                 # 批注锚


def test_g168_3_p0a_missing_column_residue_recovery(tmp_path):
    """③ P0a e2e 生产残留恢复（原伤复现位）：缺列 legacy（shorts/last_action_date/
    loan_interest_last_date 不在场——生产库实底形态）⇒ 原伤在此抛 no such column:
    shorts 每调必炸；修后列交集搬运恢复——cash 逐字无损 + 缺列落 DEFAULT '' 诚实
    降级 + legacy drop + 二跑幂等。"""
    _pkg_on_path()
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    con = sqlite3.connect(str(tmp_path / "residue.db"))
    con.executescript(_RESIDUE_DDL)
    con.execute("INSERT INTO account_states_legacy VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("S2026Q1", "acct-S2026Q1", "123456.78", "[]", "0", "0",
                 "2026-01-05", "9.9", "[]", "2026-01-01T00:00:00+00:00"))
    con.commit()
    _ensure_schema(con)                    # 原伤在此抛 OperationalError（no such column: shorts）
    row = con.execute(
        "SELECT player_id, cash, shorts, last_action_date,"
        " loan_interest_last_date FROM account_states WHERE season_id='S2026Q1'"
    ).fetchone()
    assert row is not None and row[0] == MVP_ACCOUNT_ID
    assert D(row[1]) == D("123456.78")     # cash 逐字无损
    assert row[2] == "" and row[3] == "" and row[4] == ""   # 缺列落 DEFAULT 诚实降级
    assert con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table'"
        " AND name='account_states_legacy'").fetchone() is None   # drop 收口
    _ensure_schema(con)                    # 二跑 no-op 幂等
    assert D(con.execute("SELECT cash FROM account_states WHERE"
                         " season_id='S2026Q1'").fetchone()[0]) == D("123456.78")
    con.close()


def test_g168_4_p0a_base_shape_recovery(tmp_path):
    """④ P0a e2e 最古形恢复：D102 基础 5 列 legacy（ALTER 代列全不在场）⇒ 交集 =
    基础列照搬 + 余列 DEFAULT ''（shorts/pending_orders/loan_interest_last_date
    同降级）——任一迁移代际残留皆可收口。"""
    _pkg_on_path()
    from api.server import MVP_ACCOUNT_ID, _ensure_schema
    con = sqlite3.connect(str(tmp_path / "base.db"))
    con.executescript(_BASE_DDL)
    con.execute("INSERT INTO account_states_legacy VALUES (?,?,?,?,?)",
                ("S2025Q4", "acct-S2025Q4", "888.88", "[]",
                 "2026-01-01T00:00:00+00:00"))
    con.commit()
    _ensure_schema(con)
    row = con.execute(
        "SELECT player_id, cash, positions, shorts, pending_orders,"
        " loan_interest_last_date FROM account_states WHERE season_id='S2025Q4'"
    ).fetchone()
    assert row == (MVP_ACCOUNT_ID, "888.88", "[]", "", "", "")   # 在场照搬 + 缺列降级
    assert con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table'"
        " AND name='account_states_legacy'").fetchone() is None
    con.close()


def test_g168_5_d272_catch_all_500_logging(capsys):
    """⑤ D272 行为臂：_log_internal_error 落 stderr 全栈（路由 tag + 异常类型 +
    消息——⛔ 黑盒 500 无从定位）+ GET/POST catch-all 双点接线源码锚 + 对客户端
    归一 {"error":"internal"} 维持（⛔ 栈入响应体——AP-03 语义零漂移）。"""
    _pkg_on_path()
    from api.server import _log_internal_error
    try:
        raise ValueError("boom-500-g168")
    except ValueError:
        _log_internal_error("GET /season/default")
    err = capsys.readouterr().err
    assert "GET /season/default" in err                    # 路由 tag
    assert "ValueError" in err and "boom-500-g168" in err  # 全栈（类型 + 消息）
    src = (PKG / "api" / "server.py").read_text(encoding="utf-8")
    assert '_log_internal_error(f"GET {self.path}")' in src    # GET catch-all 接线
    assert '_log_internal_error(f"POST {self.path}")' in src   # POST catch-all 接线
    assert 'return self._json(500, {"error": "internal"})' in src  # 归一语义不漂移
