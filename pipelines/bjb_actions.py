# pipelines/bjb_actions.py —— B089 北交所送转/分红 actions 补录（D125/E072）
# 背景：B088 suspect 16 行审计定性 14/16 = 送转除权日（outstanding_share ≈×1.4 跳增——
#   10送4 主流），corporate_actions 北交所覆盖为零 ⇒ gate 除权假阳面（D124 注记——本刀兑现）。
# 源 = ak.stock_dividend_cninfo（cninfo 巨潮域 ⛔ 东财 push2 限流域——K013 对策天然避开；
#   B089 侦察⑤实锤覆盖北交所：920009 除权日 2026-05-13「10转增4股派5元」与 B088 suspect
#   行精确对上——920375 六期全含 2025-06-11 纯转增行）。
# 映射（K016 适配器纪律——列名取数 ⛔ 位置索引——侦察⑤列名现读钉）：
#   除权日 → ts（adapters.py akshare cninfo 同款口径）；
#   派息比例（每 10 股税前现金·元）→ DIVIDEND per_share_cash = 比例/10（税前——与库内
#   既有 akshare 行同口径）；
#   送股比例+转增比例（每 10 股）→ SPLIT split_ratio = 1 + 合计/10（扩张倍数——D79/B052
#   口径：库内既有 SPLIT 行 1.49/1.20/1.10 均扩张倍数——DECIMAL(18,6)）。
# 纯函数 _cninfo_row_to_actions 为证人面（tests/data/test_d125_bjb_actions.py）。
# ⛔ 进 pytest（真网络只在 pipelines/——B084 先例）；⛔ 今日盘中（K011——end 钉动态 yesterday）；
#   审计 probes/b089-bjb-actions/report.json（摘要口径——B041 先例）。
# 东财域今日（2026-11-12）限流第四次实证（B088）⇒ 本管道 cninfo 域 ⛔ 触碰东财端点。
import datetime as dt
import json
import re
import sys
import time
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from store import Store  # noqa: E402

DATA = ROOT / "data"
CN_START = "2024-11-04"     # 2y 窗口起点（与库内 CN_A 口径一致——B042 先例）
_BJB_PAT = re.compile(r"^(8|4|92)")   # 北交所段位（与 gate._LIMIT_BY_BOARD 同口径——D114）


def _bjb_syms_in_lib(store: Store) -> list:
    """库内北交所标的现读（bars DISTINCT + bjb 段位正则）。
    ⛔ spot_em 重新枚举（push2 限流域——K013）；库内 357 只即补录面（B086 全量口径）。"""
    rows = store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'").fetchall()
    return sorted(str(r[0]) for r in rows if _BJB_PAT.match(str(r[0])))


def _num(v):
    """cninfo 比例列 → Decimal（NaN/None/空 → None——纯函数证人面）。"""
    try:
        if v is None:
            return None
        f = float(v)
        if f != f:            # NaN
            return None
        return D(str(f))
    except (TypeError, ValueError):
        return None


def _ex_date(v):
    """除权日列 → 'YYYY-MM-DD' | None（NaT/None/空 → None——⛔ 半解析混入库）。"""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s in ("NaT", "None", "nan", "NaN"):
        return None
    return s.split(" ")[0]


