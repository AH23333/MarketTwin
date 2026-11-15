# 生成器说明书内核（G074；D163）——赛季运营闭环一期：
# 基准分布五件套（买入持有/等权再平衡/动量/均值回归/随机——docs/05 §4 固定基准套件）
# + Oracle 完美前视上界（MVP proxy——每日最优 symbol；真参数 oracle 留 L2 参数化档）
# + 生成器红利 verdict（median 偏大 ⇒ RAISE_DIFFICULTY——反向指标闭环）
# + build_generator_manual 组装（I6 guard：说明书公开面全树键扫描 seed/secret/hmac ⇒ raise）。
# 口径同构（D164）：各基准 sharpe 公式形态 = mean/sd×√len（⛔ 年化）——与
# api._recompute_metrics（D71）/probes/b033 season_e2e._metrics（D60）同构 ⛔ 另立第二套
# （同构非物理单源——season ⛔ import api 层次约束；第四处出现 ⇒ 提物理单源）。
import hashlib
from decimal import Decimal

import numpy as np

# 产品假设钉（⛔ 伪装成实测——docs/05 §4 只定五基准形状，参数为 MVP 教学口径）：
BASELINE_NAMES = ("buy_and_hold", "equal_weight_rebalance", "momentum",
                  "mean_reversion", "random")
REBALANCE_PERIOD = 21    # 动量/均值回归/随机：每 21 bar 再平衡
LOOKBACK = 21            # 动量/均值回归：信号回看窗（⛔ 前视——只用 ≤ t 收盘）
TOP_K = 5                # 动量/均值回归/随机：持仓 symbol 数
_FORBIDDEN_KEY_SUBSTRINGS = ("seed", "secret", "hmac")   # I6 说明书公开面禁区


def _price_matrix(bars):
    """bars（dict 行：symbol_id/ts/close）→ (tss, syms, px)——缺格 raise（同构 D71 重算前提）。"""
    tss = sorted({str(b["ts"]) for b in bars})
    syms = sorted({str(b["symbol_id"]) for b in bars})
    if len(tss) < 2:
        raise ValueError("bars ⛔ 少于 2 个 ts（收益序列空——基准分布前提）")
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("bars ⛔ 缺格（每 symbol×ts 必须齐——基准分布前提——同构 D71）")
    return tss, syms, px


def _metrics_from_returns(r):
    """收益序列 → {sharpe, cum_ret, max_dd}（Decimal round 6——D39）。
    sharpe = mean/sd×√len（population sd；sd=0 ⇒ 0——D71 同款缺省；⛔ 年化）。"""
    r = np.asarray(r, dtype=float)
    sd = float(r.std())
    sharpe = float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0
    cum = float(np.prod(1.0 + r) - 1.0)
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    mdd = float(((eq - peak) / peak).min())
    return {"sharpe": Decimal(str(round(sharpe, 6))),
            "cum_ret": Decimal(str(round(cum, 6))),
            "max_dd": Decimal(str(round(mdd, 6)))}


def _signal_picks(px, t, mode):
    """t 收盘信号（⛔ 前视——只读 px[0..t]）：21 bar 回报排序取 top-k / bottom-k。
    ties ⇒ symbol_id 字典序首（syms 排序后列序即字典序）。"""
    scores = px[t] / px[t - LOOKBACK] - 1.0
    if mode == "momentum":
        order = sorted(range(len(scores)), key=lambda j: (-float(scores[j]), j))
    else:  # mean_reversion
        order = sorted(range(len(scores)), key=lambda j: (float(scores[j]), j))
    return order[:min(TOP_K, len(scores))]


