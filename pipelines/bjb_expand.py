# pipelines/bjb_expand.py —— B084 北交所二期数据面·试点真水入库（D117/E064）
# 试点清单 = 920xxx 现役低段号 17 只（用户拍板 10-20 只、920xxx 新段优先——D114 规则层已就绪
#   bjb ±30.5% 段位；83x 老段 hist 零数据（832317 空——D117 探测）+ 87x/43x 现役零只——
#   段位覆盖口径如实调整为 920xxx 主段；810x 定转债券段 ⛔ 试点清单天然避开——board_of 误归留注记）。
# 真水源 = ak.stock_zh_a_hist（东财 hist——D117 四发探测实锤对现役 920xxx 支持——920001/920002
#   各 24 行真 K 线实证；baostock 北交所零支持实锤——清单 7451 行全沪深 + K 线三形态全败）——
#   source_id='akshare'（与 600165 行同源）。
# 拉取/gate/upsert 惯例照抄 bank_expand.py（B067 模式——gate_bars + suspect 率 alarm）。
# ⛔ 今日盘中 bar（K011——end 钉动态 yesterday，⛔ 当终值引用今日）；⛔ 进 pytest（真网络只在
#   pipelines/）；审计 probes/b084-bjb-expand/report.json（摘要口径——⛔ 真数据进版本库）。
# ⛔ BLIND 快照重产（D95 裁决延续：新标的只影响未来赛季生成——D75c 现状）。
# ⛔ gate 过闸 suspect 率审计（K016 对策——真水首跑 >1% 事故级处置——bjb ±30.5% 段位下
#   真实行情 suspect 率应低）。
# 东财 hist 中文列映射钉（K016 适配器纪律——列名映射 ⛔ 位置索引）：
#   日期→ts / 开盘→open / 收盘→close / 最高→high / 最低→low / 成交量→volume（手——东财 hist
#   口径 → ×100 股归一 B246/EM-03——⛔ 手股并存 REPLACE 100× 漂移）
#   成交额→amount（元）；adjust=""（不复权——库内 adj_factor 恒 1 口径 D49/B011）；halted 全 False
#   （东财 hist 停牌日无行——gaps 语义——B054 先例）；limit_up/limit_down=False（gate 段位在 ingest 侧）。
import datetime as dt
import time
import json
import sys
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

import akshare as ak  # noqa: E402

from data import gate_bars  # noqa: E402
from data.provider import RawBar  # noqa: E402
from store import Store  # noqa: E402

DATA = ROOT / "data"
PILOT = ["920001", "920002", "920003", "920005", "920006", "920007", "920008",
         "920009", "920010", "920011", "920012", "920014", "920015", "920016",
         "920017", "920018", "920019"]     # 920xxx 现役低段号 17 只（D117 试点）
CN_START = "2024-11-04"     # 2y 窗口起点（与库内 CN_A 口径一致——B042 先例）


def _pilot_syms() -> list:
    return list(PILOT)


def _all_syms() -> list:
    """全量清单 = spot_em 现读 920xxx 主段（D119——试点端到端验证后放大——B067 先例）。
    ⛔ iloc[:,0] 是序号列非代码列（K016 族「列名现读 ⛔ 假设」——D117 三发现读钉）——
    代码列定位「代码」；83x 老段 hist 零数据（D117 四发——832317 空）⛔ 进全量（B084 口径延续）；
    810x 定转债券段 ⛔ 天然避开（startswith("92") 过滤）。"""
    df = ak.stock_bj_a_spot_em()
    code_col = next(c for c in df.columns if "代码" in str(c))
    codes = sorted(df[code_col].astype(str).tolist())
    return [c for c in codes if c.startswith("92")]


def _sina_row_to_raw(code: str, r) -> RawBar:
    """新浪日 K 行 → RawBar（英文列名映射钉——K016 适配器纪律——⛔ 位置索引；
    volume 单位 = 股原生（sina 口径——与库内主口径（baostock 股）一致——B084 东财 hist
    手单位事故修正后统一——B086 UPDATE 先例）；outstanding_share/turnover 列忽略）。"""
    return RawBar(
        symbol_id=code,
        ts=str(r["date"]),
        open=D(str(r["open"])), high=D(str(r["high"])),
        low=D(str(r["low"])), close=D(str(r["close"])),
        volume=int(r["volume"]), amount=D(str(r["amount"])),
        adj_factor=D("1"), halted=False,
        limit_up=False, limit_down=False,
    )


