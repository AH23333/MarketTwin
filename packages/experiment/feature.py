# 特征注册器（G040；D33）：注册口跑 leak_check——注入未来信息 ⇒ 注册被拒。
# known_at ⛔ 非 't'（当根可用特征必须当根可知，⛔ t+k 特征混进当根）。
# registry = 服务端 dict（MVP，服务端权威）；⛔ eval/执行 source（只 AST 扫描）。
from dataclasses import dataclass

from .leak import leak_check

FUTURE_RULES = frozenset({"FUTURE_SHIFT", "CENTERED_ROLLING", "LEAD_CALL",
                          "FULL_SAMPLE_FIT"})


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    known_at: str          # 't'（当根收盘后可知）
    source: str            # 计算表达式/函数源码（AST 扫描面）


class FeatureRegistry:
    def __init__(self):
        self._specs: dict[str, FeatureSpec] = {}

    def register(self, spec: FeatureSpec) -> FeatureSpec:
        if spec.known_at != "t":
            raise ValueError(
                f"特征 {spec.name} known_at={spec.known_at!r} ⛔——当根可用特征必须 "
                f"known_at='t'（D33/docs/07 §6.1）")
        hits = [f for f in leak_check(spec.source) if f.rule in FUTURE_RULES]
        if hits:
            detail = ", ".join(f"{h.rule}@L{h.line}" for h in hits)
            raise ValueError(
                f"特征 {spec.name} ⛔ 注入未来信息，注册被拒：{detail}（G040）")
        self._specs[spec.name] = spec
        return spec

    def get(self, name: str) -> FeatureSpec:
        return self._specs[name]

    def names(self) -> list[str]:
        return sorted(self._specs)