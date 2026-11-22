# BLIND 混淆（G032；D37；docs/03 §3.3；I6）。
# symbol→rand_id：HMAC-SHA256(secret, season_id||symbol) 派生（同季确定性/跨季不同）；
# date→rel_idx：`B-0001` 相对索引（⛔ 原始日期）。
# 映射表 secret_map 服务端持有 ⛔ 序列化进响应/日志/客户端；reveal 逆映射为服务端功能。
# leak_scan = 泄漏检测（变异臂主人）：blind_bars 序列化面出现原始 symbol/ts ⇒ 命中。
# B229/MK-01：secret 口径收口——load_or_make_blind_secret（D55 serve.py 同款协议）；
# brute_force_guard = 已泄露 secret 暴举复原检测（leak_scan 的暴举扩展——MK-01 实证：
# 在库 demo secret ⇒ 517/517 全量复原，字面 secret 进 git = 盲属性整体失效）。
import hashlib
import hmac
import json
import os
import secrets
from pathlib import Path

BLIND_SECRET_FILE = Path(__file__).resolve().parents[2] / "secrets" / "local_blind_secret.txt"
BLIND_SECRET_MIN_LEN = 16   # B258/V-04：弱钥闸下限（生成路径 token_hex 天然达标）


def _assert_secret_strength(v: str) -> None:
    """B258/V-04：弱钥闸——env/file 注入值最小长度校验（原伤：`"1"` 也能全链绿
    = 盲属性纸糊——HMAC 输入无任何强度约束）。生成路径（mt-blind-+32hex = 41
    字符）天然达标 ⛔ 复检。"""
    if len(v) < BLIND_SECRET_MIN_LEN:
        raise ValueError(
            f"BLIND secret ⛔ 弱钥（len={len(v)} < {BLIND_SECRET_MIN_LEN}"
            f"——B258/V-04：env/file 注入值无强度闸）")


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


def _atomic_write(p: Path, v: str) -> None:
    """B260/V-06：tmp+os.replace 原子覆写——并发读者 ⛔ 半写窗读走残值。"""
    tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
    tmp.write_text(v, encoding="utf-8")
    os.replace(tmp, p)


def _publish_secret(p: Path, v: str) -> str:
    """B260/V-06：并发首跑竞态收口——原 check-then-write 非原子（两进程各
    生成各写 ⇒ 后写者覆盘、先跑者持被覆盖的钥产快照 ⇒ 快照钥与落盘钥分裂、
    复验红）。修法 = tmp 全量先写 + os.link 独占原子发布：恰一进程赢发布权
    （发布即含全量内容——⛔ O_EXCL 裸建「创建-写入空窗」被 exists 支读成
    空壳遭覆写分裂，8 线程锤实跑抓获）；输家让位读赢家值（⛔ 各写各值）；
    盘上空壳 = degenerate（G131 空壳再生契约——单线程语义；双进程空壳
    竞态保留，不在 V-06 证据面）。"""
    tmp = p.with_name(f"{p.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(v, encoding="utf-8")
        try:
            os.link(tmp, p)            # 原子独占发布：p 不存在才成功
            return v                   # 赢家：p 已含全量内容
        except FileExistsError:
            cur = p.read_text(encoding="utf-8").strip()
            if cur:                    # 输家让位：赢家已全量发布（无空窗）
                _assert_secret_strength(cur)
                return cur
            _atomic_write(p, v)        # degenerate 空壳再生（G131 契约）
            return v
    finally:
        tmp.unlink(missing_ok=True)


def load_or_make_blind_secret(secret_file=None) -> str:
    """B229/MK-01：BLIND 混淆 secret 口径（D55 serve.py 同款协议）——
    env MARKETTWIN_BLIND_SECRET 优先；缺省读 secrets/local_blind_secret.txt
    （.gitignore 盖 secrets/——本地复用免每次重产，⛔ 入库）；两者皆无 ⇒
    token_hex 生成落盘。⛔ 演示字面量硬编码进 git（MK-01：在库 demo secret
    ⇒ 暴举 517/517 全量复原——盲属性失效）。secret_file 参数 = 证人注入
    tmp 路径（⛔ 测试触真 secrets/ 实物）。
    B260/V-06：无文件首跑竞态收口（详见 _publish_secret——link 独占发布
    定胜负 + 输家让位）。"""
    env = os.environ.get("MARKETTWIN_BLIND_SECRET", "").strip()
    if env:
        _assert_secret_strength(env)
        return env
    p = Path(secret_file) if secret_file else BLIND_SECRET_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        v = p.read_text(encoding="utf-8").strip()
        if v:
            _assert_secret_strength(v)
            return v
    return _publish_secret(p, "mt-blind-" + secrets.token_hex(16))


def brute_force_guard(blind_bars, original_symbols, season_id,
                      compromised_secrets) -> dict:
    """B229/MK-01：已泄露 secret 暴举复原检测（leak_scan 的暴举扩展）——
    compromised secret 对真实代码空间逐符号 HMAC 派生 rand_id，命中快照任一
    rand_id 即计数（>0 = 该 secret 仍可去匿名 ⇒ ⛔ 落盘/发布）。
    返回 {secret: hits}；空列表 ⇒ {}。正用 = 生产前自检（命中 raise 在
    调用方——管道/旋转工具各自定错面语义）。"""
    rids = {str(b["symbol_id"]) for b in blind_bars}
    report: dict = {}
    for sec in compromised_secrets:
        hits = 0
        for sym in original_symbols:
            if rand_id(str(sym), season_id, sec) in rids:
                hits += 1
        report[sec] = hits
    return report