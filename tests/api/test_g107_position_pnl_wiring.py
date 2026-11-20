# tests/api/test_g107_position_pnl_wiring.py —— G107 持仓盈亏三列接线棘轮（B205/D211 = C15 短期方案①）
# 判据（design_review_b199 C15「玩家不知道自己赚没赚」——nav 会动但无法归因）：
#   ① 两张持仓表头三列字面组在位（交易台/账户页各含「"现价", "市值", "盈亏"」连续字面——×2）；
#   ② 共享 join 构造在位：ensureQuotes + posPnl 定义 + 调用点 ≥2（两张表同源缓存不各拉）；
#   ③ 展示派生标注双处（「展示派生——净值以服务端为准」——twin 卡先例同族，
#     口径诚实纪律：⛔ 前端第二套净值口径冒充权威）；
#   ④ 诚实空值守卫：pn === null ⇒ "—" 渲染分支 ≥4（行情不可得 ⛔ 假价假盈亏）+ 盈亏 NaN 守卫；
#   ⑤ dataQuotes 单点：panels.ts 内 `await api.dataQuotes()` 直调仅剩 ensureQuotes 一处
#     （B205 前交易台自持一份——并入缓存后防两处漂移）；
#   ⑥ 消费路径全喂缓存：`await ensureQuotes()` ≥3（renderTrade/renderSide/renderAccount
#     ——B205 UI 目检咬出：原 renderAccount/renderSide 不喂 ⇒ ⟳-账户页/买入回执后
#     三列恒「—」，D211① join 单源原则的缺口收口）。
# 变异候选：任一表删三列 ⇒ ①红；标注删 ⇒ ③红；null 分支改 0 ⇒ ④红；缓存旁路直调 ⇒ ⑤红；
#   消费路径删喂 ⇒ ⑥红。
from __future__ import annotations

from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def _src() -> str:
    """B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读（夹逼/计数语义保持）。"""
    return "\n".join(
        (_SRC_DIR / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )


def test_g107_1_three_columns_both_tables() -> None:
    s = _src()
    n = s.count('"现价", "市值", "盈亏"')
    assert n == 2, f"三列表头应双表在位，实际 {n}"


def test_g107_2_shared_join_construct() -> None:
    s = _src()
    assert "async function ensureQuotes(" in s
    assert "function posPnl(" in s
    assert s.count("posPnl(p)") >= 2


def test_g107_3_display_derived_note() -> None:
    s = _src()
    n = s.count("展示派生——净值以服务端为准")
    assert n >= 2, f"口径标注双处缺位：{n}"


def test_g107_4_null_honest_branches() -> None:
    s = _src()
    n = s.count('pn === null ? "—"')
    assert n >= 4, f"现价/市值两列 null 分支各两张表应 ≥4：{n}"
    assert "pn !== null && Number.isFinite(pn.pnl)" in s  # 盈亏列 NaN 守卫


def test_g107_5_dataQuotes_single_point() -> None:
    s = _src()
    assert s.count("await api.dataQuotes()") == 1, "dataQuotes 应仅 ensureQuotes 一处直调"


def test_g107_6_all_consumer_paths_feed_cache() -> None:
    s = _src()
    n = s.count("await ensureQuotes()")
    assert n >= 3, f"消费路径喂缓存应 ≥3（renderTrade/renderSide/renderAccount）：{n}"