def _random_picks(n, season_id, period_idx):
    """随机基准选股：sha256(season_id) 公开派生 ⛔ server_secret（I6——说明书公开可复现）。"""
    seed = int.from_bytes(hashlib.sha256(
        f"{season_id}-random-baseline-{period_idx}".encode("utf-8")).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    return sorted(rng.choice(n, size=min(TOP_K, n), replace=False).tolist())


def daily_returns(bars, name, *, season_id):
    """单基准日收益序列（证人/前视检验导出面）。行 t = bar t → bar t+1。
    动量/均值回归 warmup（信号不可得的前 LOOKBACK 行）= 等权持有（⛔ 空仓——显式缺省声明）。"""
    tss, syms, px = _price_matrix(bars)
    R = px[1:] / px[:-1] - 1.0
    n = len(syms)
    if name == "buy_and_hold":
        v = (px / px[0]).mean(axis=1)
        return v[1:] / v[:-1] - 1.0
    if name == "equal_weight_rebalance":
        return R.mean(axis=1)
    if name == "random":
        out = np.empty(len(R))
        picks = None
        for t in range(len(R)):
            if t % REBALANCE_PERIOD == 0:
                picks = _random_picks(n, season_id, t // REBALANCE_PERIOD)
            out[t] = R[t, picks].mean()
        return out
    if name in ("momentum", "mean_reversion"):
        out = np.empty(len(R))
        picks = list(range(n))  # warmup 等权（显式缺省——⛔ 空仓）
        for t in range(len(R)):
            if t >= LOOKBACK and t % REBALANCE_PERIOD == 0:
                picks = _signal_picks(px, t, name)
            out[t] = R[t, picks].mean()
        return out
    raise ValueError(f"未知基准 {name!r}（五基准 = {BASELINE_NAMES}）")


def baseline_suite(bars, *, season_id):
    """基准分布五件套（docs/05 §4）：同一批 bars 跑，公布各基准 sharpe/cum_ret/max_dd。
    玩家成绩按相对本分布的百分位计（百分位接线 = 赛季运营二期）。"""
    return {name: _metrics_from_returns(daily_returns(bars, name, season_id=season_id))
            for name in BASELINE_NAMES}


def oracle_upper_bound(bars):
    """Oracle 完美前视上界（MVP proxy——每日最优 symbol；真参数 oracle 留 L2 参数化档）。
    ties ⇒ symbol_id 字典序首（argmax 首命中 = 列序首 = syms 字典序首）。"""
    tss, syms, px = _price_matrix(bars)
    R = px[1:] / px[:-1] - 1.0
    idx = R.argmax(axis=1)
    r = R[np.arange(len(R)), idx]
    m = _metrics_from_returns(r)
    m["picked"] = [syms[j] for j in idx]
    return m


def generator_dividend_verdict(dividends, *, threshold):
    """生成器红利反向指标（docs/05 §4）：赛季末 median(玩家红利)——α_syn − α_blind 逐玩家。
    median > threshold ⇒ RAISE_DIFFICULTY（升档 L2→L3/L4/提高噪声底/换家族）；否则 OK。
    threshold 显式必传（产品假设由调用方定 ⛔ 魔法数默认）；空输入 raise。"""
    if threshold is None:
        raise ValueError("threshold ⛔ None（显式必传——产品假设由调用方定，⛔ 魔法数默认）")
    vals = sorted(float(v) for v in dividends)
    if not vals:
        raise ValueError("dividends ⛔ 空（玩家红利面空输入——verdict 无意义）")
    n = len(vals)
    median = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
    out = {"n_players": n,
           "median": Decimal(str(round(median, 6))),
           "threshold": Decimal(str(float(threshold)))}
    if median > float(threshold):
        out["verdict"] = "RAISE_DIFFICULTY"
        out["suggestion"] = ["升档 L2→L3/L4（生成器家族参数化档）",
                             "提高噪声底 ε",
                             "换生成器家族"]
    else:
        out["verdict"] = "OK"
        out["suggestion"] = []
    return out


def _assert_no_secret_leak(node, path="manual"):
    """I6 guard：说明书公开面全树递归——键名含 seed/secret/hmac ⇒ raise
    （说明书随存档赛季公开 ⛔ server_secret/种子/映射键——docs/05 §4）。"""
    if isinstance(node, dict):
        for k, v in node.items():
            if any(s in str(k).lower() for s in _FORBIDDEN_KEY_SUBSTRINGS):
                raise ValueError(f"生成器说明书 ⛔ 泄漏键 {k!r}（I6——{path}）")
            _assert_no_secret_leak(v, f"{path}.{k}")
    elif isinstance(node, (list, tuple)):
        for i, v in enumerate(node):
            _assert_no_secret_leak(v, f"{path}[{i}]")


def build_generator_manual(bars, *, season_id, generator_family, noise_floor,
                           dividends, threshold, gate_readings):
    """组装生成器说明书（docs/02 屏 9 / docs/05 §4）：家族/噪声底/基准分布/Oracle 上界/
    红利 verdict/闸门读数——赛季结束后随说明书公开（docs/05 §4）。
    noise_floor = caller 声明（L1/L2 无显式 ε 注入 ⇒ None——⛔ 假装测过）；
    gate_readings = 闸门读数（F1–F8 等——存档赛季结束后公开面）；I6 guard 全树键扫描。"""
    manual = {
        "season_id": season_id,
        "generator_family": generator_family,
        "noise_floor": noise_floor,
        "baseline_suite": baseline_suite(bars, season_id=season_id),
        "oracle_upper_bound": oracle_upper_bound(bars),
        "generator_dividend": generator_dividend_verdict(dividends, threshold=threshold),
        "gate_readings": gate_readings,
    }
    _assert_no_secret_leak(manual)
    return manual
