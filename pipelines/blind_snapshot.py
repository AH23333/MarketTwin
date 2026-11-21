# pipelines/blind_snapshot.py —— B028 BLIND 赛季接线：四段管道实战（D55/E023）
# ① 保留期切分（blind_period，G033/D38——CN_A 库内数据 train/valid/embargo/holdout）
# ② 保留期数据提取（store.read_bars LIVE board ⛔ US.% 前缀——本刀 CN_A 口径）
# ③ 混淆（obfuscate，G032/D37——HMAC 派生 rand_id + rel_idx，server_secret MVP 演示值）
# ④ 揭示调度（reveal_schedule，G046/D46——确定性逐日）+ 泄漏检测（leak_scan ⛔ 原始残留⇒红）
#    + snapshot JSON 落 probes/b028-blind-snapshot/（blind_bars ⛔ 含 secret_map——I6）。
# ⛔ 进 pytest（真水管道）；blind_bars 审计 JSON ⛔ 真数据进版本库（审计摘要仅计数/覆盖口径）。
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from blind.obfuscate import (  # noqa: E402
    brute_force_guard, leak_scan, load_or_make_blind_secret, obfuscate, reveal)
from blind.split import assert_no_overlap, blind_period  # noqa: E402
from season.reveal import reveal_schedule  # noqa: E402
from sentiment import sentiment_enabled  # noqa: E402
from sentiment.blind import abstract_for_blind  # noqa: E402
from store import Store  # noqa: E402

from ingest_cn_a import DATA, START  # noqa: E402

TRAIN_END = "2026-06-30"
VALID_END = "2026-09-30"
EMBARGO = 5
HOLDOUT_LEN = 60
SEASON_ID = "S2026Q1"
# B229/MK-01 收口：secret ⛔ 演示字面量进 git（在库 demo secret ⇒ 暴举 517/517
# 全量复原实证）——env MARKETTWIN_BLIND_SECRET 优先 → secrets/local_blind_secret.txt
# （⛔ 入库）→ 皆无 ⇒ token_hex 生成落盘（D55 serve.py 同款协议）。
SECRET = load_or_make_blind_secret()
# 已泄露 secret 名册（MK-01 历史在库值——git 史永在 = 公共知识，作暴举检测向量）
COMPROMISED = ("demo-server-secret-B028",)


