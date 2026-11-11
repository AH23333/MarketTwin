# G051 证人：宇宙板别分层（O8/E020）。判据主人 = work/05。
# 正件：默认配额全命中（沪主 150/深主 90/创业 40/科创 20）+ 板内保序 + 保底 1
#（E020 创业板 0 只教训）+ 板库存不足取全板（⛔ 凑数）+ 保底超预算从最大板削减 +
# 未知编码进 unknown_codes ⛔ 静默混入宇宙。
# 变异臂：空列表必红（⛔ 假装分层成功，K013 同族）/ total<板数必红 / 配额合计超 total 必红
# / B 股编码必拒。
import pytest

from data.universe import DEFAULT_QUOTAS, board_of, layered_universe


def _mk_market(n_hu=1700, n_shen=1500, n_cy=1300, n_kc=580):
    codes = [f"60{i:04d}" for i in range(n_hu)]
    codes += [f"00{i:04d}" for i in range(n_shen)]
    codes += [f"30{i:04d}" for i in range(n_cy)]
    codes += [f"688{i:03d}" for i in range(n_kc)]
    return codes


def test_default_quotas_hit():
    u = layered_universe(_mk_market(), 300)
    assert u["picked_total"] == 300
    assert {b: len(v) for b, v in u["by_board"].items()} == DEFAULT_QUOTAS
    assert u["universe"] == sorted(u["universe"])
    for v in u["by_board"].values():
        assert v == sorted(v)


def test_e020_thin_boards_nonzero():
    # E020 实据：v1 = code 序前 300 创业板 0 只/科创 9 只 ⇒ 分层后 40/20（真空终结）
    u = layered_universe(_mk_market(), 300)
    assert len(u["by_board"]["创业板"]) == 40
    assert len(u["by_board"]["科创板"]) == 20


def test_thin_stock_takes_all_no_padding():
    u = layered_universe(_mk_market(n_cy=5), 300)
    assert len(u["by_board"]["创业板"]) == 5
    assert u["picked_total"] == 265


def test_floor_one_when_quota_zero():
    u = layered_universe(_mk_market(), 300,
                         quotas={"沪主": 300, "深主": 0, "创业板": 0, "科创板": 0})
    assert (len(u["by_board"]["深主"]), len(u["by_board"]["创业板"]),
            len(u["by_board"]["科创板"])) == (1, 1, 1)


def test_floor_overflow_trimmed_from_largest_board():
    # 保底超预算（300+1+1+1）⇒ 从最大板削减 3（保底优先于预算，⛔ 板别真空）
    u = layered_universe(_mk_market(), 300,
                         quotas={"沪主": 300, "深主": 0, "创业板": 0, "科创板": 0})
    assert u["picked_total"] == 300
    assert len(u["by_board"]["沪主"]) == 297


def test_unknown_codes_visible_not_in_universe():
    u = layered_universe(_mk_market() + ["900001", "830001"], 300)
    assert "900001" in u["unknown_codes"] and "900001" not in u["universe"]
    assert "830001" in u["unknown_codes"]


def test_d114_bjb_board_of_recognized():
    """D114：board_of 北交所识别（83x/43x/920xxx → 「北交所」——一期识别语义：
    DEFAULT_QUOTAS ⛔ 不动——layered_universe 走 unknown 归档（外部行为零变化——
    既有用例 830001 进 unknown_codes 零随动实证）——数据拉取留二期；
    B 股 900x 仍 raise（⛔ 本宇宙语义不变）。"""
    import pytest
    from data.universe import board_of
    assert board_of("830001") == "北交所"
    assert board_of("430047") == "北交所"
    assert board_of("920001") == "北交所"
    with pytest.raises(ValueError):
        board_of("900001")                                  # B 股 ⛔ 本宇宙（语义不变）


def test_mutation_arm_empty_codes_red():
    with pytest.raises(ValueError):
        layered_universe([], 300)          # ⛔ 空宇宙假装分层成功（K013 同族）


def test_mutation_arm_total_lt_boards_red():
    with pytest.raises(ValueError):
        layered_universe(_mk_market(), 3)


def test_mutation_arm_quota_sum_over_total_red():
    with pytest.raises(ValueError):
        layered_universe(_mk_market(), 300,
                         quotas={"沪主": 200, "深主": 200, "创业板": 0, "科创板": 0})


def test_b_share_rejected():
    with pytest.raises(ValueError):
        board_of("900001")                 # B 股 ⛔ 本宇宙

def test_302_segment_is_chinext():
    # B015 真水发现：302132 在全市场列表在册 ⇒ 创业板 302 新编码段（⛔ 302 真空重演 E020 同族）
    assert board_of("302132") == "创业板"
    u = layered_universe(["302132", "300001", "600000", "000001", "688001"], 300)
    assert "302132" in u["by_board"]["创业板"]
    assert u["unknown_codes"] == []