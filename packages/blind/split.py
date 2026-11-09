# 保留期切分（G033；D38；docs/07 §3 末条：BLIND 与训练/验证期 ⛔ 重叠，含 embargo）。
# blind_start = valid_end + embargo + 1 天（embargo 天为验证期后禁运带）；
# embargo ⛔ ≤0（判据「含 embargo」）；valid_end ⛔ < train_end。
# MVP 近似：自然日偏移（保守方向——自然日 ≥ 交易日 ⇒ blind_start 更晚更安全）；
# 交易日历精确切分随赛季层（I3 共用日历）。
import datetime as dt


def _d(x) -> dt.date:
    return dt.date.fromisoformat(str(x))


def blind_period(train_end, valid_end, embargo: int, holdout_len: int) -> tuple:
    """保留期 = (blind_start, blind_end) ISO 日期串。"""
    te, ve = _d(train_end), _d(valid_end)
    if ve < te:
        raise ValueError(f"valid_end {valid_end} ⛔ < train_end {train_end}（切分顺序）")
    if embargo <= 0:
        raise ValueError(
            f"embargo={embargo} ⛔ ≤0——BLIND 与训练/验证期 ⛔ 重叠，含 embargo（G033）")
    if holdout_len <= 0:
        raise ValueError(f"holdout_len={holdout_len} ⛔ ≤0")
    start = ve + dt.timedelta(days=embargo + 1)
    end = start + dt.timedelta(days=holdout_len - 1)
    return start.isoformat(), end.isoformat()


def assert_no_overlap(train_range, valid_range, blind_range) -> None:
    """逐位断言：BLIND 保留期与 train/valid 区间交集 ⛔ 非空（G033）。"""
    b0, b1 = _d(blind_range[0]), _d(blind_range[1])
    for name, rng in (("train", train_range), ("valid", valid_range)):
        s0, e1 = _d(rng[0]), _d(rng[1])
        if b0 <= e1 and s0 <= b1:
            raise ValueError(
                f"BLIND 保留期 [{b0},{b1}] 与 {name} [{s0},{e1}] 重叠 ⛔（G033）")