# pipelines/us_dividends.py —— B104 US DIVIDEND actions 补录执行刀（D139/D140/D141）
# 背景：B103 五路探测 SEC EDGAR XBRL companyconcept 胜出（免 key 官方——D137 三支柱
#   之③「金额不可对拍」被打破：16 次对拍 13 次 diff ≤5.3%）⇒ D139 补录候选重开；
#   本刀 = D139 设计兑现（ex-date = qfq 推导 + 金额 = SEC 对拍 ±5% 验证带 + 超带拒录）。
# ex-date 推导（B101 信号面）：因子 F = raw/qfq；除息日 F 下跳——dev = F_prev/F_cur - 1
#   ∈ [500, 50000] ppm（下限 = B101 信号下限 5e-4；上限 5% 排除拆股/灾变/源端断层带）；
#   derived = dev × raw_prev（比例复权法市场项一阶相消——B103 对拍算术）。
# 阶跃驻留检验（噪声/游走 vs 真除息阶跃）：前后 PERSIST_WIN 日因子均值各自钉住阶跃
#   前后水平（偏差 ≤ 50% 阶跃幅度）——PFE 式低价股因子游走（B101：393 条跳变混合）
#   均值回归形态被拒；真除息阶跃驻留（BKNG/HON 实盘 B103 16 行实证）。
# SEC 金额面：Declared + CashPaid 双 concept 合并 facts → _select_rate_facts 承载面：
#   ① 同期（concept+start+end）多次申报（原始 vs 拆后重述——BKNG 2025Q1 9.6 原始
#   vs 0.38 拆后重述）⇒ 取最早 filed（原始申报 = 市场定价基准面；跨 concept 同期
#   双申报面 ⛔ 去重）；② 期长 ≤ 100d 直入
#   （季频申报值）；③ 期长 > 100d（YTD/年频）仅当 val == 同 start 组最短 fact 值
#   时入（BKNG 季率 YTD 期标注惯例：FY/H1/9M fact 承载季度率——同值族判据；HON
#   累计式 YTD 递增族（1.13→2.26→3.39）⛔ 入）；ex-date 覆盖窗 = ex ∈ [start-45d,
#   end+45d]；拆后申报口径换算：fact 值 × (ex, filed] 间 SPLIT 比率积（BKNG
#   2026-03-06 ex 先于 2026-04-06 拆：SEC 0.42 × 25 = 10.5 拆前等效——B103 手工
#   换算机械化）；对拍 |derived - V_eff|/V_eff ≤ 5% 取最小差（D139 验证带）。
# 季频链护栏（假阳性终闸——B043 假数据 > 缺数据教训；D141 行级链放宽）：排序后
#   相邻过带日期间距 ∈ [84, 98]d（真季 89-92d ± 3d 推导噪声）连通成链（≥2 成员）
#   ⇒ 链成员行放行、孤立行 hold（如实落账 ⛔ 零散放行）；⛔ 同星期几（季度 89-92d
#   mod 7 ≠ 0——星期几漂移 ±3-4d：IBM 94/92d、TXN 89/95/87d、XOM 94d、BKNG
#   91/98d 全链 vs AVGO 72d 假对/185d 断链/CRM 175d ⛔ 链——B104 held 现读）。
# per_share_cash = SEC V_eff（官方申报值权威面；|derived - V_eff| ≤ 5% 带内自洽）。
# 窗口 [2024-11-04, yesterday]（US_EQ 2y 锚——B098/D135 对齐；K011 ⛔ 今日盘中）。
# SEC 公平使用：UA 声明 + ≤10 req/s（0.4s 间隔）。
# 纯函数 _find_candidates/_select_rate_facts/_eligible_facts/_split_scale/
# _best_sec_match/_chain_released_dates 为证人面（tests/data/test_d140_us_dividends.py）。
# ⛔ 进 pytest（真网络只在 pipelines/——B084 先例）；审计 probes/b104-us-dividends/report.json。
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from store import Store  # noqa: E402

