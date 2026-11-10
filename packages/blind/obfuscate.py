# BLIND 混淆（G032；D37；docs/03 §3.3；I6）。
# symbol→rand_id：HMAC-SHA256(secret, season_id||symbol) 派生（同季确定性/跨季不同）；
# date→rel_idx：`B-0001` 相对索引（⛔ 原始日期）。
# 映射表 secret_map 服务端持有 ⛔ 序列化进响应/日志/客户端；reveal 逆映射为服务端功能。
# leak_scan = 泄漏检测（变异臂主人）：blind_bars 序列化面出现原始 symbol/ts ⇒ 命中。
import hashlib
import hmac
import json


def rand_id(symbol_id: str, season_id: str, secret: str) -> str:
    if not secret:
        raise ValueError("secret ⛔ 空（I6：映射派生必须有服务端 secret）")
    digest = hmac.new(secret.encode(), f"{season_id}||{symbol_id}".encode(),
                      hashlib.sha256).hexdigest()
    return "B" + digest[:8].upper()


def obfuscate(bars, *, season_id: str, secret: str) -> tuple:
    """bars：LIVE 保留期行（dict，含 symbol_id/ts/…）⇒ (blind_bars, secret_map)。
    blind_bars：symbol_id=rand_id、ts=B-0001 相对索引（⛔ 原始代码/日期）；
    secret_map：{"symbols": {orig→rid}, "dates": {orig_ts→rel}}（服务端持有）。"""
    if not bars:
        raise ValueError("bars ⛔ 空（保留期 ⛔ 空盘）")
    if not season_id or not secret:
        raise ValueError("season_id/secret ⛔ 空（I6/D37）")
    ts_sorted = sorted({str(b["ts"]) for b in bars})
    ts_fwd = {t: f"B-{i + 1:04d}" for i, t in enumerate(ts_sorted)}
    sym_fwd: dict = {}
    out = []
    for b in bars:
        orig_sym = str(b["symbol_id"])
        rid = sym_fwd.get(orig_sym)
        if rid is None:
            rid = rand_id(orig_sym, season_id, secret)
            sym_fwd[orig_sym] = rid
        row = {k: v for k, v in b.items() if k not in ("symbol_id", "ts")}
        row["symbol_id"] = rid
        row["ts"] = ts_fwd[str(b["ts"])]
        out.append(row)
    return out, {"symbols": sym_fwd, "dates": ts_fwd}


def reveal(blind_bars, secret_map) -> list[dict]:
    """服务端还原（逆映射）：rid→orig_symbol、rel→orig_ts。⛔ 输出面出服务端。"""
    sym_rev = {v: k for k, v in secret_map["symbols"].items()}
    ts_rev = {v: k for k, v in secret_map["dates"].items()}
    out = []
    for b in blind_bars:
        row = {k: v for k, v in b.items() if k not in ("symbol_id", "ts")}
        row["symbol_id"] = sym_rev[b["symbol_id"]]
        row["ts"] = ts_rev[b["ts"]]
        out.append(row)
    return out


def leak_scan(blind_bars, original_symbols, original_ts_list) -> list:
    """泄漏检测（G032 变异臂主人）：**标识字段级检测**——blind_bars 的 symbol_id/ts
    字段值出现原始 symbol/ts ⇒ 命中列表（⛔ 空=干净）。
    ⛔ 全文 JSON 子串匹配（B028 真水首验：volume=688017 数值巧合误报实测——
    标识字段泄漏才算，数值字段巧合 ⛔ 算泄漏）。"""
    orig_syms = {str(s) for s in original_symbols}
    orig_ts = {str(t) for t in original_ts_list}
    hits = []
    seen = set()
    for b in blind_bars:
        sid = str(b.get("symbol_id", ""))
        ts = str(b.get("ts", ""))
        if sid in orig_syms and f"symbol:{sid}" not in seen:
            hits.append(f"symbol:{sid}")
            seen.add(f"symbol:{sid}")
        if ts in orig_ts and f"ts:{ts}" not in seen:
            hits.append(f"ts:{ts}")
            seen.add(f"ts:{ts}")
    return hits