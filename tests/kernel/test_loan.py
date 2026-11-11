# tests/kernel/test_loan.py —— D97 贷款账户骨架证人（B069 新形态首跑——D96 一期兑现）。
# 判据：borrow 额度上限（累计 ⛔ 超 BORROW_LIMIT raise + ≤0 raise）+ 还款利息优先（两融惯例）
# + 单利计提（只对本金 ⛔ 复利）+ margin_ratio/check_margin_call（负债 0 ⇒ None/False 恒不触发）
# + 默认状态向后兼容（AccountState 现有构造零破坏——D97 一期零回归基础）。
# ⛔ 联网：纯函数单元。
from decimal import Decimal as D

import pytest

from kernel.loan import (BORROW_LIMIT, MARGIN_CALL_RATIO, accrue_interest,  # noqa: F401
                         apply_borrow, apply_repay, check_margin_call, margin_ratio)
from kernel.types import AccountState, Position


def _acct(cash="1000000"):
    return AccountState(account_id="a1", season_id="S2026Q1", cash=D(cash))


def test_borrow_and_limit():
    s = apply_borrow(_acct(), "500000")
    assert s.cash == D("1500000") and s.loan_principal == D("500000")
    with pytest.raises(ValueError, match="额度"):
        apply_borrow(s, "500001")                 # 累计 1000001 ⛔ 超 BORROW_LIMIT
    with pytest.raises(ValueError, match="≤ 0"):
        apply_borrow(s, "0")
    assert apply_borrow(s, "500000").loan_principal == D("1000000")   # 恰好打满


def test_repay_interest_first():
    s = apply_borrow(_acct(), "1000000")          # cash 200 万 / principal 100 万
    s = accrue_interest(s)                        # 应计 0.05% × 100 万 = 500
    assert s.loan_interest_accrued == D("500")
    s = apply_repay(s, "600")                     # 利息优先：500 全还 + 本金 100
    assert s.loan_interest_accrued == D("0")
    assert s.loan_principal == D("999900")        # 1,000,000 - 100（利息优先后本金还 100）
    assert s.cash == D("2000000") - D("600")
    s2 = apply_repay(s, "999999999")              # 超额还款 cap = 总负债（⛔ cash 不透支）
    assert s2.loan_principal == D("0") and s2.loan_interest_accrued == D("0")
    assert s2.cash == D("1999400") - D("999900")


def test_accrue_interest_single_not_compound():
    s = apply_borrow(_acct(), "1000000")
    s1 = accrue_interest(s)
    s2 = accrue_interest(s1)
    assert s1.loan_interest_accrued == D("500")
    assert s2.loan_interest_accrued == D("1000")  # 单利：两次计提都基于本金 100 万（⛔ 复利）


def test_margin_call_gate():
    empty = _acct()
    assert margin_ratio(empty) is None            # 负债 0 ⇒ None（⛔ 伪 0 比例）
    assert check_margin_call(empty) is False      # 无贷款恒不触发
    # borrow 100 万 → 全仓买入 20 万股 @10（cash 扣 0）→ 跌到 0.5 ⇒ nav 10 万 ⇒ ratio ≈ 0.0999
    from dataclasses import replace as dc_replace
    s = dc_replace(apply_borrow(_acct(), "1000000"), cash=D("0"))   # 全仓买入语义
    s = s.with_pos(Position(symbol_id="600519", qty=200000, cost_basis=D("10")))
    s = s.with_price("600519", D("0.5"))          # nav = 0 + 200000×0.5 = 10 万
    r = margin_ratio(s)
    assert r is not None and r < MARGIN_CALL_RATIO and check_margin_call(s) is True
    # 反弹到 2.5 ⇒ nav 50 万 ⇒ ratio ≈ 0.4995 > 0.3 不触发
    s = s.with_price("600519", D("2.5"))
    assert check_margin_call(s) is False


def test_default_state_backward_compat():
    """向后兼容锚（D97 一期零回归基础）：默认构造/关键字构造 loan 全零——现有形态零破坏。"""
    s = AccountState(account_id="a1", season_id="S2026Q1")
    assert s.loan_principal == D("0") and s.loan_interest_accrued == D("0")
    assert s.cash == D("1000000")                 # 默认初始现金不变
    s2 = AccountState(account_id="a1", season_id="S2026Q1", cash=D("500"))
    assert s2.cash == D("500") and s2.loan_principal == D("0")   # 关键字构造形态不变


def test_borrow_limit_constant_pinned():
    """参数钉（D97 定案 ⛔ 漂移）：DAILY_RATE 0.05%/BORROW_LIMIT 100 万/MARGIN_CALL_RATIO 0.30。"""
    from kernel.loan import DAILY_RATE
    assert DAILY_RATE == D("0.0005")
    assert BORROW_LIMIT == D("1000000")
    assert MARGIN_CALL_RATIO == D("0.30")

# ---------- D99：关 12 贷款强平风险机检（B071 三期——D96「贷款风险教学关」） ----------


def test_check_12_loan_risk():
    from levels.checks import check_12_loan_risk
    ok = check_12_loan_risk(nav="500000", loan_debt="1000000")
    assert ok.passed is True and ok.level == 12        # ratio 0.5 ≥ 0.30 健康
    bad = check_12_loan_risk(nav="250000", loan_debt="1000000")
    assert bad.passed is False                          # ratio 0.25 < 0.30 强平报警
    # 独立对照（⛔ import kernel.loan 同错——双实现语义一致——手算 250000/1000000 = 0.25）
    assert D("250000") / D("1000000") < D("0.30")
    # 无负债 ⇒ 无风险（no-debt 语义）
    nod = check_12_loan_risk(nav="100", loan_debt="0")
    assert nod.passed is True                           # 负债 0 恒安全（D97 margin_ratio None 同族）
    # threshold 显式传参（教学面数值显式 ⛔ 魔法数）
    strict = check_12_loan_risk(nav="500000", loan_debt="1000000", threshold="0.6")
    assert strict.passed is False                       # 0.5 < 0.6 更严阈值下报警