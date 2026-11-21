# tests/sentiment/test_events.py —— D92 舆情三期事件驱动生成证人（B064 新形态首跑）。
# 判据：gen_events 确定性 + generate(events=None) 默认路径零变更（⛔ D53 闸门防线——
# 不传/None/空列表三形态恒等）+ 事件脉冲耦合（事件日 close 变化 + OHLC 自洽 + 非事件日不变）
# + apply_events 纯函数（⛔ 输入不变）。
# ⛔ 联网：纯函数单元（小 anchor fixture 直构造）。
from sentiment.events import apply_events, gen_events
from synth.generate import generate


def _anchor_rows():
    """小锚点 fixture（2 syms × 6 ts 齐格——generate._anchor_matrix 契约：close 无 NaN）。"""
    rows = []
    for sym, base in (("SY0001", 10.0), ("SY0002", 20.0)):
        for i in range(6):
            rows.append({"symbol_id": sym, "ts": "2026-01-%02d" % (5 + i),
                         "close": base + i * 0.1, "volume": 1_000_000})
    return rows


def _gen(**kw):
    return generate(_anchor_rows(), t_anchor="2026-01-10", n_days=8,
                    block=3, seed="ev-test", **kw)


def test_gen_events_deterministic():
    a = gen_events("S2026Q1", 8, ["SY0001", "SY0002"], seed="ev-test", n_events=5)
    b = gen_events("S2026Q1", 8, ["SY0001", "SY0002"], seed="ev-test", n_events=5)
    assert a == b and len(a) == 5
    for e in a:
        assert 0 <= e["day_idx"] < 8
        assert 0.03 <= abs(e["impact"]) <= 0.08   # ⛔ 不超主板 ±10% 段位限


def test_generate_default_path_untouched():
    """⛔ D53 闸门防线锚：不传 events / events=None / events=[] 三形态输出逐字节一致
    （默认路径零变更——闸门校准不动——tests/synth 已收口形态零触碰的语义基础）。"""
    base = _gen()
    assert _gen(events=None) == base
    assert _gen(events=[]) == base


def test_generate_with_events_pulse():
    ev = gen_events("S2026Q1", 8, ["SY0001", "SY0002"], seed="ev-test", n_events=3)
    out = _gen(events=ev)
    base = _gen()
    assert len(out) == len(base)
    ev_keys = {(e["symbol"], "SYNTH-%04d" % (e["day_idx"] + 1)) for e in ev}
    # B248/EM-10 随动面：事件次日 open 接冲击后收盘（原「只事件日变」断言钉死伤形）
    nxt_keys = {(e["symbol"], "SYNTH-%04d" % (e["day_idx"] + 2)) for e in ev
                if e["day_idx"] + 1 < 8}
    changed = {(r["symbol_id"], r["ts"]) for r, b in zip(out, base)
               if r["close"] != b["close"]}
    for k in ev_keys:
        assert k in changed                        # 事件日 close 必变
    for r, b in zip(out, base):
        k = (r["symbol_id"], r["ts"])
        if k in ev_keys:
            continue                               # 事件日本体（上文 close 断言）
        if k in nxt_keys:                          # 次日：open 随动 + close 链不随动
            assert float(r["open"]) != float(b["open"])   # open=冲击后收盘 ⛔ 旧 close
            assert r["close"] == b["close"]        # close 生成链独立 ⛔ 事件外溢
            continue
        assert r == b                              # 其余行逐字段不变
    for r in out:                                  # 脉冲后 OHLC 自洽
        o, h, l, c = (float(r["open"]), float(r["high"]),
                      float(r["low"]), float(r["close"]))
        assert l <= min(o, c) and max(o, c) <= h and l <= h


def test_generate_events_deterministic():
    ev = gen_events("S2026Q1", 8, ["SY0001", "SY0002"], seed="ev-test", n_events=3)
    assert _gen(events=ev) == _gen(events=ev)      # 同 events 两次生成逐字节一致


def test_apply_events_pure():
    rows = [{"symbol_id": "SY0001", "ts": "SYNTH-0001", "open": 10.0,
             "high": 10.2, "low": 9.9, "close": 10.1}]
    snap = [dict(r) for r in rows]
    out = apply_events(rows, [{"symbol": "SY0001", "day_idx": 0, "impact": 0.05}])
    assert rows == snap                            # ⛔ 输入不变（纯函数）
    assert float(out[0]["close"]) == round(10.1 * 1.05, 4)