def run(season_id=SEASON_ID, out_name="b028-blind-snapshot",
        news_signals=None) -> dict:   # D120：LIVE 信号源接线骨架（None = 现状空信号零变更——D53 闸门防线同款——⛔ 破坏复现性——显式注入时生效——B064 同款张力解法）
    store = Store(DATA / "market.duckdb")
    rep: dict = {"season_id": season_id, "steps": [], "audit": {}}

    # ① 保留期切分（G033/D38）
    b0, b1 = blind_period(TRAIN_END, VALID_END, EMBARGO, HOLDOUT_LEN)
    assert_no_overlap((START, TRAIN_END), (TRAIN_END, VALID_END), (b0, b1))
    rep["steps"].append({"step": "blind_period", "blind_start": b0, "blind_end": b1,
                         "embargo": EMBARGO, "holdout_len": HOLDOUT_LEN})
    print(f"[1] blind_period: [{b0}, {b1}] embargo={EMBARGO} holdout={HOLDOUT_LEN}", flush=True)

    # settled_end = 库内 CN_A 最新 ts（数据自证——K011 US 形防线的 CN_A 同源口径）
    settled_end = str(store.con.execute(
        "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id NOT LIKE 'US.%'").fetchone()[0])
    rep["settled_end"] = settled_end

    # ② 保留期数据提取（LIVE board，CN_A 口径 ⛔ US.% 前缀）
    symbols = [str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' "
        "AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%' "
        "AND ts BETWEEN ? AND ?", [b0, min(b1, settled_end)]).fetchall()]
    symbols.sort()
    raw_bars = []
    for s in symbols:
        rows = store.read_bars("LIVE", s, b0, min(b1, settled_end))
        for r in rows:
            raw_bars.append({"symbol_id": s, "ts": str(r["ts"]),
                             "open": str(r["open"]), "high": str(r["high"]),
                             "low": str(r["low"]), "close": str(r["close"]),
                             "volume": int(r["volume"])})
    rep["steps"].append({"step": "extract", "symbols": len(symbols),
                         "bars": len(raw_bars)})
    print(f"[2] extract: {len(symbols)} symbols, {len(raw_bars)} bars "
          f"(window [{b0}, {min(b1, settled_end)}])", flush=True)

    # B224：完备 universe 过滤——停牌/次新缺日标的剔除（满格不变量：每 symbol×rel_day
    # 必须齐——服务面 _recompute_metrics pivot 前提（D71「快照 ⛔ 缺格」同款约束上移
    # 至提取面）；b028 时代数据天然满格 ⇒ 过滤零命中零漂移——既有证人不破坏）。
    days_all = sorted({b["ts"] for b in raw_bars})
    by_sym: dict = {}
    for b in raw_bars:
        by_sym.setdefault(b["symbol_id"], set()).add(b["ts"])
    complete = {s for s, d in by_sym.items() if len(d) == len(days_all)}
    raw_bars = [b for b in raw_bars if b["symbol_id"] in complete]
    symbols = sorted(complete)
    rep["steps"].append({"step": "complete_universe", "days": len(days_all),
                         "symbols_kept": len(symbols),
                         "sparse_dropped": len(by_sym) - len(complete)})
    print(f"[2b] complete_universe: kept {len(symbols)}/{len(by_sym)} symbols "
          f"({len(by_sym) - len(complete)} sparse dropped)", flush=True)

    # ③ 混淆（G032/D37——HMAC 派生 rand_id + rel_idx）
    blind_bars, secret_map = obfuscate(raw_bars, season_id=season_id, secret=SECRET)
    rep["steps"].append({"step": "obfuscate", "rand_ids": len(secret_map["symbols"]),
                         "rel_idx_days": len(secret_map["dates"])})
    print(f"[3] obfuscate: {len(secret_map['symbols'])} rand_ids, "
          f"{len(secret_map['dates'])} rel_days", flush=True)

    # 泄漏检测（G032 变异臂主人——blind_bars 序列化面 ⛔ 原始残留）
    hits = leak_scan(blind_bars, symbols, sorted(secret_map["dates"].keys()))
    rep["leak_scan"] = {"clean": len(hits) == 0, "hits": hits[:5]}
    print(f"[leak] clean={len(hits) == 0}", flush=True)

    # B229/MK-01：已泄露 secret 暴举复原检测——名册内任一 secret 可复原快照 ⇒
    # 破防 raise（⛔ 落盘盲盘产物——先换 secret 重产）
    bf = brute_force_guard(blind_bars, symbols, season_id, COMPROMISED)
    rep["brute_force_guard"] = bf
    if any(bf.values()):
        raise ValueError(
            f"MK-01 破防：已泄露 secret 仍可复原快照 {bf}——⛔ 落盘（换 secret 重产）")
    print(f"[guard] brute_force={bf}", flush=True)

    # ④ 揭示调度（G046/D46——确定性逐日）
    n_days = len(secret_map["dates"])
    schedule = reveal_schedule(season_id, n_days)
    rep["steps"].append({"step": "reveal_schedule", "days": n_days,
                         "first": schedule[0], "last": schedule[-1]})
    print(f"[4] reveal_schedule: {n_days} days, first={schedule[0]}, last={schedule[-1]}",
          flush=True)

    # 服务端还原抽检（reveal 逆映射——对首尾各 1 行验证 roundtrip）
    spot = reveal(blind_bars[:1] + blind_bars[-1:], secret_map)
    roundtrip_ok = (spot[0]["symbol_id"] == raw_bars[0]["symbol_id"]
                    and spot[-1]["ts"] == raw_bars[-1]["ts"])
    rep["roundtrip_spot_check"] = {"ok": roundtrip_ok}
    print(f"[roundtrip] ok={roundtrip_ok}", flush=True)

    # 审计（E023——⛔ 真数据进版本库：审计摘要仅计数/覆盖/泄漏口径）
    rep["audit"] = {
        "symbols": len(symbols), "bars": len(raw_bars),
        "blind_bars": len(blind_bars), "rand_ids": len(secret_map["symbols"]),
        "rel_days": len(secret_map["dates"]),
        "leak_clean": len(hits) == 0, "roundtrip_ok": roundtrip_ok,
        "brute_force_guard_clean": all(v == 0 for v in bf.values()),   # B229/MK-01：已泄露 secret 暴举复原 = 0
        "secret_map_serialized_in_snapshot": False,   # I6：⛔ secret_map 进快照
        "sentiment_enabled": sentiment_enabled(season_id),   # D89 一期骨架记录
        "sentiment_signals": abstract_for_blind(news_signals or [], secret_map, season_id),   # D120 接线骨架（news_signals=None ⇒ 现状 []——显式注入 + 门控 True ⇒ 真实映射）
    }

    # snapshot JSON（blind_bars ⛔ 含 secret_map——I6；审计摘要含计数口径）
    out = ROOT / "probes" / out_name
    out.mkdir(parents=True, exist_ok=True)
    snapshot = {"blind_bars": blind_bars, "season_id": season_id,
                "reveal_schedule": schedule,
                "sentiment_enabled": sentiment_enabled(season_id),   # D89 一期骨架记录
                "sentiment_signals": abstract_for_blind(news_signals or [], secret_map, season_id)}   # D120 接线骨架（None ⇒ 现状 []）
    with open(out / "snapshot.json", "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, default=str)
    with open(out / "audit.json", "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1, default=str)
    store.close()
    return rep


if __name__ == "__main__":
    # B036 参数化（D63）：argv [season_id] [out_dir_name]——缺省 = B028 原值（⛔ 破坏复现性）
    _sid = sys.argv[1] if len(sys.argv) > 1 else "S2026Q1"
    _out = sys.argv[2] if len(sys.argv) > 2 else "b028-blind-snapshot"
    r = run(season_id=_sid, out_name=_out)
    print(json.dumps({k: v for k, v in r.items() if k != "steps"},
                     ensure_ascii=False, default=str)[:800])
    print("done")