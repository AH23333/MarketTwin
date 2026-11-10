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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SEASON_RE = re.compile(r"^S\d{4}Q[1-4]$")

_DDL = """
CREATE TABLE IF NOT EXISTS models (
  strategy_hash TEXT NOT NULL, params_hash TEXT NOT NULL, season_id TEXT NOT NULL,
  feature_versions TEXT NOT NULL, experiment_N INTEGER NOT NULL, frozen_at TEXT NOT NULL,
  PRIMARY KEY (strategy_hash, params_hash, season_id)
);
"""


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
                if audit.get("leak_clean") is not True:
                    raise ValueError(
                        f"{d.parent.name} ⛔ leak_clean≠True——脏快照 ⛔ 服务（I6）")
            return snap
    raise LookupError(f"season {season_id} ⛔ 无快照")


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


def make_handler(*, probes_root: Path, db_path: Path, secret: str):
    """工厂（证人注入 tmp 零外部依赖——⛔ 证人读 data//probes 实物）。"""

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
                    con.execute(_DDL)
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
                return self._json(200, {"official": {k2: str(v2) for k2, v2 in r["official"].items()},
                                        "divergence": r["divergence"],
                                        "diverged": r["diverged"],
                                        "recompute": "server-side（D71——快照等权组合）"})
            if len(parts) == 3 and parts[0] == "season" and parts[2] == "rank":
                # D72：**blind_percentile = 服务端重算**（B040 的 body 传 percentile 口径废止——
                #      BLIND 盘演示池分位（B033 season_e2e 同构）；synth/live α 维持 body 传入
                #      ⛔ 演示口径注记——实验层接线（SYNTH/LIVE 盘策略跑分）M4 续）
                from season.rank import assert_rank_purity, official_rank
                for k in ("synth_alpha", "live_alpha"):
                    if k not in body:
                        return self._json(400, {"error": f"body ⛔ 缺 {k}"})
                try:
                    snap = _load_snapshot(Path(probes_root), sid)
                except LookupError as e:
                    return self._json(404, {"error": str(e)})
                except ValueError as e:
                    return self._json(503, {"error": str(e)})
                try:
                    pct = _recompute_percentile(snap["blind_bars"])
                    r = official_rank(pct, body["synth_alpha"], body["live_alpha"])
                    assert_rank_purity(r)                    # G047 purity 服务面复验
                except ValueError as e:
                    return self._json(400, {"error": str(e)})
                return self._json(200, {"official": {"value": str(r["official"]["value"]),
                                                     "source": r["official"]["source"]},
                                        "diagnostics": {k2: str(v2) for k2, v2
                                                        in r["diagnostics"].items()},
                                        "recompute": "server-side（D72——BLIND 演示池分位）"})
            return self._json(404, {"error": "not found"})

    return Handler


def make_server(*, probes_root: Path, db_path: Path, secret: str,
                host: str = "127.0.0.1", tls_cert: str | None = None,
                tls_key: str | None = None):
    """D67 绑定口径：⛔ 非 127.0.0.1 绑定 ⛔ 无 TLS（生产防线）——TLS 证书经参数/env 注入。"""
    handler = make_handler(probes_root=probes_root, db_path=db_path, secret=secret)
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
    cert = os.environ.get("MARKETTWIN_TLS_CERT") or None
    key = os.environ.get("MARKETTWIN_TLS_KEY") or None
    srv = make_server(probes_root=root / "probes",
                      db_path=root / "data" / "api_models.db", secret=sec,
                      host=os.environ.get("MARKETTWIN_BIND", "127.0.0.1"),
                      tls_cert=cert, tls_key=key)
    port = srv.server_address[1]
    scheme = "https" if (cert and key) else "http"
    print(f"markettwin-api MVP listening on {scheme}://127.0.0.1:{port}（D67——"
          f"TLS {'ON' if scheme == 'https' else 'OFF（⛔ 仅 127.0.0.1）'}；生产部署口径随 M4）",
          flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()