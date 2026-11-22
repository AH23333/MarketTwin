# scripts/rekey_blind_snapshots.py —— B229/MK-01 收口：已发布盲盘快照 secret 旋转工具。
# 场景：BLIND 混淆 secret 曾硬编码进 git（MK-01——demo 值在库 ⇒ 审查方暴举
# 517/517 全量复原，盲属性整体失效）。修后所有在库快照必须换新 secret 重钥。
# 本工具 = 原窗原数据重钥（content 零漂移）：仅 symbol rand_id 重派生 +
# sentiment_signals 连坐重映射；bars/rel_idx/揭示调度/审计计数原样保留
# （⛔ 全管道重产——那会引入数据漂移 + 当前季 mid-flight 变更）。
# 口径：① 旧 secret 暴举复原原 symbol——必须 100% 复原才继续（⛔ 半钥快照）；
#       ② 新 secret = load_or_make_blind_secret（env/secrets 文件——⛔ 入库）；
#       ③ 重钥后自检 = 旧 secret 0 复原 + 新 secret 100% 复原（正反双证）。
# 用法：python scripts/rekey_blind_snapshots.py [snapshot.json ...]
#       缺省 = probes/*/snapshot.json 全扫 + apps/web/snapshot.json（存在即入扫
#       ——B259/V-05：gitignore 本地副本缺省连坐，⛔ 靠人记得显式传参）。
import json
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from blind.obfuscate import (  # noqa: E402
    brute_force_guard, load_or_make_blind_secret, rand_id)

OLD_SECRET = "demo-server-secret-B028"   # MK-01 已泄露值（git 史公共知识——旋转源）


def candidate_symbols() -> list:
    """暴举候选空间 = 库内 LIVE CN_A 全量 ∪ CN 代码前缀枚举（600/000/300/688…×1000
    ——MK-01 复现实验同款空间；超集无害：多算候选只降假阴性，⛔ 降检出）。"""
    con = duckdb.connect(str(ROOT / "data" / "market.duckdb"), read_only=True)
    syms = [str(r[0]) for r in con.execute(
        "SELECT DISTINCT symbol_id FROM bars WHERE board='LIVE' "
        "AND symbol_id NOT LIKE '%.%'").fetchall()]
    con.close()
    out = set(syms)
    for pre in ("600", "601", "603", "605", "000", "001", "002", "003",
                "300", "301", "688", "689"):
        for i in range(1000):
            out.add(f"{pre}{i:03d}")
    return sorted(out)


def recover_map(rids, cands, season_id, secret) -> tuple:
    """secret 暴举复原：rids ← 候选空间逐符号 HMAC。返回 (rid→sym, 碰撞数)。"""
    m: dict = {}
    collisions = 0
    for s in cands:
        rid = rand_id(s, season_id, secret)
        if rid in rids:
            if rid in m:
                collisions += 1
            m[rid] = s
    return m, collisions


