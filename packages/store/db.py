# packages/store —— Store：bars/公司行动/日历 的读写唯一入口（I3）
# 有 I/O 层 ⇒ ⛔ 被 kernel import（I2 边界：kernel 只吃纯数据）。
from __future__ import annotations

import datetime as dt
import threading
from decimal import Decimal
from pathlib import Path

import duckdb

from .schema import (BARS_COLUMNS, BARS_DDL, BOARD_VALUES, FRESHNESS_VALUES,
                     MARKET_VALUES, CORPORATE_ACTIONS_DDL, TRADE_DATES_DDL,
                     ST_STATUS_DDL)

_BAR_PLACEHOLDERS = ", ".join(["?"] * len(BARS_COLUMNS))


class Store:
    """单文件 DuckDB。三盘 + 回测 + data 层全部经本类读写规范存储（G007/G010 语义延伸）。

    线程安全（D212/B205 目检咬出）：ThreadingHTTPServer 每请求一线程共享本实例，
    单 DuckDB 连接跨线程 execute→fetchall 交错 ⇒ 结果失效 500（并发锤 6/6 复现）。
    全方法 RLock 串行化——锁内查询+取行原子；pipelines 单线程批（store.con 直用）
    不受影响。"""

    def __init__(self, path: str | Path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cols: list[str] | None = None
        self.con = duckdb.connect(self.path)
        self.init_schema()

    def _bar_columns_locked(self) -> list[str]:
        """B291/ENG：bars 列名单次现读缓存（read_bars 原每次 duckdb_columns
        元数据查询——逐标循环场景查询量翻倍；schema 固定不热变更）。
        锁自持（RLock 重入——从已持锁的 read_bars/read_bars_many 调用零开销，
        G141 ② 锁完备扫面要求所有 con 消费面自证锁）。"""
        with self._lock:
            if self._cols is None:
                self._cols = [d[0] for d in self.con.execute(
                    "SELECT column_name FROM duckdb_columns() WHERE table_name='bars' "
                    "ORDER BY column_index").fetchall()]
            return self._cols

    def init_schema(self) -> None:
        with self._lock:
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
        with self._lock:
            if batch:
                self.con.executemany(
                    f"INSERT OR REPLACE INTO bars ({', '.join(BARS_COLUMNS)}) "
                    f"VALUES ({_BAR_PLACEHOLDERS})", batch)
        return n

    def read_bars(self, board: str, symbol_id: str, start: str, end: str):
        assert board in BOARD_VALUES
        with self._lock:
            rows = self.con.execute(
                "SELECT * FROM bars WHERE board=? AND symbol_id=? AND ts BETWEEN ? AND ? "
                "ORDER BY ts", [board, symbol_id, dt.date.fromisoformat(start),
                                dt.date.fromisoformat(end)]).fetchall()
            cols = self._bar_columns_locked()
        return [dict(zip(cols, r)) for r in rows]

    def read_bars_many(self, board: str, symbol_ids, start: str, end: str):
        """B291/ENG：多标的一次读（单条 IN 查询）——rank live_alpha / boards LIVE
        臂 / 影子现读的 517 标逐标读（517 查询 ≈ 9s 实测）收口。行形与 read_bars
        同构（多 symbol_id、ts 升序——物化层不依赖行序）；board/窗口过滤同源；
        空标的集 ⇒ []（⛔ 全表扫）。"""
        assert board in BOARD_VALUES
        syms = sorted({str(s) for s in symbol_ids})
        if not syms:
            return []
        qs = ", ".join(["?"] * len(syms))
        with self._lock:
            rows = self.con.execute(
                "SELECT * FROM bars WHERE board=? AND symbol_id IN (" + qs + ")"
                " AND ts BETWEEN ? AND ? ORDER BY symbol_id, ts",
                [board, *syms, dt.date.fromisoformat(start),
                 dt.date.fromisoformat(end)]).fetchall()
            cols = self._bar_columns_locked()
        return [dict(zip(cols, r)) for r in rows]

    def equal_weight_index(self, board: str, days: int):
        """每日等权收益指数（B215/D222——三盘叠图原料；B286 口径修复）。
        B286/ENG：原实现 = 全标的当日 close 算术平均（价格水平面）——标的不齐
        /跨市场日历时跳变（真实数据实锤：2026-09-25 CN 休市只剩 50 只美股
        均价 31→256；2026-09-07 缺 50 只标的均价 32.29→19.99）——曲线出现
        8 倍假尖峰。修法 = composition-stable 收益链：日 t 只计「t-1 与 t 均有
        bar」的标的等权平均收益 r_t，index_t = index_{t-1} × (1 + r_t)，首日
        基 100（新进/退出标的不污染指数水平）。窗口 = 最近 N 个交易日（倒序
        LIMIT 再正序外排——recent_bars 同族 ⛔「头 N」）；board 隔离；空盘 ⇒
        空列表（诚实 ⛔ 假数据）。展示派生原料（客户端 ⛔ 服务端代算口径）。
        B239/MK-06/EN-01（D245）：本方法曾是全类唯一无锁 con 消费面（B215
        漏锁——活路由 GET /data/index/* 并发锤 3/60-9/60 非法响应实锤）——
        补锁全类串行化归一（B286 重写维持锁纪律）。"""
        assert board in BOARD_VALUES
        n = int(days)
        if n <= 0:
            raise ValueError("days 须为正整数")
        with self._lock:
            win = self.con.execute(
                "SELECT DISTINCT CAST(ts AS VARCHAR) FROM bars WHERE board=?"
                " ORDER BY ts DESC LIMIT ?", [board, n]).fetchall()
            day_list = sorted(str(r[0]) for r in win)
            if not day_list:
                return []
            stats = self.con.execute(
                "WITH w AS ("
                "  SELECT ts, close,"
                "         LAG(close) OVER (PARTITION BY symbol_id ORDER BY ts) AS prev"
                "  FROM bars WHERE board=?)"
                " SELECT CAST(ts AS VARCHAR), COUNT(*),"
                "        AVG(CASE WHEN prev IS NOT NULL AND prev > 0"
                "                 THEN close / prev - 1.0 END)"
                " FROM w WHERE ts >= ? GROUP BY ts ORDER BY ts",
                [board, dt.date.fromisoformat(day_list[0])]).fetchall()
        by_day = {str(r[0]): (int(r[1]), r[2]) for r in stats}
        out = []
        idx = 100.0
        for i, ts in enumerate(day_list):
            n_all, ret = by_day.get(ts, (0, None))
            if i > 0 and ret is not None:
                idx *= 1.0 + float(ret)
            out.append({"ts": ts, "index": f"{idx:.4f}", "symbols": n_all})
        return out

    def trading_days_since(self, board: str, start: str) -> list[str]:
        """B271/D275（GP-01 归因上桌）：[start, 盘最新 ts] 闭区间 DISTINCT 交易日
        升序单源（board 隔离）——归因换手年化分母（report.track 长度位）与
        轨迹日期占位的同源原料（⦁ 二套交易日计数）；空窗/空盘 = []（诚实
        ⛔ 假日历——调用方 n_bars=0 ⇒ 换手 None 语义透传）。"""
        assert board in BOARD_VALUES
        with self._lock:
            rows = self.con.execute(
                "SELECT DISTINCT CAST(ts AS VARCHAR) FROM bars"
                " WHERE board=? AND ts>=? ORDER BY ts",
                [board, dt.date.fromisoformat(start)]).fetchall()
        return [str(r[0]) for r in rows]

    def source_health(self) -> list[dict]:
        """B166（差距③序二刀一）：每源数据健康聚合（只读 ⛔ 写）——数据面 =
        bars.source_id × board 现读（每源条数/标的数/min-max ts + freshness
        三值分布（FRESH/DELAYED/STALE——I5 列现读））——「每源状态灯/新鲜度」
        实底；配额余量/故障转移日志 ⛔ 本表面（数据未持久化——诚实缺省 D10）。"""
        with self._lock:
            rows = self.con.execute(
                "SELECT source_id, board, COUNT(*), COUNT(DISTINCT symbol_id),"
                " CAST(MIN(ts) AS VARCHAR), CAST(MAX(ts) AS VARCHAR),"
                " SUM(CASE WHEN freshness = 'FRESH' THEN 1 ELSE 0 END),"
                " SUM(CASE WHEN freshness = 'DELAYED' THEN 1 ELSE 0 END),"
                " SUM(CASE WHEN freshness = 'STALE' THEN 1 ELSE 0 END)"
                " FROM bars GROUP BY source_id, board"
                " ORDER BY source_id, board").fetchall()
        return [{"source_id": r[0], "board": r[1], "bars": r[2], "symbols": r[3],
                 "min_ts": r[4], "max_ts": r[5],
                 "freshness": {"FRESH": r[6], "DELAYED": r[7], "STALE": r[8]}}
                 for r in rows]

    def list_symbols(self, board: str) -> list[str]:
        """B170（D181 游戏系统续期序一）：universe 读面——DISTINCT symbol_id
        字典序（bot spawn 缺省 universe 现读；只读 ⛔ 写）。"""
        assert board in BOARD_VALUES
        with self._lock:
            rows = self.con.execute(
                "SELECT DISTINCT symbol_id FROM bars WHERE board=? "
                "ORDER BY symbol_id", [board]).fetchall()
        return [str(r[0]) for r in rows]

    def latest_quotes(self, board: str) -> list[dict]:
        """B190/D195（游戏外壳批二）：每标的最新一根 bar + 前收（rn<=2 窗口）——
        可交易标的点选列表实底（只读 ⛔ 写）。仅一根 bar ⇒ prev_close=None
        （诚实缺省——涨跌由 web 派生 ⛔ 服务端代算）；board 隔离（LIVE 面）。
        B191/LF3-04 随动：prev_ts = 次新 bar 日期（次新 ≠ 上一交易日——长停牌
        标的间隔可达数月，涨跌失真的判定原料交 web 层 dayPct 间隔降级）。"""
        assert board in BOARD_VALUES
        with self._lock:
            rows = self.con.execute(
                "SELECT symbol_id, CAST(ts AS VARCHAR), CAST(close AS VARCHAR),"
                " CAST(volume AS BIGINT) FROM ("
                "  SELECT symbol_id, ts, close, volume,"
                "         ROW_NUMBER() OVER (PARTITION BY symbol_id ORDER BY ts DESC) AS rn"
                "  FROM bars WHERE board=?) WHERE rn <= 2"
                " ORDER BY symbol_id, ts DESC", [board]).fetchall()
        out: dict[str, dict] = {}
        for sym, ts, close, volume in rows:
            q = out.get(str(sym))
            if q is None:   # 每标的首行 = 最新（ORDER BY ts DESC）
                out[str(sym)] = {"symbol_id": str(sym), "ts": str(ts),
                                 "close": str(close), "prev_close": None,
                                 "prev_ts": None,
                                 "volume": int(volume)}
            else:           # 次行 = 前收（含其日期——LF3-04 间隔原料）
                q["prev_close"] = str(close)
                q["prev_ts"] = str(ts)
        return [out[s] for s in sorted(out)]

    def first_bar_date(self, board: str, start: str) -> str | None:
        """B286/ENG：board 内 >= start 的最早 bar 交易日（单条聚合——语义 =
        逐标 read_bars(start..∞) 取首行最小 ts 的恒等收口）。原 server
        _next_bar_day 逐标 901 次读（每次双查询）⇒ /account 6.65s 实锤；
        本方法一条 MIN 聚合替代（O(1) 查询面，行数扫重由 DuckDB 列存承担）。
        无行 ⇒ None（调用方闸自然放行）。"""
        assert board in BOARD_VALUES
        with self._lock:
            r = self.con.execute(
                "SELECT CAST(MIN(ts) AS VARCHAR) FROM bars"
                " WHERE board=? AND ts>=?",
                [board, dt.date.fromisoformat(start)]).fetchone()
        return str(r[0]) if r is not None and r[0] is not None else None

    def recent_bars(self, board: str, symbol_id: str, n: int):
        """B193/D198（游戏外壳批三·核心循环一屏）：单标的最近 N 根 bar 升序现读
        （交易台行情速览卡迷你 K 线实底；只读 ⛔ 写）。倒序 LIMIT N 子查询再正序
        外排（「最近 N 根」⛔「头 N 根」）；board 隔离（LIVE 面——SYNTH/BLIND
        ⛔ 泄）；数值列 CAST VARCHAR（字符串 Decimal——latest_quotes 同款口径，
        web 展示派生 ⛔ 服务端代算）。"""
        assert board in BOARD_VALUES
        with self._lock:
            rows = self.con.execute(
                "SELECT CAST(ts AS VARCHAR), CAST(open AS VARCHAR),"
                " CAST(high AS VARCHAR), CAST(low AS VARCHAR),"
                " CAST(close AS VARCHAR), CAST(volume AS BIGINT) FROM ("
                "  SELECT ts, open, high, low, close, volume FROM bars"
                "  WHERE board=? AND symbol_id=? ORDER BY ts DESC LIMIT ?)"
                " ORDER BY ts", [board, symbol_id, int(n)]).fetchall()
        return [{"ts": str(r[0]), "open": str(r[1]), "high": str(r[2]),
                 "low": str(r[3]), "close": str(r[4]), "volume": int(r[5])}
                for r in rows]

    # ---------- 公司行动 ----------
    def upsert_actions(self, rows) -> int:
        """rows: iterable[dict]；board 值域闸（B247/EM-11——upsert_bars 同款：
        非法 board 行 REPLACE 成功但所有读面永不可见——行动丢失型静默缺陷
        写入口统一拒绝，⛔ 幽灵行入库）。"""
        batch = []
        for r in rows:
            if r["board"] not in BOARD_VALUES:
                raise ValueError(f"非法 board：{r['board']}")   # B247/EM-11
            batch.append((r["board"], r["symbol_id"], dt.date.fromisoformat(str(r["ts"])),
                          r["type"], r.get("per_share_cash"), r.get("split_ratio"),
                          r["source_id"], r.get("ingested_at", dt.datetime.now(dt.timezone.utc))))
        with self._lock:
            if batch:
                self.con.executemany(
                    "INSERT OR REPLACE INTO corporate_actions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    batch)
        return len(batch)

    def read_actions(self, board: str, symbol_id: str, start: str, end: str):
        with self._lock:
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
        with self._lock:
            rows = self.con.execute(
                f"SELECT symbol_id, ts FROM corporate_actions WHERE board=? "
                f"AND symbol_id IN ({qs}) AND type IN ('DIVIDEND', 'SPLIT') "
                f"AND ts BETWEEN ? AND ?",
                [board, *syms, dt.date.fromisoformat(start),
                 dt.date.fromisoformat(end)]).fetchall()
        return {(str(r[0]), str(r[1])) for r in rows}

    # ---------- 日历 ----------
    def upsert_trade_dates(self, market: str, rows, source_id: str) -> int:
        """market 值域闸（B247/EM-11——CN_A|US_EQ 单源 schema.MARKET_VALUES：
        拼错 market ⇒ REPLACE 成功但日历读面永不可见——缺口补取体系期望基准
        静默失效，写入口拒绝）。"""
        if market not in MARKET_VALUES:
            raise ValueError(f"非法 market：{market}")   # B247/EM-11
        batch = [(market, d, bool(t), source_id) for d, t in rows]
        with self._lock:
            if batch:
                self.con.executemany(
                    "INSERT OR REPLACE INTO trade_dates VALUES (?, ?, ?, ?)", batch)
        return len(batch)

    def is_trading_day(self, market: str, d: str) -> bool | None:
        with self._lock:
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
        with self._lock:
            if batch:
                self.con.executemany(
                    "INSERT OR REPLACE INTO st_status VALUES (?, ?, ?, ?, ?, ?)", batch)
        return len(batch)

    def read_st_status(self, board: str, symbol_id: str, start: str, end: str) -> list[dict]:
        with self._lock:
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
        with self._lock:
            r = self.con.execute(
                "SELECT is_st FROM st_status WHERE board=? AND symbol_id=? AND ts=?",
                [board, symbol_id, dt.date.fromisoformat(d)]).fetchone()
        return bool(r[0]) if r is not None else False

    # ---------- Parquet 导出/导入（duckdb 原生，⛔ pyarrow） ----------
    def export_parquet(self, out_dir: str | Path) -> list[str]:
        """B247/EM-11：COPY 路径参数化（duckdb 2.0 COPY TO ? 绑定——f-string 拼路径
        含单引号即 SQL 断裂根除；表名来自固定元组 ⛔ 注入面）。"""
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = []
        with self._lock:
            for table in ("bars", "corporate_actions", "trade_dates", "st_status"):
                p = out / f"{table}.parquet"
                self.con.execute(f"COPY {table} TO ? (FORMAT PARQUET)", [str(p)])
                written.append(str(p))
        return written

    def close(self):
        with self._lock:
            self.con.close()
