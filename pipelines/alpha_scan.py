# pipelines/alpha_scan.py —— B055 α 生产化数据源注册管道（D83）。
# ① synth 盘：synth L1 生成器 generate（锚点 = LIVE 盘 CN_A 训练段 [2026-04-01, 2026-06-30]
#    前 30 只——⛔ 保留期/holdout 泄漏（G031 t_anchor 防线 + 窗口钉 TRAIN_END 内）；
#    n_days=23 对齐 BLIND holdout rel_days 形态；seed 绑定赛季 id 确定性）
#    → synth_snapshot.json（合成 bars 本体——运行时产物 ⛔ 提交，add 清单排除）。
# ② live 注册：holdout 窗口（blind_split.blind_period 同构 B028 口径）+ symbols 清单
#    → live_scan.json（元数据 ⛔ bars 本体——真数据只进 data/；bars 服务端 live_store 现读重算）。
# ③ audit 摘要（counts/window/独立复算 sharpe 对照面——⛔ 预计算 α ⛔ 当服务端口径：
#    服务端 rank 端点运行时重算（D83），audit sharpe 仅审计对照面）。
# ⛔ 进 pytest（真库管道——B022/B028 执行计数约束模式）。
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from blind.split import blind_period  # noqa: E402
from synth.gate import stylized_facts_gate  # noqa: E402
from synth.generate import generate  # noqa: E402
from store import Store  # noqa: E402

from ingest_cn_a import DATA  # noqa: E402

OUT = ROOT / "probes" / "b055-alpha-scan"
SEASON_ID = "S2026Q1"
TRAIN_END = "2026-06-30"
VALID_END = "2026-09-30"
EMBARGO = 5
HOLDOUT_LEN = 60
ANCHOR_START = "2026-04-01"
N_ANCHOR_SYMS = 30
SYNTH_DAYS = 23
SYNTH_SEED = "S2026Q1-alpha-scan"


def _sharpe(cols):
    """等权组合 sharpe 独立实现（audit 对照面——⛔ import server；season_e2e 同构）。"""
    R = np.array([[cols[j][i + 1] / cols[j][i] - 1.0 for j in range(len(cols))]
                  for i in range(len(cols[0]) - 1)])
    r = R.mean(axis=1)
    sd = float(r.std())
    return round(float(r.mean() / sd * np.sqrt(len(r))), 6) if sd > 0 else 0.0


def _cols(rows):
    """dict 行 → (T,N) close 列组（⛔ 缺格——audit 对照面按缺格如实记 null）。"""
    sy = sorted({r["symbol_id"] for r in rows})
    ts = sorted({str(r["ts"]) for r in rows})
    tp = {t: i for i, t in enumerate(ts)}
    sp = {s: j for j, s in enumerate(sy)}
    close = np.full((len(ts), len(sy)), np.nan)
    for r in rows:
        close[tp[str(r["ts"])], sp[r["symbol_id"]]] = float(r["close"])
    if np.isnan(close).any():
        raise ValueError("缺格")
    return [[close[i, j] for i in range(len(ts))] for j in range(len(sy))]


def _gate_check(anchor_rows) -> dict:
    """B236/DS-01（D242）：风格化事实闸门接线（D9「不达标 ⛔ 开盘」——原生产
    快照管线 generate 后直接落盘，gate 全仓零调用——8 项统计保真无闸放行）。
    verdict 非 OK ⇒ RuntimeError 拒绝落盘 synth_snapshot.json（任一 FAIL 整批
    作废 ⛔ 差一点就放行——同构 CI 99% 带 G028/G029）。"""
    gate = stylized_facts_gate(anchor_rows, t_anchor=TRAIN_END, seed=SYNTH_SEED,
                               n_days=SYNTH_DAYS, block=30)
    if gate["verdict"] != "OK":
        fails = sorted(f for f, it in gate["items"].items() if not it["passed"])
        raise RuntimeError(
            f"synth 快照 ⛔ 落盘：风格化事实闸门 VOID（FAIL：{', '.join(fails)}"
            "——D9 不达标 ⛔ 开盘）")
    return gate