def rekey(path: Path, cands, new_secret) -> dict:
    snap = json.loads(path.read_text(encoding="utf-8"))
    season = snap["season_id"]
    bars = snap["blind_bars"]
    rids = {str(b["symbol_id"]) for b in bars}
    old_map, coll = recover_map(rids, cands, season, OLD_SECRET)
    if coll:
        raise SystemExit(f"[abort] {path}: 旧 secret 复原碰撞 {coll} 枚——⛔ 半钥快照，停")
    if len(old_map) != len(rids):
        # 幂等容错（密码学判定，强于审计启发）：已旋快照 = 旧 secret 0 复原 +
        # 新 secret 100% 复原 ⇒ 跳过——gitignore 本地副本（apps/web/）无同源
        # 审计也可判；apps/web/audit.json 教学自评残留误连坐教训（B229）。
        if len(old_map) == 0:
            new_pre = brute_force_guard(bars, cands, season, [new_secret])[new_secret]
            if new_pre == len(rids):
                print(f"[skip] {path.parent.name}: 已旋（旧钥 0 复原 + 新钥 "
                      f"{new_pre}/{len(rids)} 复验）——幂等跳过", flush=True)
                return {"path": str(path), "season": season, "rids": len(rids),
                        "sentiment_signals_remapped": 0, "old_after": 0,
                        "new_after": new_pre, "status": "already-rotated"}
        raise SystemExit(
            f"[abort] {path.parent.name}: 旧 secret 复原 {len(old_map)}/{len(rids)} "
            f"⛔ 100%——候选空间不足或非本 secret 产物，停")
    # 原窗重派生：old rid → new rid（同 season 同窗——bars/rel_idx 原样）
    new_of = {old: rand_id(sym, season, new_secret)
              for old, sym in old_map.items()}
    for b in bars:
        b["symbol_id"] = new_of[str(b["symbol_id"])]
    # sentiment_signals 连坐（rand_id 引用随盘重映射——B085-with-signal 实证嵌 rid）
    n_sig = 0
    for sig in snap.get("sentiment_signals") or []:
        rid = str(sig.get("rand_id", ""))
        if rid in new_of:
            sig["rand_id"] = new_of[rid]
            n_sig += 1
    # 自检：旧 secret 0 复原 + 新 secret 100% 复原（正反双证）
    old_after = brute_force_guard(bars, cands, season, [OLD_SECRET])[OLD_SECRET]
    new_after = brute_force_guard(bars, cands, season, [new_secret])[new_secret]
    if old_after != 0:
        raise SystemExit(f"[abort] {path.parent.name}: 重钥后旧 secret 仍复原 {old_after}——停")
    if new_after != len(rids):
        raise SystemExit(
            f"[abort] {path.parent.name}: 新 secret 复原 {new_after}/{len(rids)} ⛔ 100%——停")
    path.write_text(json.dumps(snap, ensure_ascii=False, default=str),
                    encoding="utf-8")
    # 审计连坐：audit.json 加 mk01_rekey 记录（原字段全保留——leak_clean 服务面闸不动）。
    # 闸：仅当审计与快照同源（season_id 一致——盲盘快照审计必有）才写——
    # apps/web/audit.json 等无关本地残留（教学自评等）⛔ 误连坐。
    audit_p = path.parent / "audit.json"
    if audit_p.exists():
        audit = json.loads(audit_p.read_text(encoding="utf-8"))
        if isinstance(audit, dict) and audit.get("season_id") == season:
            audit["mk01_rekey"] = {
                "batch": "B229", "rotated_from": OLD_SECRET + "（已泄露——旋转源）",
                "rids_rekeyed": len(rids), "sentiment_signals_remapped": n_sig,
                "old_secret_recover_after": 0, "new_secret_recover_after": len(rids),
                "new_secret_source": "MARKETTWIN_BLIND_SECRET env → secrets/（⛔ 入库）",
                "content_preserved": "bars/rel_idx/reveal_schedule 原窗原样——仅 rand_id 重派生",
            }
            audit_p.write_text(json.dumps(audit, ensure_ascii=False, indent=1,
                                          default=str), encoding="utf-8")
        else:
            print(f"[warn] {audit_p}: 非本快照同源审计（season 不符/无 season_id）"
                  f"——跳过审计连坐", flush=True)
    return {"path": str(path), "season": season, "rids": len(rids),
            "sentiment_signals_remapped": n_sig, "old_after": old_after,
            "new_after": new_after}


def main() -> None:
    args = sys.argv[1:]
    if args:
        targets = [Path(a) for a in args]
    else:
        targets = sorted((ROOT / "probes").glob("*/snapshot.json"))
        # B259/V-05 ③：gitignore 本地副本缺省入扫——apps/web/snapshot.json
        # （服务面前端分发件同钥连坐）存在即追加，⛔ 靠人记得显式传参。
        web = ROOT / "apps" / "web" / "snapshot.json"
        if web.exists():
            targets.append(web)
    new_secret = load_or_make_blind_secret()
    cands = candidate_symbols()
    print(f"candidate space: {len(cands)}", flush=True)
    report = []
    for p in targets:
        r = rekey(p, cands, new_secret)
        report.append(r)
        if r.get("status") == "already-rotated":
            continue
        print(f"[rekey] {Path(r['path']).parent.name}: season={r['season']} "
              f"rids={r['rids']} sig_remap={r['sentiment_signals_remapped']} "
              f"old_after=0 new_after={r['new_after']}/{r['rids']}", flush=True)
    out = ROOT / "probes" / "b229-mk01-secret" / "rekey_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"new_secret_source": "env/secrets（⛔ 入库）",
                               "report": report}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"done: {len(report)} snapshots rekeyed → {out}", flush=True)


if __name__ == "__main__":
    main()
