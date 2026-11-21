# tests/api/test_g151_ap07_advance_margin_monitoring.py —— G151 AP-07
# 杠杆监控 advance 面收口（B249/D255）。判据：卷 04 AP-07 计提游标根已随
# B243/D249/G145 修（accrue_interest_days as_of 游标——flat 旧形生产面退场）；
# B243 账本残余注记「AP-07 杠杆无监控〔卷 11 同簇〕」审计定位 = advance 响应
# 零贷款监控键——监控职权 Inventory：settle 面（D98 检查 check_margin_call
# :717 + D104 强平执行 liquidation）/account 面（D106 margin_ratio 权威
# :1342）/FE 危险卡（panels-trade renderSide + panels-me——0.3 镜像常量）
# 均在位，唯 advance（玩家主行动回执）无监控面。修法（D255）：advance 主
# 分支 + 同日 no-op 分支（B234）响应 additive margin_call/margin_ratio 键
# （kernel 单源 check_margin_call/margin_ratio——警告面 ⛔ 强平执行：D97/D104
# 强平职权 = settle 设计不变更）+ FE 推进时刻警告 toast（panels-trade adv——
# 被动危险卡外补主动报警）+ no-op 分支 G142 漏随动补刀（B234 分支先于 B240
# 落地——debt/equity NC-04 键漏加）。
# ① e2e 主分支：深亏杠杆态（白盒 seed——cash 15 万/本金 90 万/应计 5 千）
#   ⇒ advance margin_call=true + margin_ratio 精确值（money 单源对拍）+
#   < 0.30 强平线 + debt/equity 联动。
# ② e2e 无负债边界：fresh 账户 advance ⇒ margin_call=false + margin_ratio
#   =null（负债 0 ⇒ None ⛔ 伪 0 比例——loan.margin_ratio 语义双端点一致）。
# ③ 源码锚：advance 双分支计算/键/导入在场 ×2 + 顺序（空头强平 → 监控 →
#   存账——当日最诚实现值）+ ⛔ advance 面贷款强平执行（apply_repay/
#   liquidation not-in advance 段——职权分工锚）。
# ④ settle 职权维持锚：check_margin_call 接线 + liquidation 强平执行 +
#   卖券还款 apply_repay 在场维持（D98/D104 设计不变更）+ kernel 语义锚。
# ⑤ FE 锚：types.ts additive 键 + panels-trade adv() 警告 toast 块 +
#   0.3 镜像常量 + ⛔ FE 重算（check_margin_call not-in FE）。
# ⑥ e2e no-op 分支（B234）：同日重入响应同款监控键 + /account 对拍同源
#   （D106 权威不漂移）+ no-op 分支 debt/equity 补键。
# 变异候选：主分支 check 接线撤（_mc=False/_mr=None）⇒ ①红；no-op 分支键
# 退场 ⇒ ⑥红；主分支恒 True（_mc=True）⇒ ②红（伪报警防线）。
import datetime as dt
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from dataclasses import replace as _replace
from decimal import Decimal as D
from pathlib import Path

import pytest

import api.server as srv_mod
from api.server import make_server

SECRET = "witness-secret-D255"
_ROOT = Path(__file__).resolve().parents[2]
SRC = Path(srv_mod.__file__).read_text(encoding="utf-8")
K_LOAN = Path(__import__("kernel.loan", fromlist=["loan"]).__file__).read_text(
    encoding="utf-8")
_FE_TRADE = (_ROOT / "apps/web/src/panels-trade.ts").read_text(encoding="utf-8")
_FE_TYPES = (_ROOT / "apps/web/src/types.ts").read_text(encoding="utf-8")
_FE_UI = (_ROOT / "apps/web/src/ui.ts").read_text(encoding="utf-8")


def _seg(start_marker: str, end_marker: str) -> str:
    """源码段截取（G145 源码锚同族）。"""
    i = SRC.index(start_marker)
    return SRC[i:SRC.index(end_marker, i)]


def _has_code(seg: str, needle: str) -> bool:
    """代码行含串判（注释行 ⛔ 计——G144 文本锚教训）。"""
    return any(needle in ln and not ln.strip().startswith("#")
               for ln in seg.splitlines())


def _code_index(seg: str, needle: str) -> int:
    """代码行含串首现偏移（全段无 ⇒ -1）。"""
    off = 0
    for ln in seg.splitlines():
        if needle in ln and not ln.strip().startswith("#"):
            return off + ln.index(needle)
        off += len(ln) + 1
    return -1


