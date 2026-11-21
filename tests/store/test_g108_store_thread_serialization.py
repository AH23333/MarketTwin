# tests/store/test_g108_store_thread_serialization.py —— G108 Store 线程串行化棘轮（D212/B205 目检咬出）
# 背景：ThreadingHTTPServer 每请求一线程共享单 Store 实例——单 DuckDB 连接跨线程
# execute→fetchall 交错 ⇒ 结果失效 500（浏览器 boot 并发爆发 6/6 复现；顺序单发
# 恒 200——「瞬时抖动」实为可复现线程安全缺陷，B205 UI 目检根因定位）。
# 判据：并发金丝雀——连接代理计 execute/executemany 在场深度；全方法 RLock 串行化
# 在位 ⇒ max_depth == 1。变异臂：拆锁（_lock 换空壳）⇒ 深度 >1 必咬（金丝雀灵敏度
# 自证——⛔ 只测锁属性存在的死棘轮）。
import datetime as dt
import threading
import time
from decimal import Decimal as D
from pathlib import Path

from store import Store


def _row(sym: str, day: int):
    return dict(board="LIVE", season_id=None,
                symbol_id=sym, ts=dt.date(2026, 1, day),
                open=D("10"), high=D("11"), low=D("9"), close=D("10.5"),
                volume=1000, amount=D("10200"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="g108", as_of=None,
                ingested_at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
                freshness="FRESH")


def _seed(store: Store) -> None:
    rows = [_row(f"T{i:05d}", d) for i in range(6) for d in range(1, 29)]
    store.upsert_bars(rows)


class _Canary:
    """连接代理：计 execute/executemany 在场深度（sleep 放大窗口——确定性撞深）。"""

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


class _NoLock:
    def __enter__(self):
        return None

    def __exit__(self, *args):
        return False


def _hammer(store: Store) -> list[str]:
    errors: list[str] = []

    def worker(i: int) -> None:
        try:
            for _ in range(4):
                store.latest_quotes("LIVE")
                store.source_health()
                store.read_bars("LIVE", f"T{i:05d}", "2026-01-01", "2026-01-28")
                store.list_symbols("LIVE")
                store.equal_weight_index("LIVE", 20)   # B239/MK-06/EN-01（D245）：锤面扩——原锤漏检全类唯一无锁法（G141② 锁完备扫封结构面）
        except Exception as e:  # noqa: BLE001
            errors.append(f"worker{i}: {e}")

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return errors


def test_g108_thread_serialized_reads(tmp_path: Path) -> None:
    """正件：8 线程混读——金丝雀在场深度恒 1（RLock 串行化在位）。"""
    store = Store(tmp_path / "g108.duckdb")
    _seed(store)
    canary = _Canary(store.con)
    store.con = canary
    errors = _hammer(store)
    store.close()
    assert not errors, errors
    assert canary.max_depth == 1, f"并发在场深度 {canary.max_depth} > 1：锁未串行化"


def test_g108_mutation_canary_detects_missing_lock(tmp_path: Path) -> None:
    """变异臂：拆锁（_lock 换空壳）⇒ 必咬——金丝雀深度>1 或 DuckDB busy 异常
    （「connection is busy with another call」——即服务端 500 的真实机制，
    B205 目检根因同源；任一信号在即灵敏度自证）。"""
    store = Store(tmp_path / "g108m.duckdb")
    _seed(store)
    canary = _Canary(store.con)
    store.con = canary
    store._lock = _NoLock()
    errors = _hammer(store)
    store.close()
    busy = [e for e in errors if "busy" in e or "Resource In Use" in e]
    assert canary.max_depth > 1 or busy, "拆锁后金丝雀/忙异常均未咬（灵敏度失效）"
