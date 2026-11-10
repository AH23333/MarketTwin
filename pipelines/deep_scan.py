# pipelines/deep_scan.py —— B047 全库数据面深检：gate 之外的统计面（D74）
# 深检内容（⛔ 判定数据错误——只报分布事实与除权对照，结论语义 = 统计报告非闸门）：
#   ① price 日间跳变：|close_t/close_{t-1}-1| > 21%（保守涨跌停外阈值）——跳变日对照 actions 表
#      （同 symbol 有公司行动记录 = 除权除息未复权预期；不在 = 未对照跳变（数据异常候选 ⛔ 定罪））
#   ② 成交量分布：volume=0 行 / 分位数
#   ③ 退化行：open==close==high==low（一字板 vs 数据异常——只计数）
#   ④ US_EQ 同款扫描（sina 源——美股无涨跌停，跳变阈值同款只统计 ⛔ 判定）
# ⛔ 进 pytest（管道形态）；审计 probes/b047-deep-scan/audit.json（摘要口径——⛔ 真数据进版本库）。
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from store import Store  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "probes" / "b047-deep-scan"
JUMP_THRESHOLD = 0.21


def scan_symbol(rows, actions_dates, is_us):
    """rows = 按 ts 排序的库内行 dict；返回该 symbol 的统计增量。"""
    st = {"rows": len(rows), "jumps": 0, "jump_on_action": 0, "jump_off_action": 0,
          "jump_samples": [], "zero_vol": 0, "flat": 0}
    for prev, cur in zip(rows, rows[1:]):
        pc, cc = prev["close"], cur["close"]
        if pc and cc and float(pc) > 0:
            chg = float(cc) / float(pc) - 1.0
            if abs(chg) > JUMP_THRESHOLD:
                st["jumps"] += 1
                key = (str(cur["symbol_id"]), str(cur["ts"]))
                if key in actions_dates and not is_us:
                    st["jump_on_action"] += 1
                elif not is_us:
                    st["jump_off_action"] += 1
                    if len(st["jump_samples"]) < 8:
                        st["jump_samples"].append(
                            {"symbol": str(cur["symbol_id"]), "ts": str(cur["ts"]),
                             "chg": round(chg, 4), "prev_close": str(pc), "close": str(cc)})
        if int(cur["volume"]) == 0:
            st["zero_vol"] += 1
        if cur["open"] == cur["high"] == cur["low"] == cur["close"]:
            st["flat"] += 1
    return st


def merge(acc, st):
    for k in ("rows", "jumps", "jump_on_action", "jump_off_action", "zero_vol", "flat"):
        acc[k] += st[k]
    acc["jump_samples"].extend(st["jump_samples"])


def main():
    s = Store(DATA / "market.duckdb")
    cn_syms = sorted(str(r[0]) for r in s.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%'").fetchall())
    us_syms = sorted(str(r[0]) for r in s.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' AND symbol_id LIKE 'US.%'").fetchall())

    actions_dates = {(str(r[0]), str(r[1])) for r in s.con.execute(
        "SELECT symbol_id, ts FROM corporate_actions").fetchall()}
    acc_cn = {"rows": 0, "jumps": 0, "jump_on_action": 0, "jump_off_action": 0,
              "jump_samples": [], "zero_vol": 0, "flat": 0}
    acc_us = dict(acc_cn)
    acc_us["jump_samples"] = []   # ⛔ 浅拷贝陷阱：dict() 后 jump_samples 仍共享同一 list——
                                  #    首跑 US 段样本混入 CN 样本且 8 上限已满致丢失，重置独立
    for sid in cn_syms:
        rows = s.read_bars("LIVE", sid, "2024-01-01", "2026-12-31")
        merge(acc_cn, scan_symbol(rows, actions_dates, is_us=False))
    for sid in us_syms:
        rows = s.read_bars("LIVE", sid, "2024-01-01", "2026-12-31")
        merge(acc_us, scan_symbol(rows, actions_dates, is_us=True))
    s.close()

    audit = {
        "threshold": JUMP_THRESHOLD,
        "cn_a": {"symbols": len(cn_syms), **acc_cn,
                 "jump_rate": round(acc_cn["jumps"] / max(acc_cn["rows"] - len(cn_syms), 1), 6)},
        "us_eq": {"symbols": len(us_syms), **acc_us,
                  "jump_rate": round(acc_us["jumps"] / max(acc_us["rows"] - len(us_syms), 1), 6)},
        "notes": [
            "跳变日 ∈ actions 表 = 除权除息未复权预期（adj_factor 恒 1 口径——D49/B011）",
            "jump_off_action = 未对照跳变（数据异常候选——⛔ 定罪，只报事实）",
            "US_EQ 无涨跌停——跳变阈值同款只统计（美股财报日极端日真实可能）",
            "flat 行 = 一字板或数据异常——只计数不判定",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=1)[:1200])


if __name__ == "__main__":
    main()