# kernel/loan.py —— 贷款账户操作（D97 一期——D96 银行贷款分期路线图之一期兑现）。
# 参数定案（D97 钉死——D96 推荐参数转定案）：DAILY_RATE = 0.05%/日（年化 ~18.25% 模拟券商
# 两融）、BORROW_LIMIT = 贷款累计额度 ≤ 初始现金（AccountState 默认 1,000,000——2x 总仓位封顶；
# ⛔ 硬编码注记：一期 MVP 额度锚定默认初始现金——二期 API 接线若支持自定义初始资金需参数化）、
# MARGIN_CALL_RATIO = margin_ratio < 0.30 强平（margin_ratio = 净值/(本金+应计)——负债 0 ⇒ None
# 不触发）。计息 = 单利（只对本金——D97 定案）；还款 = 利息优先（两融惯例）。
# ⛔ Decimal 原生（D39 语义）；AccountState frozen dataclass——一切返回新对象（不可变风格）。
from decimal import Decimal

from .types import AccountState, money

DAILY_RATE = Decimal("0.0005")            # 0.05%/日（D97 定案）
BORROW_LIMIT = Decimal("1000000")         # 贷款累计额度上限（= 默认初始现金——D97 定案）
MARGIN_CALL_RATIO = Decimal("0.30")       # 强平线（D97 定案）


def apply_borrow(state: AccountState, amount) -> AccountState:
    """借入：cash += amount、loan_principal += amount——⛔ amount ≤ 0 raise；
    ⛔ 非有限（NaN/Infinity）raise（B233/AP-02 卷 09 改判后真面：字符串形
    "nan" 绕 JSON 门卫直达此处——NaN 有序比较抛 InvalidOperation 逃
    except ValueError 即断连（AP-03 簇）；Infinity 有序可比较、真穿透金额面
    ——is_finite 前置归一 400；本层 = money 数学最终防线〔卷 10 NC-14 收口〕）；
    累计额度 ⛔ 超 BORROW_LIMIT raise（⛔ 静默 cap——显式拒绝）。"""
    amount = Decimal(str(amount))
    if not amount.is_finite():
        raise ValueError("borrow amount ⛔ 非有限数（NaN/Infinity）")
    if amount <= 0:
        raise ValueError("borrow amount ⛔ ≤ 0")
    total = state.loan_principal + amount
    if total > BORROW_LIMIT:
        raise ValueError(f"borrow ⛔ 累计额度超上限（{total} > {BORROW_LIMIT}——D97）")
    return replace_state(state, cash=state.cash + amount, loan_principal=total)


def apply_repay(state: AccountState, amount) -> AccountState:
    """还款：利息优先（两融惯例——先还应计利息再还本金）；实际还款额 = min(amount, 总负债, cash)
    （⛔ cash 不透支、⛔ 超额还款 cap——显式 min 语义非 raise——还款上限即负债）。
    B233/AP-02：⛔ 非有限（NaN/Infinity）raise——NaN min 比较抛
    InvalidOperation 逃 except ValueError 即断连（AP-03 簇）；Infinity 有序
    真穿透 ≤ 0 闸直达 min——is_finite 前置归一 400（NC-14 收口）。"""
    amount = Decimal(str(amount))
    if not amount.is_finite():
        raise ValueError("repay amount ⛔ 非有限数（NaN/Infinity）")
    if amount <= 0:
        raise ValueError("repay amount ⛔ ≤ 0")
    total_debt = state.loan_interest_accrued + state.loan_principal
    actual = min(amount, total_debt, state.cash)
    pay_int = min(actual, state.loan_interest_accrued)
    pay_prin = actual - pay_int
    return replace_state(state, cash=state.cash - actual,
                         loan_interest_accrued=state.loan_interest_accrued - pay_int,
                         loan_principal=state.loan_principal - pay_prin)


def accrue_interest(state: AccountState, daily_rate: Decimal = DAILY_RATE) -> AccountState:
    """单利计提（D97 定案——只对本金）：interest_accrued += principal × daily_rate。
    ⛔ 复利（应计利息不计息）；日息按 money() 精度。"""
    acc = state.loan_interest_accrued + money(state.loan_principal * daily_rate)
    return replace_state(state, loan_interest_accrued=acc)


def margin_ratio(state: AccountState) -> Decimal | None:
    """保证金比例 = nav()/(本金+应计)——nav() = cash + Σ qty×last_price（成本估兜底）。
    负债 0 ⇒ None（无贷款不触发强平——⛔ 伪 0 比例）。"""
    debt = state.loan_principal + state.loan_interest_accrued
    if debt <= 0:
        return None
    return money(state.nav() / debt)


def check_margin_call(state: AccountState) -> bool:
    """强平检查（D97 定案：margin_ratio < 0.30）——负债 0 恒 False；⛔ 执行强平（二期结算面）。"""
    r = margin_ratio(state)
    return r is not None and r < MARGIN_CALL_RATIO


def replace_state(state: AccountState, **kw) -> AccountState:
    """dataclasses.replace 薄封装（本模块统一入口——⛔ 直接构造 AccountState）。"""
    from dataclasses import replace
    return replace(state, **kw)