# tests/api/test_g139_fe_orderid_inflight_emit.py —— G139 FE 三小刀棘轮
# （B237/D243 = zcode 卷 09 :175 第 6 候选——V-03 order_id 接线 + FE-02 in-flight
# disabled + FE-01 单结算漏派发——用户面双击双扣残余收口）
# V-03：服务端 D237 claim-first（B231/G133）已就绪而 FE 唯一内置客户端零接入——
#   双击双扣全链仍通（FE-02 合读）。修法：act() 显式 order_id（fe- 前缀唯一 oid）
#   + 失败同单复用同 oid（网络丢响应重试 ⛔ 双扣）+ 成功清 stash（有意连买新 oid）。
# FE-02：写按钮只换文案不 disabled——非幂等操作可双提交。修法：trade 四动作 +
#   推进 + admin 结算双钮 in-flight disabled（finally 复位 ⛔ 异常卡死）。
# FE-01：主控台「单结算」漏派发 mt:acct-changed（B212 六派发点外第七条漏网）。
#   修法：settleOneBtn 成功臂补 mtAcctChanged()。
# 变异候选：撤 body["order_id"] 接线 ⇒ ①⑤红；撤 retryStash ⇒ ②红；拆 setBusy
#   （disabled 恒 false）⇒ ③红；撤 mtAcctChanged 派发 ⇒ ④红；改 src 忘 emit ⇒ ⑥红。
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

SECRET = "witness-secret-D243"
P = cn_a_profile()
ROOT = Path(__file__).resolve().parents[2]
_WEB = ROOT / "apps" / "web"
_SRC = _WEB / "src"


def _trade_src() -> str:
    return (_SRC / "panels-trade.ts").read_text(encoding="utf-8")


def _admin_src() -> str:
    return (_SRC / "panels-admin.ts").read_text(encoding="utf-8")


def _live_store(tmp_path):
    """LIVE 盘只读数据源（tmp Store）：3000001 五日 flat 10→14。"""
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
def _srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g139.db",
                       secret=SECRET, live_store=st)
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _post(url, body):
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "X-Server-Secret": SECRET})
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


# ---------------- 六臂（V-03 + FE-02 + FE-01 三刀接线） ----------------
def test_g139_1_orderid_wiring_source():
    """① V-03 order_id 接线源码锚：act() 生成 fe- 前缀唯一 oid 并送 body
    （显式 order_id ⇒ 服务端 D237 claim-first 幂等闸——撤接线本臂红）。"""
    s = _trade_src()
    assert "function newOid(): string" in s, "newOid 生成器缺位"
    assert '"fe-" + Date.now().toString(36)' in s, "fe- 前缀 oid 生成缺位"
    assert 'body["order_id"] = oid' in s, "order_id 未送 body（D237 幂等键接线缺位）"
    assert "await api.buy(body)" in s, "act 四动作应消费带 order_id 的 body"
    assert "await api.cover(body)" in s


def test_g139_2_retry_reuse_source():
    """② V-03 失败同单复用源码锚：retryStash 失败存意图/成功清——kind + body
    全等（order_id 键除外）复用同 oid（网络丢响应重试 ⛔ 双扣；撤 stash 本臂红）。"""
    s = _trade_src()
    assert "let retryStash: { kind: string; body: Record<string, string>; oid: string } | null = null" in s
    assert "function sameTradeBody(a: Record<string, string>, b: Record<string, string>): boolean" in s
    assert "st.kind === kind && sameTradeBody(st.body, pre) ? st.oid : newOid()" in s, \
        "复用判据缺位（同单重点须复用同 oid）"
    assert "retryStash = null;" in s, "成功清 stash 缺位（有意连买须新 oid）"
    assert "retryStash = { kind, body: pre, oid };" in s, "失败存意图缺位"


def test_g139_3_inflight_disabled_source():
    """③ FE-02 in-flight 防抖源码锚：trade 四动作 setBusy（finally 复位）+
    推进 advBtn disabled（双击物理消除——拆 setBusy 变异本臂红）。"""
    s = _trade_src()
    assert "function setBusy(busy: boolean): void" in s, "setBusy helper 缺位"
    for b in ("buyBtn", "sellBtn", "shortBtn", "coverBtn"):
        assert f"{b}.disabled = busy;" in s, f"{b} 未入防抖集"
    assert "setBusy(true);" in s, "act 飞行前置 disabled 缺位"
    assert "setBusy(false);" in s, "act finally 复位缺位"
    assert "advBtn.disabled = true;" in s, "推进钮飞行置 disabled 缺位"
    assert 'finally { advBtn.disabled = false; advBtn.textContent = "推进挂单"; }' in s, \
        "推进 finally 复位缺位（⛔ 异常卡死）"


