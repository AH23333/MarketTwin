# pipelines/season_e2e.py —— B033 赛季端到端接线实战（D60；G044/G045/G046/G047）
# 输入 = B028 BLIND 快照（真实混淆面 11,374 bars——rand_id × rel_idx，⛔ 含 secret_map——I6）。
# 五段：① 读快照 ② 模型冻结（G045：首冻 + 幂等复冻两路 + assert_immutable_api）
#       ③ 揭示公平复验（G046：reveal_schedule 与快照内调度表逐项相等 + byok raise 变异臂）
#       ④ 权威结算（G044/D44：server_rerun 服务端重算 Decimal，client_claim 一致/偏差两路——
#          official 恒 = server_rerun，divergence 如实记录）
#       ⑤ 排名口径（G047/D47：主分 = BLIND 盲测百分位（5 人演示池）+ assert_rank_purity
#          + 假实现变异臂（source=SYNTH ⇒ raise））。
# ⛔ 进 pytest（真水管道——B022/B028 执行计数约束模式）；审计摘要落 probes/b033-season-e2e/
#   audit.json（⛔ 真数据进版本库）；experiment_N/frozen_at = 演示注入值（生产：N 从 ledger 取、
#   时刻真实注入——模块 ⛔ 取时钟）。演示策略 = 等权组合夏普；基准池 = 4 随机权重（seed 固定）。
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from season.rank import assert_rank_purity, official_rank  # noqa: E402
from season.registry import ModelStore, assert_immutable_api  # noqa: E402
from season.reveal import reveal_schedule  # noqa: E402
from season.settlement import settle  # noqa: E402

SNAP = ROOT / "probes" / "b028-blind-snapshot" / "snapshot.json"
OUT = ROOT / "probes" / "b033-season-e2e"
SEASON_ID = "S2026Q1"
FROZEN_AT = "2026-11-10T00:00:00Z"   # 演示注入（生产 = 真实时刻，模块 ⛔ 取时钟）
EXPERIMENT_N = 1                     # 演示值（生产 = 从 ledger 取——G045）

STRATEGY_NAME = "equal_weight_sharpe_v1"
STRATEGY_HASH = hashlib.sha256(STRATEGY_NAME.encode()).hexdigest()[:16]
PARAMS_NAME = "w=uniform-1/N"
PARAMS_HASH = hashlib.sha256(PARAMS_NAME.encode()).hexdigest()[:16]
FEATURE_VERSIONS = {"bars": "v2", "universe": "v2"}


