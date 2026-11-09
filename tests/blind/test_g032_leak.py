# G032 证人：BLIND 混淆 ⛔ 泄漏（D37/I6；docs/03 §3.3）。
# 正件：obfuscate 输出面 leak_scan 干净（⛔ 原始 symbol/日期）+ reveal 服务端还原逐行相等
# + 同季映射确定性/跨季不同。
# 变异臂：未混淆原始行集过 leak_scan ⇒ 必命中（「映射进响应⇒红」的检测面实证）；
# secret 空/bars 空 ⇒ raise。
import pytest

from blind.obfuscate import leak_scan, obfuscate, rand_id, reveal

SECRET = "server-secret-demo"   # 证人演示 secret（⛔ 真实 secret 进库）


def _bars():
    return [
        {"symbol_id": "600519", "ts": "2026-01-05", "open": 10.0, "close": 10.5,
         "volume": 1000},
        {"symbol_id": "600519", "ts": "2026-01-06", "open": 10.5, "close": 10.6,
         "volume": 1100},
        {"symbol_id": "000001", "ts": "2026-01-05", "open": 20.0, "close": 20.2,
         "volume": 2000},
        {"symbol_id": "000001", "ts": "2026-01-06", "open": 20.2, "close": 20.1,
         "volume": 2100},
    ]


def _orig_symbols():
    return ("600519", "000001")


def _orig_ts():
    return ("2026-01-05", "2026-01-06")


def test_obfuscated_surface_is_clean():
    blind, smap = obfuscate(_bars(), season_id="S1", secret=SECRET)
    assert leak_scan(blind, _orig_symbols(), _orig_ts()) == []       # ⛔ 泄漏 = 干净
    assert all(str(b["ts"]).startswith("B-") for b in blind)
    assert all(b["symbol_id"].startswith("B") for b in blind)


def test_reveal_roundtrip_exact():
    bars = _bars()
    blind, smap = obfuscate(bars, season_id="S1", secret=SECRET)
    back = reveal(blind, smap)
    assert sorted(sorted(r.items()) for r in back) == \
        sorted(sorted(r.items()) for r in bars)                       # 服务端逐行还原


def test_mapping_deterministic_per_season():
    a = rand_id("600519", "S1", SECRET)
    b = rand_id("600519", "S1", SECRET)
    assert a == b                                                     # 同季确定性
    blind1, _ = obfuscate(_bars(), season_id="S1", secret=SECRET)
    blind2, _ = obfuscate(_bars(), season_id="S2", secret=SECRET)
    assert blind1[0]["symbol_id"] != blind2[0]["symbol_id"]           # 跨季不同


def test_mutation_arm_raw_rows_must_be_caught():
    # 「映射进响应⇒红」：未混淆行集过泄漏检测 ⇒ 必命中（检测面会红）
    hits = leak_scan(_bars(), _orig_symbols(), _orig_ts())
    assert "symbol:600519" in hits and "ts:2026-01-05" in hits


def test_mutation_arm_empty_secret_and_bars_raise():
    with pytest.raises(ValueError):
        obfuscate(_bars(), season_id="S1", secret="")
    with pytest.raises(ValueError):
        obfuscate([], season_id="S1", secret=SECRET)