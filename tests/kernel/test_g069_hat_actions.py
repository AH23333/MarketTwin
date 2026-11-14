# tests/kernel/test_g069_hat_actions.py —— G069 戴帽/摘帽事件行动化内核（D160）
# 判据：ST_HAT_ON/ST_HAT_OFF = corporate_actions 信息性新 type——apply_action
# 账户面零变动（多仓/空头/现金/估值全等——真实机制戴帽摘帽不涉资金/股本——
# per_share_cash/split_ratio 恒 None）；derive_hat_events 纯函数转换检测
# （相邻轴日对 0→1 戴帽 / 1→0 摘帽；轴 = 交易日轴——停牌日不在轴跨缺口不误产；
# 轴首左删失 ⛔ 追溯 D147 同族 / 轴尾右删失）；read_action_dates type 过滤
# （ST_HAT 行 ⛔ 混入 D125 除权豁免集——戴帽日跳变 = 真实市场动 ⛔ 豁免）；
# contracts Literal 值集现读钉（G008 双轨随动面）。
# 变异候选：hat 分支误动 cash/qty ⇒ 恒等臂红；未知 type 静默吞 ⇒ raise 臂红；
# read_action_dates 去 type 过滤 ⇒ 豁免集污染臂红；删失改全量 ⇒ 追溯臂红。
from decimal import Decimal as D
from typing import get_args, get_type_hints

import pytest

from contracts import models as C
from kernel.actions import apply_action, derive_hat_events
from kernel.types import AccountState, CorporateAction, Position, ShortPosition
from profiles.cn_a import cn_a_profile
from store import Store

P = cn_a_profile()


def _state(positions=(), shorts=()):
    return AccountState(account_id="A", season_id="S2026Q1", cash=D("1000000"),
                        positions=tuple(positions), shorts=tuple(shorts),
                        last_price=(("600165", D("2.98")),))


def _pos(sym="600165", qty=100):
    return Position(symbol_id=sym, qty=qty, avail_qty=qty, cost_basis=D("2.98"),
                    lots=(("2025-11-03", qty),))


def _short(sym="600165", qty=100):
    return ShortPosition(symbol_id=sym, qty=qty, avg_entry_price=D("2.98"),
                         fee_paid=D("0"), fee_last_date="2025-11-28")


def test_g069_hat_on_noop_position_identity():
    """ST_HAT_ON 信息性 no-op：持仓 100 股跨戴帽日 ⇒ 状态恒等（分支直返——
    cash/qty/cost_basis/lots/last_price 全零漂移）。"""
    st = _state(positions=[_pos()])
    act = CorporateAction(type="ST_HAT_ON", symbol_id="600165", ts="2025-12-01")
    out = apply_action(st, act, P)
    assert out == st and out is st


def test_g069_hat_off_noop_short_identity():
    """ST_HAT_OFF 信息性 no-op：空头 100 股跨摘帽日 ⇒ 状态恒等（空头面同 no-op
    ——融券费/保证金/占用全不动）。"""
    st = _state(shorts=[_short()])
    act = CorporateAction(type="ST_HAT_OFF", symbol_id="600165", ts="2025-12-01")
    out = apply_action(st, act, P)
    assert out == st and out is st


def test_g069_hat_unheld_early_return():
    """未持有早退：零仓零空 ⇒ 原样直返（两型同——早退分支在前）。"""
    st = _state()
    for typ in ("ST_HAT_ON", "ST_HAT_OFF"):
        out = apply_action(st, CorporateAction(type=typ, symbol_id="600165",
                                               ts="2025-12-01"), P)
        assert out is st


def test_g069_unknown_type_still_raises():
    """未知 type raise 防线不松（mutation arm：hat 分支 ⛔ 吞未知型——BOGUS ⇒
    ValueError——持有面才触派发）。"""
    st = _state(positions=[_pos()])
    with pytest.raises(ValueError):
        apply_action(st, CorporateAction(type="BOGUS", symbol_id="600165",
                                         ts="2025-12-01"), P)


AXIS = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]


def test_g069_derive_transitions_on_off():
    """转换检测：01-06/01-07 两日 ST ⇒ 戴帽 @01-06（0→1）+ 摘帽 @01-08（1→0）
    ——事件落转换日（非首 ST 日/末 ST 日）。"""
    assert derive_hat_events(AXIS, {"2026-01-06", "2026-01-07"}) == [
        ("2026-01-06", "ST_HAT_ON"), ("2026-01-08", "ST_HAT_OFF")]


def test_g069_derive_censoring():
    """删失三臂：轴首 ST（窗前已戴帽——前态不可考）⇒ 无 ON 只 OFF @次日；
    轴尾 ST ⇒ ON 只（右删失无 OFF）；全窗 ST ⇒ 零事件（⛔ 追溯防线）。"""
    assert derive_hat_events(AXIS, {AXIS[0]}) == [("2026-01-06", "ST_HAT_OFF")]
    assert derive_hat_events(AXIS, {AXIS[-1]}) == [("2026-01-09", "ST_HAT_ON")]
    assert derive_hat_events(AXIS, set(AXIS)) == []
    assert derive_hat_events(AXIS, set()) == []


def test_g069_derive_axis_gap_no_false_event():
    """停牌缺口轴（01-06 → 01-12 缺 5 日历日）：缺口两侧皆 ST ⇒ 零误产
    （轴 = 实际可交易轴——停牌跨转换不产事件）；真摘帽跨缺口 ⇒ OFF 落缺口后
    首个交易日。"""
    gap_axis = ["2026-01-05", "2026-01-06", "2026-01-12", "2026-01-13"]
    assert derive_hat_events(gap_axis, {"2026-01-05", "2026-01-06",
                                        "2026-01-12", "2026-01-13"}) == []
    assert derive_hat_events(gap_axis, {"2026-01-05", "2026-01-06"}) == [
        ("2026-01-12", "ST_HAT_OFF")]


def test_g069_read_action_dates_excludes_hat(tmp_path):
    """D125 除权豁免集防污染：同 symbol DIVIDEND @01-07 + ST_HAT_ON @01-08 ⇒
    read_action_dates 只回除权除息日（戴帽日 ⛔ 豁免——真实市场动）。"""
    import datetime as dt
    s = Store(tmp_path / "g069.duckdb")
    try:
        ing = dt.datetime.now(dt.timezone.utc)
        s.upsert_actions([
            dict(board="LIVE", symbol_id="600165", ts="2026-01-07",
                 type="DIVIDEND", per_share_cash=D("0.500000"), split_ratio=None,
                 source_id="witness", ingested_at=ing),
            dict(board="LIVE", symbol_id="600165", ts="2026-01-08",
                 type="ST_HAT_ON", per_share_cash=None, split_ratio=None,
                 source_id="derived:st_status", ingested_at=ing),
        ])
        got = s.read_action_dates("LIVE", ["600165"], "2024-11-04", "2026-11-13")
        assert got == {("600165", "2026-01-07")}
    finally:
        s.close()


def test_g069_contracts_literal_value_set():
    """contracts Literal 值集现读钉：type ∈ {DIVIDEND, SPLIT, ST_HAT_ON,
    ST_HAT_OFF}——G008 双轨随动面（值集扩散 ⛔ 静默）。"""
    assert set(get_args(get_type_hints(C.CorporateAction)["type"])) == \
        {"DIVIDEND", "SPLIT", "ST_HAT_ON", "ST_HAT_OFF"}