def _live_store(tmp_path):
    """LIVE 盘只读数据源（G145 同款）：3000001/3000002 × 3 ts。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    px = {"3000001": [10.0, 11.0, 12.0], "3000002": [20.0, 23.0, 25.0]}
    tss = ["2026-01-05", "2026-01-06", "2026-01-07"]
    rows = []
    for sym, closes in sorted(px.items()):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)),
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
    db = tmp_path / "g151.db"
    srv_ = make_server(probes_root=tmp_path, db_path=db,
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}", db, tmp_path
    srv_.shutdown()


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"})
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url, secret=SECRET):
    req = urllib.request.Request(url)
    if secret is not None:
        req.add_header("X-Server-Secret", secret)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _register_join(url, pid, name, sid="S2026Q1"):
    assert _post(url + "/player/register",
                 {"player_id": pid, "display_name": name})[0] == 200
    assert _post(url + f"/season/{sid}/join", {"player_id": pid})[0] == 200


def _seed_leveraged_losin(db, pid="alice"):
    """白盒 seed 深亏杠杆态（AP-07 监控伤形）：cash 15 万 + 本金 90 万 +
    应计 5 千（debt 90.5 万——nav 15 万 ⇒ ratio ≈ 0.17 < 0.30 强平线）。
    游标 '' ⛔ 假窗（advance 计息 skip——debt 稳定可断言）；游戏日 01-06
    （同日 no-op 臂 ⑥ 可达）。"""
    con = sqlite3.connect(str(db))
    st = srv_mod._load_account(con, "S2026Q1", pid)
    st = _replace(st, cash=D("150000"), loan_principal=D("900000"),
                  loan_interest_accrued=D("5000"),
                  loan_interest_last_date="", last_trade_date="2026-01-06")
    srv_mod._save_account(con, "S2026Q1", st, pid)
    con.commit()
    con.close()
    return st


def test_g151_01_advance_margin_monitoring_e2e(srv):
    """① e2e 主分支：深亏杠杆态 ⇒ advance 响应 margin_call=true +
    margin_ratio 精确值（money 单源对拍）+ < 0.30 强平线 + debt/equity
    联动（NC-04 键共存 additive）。"""
    from kernel.types import money
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    _seed_leveraged_losin(db)
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200
    assert adv["margin_call"] is True                    # D255/AP-07 监控键
    expected_ratio = str(money(D("150000") / D("905000")))
    assert adv["margin_ratio"] == expected_ratio         # money 单源对拍（wire == kernel）
    assert D(adv["margin_ratio"]) < D("0.30")            # 强平线内（MARGIN_CALL_RATIO D97）
    assert D(adv["debt"]) == D("905000")                 # 游标 '' ⇒ 计息 skip——debt 稳定
    assert D(adv["equity"]) == D("-755000")              # NC-04 联动（净值 = nav − 负债）


def test_g151_02_fresh_account_no_false_alarm(srv):
    """② e2e 无负债边界：fresh 账户 advance ⇒ margin_call=false +
    margin_ratio=null（负债 0 ⇒ None ⛔ 伪 0 比例——loan.margin_ratio 语义
    双端点一致：/account 同值）。"""
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-07", "player_id": "alice"})
    assert code == 200
    assert adv["margin_call"] is False                   # 无贷款 ⛔ 伪报警
    assert adv["margin_ratio"] is None                   # 负债 0 ⇒ None（⛔ "0"）
    code, acct = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200
    assert acct["margin_ratio"] is None                  # D106 双端点同语义


def test_g151_03_source_anchors_advance_dual_branch_no_liquidation():
    """③ 源码锚：advance 双分支计算/键/导入在场 ×2 + 顺序（空头强平 →
    监控 → 存账——当日撮合/强平后最诚实现值）+ ⛔ advance 面贷款强平执行
    （apply_repay/liquidation not-in——职权分工：advance 警告 / settle 执行）。"""
    adv = _seg("# D104 二期：时间推进端点",
               'if len(parts) == 3 and parts[0] == "season" and parts[2] == "backtest":')
    # 双分支计算 + 导入 + 键（主分支 + 同日 no-op 分支 ×2）
    assert adv.count("from kernel.loan import check_margin_call, margin_ratio") == 2
    assert adv.count("_mc = check_margin_call(st)") == 2
    assert adv.count("_mr = margin_ratio(st)") == 2
    assert adv.count('"margin_call": _mc,') == 2
    assert adv.count('"margin_ratio": str(_mr) if _mr is not None else None,') == 2
    # 顺序锚（主分支子段——no-op 分支在前首现干扰）：空头强平 → 监控计算 →
    # 存账（当日最诚实现值）
    main = adv[adv.index("# D158：自动强平空头"):]
    k_liq = _code_index(main, "st, liquidations = _maybe_liquidate_shorts(")
    k_mc = _code_index(main, "_mc = check_margin_call(st)")
    k_save = _code_index(main, "_save_account(con, sid, st, pid)")
    assert -1 not in (k_liq, k_mc, k_save)
    assert k_liq < k_mc < k_save
    # ⛔ advance 面贷款强平执行：apply_repay/liquidation 构造 not-in
    # （空头强平 _maybe_liquidate_shorts ≠ 贷款强平面——职权分工锚）
    assert not _has_code(adv, "apply_repay(")
    assert not _has_code(adv, "liquidation = {")
    # 同日 no-op 分支（B234）：D255 监控键 + G142 漏随动补刀 debt/equity
    noop = _seg("# B234/MK-05（D240/V-01）：同日重入 no-op",
                "# D184（B173 游戏系统续期序四）：市场事件覆写面")
    assert _has_code(noop, '"debt": str(st.debt()),')
    assert _has_code(noop, '"equity": str(st.equity()),')
    assert _has_code(noop, '"margin_call": _mc,')
    assert _has_code(noop, '"margin_ratio": str(_mr) if _mr is not None else None,')
    # 主分支响应键（G142 键共存）
    assert _has_code(adv, '"debt": str(st.debt()),')
    assert _has_code(adv, '"equity": str(st.equity()),')


def test_g151_04_settle_jurisdiction_anchors():
    """④ settle 职权维持锚：check_margin_call 接线（D98）+ liquidation
    强平执行（D104）+ 卖券还款 apply_repay 在场维持——B249 ⛔ 触碰 settle
    设计面（advance 警告 / settle 执行职权分工的双侧钉）。"""
    stl = _seg("def _settle_account", "def _tier_for")
    assert _has_code(stl, "margin_call = check_margin_call(st2)")   # D98 检查接线
    assert _has_code(stl, 'liquidation = {"triggered": True, "sold": sold,')   # D104 执行
    assert _has_code(stl, "st3 = apply_repay(st3, proceeds)")       # 卖券还款专项
    # kernel 语义锚：强平线 0.30 + 负债 0 恒 False（⛔ 伪比例触发）
    assert "MARGIN_CALL_RATIO = Decimal(\"0.30\")" in K_LOAN
    assert "return r is not None and r < MARGIN_CALL_RATIO" in K_LOAN


def test_g151_05_fe_anchors_types_and_warning_toast():
    """⑤ FE 锚：types.ts TradeResult additive 键 + panels-trade adv()
    警告 toast 块（服务端权威 margin_call 消费）+ 0.3 镜像常量 + ⛔ FE
    重算（check_margin_call not-in FE——纯消费服务端布尔）。"""
    # types.ts additive 键（TradeResult 接口内）
    assert "margin_call?: boolean;" in _FE_TYPES
    assert "margin_ratio?: string | null;" in _FE_TYPES
    # panels-trade adv() 警告块：消费服务端 margin_call + 强平文案
    assert "if (r.margin_call) {" in _FE_TRADE
    assert "settle 将自动强平" in _FE_TRADE               # 危险卡同款文案语义
    assert "MARGIN_CALL_RATIO_FRONTEND" in _FE_TRADE       # 0.3 镜像常量引用
    # ui.ts 镜像常量值（服务端 0.30 同值——B2 常量镜像纪律）
    assert "MARGIN_CALL_RATIO_FRONTEND = 0.3" in _FE_UI
    # ⛔ FE 重算：kernel 强平判定 not-in FE（服务端权威）
    assert "check_margin_call" not in _FE_TRADE
    assert "check_margin_call" not in _FE_UI


def test_g151_06_noop_branch_e2e_and_account_parity(srv):
    """⑥ e2e no-op 分支（B234 同日重入）：响应同款监控键（margin_call/
    margin_ratio）+ no-op 分支 debt/equity 补键 + /account 对拍同源
    （D106 权威不漂移——双端点同值）。"""
    from kernel.types import money
    url, db, _ = srv
    _register_join(url, "alice", "Alice")
    _seed_leveraged_losin(db)
    # 同日重入（trade_date == 游戏日 01-06）⇒ B234 no-op 分支
    code, adv = _post(url + "/season/S2026Q1/trade/advance",
                      {"trade_date": "2026-01-06", "player_id": "alice"})
    assert code == 200
    assert adv["fills"] == [] and adv["bots"] == []      # no-op 形维持
    assert adv["margin_call"] is True                    # D255 同款监控键
    expected_ratio = str(money(D("150000") / D("905000")))
    assert adv["margin_ratio"] == expected_ratio
    assert adv["debt"] is not None and adv["equity"] is not None   # G142 漏随动补刀键
    assert D(adv["debt"]) == D("905000")
    # /account 对拍同源（D106 权威——双端点同值 ⛔ 漂移）
    code, acct = _get(url + "/season/S2026Q1/account/alice")
    assert code == 200
    assert acct["margin_ratio"] == adv["margin_ratio"]