DATA = ROOT / "data"
US_START = "2024-11-04"      # US_EQ 2y 窗口锚（B098/D135 对齐）
CAND_FLOOR_PPM = D("500")    # 候选下限 5e-4（B101 信号下限——5× 舍入噪声）
CAND_CAP_PPM = D("50000")    # 候选上限 5%（拆股/灾变/源端断层带排除——B101 分桶）
PERSIST_WIN = 10             # 阶跃驻留检验窗口（交易日）
PERSIST_TOL = D("0.5")       # 驻留偏差 ≤ 50% 阶跃幅度（游走均值回归 vs 真阶跃驻留）
SEC_BAND = D("0.05")         # SEC 对拍验证带 ±5%（D139）
FACT_MAX_DAYS = 100          # 承载面直入期长上限（规则②；>100d 仅同值族承载③）
FACT_MARGIN_DAYS = 45        # ex-date 对 fact 期窗余量（申报期 vs 除息日错位容差）
CHAIN_MIN_DAYS = 84          # 季频链间距下限（真季 89-92d - 3d 推导噪声——D141）
CHAIN_MAX_DAYS = 98          # 季频链间距上限（BKNG 98d 边界实证含——D141）
SEC_SLEEP = 0.4              # SEC 请求间隔（≤10 req/s 公平使用）
SEC_UA = "MarketTwin market-data-audit research@markettwin.local"
CONCEPTS = ("CommonStockDividendsPerShareDeclared",
            "CommonStockDividendsPerShareCashPaid")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
CONCEPT_URL = "https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/us-gaap/{concept}.json"


def _find_candidates(days, raw_close, qfq_close,
                     floor_ppm=CAND_FLOOR_PPM, cap_ppm=CAND_CAP_PPM,
                     persist_win=PERSIST_WIN, persist_tol=PERSIST_TOL):
    """(days, raw_close, qfq_close) 对齐序列 → [(ts, dev_ppm int, derived Decimal)]。
    因子 F = raw/qfq；除息候选：dev = F_prev/F_cur - 1 ∈ [floor, cap] ppm（正向下跳）
    + 阶跃驻留：前 persist_win 日因子均值钉 F_prev、后 persist_win 日钉 F_cur
    （各自偏差 ≤ persist_tol × 阶跃幅度——游走/断层余波拒）。
    derived = dev × raw_prev（B103 对拍算术）。零值/缺失防护：任一侧 0 ⇒ 跳过。"""
    n = len(days)
    F = []
    for i in range(n):
        if raw_close[i] and qfq_close[i]:
            F.append(D(str(raw_close[i])) / D(str(qfq_close[i])))
        else:
            F.append(None)
    out = []
    for i in range(1, n):
        fp, fc = F[i - 1], F[i]
        if fp is None or fc is None or fc == 0:
            continue
        dev = fp / fc - D("1")
        floor = floor_ppm / D("1000000")
        cap = cap_ppm / D("1000000")
        if dev < floor or dev > cap:
            continue
        pre = [F[j] for j in range(max(0, i - persist_win), i) if F[j] is not None]
        post = [F[j] for j in range(i + 1, min(n, i + 1 + persist_win)) if F[j] is not None]
        if not pre or not post:
            continue
        pre_avg = sum(pre) / len(pre)
        post_avg = sum(post) / len(post)
        if abs(pre_avg - fp) > persist_tol * dev * fp:
            continue
        if abs(post_avg - fc) > persist_tol * dev * fc:
            continue
        derived = dev * D(str(raw_close[i - 1]))
        ppm = (dev * D("1000000")).to_integral_value(rounding="ROUND_HALF_UP")
        out.append((days[i], int(ppm), derived))
    return out


def _eligible_facts(facts, ex_ts, margin_days=FACT_MARGIN_DAYS):
    """SEC facts → ex-date 覆盖窗内子集：ex_ts ∈ [start - margin, end + margin]
    （申报期 vs 除息日错位容差；期长/承载面过滤移 _select_rate_facts——B104 返工）。"""
    ex = dt.date.fromisoformat(ex_ts)
    out = []
    for f in facts:
        s = dt.date.fromisoformat(f["start"])
        e = dt.date.fromisoformat(f["end"])
        if s - dt.timedelta(days=margin_days) <= ex <= e + dt.timedelta(days=margin_days):
            out.append(f)
    return out