def _sina_all_bars(start: str, end: str) -> dict:
    """全量清单+K 线合一探源（920000-920999 段号动态发现——G051 302 同族教训 ⛔ 硬编码——
    非现役段号 ERR 快速返回（新浪「没有历史行情」）——现役返回日 K——清单与 K 线一次完成）。
    sina 域 = finance.sina.com.cn（⛔ 东财 push2 限流域——B085 全量限流受阻——K013 对策
    备源切换先例第三次：B042 baostock/B034 sina/B086 sina 接管）——source_id='sina'。"""
    out: dict = {}
    scanned = 0
    _t0 = dt.datetime.now(dt.timezone.utc)   # 枚举心跳 elapsed 基准（B097）
    for seq in range(920000, 921000):
        code = str(seq)
        scanned += 1
        try:
            df = ak.stock_zh_a_daily(symbol=f"bj{code}", start_date=start.replace("-", ""),
                                     end_date=end.replace("-", ""), adjust="")
            if df is not None and len(df):
                out[code] = [_sina_row_to_raw(code, r) for _, r in df.iterrows()]
        except Exception:
            continue   # 非现役段号 ERR 快速返回——枚举发现式语义（扫描数落账——⛔ 静默丢真错误——cnt 对账）
        if scanned % 50 == 0:   # per-50 心跳（B097——B086 首跑 1000 段 ~15 分钟盲区实证）
            print(f"[sina-scan] {scanned}/1000 active={len(out)} elapsed="
                  f"{(dt.datetime.now(dt.timezone.utc) - _t0).total_seconds():.0f}s", flush=True)
    print(f"[sina] scanned={scanned} active={len(out)}", flush=True)
    return out


def _row_to_raw(code: str, r) -> RawBar:
    """东财 hist 行 → RawBar（中文列映射钉——⛔ 位置索引——K016 适配器纪律；
    volume 手→股归一 ×100——B246/EM-03：东财 hist 成交量手口径与 run_sina/run_eod
    股口径并存 ⇒ 重跑同键 INSERT OR REPLACE 把股单位行覆写回手单位——量级 100×
    漂移（B086/B088 修数同族——库内主口径 = 股）。"""
    return RawBar(
        symbol_id=code,
        ts=str(r["日期"]),
        open=D(str(r["开盘"])), high=D(str(r["最高"])),
        low=D(str(r["最低"])), close=D(str(r["收盘"])),
        volume=int(r["成交量"]) * 100,  # B246/EM-03：手→股归一（⛔ REPLACE 覆写回手单位 100× 漂移）
        amount=D(str(r["成交额"])),
        adj_factor=D("1"),           # 库内 adj_factor 恒 1 口径（D49/B011）
        halted=False,                # 东财 hist 停牌日无行（gaps 语义——B054 先例）
        limit_up=False, limit_down=False,   # gate 段位在 ingest 侧（D82/D84/D114）
    )


