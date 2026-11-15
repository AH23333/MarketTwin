# 收益序列 → {sharpe, cum_ret, max_dd} 物理单源（D164——B147 用户拍板落点
# packages/experiment/metrics.py）。
# 口径史：D71（api._recompute_metrics）/D60（probes/b033 season_e2e——历史件 ⛔ 动）/
# D163（season/manual._metrics_from_returns）三处同构 ⇒ B147 并源为一；回测 runner
# （experiment/runner.py）为第 4 调用方 ⛔ 再复制。
# 口径（D164 定形）：sharpe = mean/sd×√len（population sd；sd=0 ⇒ 0——D71 同款缺省；
# ⛔ 年化）；cum_ret = ∏(1+r) − 1；max_dd = min((eq−peak)/peak)（eq = cumprod）。
# Decimal round 6 出账（D39 ⛔ float 污染）；空序列 raise（metrics 前提——诚实缺省 ⛔ NaN）。
from decimal import Decimal

import numpy as np


def metrics_from_returns(r) -> dict:
    """收益序列 → {sharpe, cum_ret, max_dd: Decimal}（round 6；空序列 raise）。"""
    r = np.asarray(r, dtype=float)
    if r.size == 0:
        raise ValueError("收益序列 ⛔ 空（metrics 前提——D164）")
    sd = float(r.std())
    sharpe = float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0
    cum = float(np.prod(1.0 + r) - 1.0)
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    mdd = float(((eq - peak) / peak).min())
    return {"sharpe": Decimal(str(round(sharpe, 6))),
            "cum_ret": Decimal(str(round(cum, 6))),
            "max_dd": Decimal(str(round(mdd, 6)))}
