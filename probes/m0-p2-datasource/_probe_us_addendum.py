# probes/m0-p2-datasource · 美股补测（B005 第二跑）：yfinance 重试 / stooq 备用 URL / akshare 美股两通路
# 隔离 venv 里跑：venv/Scripts/python.exe probes/m0-p2-datasource/_probe_us_addendum.py
# 读数并入 results-us-addendum.json；⛔ 覆盖第一跑。
import concurrent.futures as cf
import datetime as dt
import json
import time

R = {"probe": "M0-P2-US-addendum", "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(), "paths": {}}


def guard(name, fn, timeout=150):
    e = {"ok": False, "detail": None, "error": None}
    R["paths"][name] = e
    try:
        with cf.ThreadPoolExecutor(max_workers=1) as ex:
            d = ex.submit(fn).result(timeout=timeout)
        e["ok"] = True; e["detail"] = d
    except Exception as ex:
        e["error"] = str(ex)[:400]
    print(name, json.dumps(e, ensure_ascii=False)[:400])


def yf_retry():
    import yfinance as yf
    tms = {}
    out = {}
    h = None
    tt = time.perf_counter()
    try:
        h = yf.Ticker("AAPL").history(period="1mo")
        tms["single_aapl_ms"] = round((time.perf_counter()-tt)*1000, 1)
    except Exception as ex:
        out["single_error"] = str(ex)[:200]
    if h is not None and len(h):
        out["aapl_bars"] = int(len(h))
        out["aapl_last_date"] = str(h.index[-1].date())
        out["aapl_last_close"] = float(h["Close"].iloc[-1])
    return out


def stooq_alt():
    import requests
    out = {}
    urls = ["https://stooq.com/q/d/l/?s=aapl.us&d1=20240101&d2=20241231&i=d",
            "https://stooq.pl/q/d/l/?s=aapl.us&i=d"]
    for u in urls:
        tt = time.perf_counter()
        try:
            r = requests.get(u, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            out[u.split("//")[1][:20]] = {"status": r.status_code, "head": r.text[:60], "ms": round((time.perf_counter()-tt)*1000, 1)}
        except Exception as ex:
            out[u.split("//")[1][:20]] = {"error": str(ex)[:120]}
    return out


def ak_us_sina():
    import akshare as ak
    tt = time.perf_counter()
    h = ak.stock_us_daily(symbol="AAPL", adjust="")
    return {"bars": int(len(h)), "last_date": str(h.iloc[-1]["date"]), "last_close": float(h.iloc[-1]["close"]), "ms": round((time.perf_counter()-tt)*1000, 1)}


def ak_us_em():
    import akshare as ak
    tt = time.perf_counter()
    h = ak.stock_us_hist(symbol="105.AAPL", period="daily", start_date="20240101", end_date="20241231", adjust="")
    return {"bars": int(len(h)), "cols_head": list(h.columns)[:8], "ms": round((time.perf_counter()-tt)*1000, 1)}


guard("yfinance_retry", yf_retry)
guard("stooq_alt", stooq_alt, timeout=90)
guard("akshare_us_sina", ak_us_sina)
guard("akshare_us_eastmoney", ak_us_em)
R["finished_iso"] = dt.datetime.now(dt.timezone.utc).isoformat()
with open("probes/m0-p2-datasource/results-us-addendum.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=2, default=str)
print("done -> results-us-addendum.json")
