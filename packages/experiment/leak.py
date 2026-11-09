# 泄漏静态检查器（G039；D32；docs/07 §6.1 定形）。
# Python ast 扫描（⛔ eval/执行用户源码）；规则集 MVP 子集 R1–R4：
#   R1 FUTURE_SHIFT      shift(-k)（k>0 数字面量，含 periods= 关键词）
#   R2 CENTERED_ROLLING  rolling(center=True)
#   R3 LEAD_CALL         lead( 调用
#   R4 FULL_SAMPLE_FIT   fit/fit_transform 首参表达式串不含 train/valid/test/tr/training/
#                        val/oos/is_ 标记且无切片/下标（启发式 ⛔ 穷举宣称，T1 DSL 层扩充）
# 前视成交 ⛔ 静态层判定（D24 运行时结构杜绝 + D25 变异臂）⇒ G039 该模式反例 = runner 可见性臂。
import ast
from dataclasses import dataclass

_FIT_ARG_EXCLUDE = ("train", "valid", "test", "_tr", "training", "val_", "oos", "is_")


@dataclass(frozen=True)
class Finding:
    rule: str
    line: int
    snippet: str


def _call_name(node: ast.Call) -> str:
    try:
        return ast.unparse(node.func)
    except Exception:
        return ""


def _is_negative_const(node) -> bool:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and node.value < 0:
        return True
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) \
            and isinstance(node.operand, ast.Constant) \
            and isinstance(node.operand.value, (int, float)) and node.operand.value > 0:
        return True
    return False


def leak_check(source: str) -> list[Finding]:
    findings: list[Finding] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        # R1 shift(-k)
        if name.split(".")[-1] == "shift":
            neg = any(_is_negative_const(a) for a in node.args) or any(
                kw.arg in ("periods", "n") and _is_negative_const(kw.value)
                for kw in node.keywords)
            if neg:
                findings.append(Finding("FUTURE_SHIFT", node.lineno, name))
        # R2 rolling(center=True)
        if name.split(".")[-1] == "rolling" and any(
                kw.arg == "center" and isinstance(kw.value, ast.Constant)
                and kw.value.value is True for kw in node.keywords):
            findings.append(Finding("CENTERED_ROLLING", node.lineno, name))
        # R3 lead(
        if name == "lead" or name.endswith(".lead"):
            findings.append(Finding("LEAD_CALL", node.lineno, name))
        # R4 全样本 fit 启发式（按首参数据表达式判定，D32）
        if name.split(".")[-1] in ("fit", "fit_transform") and node.args:
            arg = ast.unparse(node.args[0]) if hasattr(ast, "unparse") else ""
            low = arg.lower()
            if arg and not any(m in low for m in _FIT_ARG_EXCLUDE) \
                    and "[" not in arg and "." not in arg.split("(")[0]:
                findings.append(Finding("FULL_SAMPLE_FIT", node.lineno, arg))
    return findings