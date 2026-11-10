# synth L1 生成器（G030/G031；D35；docs/05 §2/§5）。
# 多标的**按日期整行**块 bootstrap（⛔ 逐标的独立——F7 退化奖励假分散化）；
# 锚点前视防线 = 显式过滤 ts > t_anchor（G031：注入未来行输出逐字节不变）；
# seed 确定性：同 seed + 同锚点 ⇒ sha256 逐字节相同（docs/05 §5；server_secret 接线=赛季层）。
# 输出 OHLC 最简形状 + volume 与 |r| 正相关（F6）+ lognormal 底噪（⛔ 常数成交量）。
# ts = SYNTH 日序号（真实日历接线 = 赛季层，I3 与 LIVE 共用日历）。
import hashlib

import numpy as np

FAMILY = "block_row_bootstrap"


def _seed_rng(seed) -> np.random.Generator:
    if isinstance(seed, str):
        seed = int(hashlib.sha256(seed.encode()).hexdigest()[:16], 16)
    return np.random.default_rng(int(seed))


def _anchor_matrix(anchor_rows, t_anchor) -> tuple:
    """锚点 → (日收益矩阵 R, 成交量矩阵 V, symbols, 末日收盘)。防线：ts > t_anchor ⛔ 进入。"""
    rows = [r for r in anchor_rows if str(r["ts"]) <= str(t_anchor)]
    if not rows:
        raise ValueError(f"锚点 ⛔ 空（t_anchor={t_anchor!r} 过滤后无数据——G031 防线）")
    symbols = sorted({r["symbol_id"] for r in rows})
    ts_list = sorted({str(r["ts"]) for r in rows})
    ts_pos = {t: i for i, t in enumerate(ts_list)}
    pos = {s: j for j, s in enumerate(symbols)}
    close = np.full((len(ts_list), len(symbols)), np.nan)
    V = np.full((len(ts_list), len(symbols)), 0.0)
    for r in rows:
        close[ts_pos[str(r["ts"])], pos[r["symbol_id"]]] = float(r["close"])
        V[ts_pos[str(r["ts"])], pos[r["symbol_id"]]] = float(r.get("volume", 1e6))
    if np.isnan(close).any():
        raise ValueError("锚点 ⛔ 缺行（每 symbol×ts 必须齐——生成/闸门对齐口径）")
    R = np.zeros_like(close)
    R[1:] = close[1:] / close[:-1] - 1.0
    return R[1:], V[1:], symbols, close[-1]


def generate(anchor_rows, *, t_anchor, n_days: int = 246, block: int = 30,
             seed="synth-default", base_volume: float = 1_000_000.0,
             events=None) -> list[dict]:
    """L1 block_row_bootstrap（D35）：返回合成 bars 行列表（dict）。
    block 默认 30（B017 校准：块长 20 截断长记忆（F5/F2 衰减掉出 CI）、块长 60 在 246 行
    批次块数过少 ⇒ 块重复伪影抬高 F3——30 为两权衡的中点；⛔ 与闸门 CI 口径联动）。
    events = 舆情事件（D92 三期——sentiment.events.gen_events 产物；None = 现状路径
    逐字节零变更——⛔ D53 闸门防线：事件耦合只在显式注入时生效）。"""
    R, V, symbols, last_close = _anchor_matrix(anchor_rows, t_anchor)
    T, N = R.shape
    if block > T:
        raise ValueError(f"block={block} ⛔ > 锚点行数 {T}")
    rng = _seed_rng(seed)
    idx: list[int] = []
    while len(idx) < n_days:
        s = int(rng.integers(0, T - block + 1))
        idx.extend(range(s, min(s + block, T)))
    Rn = R[np.asarray(idx[:n_days])]                       # 整行重采样（F7 保横截面）
    # 行级噪声（docs/05 §6 日间季节性）：⛔ per-cell 独立噪声——组合层 8 列平均会把
    # 量价配对抹平（F6 塌，B017 证人咬出）⇒ 每日一个 ε，行内整行共享。
    vol_noise = rng.lognormal(0.0, 0.25, size=n_days)
    Vn = V[np.asarray(idx[:n_days])] * vol_noise[:, None]
    rows: list[dict] = []
    px = last_close.copy()
    for t in range(n_days):
        ts = f"SYNTH-{t + 1:04d}"
        for j, sym in enumerate(symbols):
            prev = float(px[j])
            r = float(Rn[t, j])
            close = prev * (1.0 + r)
            o = prev
            hi = max(o, close) * (1.0 + abs(r) / 2.0)
            lo = min(o, close) * (1.0 - abs(r) / 2.0)
            rows.append({"board": "SYNTH", "symbol_id": sym, "ts": ts,
                         "open": round(o, 4), "high": round(hi, 4),
                         "low": round(lo, 4), "close": round(close, 4),
                         "volume": int(max(1, float(Vn[t, j]))),
                         "adj_factor": 1.0, "halted": False})
            px[j] = close
    if events:
        from sentiment.events import apply_events   # 延迟 import（synth ⛔ 顶层依赖 sentiment）
        rows = apply_events(rows, events)
    return rows


def rows_sha(rows) -> str:
    """逐字节复现判定（G030）：排序序列化 sha256（⛔ 只比「看起来一样」）。"""
    import json
    payload = json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()

def rows_to_RV(rows) -> tuple:
    """dict 行 → (日收益矩阵 R, 成交量矩阵 V)（闸门口径；close 链精确还原生成收益）。"""
    syms = sorted({r["symbol_id"] for r in rows})
    tss = sorted({str(r["ts"]) for r in rows})
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    close = np.full((len(tss), len(syms)), np.nan)
    vol = np.full((len(tss), len(syms)), np.nan)
    for r in rows:
        close[tp[str(r["ts"])], sp[r["symbol_id"]]] = float(r["close"])
        vol[tp[str(r["ts"])], sp[r["symbol_id"]]] = float(r["volume"])
    if np.isnan(close).any() or np.isnan(vol).any():
        raise ValueError("行集 ⛔ 缺格（每 symbol×ts 必须齐——闸门对齐口径）")
    R = close[1:] / close[:-1] - 1.0
    return R, vol[1:]