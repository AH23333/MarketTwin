# pipelines/deep_scan.py —— B047 全库数据面深检：gate 之外的统计面（D74）
# 深检内容（⛔ 判定数据错误——只报分布事实与除权对照，结论语义 = 统计报告非闸门）：
#   ① price 日间跳变：|close_t/close_{t-1}-1| > 段位跳变阈值（D129 段位化：北交所 31% /
#      其余 21% 保守涨跌停外阈值——B091 发现全局 0.21 对 bj ±30% 段位语义失真）——跳变日对照
#      actions 表（同 symbol 有公司行动记录 = 除权除息未复权预期；不在 = 未对照跳变（数据异常候选 ⛔ 定罪））
#      **B099/D136**：US 拆股跳变 ∈ actions 表 ⇒ jump_on_action（us_actions.py SPLIT 补录后
#      接线——原 `and not is_us` 使 US on_action 永不计入 = B047 时 US actions 零行的语义盲区）；
#      US 未对照跳变仍 ⛔ 计入 off_action（美股无涨跌停、财报日极端日真实——B047 原口径保持）。
#   ② 成交量分布：volume=0 行 / 分位数
#   ③ 退化行：open==close==high==low（一字板 vs 数据异常——只计数）
#   ④ US_EQ 同款扫描（sina 源——美股无涨跌停，跳变阈值同款只统计 ⛔ 判定）
#   ⑤ physical_limit 全库扫描（B057/D85——gate D82/D84 段位防线的存量全库面）：主板 ±10.5% +
#      创业板/科创板 ±20.5%（deep_scan 独立定义段位表——⛔ import gate 实现同错——双实现互为
#      对照，漂移时两侧读数不一致即暴露）；US_EQ 无涨跌停 ⛔ 检查；超限日对照 actions 表
#      （on_action = 除权预期 / off_action = 未对照超限（数据异常候选 ⛔ 定罪——600165 已 D82
#      翻案为真实特殊交易日的人工解释先例））
#   ⑥ ohlc_bad 全库复验（B057/D85——gate OHLC_INCONSISTENT 的存量面）：low ≤ min(o,c) ≤
#      max(o,c) ≤ high 自洽复验（K016 修复后预期零——读数对照 gate 修复历史）
# ⛔ 进 pytest（管道形态）；审计 probes/b047-deep-scan/audit.json（摘要口径——⛔ 真数据进版本库）。
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from store import Store  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "probes" / "b047-deep-scan"
JUMP_THRESHOLD = 0.21
# D129：jump 阈值段位化（B091 D127 注记兑现——全局 0.21 对北交所 ±30% 段位语义失真修复）：
# 主板/创业板/科创板/US_EQ 保持 0.21 历史口径（D74「保守涨跌停外」——CN_A 旧面读数可比性）；
# 北交所 0.31 = 段位限 30% + 1pt（B091 实证：bj jump_off 912 中 910 ≤±30% 涨跌停内正常交易日
# 混入跳变统计——段位化后出清；超 0.305 恰 2 = B088 退市整理期两案保持计入）；
# US_EQ 无段位 ⛔ 涨跌停——财报日极端日真实，保持 0.21 只统计。
_JUMP_BY_BOARD = (
    (re.compile(r"^(8|4|92)"), 0.31),     # 北交所段位（与 _DLIMITS 同模式面）
)
# D85：段位→阈值映射（与 gate ingest._LIMIT_BY_BOARD 同口径的独立实现——对照双证 ⛔ import 同错；
# 漂移风险注记：gate 段位/阈值变更时本表必须同步现读对账）——D114 北交所 bjb ±30.5% 同步（gate 同刀）：
# D129 深中小板补模式（002 已并主板 + 003 深主板新段——B091 盲区发现——gate 同刀双侧）：
_DLIMITS = (
    (re.compile(r"^(60|000|001|002|003)"), 0.105),
    (re.compile(r"^(300|301|302|688|689)"), 0.205),
    (re.compile(r"^(8|4|92)"), 0.305),
)

# D161：ST 段位审计扩展（D155 ⑦ 续刀兑现——E013/E104）：施行日 2026-07-06 前
# 主板风险警示 ±5% 旧规 ⇒ 深检阈 0.055 = 0.05 + 0.5pt 同构容差（gate ingest._ST_*
# 同口径独立实现——双实现对照 ⛔ import 同错——漂移由 G071 对拍钉死）；施行日
# （含）起主板 ST 统一 ±10%（段位阈照用——无级差——ST/*ST 同幅率 D161 定案）；
# 创/科 ST 同板位无 ST 分支；北交所无风险警示机制。主板判别 = _DLIMITS 首位模式。
_ST_MAIN_LIMIT_OLD = 0.05          # 主板 ST 旧幅率（施行日前——profiles/cn_a 同源）
_ST_MAIN_THRESHOLD = 0.055         # 主板 ST 深检阈（0.05 + 0.5pt 容差同构）
_ST_UNIFY_DATE = "2026-07-06"      # 2026 修订施行日（主板 ST 统一 10%）


