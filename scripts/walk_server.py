#!/usr/bin/env python3
"""scripts/walk_server.py —— 可复启的本地走查底座（B299/GW-12）。

为什么存在：历轮 UI 走查的起服脚本只留在 %TEMP%，清理后「可复启」只剩散文；
且直接用 data/api_models.db 会在走查中污染生产账户。本脚本把固定配方入库：

  * 账户库：复制 --source-db（默认 data/api_models.db）到 --state-dir 后使用；
    源库缺席则在 state-dir 新建。⛔ 绝不直接打开生产账户库写入。
  * 行情：只读打开 data/market.duckdb（可用 --market-db 改路径）。
  * 快照：默认读仓库 probes/（只读；⛔ 重产/改写）。
  * API 端口由 OS 分配；可选静态 web 端口（--web-port 0 = 分配；--no-web 关闭）。
  * 启动后向 stdout 打印一行 WALK_STATE=<json>，并写 state.json 到 state-dir。

用法（PowerShell）：
  python scripts/walk_server.py --state-dir $env:TEMP\\mt-walk --web-port 8818
随后打开输出中的 url；Ctrl-C 停止。走查数据保留在 state-dir，便于复查。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def prepare_state_dir(source_db: Path, state_dir: Path) -> Path:
    """复制源账户库到走查目录；源不存在 ⇒ 返回目标路径由服务端新建。

    目标已存在时保留（同一次走查可重启续看）；--fresh 由调用方先清空/另指目录。
    复制使用 shutil.copy2（SQLite 源库若有 WAL，走查只要求最近检查点状态——
    生产服务停写时复制；运行中走查请用 SQLite backup API 的专用快照，不在本脚本
    假设内）。"""
    state_dir.mkdir(parents=True, exist_ok=True)
    target = state_dir / "api_models.db"
    if not target.exists() and source_db.exists():
        shutil.copy2(source_db, target)
    return target


def main() -> int:
    ap = argparse.ArgumentParser(description="MarketTwin 走查服务（隔离账户库副本）")
    ap.add_argument("--state-dir", type=Path, required=True,
                    help="走查数据目录（账户库副本/state.json；⛔ 指生产 data/）")
    ap.add_argument("--source-db", type=Path, default=ROOT / "data" / "api_models.db",
                    help="账户库复制源（默认生产库；只复制不写入）")
    ap.add_argument("--market-db", type=Path, default=ROOT / "data" / "market.duckdb",
                    help="LIVE 行情库（只读消费）")
    ap.add_argument("--probes", type=Path, default=ROOT / "probes",
                    help="盲盘/合成快照根（只读）")
    ap.add_argument("--secret", default="walk-secret",
                    help="走查管理口令（默认仅本地演示；⛔ 用于生产）")
    ap.add_argument("--web-port", type=int, default=0,
                    help="静态 web 端口；0 = 自动分配（默认）")
    ap.add_argument("--no-web", action="store_true", help="只起 API，不起静态 web")
    args = ap.parse_args()

    if args.state_dir.resolve() == (ROOT / "data").resolve():
        ap.error("--state-dir ⛔ 指向 data/（走查会写账户库——请用独立临时目录）")

    sys.path.insert(0, str(ROOT / "packages"))
    from api.server import make_server
    from store import Store

    db = prepare_state_dir(args.source_db, args.state_dir)
    live = Store(args.market_db) if args.market_db.exists() else None
    api = make_server(probes_root=args.probes, db_path=db, secret=args.secret,
                      live_store=live)
    api_port = api.server_address[1]
    api_thread = threading.Thread(target=api.serve_forever, daemon=True)
    api_thread.start()

    web = None
    web_port = None
    if not args.no_web:
        handler = partial(SimpleHTTPRequestHandler,
                          directory=str(ROOT / "apps" / "web"))
        web = ThreadingHTTPServer(("127.0.0.1", args.web_port), handler)
        web_port = web.server_address[1]
        threading.Thread(target=web.serve_forever, daemon=True).start()

    state = {
        "api_port": api_port,
        "web_port": web_port,
        "url": (f"http://127.0.0.1:{web_port}/index.html?src=api&port={api_port}"
                if web_port else None),
        "api_root": f"http://127.0.0.1:{api_port}/",
        "db_copy": str(db),
        "source_db": str(args.source_db),
        "market_db": str(args.market_db),
        "probes": str(args.probes),
        "secret": args.secret,
    }
    (args.state_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WALK_STATE=" + json.dumps(state, ensure_ascii=False), flush=True)
    try:
        api_thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        api.shutdown()
        if web is not None:
            web.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
