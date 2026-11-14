# packages/store —— Store：bars/公司行动/日历 的读写唯一入口（I3）
# 有 I/O 层 ⇒ ⛔ 被 kernel import（I2 边界：kernel 只吃纯数据）。
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path

import duckdb

from .schema import (BARS_COLUMNS, BARS_DDL, BOARD_VALUES, FRESHNESS_VALUES,
                     CORPORATE_ACTIONS_DDL, TRADE_DATES_DDL, ST_STATUS_DDL)

_BAR_PLACEHOLDERS = ", ".join(["?"] * len(BARS_COLUMNS))


class Store:
    """单文件 DuckDB。三盘 + 回测 + data 层全部经本类读写规范存储（G007/G010 语义延伸）。"""

    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(self.path)
        self.init_schema()

    def init_schema(self) -> None:
        self.con.execute(BARS_DDL)
        self.con.execute(CORPORATE_ACTIONS_DDL)
        self.con.execute(TRADE_DATES_DDL)
        self.con.execute(ST_STATUS_DDL)

    # ---------- bars ----------
    def upsert_bars(self, rows) -> int:
        """rows: iterable[dict]，键 = BARS_COLUMNS；(board,symbol_id,ts) 幂等替换。"""
        n = 0
        batch = []
        for r in rows:
            missing = set(BARS_COLUMNS) - set(r)
            extra = set(r) - set(BARS_COLUMNS)
            if missing or extra:
                raise ValueError(f"bar 字段不齐：缺 {sorted(missing)} 多 {sorted(extra)}")
            if r["board"] not in BOARD_VALUES:
                raise ValueError(f"非法 board：{r['board']}")
            if r["freshness"] not in FRESHNESS_VALUES:
                raise ValueError(f"非法 freshness：{r['freshness']}")
            batch.append(tuple(r[c] for c in BARS_COLUMNS))
            n += 1
        if batch:
            self.con.executemany(
                f"INSERT OR REPLACE INTO bars ({', '.join(BARS_COLUMNS)}) "
                f"VALUES ({_BAR_PLACEHOLDERS})", batch)
        return n

    def read_bars(self, board: str, symbol_id: str, start: str, end: str):
        assert board in BOARD_VALUES
        rows = self.con.execute(
            "SELECT * FROM bars WHERE board=? AND symbol_id=? AND ts BETWEEN ? AND ? "
            "ORDER BY ts", [board, symbol_id, dt.date.fromisoformat(start),
                           dt.date.fromisoformat(end)]).fetchall()
        cols = [d[0] for d in self.con.execute(
            "SELECT column_name FROM duckdb_columns() WHERE table_name='bars' "
            "ORDER BY column_index").fetchall()]
        return [dict(zip(cols, r)) for r in rows]

    # ---------- 公司行动 ----------
    def upsert_actions(self, rows) -> int:
        batch = [(r["board"], r["symbol_id"], dt.date.fromisoformat(str(r["ts"])),
                  r["type"], r.get("per_share_cash"), r.get("split_ratio"),
                  r["source_id"], r.get("ingested_at", dt.datetime.now(dt.timezone.utc)))
                 for r in rows]
        if batch:
            self.con.executemany(
                "INSERT OR REPLACE INTO corporate_actions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                batch)
        return len(batch)

    def read_actions(self, board: str, symbol_id: str, start: str, end: str):
        return self.con.execute(
            "SELECT * FROM corporate_actions WHERE board=? AND symbol_id=? "
            "AND ts BETWEEN ? AND ? ORDER BY ts",
            [board, symbol_id, dt.date.fromisoformat(start),
             dt.date.fromisoformat(end)]).fetchall()

    def read_action_dates(self, board: str, symbols, start: str, end: str) -> set[tuple[str, str]]:
        """已知公司行动除权日集 {(symbol_id, ts)}——批量读（D125 gate 除权感知接线面）。
        窗口/标的过滤；空集入参 ⇒ 空集（⛔ 全表扫）。
        D160：type 过滤 DIVIDEND|SPLIT only——ST_HAT_ON/OFF 行 ⛔ 混入（戴帽日
        跳变 = 真实市场动 ⛔ 除权豁免——D125 语义 = 除权除息日集）。"""
        syms = sorted(set(symbols))
        if not syms:
            return set()
        qs = ", ".join(["?"] * len(syms))
        rows = self.con.execute(
            f"SELECT symbol_id, ts FROM corporate_actions WHERE board=? "
            f"AND symbol_id IN ({qs}) AND type IN ('DIVIDEND', 'SPLIT') "
            f"AND ts BETWEEN ? AND ?",
            [board, *syms, dt.date.fromisoformat(start),
             dt.date.fromisoformat(end)]).fetchall()
        return {(str(r[0]), str(r[1])) for r in rows}

    # ---------- 日历 ----------
    def upsert_trade_dates(self, market: str, rows, source_id: str) -> int:
        batch = [(market, d, bool(t), source_id) for d, t in rows]
        if batch:
            self.con.executemany(
                "INSERT OR REPLACE INTO trade_dates VALUES (?, ?, ?, ?)", batch)
        return len(batch)

    def is_trading_day(self, market: str, d: str) -> bool | None:
        r = self.con.execute(
            "SELECT is_trading FROM trade_dates WHERE market=? AND d=?",
            [market, dt.date.fromisoformat(d)]).fetchone()
        return None if r is None else bool(r[0])

    # ---------- ST 风险警示状态（D155：正行存储——缺行 ⇒ 非 ST） ----------
    def upsert_st_status(self, rows) -> int:
        """rows: iterable[dict]（board/symbol_id/ts/is_st/source_id——ingested_at 缺省 now）。
        正行 upsert（is_st=1 行）幂等；(board,symbol_id,ts) 主键替换。"""
        batch = [(r["board"], r["symbol_id"], dt.date.fromisoformat(str(r["ts"])),
                  bool(r["is_st"]), r["source_id"],
                  r.get("ingested_at", dt.datetime.now(dt.timezone.utc)))
                 for r in rows]
        if batch:
            self.con.executemany(
                "INSERT OR REPLACE INTO st_status VALUES (?, ?, ?, ?, ?, ?)", batch)
        return len(batch)

    def read_st_status(self, board: str, symbol_id: str, start: str, end: str) -> list[dict]:
        cols = [d[0] for d in self.con.execute(
            "SELECT column_name FROM duckdb_columns() WHERE table_name='st_status' "
            "ORDER BY column_index").fetchall()]
        rows = self.con.execute(
            "SELECT * FROM st_status WHERE board=? AND symbol_id=? "
            "AND ts BETWEEN ? AND ? ORDER BY ts",
            [board, symbol_id, dt.date.fromisoformat(start),
             dt.date.fromisoformat(end)]).fetchall()
        return [dict(zip(cols, r)) for r in rows]

    def is_st(self, board: str, symbol_id: str, d: str) -> bool:
        """单日 ST 状态；缺行/空表 ⇒ False（保守缺省零误封——D155）。"""
        r = self.con.execute(
            "SELECT is_st FROM st_status WHERE board=? AND symbol_id=? AND ts=?",
            [board, symbol_id, dt.date.fromisoformat(d)]).fetchone()
        return bool(r[0]) if r is not None else False

    # ---------- Parquet 导出/导入（duckdb 原生，⛔ pyarrow） ----------
    def export_parquet(self, out_dir: str | Path) -> list[str]:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        for table in ("bars", "corporate_actions", "trade_dates", "st_status"):
            p = out / f"{table}.parquet"
            self.con.execute(f"COPY {table} TO '{p.as_posix()}' (FORMAT PARQUET)")
            written.append(str(p))
        return written

    def close(self):
        self.con.close()