def _cninfo_row_to_actions(code: str, row: dict) -> list:
    """cninfo 分红实施方案行 → DIVIDEND/SPLIT action dict 列表（纯函数——证人面）。
    row 键（侦察⑤现读钉）：实施方案公告日期/分红类型/送股比例/转增比例/派息比例/
    股权登记日/除权日/派息日/股份到账日/实施方案分红说明/报告时间。
    同日现金+送转 ⇒ 两行（PK (board,symbol_id,ts,type) 容纳）；比例缺列 ⇒ 该分量跳过。"""
    ex = _ex_date(row.get("除权日"))
    out: list = []
    if not ex:
        return out
    cash = _num(row.get("派息比例"))               # 每 10 股税前现金（元）
    bonus = _num(row.get("送股比例")) or D("0")     # 每 10 股送股
    transfer = _num(row.get("转增比例")) or D("0")  # 每 10 股转增
    if cash is not None and cash > 0:
        out.append(dict(board="LIVE", symbol_id=code, ts=ex, type="DIVIDEND",
                        per_share_cash=(cash / D("10")).quantize(D("0.000001")),
                        split_ratio=None, source_id="akshare"))
    shares = bonus + transfer
    if shares > 0:
        out.append(dict(board="LIVE", symbol_id=code, ts=ex, type="SPLIT",
                        per_share_cash=None,
                        split_ratio=(D("1") + shares / D("10")).quantize(D("0.000001")),
                        source_id="akshare"))
    return out


def run(start=None, end=None, out_name="b089-bjb-actions") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(),
                 "source": "cninfo(ak.stock_dividend_cninfo)"}

    syms = _bjb_syms_in_lib(store)
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or CN_START
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    rep["syms_n"] = len(syms)
    print(f"[1] 库内北交所标的 {len(syms)} 只；window: [{w0},{w1}]", flush=True)

    import akshare as ak   # 惰性导入（⛔ 模块级——tests importlib 加载面安全——deep_scan 先例）
    agg = {"fetched_syms": 0, "fetched_rows": 0, "in_window": 0, "dividend": 0,
           "split": 0, "upserted": 0, "empty_syms": 0, "skipped_no_exdate": 0,
           "errors": 0}
    split_detail: list = []
    ing = dt.datetime.now(dt.timezone.utc)
    for idx, code in enumerate(syms, 1):
        try:
            df = ak.stock_dividend_cninfo(symbol=code)
            if df is None or not len(df):
                agg["empty_syms"] += 1     # ⛔ 静默零行——如实落账（北交所新股/从未分红真实存在）
            else:
                agg["fetched_syms"] += 1
                agg["fetched_rows"] += len(df)
                batch = []
                for _, r in df.iterrows():
                    d = r.to_dict()
                    acts = _cninfo_row_to_actions(code, d)
                    if not acts:
                        agg["skipped_no_exdate"] += 1
                        continue
                    for a in acts:
                        if not (w0 <= a["ts"] <= w1):
                            continue       # 窗口外历史实施方案（全历史返回——2y 窗口过滤）
                        agg["in_window"] += 1
                        if a["type"] == "DIVIDEND":
                            agg["dividend"] += 1
                        else:
                            agg["split"] += 1
                            split_detail.append(
                                f"{code}@{a['ts']} ratio={a['split_ratio']}")
                        batch.append(dict(a, ingested_at=ing))
                agg["upserted"] += store.upsert_actions(batch)
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{code}: {str(e)[:150]}")
        if idx % 50 == 0 or idx == len(syms):   # per-50 心跳（B097——B089/B090 长跑进度盲区——B042 backfill 先例）
            print(f"[fetch] {idx}/{len(syms)} upserted={agg['upserted']} "
                  f"errors={agg['errors']} elapsed="
                  f"{(dt.datetime.now(dt.timezone.utc) - t0).total_seconds():.0f}s", flush=True)
        time.sleep(1.2)   # cninfo 限速（B088 sina 探测 1.2s 同款——⛔ 零间隔 brute）
    rep["totals"] = agg
    rep["split_detail"] = split_detail

    # ④ 收口读数（现读——⛔ 凭计数器）
    rep["actions_total_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchone()[0]
    rep["bjb_actions_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id ~ '^(8|4|92)'").fetchone()[0]
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] upserted={agg['upserted']}（DIVIDEND {agg['dividend']} / SPLIT "
          f"{agg['split']}）errors={agg['errors']} actions_total={rep['actions_total_after']} "
          f"elapsed={rep['elapsed_s']}s", flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b089-bjb-actions"
    run(start=_s, end=_e, out_name=_o)
