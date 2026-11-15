# 试验记账 N（docs/07 §4.1；work/01 §4 Experiment 契约；D29）。
# 存储 = stdlib sqlite3 单文件（默认 data/experiments.sqlite；/data/ 已锚定 ignore，K009）。
# ⛔ 本模块只提供 record/count——delete/reset/update 途径不设（客户端 ⛔ 重置，docs/02 §6.1）。
# created_at 由调用方注入（模块 ⛔ 取时钟，测试确定性）；N = count(account_id, season_id)。
import json
import sqlite3

SPLIT_PURGED_EMBARGO = "PURGED_EMBARGO"  # work/01 §4 Experiment.split 唯一合法值（D28）

_DDL = """
CREATE TABLE IF NOT EXISTS experiments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id TEXT NOT NULL,
  season_id TEXT NOT NULL,
  strategy_hash TEXT NOT NULL,
  params_hash TEXT NOT NULL,
  train_window TEXT NOT NULL,
  valid_window TEXT NOT NULL,
  split TEXT NOT NULL,
  metrics TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


class ExperimentLedger:
    def __init__(self, path):
        self.con = sqlite3.connect(path)
        self.con.execute(_DDL)
        self.con.commit()

    def record(self, *, account_id, season_id, strategy_hash, params_hash,
               train_window, valid_window, split, metrics, created_at) -> int:
        """落一条试验账 ⇒ 返回记账后的 N。
        split ⛔ 非 PURGED_EMBARGO（随机 K-fold 实验在记账口拒绝，D28/D29）。"""
        if split != SPLIT_PURGED_EMBARGO:
            raise ValueError(
                f"split={split!r} ⛔——平台唯一合法切分 {SPLIT_PURGED_EMBARGO}（D28/docs/07 §3）")
        self.con.execute(
            "INSERT INTO experiments (account_id, season_id, strategy_hash, params_hash,"
            " train_window, valid_window, split, metrics, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (account_id, season_id, strategy_hash, params_hash, train_window,
             valid_window, split, json.dumps(metrics, sort_keys=True), created_at))
        self.con.commit()
        return self.count(account_id, season_id)

    def count(self, account_id, season_id) -> int:
        row = self.con.execute(
            "SELECT COUNT(*) FROM experiments WHERE account_id = ? AND season_id = ?",
            (account_id, season_id)).fetchone()
        return int(row[0])

    def close(self) -> None:
        """B147：服务端每请求一账本（api backtest 端点——连接 ⛔ 泄漏）。"""
        self.con.close()