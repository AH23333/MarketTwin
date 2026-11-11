# M4 API 层 MVP（D65）：标准库 http.server（零依赖——前端 zero-npm 哲学一致）。
# **D55 遗留兑现：server_secret 生产化**——secret 来源 = 环境变量 MARKETTWIN_SERVER_SECRET
#   （⛔ 硬编码演示值；⛔ 进日志/响应体；MVP 明文 header 传输——生产 TLS/HTTPS 随 M4 演进注记）。
# MVP 端点：GET /health、GET /season/{sid}/snapshot（BLIND 混淆面服务——leak_clean ⛔ 服务脏快照）、
#   GET /season/{sid}/reveal/{n}（揭示调度确定性）、POST /season/{sid}/freeze（写端点 secret 校验代表
#   ——settle/rank 接线 M4 续刀）。season_id 白名单（SYYYYQN——⛔ 路径穿越）。
# I6：snapshot 为 BLIND 混淆面（⛔ 原始 symbol/ts——服务前校验 audit leak_clean）。
# I4：冻结走服务端权威（frozen_at 服务端注入当前时刻——模块 ⛔ 取时钟纪律不适用于 API 网关层）。
import json
import os
import re
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SEASON_RE = re.compile(r"^S\d{4}Q[1-4]$")

_DDL = """
CREATE TABLE IF NOT EXISTS models (
  strategy_hash TEXT NOT NULL, params_hash TEXT NOT NULL, season_id TEXT NOT NULL,
  feature_versions TEXT NOT NULL, experiment_N INTEGER NOT NULL, frozen_at TEXT NOT NULL,
  PRIMARY KEY (strategy_hash, params_hash, season_id)
);
CREATE TABLE IF NOT EXISTS loans (
  season_id TEXT NOT NULL PRIMARY KEY,
  loan_principal TEXT NOT NULL, interest_accrued TEXT NOT NULL, daily_rate TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS account_states (
  season_id TEXT NOT NULL PRIMARY KEY,
  account_id TEXT NOT NULL, cash TEXT NOT NULL,
  positions TEXT NOT NULL,
  loan_principal TEXT NOT NULL, loan_interest_accrued TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
"""


def _load_account(con: sqlite3.Connection, sid: str):
    """D102：账户状态加载（account_states 表——无行 = 默认初始态 cash 100 万/loan 零——
    D102 裁决）。positions = JSON 序列化反解（Decimal→str D39 精度语义）。"""
    from decimal import Decimal as _D
    from kernel.types import AccountState, Position
    row = con.execute("SELECT account_id, cash, positions, loan_principal,"
                      " loan_interest_accrued FROM account_states"
                      " WHERE season_id=?", (sid,)).fetchone()
    if row is None:
        return AccountState(account_id="acct-" + sid, season_id=sid)   # 默认初始态
    positions = tuple(Position(symbol_id=p["symbol_id"], qty=int(p["qty"]),
                               avail_qty=int(p["avail_qty"]),
                               bought_today=int(p["bought_today"]),
                               cost_basis=_D(p["cost_basis"]))
                      for p in json.loads(row[2]))
    return AccountState(account_id=row[0], season_id=sid, cash=_D(row[1]),
                        positions=positions, loan_principal=_D(row[3]),
                        loan_interest_accrued=_D(row[4]))


def _save_account(con: sqlite3.Connection, sid: str, st) -> None:
    """D102：账户状态保存（Decimal→str D39 精度语义 + positions JSON 序列化——
    B041/B070 教训：写后回读由调用方负责）。"""
    import datetime as _dt
    positions_json = json.dumps(
        [{"symbol_id": p.symbol_id, "qty": p.qty, "avail_qty": p.avail_qty,
          "bought_today": p.bought_today, "cost_basis": str(p.cost_basis)}
         for p in st.positions], sort_keys=True)
    con.execute("INSERT OR REPLACE INTO account_states VALUES (?,?,?,?,?,?,?)",
                (sid, st.account_id, str(st.cash), positions_json,
                 str(st.loan_principal), str(st.loan_interest_accrued),
                 _dt.datetime.now(_dt.timezone.utc).isoformat()))


