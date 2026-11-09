# 一次性：B012 真水端到端——宇宙内真 bars → SMA/buy&hold → 项目第一条净值曲线
# 纪律：现读选标的与行数（⛔ 手敲库数）；全程 Decimal；字段单一形态。
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "probes" / "b012-backtest"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "packages"))

import duckdb  # noqa: E402
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from backtest import run  # noqa: E402
from backtest.strategies import buy_and_hold, sma_cross  # noqa: E402
from kernel import Bar  # noqa: E402
from profiles.cn_a import cn_a_profile  # noqa: E402
from store.schema import FRESHNESS_VALUES  # noqa: E402

VINTAGE = "2026-11-06"
LO, HI = "2025-11-03", "2026-11-06"


def _D(x):
    return None if x is None else Decimal(str(x))


CJK = next((f.name for f in font_manager.fontManager.ttflist
            if any(k in f.name for k in ("Microsoft YaHei", "SimHei", "Noto Sans CJK"))), None)
if CJK:
    plt.rcParams["font.family"] = CJK


def load_bars(con, sym):
    rows = con.execute(
        "SELECT * FROM bars WHERE board='LIVE' AND symbol_id=? AND ts BETWEEN ? AND ? ORDER BY ts",
        [sym, datetime.strptime(LO, "%Y-%m-%d").date(),
         datetime.strptime(HI, "%Y-%m-%d").date()]).fetchall()
    cols = [d[0].lower() for d in con.execute("SELECT * FROM bars LIMIT 0").description]
    out = []
    for r in rows:
        d = dict(zip(cols, r))
        out.append(Bar(symbol_id=sym, ts=str(d["ts"]),
                       open=_D(d["open"]), high=_D(d["high"]), low=_D(d["low"]),
                       close=_D(d["close"]), volume=int(d["volume"]), amount=_D(d["amount"]),
                       adj_factor=_D(d["adj_factor"]) or Decimal("1"),
                       halted=bool(d["halted"]), limit_up=bool(d["limit_up"]),
                       limit_down=bool(d["limit_down"]), source_id=d["source_id"],
                       freshness=d["freshness"]))
    return out


con = duckdb.connect(str(ROOT / "data" / "market.duckdb"), read_only=True)
uni = con.execute(
    "SELECT symbol_id, count(*) c FROM bars GROUP BY 1 HAVING c=246 ORDER BY symbol_id LIMIT 6").fetchall()
SYMS = [s for s, _ in uni]
print("现读选定:", [(s, c) for s, c in uni])

P = cn_a_profile()
summary = {}
for sym in SYMS:
    bars = load_bars(con, sym)
    assert all(b.freshness in FRESHNESS_VALUES for b in bars)
    for name, strat in (("bh", buy_and_hold(sym, 1000)), ("sma", sma_cross(sym))):
        r = run(strat, bars, P, universe_vintage=VINTAGE, survivorship_flag=True)
        navs = [float(n) for _, n in r.track]
        pos = r.final_state.positions
        summary[f"{sym}_{name}"] = {
            "bars": len(bars), "fills": len(r.fills), "rejects": len(r.rejects),
            "nav_first": round(navs[0], 2), "nav_last": round(navs[-1], 2),
            "ret_pct": round((navs[-1] / navs[0] - 1) * 100, 2),
            "costs_total": round(float(r.costs_total), 2),
            "final_cash": str(r.final_state.cash),
            "final_qty": pos[0].qty if pos else 0,
        }

sym0 = SYMS[0]
bars0 = load_bars(con, sym0)
con.close()
rb = run(buy_and_hold(sym0, 1000), bars0, P, universe_vintage=VINTAGE, survivorship_flag=True)
rs = run(sma_cross(sym0), bars0, P, universe_vintage=VINTAGE, survivorship_flag=True)

title = f"首批真水净值曲线（{sym0}，2025-11-03..2026-11-06）｜示例策略，非投资建议" if CJK \
    else f"first real-bars NAV curves ({sym0}) [example strategies, NOT advice]"
fig, ax = plt.subplots(figsize=(9, 5))
import matplotlib.ticker as mtick  # noqa: E402
ax.plot([t for t, _ in rb.track], [float(n) for _, n in rb.track],
        label=("买入持有" if CJK else "buy&hold"), lw=1.5)
ax.plot([t for t, _ in rs.track], [float(n) for _, n in rs.track], label="SMA5/20", lw=1.5)
ax.set_title(title)
ax.legend()
ax.grid(alpha=.3)
# x 轴：246 个日期只留 ~8 个刻度（⛔ 全量堆叠）
step_x = max(1, len(rb.track) // 8)
ax.set_xticks([t for i, (t, _) in enumerate(rb.track) if i % step_x == 0])
ax.set_xticklabels([t[5:] for i, (t, _) in enumerate(rb.track) if i % step_x == 0],
                   rotation=0, fontsize=8)
fig.tight_layout()
fig.savefig(OUT / "first_nav_curves.png", dpi=120)

payload = {"ran_at": datetime.now(timezone.utc).isoformat(), "symbols": SYMS,
           "window": [LO, HI], "universe_vintage": VINTAGE, "survivorship_flag": True,
           "cjk_font": CJK or "ASCII-fallback", "summary": summary}
(OUT / "nav_curves_summary.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False)[:1200])
p = OUT / "first_nav_curves.png"
print("PNG:", p.exists(), p.stat().st_size if p.exists() else 0)