def _limit_of(sym):
    return next((t for pat, t in _DLIMITS if pat.match(sym)), None)


def _jump_threshold(sym, is_us):
    """jump 统计阈值：US 无段位 ⇒ 默认 0.21；北交所段位 ⇒ 0.31（D129 段位化）；其余默认 0.21。"""
    if is_us:
        return JUMP_THRESHOLD
    return next((t for pat, t in _JUMP_BY_BOARD if pat.match(sym)), JUMP_THRESHOLD)


def scan_symbol(rows, actions_dates, is_us, st_days=None):
    """rows = 按 ts 排序的库内行 dict；返回该 symbol 的统计增量。
    limit = 该 symbol 段位阈值（None = 段位外/US——physical_limit 面 ⛔ 检查）。
    st_days = {(symbol_id, ts)} 正行 ST 日集（D161——None = 无感知面段位阈现状）。"""
    limit = None if is_us else _limit_of(str(rows[0]["symbol_id"])) if rows else None
    jt = _jump_threshold(str(rows[0]["symbol_id"]), is_us) if rows else JUMP_THRESHOLD
    st = {"rows": len(rows), "jumps": 0, "jump_on_action": 0, "jump_off_action": 0,
          "jump_samples": [], "zero_vol": 0, "flat": 0,
          "physical_limit": 0, "pl_on_action": 0, "pl_off_action": 0, "pl_samples": [],
          "pl_st": 0, "ohlc_bad": 0, "ohlc_samples": []}
    main_pat = _DLIMITS[0][0]        # 主板段位模式（首位即主板——ST 旧规判别面）
    for prev, cur in zip(rows, rows[1:]):
        pc, cc = prev["close"], cur["close"]
        if pc and cc and float(pc) > 0:
            chg = float(cc) / float(pc) - 1.0
            if abs(chg) > jt:
                st["jumps"] += 1
                key = (str(cur["symbol_id"]), str(cur["ts"]))
                if key in actions_dates:   # B099/D136：US 拆股日同样入 on_action（原 and not is_us 盲区）
                    st["jump_on_action"] += 1
                elif not is_us:            # US 未对照跳变 ⛔ off 计入（B047 原口径——财报日极端日真实）
                    st["jump_off_action"] += 1
                    if len(st["jump_samples"]) < 8:
                        st["jump_samples"].append(
                            {"symbol": str(cur["symbol_id"]), "ts": str(cur["ts"]),
                             "chg": round(chg, 4), "prev_close": str(pc), "close": str(cc)})
            if limit is not None:
                # D161：主板 ST 施行日前正行 ⇒ 逐日阈 0.055 替代段位阈（pl_st 单列
                # 计数——审计可见性）；除权豁免序同 gate（on_action 在前——D125）。
                sym_id, ts_ = str(cur["symbol_id"]), str(cur["ts"])
                day_limit = limit
                if (st_days is not None and main_pat.match(sym_id)
                        and ts_ < _ST_UNIFY_DATE and (sym_id, ts_) in st_days):
                    day_limit = _ST_MAIN_THRESHOLD
                if abs(chg) > day_limit:
                    st["physical_limit"] += 1
                    if day_limit == _ST_MAIN_THRESHOLD:
                        st["pl_st"] += 1
                    key = (sym_id, ts_)
                    if key in actions_dates:
                        st["pl_on_action"] += 1
                    else:
                        st["pl_off_action"] += 1
                        if len(st["pl_samples"]) < 8:
                            st["pl_samples"].append(
                                {"symbol": sym_id, "ts": ts_,
                                 "chg": round(chg, 4), "prev_close": str(pc), "close": str(cc)})
        if int(cur["volume"]) == 0:
            st["zero_vol"] += 1
        if cur["open"] == cur["high"] == cur["low"] == cur["close"]:
            st["flat"] += 1
        o, h, l, c = (float(cur["open"]), float(cur["high"]),
                      float(cur["low"]), float(cur["close"]))
        if not (l <= min(o, c) and max(o, c) <= h and l <= h):
            st["ohlc_bad"] += 1
            if len(st["ohlc_samples"]) < 8:
                st["ohlc_samples"].append(
                    {"symbol": str(cur["symbol_id"]), "ts": str(cur["ts"]),
                     "open": str(cur["open"]), "high": str(cur["high"]),
                     "low": str(cur["low"]), "close": str(cur["close"])})
    return st


