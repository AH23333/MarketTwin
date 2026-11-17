# scripts/serve.py —— 一键启动（B174/D185 体验反馈批——用户令「启动前后端两个即可」）。
# 单命令 = 起 API（packages/api/server.py——OS 随机端口）+ 起 web 静态面
# （apps/web——空闲端口现选）+ 开浏览器 + 控制台打印 secret/URL。
# secret 口径（D55 延续）：env MARKETTWIN_SERVER_SECRET 优先；
# 缺省读 secrets/local_server_secret.txt（.gitignore 已盖 secrets/——
# 本地复用免每次重输，⛔ 入库）；两者皆无 ⇒ secrets.token_hex 生成落盘。
# 子进程 stdout：PYTHONIOENCODING=utf-8 强制（Windows 管道缺省 cp936——
# 乱码曾实锤）；API 首行 = 监听行（端口现读——make_server 恒 (host, 0)）。
# Ctrl-C：双子进程 terminate 收尾（⛔ 孤儿进程留端口）。
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_ENTRY = ROOT / "packages" / "api" / "server.py"
WEB_DIR = ROOT / "apps" / "web"
SECRET_FILE = ROOT / "secrets" / "local_server_secret.txt"


def ensure_web_build() -> bool:
    """B187（A1）：main.js 是 gitignored 编译产物——fresh clone 缺件时浏览器开的是
    死页（index.html 引 ./main.js 404，无任何编译期诊断）。启动前自检：缺失 ⇒
    自动 npx tsc -p apps/web 编译；npx 不在/编译失败 ⇒ 明确报错退出（⛔ 静默开死页）。"""
    mainjs = WEB_DIR / "main.js"
    if mainjs.exists():
        return True
    npx = shutil.which("npx")
    if not npx:
        print("⛔ 前端产物 apps/web/main.js 缺失，且未找到 npx——"
              "请安装 Node.js 后重跑，或手动编译：cd apps/web && npx tsc", flush=True)
        return False
    print("· apps/web/main.js 缺失——自动编译前端（npx tsc -p apps/web）…", flush=True)
    try:
        r = subprocess.run([npx, "tsc", "-p", str(WEB_DIR)],
                           cwd=str(ROOT), timeout=300)
    except subprocess.TimeoutExpired:
        print("⛔ 前端编译超时（>300s）——请手动编译：cd apps/web && npx tsc", flush=True)
        return False
    if r.returncode != 0 or not mainjs.exists():
        print("⛔ 前端编译失败——请手动排查：cd apps/web && npx tsc", flush=True)
        return False
    print("✓ 前端编译完成", flush=True)
    return True


def load_or_make_secret() -> str:
    env = os.environ.get("MARKETTWIN_SERVER_SECRET", "").strip()
    if env:
        return env
    SECRET_FILE.parent.mkdir(exist_ok=True)
    if SECRET_FILE.exists():
        v = SECRET_FILE.read_text(encoding="utf-8").strip()
        if v:
            return v
    v = "mt-local-" + secrets.token_hex(8)
    SECRET_FILE.write_text(v, encoding="utf-8")
    return v


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def main() -> int:
    if not API_ENTRY.exists():
        print(f"⛔ 未找到 API 入口：{API_ENTRY}", flush=True)
        return 2
    if not ensure_web_build():
        return 2
    secret = load_or_make_secret()
    env = dict(os.environ, MARKETTWIN_SERVER_SECRET=secret,
               PYTHONIOENCODING="utf-8")
    api = subprocess.Popen(
        [sys.executable, str(API_ENTRY)],
        cwd=str(ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace")
    first = api.stdout.readline() if api.stdout else ""
    m = re.search(r"127\.0\.0\.1:(\d+)", first)
    if not m:
        api.terminate()
        print(f"⛔ API 首行未含监听端口（读到：{first!r}）——见上方输出", flush=True)
        return 2
    api_port = int(m.group(1))

    def drain() -> None:
        assert api.stdout is not None
        for line in api.stdout:
            sys.stdout.write("[api] " + line)
            sys.stdout.flush()

    threading.Thread(target=drain, daemon=True).start()

    web_port = free_port()
    web = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(web_port),
         "--directory", str(WEB_DIR)],
        cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)

    url = f"http://127.0.0.1:{web_port}/?src=api&port={api_port}"
    print("=" * 64, flush=True)
    print(f"  secret（「交易台」顶部输入）: {secret}", flush=True)
    print(f"  游戏界面: {url}", flush=True)
    print(f"  API（纯 JSON）: http://127.0.0.1:{api_port}/", flush=True)
    print("  Ctrl-C 停止全部", flush=True)
    print("=" * 64, flush=True)
    try:
        webbrowser.open(url)
    except Exception:
        pass    # 无头/无默认浏览器——URL 已打印，手点即可
    try:
        api.wait()
    except KeyboardInterrupt:
        pass
    finally:
        api.terminate()
        web.terminate()
        try:
            api.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api.kill()
        try:
            web.wait(timeout=5)
        except subprocess.TimeoutExpired:
            web.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
