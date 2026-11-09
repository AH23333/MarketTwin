# 模型冻结（G045；D45；work/01 §4 ModelRegistry 契约）。
# 幂等键 (strategy_hash, params_hash, season_id)：同键再冻结 ⇒ 返回既有条目
# （experiment_N 继承——服务端权威，调用方传新 N ⛔ 覆盖）；params_hash 变 ⇒ 新条目（新 model）。
# ⛔ 修改/删除既有条目（旧模型复活⇒红）——store 只暴露 freeze/get，⛔ update/delete/drop。
# frozen_at 调用方注入（模块 ⛔ 取时钟）；experiment_N 调用方从 ledger 取（N 继承）。
import json
import sqlite3

_DDL = """
CREATE TABLE IF NOT EXISTS models (
  strategy_hash TEXT NOT NULL,
  params_hash TEXT NOT NULL,
  season_id TEXT NOT NULL,
  feature_versions TEXT NOT NULL,
  experiment_N INTEGER NOT NULL,
  frozen_at TEXT NOT NULL,
  PRIMARY KEY (strategy_hash, params_hash, season_id)
);
"""

_FORBIDDEN_METHODS = ("update", "delete", "drop", "unfreeze")


class ModelStore:
    def __init__(self, path):
        self.con = sqlite3.connect(path)
        self.con.execute(_DDL)
        self.con.commit()

    def freeze(self, *, strategy_hash: str, params_hash: str, feature_versions,
               season_id: str, experiment_N: int, frozen_at: str) -> dict:
        if experiment_N < 1:
            raise ValueError(
                f"experiment_N={experiment_N} ⛔（冻结前必须已在 ledger 记账——G045）")
        row = self.con.execute(
            "SELECT strategy_hash, params_hash, season_id, feature_versions, "
            "experiment_N, frozen_at FROM models WHERE strategy_hash=? AND "
            "params_hash=? AND season_id=?",
            (strategy_hash, params_hash, season_id)).fetchone()
        if row is not None:
            return {"strategy_hash": row[0], "params_hash": row[1],
                    "season_id": row[2], "feature_versions": row[3],
                    "experiment_N": row[4], "frozen_at": row[5],
                    "idempotent": True}              # N 继承（服务端权威，⛔ 覆盖）
        self.con.execute(
            "INSERT INTO models VALUES (?,?,?,?,?,?)",
            (strategy_hash, params_hash, season_id,
             json.dumps(feature_versions, sort_keys=True), experiment_N, frozen_at))
        self.con.commit()
        return {"strategy_hash": strategy_hash, "params_hash": params_hash,
                "season_id": season_id,
                "feature_versions": json.dumps(feature_versions, sort_keys=True),
                "experiment_N": experiment_N, "frozen_at": frozen_at,
                "idempotent": False}

    def get(self, strategy_hash: str, params_hash: str, season_id: str):
        row = self.con.execute(
            "SELECT strategy_hash, params_hash, season_id, feature_versions, "
            "experiment_N, frozen_at FROM models WHERE strategy_hash=? AND "
            "params_hash=? AND season_id=?",
            (strategy_hash, params_hash, season_id)).fetchone()
        if row is None:
            return None
        return {"strategy_hash": row[0], "params_hash": row[1], "season_id": row[2],
                "feature_versions": row[3], "experiment_N": row[4],
                "frozen_at": row[5]}


def assert_immutable_api(store) -> None:
    """G045 变异臂主人：⛔ 修改/删除既有条目的途径存在 ⇒ 红（旧模型复活防线）。"""
    for m in _FORBIDDEN_METHODS:
        if hasattr(store, m):
            raise ValueError(f"ModelStore ⛔ 暴露 {m}——冻结条目 ⛔ 修改/删除（G045）")