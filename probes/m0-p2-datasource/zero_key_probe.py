# probes/m0-p2-datasource · M0-P2 零 key 开源数据通路实证（B005 / G002 修订口径 / E005-E006-E010/E001-E002）
#
# 目的：用户 2026-11-08 裁决「没有真 key，找开源项目实测通路」。本脚本在隔离 venv 里
# 对【零 key 可得的真实通路】跑出实测读数（⛔ 文档摘要当实测）：
#   - akshare（东财/新浪等网页接口聚合，开源免费）
#   - baostock（无需注册，A 股历史 + 复权因子）
#   - yfinance（非官方 Yahoo 端点，开源）
#   - stooq 直接 CSV 端点（requests，无 key）
#   - 变异臂：Alpha Vantage 以 invalid key 请求 ⇒ 必须观察到明确拒绝（证明限额真实存在，⛔ 假设无限）
# 每通路读数：连通成败 / 首次+多次延迟 / 样本 bar 数与质量 / 批量能力 / 失败模式（HTTP 码或异常文本）。
#
# 跑法（在 venv 里）：
#   probes/m0-p2-datasource/venv/Scripts/python.exe probes/m0-p2-datasource/zero_key_probe.py
#   输出：probes/m0-p2-datasource/results.json（读数）+ stdout 摘要
# 判据：G002（修订口径见 work/05）——至少一 A 股通路 + 一美股通路拿到可交易日历级 daily bars，且限额/失败模式有真实观察记录。

import concurrent.futures as cf
import datetime as dt
import json
import sys
import time
import traceback

RESULTS = {"probe": "M0-P2-zero-key", "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
           "paths": {}, "mutation_arms": {}, "caveats": [], "error": None}


def timed(fn, *a, **kw):
    t0 = time.perf_counter()
    out = fn(*a, **kw)
    return out, round((time.perf_counter() - t0) * 1000, 1)


def run_with_timeout(fn, sec, label):
    with cf.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(fn)
        return fut.result(timeout=sec)  # raises TimeoutError


def guard(name, fn, timeout=90):
    entry = {"ok": False, "latency_first_ms": None, "detail": None, "error": None}
    RESULTS["paths"][name] = entry
    try:
        r = run_with_timeout(fn, timeout, name)
        entry["ok"] = True
        entry["detail"] = r
    except Exception as e:
        entry["error"] = (str(e) or type(e).__name__)[:500]
        print(f"[FAIL] {name}: {entry['error'][:300]}")
    else:
        print(f"[OK] {name}: {json.dumps(r, ensure_ascii=False)[:400]}")


def probe_akshare():
    import akshare as ak
    out = {"version": ak.__version__}
    # 批量能力：全市场列表（1 请求 ⇒ 5000+ 只）
    codes, out["list_batch_ms"] = timed(lambda: ak.stock_info_a_code_name())
    out["universe_rows"] = int(len(codes))
    # 未复权 daily
    h0, out["hist_q_no_adj_ms"] = timed(lambda: ak.stock_zh_a_hist(
        symbol="600519", period="daily", start_date="20240101", end_date="20241231", adjust=""))
    out["hist_bars"] = int(len(h0))
    cols = set(h0.columns)
    out["hist_has_ohlc"] = all(c in cols for c in ["开盘", "收盘", "最高", "最低"])
    out["hist_cols_sample"] = list(h0.columns)[:12]
    # 延迟 3 连样本（观察限流倾向）
    lats = []
    for sym in ["000001", "600000", "300750"]:
        _, ms = timed(lambda: ak.stock_zh_a_hist(symbol=sym, period="daily",
                    start_date="20241001", end_date="20241231", adjust=""))
        lats.append(ms)
    out["hist_multi_latency_ms"] = lats
    # 指数日线（撮合基准用）
    idx, out["index_daily_ms"] = timed(lambda: ak.index_zh_a_hist(symbol="000300", period="daily",
                                        start_date="20240101", end_date="20241231"))
    out["index_bars"] = int(len(idx))
    return out


