# pipelines/teaching_demo.py —— B037 教学关场景数据层：九关示例 evidence 演示管道（D64）
# 每关「场景 → 机检判定」映射实证（正反例双跑——机检可演示性 = 场景判定映射正确，
# ⛔ passed 必须 True——反例场景 expected_passed=False 是机检正确处置）：
#   关 1 涨停不成交 / 2 T+1 / 3 拆股 NAV / 4 停牌挂起 / 5 价差佣金 / 6 容量 / 7 过拟合 / 8 金丝雀 / 10 落差
#   / 11 舆情前视（D91——B063 二期：news_used 发布时间 > as_of = 前视违规）
#   / 12 贷款强平风险（D99——B071 三期：margin_ratio = nav/debt < 0.30 = 强平报警）
#   （关 9 = 诊断展示 ⛔ 机检范围——run_level_check(9) 应 raise，变异臂实跑捕获）。
# 全函数 assert_no_self_assessment 复验（G049 变异臂主人——⛔ 玩家自评）。
# 构造数据管道（非真水——场景 evidence 为教学示例值）；⛔ 进 pytest（管道形态）；
# 审计 probes/b037-teaching-demo/audit.json（摘要口径）。
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from levels.checks import (LEVELS, assert_no_self_assessment,  # noqa: E402
                           run_level_check)

PROBES = ROOT / "probes" / "b037-teaching-demo"

# (level_no, scenario, evidence, expect_passed)
DEMOS = [
    (1, "limit-up-rejected-clean", dict(reject_reasons=["LIMIT_UP_NO_FILL"],
                                        fills_for_order=[], cash_delta=Decimal("0")), True),
    (1, "limit-up-wrong-fill", dict(reject_reasons=["LIMIT_UP_NO_FILL"],
                                    fills_for_order=[{"px": "11.00"}], cash_delta=Decimal("0")), False),
    (2, "t1-rejected", dict(reject_reasons=["T1_RESTRICT"]), True),
    (2, "t1-missed", dict(reject_reasons=[]), False),
    (3, "split-nav-continuous", dict(track=[("2026-01-05", "10.00"), ("2026-01-06", "10.003"),
                                            ("2026-01-07", "10.005")],
                                     split_ts="2026-01-06", max_move="1.00"), True),
    (3, "split-nav-jump", dict(track=[("2026-01-05", "10.00"), ("2026-01-06", "11.20"),
                                      ("2026-01-07", "11.22")],
                               split_ts="2026-01-06", max_move="1.00"), False),
    (4, "halted-pending", dict(reject_reasons=["HALTED_PENDING"], fills_in_halted=[]), True),
    (4, "halted-filled", dict(reject_reasons=["HALTED_PENDING"],
                              fills_in_halted=[{"px": "5.00"}]), False),
    (5, "spread-dominant", dict(per_fill_pairs=[(Decimal("0.020"), Decimal("0.005"))]), True),
    (5, "spread-negligible", dict(per_fill_pairs=[(Decimal("0.001"), Decimal("0.005"))]), False),
    (6, "capacity-cliff", dict(pnl_1x=Decimal("0.05"), pnl_10x=Decimal("-0.03")), True),
    (6, "capacity-flat", dict(pnl_1x=Decimal("0.05"), pnl_10x=Decimal("0.04")), False),
    (7, "trap-caught", dict(reported_sharpe="3.0", is_noise_data=True, threshold="1.0"), False),
    (7, "real-alpha-clean", dict(reported_sharpe="3.0", is_noise_data=False, threshold="1.0"), True),
    (8, "canary-caught", dict(used_canary=True), False),
    (8, "canary-clean", dict(used_canary=False), True),
    (10, "gap-attributed", dict(gap_page={"total": Decimal("2.8"),
                                          "seg1": Decimal("3.0"),
                                          "seg2": Decimal("-0.2")}), True),
    (10, "gap-broken", dict(gap_page={"total": Decimal("2.9"),
                                      "seg1": Decimal("3.0"),
                                      "seg2": Decimal("-0.2")}), False),
    (11, "sentiment-lookahead-filtered", dict(
        news_used=[{"published": "2026-01-05T10:00:00", "title": "t-day-morning"}],
        as_of="2026-01-05T15:00:00"), True),
    (11, "sentiment-lookahead-violated", dict(
        news_used=[{"published": "2026-01-06T09:00:00", "title": "t+1-morning"}],
        as_of="2026-01-05T15:00:00"), False),
    (12, "loan-margin-healthy", dict(nav="500000", loan_debt="1000000"), True),
    (12, "loan-margin-call-triggered", dict(nav="250000", loan_debt="1000000"), False),
    (13, "trade-cost-healthy", dict(turnover="1000000", costs="1500"), True),
    (13, "trade-cost-drag", dict(turnover="20000", costs="1000"), False),
]


def main() -> dict:
    results, failures = [], []
    for level_no, scenario, evidence, expect in DEMOS:
        r = run_level_check(level_no, **evidence)
        ok = (r.passed == expect)
        if not ok:
            failures.append({"level": level_no, "scenario": scenario,
                             "expect": expect, "got": r.passed})
        results.append({"level": level_no, "scenario": scenario,
                        "expected_passed": expect, "passed": r.passed, "match": ok,
                        "evidence_echo": {k: str(v) for k, v in r.evidence.items()}})

    # 关 9 = 诊断展示 ⛔ 机检范围——run_level_check(9) 应 raise（变异臂实跑捕获）
    l9_raised = False
    try:
        run_level_check(9)
    except ValueError:
        l9_raised = True
    if not l9_raised:
        failures.append({"level": 9, "scenario": "no-check-must-raise",
                         "expect": "raise", "got": "no-raise"})

    # G049 变异臂主人复验：全部机检函数 ⛔ 含玩家自评参数
    self_assess_clean = True
    for no, fn in LEVELS.items():
        try:
            assert_no_self_assessment(fn)
        except ValueError:
            self_assess_clean = False
            failures.append({"level": no, "scenario": "self-assessment-param",
                             "expect": "absent", "got": "present"})

    audit = {"n_scenarios": len(DEMOS), "n_match": sum(1 for r in results if r["match"]),
             "n_failures": len(failures), "level9_raise_caught": l9_raised,
             "self_assessment_clean": self_assess_clean,   # B041 首跑暴露：变量引用错名（键名保留审计口径）
             "levels_covered": sorted({r["level"] for r in results}),
             "results": results,                          # B041/D68：逐场景明细（前端渲染）
             "failures": failures}
    ok = (not failures and l9_raised and self_assess_clean)
    audit["verdict"] = "ALL-SCENARIOS-MATCH" if ok else "MISMATCH"
    PROBES.mkdir(parents=True, exist_ok=True)
    (PROBES / "audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=1))
    return audit


if __name__ == "__main__":
    a = main()
    sys.exit(0 if a["verdict"] == "ALL-SCENARIOS-MATCH" else 1)