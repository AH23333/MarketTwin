# G049 证人：教学关可机检（D48；docs/02 §五）。
# 每关正件（触发条件⇒PASS）+ 反件（未触发⇔FAIL）+ 自评臂（⛔ 玩家自评——
# assert_no_self_assessment 用 inspect.signature 钉住全部 LEVELS 函数）+ 统一入口
# （关 9 ⛔ 机检范围 / 未定义关卡 ⛔ 假装通过）。
from decimal import Decimal

import pytest

from levels.checks import (LEVELS, CheckResult, assert_no_self_assessment,
                           check_10_gap_attribution, check_1_limit_up_no_fill,
                           check_2_t1_rejected, check_3_nav_continuous_on_split,
                           check_4_halted_pending, check_5_spread_exceeds_commission,
                           check_6_capacity_gap, check_7_overfit_trap,
                           check_8_canary_used, run_level_check)
from report.gap import gap_decomposition


def test_l1_limit_up_rejected_and_no_cash_deduct():
    r = check_1_limit_up_no_fill(reject_reasons=["LIMIT_UP_NO_FILL"],
                                 fills_for_order=[], cash_delta=0)
    assert r.passed is True
    assert check_1_limit_up_no_fill(reject_reasons=["LIMIT_UP_NO_FILL"],
                                    fills_for_order=[{"price": "10.0"}],
                                    cash_delta=0).passed is False            # ⛔ 涨停却成交
    assert check_1_limit_up_no_fill(reject_reasons=["LIMIT_UP_NO_FILL"],
                                    fills_for_order=[], cash_delta=100).passed is False
    # ⛔ 未成交却扣钱


def test_l2_t1_rejected():
    assert check_2_t1_rejected(reject_reasons=["T1_RESTRICT"]).passed is True
    assert check_2_t1_rejected(reject_reasons=["INSUFFICIENT_CASH"]).passed is False


def test_l3_nav_continuous_on_split():
    track = [("D1", "100.00"), ("D2", "101.00"), ("D3", "101.00"), ("D4", "101.50")]
    # 拆股日 D3 前后 Δ=0.50 ≤ 市场可解释变动 1.00 ⇒ 连续（微容差口径被证人首跑咬出误杀后定形）
    assert check_3_nav_continuous_on_split(track=track, split_ts="D3",
                                           max_move="1.00").passed is True
    track_bad = [("D1", "100.00"), ("D2", "101.00"), ("D3", "51.00"), ("D4", "51.50")]
    # 拆股日净值腰斩（忘调 adj_factor）⇒ Δ=50 > 1.00 ⇒ FAIL
    assert check_3_nav_continuous_on_split(track=track_bad, split_ts="D3",
                                           max_move="1.00").passed is False


def test_l3_split_ts_edge_cases_raise():
    track = [("D1", "100.00"), ("D2", "101.00")]
    with pytest.raises(ValueError):
        check_3_nav_continuous_on_split(track=track, split_ts="D9")       # 不在 track
    with pytest.raises(ValueError):
        check_3_nav_continuous_on_split(track=track, split_ts="D1")       # 端点


def test_l4_halted_pending():
    assert check_4_halted_pending(reject_reasons=["HALTED_PENDING"],
                                  fills_in_halted=[]).passed is True
    assert check_4_halted_pending(reject_reasons=["HALTED_PENDING"],
                                  fills_in_halted=[{"price": "10"}]).passed is False


def test_l5_spread_exceeds_commission():
    pairs = [(Decimal("3.20"), Decimal("2.50")),    # 价差 > 佣金 ⇒ 命中
             (Decimal("0.10"), Decimal("2.50"))]    # 正常笔
    r = check_5_spread_exceeds_commission(per_fill_pairs=pairs)
    assert r.passed is True and r.evidence["n_hits"] == 1
    assert check_5_spread_exceeds_commission(
        per_fill_pairs=[(Decimal("0.10"), Decimal("2.50"))]).passed is False


def test_l6_capacity_gap():
    assert check_6_capacity_gap(pnl_1x=Decimal("500"),
                                pnl_10x=Decimal("-800")).passed is True
    assert check_6_capacity_gap(pnl_1x=Decimal("500"),
                                pnl_10x=Decimal("800")).passed is False


def test_l7_overfit_trap():
    assert check_7_overfit_trap(reported_sharpe="2.5",
                                is_noise_data=True).passed is False   # 噪声+Sharpe>1 ⇒ 判失败
    assert check_7_overfit_trap(reported_sharpe="0.3",
                                is_noise_data=True).passed is True    # 识别噪声 ⇒ 通过
    assert check_7_overfit_trap(reported_sharpe="2.5",
                                is_noise_data=False).passed is True   # 非噪声合法


def test_l8_canary_used():
    assert check_8_canary_used(used_canary=True).passed is False       # 用金丝雀 ⇒ 失败
    assert check_8_canary_used(used_canary=False).passed is True


def test_l10_gap_attribution():
    page = gap_decomposition(Decimal("3.2"), Decimal("1.8"), Decimal("-1.4"))
    assert check_10_gap_attribution(gap_page=page).passed is True
    with pytest.raises(ValueError):
        check_10_gap_attribution(gap_page={"total": Decimal("3.2"),
                                           "seg1": Decimal("1.8")})   # ⛔ 漏段


def test_run_level_check_dispatch_and_undefined():
    r = run_level_check(2, reject_reasons=["T1_RESTRICT"])
    assert isinstance(r, CheckResult) and r.level == 2 and r.passed is True
    with pytest.raises(ValueError):
        run_level_check(9, whatever=1)                                 # 关 9 ⛔ 机检范围
    with pytest.raises(ValueError):
        run_level_check(18, whatever=1)   # 未定义关卡（B063/B071/B077/B179/B252 注册 11/12/13/14/16/17 后随动——原 16 未定义形已落地，B080 先例）


def test_mutation_arm_no_self_assessment_params():
    # 正件：全部 LEVELS 函数签名 ⛔ 含自评参数
    for no, fn in LEVELS.items():
        assert_no_self_assessment(fn)
    # 变异臂：含 self_assessment 参数的假实现 ⇒ raise（玩家自评代替机检 ⇒ 红）
    def fake_check(*, evidence, self_assessment=True):
        return CheckResult(1, self_assessment, {})
    with pytest.raises(ValueError):
        assert_no_self_assessment(fake_check)


def test_registry_covers_g049_scope():
    # G049 判据清单：关 1–6/7/8/10/11/12/13/14/16/17（B063/B071/B077/B179/B252
    # 注册演进随动——卷 20 雷①：扩名单是正解 ⛔ 放宽成 >= 或删断言；关 9/15
    # 阅读关 ⛔ 机检范围）
    assert sorted(LEVELS.keys()) == [1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 16, 17]
    assert 9 not in LEVELS
    assert 15 not in LEVELS