def server_secret() -> str:
    """D55 生产化：secret ⛔ 硬编码（B028 的 demo 值 ⛔ 复用为 API secret）。"""
    s = os.environ.get("MARKETTWIN_SERVER_SECRET", "")
    if not s:
        raise RuntimeError(
            "MARKETTWIN_SERVER_SECRET ⛔ 未设置（D55——secret 来源 = 环境变量，⛔ 硬编码）")
    return s


def _load_snapshot(probes_root: Path, season_id: str) -> dict:
    """probes 扫描 season_id 匹配的快照（MVP 注册口径——生产 = 对象存储/库）；
    ⛔ 服务脏快照（audit.leak_clean 必须为 True——I6 服务面防线）。"""
    for d in sorted(probes_root.glob("*/snapshot.json")):
        try:
            snap = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if snap.get("season_id") == season_id:
            audit_p = d.parent / "audit.json"
            if audit_p.exists():
                audit = json.loads(audit_p.read_text(encoding="utf-8"))
                # B055 兼容修复：audit 两种形态等价读数（B043 重产版 = 嵌套 leak_scan.clean——
                # 管道产物形态演进，服务面适配 ⛔ 改产物迁就；防线语义不变 = 泄漏扫描必须通过）
                clean = audit.get("leak_clean") is True or \
                    audit.get("leak_scan", {}).get("clean") is True
                if not clean:
                    raise ValueError(
                        f"{d.parent.name} ⛔ leak_clean≠True——脏快照 ⛔ 服务（I6）")
            return snap
    raise LookupError(f"season {season_id} ⛔ 无快照")


def _load_synth_snapshot(probes_root: Path, season_id: str) -> dict:
    """D83：SYNTH 盘快照注册口径（probes 扫描——与 _load_snapshot 同构）。合成数据
    ⛔ I6 语义（合成盘无原始 symbol 泄漏概念——audit 不强制）；synth_bars = synth
    生成器产物（pipelines/alpha_scan.py 落盘——演示口径 ⛔ 当实时成分）。"""
    for d in sorted(probes_root.glob("*/synth_snapshot.json")):
        try:
            snap = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if snap.get("season_id") == season_id:
            return snap
    raise LookupError(f"season {season_id} ⛔ 无 SYNTH 快照"
                      f"（synth_snapshot.json——先跑 pipelines/alpha_scan.py）")


def _load_live_scan(probes_root: Path, season_id: str) -> dict:
    """D83：LIVE 盘窗口注册口径（probes 扫描——window + symbols 元数据 ⛔ bars 本体，
    真数据只进 data/）；bars 服务端从 live_store 现读重算（⛔ 读注册文件里的预计算 α）。"""
    for d in sorted(probes_root.glob("*/live_scan.json")):
        try:
            scan = json.loads(d.read_text(encoding="utf-8"))
        except Exception:
            continue
        if scan.get("season_id") == season_id:
            w = scan.get("window")
            if not (isinstance(w, list) and len(w) == 2
                    and isinstance(scan.get("symbols"), list) and scan["symbols"]):
                raise ValueError(
                    f"{d.parent.name} live_scan ⛔ 结构（window[2] + symbols 非空）")
            return scan
    raise LookupError(f"season {season_id} ⛔ 无 live_scan 注册"
                      f"（先跑 pipelines/alpha_scan.py）")


def _recompute_metrics(blind_bars):
    """D71 服务端重算：等权组合日收益 → sharpe/cum_ret/max_dd（Decimal 原生——D39 ⛔ float 污染）。
    数据源 = BLIND 混淆面快照（I6 服务面——rand_id ⛔ 原始 symbol；等权收益对 rand_id 排序不敏感）。
    与 B033 season_e2e._metrics 同构（等权组合口径——⛔ 另立第二套策略口径）。"""
    import numpy as np
    from decimal import Decimal as _D
    tss = sorted({str(b["ts"]) for b in blind_bars})
    syms = sorted({str(b["symbol_id"]) for b in blind_bars})
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in blind_bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("快照 ⛔ 缺格（每 symbol×ts 必须齐——重算前提）")
    R = px[1:] / px[:-1] - 1.0
    r = R.mean(axis=1)                                   # 等权组合日收益
    sd = float(r.std())
    sharpe = float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0
    cum = float(np.prod(1.0 + r) - 1.0)
    eq = np.cumprod(1.0 + r)
    peak = np.maximum.accumulate(eq)
    mdd = float(((eq - peak) / peak).min())
    return {"sharpe": _D(str(round(sharpe, 6))),
            "cum_ret": _D(str(round(cum, 6))),
            "max_dd": _D(str(round(mdd, 6)))}


