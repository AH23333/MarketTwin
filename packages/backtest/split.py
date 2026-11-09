# Purged + Embargoed CV（docs/07 §3 定形；D28）——按「日期数」定折/定窗，⛔ 按行数（⛔ 玩家自选随机 K-fold）。
# 不变量（G038 判据）：逐折 train_dates ∩ test_dates = ∅；
#   purge = 剔除 test 段前 label_horizon 个训练日（训练样本标签窗口与测试集重叠 ⇒ 删）；
#   embargo = 剔除 test 段后 embargo 个训练日（序列相关泄漏）。
# dates 乱序/重复 ⇒ raise（⛔ 静默去重/排序掩盖 bug）。
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FoldPlan:
    fold: int
    train_dates: tuple
    test_dates: tuple


def _validate_dates(dates) -> tuple:
    ds = tuple(dates)
    if not ds:
        raise ValueError("dates ⛔ 空")
    for a, b in zip(ds, ds[1:]):
        if not a < b:
            raise ValueError(f"dates 必须严格升序且唯一：{a!r} !< {b!r}")
    return ds


def purged_kfold(dates, n_splits: int, label_horizon: int = 0,
                 embargo: int = 0) -> list[FoldPlan]:
    """按日期数均分 n_splits 折（余数给前面的折）。返回逐折 FoldPlan。

    label_horizon：标签向前看的天数（>0 时 test 段前同数训练日被 purge）。
    embargo：test 段后禁运的训练日数。
    参数/输入不合法 ⇒ raise：n_splits<2、horizon/embargo<0、日期不足、乱序重复、折训练集被吃空。
    """
    ds = _validate_dates(dates)
    if n_splits < 2:
        raise ValueError(f"n_splits={n_splits} ⛔ <2——单折/随机 K-fold 不构成平台切分（D28/docs/07 §3）")
    if label_horizon < 0 or embargo < 0:
        raise ValueError("label_horizon/embargo ⛔ 负数")
    if len(ds) < n_splits:
        raise ValueError(f"日期数 {len(ds)} ⛔ 少于折数 {n_splits}")
    base, rem = divmod(len(ds), n_splits)
    plans: list[FoldPlan] = []
    start = 0
    for fold in range(n_splits):
        size = base + (1 if fold < rem else 0)
        test = ds[start:start + size]
        purge_lo = max(0, start - label_horizon)
        embargo_hi = min(len(ds), start + size + embargo)
        banned = set(ds[purge_lo:start]) | set(ds[start + size:embargo_hi]) | set(test)
        train = tuple(d for d in ds if d not in banned)
        if not train:
            raise ValueError(
                f"折 {fold} 训练集被 purge/embargo 吃空 ⛔（调小 label_horizon/embargo 或补日期）")
        plans.append(FoldPlan(fold=fold, train_dates=train, test_dates=tuple(test)))
        start += size
    return plans