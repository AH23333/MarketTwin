# pipelines/cn_actions.py —— B090 CN_A 送转/分红 actions 覆盖审计 + 补录（D126/E073）
# 背景：B051「送股/转增 ⛔ 补录」遗留清账（B089 判词候选 B）——CN_A 域（bars 主源
#   baostock，554 只）actions 覆盖审计：既有 472 行/315 只（239 只零覆盖）；
#   CN_A SPLIT 仅 4 行 ⇒ gate 除权假阳面（D79 修复时 baostock 域覆盖为零）。
# 源 = ak.stock_dividend_cninfo（cninfo 巨潮域 ⛔ 东财 push2 限流域——K013；
#   B089 同源同映射——映射复用 bjb_actions._cninfo_row_to_actions（K016 单一映射
#   出处 ⛔ 第二份——from bjb_actions import）；既有 akshare DIVIDEND 451 行来自
#   东财 fhps_em（B011）⇒ cninfo 构成独立源审计面（B054 纪律）。
# 去重规则：库内已有 (symbol_id, ts, type)（任意 source）⇒ 跳过该腿（值以先入库者
#   为准）——只补缺失腿（B051 现金腿保真 + SPLIT 腿补齐）；B090 侦察实证：
#   000001 cninfo 四行与既有 fhps_em 行逐值精确对上（ts=除权日口径一致）。
# ⛔ 600165 补录（D108 重整转增特殊除权公式 ⛔ D79 普通映射——B066/B079 先例；
#   B090 侦察实证：cninfo「10转增13.593股」普通映射面 2.3593 ⛔）——audit-only
#   （excluded_detail 落 report，⛔ upsert）。
# 纯函数 _filter_new_actions 为去重证人面（tests/data/test_d126_cn_actions.py）。
# ⛔ 进 pytest（真网络只在 pipelines/——B084 先例）；⛔ 今日盘中（K011——end 钉动态
#   yesterday）；审计 probes/b090-cn-actions/report.json（摘要口径——B041 先例）。
# 东财域限流第四次实证（B088）⇒ 本管道 cninfo 域 ⛔ 触碰东财端点。
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from store import Store  # noqa: E402
from bjb_actions import _cninfo_row_to_actions  # noqa: E402  K016 单一映射出处（B089 证人面）

DATA = ROOT / "data"
CN_START = "2024-11-04"     # 2y 窗口起点（与库内 CN_A 口径一致——B042 先例）
_BJB_PAT = re.compile(r"^(8|4|92)")   # 北交所段位（与 gate._LIMIT_BY_BOARD 同口径——D114）
_EXCLUDE = {"600165"}       # ⛔ 补录（D108 重整转增特殊除权公式——audit-only）


def _cn_syms_in_lib(store: Store) -> list:
    """库内 CN_A 标的现读（LIVE DISTINCT，剔 US.* 与北交所段位）。
    ⛔ spot_em/指数表重枚举（push2 限流域——K013）；库内面即审计面（B086 口径）。"""
    rows = store.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'").fetchall()
    out = []
    for r in rows:
        s = str(r[0])
        if s.startswith("US.") or _BJB_PAT.match(s):
            continue
        out.append(s)
    return sorted(out)


def _existing_action_keys(store: Store, symbols) -> set:
    """库内既有 (symbol_id, ts, type) 键集（任意 source——去重面）。
    ts ISO 字符串口径；分块 IN 查询（DuckDB 参数上限防御）。"""
    keys: set = set()
    syms = sorted(set(str(s) for s in symbols))
    CH = 200
    for i in range(0, len(syms), CH):
        chunk = syms[i:i + CH]
        qs = ", ".join(["?"] * len(chunk))
        rows = store.con.execute(
            "SELECT symbol_id, ts::VARCHAR, type FROM corporate_actions "
            f"WHERE symbol_id IN ({qs})", chunk).fetchall()
        keys.update((str(r[0]), str(r[1]), str(r[2])) for r in rows)
    return keys


def _filter_new_actions(acts: list, existing: set) -> tuple:
    """去重纯函数（证人面）：existing = {(symbol_id, ts, type)}。
    已有腿（任意 source——值以先入库者为准）跳过；缺失腿保留（B051 现金腿
    保真 + SPLIT 腿补齐——同日现金+送转 PK (board,symbol_id,ts,type) 分离容纳）。
    返回 (new_acts, n_skipped)。"""
    new_acts, n_skipped = [], 0
    for a in acts:
        if (a["symbol_id"], a["ts"], a["type"]) in existing:
            n_skipped += 1
            continue
        new_acts.append(a)
    return new_acts, n_skipped


