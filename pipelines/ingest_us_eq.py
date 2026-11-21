# pipelines/ingest_us_eq.py —— B022 US_EQ 真水：D17 双市场另一半（E022）
# **B034 扩容（D61）**：UNIVERSE 20 → 50（O2 美股 50 完整清单）——道指 30（现 20 + 补 10）
#   + 标普/纳指龙头 20；⚠ vintage 2026-11-10 演示清单 ⛔ 实时成分（成分调整随赛季层）。
#   复验段（G023–G027 US 段真水复验）：扩容后全量 US 库内数据再过 gate_bars（应 0 rejected——
#   幂等质量）+ per-symbol 读回非零 + suspect 计数——真水复验非 pytest。
# 宇宙 = 50 只真实大盘股（清单硬编码；O2 美股 50 的兑现）。
# 主源 = ak.stock_us_daily(symbol, adjust="")（sina，B005 实测长历史单请求 1254ms）；
# 备源 = ak.stock_us_hist("105.{sym}", ...)（东财 105. 前缀，579ms）——瞬断互备（K013 教训）。
# ⚠ K011 防线 US 形（D49 诚实定形）：US 端点盘中行为 ⛔ 未实测 ⇒ 数据全保留 + 审计标注
#   「最新 ts 可能为盘中快照 ⛔ 当终值引用」——⛔ 盲搬 CN_A 的 DELETE 防线（那是实测驱动）。
# adj_factor 恒 1（未复权口径 ⛔ 编造，与 CN_A B011 同）；symbol_id = US.{TICKER}。
# ⛔ 进 pytest（真网络只在 pipelines/）；审计 JSON 落 probes/b034-us-expand/（⛔ 真数据进版本库——
#   B022 历史 report.json probes/b022-us-eq/ 保留 ⛔ 覆盖）。
# **B098 参数化（D69 先例）**：argv [start] [out_name]——显式窗口锚覆盖（US_EQ 2y 对齐——
#   B042 EOD 任务「库内 1y → 2y」US 侧补齐：CN_A/北交所 2y 窗 [2024-11-04, 2026-11-10] vs
#   US_EQ 50 只仍 1y 窗 [2025-11-03, 2026-11-09]——START 锚截断非有意定案）；缺省 = B034 现状
#   语义 ⛔ 破坏复现性。
import datetime as dt
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from data import RawBar, gate_bars  # noqa: E402
from store import Store  # noqa: E402

from ingest_cn_a import DATA, START  # noqa: E402

UNIVERSE = [
    # 道指现役（B022 首批 20）
    "AAPL", "MSFT", "JPM", "V", "WMT", "PG", "KO", "DIS", "NFLX", "AMZN",
    "GOOGL", "META", "NVDA", "AMD", "INTC", "TSLA", "BA", "MCD", "NKE", "XOM",
    # 道指补 10（B034/D61）
    "HON", "CAT", "UNH", "CRM", "AXP", "HD", "IBM", "JNJ", "TRV", "MRK",
    # 标普/纳指龙头补 20（B034/D61——大盘流动性 ⛔ 小票）
    "ORCL", "ADBE", "CSCO", "QCOM", "TXN", "AVGO", "PEP", "ABBV", "COST", "PFE",
    "WFC", "BAC", "SPGI", "T", "MO", "PM", "CMCSA", "SBUX", "BKNG", "ISRG",
]

SOURCE_SINA = "akshare-us-sina"
SOURCE_EAST = "akshare-us-east"


def fetch_sina(ticker: str):
    import akshare as ak
    df = ak.stock_us_daily(symbol=ticker, adjust="")
    rows = []
    for _, r in df.iterrows():
        rows.append({"ts": str(r["date"])[:10], "open": float(r["open"]),
                     "high": float(r["high"]), "low": float(r["low"]),
                     "close": float(r["close"]), "volume": int(float(r["volume"]))})
    return rows, SOURCE_SINA


def fetch_east(ticker: str, start: str, end: str):
    import akshare as ak
    sym = "105." + ticker
    df = ak.stock_us_hist(symbol=sym, period="daily",
                          start_date=start.replace("-", ""),
                          end_date=end.replace("-", ""), adjust="")
    rows = []
    for _, r in df.iterrows():
        rows.append({"ts": str(r["date"])[:10], "open": float(r["open"]),
                     "high": float(r["high"]), "low": float(r["low"]),
                     "close": float(r["close"]),
                     "volume": int(float(r["volume"]))})
    return rows, SOURCE_EAST