def probe_baostock():
    import baostock as bs
    out = {}
    lg, out["login_ms"] = timed(lambda: bs.login())
    out["login_error_code"] = lg.error_code
    out["login_msg"] = lg.error_msg
    if lg.error_code != "0":
        bs.logout(); out["first_fail_mode"] = "login rejected"
        return out
    t0 = time.perf_counter()
    rs = bs.query_history_k_data_plus("sh.600519",
        "date,open,high,low,close,volume,amount,turn,pctChg,adjustflag",
        start_date="2024-01-01", end_date="2024-12-31", frequency="d", adjustflag="3")
    out["hist_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    out["hist_error_code"] = rs.error_code
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    out["hist_bars"] = len(rows)
    out["hist_2024_last_row"] = rows[-1] if rows else None
    # 复权因子通路（baostock 特色：query_adjust_factor）
    af = bs.query_adjust_factor(code="sh.600519", start_date="2024-01-01", end_date="2024-12-31")
    afrows = []
    while af.error_code == "0" and af.next():
        afrows.append(af.get_row_data())
    out["adjust_factor_rows"] = len(afrows)
    out["adjust_factor_last"] = afrows[-1] if afrows else None
    # 批量：某交易日全市场证券列表
    ds = "2024-12-31"
    alls = bs.query_all_stock(day=ds)
    arows = []
    while alls.error_code == "0" and alls.next():
        arows.append(alls.get_row_data())
    out["universe_one_request_rows"] = len(arows)
    bs.logout()
    return out


def probe_yfinance():
    import yfinance as yf
    out = {"yf_version": yf.__version__}
    h, out["aapl_ms"] = timed(lambda: yf.Ticker("AAPL").history(period="1y"))
    out["aapl_bars"] = int(len(h))
    out["aapl_last_close"] = float(h["Close"].iloc[-1]) if len(h) else None
    out["aapl_last_date"] = str(h.index[-1].date()) if len(h) else None
    # 批量能力：多 ticker download 一次调用
    dh, out["multi_download_ms"] = timed(lambda: yf.download(["AAPL", "MSFT", "SPY"], period="3mo", progress=False, auto_adjust=False))
    out["multi_rows"] = int(len(dh))
    return out


def probe_stooq():
    import requests
    out = {}
    r, out["ms"] = timed(lambda: requests.get(
        "https://stooq.com/q/d/l/?s=aapl.us&i=d", timeout=20))
    out["http_status"] = r.status_code
    lines = r.text.strip().split("\n")
    out["csv_rows"] = len(lines) - 1
    out["header"] = lines[0][:60]
    out["last_line"] = lines[-1][:60] if len(lines) > 1 else None
    return out


def arm_invalid_key():
    """变异臂：AV 以无效 key 请求 ⇒ 必须被拒。报成功 ⇒ G002 变异臂红（限额不存在/说谎）。"""
    import requests
    r, ms = timed(lambda: requests.get(
        "https://www.alphavantage.co/query",
        params={"function": "TIME_SERIES_DAILY", "symbol": "AAPL", "apikey": "INVALID_KEY_LOOMY_PROBE"},
        timeout=30))
    body = r.text[:200]
    rejected = ("Note" in body or r.status_code in (401, 403, 429) or "Invalid API" in body
                or "premium" in body.lower() or "call" in body.lower())
    return {"http_status": r.status_code, "latency_ms": ms, "body_head": body,
            "observed_rejection": bool(rejected)}


def main():
    guard("akshare", probe_akshare, timeout=180)
    guard("baostock", probe_baostock, timeout=120)
    guard("yfinance", probe_yfinance, timeout=180)
    guard("stooq", probe_stooq, timeout=60)
    try:
        RESULTS["mutation_arms"]["alphavantage_invalid_key"] = run_with_timeout(arm_invalid_key, 60, "arm")
    except Exception as e:
        RESULTS["mutation_arms"]["alphavantage_invalid_key"] = {"error": str(e)[:300]}
    print("ARM:", json.dumps(RESULTS["mutation_arms"], ensure_ascii=False)[:300])
    RESULTS["caveats"] = [
        "读数出自本机单次实跑（中国网络出口），⛔ 代表所有玩家网络；M1 前对同通路做二次复跑对照。",
        "akshare/baostock/yfinance 是网页端点聚合，⛔ SLA；限速与封禁是常态风险（E010）。",
        "G002 修订口径：零 key 免费通路 ⇒ 观察到的失败模式与批量能力进实测读数；官方 key 限额（AV/Alpaca/Massive/FMP）记为 BYOK 场景 ⛔ 本次实测范围。",
    ]
    RESULTS["finished_iso"] = dt.datetime.now(dt.timezone.utc).isoformat()
    RESULTS["total_ms"] = round((dt.datetime.fromisoformat(RESULTS["finished_iso"]) -
                                 dt.datetime.fromisoformat(RESULTS["started_iso"])).total_seconds() * 1000)
    with open("probes/m0-p2-datasource/results.json", "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=2, default=str)
    print("status=done results -> probes/m0-p2-datasource/results.json")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        RESULTS["error"] = traceback.format_exc()[-800:]
        try:
            with open("probes/m0-p2-datasource/results.json", "w", encoding="utf-8") as f:
                json.dump(RESULTS, f, ensure_ascii=False, indent=2, default=str)
        finally:
            print("status=error\n", RESULTS["error"])
        sys.exit(1)