def run(start=None, end=None, out_name="b090-cn-actions") -> dict:
    out_dir = ROOT / "probes" / out_name
    store = Store(DATA / "market.duckdb")
    t0 = dt.datetime.now(dt.timezone.utc)
    rep: dict = {"started_iso": t0.isoformat(),
                 "source": "cninfo(ak.stock_dividend_cninfo)",
                 "dedupe_key": "(symbol_id, ts, type) any-source"}

    syms_all = _cn_syms_in_lib(store)
    excluded = sorted(s for s in syms_all if s in _EXCLUDE)
    syms = [s for s in syms_all if s not in _EXCLUDE]
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    w0 = start or CN_START
    w1 = end or yesterday
    rep["window"] = [w0, w1]
    rep["syms_n"] = len(syms_all)
    rep["backfill_syms_n"] = len(syms)
    rep["excluded"] = {s: "D108 重整转增特殊除权公式 ⛔ D79 普通映射（audit-only）"
                       for s in excluded}
    existing = _existing_action_keys(store, syms_all)
    rep["existing_keys_n"] = len(existing)
    print(f"[1] CN_A 标的 {len(syms_all)} 只（补录面 {len(syms)}——排除 {excluded}）；"
          f"window: [{w0},{w1}]；既有键 {len(existing)}", flush=True)

    import akshare as ak   # 惰性导入（⛔ 模块级——tests importlib 加载面安全——deep_scan 先例）
    agg = {"fetched_syms": 0, "fetched_rows": 0, "in_window": 0, "dedupe_skipped": 0,
           "dividend_new": 0, "split_new": 0, "upserted": 0, "empty_syms": 0,
           "skipped_no_exdate": 0, "errors": 0}
    split_detail: list = []
    ing = dt.datetime.now(dt.timezone.utc)
    for idx, code in enumerate(syms, 1):
        try:
            df = ak.stock_dividend_cninfo(symbol=code)
            if df is None or not len(df):
                agg["empty_syms"] += 1     # ⛔ 静默零行——如实落账（从未分红标的真实存在）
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
                    windowed = [a for a in acts if w0 <= a["ts"] <= w1]
                    agg["in_window"] += len(windowed)
                    if not windowed:
                        continue       # 窗口外历史实施方案（全历史返回——2y 窗口过滤）
                    new_acts, n_sk = _filter_new_actions(windowed, existing)
                    agg["dedupe_skipped"] += n_sk
                    for a in new_acts:
                        existing.add((a["symbol_id"], a["ts"], a["type"]))  # 同批自去重
                        if a["type"] == "DIVIDEND":
                            agg["dividend_new"] += 1
                        else:
                            agg["split_new"] += 1
                            split_detail.append(
                                f"{code}@{a['ts']} ratio={a['split_ratio']}")
                        batch.append(dict(a, ingested_at=ing))
                if batch:
                    agg["upserted"] += store.upsert_actions(batch)
        except Exception as e:
            agg["errors"] += 1
            rep.setdefault("errors_detail", []).append(f"{code}: {str(e)[:150]}")
        if idx % 50 == 0 or idx == len(syms):   # per-50 心跳（B097——B090 发现项③ 兑现：长跑进度盲区——B042 backfill 先例）
            print(f"[fetch] {idx}/{len(syms)} upserted={agg['upserted']} "
                  f"errors={agg['errors']} elapsed="
                  f"{(dt.datetime.now(dt.timezone.utc) - t0).total_seconds():.0f}s", flush=True)
        time.sleep(1.2)   # cninfo 限速（B089 同款——⛔ 零间隔 brute）
    rep["totals"] = agg
    rep["split_detail"] = split_detail

    # ⑥ 排除面 audit-only（600165——D108）：只报告 ⛔ upsert（重整转增特殊除权公式）
    excluded_detail: list = []
    for code in excluded:
        try:
            df = ak.stock_dividend_cninfo(symbol=code)
            if df is None or not len(df):
                continue
            for _, r in df.iterrows():
                for a in _cninfo_row_to_actions(code, r.to_dict()):
                    if w0 <= a["ts"] <= w1:
                        excluded_detail.append(
                            f"{code}@{a['ts']} {a['type']} ratio={a.get('split_ratio')} "
                            f"cash={a.get('per_share_cash')} ⛔ upsert（D108）")
        except Exception as e:
            excluded_detail.append(f"{code}: EXC {str(e)[:100]}")
        time.sleep(1.2)
    rep["excluded_detail"] = excluded_detail

    # ⑦ 收口读数（现读——⛔ 凭计数器）
    rep["actions_total_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions").fetchone()[0]
    rep["cn_actions_after"] = store.con.execute(
        "SELECT count(*) FROM corporate_actions WHERE symbol_id !~ '^(8|4|92)'"
    ).fetchone()[0]
    rep["elapsed_s"] = round((dt.datetime.now(dt.timezone.utc) - t0).total_seconds(), 1)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"[done] upserted={agg['upserted']}（DIVIDEND {agg['dividend_new']} / SPLIT "
          f"{agg['split_new']} 新增——去重跳过 {agg['dedupe_skipped']}）errors={agg['errors']} "
          f"actions_total={rep['actions_total_after']} elapsed={rep['elapsed_s']}s",
          flush=True)
    store.close()
    return rep


if __name__ == "__main__":
    _s = sys.argv[1] if len(sys.argv) > 1 else None
    _e = sys.argv[2] if len(sys.argv) > 2 else None
    _o = sys.argv[3] if len(sys.argv) > 3 else "b090-cn-actions"
    run(start=_s, end=_e, out_name=_o)
