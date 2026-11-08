# tests/store/test_g007_schema_single.py —— G007 规范存储唯一（I3）正件 + 变异臂
# 判据（work/05）：所有盘读同一 bars schema；变异臂：另存一份格式 ⇒ grep 红。
import pathlib
import re

import pytest

from store import BARS_COLUMNS, Store

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _row(board, sym):
    import datetime as dt
    from decimal import Decimal as D
    return dict(board=board, season_id="S1" if board != "LIVE" else None,
                symbol_id=sym, ts=dt.date(2026, 1, 6),
                open=D("10"), high=D("11"), low=D("9"), close=D("10.5"),
                volume=1000, amount=D("10200"), adj_factor=D("1"),
                halted=False, limit_up=False, limit_down=False,
                source_id="fake", as_of=None,
                ingested_at=dt.datetime(2026, 1, 6, tzinfo=dt.timezone.utc),
                freshness="DELAYED")


def test_g007_three_boards_same_schema(tmp_path):
    """正件：三盘写同一张表、读回列一致（I3：同 schema，board 是列不是表）。"""
    st = Store(tmp_path / "m.duckdb")
    assert st.upsert_bars([_row("LIVE", "600000"), _row("SYNTH", "600000"),
                           _row("BLIND", "600000")]) == 3
    cols_seen = set()
    for board in ("LIVE", "SYNTH", "BLIND"):
        rows = st.read_bars(board, "600000", "2026-01-01", "2026-01-31")
        assert len(rows) == 1
        cols_seen.add(frozenset(rows[0].keys()))
    assert len(cols_seen) == 1, "三盘读回列集合不一致"
    assert next(iter(cols_seen)) == frozenset(BARS_COLUMNS)
    st.close()


def _grep_second_bars_schema():
    offenders = []
    for base in ("packages", "apps", "pipelines"):
        d = ROOT / base
        if not d.exists():
            continue
        for f in d.rglob("*.py"):
            rel = f.relative_to(ROOT).as_posix()
            if rel.startswith("packages/store/"):
                continue          # 唯一主人
            text = f.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"CREATE TABLE IF NOT EXISTS bars", text) or \
               re.search(r"BARS_COLUMNS\s*=", text):
                offenders.append(rel)
    return offenders


def test_g007_positive_no_second_schema():
    assert _grep_second_bars_schema() == []


def test_g007_mutation_second_format(tmp_path):
    """变异臂：临时落一颗第二份 bars schema ⇒ grep 必须抓到。"""
    fake_dir = ROOT / "packages" / "_mutation_probe_store"
    fake_dir.mkdir(exist_ok=True)
    probe = fake_dir / "second_schema.py"
    try:
        probe.write_text(
            "BARS_COLUMNS = ('a', 'b')\n"
            "DDL = 'CREATE TABLE IF NOT EXISTS bars (a INT)'\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_g007_positive_no_second_schema()
    finally:
        probe.unlink(missing_ok=True)
        try:
            fake_dir.rmdir()
        except OSError:
            pass
