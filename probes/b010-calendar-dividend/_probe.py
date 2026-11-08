# B010-C1 探针：公司行动（分红/拆股）与交易日历端点实测（M0 遗留前置 → E018）
# 跑法：D:\Python\python.exe _probe.py（隔离取证，⛔ 产品依赖；akshare/baostock 为 B005 探针 venv 同型环境）
# 判据：docs/04 §4.2（公司行动字段）§4.3（日历 capability）；出口 = capability 有无 + 字段 + 延迟 + 样本。
import datetime as dt
import json
import time

import numpy as np

R = {"probe": "B010-calendar-dividend", "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
     "paths": {}, "error": None}


def timed(fn):
    t0 = time.perf_counter()
    out = fn()
    return out, round((time.perf_counter() - t0) * 1000, 1)


def guard(name, fn):
    entry = {"ok": False, "detail": None, "error": None}
    R["paths"][name] = entry
    try:
        d = fn()
        entry["ok"] = True
        entry["detail"] = d
        print("[OK]", name, json.dumps(d, ensure_ascii=False, default=str)[:300])
    except Exception as e:
        entry["error"] = str(e)[:400]
        print("[FAIL]", name, entry["error"][:200])


# ---------- baostock ----------
def bs_calendar():
    import baostock as bs
    lg = bs.login()
    rs = bs.query_trade_dates(start_date="2026-01-01", end_date="2026-11-08")
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    trading = sum(1 for r in rows if r[1] == "1")
    bs.logout()
    return {"rows": len(rows), "trading_days": trading,
            "sample": rows[:2], "fields": ["calendar_date", "is_trading_day"]}


def bs_dividends():
    import baostock as bs
    bs.login()
    rs = bs.query_dividend_data(code="sh.600519", year="2024", yearType="report")
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    fields = rs.fields if hasattr(rs, "fields") else None
    bs.logout()
    return {"rows": len(rows), "fields": fields, "sample": rows[:2]}


def bs_adjust():
    import baostock as bs
    bs.login()
    rs = bs.query_adjust_factor(code="sh.600519", start_date="2020-01-01", end_date="2026-11-08")
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    bs.logout()
    return {"rows": len(rows), "sample_first": rows[0] if rows else None,
            "sample_last": rows[-1] if rows else None}


# ---------- akshare ----------
def ak_calendar():
    import akshare as ak
    df, ms = timed(lambda: ak.tool_trade_date_hist_sina())
    return {"rows": int(len(df)), "cols": list(df.columns), "ms": ms,
            "head": [str(x) for x in df.head(2).values.tolist()]}


def ak_dividend_candidates():
    import akshare as ak
    out = {}
    for fname in ["stock_dividend_cninfo", "stock_history_dividend_detail", "stock_fhps_em"]:
        try:
            fn = getattr(ak, fname)
            # 不同端点签名不同：逐个试常见调用形
            attempts = []
            for kwargs in ({"symbol": "贵州茅台"}, {"symbol": "600519"},
                           {"symbol": "600519", "date": "2024"}, {}):
                try:
                    df, ms = timed(lambda kw=kwargs: fn(**kw))
                    attempts.append({"call": str(kwargs), "rows": int(len(df)),
                                     "cols": list(df.columns)[:12], "ms": ms})
                    break
                except Exception as e:
                    attempts.append({"call": str(kwargs), "error": str(e)[:120]})
            out[fname] = attempts
        except AttributeError:
            out[fname] = "NOT_IN_AKSHARE"
    return out


guard("baostock_calendar", bs_calendar)
guard("baostock_dividends", bs_dividends)
guard("baostock_adjust_factor", bs_adjust)
guard("akshare_calendar_sina", ak_calendar)
guard("akshare_dividend_candidates", ak_dividend_candidates)

R["finished_iso"] = dt.datetime.now(dt.timezone.utc).isoformat()
with open("results.json", "w", encoding="utf-8") as f:
    json.dump(R, f, ensure_ascii=False, indent=2, default=str)
print("done -> results.json")
