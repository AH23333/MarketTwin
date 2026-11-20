# tests/api/test_g118_data_index.py —— G118 三盘叠图数据面（B215/D222 = C26② 第一刀）
# 判据（用户令「游戏性仍不显著」→ 落差区三盘对照曲线实底 GET /data/index/{board}/{days}）：
#   ① 等权语义 + 最近 N 日：points = board 全标的每日 close 等权平均 ts 升序（倒序
#     LIMIT N 子查询再正序外排——recent_bars 同族）；avg_close 字符串（Decimal CAST）
#     + symbols 标的数；手算对拍（G098 同款数学证人）；
#   ② 公开语义：无任何凭证头 GET ⇒ 200（⛔ secret——data/quotes 同族只读观测面）；
#   ③ board 白名单：LIVE/SYNTH/BLIND 三值外 ⇒ 400；BLIND 等权 = 全池聚合统计
#     （与盲盘揭示面全池聚均线同族——⛔ 单标的身份信息，I6 不泄）；
#   ④ 空盘诚实：BLIND 无行 ⇒ 200 空列表（⛔ 404 假面——盘存在只是无数据）；
#   ⑤ 参数防线：days 非数字/越界（0、251）⇒ 400；live_store None ⇒ 503（rank D83 同族）。
# 变异候选：GROUP BY ts AVG 删 ⇒ ①等权红；倒序 LIMIT 删 ⇒ ①「头 N」红；board 白名单
#   删 ⇒ ③红；空盘 404 化 ⇒ ④红；days 越界校验删 ⇒ ⑤红。
import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-B215"


def _live_store(tmp_path):
    """LIVE（2 标的 × 5 日——手算等权对拍）+ SYNTH（1 标的 2 日）+ BLIND 空（诚实臂）。"""
    from store import Store
    st = Store(tmp_path / "live.duckdb")
    rows = []
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    px = {"3000001": [10.0, 11.0, 12.0, 11.5, 13.0],
          "3000002": [20.0, 22.0, 25.0, 24.0, 26.0]}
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
    for ts, c in (("2026-02-01", 8.0), ("2026-02-02", 8.8)):
        rows.append(dict(board="SYNTH", season_id=None, symbol_id="S000001",
                         ts=ts, open=D(str(c)), high=D(str(c)), low=D(str(c)),
                         close=D(str(c)), volume=500, amount=None, adj_factor=D("1"),
                         halted=False, limit_up=D("0"), limit_down=D("0"),
                         source_id="witness", as_of=None,
                         ingested_at=dt.datetime.now(dt.timezone.utc),
                         freshness="DELAYED"))
    st.upsert_bars(rows)
    return st


@pytest.fixture()
def srv(tmp_path):
    st = _live_store(tmp_path)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g118.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


@pytest.fixture()
def srv_no_live(tmp_path):
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g118n.db",
                       secret=SECRET, live_store=None,
                       experiments_path=tmp_path / "expn.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def _get(url):
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_g118_1_equal_weight_semantics(srv):
    """① 等权 + 最近 N 日 + 手算对拍（LIVE 2 标的——AVG 精确）。"""
    st, body = _get(f"{srv}/data/index/LIVE/5")
    assert st == 200
    pts = body["points"]
    assert len(pts) == 5
    assert [p["ts"] for p in pts] == ["2026-01-05", "2026-01-06", "2026-01-07",
                                      "2026-01-08", "2026-01-09"]   # 升序
    # 手算等权：每日 (a+b)/2
    expect = ["15.0", "16.5", "18.5", "17.75", "19.5"]
    assert [p["avg_close"] for p in pts] == expect, f"等权手算对拍：{[p['avg_close'] for p in pts]}"
    assert all(p["symbols"] == 2 for p in pts)
    # 最近 N 截断：days=2 ⇒ 只留最后两日（倒序 LIMIT 再正序）
    st2, body2 = _get(f"{srv}/data/index/LIVE/2")
    assert [p["ts"] for p in body2["points"]] == ["2026-01-08", "2026-01-09"]


def test_g118_2_public_no_secret(srv):
    """② 公开只读语义（无凭证头）。"""
    st, body = _get(f"{srv}/data/index/LIVE/5")
    assert st == 200 and body["ok"] is True and body["board"] == "LIVE"


def test_g118_3_board_whitelist(srv):
    """③ board 三值白名单 + SYNTH 臂。"""
    st, _ = _get(f"{srv}/data/index/FOO/5")
    assert st == 400
    st, body = _get(f"{srv}/data/index/SYNTH/2")
    assert st == 200 and len(body["points"]) == 2
    assert [p["avg_close"] for p in body["points"]] == ["8.0", "8.8"]
    st, body = _get(f"{srv}/data/index/BLIND/5")   # 全池聚合统计——I6 不泄（无单标的身份）
    assert st == 200


def test_g118_4_empty_board_honest(srv):
    """④ 空盘 ⇒ 200 空列表（诚实 ⛔ 404 假面）。"""
    st, body = _get(f"{srv}/data/index/BLIND/5")
    assert st == 200 and body["points"] == []


def test_g118_5_param_guards(srv, srv_no_live):
    """⑤ days/None 防线。"""
    for url in (f"{srv}/data/index/LIVE/0", f"{srv}/data/index/LIVE/251",
                f"{srv}/data/index/LIVE/abc"):
        st, _ = _get(url)
        assert st == 400, url
    st, body = _get(f"{srv_no_live}/data/index/LIVE/5")
    assert st == 503


def test_g118_6_client_wiring() -> None:
    """⑥ 客户端接线（api/chart/overview 三层——C26② 消费面）。"""
    web = Path(__file__).resolve().parents[2] / "apps" / "web"
    api_ts = (web / "src" / "api.ts").read_text(encoding="utf-8")
    assert 'dataIndex(board: "LIVE" | "SYNTH" | "BLIND", days: number)' in api_ts, "api 方法在位"
    chart = (web / "src" / "chart.ts").read_text(encoding="utf-8")
    assert "export function renderMultiLine" in chart, "叠线渲染器在位"
    assert "第 ${i + 1} 对照日" in chart, "x 轴对照日语义（三盘异构轴按序号对齐——⛔ 假装同轴日期）"
    # B219/D225 拆分随动：panels.ts → barrel + 8 域模块——域序拼接读
    panels = "\n".join(
        (web / "src" / f).read_text(encoding="utf-8")
        for f in ("panels-core.ts", "panels-overview.ts", "panels-market.ts", "panels-trade.ts",
                  "panels-me.ts", "panels-teach.ts", "panels-lab.ts", "panels-admin.ts")
    )
    assert "async function loadTriCurve" in panels, "总览三盘曲线装配"
    assert 'mountChart("overview-tri", hostEl, () => renderMultiLine(hostEl, series))' in panels, \
        "图表生命周期挂册（⟳/换肤销毁重建通道）"
    assert "基 100" in panels and "对照日序号" in panels, "展示派生标注（I5 注记义务）"
    for stale in ("NOT-A-COLOR",):
        assert stale not in panels
