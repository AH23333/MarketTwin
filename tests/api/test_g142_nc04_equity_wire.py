# tests/api/test_g142_nc04_equity_wire.py —— G142 NC-04 净值口径统一（B240/D246）
# 判据（zcode 卷 10 NC-04 S2 实锤）：nav() 是资产口径（含借入现金、不减负债）——
# borrow 100 万 ⇒ nav 翻倍 2,000,000 而同屏排行榜 equity=0（两口径）——对照卡/HUD
# 对杠杆玩家虚增 100%（教学任务 3 还主动引导借入加杠杆 ⇒ 引导路径必现）。
# 修法（D246）：kernel AccountState.debt()/equity() 单源（equity = nav − debt）
# + server /account、trade 回执、advance 响应 additive debt/equity
# + FE 展示面统一 equity 口径（对照卡/HUD/回执/我的——leaderboard D174 同源）。
# 六臂：
# ① kernel 白盒：borrow 后 nav 翻倍而 equity 不虚增（NC-04 数学面钉）+ 利息 ⇒ equity 降
# ② /account additive：e2e borrow 100 万 ⇒ nav=200 万/debt=100 万/equity=100 万（绝对值）
# ③ trade 回执 additive：debt/equity 键 + equity == nav − debt（Decimal 对账）
# ④ advance 响应 additive 同款（推进计息后负债随动——关系断言）
# ⑤ FE 展示口径源码锚：equity 消费在场（trade/overview/me/HUD 双段/回执）+ 旧 nav 展示口径退场
# ⑥ 同屏一致性 e2e：注册玩家 borrow ⇒ /account equity == leaderboard equity == 1,000,000
#   （同屏两口径归一——NC-04 核心伤封口）+ mvp ⛔ 列维持
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server
from profiles.cn_a import cn_a_profile

SECRET = "witness-secret-D246"
P = cn_a_profile()

_ROOT = Path(__file__).resolve().parents[2]
_KT = (_ROOT / "packages/kernel/types.py").read_text(encoding="utf-8")
_SRV = (_ROOT / "packages/api/server.py").read_text(encoding="utf-8")
_TRADE = (_ROOT / "apps/web/src/panels-trade.ts").read_text(encoding="utf-8")
_OVERVIEW = (_ROOT / "apps/web/src/panels-overview.ts").read_text(encoding="utf-8")
_ME = (_ROOT / "apps/web/src/panels-me.ts").read_text(encoding="utf-8")
_MAIN = (_ROOT / "apps/web/src/main.ts").read_text(encoding="utf-8")


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14（每日 o=h=l=c）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, day in enumerate(["2026-01-05", "2026-01-06", "2026-01-07",
                             "2026-01-08", "2026-01-09"]):
        c = 10.0 + i
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001",
                         ts=day, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=10000, amount=None,
                         adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g142.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


# ---------------- 六臂 ----------------
def test_g142_1_kernel_equity_whitebox():
    """① kernel 白盒：borrow 100 万 ⇒ nav 翻倍而 equity 不虚增（NC-04 数学面钉）
    + debt 单源 + 利息累加 ⇒ equity 随降 + 无负债 ⇒ equity == nav。"""
    from kernel.types import AccountState
    st0 = AccountState(account_id="acct-t", season_id="S2026Q1")
    assert st0.nav() == D("1000000.00")
    assert st0.debt() == D("0.00")                    # 无负债
    assert st0.equity() == st0.nav()                  # equity == nav（无杠杆恒等）
    st_b = AccountState(account_id="acct-t", season_id="S2026Q1",
                        cash=D("2000000"), loan_principal=D("1000000"))
    assert st_b.nav() == D("2000000.00")              # 案卷实锤面：nav 翻倍
    assert st_b.debt() == D("1000000.00")
    assert st_b.equity() == D("1000000.00")           # NC-04：借入 ⛔ 虚增净值
    st_i = AccountState(account_id="acct-t", season_id="S2026Q1",
                        cash=D("2000000"), loan_principal=D("1000000"),
                        loan_interest_accrued=D("13.70"))
    assert st_i.equity() == D("999986.30")            # 利息 ⇒ equity 随降（单利口径）
    # 源码单源锚：debt/equity 定义在 kernel（D246/NC-04 注释锚）
    assert "D246/NC-04" in _KT and "def debt(self)" in _KT and "def equity(self)" in _KT