def merge(acc, st):
    for k in ("rows", "jumps", "jump_on_action", "jump_off_action", "zero_vol", "flat",
              "physical_limit", "pl_on_action", "pl_off_action", "pl_st", "ohlc_bad"):
        acc[k] += st[k]
    for k in ("jump_samples", "pl_samples", "ohlc_samples"):
        acc[k].extend(st[k])


def _acc():
    return {"rows": 0, "jumps": 0, "jump_on_action": 0, "jump_off_action": 0,
            "jump_samples": [], "zero_vol": 0, "flat": 0,
            "physical_limit": 0, "pl_on_action": 0, "pl_off_action": 0, "pl_samples": [],
            "pl_st": 0, "ohlc_bad": 0, "ohlc_samples": []}


def main():
    s = Store(DATA / "market.duckdb")
    cn_syms = sorted(str(r[0]) for r in s.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE'"
        " AND symbol_id NOT LIKE 'US.%' AND symbol_id NOT LIKE '%.%'").fetchall())
    us_syms = sorted(str(r[0]) for r in s.con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' AND symbol_id LIKE 'US.%'").fetchall())

    actions_dates = {(str(r[0]), str(r[1])) for r in s.con.execute(
        "SELECT symbol_id, ts FROM corporate_actions "
        "WHERE type IN ('DIVIDEND', 'SPLIT')").fetchall()}  # B245/EM-08：type 过滤（D160——ST_HAT_ON/OFF 派生行 ⛔ 计除权预期；db.read_action_dates 同口径对拍）
    st_days = {(str(r[0]), str(r[1])) for r in s.con.execute(
        "SELECT symbol_id, ts FROM st_status").fetchall()}   # D161：正行 ST 日集（E104）
    acc_cn = _acc()
    acc_us = _acc()   # B057：独立构造（⛔ dict(acc_cn) 浅拷贝陷阱——三样本列共享引用）
    for sid in cn_syms:
        rows = s.read_bars("LIVE", sid, "2024-01-01", "2026-12-31")
        merge(acc_cn, scan_symbol(rows, actions_dates, is_us=False, st_days=st_days))
    for sid in us_syms:
        rows = s.read_bars("LIVE", sid, "2024-01-01", "2026-12-31")
        merge(acc_us, scan_symbol(rows, actions_dates, is_us=True, st_days=st_days))
    s.close()

    audit = {
        "threshold": JUMP_THRESHOLD,
        "jump_threshold_by_board": [[p.pattern, t] for p, t in _JUMP_BY_BOARD],
        "dlimit": [[p.pattern, t] for p, t in _DLIMITS],
        "cn_a": {"symbols": len(cn_syms), **acc_cn,
                 "jump_rate": round(acc_cn["jumps"] / max(acc_cn["rows"] - len(cn_syms), 1), 6)},
        "us_eq": {"symbols": len(us_syms), **acc_us,
                  "jump_rate": round(acc_us["jumps"] / max(acc_us["rows"] - len(us_syms), 1), 6)},
        "notes": [
            "跳变日 ∈ actions 表 = 除权除息未复权预期（adj_factor 恒 1 口径——D49/B011）",
            "jump_off_action = 未对照跳变（数据异常候选——⛔ 定罪，只报事实）",
            "jump 阈值段位化（D129）：北交所 0.31（段位限 30% + 1pt——B091 实证 910 正常日 "
            "≤±30% 涨跌停内出清）/ 主板·创业板·科创板·US_EQ 保持 0.21 历史口径（读数可比）",
            "US_EQ 无涨跌停——跳变阈值同款只统计（美股财报日极端日真实可能）",
            "US 拆股跳变 ∈ actions 表 ⇒ jump_on_action（B099/D136 us_actions SPLIT 补录接线）；"
            "US 未对照跳变 ⛔ off_action 计入（B047 原口径保持）",
            "flat 行 = 一字板或数据异常——只计数不判定",
            "physical_limit = 段位超限（主板 ±10.5%/创业板科创板 ±20.5%——D85 与 gate D82/D84 "
            "同口径独立实现对照 ⛔ import 同错）；pl_off_action = 未对照超限（候选 ⛔ 定罪——"
            "600165 已 D82 翻案真实特殊交易日人工解释先例）；US ⛔ 检查",
            "ST 段位深检（D161）：主板 ST 施行日 2026-07-06 前正行日阈 0.055（0.05+0.5pt——"
            "D155 旧规 ±5%——pl_st 单列计数）；施行日起新规统一 10%（无级差——ST/*ST 定案）；"
            "创/科 ST 同板位无 ST 分支；北交所无风险警示机制",
            "ohlc_bad = OHLC 自洽存量复验（gate OHLC_INCONSISTENT 存量面——K016 修复后预期零）",
        ],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in audit.items() if k != "notes"},
                     ensure_ascii=False, indent=1, default=str)[:1600])


if __name__ == "__main__":
    main()