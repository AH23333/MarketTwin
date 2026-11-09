# G040 证人：特征点时——注入未来信息 ⇒ 注册被拒（D33）。
# 正件：当根可知特征注册成功；变异臂：四类未来形态（shift(-1)/center/lead/全样本归一化）
# 与 known_at='t+1' 各自 raise——「全样本归一化放行」即红。
import pytest

from experiment.feature import FeatureRegistry, FeatureSpec

OK_SRC = "ma5 = close.rolling(5).mean()"
FUT_SHIFT = "x = close.shift(-1)"
FUT_CENTER = "m = close.rolling(20, center=True).mean()"
FUT_LEAD = "x = lead(close, 1)"
FUT_FULLFIT = "sc = StandardScaler().fit(X)\nXs = sc.transform(X)"


def test_ok_feature_registered():
    reg = FeatureRegistry()
    spec = reg.register(FeatureSpec(name="ma5", known_at="t", source=OK_SRC))
    assert reg.get("ma5") is spec
    assert reg.names() == ["ma5"]


@pytest.mark.parametrize("src", [FUT_SHIFT, FUT_CENTER, FUT_LEAD, FUT_FULLFIT])
def test_mutation_arm_future_info_rejected(src):
    reg = FeatureRegistry()
    with pytest.raises(ValueError):
        reg.register(FeatureSpec(name="bad", known_at="t", source=src))
    assert reg.names() == []          # ⛔ 半注册状态残留


def test_known_at_future_rejected():
    reg = FeatureRegistry()
    with pytest.raises(ValueError):
        reg.register(FeatureSpec(name="next_open", known_at="t+1", source=OK_SRC))