# 持久配额账（docs/04 §2：跨进程重启 ⛔ 清零当日计数 ⇒ 否则重启即超额封号）。
# G025 判据主人；存储 = stdlib sqlite3 单文件（data/quota.sqlite，gitignored）。
from __future__ import annotations

import sqlite3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS quota (
    source TEXT NOT NULL,
    day    TEXT NOT NULL,          -- YYYY-MM-DD（本地交易日口径由调用方给）
    used   INTEGER NOT NULL,
    cap    INTEGER NOT NULL,
    state  TEXT NOT NULL DEFAULT 'OK',      -- OK | UNHEALTHY
    cooldown_until TEXT,                     -- ISO 时间戳
    PRIMARY KEY (source, day)
);
"""


class QuotaLedger:
    def __init__(self, path: str):
        self.con = sqlite3.connect(path)
        self.con.execute(_SCHEMA)
        self.con.commit()

    def set_cap(self, source: str, day: str, cap: int) -> None:
        self.con.execute(
            "INSERT OR REPLACE INTO quota (source, day, used, cap, state) "
            "VALUES (?, ?, COALESCE((SELECT used FROM quota WHERE source=? AND day=?), 0), ?, "
            "COALESCE((SELECT state FROM quota WHERE source=? AND day=?), 'OK'))",
            [source, day, source, day, cap, source, day])
        self.con.commit()

    def used(self, source: str, day: str) -> int:
        r = self.con.execute("SELECT used FROM quota WHERE source=? AND day=?",
                             [source, day]).fetchone()
        return 0 if r is None else r[0]

    def remaining(self, source: str, day: str) -> int | None:
        r = self.con.execute("SELECT used, cap FROM quota WHERE source=? AND day=?",
                             [source, day]).fetchone()
        return None if r is None else max(r[1] - r[0], 0)

    def try_consume(self, source: str, day: str, n: int = 1) -> bool:
        """有余量则记账并返回 True。未显式设 cap 的源 ⇒ 默认无限并自动建档
        （cap 由配置注入——docs/04 §2「按已核限额配置」；⛔ 把"没配过"当"配额耗尽"）。"""
        self.con.execute(
            "INSERT OR IGNORE INTO quota (source, day, used, cap, state) "
            "VALUES (?, ?, 0, ?, 'OK')", [source, day, 10 ** 9])
        cur = self.con.execute(
            "UPDATE quota SET used = used + ? WHERE source=? AND day=? AND used + ? <= cap",
            [n, source, day, n])
        self.con.commit()
        return cur.rowcount > 0

    def record(self, source: str, day: str, n: int = 1) -> None:
        self.con.execute(
            "INSERT INTO quota (source, day, used, cap) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(source, day) DO UPDATE SET used = used + excluded.used",
            [source, day, n, 10 ** 9])
        self.con.commit()

    def mark_unhealthy(self, source: str, day: str, now_iso: str,
                       cooldown_minutes: int = 30) -> None:
        """冷却终点 = now + 冷却期（MVP 默认 30 分钟，产品参数；
        ⛔ 设成 now —— 那等于"立即恢复"，冷却形同虚设，B010 证人抓到）。"""
        import datetime as dt
        until = (dt.datetime.fromisoformat(now_iso)
                 + dt.timedelta(minutes=cooldown_minutes)).isoformat()
        self.con.execute(
            "UPDATE quota SET state='UNHEALTHY', cooldown_until=? WHERE source=? AND day=?",
            [until, source, day])
        self.con.commit()

    def state_of(self, source: str, day: str, now_iso: str) -> str:
        r = self.con.execute(
            "SELECT state, cooldown_until FROM quota WHERE source=? AND day=?",
            [source, day]).fetchone()
        if r is None:
            return "OK"
        if r[0] == "UNHEALTHY" and r[1] and now_iso >= r[1]:
            # 冷却期满 ⇒ 恢复试探
            self.con.execute("UPDATE quota SET state='OK', cooldown_until=NULL "
                             "WHERE source=? AND day=?", [source, day])
            self.con.commit()
            return "OK"
        return r[0]

    def close(self):
        self.con.close()