def test_g142_2_account_additive_equity(srv):
    """② /account additive：e2e borrow 100 万 ⇒ nav=200 万/debt=100 万/equity=100 万
    ——绝对值断言（借入 ⛔ 虚增——原伤「HUD 净值即时翻倍」服务侧面封口）。"""
    s, _ = _post(srv + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    assert s == 200
    s, acct = _get(srv + "/season/S2026Q1/account")
    assert s == 200
    assert D(acct["nav"]) == D("2000000.00")          # 案卷实锤值（卷 11 复现面）
    assert D(acct["debt"]) == D("1000000.00")
    assert D(acct["equity"]) == D("1000000.00")       # 同屏归一（NC-04 核心断言）
    # server 接线锚：account/trade/advance/leaderboard 四面消费 kernel 单源
    assert '"equity": str(st.equity())' in _SRV
    assert "return nav, debt, st.equity()" in _SRV       # _leaderboard_equity 单源化


def test_g142_3_trade_receipt_additive(srv):
    """③ trade 回执 additive：debt/equity 键在场 + equity == nav − debt（Decimal 对账
    ——回执展示面与 leaderboard 同口径）。"""
    s, _ = _post(srv + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    assert s == 200
    s, r = _post(srv + "/season/S2026Q1/trade/buy",
                 {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    assert s == 200
    assert "debt" in r and "equity" in r
    assert D(r["equity"]) == D(r["nav"]) - D(r["debt"])   # 回执对账（关系恒等）
    assert D(r["debt"]) == D("1000000.00")                # 买入不触动负债


def test_g142_4_advance_response_additive(srv):
    """④ advance 响应 additive：debt/equity 键 + equity == nav − debt（推进计息后
    负债随动——关系断言吃单利 accrue 面）。"""
    s, _ = _post(srv + "/season/S2026Q1/loan/borrow", {"amount": "1000000"})
    assert s == 200
    s, r = _post(srv + "/season/S2026Q1/trade/advance",
                 {"trade_date": "2026-01-08"})
    assert s == 200
    assert "debt" in r and "equity" in r
    assert D(r["equity"]) == D(r["nav"]) - D(r["debt"])
    assert D(r["debt"]) == D("1000000.00")   # advance 不计息（计息面在 settle——D97/D98 接线点——如实钉 ⛔ 假设推进计息）


def test_g142_5_fe_equity_pnl_anchors():
    """⑤ FE 展示口径源码锚：盈亏公式/净值卡/HUD 双段/回执脚注全消费 equity
    + 旧 nav 展示口径退场（对照卡/overview/HUD——NC-04 修面前消费面清单）。"""
    # 盈亏公式（对照卡 trade 首绘 + refreshTwin + overview 对照卡）
    assert "parseFloat(S.acct.equity)" in _TRADE
    assert "parseFloat(acctNow.equity)" in _OVERVIEW
    # 净值 numCard（trade 侧栏 + me 页）
    assert "+S.acct.equity" in _TRADE and "+S.acct.equity" in _ME
    # HUD 双段（long seg + short 万段）
    assert "fmt.money(a.equity)" in _MAIN and "parseFloat(a.equity)" in _MAIN
    # 回执脚注（现金 → 净值）
    assert "fmt.money(r.equity)" in _TRADE
    # 旧 nav 展示口径退场（D246 修面五处 ⛔ 回退）
    assert "parseFloat(S.acct.nav)" not in _TRADE
    assert "parseFloat(a.nav)" not in _MAIN
    assert "parseFloat(acctNow.nav)" not in _OVERVIEW
    assert "+S.acct.nav" not in _TRADE and "+S.acct.nav" not in _ME
    assert "fmt.money(r.nav)" not in _TRADE and "fmt.money(a.nav)" not in _MAIN


def test_g142_6_same_screen_leaderboard_consistency(srv):
    """⑥ 同屏一致性 e2e：注册玩家 borrow 100 万 ⇒ /account equity ==
    leaderboard equity == 1,000,000（同屏两口径归一——NC-04 核心伤「借入 100 万
    nav 翻倍 vs 排行榜 equity=0 同屏」封口）+ mvp ⛔ 列维持（D174）。"""
    assert _post(srv + "/player/register",
                 {"player_id": "g142p1", "display_name": "G142一号"})[0] == 200
    assert _post(srv + "/season/S2026Q1/join",
                 {"player_id": "g142p1"})[0] == 200
    s, _ = _post(srv + "/season/S2026Q1/loan/borrow",
                 {"player_id": "g142p1", "amount": "1000000"})
    assert s == 200
    s, acct = _get(srv + "/season/S2026Q1/account/g142p1")
    assert s == 200
    s, lb = _get(srv + "/season/S2026Q1/leaderboard")
    assert s == 200
    ent = [e for e in lb["entries"] if e["player_id"] == "g142p1"]
    assert len(ent) == 1
    assert D(acct["equity"]) == D(ent[0]["equity"])       # 同屏一致（account vs leaderboard）
    assert D(ent[0]["equity"]) == D("1000000.00")         # 绝对值：借入 ⛔ 虚增（原伤 equity=0% 对比面）
    assert D(ent[0]["nav"]) == D("2000000.00")            # nav 原样（资产口径不動——wire 零漂移）
    assert all(e["player_id"] != "mvp-player" for e in lb["entries"])   # mvp ⛔ 列维持
