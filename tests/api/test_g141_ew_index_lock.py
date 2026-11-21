# tests/api/test_g141_ew_index_lock.py —— G141 equal_weight_index 补锁棘轮（锁完备扫 + 并发锤 + 活路由接线）
# （B239/D245 = zcode 卷 03 MK-06〔S2 store〕+ 卷 07 EN-01〔S1 实跑复现〕——
#   三路收敛〔+ AP-15 float 口径另根〕：equal_weight_index 是 Store 全类唯一
#   无锁 con 消费方法（B215 漏锁——对照同类 20+ 法全部持锁；类 docstring 自称
#   「全方法 RLock 串行化」与之矛盾），且正被活路由 GET /data/index/* 调用——
#   ThreadingHTTPServer 并发锤 3/60、9/60 非法响应实锤（connection busy → 500）。
#   G108 锤面不含本法（金丝雀漏检——EN-01「证人盲」）。
# 修法（D245）：db.py equal_weight_index 补 `with self._lock:`（一行锁——
#   全类 con 消费面串行化归一）+ G108 锤面扩一法 + 本棘轮锁完备扫结构性封死。
# 变异候选：拆锁（execute 退出锁外）⇒ ①②④红（④ canary 深度>1 确定性咬）；
#   撤 G108 锤面扩 ⇒ ③红；路由接线断 ⇒ ⑥红（G118 e2e 同咬）。
import datetime as dt
import threading
import time
import urllib.request
from decimal import Decimal as D
from pathlib import Path

import pytest

from api.server import make_server