def _select_rate_facts(facts, max_days=FACT_MAX_DAYS):
    """facts 承载面选择（B104 返工修正——run 2 期长直滤误杀 + 拆后重述误配双缺陷）：
    ① 同期（concept, start, end）多次申报（原始 vs 拆后重述——BKNG 2025Q1 9.6
       原始 filed 2025-04-29 vs 0.38 拆后重述 filed 2026-04-28）⇒ 取最早 filed
       （原始申报 = 市场定价基准面）；跨 concept 同期面 ⛔ 去重（双申报面并存）；
    ② 期长 ≤ max_days 直入（季频申报值）；
    ③ 期长 > max_days（YTD/年频）仅当组内存在 ≤ max_days 更短锚且 val == 同
       start 组最短 fact 值时入（BKNG 季率 YTD 期标注惯例：FY/H1/9M fact 承载
       季度率——同值族判据；HON 累计式 YTD 递增族（1.13→2.26→3.39）与 YTD-only
       年频组 ⛔ 入）。"""
    by_period: dict = {}
    for f in sorted(facts, key=lambda x: (x.get("filed") or "9999-12-31",
                                          x["start"], x["end"])):
        key = (f.get("concept", ""), f["start"], f["end"])
        if key not in by_period:
            by_period[key] = f
    deduped = list(by_period.values())
    min_by_start: dict = {}
    for f in deduped:
        dur = (dt.date.fromisoformat(f["end"]) - dt.date.fromisoformat(f["start"])).days
        s = f["start"]
        cur = min_by_start.get(s)
        if cur is None or dur < cur[0]:
            min_by_start[s] = (dur, f["val"])
    out = []
    for f in deduped:
        dur = (dt.date.fromisoformat(f["end"]) - dt.date.fromisoformat(f["start"])).days
        if dur <= max_days:
            out.append(f)
            continue
        anchor = min_by_start.get(f["start"])
        if (anchor is not None and anchor[0] <= max_days
                and D(f["val"]) == D(anchor[1]) and dur > anchor[0]):
            out.append(f)
    return out


def _split_scale(splits, ex_ts, filed):
    """(ex_ts, filed] 间 SPLIT 比率积（SEC 申报面拆后口径 → ex-date 口径换算系数；
    BKNG 2026-03-06 ex 先于 2026-04-06 拆 ⇒ 0.42 × 25 = 10.5 拆前等效）。"""
    ex = dt.date.fromisoformat(ex_ts)
    fd = dt.date.fromisoformat(filed) if filed else ex
    r = D("1")
    for ts, ratio in splits:
        t = dt.date.fromisoformat(str(ts))
        if ex < t <= fd:
            r *= ratio
    return r


def _best_sec_match(derived, facts, splits, ex_ts, band=SEC_BAND):
    """derived（ex-date 口径 Decimal）vs SEC 申报值 → (V_eff, diff) or None。
    facts 先经 _select_rate_facts 承载面选择（①同期最早 filed ②期长 ③同值族），
    再 ex-date 覆盖窗；候选值 = {V, V × 拆口换算}（拆前/拆后申报面双试）；
    |diff| ≤ band 取最小差。"""
    best = None
    for f in _eligible_facts(_select_rate_facts(facts), ex_ts):
        v = D(f["val"])
        scale = _split_scale(splits, ex_ts, f["filed"])
        for cand in (v, v * scale):
            if cand <= 0:
                continue
            diff = (derived - cand) / cand
            if abs(diff) <= band and (best is None or abs(diff) < abs(best[1])):
                best = (cand, diff)
    return best