def _recompute_percentile(blind_bars):
    """D72 服务端重算：BLIND 盘演示池分位（主策略等权 + 4 随机权重基准——B033 season_e2e
    池语义同构 ⛔ 另立第二套口径；seed 固定 33000+k 可复现）。Decimal 原生 round 4。"""
    import numpy as np
    from decimal import Decimal as _D
    tss = sorted({str(b["ts"]) for b in blind_bars})
    syms = sorted({str(b["symbol_id"]) for b in blind_bars})
    tp = {t: i for i, t in enumerate(tss)}
    sp = {s: j for j, s in enumerate(syms)}
    px = np.full((len(tss), len(syms)), np.nan)
    for b in blind_bars:
        px[tp[str(b["ts"])], sp[str(b["symbol_id"])]] = float(b["close"])
    if np.isnan(px).any():
        raise ValueError("快照 ⛔ 缺格（每 symbol×ts 必须齐——重算前提）")
    R = px[1:] / px[:-1] - 1.0

    def sharpe_of(w):
        r = R @ (np.asarray(w) / len(w))
        sd = float(r.std())
        return float(r.mean() / sd * np.sqrt(len(r))) if sd > 0 else 0.0

    main = sharpe_of(np.ones(px.shape[1]))
    bench = [sharpe_of(np.random.default_rng(33000 + k).uniform(0.2, 1.8, px.shape[1]))
             for k in range(4)]
    below = sum(1 for v in bench if v < main)
    pct = below / len(bench) if bench else 1.0
    return _D(str(round(min(max(pct, 0.0), 1.0), 4)))