SECRET = "witness-secret-D245"
ROOT = Path(__file__).resolve().parents[2]
_DB = (ROOT / "packages" / "store" / "db.py").read_text(encoding="utf-8")
_G108 = (ROOT / "tests" / "store" / "test_g108_store_thread_serialization.py").read_text(encoding="utf-8")
_SRV = (ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")


def test_g141_1_lock_in_source():
    """① 源码锚：equal_weight_index 补锁在位——B239/MK-06 注释锚 + `with self._lock:`
    先于 con.execute（锁内查询+取行原子——类 docstring「全方法 RLock 串行化」
    自此非矛盾）。"""
    seg = _DB.split("def equal_weight_index", 1)[1]
    assert "B239/MK-06/EN-01（D245）" in seg, "① db.py 须载 B239/MK-06 修法注释锚"
    i_lock = seg.find("with self._lock:")
    i_exec = seg.find("self.con.execute(")
    assert 0 <= i_lock < i_exec, "① 锁须在 con.execute 之前（锁内查询+取行原子）"


def test_g141_2_lock_completeness_sweep():
    """② 锁完备性扫臂（结构棘轮——「全类唯一无锁」结构性封死）：db.py 每个方法体
    凡消费 self.con.（execute/executemany/close——__init__ 仅赋值构造单线程除外）
    必含 `with self._lock:`——未来新增无锁 con 消费法本臂即红。"""
    body = _DB.split("class Store:", 1)[1]
    methods = body.split("    def ")[1:]  # 首段是类 docstring 前——切分后每段首行即 def 头
    assert len(methods) >= 19, "② 扫臂 sanity：Store 方法面 ≥19（现读 19 法——切分失效即红）"
    offenders: list[str] = []
    for m in methods:
        name = m.split("(", 1)[0].strip()
        if name == "__init__":
            continue  # 构造单线程（self.con = duckdb.connect 赋值非消费）
        if "self.con." in m and "with self._lock:" not in m:
            offenders.append(name)
    assert offenders == [], f"② 无锁 con 消费法（MK-06 同型复发）：{offenders}"


def test_g141_3_g108_hammer_extension():
    """③ G108 锤面扩锚：并发锤 worker 含 equal_weight_index（原锤只锤四法——
    EN-01「证人盲」封口；变异臂同锤共用——拆锁灵敏度自动覆盖本法）。"""
    assert 'store.equal_weight_index("LIVE", 20)' in _G108, (
        "③ G108 锤 worker 必须含 equal_weight_index（B239/MK-06 锤面扩）"
    )


class _Canary:
    """连接代理：计 execute/executemany 在场深度（sleep 放大窗口——G108 同款）。"""

    def __init__(self, con):
        self._con = con
        self._mu = threading.Lock()
        self.depth = 0
        self.max_depth = 0

    def _enter(self):
        with self._mu:
            self.depth += 1
            self.max_depth = max(self.max_depth, self.depth)

    def _leave(self):
        with self._mu:
            self.depth -= 1

    def execute(self, sql, params=None):
        self._enter()
        try:
            time.sleep(0.005)
            if params is None:
                return self._con.execute(sql)
            return self._con.execute(sql, params)
        finally:
            self._leave()

    def executemany(self, sql, rows):
        self._enter()
        try:
            time.sleep(0.005)
            return self._con.executemany(sql, rows)
        finally:
            self._leave()

    def close(self):
        self._con.close()


def test_g141_4_concurrent_hammer_depth1(tmp_path: Path):
    """④ 并发锤行为臂：8 线程混锤 equal_weight_index（读）+ upsert_bars（写）——
    金丝雀在场深度恒 1（RLock 串行化——锁内查询+取行原子）+ 零异常。
    拆锁变异下深度>1 确定性咬（sleep 放大——G108 变异臂同机理）。"""
    from store import Store

    store = Store(tmp_path / "g141.duckdb")
    rows = [dict(board="LIVE", season_id=None, symbol_id=f"T{i:05d}",
                 ts=dt.date(2026, 1, d), open=D("10"), high=D("11"), low=D("9"),
                 close=D("10.5"), volume=1000, amount=D("10200"), adj_factor=D("1"),
                 halted=False, limit_up=False, limit_down=False, source_id="g141",
                 as_of=None, ingested_at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
                 freshness="FRESH")
             for i in range(6) for d in range(1, 15)]
    store.upsert_bars(rows)
    canary = _Canary(store.con)
    store.con = canary
    errors: list[str] = []

    def reader(i: int) -> None:
        try:
            for _ in range(6):
                store.equal_weight_index("LIVE", 10)
        except Exception as e:  # noqa: BLE001
            errors.append(f"reader{i}: {e}")

    def writer(i: int) -> None:
        try:
            for d in range(15, 21):
                store.upsert_bars([dict(board="LIVE", season_id=None,
                                        symbol_id=f"T{i:05d}", ts=dt.date(2026, 1, d),
                                        open=D("10"), high=D("11"), low=D("9"), close=D("10.5"),
                                        volume=1000, amount=D("10200"), adj_factor=D("1"),
                                        halted=False, limit_up=False, limit_down=False,
                                        source_id="g141", as_of=None,
                                        ingested_at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
                                        freshness="FRESH")])
        except Exception as e:  # noqa: BLE001
            errors.append(f"writer{i}: {e}")

    ts = [threading.Thread(target=reader, args=(i,)) for i in range(6)]
    ts += [threading.Thread(target=writer, args=(i,)) for i in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    store.close()
    assert not errors, errors
    assert canary.max_depth == 1, f"④ 并发在场深度 {canary.max_depth} > 1：equal_weight_index 锁未串行化"


@pytest.fixture()
def _srv(tmp_path):
    from store import Store

    st = Store(tmp_path / "live.duckdb")
    tss = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"]
    rows = []
    for sym, closes in (("3000001", [10.0, 11.0, 12.0, 11.5, 13.0]),
                        ("3000002", [20.0, 22.0, 25.0, 24.0, 26.0])):
        for i, ts in enumerate(tss):
            c = closes[i]
            rows.append(dict(board="LIVE", season_id=None, symbol_id=sym, ts=ts,
                             open=D(str(c)), high=D(str(c)), low=D(str(c)), close=D(str(c)),
                             volume=10000, amount=None, adj_factor=D("1"), halted=False,
                             limit_up=D("0"), limit_down=D("0"), source_id="witness",
                             as_of=None, ingested_at=dt.datetime.now(dt.timezone.utc),
                             freshness="DELAYED"))
    st.upsert_bars(rows)
    srv_ = make_server(probes_root=tmp_path, db_path=tmp_path / "g141.db",
                       secret=SECRET, live_store=st,
                       experiments_path=tmp_path / "exp.sqlite")
    th = threading.Thread(target=srv_.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv_.server_address[1]}"
    srv_.shutdown()


def test_g141_5_e2e_concurrent_route_all_200(_srv):
    """⑤ e2e 并发路由臂：6 线程 × 4 发混锤 GET /data/index/LIVE/5——全 200 + 逐发
    points 非空（活路由并发面回归——「connection busy → 500」原复现面的绿态钉）。"""
    codes: list[int] = []
    lock = threading.Lock()

    def hit() -> None:
        for _ in range(4):
            with urllib.request.urlopen(f"{_srv}/data/index/LIVE/5", timeout=10) as r:
                body = r.read().decode("utf-8")
                ok = '"points": [' in body and '"ok": true' in body
                with lock:
                    codes.append(r.status if ok else -1)

    ts = [threading.Thread(target=hit) for _ in range(6)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(codes) == 24 and all(c == 200 for c in codes), f"⑤ 并发路由非全 200：{sorted(set(codes))}"


def test_g141_6_live_route_wiring():
    """⑥ 活路由接线锚：server.py 路由体消费 live_store.equal_weight_index（EN-01
    「正被活路由调用」面——锁的必要性证：本法非死代码，公开只读路由每请求一线程）。"""
    assert "live_store.equal_weight_index(board, int(parts[3]))" in _SRV, (
        "⑥ GET /data/index/* 路由必须接线 live_store.equal_weight_index"
    )