def run(start=None, end=None, out_name="b084-bjb-expand", scope="pilot") -> dict:   # D119：scope=pilot|all（试点端到端验证后全量放大——B067 先例）
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(), "totals": {}, "pilot_syms": PILOT}

    # ① 库内已有（差集防御——北交所 920xxx 库内零行预期——B085 全量后差集 = 增量只）
    have = {str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'").fetchall()}
    src = _pilot_syms() if scope == "pilot" else _all_syms()
    rep["scope"] = scope
    rep["src_n"] = len(src)
    syms = [c for c in src if c not in have]
    rep["already_in_lib"] = sorted(set(PILOT) & have)
    rep["expand_n"] = len(syms)
    rep["expand_syms"] = syms
    print(f"[1] 试点 {len(PILOT)} 只 → 差集待拉 {len(syms)} 只"
          f"（库内已有 {len(set(PILOT) & have)}）", flush=True)
    if not syms:
        rep["totals"]["verdict"] = "NO-EXPAND（试点全在库——零扩容）"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        store.close()
        return rep

    # ② 窗口（K011——end 钉动态 yesterday ⛔ 今日盘中；start = 2y 起点与库内口径一致）
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or CN_START
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    print(f"[2] window: [{w0},{w1}]", flush=True)

    # ③ 逐只东财 hist 拉取 → RawBar → gate → upsert（B067 惯例 + 东财 hist 适配）
    adates = store.read_action_dates("LIVE", syms, w0, w1)   # D125 除权感知接线（库内 actions 驱动——bjb_actions 补录后含送转除权日）
    rep["action_dates_n"] = len(adates)
    print(f"[3] 除权感知 actions_dates={len(adates)}", flush=True)
    agg = {"fetched": 0, "gate_rejected": 0, "gate_suspect": 0, "upserted": 0,
           "errors": 0, "per_sym_fetched": {}}
    ing = dt.datetime.now(dt.timezone.utc)
    for code in syms:
        try:
            h = ak.stock_zh_a_hist(symbol=code, period="daily",
                                    start_date=w0.replace("-", ""),
                                    end_date=w1.replace("-", ""),
                                    adjust="")           # 不复权（库内 adj_factor 恒 1 口径）
            raws = [_row_to_raw(code, r) for _, r in h.iterrows()] if len(h) else []
            agg["per_sym_fetched"][code] = len(raws)
            agg["fetched"] += len(raws)
            if not raws:
                rep.setdefault("empty_syms", []).append(code)   # ⛔ 静默零行——如实落账
                continue
            rg = gate_bars(raws, actions_dates=adates)
            agg["gate_rejected"] += len(rg.rejected)
            agg["gate_suspect"] += len(rg.suspect)
            if rg.suspect:
                rep.setdefault("suspect_detail", []).extend(
                    [f"{s}@{c}" for s, c in rg.suspect][:5])
            agg["upserted"] += store.upsert_bars([
                dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                     open=x.open, high=x.high, low=x.low, close=x.close,
                     volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                     halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                     source_id="akshare", as_of=None, ingested_at=ing,
                     freshness="DELAYED") for x in rg.accepted])
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{code}: {str(e)[:150]}")
        time.sleep(1.5)   # K013 对策：东财 push2 限流——逐只间隔（B085 全量限流受阻实证——359 只连续调用触发——⛔ 限流期立即重试会延长）
    rate = agg["gate_suspect"] / max(agg["fetched"], 1)
    agg["suspect_rate"] = round(rate, 6)
    if rate > 0.01:
        agg["suspect_rate_alarm"] = True   # K016 对策：真水首跑 suspect 率 >1% 事故级处置
    rep["totals"] = agg
    print(f"[3] fetched={agg['fetched']} rejected={agg['gate_rejected']} "
          f"suspect={agg['gate_suspect']}（rate={agg['suspect_rate']}） "
          f"upserted={agg['upserted']} err={agg['errors']}", flush=True)

    # ④ 收口读数
    inlib = store.con.execute(
        "SELECT COUNT(DISTINCT symbol_id) FROM bars WHERE board='LIVE'").fetchone()[0]
    rep["live_distinct_after"] = inlib
    rep["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    per_sym = store.con.execute(
        "SELECT symbol_id, COUNT(*) FROM bars WHERE board='LIVE' AND symbol_id IN (%s)"
        " GROUP BY symbol_id ORDER BY symbol_id" % ",".join("'%s'" % c for c in syms)
    ).fetchall() if syms else []
    rep["new_syms_bars"] = {str(r[0]): r[1] for r in per_sym}
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] LIVE distinct={inlib} bars_total={rep['store_bars_total']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


def run_sina(start=None, end=None, out_name="b086-bjb-sina") -> dict:
    """B086 全量扩容·sina 模式（D121——东财 push2 限流对策——备源切换 K013 对策先例第三次
    （B042 baostock/B034 sina/B086 sina 接管）——volume 股单位原生（B086 UPDATE 先例统一）——
    self-contained（⛔ 与 run() 并行共存——B067 形态——CLI ⛔ 复杂化——python -c 调用）。"""
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(), "totals": {}, "source": "sina"}
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or CN_START
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    print(f"[1] window: [{w0},{w1}]", flush=True)

    all_bars = _sina_all_bars(w0, w1)
    have_sina = {str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' AND source_id='sina'").fetchall()}
    syms = [c for c in sorted(all_bars.keys()) if c not in have_sina]   # 续跑差集（B086 部分入库 177——剩余 ~180 续拉——⛔ 已入库重拉浪费）
    rep["active_n"] = len(syms)
    rep["active_syms"] = syms
    print(f"[2] sina 现役发现: {len(syms)} 只", flush=True)

    adates = store.read_action_dates("LIVE", syms, w0, w1)   # D125 除权感知接线（bjb_actions 补录后含送转除权日——B088 14/16 假阳面消除）
    rep["action_dates_n"] = len(adates)
    print(f"[3] 除权感知 actions_dates={len(adates)}", flush=True)
    agg = {"fetched": 0, "gate_rejected": 0, "gate_suspect": 0, "upserted": 0,
           "errors": 0, "per_sym_fetched": {}}
    ing = dt.datetime.now(dt.timezone.utc)
    for idx, code in enumerate(syms, 1):
        try:
            raws = all_bars[code]
            agg["per_sym_fetched"][code] = len(raws)
            agg["fetched"] += len(raws)
            if not raws:
                rep.setdefault("empty_syms", []).append(code)
                continue
            rg = gate_bars(raws, actions_dates=adates)
            agg["gate_rejected"] += len(rg.rejected)
            agg["gate_suspect"] += len(rg.suspect)
            if rg.suspect:
                rep.setdefault("suspect_detail", []).extend(
                    [f"{s}@{c}" for s, c in rg.suspect][:5])
            agg["upserted"] += store.upsert_bars([
                dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                     open=x.open, high=x.high, low=x.low, close=x.close,
                     volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                     halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                     source_id="sina", as_of=None, ingested_at=ing,
                     freshness="DELAYED") for x in rg.accepted])
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{code}: {str(e)[:150]}")
        if idx % 50 == 0 or idx == len(syms):   # per-50 心跳（B097 族内一致——gate+upsert 阶段可见）
            print(f"[gate] {idx}/{len(syms)} upserted={agg['upserted']} "
                  f"errors={agg['errors']} elapsed="
                  f"{(dt.datetime.now(dt.timezone.utc) - t0).total_seconds():.0f}s", flush=True)
        time.sleep(0.3)   # sina 轻间隔（新浪较宽松——B054 先例——⛔ 零间隔 brute）
    rate = agg["gate_suspect"] / max(agg["fetched"], 1)
    agg["suspect_rate"] = round(rate, 6)
    if rate > 0.01:
        agg["suspect_rate_alarm"] = True   # K016 对策：真水首跑 suspect 率 >1% 事故级处置
    rep["totals"] = agg
    print(f"[3] fetched={agg['fetched']} rejected={agg['gate_rejected']} "
          f"suspect={agg['gate_suspect']}（rate={agg['suspect_rate']}） "
          f"upserted={agg['upserted']} err={agg['errors']}", flush=True)

    inlib = store.con.execute(
        "SELECT COUNT(DISTINCT symbol_id) FROM bars WHERE board='LIVE'").fetchone()[0]
    rep["live_distinct_after"] = inlib
    rep["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    per_sym = store.con.execute(
        "SELECT symbol_id, COUNT(*) FROM bars WHERE board='LIVE' AND symbol_id IN (%s)"
        " GROUP BY symbol_id ORDER BY symbol_id" % ",".join("'%s'" % c for c in syms)
    ).fetchall() if syms else []
    rep["new_syms_bars"] = {str(r[0]): r[1] for r in per_sym}
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] LIVE distinct={inlib} bars_total={rep['store_bars_total']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


def run_eod(start=None, end=None, out_name="bjb-eod") -> dict:
    """B117 BJ EOD 增量刷新（sina 安全域——run_sina 全量扩容模式的增量变体——B042 EOD 语义）：
    宇宙 = 库内 BJ 实物现读（⛔ 1000 段重扫——新上市发现 = run_sina 扫描扩容模式职责——两模式分工）；
    窗口缺省 = BJ settled_max+1 → yesterday（B036 增量语义同族；K011 ⛔ 今日盘中）；
    逐只窗口拉取 → gate（D125 除权感知）→ upsert 幂等（source_id='sina'——run_sina 同源）；
    per-50 心跳（B097）；self-contained（B067 形态——python -c 调用）。"""
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(), "totals": {}, "source": "sina", "mode": "eod"}
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()

    syms = sorted(str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' AND symbol_id LIKE '92%'").fetchall())
    rep["universe_n"] = len(syms)
    print(f"[1] BJ 库内实物: {len(syms)} 只", flush=True)
    if start is None:   # BJ 段位 settled_max+1（⛔ 记忆值——现读）
        smax = store.con.execute(
            "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id LIKE '92%'").fetchone()[0]
        start = (dt.date.fromisoformat(str(smax)[:10]) + dt.timedelta(days=1)).isoformat()
    w0 = start
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    print(f"[2] window: [{w0},{w1}]", flush=True)

    adates = store.read_action_dates("LIVE", syms, w0, w1)   # D125 除权感知（run_sina 同族）
    rep["action_dates_n"] = len(adates)
    print(f"[3] 除权感知 actions_dates={len(adates)}", flush=True)
    agg = {"fetched": 0, "gate_rejected": 0, "gate_suspect": 0, "upserted": 0,
           "errors": 0, "per_sym_fetched": {}}
    ing = dt.datetime.now(dt.timezone.utc)
    for idx, code in enumerate(syms, 1):
        try:
            df = ak.stock_zh_a_daily(symbol=f"bj{code}", start_date=w0.replace("-", ""),
                                     end_date=w1.replace("-", ""), adjust="")
            raws = [_sina_row_to_raw(code, r) for _, r in df.iterrows()] if (df is not None and len(df)) else []
            agg["per_sym_fetched"][code] = len(raws)
            agg["fetched"] += len(raws)
            if not raws:
                rep.setdefault("empty_syms", []).append(code)   # ⛔ 静默零行——如实落账（B084 惯例）
                continue
            rg = gate_bars(raws, actions_dates=adates)
            agg["gate_rejected"] += len(rg.rejected)
            agg["gate_suspect"] += len(rg.suspect)
            if rg.suspect:
                rep.setdefault("suspect_detail", []).extend(
                    [f"{s}@{c}" for s, c in rg.suspect][:5])
            agg["upserted"] += store.upsert_bars([
                dict(board="LIVE", season_id=None, symbol_id=x.symbol_id, ts=x.ts,
                     open=x.open, high=x.high, low=x.low, close=x.close,
                     volume=x.volume, amount=x.amount, adj_factor=x.adj_factor,
                     halted=x.halted, limit_up=x.limit_up, limit_down=x.limit_down,
                     source_id="sina", as_of=None, ingested_at=ing,
                     freshness="DELAYED") for x in rg.accepted])
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{code}: {str(e)[:150]}")
        if idx % 50 == 0 or idx == len(syms):   # per-50 心跳（B097 族内一致）
            print(f"[eod] {idx}/{len(syms)} upserted={agg['upserted']} "
                  f"errors={agg['errors']} elapsed="
                  f"{(dt.datetime.now(dt.timezone.utc) - t0).total_seconds():.0f}s", flush=True)
        time.sleep(0.3)   # sina 轻间隔（run_sina 同族——⛔ 零间隔 brute）
    rate = agg["gate_suspect"] / max(agg["fetched"], 1)
    agg["suspect_rate"] = round(rate, 6)
    if rate > 0.01:
        agg["suspect_rate_alarm"] = True   # K016 对策（run/run_sina 族内一致）
    rep["totals"] = agg
    print(f"[3] fetched={agg['fetched']} rejected={agg['gate_rejected']} "
          f"suspect={agg['gate_suspect']}（rate={agg['suspect_rate']}） "
          f"upserted={agg['upserted']} err={agg['errors']}", flush=True)

    bj_max = store.con.execute(
        "SELECT max(ts) FROM bars WHERE board='LIVE' AND symbol_id LIKE '92%'").fetchone()[0]
    rep["bj_max_ts_after"] = str(bj_max)
    rep["store_bars_total"] = store.con.execute("SELECT count(*) FROM bars").fetchone()[0]
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] bj_max={rep['bj_max_ts_after']} bars_total={rep['store_bars_total']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b084-bjb-expand"
    _sc = sys.argv[4] if len(sys.argv) > 4 else "pilot"
    run(start=_s, end=_e, out_name=_o, scope=_sc)