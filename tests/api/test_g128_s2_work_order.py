"""G128（B226/卷12+13）：S2 工作单四件棘轮——「可卖列不撒谎 / 揭示开盒在场 /
页签渐隐链在位 / file 模式落地可玩面」。

六臂（卷 12 游戏性走查 G-04/G-07 + 卷 13 静态三面审查 M-02/M-03 S2 工作单）：
  ① G-04 契约臂：/account positions additive avail_qty（B210 前两形状分道——/trade
    回执有 /account 无 ⇒ 前端缺省全可卖）；表头「可卖（T+1 锁定）」与数值同真
    （卷 12 实测三连撒谎：列头承诺锁/数值全可卖/真卖被拒——11-12 买入后可卖列 = 100）；
  ② G-04 语义臂（srv 实跑）：当日买入 → GET /account avail_qty == 0（T+1 锁定跨请求
    持久可见——kernel 持久账现读 ⛔ 前端派生第二套）；跨日再买 → 前日仓解锁可见
    （avail = 解锁面，新买仍锁）；
  ③ G-07 揭示开盒：首访最新一日留待开箱（⛔ B210 全量静默播种 ⇒ hasBox=false
    开盒缺席——卷 12 实测）+ 盒内物 = 当日马甲涨跌榜（卷 14「换盒内物」——
    ⛔ 全池均值统计数独占）+ 调度表状态列（已解锁/🔒 待解锁
    ——C27 原运维表无状态补齐）+ QA「与快照记录一致 ✓」撤出玩家屏（B204 纪律：
    不一致 ⚠ 才上屏）；持仓高亮「（你持有）」走查前撤支——持仓 = LIVE 真名 vs
    movers.rid = 马甲 rand_id，映射 = 服务端 secret（I6 ⛔ 序列化），揭示期前
    结构性不可达（诚实缺席 ⛔ 永不亮的假高亮）；
  ④ M-02 页签渐隐链：#tabs-wrap/#tabs 挂点 + wireTabsOverflow 接线 + ::after
    content 渐隐 + .at-end 淡出（卷 13 fadeHint:false 疑伪元素探针误报——::after
    非 DOM 节点 querySelector 恒 null；静态钉全链在位，运行面裁决在走查）；
  ⑤ M-03 file 模式落地：curTab 三元 SRC === "api" ? "p-overview" : "p-market"
    （file → p-market 可玩面——B213 落位维持；卷 13 手机实测疑 B213 开发窗中段旧拷贝）；
  ⑥ js 本臂：emit 产物在场 ⇒ 新字面在产物（src 改了忘 emit ⇒ 假同步——G125③ 族）。
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"
SRC = WEB / "src"

SECRET = "witness-secret-D65"


# ---------- ② srv 实跑臂 fixture（卷 12 场景复刻：3000001 三日 bar 10/11/12） ----------

def _live_store(tmp_path):
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    for i, (ts, c) in enumerate([("2026-01-05", 10), ("2026-01-06", 11), ("2026-01-07", 12)]):
        rows.append(dict(board="LIVE", season_id=None, symbol_id="3000001", ts=ts,
                         open=D(str(c)), high=D(str(c)), low=D(str(c)), close=D(str(c)),
                         volume=10000, amount=None, adj_factor=D("1"), halted=False,
                         limit_up=D("0"), limit_down=D("0"), source_id="witness",
                         as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g128.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _post(url, body, secret=SECRET):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": secret})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g128_1_avail_qty_additive_contract() -> None:
    """① G-04 契约臂：/account additive avail_qty 落位 + 前端两面消费 + 表头承诺同真。"""
    server = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    seg = server.split('parts[2] == "account"', 1)[1].split('parts[2] == "loan"', 1)[0]
    assert '"avail_qty": p.avail_qty' in seg, \
        "G-04：/account positions 缺 avail_qty（T+1 真值不上面——前端缺省全可卖三连撒谎复辟）"
    types = (SRC / "types.ts").read_text(encoding="utf-8")
    assert "avail_qty?: number" in types, "PositionView.avail_qty 可缺省消费面"
    assert "两面同键" in types, "G-04：两面同键注记（/account 与 /trade 回执）"
    trade = (SRC / "panels-trade.ts").read_text(encoding="utf-8")
    assert "可卖（T+1 锁定）" in trade, "交易台表头承诺 T+1 锁"
    assert "p.avail_qty ?? p.qty" in trade, "交易台 avail_qty 消费（?? 兜底旧响应）"
    assert '（锁定）' in trade, "锁定态可见标注"
    me = (SRC / "panels-me.ts").read_text(encoding="utf-8")
    assert "p.avail_qty ?? p.qty" in me, "我的账户 avail_qty 消费"
    assert "🔒" in me, "我的账户锁定态标注"


def test_g128_2_account_avail_semantics(srv) -> None:
    """② G-04 语义臂：当日买入 /account avail_qty == 0；跨日再买 → 前日仓解锁可见。"""
    code, obj = _post(srv + "/season/S2026Q1/trade/buy",
                      {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"})
    assert code == 200
    assert obj["positions"][0]["avail_qty"] == 0, "回执面 T+1 锁定（test_api:570 同钉——双面同键）"
    code, acc = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert acc["positions"][0]["qty"] == 100
    assert acc["positions"][0]["avail_qty"] == 0, \
        "G-04：/account avail_qty == 0（当日买入锁定真值——卷 12 实测「可卖列 = 100」撒谎封口）"
    # 跨日再买（exec 01-07 ≠ last_trade_date 01-06 → T+1 解锁）：前日 100 股解锁、新 100 股锁定
    code, obj2 = _post(srv + "/season/S2026Q1/trade/buy",
                       {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-06"})
    assert code == 200
    code, acc2 = _get(srv + "/season/S2026Q1/account")
    assert code == 200
    assert acc2["positions"][0]["qty"] == 200
    assert acc2["positions"][0]["avail_qty"] == 100, \
        "G-04：跨日解锁闭环可见（前日 100 解锁 + 当日 100 锁定——kernel 持久账现读）"


def test_g128_3_reveal_unbox_upgrade() -> None:
    """③ G-07 揭示开盒升级：首访最新一日留仪式 + 盒内物马甲涨跌榜 +
    调度表状态列 + QA ✓ 撤屏。"""
    pm = (SRC / "panels-market.ts").read_text(encoding="utf-8")
    seg = pm.split("export async function renderReveal", 1)[1]
    for needle in (
        "mt.reveal.seen.",
        "首访播种",
        "Math.max(0, totalDays - 1)",   # 首访最新一日留待开箱（⛔ 全量静默播种——hasBox=false 开盒缺席）
        "🎭 ${mv.rid}",                  # 盒内物：当日马甲涨跌榜（卷 14 换物）
        "已解锁 ✓",
        "🔒 待解锁",                     # 调度表状态列（C27 补齐）
        'sfx("unbox")',
        "Math.max(i + 1, cur)",
        "host.append(tblWrap)",          # 调度表挂载（B226 走查咬点：B111 起建而未挂——整表 ⛔ 上屏孤儿）
    ):
        assert needle in seg, f"G-07：renderReveal 缺 {needle}——开盒升级链断"
    assert "（你持有）" not in seg and "unbox-held" not in seg and "api.account()" not in seg, \
        "G-07：持仓高亮死支复辟（持仓 = LIVE 真名 vs movers.rid = 马甲 rand_id——" \
        "映射 = 服务端 secret，揭示期前结构性不可达——诚实缺席）"
    assert "与快照记录一致 ✓" not in seg, \
        "G-07：QA 对拍「与快照记录一致 ✓」上屏复辟（B204 纪律——不一致 ⚠ 才上屏）"
    assert "揭示调度与快照记录不一致" in seg, "不一致 ⚠ 话术在位（真对拍 B111 语义保留）"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "unbox-held" not in css, "开盒持仓高亮死样式复辟（同上撤支）"
    assert '.tabs-wrap.at-end::after { opacity: 0; }' in css, "M-02：at-end 淡出"


def test_g128_4_tabs_fade_chain() -> None:
    """④ M-02 页签渐隐链全在位（挂点/接线/伪元素/淡出——卷 13 fadeHint:false 误报裁决的静态面）。"""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="tabs-wrap"' in html and 'id="tabs"' in html, "渐隐挂点（wrap + nav）"
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert "function wireTabsOverflow()" in main, "溢出接线函数"
    assert "wireTabsOverflow();" in main, "boot 接线调用"
    assert 'wrap.classList.toggle("at-end"' in main, "at-end 状态切换（滚到尾淡出）"
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    after = css.split(".tabs-wrap::after", 1)[1].split("}", 1)[0]
    assert 'content: ""' in after, "::after 伪元素 content（⛔ 缺则掩码永不渲染——卷 13 疑云根因位）"
    assert "linear-gradient" in after, "右缘渐隐渐变"


def test_g128_5_file_mode_landing() -> None:
    """⑤ M-03 file 模式落地可玩面（file → p-market——B213 落位维持钉）。"""
    main = (SRC / "main.ts").read_text(encoding="utf-8")
    assert 'let curTab = SRC === "api" ? "p-overview" : "p-market";' in main, \
        "M-03：file 模式 curTab 落 p-market（双盘行情可读面 ⛔ 总览死页复辟）"


def test_g128_6_js_products_local() -> None:
    """⑥ emit 产物在场 ⇒ 新字面在产物（src↔js 假同步防线——G125③ 族）。"""
    checks = [
        ("panels-market.js", "待解锁"),
        ("panels-market.js", "首访播种"),
        ("panels-trade.js", "avail_qty ?? p.qty"),
        ("panels-me.js", "avail_qty ?? p.qty"),
    ]
    if not all((WEB / f).exists() for f, _ in checks):
        return   # fresh clone 无 emit 产物——本臂不判（⛔ 假红）
    for fname, lit in checks:
        assert lit in (WEB / fname).read_text(encoding="utf-8"), \
            f"{fname} 缺新字面「{lit}」——src 改后忘 emit（假同步）"
