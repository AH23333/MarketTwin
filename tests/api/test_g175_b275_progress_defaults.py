# tests/api/test_g175_b275_progress_defaults.py —— G175
# B275/D279（玩家旅程 UX 走查开面——游客首单跳日断链收口）：走查实锤——交易台
# 缺省信号日 = LIVE max − 1（B183/D191），与游戏进度游标（last_action_date——
# B257/V-02 跳日闸锚）脱节时〔世界只推进到 01-07 而表单填 01-15〕游客首笔
# 买入/推进必 400 跳日拒——「游客直接玩」承诺首步断链（b275 走查 + probe2
# 复现实锤：`下单失败：信号日 2026-01-15 的成交日（2026-01-16）超出游戏进度
# 2026-01-07 的下一交易日 2026-01-08（跳日……）`）。
# 修法（服务端 additive + FE 缺省锚定——语义层跳日闸 ⛔ 改动）：
#   ① /account GET 增 last_action_date（游戏进度游标——'' = 首动作前）+
#      next_trade_day（游标后全市场首个有 bar 交易日——None = 首动作前/前沿外）。
#   ② FE 缺省信号日：游标已起 ⇒ 游标当日（次日成交恰 = 跳日闸放行的最远日）；
#      游标 '' ⇒ LIVE max − 1 原逻辑（首笔全史任选——B257 拍板语义零漂移）。
#      推进缺省日：next_trade_day 权威优先；缺键/前沿外 ⇒ 信号日 + 1 兜底（B187）。
# 判据四臂：① e2e（additive 两键全态 + 缺省导出订单过闸）② server 锚
#   ③ FE 锚（游标锚定 + B183/B187 降级兜底保留）④ js 产物 local 臂（缺场 skip）。
# 变异候选（记录在案 ⛔ 本轮全跑——用户方向令轻过程）：MA server 撤两键出点
#   ⇒ ①红；MB FE 撤 progress 短路（回 LIVE max − 1 直取）⇒ ③红；MC FE 撤
#   next_trade_day 优先（回信号日 + 1 直取）⇒ ③红；MD server 撤跳日闸 ⇒ G159 红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B275"
ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src"
WEB = ROOT / "apps" / "web"
API = ROOT / "packages" / "api"


# ---------------- 源码锚臂 ----------------

def test_g175_2_server_anchors() -> None:
    """② server：/account additive 两键出点 + 跳日闸 ⛔回潮锚（B257 在位）。"""
    sv = (API / "server.py").read_text(encoding="utf-8")
    seg = sv.split('parts[2] == "account"', 1)[1].split('parts[2] == "loan"', 1)[0]
    assert "B275/走查 UX 伤" in seg, "account B275 注释锚"
    assert '"last_action_date": st.last_action_date' in seg, \
        "last_action_date 出点（游戏进度游标——additive）"
    assert '"next_trade_day": _next_bar_day(_es_acct, live_store,' in seg, \
        "next_trade_day 出点（游标后首个有 bar 交易日——_next_bar_day 单源）"
    # 跳日闸 ⛔回潮锚（修法只动缺省锚定 ⛔ 语义层闸门）
    assert "（跳日 ⛔——已知交易日不可跳过，请逐日推进后再交易）" in sv, \
        "trade 跳日闸文案在位（B257/V-02）"
    assert "（跳日 ⛔——已知交易日不可跳过，请逐日推进）" in sv, \
        "advance 跳日闸文案在位（B257/V-02）"


def test_g175_3_fe_anchors() -> None:
    """③ FE：缺省信号日/推进日游戏进度锚定 + B183/B187 降级兜底保留。"""
    pt = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert 'const progress = S.acct.last_action_date ?? "";' in pt, \
        "游标读取（?? 兜底旧响应缺键）"
    assert 'let sigDefault = progress || recentTradeDate()' in pt, \
        "缺省信号日游标优先（'' = 首动作前走 LIVE max − 1 原逻辑）"
    assert "if (!progress) {" in pt, "游标已起 ⇒ 跳过 LIVE max − 1 路径（⛔ 脱节缺省）"
    assert "d.setUTCDate(d.getUTCDate() - 1);" in pt, "B183 LIVE max − 1 兜底保留（首动作前）"
    assert "B275/走查 UX 伤收口" in pt, "B275 注释锚（panels-trade）"
    assert "const advNext = S.acct.next_trade_day;" in pt, "推进缺省日权威源读取"
    assert 'if (typeof advNext === "string" && /^\\d{4}-\\d{2}-\\d{2}$/.test(advNext)) {' in pt, \
        "next_trade_day 形校验优先（null = 前沿外 ⇒ B187 兜底）"
    assert "advDefault.setUTCDate(advDefault.getUTCDate() + 1);" in pt, \
        "B187 信号日 + 1 兜底保留（旧响应/前沿外兼容）"
    ty = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "last_action_date?: string;" in ty, "types.ts last_action_date 可选键"
    assert "next_trade_day?: string | null;" in ty, "types.ts next_trade_day 可选键"