def make_handler(*, probes_root: Path, db_path: Path, secret: str, live_store=None):
    """工厂（证人注入 tmp 零外部依赖——⛔ 证人读 data//probes 实物）。
    live_store = LIVE 盘只读 Store（D83——rank 端点 live_alpha 服务端重算数据源；
    None ⇒ rank 503——生产 main() 注入 market.duckdb，⛔ rank 走无 live_store 实例）。"""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):        # ⛔ secret 进日志（MVP 静默访问日志）
            pass

        def _json(self, code: int, obj: dict):
            body = json.dumps(obj, ensure_ascii=False, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            # D73 CORS（MVP 本地演示口径——⛔ 生产 CORS 策略随 M4 收紧：白名单 origin/凭证语义）
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            # D73 CORS 预检：跨源 POST 的 X-Server-Secret/Content-Type 头需预检放行
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Server-Secret")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _check_secret(self) -> bool:
            return self.headers.get("X-Server-Secret", "") == secret

        def do_GET(self):
            parts = [p for p in self.path.split("/") if p]
            try:
                if parts == ["health"]:
                    return self._json(200, {"ok": True, "service": "markettwin-api",
                                            "mvp": True})
                if parts == ["probes", "teaching-demo"]:
                    # B041/D68：教学关演示审计只读端点（摘要口径——⛔ 真数据；先跑 pipelines/teaching_demo.py）
                    audit_p = Path(probes_root) / "b037-teaching-demo" / "audit.json"
                    if not audit_p.exists():
                        return self._json(404, {"error": "teaching-demo audit ⛔ 无（先跑 pipelines/teaching_demo.py）"})
                    return self._json(200, json.loads(audit_p.read_text(encoding="utf-8")))
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "snapshot":
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    try:
                        snap = _load_snapshot(Path(probes_root), sid)
                    except LookupError as e:
                        return self._json(404, {"error": str(e)})
                    except ValueError as e:
                        return self._json(503, {"error": str(e)})
                    return self._json(200, snap)
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "account":
                    # D102 一期：账户状态读端点（⛔ secret——快照同款公开语义——前端面板
                    # 数据源升级预留——nav/强平仪表 ⛔ 假接线注记延续）。
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    con = sqlite3.connect(str(db_path))
                    con.executescript(_DDL)
                    st = _load_account(con, sid)
                    con.close()
                    return self._json(200, {
                        "season_id": sid, "account_id": st.account_id,
                        "cash": str(st.cash),
                        "positions": [{"symbol_id": p.symbol_id, "qty": p.qty,
                                       "cost_basis": str(p.cost_basis)}
                                      for p in st.positions],
                        "loan_principal": str(st.loan_principal),
                        "loan_interest_accrued": str(st.loan_interest_accrued),
                        "nav": str(st.nav())})
                if len(parts) == 3 and parts[0] == "season" and parts[2] == "loan":
                    # D100 四期（D96 兑现）：贷款状态读端点（⛔ secret——快照同款公开语义）；
                    # **D102 改造：数据源 = account_states（loans 表退役——⛔ 双写漂移——
                    # D102 裁决：读写全改 account_states，loans 表结构保留历史兼容 ⛔ 读写）**；
                    # 强平仪表 ⛔ 假接线注记延续（真接线 = D102 GET /account——前端升级留四期后）。
                    from kernel.loan import DAILY_RATE   # ⛔ 分支作用域陷阱（B070 body 同族）
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    con = sqlite3.connect(str(db_path))
                    con.executescript(_DDL)
                    st = _load_account(con, sid)
                    con.close()
                    return self._json(200, {"season_id": sid,
                                            "loan_principal": str(st.loan_principal),
                                            "interest_accrued": str(st.loan_interest_accrued),
                                            "daily_rate": str(DAILY_RATE),
                                            "updated_at": None})   # D102：实时视图（无独立 updated_at）
                if (len(parts) == 4 and parts[0] == "season" and parts[2] == "reveal"
                        and parts[3].isdigit()):
                    sid = parts[1]
                    if not SEASON_RE.fullmatch(sid):
                        return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                    from season.reveal import reveal_schedule
                    n = int(parts[3])
                    if not 1 <= n <= 250:
                        return self._json(400, {"error": "n ⛔ ∉ [1,250]"})
                    return self._json(200, {"season_id": sid, "schedule": reveal_schedule(sid, n)})
                return self._json(404, {"error": "not found"})
            except Exception as e:                       # ⛔ 栈泄漏（内部错误归一 500）
                return self._json(500, {"error": "internal"})

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                n = 0
            raw_body = self.rfile.read(n) if n else b""   # 先消费 body（⛔ 未读即响应 ⇒ 连接重置）
            parts = [p for p in self.path.split("/") if p]
            if len(parts) == 3 and parts[0] == "season" and parts[2] in ("freeze", "settle", "rank"):
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})   # ⛔回显 secret 值
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:
                    body = json.loads(raw_body or b"{}")
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if parts[2] == "freeze":
                    for k in ("strategy_hash", "params_hash", "feature_versions",
                              "experiment_N"):
                        if k not in body:
                            return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                    import datetime as dt
                    con = sqlite3.connect(str(db_path))
                    con.executescript(_DDL)
                    row = con.execute(
                        "SELECT experiment_N FROM models WHERE strategy_hash=? AND params_hash=?"
                        " AND season_id=?", (str(body["strategy_hash"]), str(body["params_hash"]),
                                             sid)).fetchone()
                    frozen_at = dt.datetime.now(dt.timezone.utc).isoformat()   # 服务端权威（I4）
                    if row is not None:
                        con.close()
                        return self._json(200, {"idempotent": True,
                                                "experiment_N": row[0],
                                                "season_id": sid})             # N 继承（G045）
                    con.execute("INSERT INTO models VALUES (?,?,?,?,?,?)",
                                (str(body["strategy_hash"]), str(body["params_hash"]), sid,
                                 json.dumps(body["feature_versions"], sort_keys=True),
                                 int(body["experiment_N"]), frozen_at))
                    con.commit()
                    con.close()
                    return self._json(200, {"idempotent": False, "season_id": sid,
                                            "frozen_at": frozen_at})
            if len(parts) == 4 and parts[0] == "season" and parts[2] == "loan" \
                    and parts[3] in ("borrow", "repay"):
                # D102 一期（D96 兑现）：贷款端点 **真联动**（D98 cash 占位 bypass 收缩注记
                # 兑现——账户状态持久化 account_states 表——cash 真联动 ✓——repay 的 cash
                # 约束真生效：cash 不足 ⇒ 部分还款 min（两融语义——D97 语义在真联动下成立））；
                # ⛔ loans 表退役（D102 裁决：读写全改 account_states——⛔ 双写漂移——loans 表
                # 结构保留历史兼容 ⛔ 读写）；完整强平（含持仓变现）= 交易端点实现后（D102 注记）。
                if not self._check_secret():
                    return self._json(401, {"error": "⛔ secret 校验失败"})
                sid = parts[1]
                if not SEASON_RE.fullmatch(sid):
                    return self._json(400, {"error": "season_id ⛔ 格式（SYYYYQN）"})
                try:                                       # ⛔ len==4 分支不进 freeze 入口块
                    body = json.loads(raw_body or b"{}")   #    ——自带 body 解析（B070 诊断实锤）
                except Exception:
                    return self._json(400, {"error": "body ⛔ JSON"})
                if "amount" not in body:
                    return self._json(400, {"error": "body ⛔ 缺 amount"})
                from kernel.loan import apply_borrow, apply_repay
                con = sqlite3.connect(str(db_path))
                con.executescript(_DDL)
                st = _load_account(con, sid)               # D102：账户状态真加载（cash 联动 ✓）
                try:
                    st2 = (apply_borrow if parts[3] == "borrow" else apply_repay)(
                        st, body["amount"])
                except ValueError as e:
                    con.close()
                    return self._json(400, {"error": f"loan {parts[3]} ⛔ {str(e)[:120]}"})
                _save_account(con, sid, st2)               # D102：cash+loan 真联动保存
                con.commit()
                con.close()
                return self._json(200, {"season_id": sid,
                                        "action": parts[3],
                                        "cash": str(st2.cash),           # D98 收缩注记兑现
                                        "loan_principal": str(st2.loan_principal),
                                        "interest_accrued": str(st2.loan_interest_accrued)})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "settle":
                # D71：**server_rerun = 服务端重算**（B040 的 body 传 server_rerun 口径废止——
                #      D39 float 污染教训 + I4 服务端权威；数据源 = BLIND 快照，I6 服务面）
                from season.settlement import settle
                if "client_claim" not in body or not isinstance(body["client_claim"], dict):
                    return self._json(400, {"error": "body ⛔ 缺 client_claim（dict）"})
                try:
                    snap = _load_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    server_rerun = _recompute_metrics(snap["blind_bars"])
                    r = settle(body["client_claim"], server_rerun)
                except Exception as e:
                    return self._json(400, {"error": f"settle ⛔ {str(e)[:120]}"})
                # D98 二期：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——
                #      ⛔ body 传利息；强平检查 = check_margin_call 需完整 AccountState nav
                #      上下文（持仓/价格）——负债账本无持仓——留三期/四期账户状态整合
                #      （D98 范围收缩注记 ⛔ 假接线））。
                # D102：settle 贷款利息结算接线（服务端权威计息——D71/D72/D83 同族——
                #      ⛔ body 传利息；**强平检查接线**（D98 收缩注记兑现——check_margin_call
                #      基于持久化 AccountState——positions 空态下 nav = cash——**完整强平
                #      （含持仓变现）= 交易端点实现后**（D102 注记）——margin_call = 警告
                #      字段 ⛔ 自动强平执行）。
                loan_note = None
                margin_call = None
                con = sqlite3.connect(str(db_path))
                con.executescript(_DDL)
                st = _load_account(con, sid)               # D102：账户状态真加载
                if st.loan_principal + st.loan_interest_accrued > 0:
                    from kernel.loan import accrue_interest, check_margin_call
                    st2 = accrue_interest(st)              # 默认 DAILY_RATE（D97 签名）
                    _save_account(con, sid, st2)
                    loan_note = {"interest_accrued": str(st2.loan_interest_accrued),
                                 "loan_principal": str(st2.loan_principal)}
                    margin_call = check_margin_call(st2)   # D98 收缩注记兑现——检查接线
                con.commit()
                con.close()
                return self._json(200, {"official": {k2: str(v2) for k2, v2 in r["official"].items()},
                                        "divergence": r["divergence"],
                                        "diverged": r["diverged"],
                                        "loan": loan_note,
                                        "margin_call": margin_call,
                                        "recompute": "server-side（D71——快照等权组合）"})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "rank":
                # D72：blind_percentile = 服务端重算（B040 的 body 传 percentile 口径废止）；
                # D83：**synth/live α = 服务端重算**（B045 注记的 body ⛔ 演示口径废止——
                #      口径 = 各盘等权组合 sharpe（_recompute_metrics 同构复用 ⛔ 另立第二套）；
                #      数据源 = probes 注册口径：synth_snapshot.json（合成盘 bars）+
                #      live_scan.json（LIVE 盘窗口注册）+ live_store 只读现读重算）。
                from season.rank import assert_rank_purity, official_rank
                try:
                    snap = _load_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    synth_snap = _load_synth_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    scan = _load_live_scan(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                if live_store is None:
                    return self._json(503, {"error": "live_store ⛔ 未注入"
                                             "（D83——live_alpha 服务端重算需要）"})
                try:
                    pct = _recompute_percentile(snap["blind_bars"])
                    sa = _recompute_metrics(synth_snap["synth_bars"])["sharpe"]
                    rows = []
                    for s in scan["symbols"]:
                        rows.extend(live_store.read_bars("LIVE", s,
                                                         scan["window"][0],
                                                         scan["window"][1]))
                    la = _recompute_metrics([
                        {"symbol_id": str(r["symbol_id"]), "ts": str(r["ts"]),
                         "close": r["close"]} for r in rows])["sharpe"]
                    r = official_rank(pct, sa, la)
                    assert_rank_purity(r)                    # G047 purity 服务面复验
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, {"official": {"value": str(r["official"]["value"]),
                                                     "source": r["official"]["source"]},
                                        "diagnostics": {k2: str(v2) for k2, v2
                                                        in r["diagnostics"].items()},
                                        "recompute": "server-side（D72——BLIND 演示池分位；"
                                                     "D83——SYNTH/LIVE 盘等权 sharpe）"})
            return self._json(404, {"error": "not found"})

    return Handler


