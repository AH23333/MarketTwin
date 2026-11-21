# packages/store —— I3 规范存储：bars schema 唯一出处（G007 判据「所有盘读同一 bars schema」）
# ⛔ 在别处再写一份 bars DDL/列定义（变异臂 = grep 第二 schema 红）。
# Parquet 由 duckdb 原生 COPY TO/FROM 承担（⛔ 多余依赖 pyarrow）。
from __future__ import annotations

BARS_DDL = """
CREATE TABLE IF NOT EXISTS bars (
    board        VARCHAR NOT NULL,           -- LIVE | SYNTH | BLIND（三盘同表同 schema，I3）
    season_id    VARCHAR,                    -- LIVE 为空
    symbol_id    VARCHAR NOT NULL,
    ts           DATE NOT NULL,
    open         DECIMAL(18,4) NOT NULL,
    high         DECIMAL(18,4) NOT NULL,
    low          DECIMAL(18,4) NOT NULL,
    close        DECIMAL(18,4) NOT NULL,
    volume       BIGINT NOT NULL,
    amount       DECIMAL(20,2),
    adj_factor   DECIMAL(18,6) NOT NULL DEFAULT 1,
    halted       BOOLEAN NOT NULL DEFAULT FALSE,
    limit_up     BOOLEAN NOT NULL DEFAULT FALSE,
    limit_down   BOOLEAN NOT NULL DEFAULT FALSE,
    source_id    VARCHAR NOT NULL,
    as_of        TIMESTAMP,
    ingested_at  TIMESTAMP NOT NULL,
    freshness    VARCHAR NOT NULL,           -- FRESH | DELAYED | STALE（I5）
    PRIMARY KEY (board, symbol_id, ts)
)
"""

CORPORATE_ACTIONS_DDL = """
CREATE TABLE IF NOT EXISTS corporate_actions (
    board           VARCHAR NOT NULL,
    symbol_id       VARCHAR NOT NULL,
    ts              DATE NOT NULL,            -- 除权除息日（dividOperateDate 口径）
    type            VARCHAR NOT NULL,         -- DIVIDEND | SPLIT | ST_HAT_ON | ST_HAT_OFF（D160——后两型库内派生：per_share_cash/split_ratio NULL）
    per_share_cash  DECIMAL(18,6),            -- 每股税前现金（DIVIDEND）
    split_ratio     DECIMAL(18,6),            -- 扩张倍数：1送1 ⇒ 1.5（SPLIT——D79/B052 口径）
    source_id       VARCHAR NOT NULL,
    ingested_at     TIMESTAMP NOT NULL,
    PRIMARY KEY (board, symbol_id, ts, type)
)
"""

TRADE_DATES_DDL = """
CREATE TABLE IF NOT EXISTS trade_dates (
    market      VARCHAR NOT NULL,             -- CN_A | US_EQ
    d           DATE NOT NULL,
    is_trading  BOOLEAN NOT NULL,
    source_id   VARCHAR NOT NULL,
    PRIMARY KEY (market, d)
)
"""

# D155：ST 风险警示状态（正行存储——is_st=1 行 only；缺行 ⇒ 非 ST——保守缺省零误封）。
# 数据源 = baostock query_history_k_data_plus isST（逐 symbol 逐日 0/1——E006/E018 端点）。
ST_STATUS_DDL = """
CREATE TABLE IF NOT EXISTS st_status (
    board       VARCHAR NOT NULL,             -- LIVE
    symbol_id   VARCHAR NOT NULL,
    ts          DATE NOT NULL,                -- 状态日（逐交易日）
    is_st       BOOLEAN NOT NULL,             -- 恒 TRUE（正行存储）
    source_id   VARCHAR NOT NULL,
    ingested_at TIMESTAMP NOT NULL,
    PRIMARY KEY (board, symbol_id, ts)
)
"""

# 列清单唯一出处（G007 grep 证人 + data 层 normalize 对齐用）
BARS_COLUMNS = (
    "board", "season_id", "symbol_id", "ts",
    "open", "high", "low", "close", "volume", "amount",
    "adj_factor", "halted", "limit_up", "limit_down",
    "source_id", "as_of", "ingested_at", "freshness",
)
FRESHNESS_VALUES = ("FRESH", "DELAYED", "STALE")
BOARD_VALUES = ("LIVE", "SYNTH", "BLIND")
# B247/EM-11：日历 market 值域单源（trade_dates.market 注释 CN_A|US_EQ——
# upsert_trade_dates 写入口值域闸消费；⛔ 调用方字面量散布第二处）。
MARKET_VALUES = ("CN_A", "US_EQ")