def test_g139_4_admin_settleone_emit_inflight_source():
    """④ FE-01 单结算漏派发 + admin 双结算钮防抖源码锚：settleOneBtn 成功臂
    mtAcctChanged（第七条漏网路径收口）+ 结算双钮 in-flight disabled（finally 复位）。"""
    s = _admin_src()
    assert "mtAcctChanged();   // B237/FE-01（D243）" in s, "单结算成功臂派发缺位（FE-01）"
    i_toast = s.index("单结算完成：${pid}")
    i_emit = s.index("mtAcctChanged();   // B237/FE-01（D243）")
    assert i_toast < i_emit, "派发须在成功臂（toast 后）"
    assert "settleOneBtn.disabled = true;" in s, "单结算钮防抖缺位"
    assert 'finally { settleOneBtn.disabled = false; settleOneBtn.textContent = "单结算当前玩家"; }' in s
    assert "settleAllBtn.disabled = true;" in s, "批量结算钮防抖缺位（重复计息面）"
    assert 'finally { settleAllBtn.disabled = false; settleAllBtn.textContent = "批量结算·赛季收口"; }' in s


def test_g139_5_e2e_explicit_oid_replay(_srv):
    """⑤ V-03 e2e 行为臂（FE 依赖的服务端契约闭环）：显式 order_id 双发同 oid ⇒
    二发返首笔回执逐键深等 + 现金恰扣一次（claim-first 恰一执行）；异 oid = 独立
    新单（有意连买不受幂等闸扰）。"""
    base = {"symbol_id": "3000001", "qty": 100, "trade_date": "2026-01-05"}
    c1, o1 = _post(_srv + "/season/S2026Q1/trade/buy", dict(base, order_id="fe-w1"))
    assert c1 == 200 and len(o1["fills"]) == 1, f"首发应成交：{c1}"
    _, a1 = _get(_srv + "/season/S2026Q1/account")
    c2, o2 = _post(_srv + "/season/S2026Q1/trade/buy", dict(base, order_id="fe-w1"))
    assert c2 == 200, f"同 oid 重放应 200 返首笔回执非 {c2}（claim-first）"
    assert o2 == o1, "重放回执须与首笔逐键深等（完美幂等）"
    _, a2 = _get(_srv + "/season/S2026Q1/account")
    assert a2["cash"] == a1["cash"], "同 oid 重放 ⛔ 二次扣款（恰一执行）"
    c3, o3 = _post(_srv + "/season/S2026Q1/trade/buy", dict(base, order_id="fe-w2"))
    assert c3 == 200 and len(o3["fills"]) == 1, "异 oid = 独立新单（有意连买照常成交）"
    _, a3 = _get(_srv + "/season/S2026Q1/account")
    assert D(a3["cash"]) < D(a2["cash"]), "异 oid 新单照常扣款（幂等闸 ⛔ 误吞）"


def test_g139_6_js_products_local():
    """⑥ js 产物本臂（G126⑦ 同款 local 判）：emit 产物在场 ⇒ order_id/防抖字面
    已 emit（改 src 忘 tsc -p ⇒ 本臂红）；缺场 ⇒ 本臂不判 ⛔ 假红。"""
    tj = _WEB / "panels-trade.js"
    if tj.exists():
        t = tj.read_text(encoding="utf-8")
        assert '"fe-"' in t, "panels-trade.js 缺 oid 前缀字面——src 已改 emit 未随"
        assert "retryStash" in t, "panels-trade.js 缺 retryStash 字面——emit 未随"
        assert "setBusy" in t, "panels-trade.js 缺 setBusy 字面——emit 未随"
    aj = _WEB / "panels-admin.js"
    if aj.exists():
        a = aj.read_text(encoding="utf-8")
        assert a.count("mtAcctChanged(") >= 2, \
            "panels-admin.js mtAcctChanged 调用面 < 2——单结算派发 emit 未随"
        assert "settleOneBtn.disabled" in a, "panels-admin.js 单结算防抖 emit 未随"