def make_server(*, probes_root: Path, db_path: Path, secret: str,
                host: str = "127.0.0.1", tls_cert: str | None = None,
                tls_key: str | None = None, live_store=None):
    """D67 绑定口径：⛔ 非 127.0.0.1 绑定 ⛔ 无 TLS（生产防线）——TLS 证书经参数/env 注入。"""
    handler = make_handler(probes_root=probes_root, db_path=db_path, secret=secret,
                           live_store=live_store)
    srv = ThreadingHTTPServer((host, 0), handler)
    if tls_cert and tls_key:
        import ssl
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(tls_cert, tls_key)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    elif host != "127.0.0.1":
        srv.server_close()
        raise ValueError(
            f"⛔ 绑定 {host} ⛔ 无 TLS（D67 生产防线——MARKETTWIN_TLS_CERT/KEY 注入或回退 127.0.0.1）")
    return srv


def main():
    sec = server_secret()                                # ⛔ env 缺失即拒起（D55）
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "packages"))           # 直跑场景 ⛔ 假设 path（B055）
    from store import Store
    live = Store(root / "data" / "market.duckdb")        # D83：live_alpha 数据源（只读实底）
    cert = os.environ.get("MARKETTWIN_TLS_CERT") or None
    key = os.environ.get("MARKETTWIN_TLS_KEY") or None
    srv = make_server(probes_root=root / "probes",
                      db_path=root / "data" / "api_models.db", secret=sec,
                      host=os.environ.get("MARKETTWIN_BIND", "127.0.0.1"),
                      tls_cert=cert, tls_key=key, live_store=live)
    port = srv.server_address[1]
    scheme = "https" if (cert and key) else "http"
    print(f"markettwin-api MVP listening on {scheme}://127.0.0.1:{port}（D67——"
          f"TLS {'ON' if scheme == 'https' else 'OFF（⛔ 仅 127.0.0.1）'}；生产部署口径随 M4）",
          flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()