def run() -> dict:
    store = Store(DATA / "market.duckdb")
    OUT.mkdir(parents=True, exist_ok=True)
    rep: dict = {"season_id": SEASON_ID, "steps": []}

    # ① 锚点提取（训练段内 ⛔ holdout/embargo）+ synth 生成
    # B245/EM-06：锚点完备过滤——原 LIMIT-only「任一根即入选」⇒ 停牌/次新缺行标的
    # 入选 ⇒ generate() _anchor_matrix 缺行 raise（快照无法重产）；blind_snapshot
    # complete_universe 防线同步（B224 先例）：满格标的（窗内 ts 全集齐）字典序
    # 取前 N_ANCHOR_SYMS——不足如实缩量落账（anchor_complete 步 want/kept）。
    anchor_days = [str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT ts FROM bars WHERE board='LIVE' "
        "AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%' "
        "AND ts BETWEEN ? AND ? ORDER BY ts",
        [ANCHOR_START, TRAIN_END]).fetchall()]
    syms = [str(r[0]) for r in store.con.execute(
        "SELECT symbol_id FROM bars WHERE board='LIVE' "
        "AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%' "
        "AND ts BETWEEN ? AND ? GROUP BY symbol_id "
        "HAVING count(DISTINCT ts) = ? ORDER BY symbol_id LIMIT ?",
        [ANCHOR_START, TRAIN_END, len(anchor_days), N_ANCHOR_SYMS]).fetchall()]
    rep["steps"].append({"step": "anchor_complete", "days": len(anchor_days),
                         "want": N_ANCHOR_SYMS, "kept": len(syms)})
    anchor_rows = []
    for s in syms:
        for r in store.read_bars("LIVE", s, ANCHOR_START, TRAIN_END):
            anchor_rows.append({"symbol_id": s, "ts": str(r["ts"]),
                                "close": str(r["close"]), "volume": int(r["volume"])})
    if not anchor_rows:
        raise RuntimeError("锚点 ⛔ 空（训练段库内无数据——先跑回填管道）")
    synth_bars = generate(anchor_rows, t_anchor=TRAIN_END, n_days=SYNTH_DAYS,
                          block=30, seed=SYNTH_SEED)
    gate = _gate_check(anchor_rows)   # B236/DS-01：闸门先行（VOID 拒落盘——D9）
    (OUT / "synth_snapshot.json").write_text(json.dumps(
        {"season_id": SEASON_ID, "synth_bars": synth_bars}, ensure_ascii=False),
        encoding="utf-8")
    rep["steps"].append({"step": "synth", "anchor_syms": len(syms),
                         "anchor_bars": len(anchor_rows),
                         "synth_bars": len(synth_bars), "seed": SYNTH_SEED,
                         "stylized_gate": gate["verdict"]})
    print(f"[1] synth: anchor {len(syms)} syms/{len(anchor_rows)} bars → "
          f"{len(synth_bars)} synth bars", flush=True)

    # ② holdout 窗口 + symbols → live_scan.json（⛔ bars 本体——真数据只进 data/）
    b0, b1 = blind_period(TRAIN_END, VALID_END, EMBARGO, HOLDOUT_LEN)
    settled_end = str(store.con.execute(
        "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id NOT LIKE 'US.%'"
    ).fetchone()[0])
    live_window = [b0, min(b1, settled_end)]
    live_syms = [str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' "
        "AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%' "
        "AND ts BETWEEN ? AND ? ORDER BY symbol_id",
        [live_window[0], live_window[1]]).fetchall()]
    (OUT / "live_scan.json").write_text(json.dumps(
        {"season_id": SEASON_ID, "window": live_window, "symbols": live_syms},
        ensure_ascii=False), encoding="utf-8")
    live_rows = []
    for s in live_syms:
        for r in store.read_bars("LIVE", s, live_window[0], live_window[1]):
            live_rows.append({"symbol_id": s, "ts": str(r["ts"]),
                              "close": str(r["close"])})
    rep["steps"].append({"step": "live_scan", "window": live_window,
                         "symbols": len(live_syms), "bars": len(live_rows)})
    print(f"[2] live_scan: window {live_window} {len(live_syms)} syms "
          f"{len(live_rows)} bars", flush=True)

    # ③ audit 摘要（独立复算 sharpe 对照面——服务端运行时重算为准 D83）
    sa = _sharpe(_cols(synth_bars))
    try:
        la = _sharpe(_cols(live_rows))
        la_note = "ok"
    except ValueError:
        la = None
        la_note = "live 窗口缺格（停牌缺行——audit 对照面记 null；服务端 rank 同口径 400）"
    audit = {"season_id": SEASON_ID, "synth_bars": len(synth_bars), "seed": SYNTH_SEED,
             "anchor_syms": len(syms), "anchor_window": [ANCHOR_START, TRAIN_END],
             "live_window": live_window, "live_symbols": len(live_syms),
              "live_bars": len(live_rows), "sharpe_synth_audit": sa,
              "sharpe_live_audit": la, "sharpe_live_note": la_note,
              "stylized_gate_verdict": gate["verdict"],
              "note": "audit 对照面——服务端 rank 运行时重算为准（D83 ⛔ 读预计算 α）"}
    (OUT / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    print(f"[3] audit: sharpe_synth={sa} sharpe_live={la}（{la_note}）", flush=True)
    return audit


if __name__ == "__main__":
    run()