def _chain_released_dates(dates, lo=CHAIN_MIN_DAYS, hi=CHAIN_MAX_DAYS):
    """季频链成员集（D141 行级链放宽）：排序后相邻间距 ∈ [lo, hi] 的连通链
    （≥2 成员）成员集；⛔ 同星期几（季度 89-92d mod 7 ≠ 0——星期几漂移 ±3-4d
    实证：IBM 94/92d、TXN 89/95/87d、XOM 94d、BKNG 91/98d 全链）；孤立行 ⛔
    （IBM 2025-01-30 artifact 无链 hold 面——AVGO 72d 假对/185d 断链同拒）。"""
    ds = sorted(dt.date.fromisoformat(str(d)) for d in dates)
    released: set = set()
    i = 0
    while i < len(ds):
        j = i
        while j + 1 < len(ds) and lo <= (ds[j + 1] - ds[j]).days <= hi:
            j += 1
        if j > i:
            released.update(ds[i:j + 1])
        i = j + 1
    return released


def _http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": SEC_UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_ticker_map():
    """company_tickers.json → {ticker 大写: CIK 10 位零填充}（一次拉取全量映射）。"""
    payload = _http_json(TICKERS_URL)
    return {str(v["ticker"]).upper(): str(v["cik_str"]).zfill(10)
            for v in payload.values()}


def _fetch_concept_facts(cik, concept):
    """companyconcept JSON → facts [{start, end, val, filed, form, concept}]；
    404（concept 从未申报 = 零分红负向确认面）⇒ None。
    ⚠ units 键现读 = 'USD/shares'（per-share 面 ⛔ 'USD'——B104 首跑 84 请求全空
    实证——K016 键名现读纪律家族）；遍历全部 unit 键（兼容面）。"""
    try:
        payload = _http_json(CONCEPT_URL.format(cik=cik, concept=concept))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    out = []
    for arr in (payload.get("units") or {}).values():
        for u in arr:
            if "start" not in u or "end" not in u:
                continue
            out.append({"start": u["start"], "end": u["end"], "val": str(u["val"]),
                        "filed": u.get("filed", ""), "form": u.get("form", ""),
                        "concept": concept.rsplit("PerShare", 1)[-1]})
    return out