def _matrix(snap):
    """混淆面 → (closes (T,N), symbols, tss)（服务端权威侧重排——盲盘行列对齐）。"""
    bars = snap["blind_bars"]
    symbols = sorted({b["symbol_id"] for b in bars})
    tss = sorted({b["ts"] for b in bars})
    sp = {s: j for j, s in enumerate(symbols)}
    tp = {t: i for i, t in enumerate(tss)}
    px = np.full((len(tss), len(symbols)), np.nan)
    for b in bars:
        px[tp[b["ts"]], sp[b["symbol_id"]]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("盲盘 ⛔ 缺格（每 symbol×rel_day 必须齐）")
    return px, symbols, tss


def _daily_returns(px, weights):
    R = px[1:] / px[:-1] - 1.0
    w = np.asarray(weights, dtype=float) / len(weights)
    return R @ w


def _sharpe(r):
    sd = r.std()
    return float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0


def _max_drawdown(r):
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    return float(((eq - peak) / peak).min())


def _metrics(px, weights):
    r = _daily_returns(px, weights)
    return {"sharpe": Decimal(str(round(_sharpe(r), 6))),
            "cum_ret": Decimal(str(round(float(np.prod(1.0 + r) - 1.0), 6))),
            "max_dd": Decimal(str(round(_max_drawdown(r), 6)))}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db = OUT / "models.db"
    if db.exists():                      # 可重跑语义：产物每次重建（⛔ 残留库污染幂等验证）
        db.unlink()
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    audit = {"season_id": snap["season_id"], "snapshot": SNAP.name,
             "blind_bars": len(snap["blind_bars"]),
             "symbols": len({b["symbol_id"] for b in snap["blind_bars"]}),
             "rel_days": len({b["ts"] for b in snap["blind_bars"]})}
    px, _, _ = _matrix(snap)

    # ② 冻结（G045）：首冻 + 幂等复冻 + API 不可变性
    store = ModelStore(OUT / "models.db")
    assert_immutable_api(store)
    first = store.freeze(strategy_hash=STRATEGY_HASH, params_hash=PARAMS_HASH,
                         feature_versions=FEATURE_VERSIONS, season_id=SEASON_ID,
                         experiment_N=EXPERIMENT_N, frozen_at=FROZEN_AT)
    again = store.freeze(strategy_hash=STRATEGY_HASH, params_hash=PARAMS_HASH,
                         feature_versions=FEATURE_VERSIONS, season_id=SEASON_ID,
                         experiment_N=EXPERIMENT_N + 5,          # ⛔ 覆盖——N 必须继承
                         frozen_at=FROZEN_AT)
    if not (first["idempotent"] is False and again["idempotent"] is True
            and again["experiment_N"] == first["experiment_N"]):
        raise ValueError("G045 幂等/N 继承 ⛔ 失败")
    audit["freeze"] = {"first_idempotent": first["idempotent"],
                       "again_idempotent": again["idempotent"],
                       "experiment_N_inherited": again["experiment_N"],
                       "immutable_api": True}

    # ③ 揭示公平复验（G046）：确定性逐日 + byok raise 变异臂
    fresh = reveal_schedule(SEASON_ID, len({b["ts"] for b in snap["blind_bars"]}))
    snap_sched = [list(x) for x in snap["reveal_schedule"]]
    if [list(x) for x in fresh] != snap_sched:      # tuple/list 归一（首跑暴露 ⛔ 盲比）
        raise ValueError("G046 确定性 ⛔ 失败（同季同参数调度表 ≠ 快照内表）")
    byok_raised = False
    try:
        reveal_schedule(SEASON_ID, 22, byok=True)
    except ValueError:
        byok_raised = True
    if not byok_raised:
        raise ValueError("G046 变异臂 ⛔ 失败（byok=True 未 raise）")
    audit["reveal"] = {"deterministic_match": True, "n_days": len(fresh),
                       "byok_raise_caught": True}

    # ④ 权威结算（G044）：server_rerun 服务端重算 Decimal；client 一致/偏差两路
    server_rerun = _metrics(px, np.ones(px.shape[1]))
    same_claim = {k: float(v) for k, v in server_rerun.items()}
    s_same = settle(same_claim, server_rerun)
    bias_claim = dict(same_claim)
    bias_claim["cum_ret"] = float(server_rerun["cum_ret"]) + 0.01
    s_bias = settle(bias_claim, server_rerun)
    if s_same["diverged"] or s_bias["official"] != dict(server_rerun):
        raise ValueError("G044 权威口径 ⛔ 失败（official ⛔ ≠ server_rerun）")
    if not s_bias["diverged"] or "cum_ret" not in s_bias["divergence"]:
        raise ValueError("G044 divergence 检测 ⛔ 失败")
    audit["settle"] = {"server_keys": sorted(server_rerun),
                       "sharpe": str(server_rerun["sharpe"]),
                       "cum_ret": str(server_rerun["cum_ret"]),
                       "max_dd": str(server_rerun["max_dd"]),
                       "same_path_diverged": s_same["diverged"],
                       "bias_path_diverged": s_bias["diverged"],
                       "official_equals_server_rerun": True}

    # ⑤ 排名口径（G047）：5 人演示池（主策略等权 + 4 随机权重 seed 固定）
    pool = {"main_equal_weight": _sharpe(_daily_returns(px, np.ones(px.shape[1])))}
    for k in range(4):
        rng = np.random.default_rng(33000 + k)
        w = rng.uniform(0.2, 1.8, px.shape[1])
        pool[f"bench_random_{k}"] = _sharpe(_daily_returns(px, w))
    below = sum(1 for v in pool.values() if v < pool["main_equal_weight"])
    percentile = round(below / (len(pool) - 1), 4) if len(pool) > 1 else 1.0
    percentile = min(max(percentile, 0.0), 1.0)
    rank = official_rank(percentile, synth_alpha=0.12, live_alpha=0.05)
    assert_rank_purity(rank)
    if rank["official"]["source"] != "BLIND":
        raise ValueError("G047 主分来源 ⛔ 失败")
    fake = {"official": {"value": Decimal(str(percentile)), "source": "SYNTH"},
            "diagnostics": {}}
    fake_raised = False
    try:
        assert_rank_purity(fake)
    except ValueError:
        fake_raised = True
    if not fake_raised:
        raise ValueError("G047 变异臂 ⛔ 失败（source=SYNTH 未 raise）")
    audit["rank"] = {"pool_scores": {k: round(v, 6) for k, v in pool.items()},
                     "blind_percentile": percentile,
                     "official_source": rank["official"]["source"],
                     "purity_pass": True, "fake_source_raise_caught": True}

    (OUT / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()