def test_g175_4_js_product_local() -> None:
    """④ js 产物 local 臂（缺场 skip ⛔ 假红——tsc emit 产物锚）。"""
    js = WEB / "panels-trade.js"
    if not js.exists():
        pytest.skip("panels-trade.js 缺场（tsc emit 未跑）——local 臂跳过")
    c = js.read_text(encoding="utf-8")
    assert "last_action_date" in c, "js：游标消费"
    assert "next_trade_day" in c, "js：推进缺省日权威源"


# ---------------- e2e ----------------

def _live_store(tmp_path):
    """LIVE 盘（tmp Store）：g159 同款——3000001 五日 flat 10→14（01-05..01-09）；
    3000002 停牌面（01-05/01-06/01-09）。全市场相邻口径锚：01-06 后下一有 bar
    交易日 = 01-07（3000001）；01-09 后 = None（前沿外）。"""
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
    for day, c in [("2026-01-05", 20.0), ("2026-01-06", 23.0),
                   ("2026-01-09", 25.0)]:
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000002",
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
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g175.db",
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


def _acc(url):
    return _get(url + "/season/S2026Q1/account")


def _adv(url, trade_date):
    return _post(url + "/season/S2026Q1/trade/advance", {"trade_date": trade_date})


def test_g175_1_progress_defaults_e2e(srv):
    """① e2e：additive 两键全态（首动作前 ''/None → 走格随动 → 前沿外 None）
    + 缺省导出订单过闸（游标日买入 = 修后缺省信号日 ⇒ 200 真成交——首单断链根除）。"""
    url = srv
    # ---- 首动作前：游标 '' + next None（B257 首笔自由语义）----
    code, a0 = _acc(url)
    assert code == 200, f"account ⛔ {a0}"
    assert a0["last_action_date"] == "", "首动作前游标 ''"
    assert a0["next_trade_day"] is None, "首动作前 next_trade_day None"
    # ---- 走格 01-06：游标随动 + next = 01-07（全市场相邻口径——3000002 停牌跨标的）----
    assert _adv(url, "2026-01-06")[0] == 200
    code, a1 = _acc(url)
    assert a1["last_action_date"] == "2026-01-06", "游标 = 已推进日"
    assert a1["next_trade_day"] == "2026-01-07", \
        f"next = 全市场下一有 bar 交易日（实得 {a1['next_trade_day']}）"
    # ---- 缺省导出订单过闸：信号日 = 游标（修后 FE 缺省）⇒ 成交日 01-07 ==
    #      next_trade_day ⇒ 跳日闸放行（走查断链场景——世界 01-06 表单旧缺省
    #      LIVE max − 1 = 01-08 必 400；修后缺省恰为唯一合法远日）----
    code, b1 = _post(url + "/season/S2026Q1/trade/buy",
                     {"symbol_id": "3000001", "qty": 100,
                      "trade_date": a1["last_action_date"]})
    assert code == 200, f"游标日买入 ⛔ {b1}"
    assert len(b1["fills"]) == 1, "真成交（exec 01-07 == next_trade_day）"
    # ---- 继续走格到前沿：next 逐日随动 → 01-09 后 None（前沿外——闸自然放行面）----
    assert _adv(url, "2026-01-07")[0] == 200
    code, a2 = _acc(url)
    assert a2["last_action_date"] == "2026-01-07" and a2["next_trade_day"] == "2026-01-08"
    assert _adv(url, "2026-01-08")[0] == 200
    assert _adv(url, "2026-01-09")[0] == 200
    code, a3 = _acc(url)
    assert a3["last_action_date"] == "2026-01-09", "游标 = 前沿日"
    assert a3["next_trade_day"] is None, "前沿外 next None（B187 兜底接管 FE 缺省）"