def run(out_name="b104-us-dividends") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = time.time()
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    rep: dict = {
        "started_iso": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": "sina-qfq(akshare) ex-date 推导 + SEC EDGAR XBRL 金额对拍（D139/D140）",
        "window": [US_START, yesterday],
        "params": {"cand_floor_ppm": str(CAND_FLOOR_PPM), "cand_cap_ppm": str(CAND_CAP_PPM),
                   "persist_win": PERSIST_WIN, "persist_tol": str(PERSIST_TOL),
                   "sec_band": str(SEC_BAND), "fact_max_days": FACT_MAX_DAYS,
                   "fact_margin_days": FACT_MARGIN_DAYS,
                   "chain_days": [CHAIN_MIN_DAYS, CHAIN_MAX_DAYS]},
    }
    syms = sorted(str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id LIKE 'US.%'").fetchall())
    # 幂等面（type 感知——DIVIDEND 行 (symbol, ts) 集合）
    existing = {(str(r[0]), str(r[1])) for r in store.con.execute(
        "SELECT symbol_id, ts FROM corporate_actions WHERE board='LIVE'"
        " AND type='DIVIDEND' AND symbol_id LIKE 'US.%' AND ts BETWEEN ? AND ?",
        [dt.date.fromisoformat(US_START), dt.date.fromisoformat(yesterday)]).fetchall()}
    # 拆口换算面（SPLIT 行 → {symbol: [(ts, ratio)]}）
    splits_by_sym: dict = {}
    for sid, ts, ratio in store.con.execute(
        "SELECT symbol_id, ts, split_ratio FROM corporate_actions WHERE board='LIVE'"
        " AND type='SPLIT' AND symbol_id LIKE 'US.%'").fetchall():
        splits_by_sym.setdefault(str(sid), []).append((str(ts), D(str(ratio))))
    rep["syms_n"] = len(syms)
    rep["existing_us_dividend_rows"] = len(existing)
    print(f"[1] 库内 US 标的 {len(syms)} 只；window: [{US_START},{yesterday}]；"
          f"既有 US DIVIDEND 行 {len(existing)}", flush=True)

    import akshare as ak  # 惰性导入（⛔ 模块级——tests importlib 加载面安全——B089 先例）

    # ---- 阶段 1：qfq 扫描 → ex-date 候选 ----
    cands: dict = {}
    agg = {"scanned": 0, "no_bars": 0, "scan_errors": 0, "cand_syms": 0, "candidates": 0}
    for idx, sid in enumerate(syms, 1):
        try:
            bars = store.read_bars("LIVE", sid, US_START, yesterday)
            if not bars:
                agg["no_bars"] += 1
                continue
            qfq = ak.stock_us_daily(symbol=sid.split(".", 1)[1], adjust="qfq")
            qd = {str(d)[:10]: float(c) for d, c in zip(qfq["date"], qfq["close"])}
            kept = [r for r in bars if str(r["ts"]) in qd]
            days = [str(r["ts"]) for r in kept]
            raw = [float(r["close"]) for r in kept]
            qc = [qd[str(r["ts"])] for r in kept]
            found = _find_candidates(days, raw, qc)
            agg["scanned"] += 1
            if found:
                cands[sid] = found
                agg["cand_syms"] += 1
                agg["candidates"] += len(found)
        except Exception as e:
            agg["scan_errors"] += 1
            rep.setdefault("scan_errors_detail", []).append(f"{sid}: {str(e)[:150]}")
        print(f"[scan] {idx}/{len(syms)} {sid} cand_syms={agg['cand_syms']} "
              f"cands={agg['candidates']} err={agg['scan_errors']} t={time.time()-t0:.1f}s",
              flush=True)
    rep["scan_totals"] = agg
    print(f"[2] qfq 扫描完成：cand_syms={agg['cand_syms']} candidates={agg['candidates']} "
          f"t={time.time()-t0:.1f}s", flush=True)

    # ---- 阶段 2：SEC 映射 + facts 拉取 + 对拍 ----
    sec_agg = {"tickers_ok": False, "no_cik": 0, "no_sec_facts": 0,
               "sec_requests": 0, "matched_syms": 0, "matched": 0, "band_rejected": 0}
    sym_detail: list = []
    matched_by: dict = {}
    try:
        tickers = _fetch_ticker_map()
        sec_agg["tickers_ok"] = True
    except Exception as e:
        rep["tickers_error"] = str(e)[:200]
        tickers = {}
    for sid in sorted(cands):
        ticker = sid.split(".", 1)[1]
        cik = tickers.get(ticker.upper())
        if not cik:
            sec_agg["no_cik"] += 1
            sym_detail.append({"symbol": sid, "stage": "no_cik",
                               "candidates_n": len(cands[sid])})
            continue
        facts: list = []
        try:
            for concept in CONCEPTS:
                got = _fetch_concept_facts(cik, concept)
                sec_agg["sec_requests"] += 1
                time.sleep(SEC_SLEEP)
                if got:
                    facts += got
        except Exception as e:
            rep.setdefault("sec_errors_detail", []).append(f"{sid}: {str(e)[:150]}")
            sym_detail.append({"symbol": sid, "stage": "sec_error",
                               "candidates_n": len(cands[sid])})
            continue
        if not facts:
            sec_agg["no_sec_facts"] += 1
            sym_detail.append({"symbol": sid, "stage": "no_sec_facts",
                               "cik": cik, "candidates_n": len(cands[sid])})
            continue
        splits = splits_by_sym.get(sid, [])
        matched = []
        rejected = []
        for ts, ppm, derived in sorted(cands[sid]):
            best = _best_sec_match(derived, facts, splits, ts)
            if best:
                matched.append({"ts": ts, "dev_ppm": ppm,
                                "derived": str(derived.quantize(D("0.000001"))),
                                "v_eff": str(best[0]),
                                "diff_pct": float((best[1] * D("100"))
                                                  .quantize(D("0.01")))})
            else:
                rejected.append({"ts": ts, "dev_ppm": ppm,
                                 "derived": str(derived.quantize(D("0.000001")))})
        sec_agg["matched"] += len(matched)
        sec_agg["band_rejected"] += len(rejected)
        if matched:
            sec_agg["matched_syms"] += 1
            matched_by[sid] = matched
        sym_detail.append({"symbol": sid, "stage": "reconciled", "cik": cik,
                           "facts_n": len(facts), "candidates_n": len(cands[sid]),
                           "matched": matched, "band_rejected_n": len(rejected)})
        print(f"[sec] {sid} matched={len(matched)} band_rej={len(rejected)} "
              f"t={time.time()-t0:.1f}s", flush=True)
    rep["sec_totals"] = sec_agg
    rep["symbol_detail"] = sym_detail

    # ---- 阶段 3：季频链护栏 + 入库（D141 行级链成员放行）----
    ing = dt.datetime.now(dt.timezone.utc)
    ins_agg = {"eligible_syms": 0, "cadence_held_syms": 0, "upserted": 0,
               "already": 0, "held_matched_rows": 0,
               "chain_released_rows": 0, "chain_held_rows": 0}
    inserted_rows: list = []
    held_rows: list = []
    for sid in sorted(matched_by):
        matched = matched_by[sid]
        released = _chain_released_dates([m["ts"] for m in matched])
        rel_ms = [m for m in matched
                  if dt.date.fromisoformat(str(m["ts"])) in released]
        held_ms = [m for m in matched
                   if dt.date.fromisoformat(str(m["ts"])) not in released]
        if held_ms:
            ins_agg["held_matched_rows"] += len(held_ms)
            held_rows.append({"symbol": sid, "matched": held_ms,
                              "chain_held": bool(rel_ms)})
        if not rel_ms:
            ins_agg["cadence_held_syms"] += 1
            continue
        ins_agg["eligible_syms"] += 1
        ins_agg["chain_released_rows"] += len(rel_ms)
        if held_ms:
            ins_agg["chain_held_rows"] += len(held_ms)
        batch = []
        for m in rel_ms:
            if (sid, m["ts"]) in existing:
                ins_agg["already"] += 1
                continue
            batch.append(dict(board="LIVE", symbol_id=sid, ts=m["ts"],
                              type="DIVIDEND", per_share_cash=D(m["v_eff"]),
                              split_ratio=None,
                              source_id="sina-qfq+sec-xbrl", ingested_at=ing))
            inserted_rows.append({"symbol": sid, "ts": m["ts"],
                                  "per_share_cash": m["v_eff"],
                                  "dev_ppm": m["dev_ppm"], "diff_pct": m["diff_pct"]})
        ins_agg["upserted"] += store.upsert_actions(batch)
    rep["insert_totals"] = ins_agg
    rep["inserted_rows"] = inserted_rows
    rep["cadence_held_detail"] = held_rows

    # 收口读数（现读——⛔ 凭计数器）
    rep["us_dividend_rows_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id LIKE 'US.%'"
        " AND type='DIVIDEND'").fetchall()[0][0]
    rep["us_actions_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id LIKE 'US.%'"
    ).fetchall()[0][0]
    rep["actions_total_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchall()[0][0]
    rep["div_by_symbol"] = {str(r[0]): int(r[1]) for r in store.con.execute(
        "SELECT symbol_id, count(*) FROM corporate_actions WHERE symbol_id LIKE 'US.%'"
        " AND type='DIVIDEND' GROUP BY symbol_id ORDER BY symbol_id").fetchall()}
    rep["elapsed_s"] = round(time.time() - t0, 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] eligible={ins_agg['eligible_syms']} upserted={ins_agg['upserted']} "
          f"already={ins_agg['already']} held_syms={ins_agg['cadence_held_syms']} "
          f"chain_released={ins_agg['chain_released_rows']} "
          f"chain_held={ins_agg['chain_held_rows']} "
          f"us_dividends={rep['us_dividend_rows_after']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _o = sys.argv[1] if len(sys.argv) > 1 else "b104-us-dividends"
    run(out_name=_o)
