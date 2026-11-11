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
#   日期→ts / 开盘→open / 收盘→close / 最高→high / 最低→low / 成交量→volume（手——东财 hist 口径）
#   成交额→amount（元）；adjust=""（不复权——库内 adj_factor 恒 1 口径 D49/B011）；halted 全 False
#   （东财 hist 停牌日无行——gaps 语义——B054 先例）；limit_up/limit_down=False（gate 段位在 ingest 侧）。
import datetime as dt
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


def _row_to_raw(code: str, r) -> RawBar:
    """东财 hist 行 → RawBar（中文列映射钉——⛔ 位置索引——K016 适配器纪律）。"""
    return RawBar(
        symbol_id=code,
        ts=str(r["日期"]),
        open=D(str(r["开盘"])), high=D(str(r["最高"])),
        low=D(str(r["最低"])), close=D(str(r["收盘"])),
        volume=int(r["成交量"]), amount=D(str(r["成交额"])),
        adj_factor=D("1"),           # 库内 adj_factor 恒 1 口径（D49/B011）
        halted=False,                # 东财 hist 停牌日无行（gaps 语义——B054 先例）
        limit_up=False, limit_down=False,   # gate 段位在 ingest 侧（D82/D84/D114）
    )


def run(start=None, end=None, out_name="b084-bjb-expand") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(), "totals": {}, "pilot_syms": PILOT}

    # ① 库内已有（差集防御——北交所 920xxx 库内预期零行——如实落账）
    have = {str(r[0]) for r in store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'").fetchall()}
    syms = [c for c in PILOT if c not in have]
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
            rg = gate_bars(raws)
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


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b084-bjb-expand"
    run(start=_s, end=_e, out_name=_o)