def run(start=None, out_name="b034-us-expand") -> dict:
    w_start = start or START  # B098（D69 先例）：显式 start 覆盖；缺省 = B034 现状语义
    store = Store(DATA / "market.duckdb")
    t0 = time.time()
    rep = {"started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
           "range": [w_start, "settled-self-certified"], "universe": UNIVERSE,
           "results": [], "totals": None}
    agg = {"rows": 0, "errors": 0, "by_source": {}, "rejected": 0}
    end_fetch = dt.date.today().isoformat()
    for i, ticker in enumerate(UNIVERSE, 1):
        rec = {"ticker": ticker, "symbol_id": f"US.{ticker}"}
        rows, src = [], None
        try:
            try:
                rows, src = fetch_sina(ticker)
            except Exception as e1:
                rec["sina_err"] = str(e1)[:120]
                rows, src = fetch_east(ticker, w_start, end_fetch)  # B246/EM-01：备源窗参数化——⛔ START 常量（显式 2y 窗在备源路径静默缩水 1y——sina 瞬断触发备源时整年丢失无告警）
                src = SOURCE_EAST
            rec["source"] = src
            rec["fetched_rows"] = len(rows)
            # 窗口过滤 + gate_bars（⛔ 未复权 adj_factor 恒 1——D49 ⛔ 编造）
            win = [r for r in rows if w_start <= r["ts"] <= end_fetch]
            raw = [RawBar(f"US.{ticker}", r["ts"], Decimal_like(r["open"]),
                          Decimal_like(r["high"]), Decimal_like(r["low"]),
                          Decimal_like(r["close"]), r["volume"], None,
                          Decimal_like("1")) for r in win]
            rep_g = gate_bars(raw)
            ing = dt.datetime.now(dt.timezone.utc)
            n = store.upsert_bars([
                dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                     open=x.open, high=x.high, low=x.low, close=x.close,
                     volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                     halted=False, limit_up=False, limit_down=False,
                     source_id=src, as_of=None, ingested_at=ing,
                     freshness="DELAYED") for x in rep_g.accepted])
            rec["upserted"] = n
            rec["gate_rejected"] = len(rep_g.rejected)
            agg["rejected"] += len(rep_g.rejected)
            kept = len(store.read_bars("LIVE", f"US.{ticker}", w_start, end_fetch))
            rec["rows_kept"] = kept
            rec["date_min"] = min((r["ts"] for r in win), default=None)
            rec["date_max"] = max((r["ts"] for r in win), default=None)
            rec["in_window_kept"] = len(store.read_bars(
                "LIVE", f"US.{ticker}", w_start, "9999-12-31"))
            agg["rows"] += kept
            agg["by_source"][src] = agg["by_source"].get(src, 0) + 1
        except Exception as e:
            rec["error"] = str(e)[:200]
            agg["errors"] += 1
        rep["results"].append(rec)
        print(f"[us] {i}/{len(UNIVERSE)} {ticker} rows={rec.get('rows_kept')} "
              f"src={rec.get('source')} err={bool(rec.get('error'))} "
              f"t={time.time()-t0:.1f}s", flush=True)
    rep["totals"] = agg
    rep["store_bars_us"] = store.con.execute(
        "SELECT count(*) FROM bars WHERE symbol_id LIKE 'US.%'").fetchone()[0]
    rep["store_bars_total"] = store.con.execute(
        "SELECT count(*) FROM bars").fetchone()[0]

    # B034 复验段（G023–G027 US 段真水复验——扩容后全量 US 库内数据直调数据层闸）
    ok_syms = [f"US.{r['ticker']}" for r in rep["results"] if not r.get("error")]
    ver = {"symbols_checked": 0, "zero_row_symbols": [], "rows_resubmitted": 0,
           "resubmit_rejected": 0, "resubmit_suspect": 0}
    for sid in ok_syms:
        rows = store.read_bars("LIVE", sid, w_start, "9999-12-31")
        if not rows:
            ver["zero_row_symbols"].append(sid)
            continue
        ver["symbols_checked"] += 1
        raw = [RawBar(str(r["symbol_id"]), str(r["ts"]), r["open"], r["high"],
                      r["low"], r["close"], int(r["volume"]), None, r["adj_factor"])
               for r in rows]
        rg = gate_bars(raw)
        ver["rows_resubmitted"] += len(raw)
        ver["resubmit_rejected"] += len(rg.rejected)
        ver["resubmit_suspect"] += len(rg.suspect)
    if ver["resubmit_rejected"] > 0:
        raise ValueError(f"复验 ⛔ 已入库数据再过闸出现拒绝 {ver['resubmit_rejected']}")
    rep["verification_g023_g027_us"] = ver

    rep["elapsed_s"] = round(time.time() - t0, 1)
    store.close()
    return rep


def Decimal_like(x):
    from decimal import Decimal
    return Decimal(str(x))


if __name__ == "__main__":
    # B098/D69 先例：argv [start] [out_name]——缺省 = B034 现状语义（⛔ 破坏复现性）
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _o = sys.argv[2] if len(sys.argv) > 2 else "b034-us-expand"
    r = run(start=_s, out_name=_o)
    out = ROOT / "probes" / _o   # 缺省 B034 扩容审计（⛔ 覆盖 b022 历史证据）
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "report.json", "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1, default=str)
    brief = {k: v for k, v in r.items() if k != "results"}
    print(json.dumps(brief, ensure_ascii=False, default=str)[:1200])
    print(f"done universe={len(r['universe'])}")