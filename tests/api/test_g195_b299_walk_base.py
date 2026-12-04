# tests/api/test_g195_b299_walk_base.py —— G195 可复启走查底座 + 治理声明棘轮（B299）
# ① scripts/walk_server.py 在位且默认复制源库到独立 state-dir（⛔ 直接写生产库）；
# ② --state-dir=data/ 显式拒绝；③ 头部「现读」声明不再宣称冻结的旧最大值；
# ④ 死通道/脆弱测试锚已退场（B298/GW-08/09/10 随动）。
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_g195_1_walk_server_isolated_copy(tmp_path):
    """① 源库复制到 state-dir；启动后 state.json 指向副本（⛔ 源路径当 db）。"""
    script = ROOT / "scripts" / "walk_server.py"
    assert script.exists()
    src = tmp_path / "src.db"
    src.write_bytes(b"not-a-real-sqlite-db-for-copy-check")
    state = tmp_path / "walk"
    # 只测 prepare_state_dir（避免起 HTTP/打开伪 SQLite）
    code = (
        "import sys; sys.path.insert(0, %r);"
        "from scripts.walk_server import prepare_state_dir;"
        "from pathlib import Path;"
        "p=prepare_state_dir(Path(%r), Path(%r));"
        "print(p); print(p.read_bytes())"
    ) % (str(ROOT), str(src), str(state))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                       text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    assert lines[0] == str(state / "api_models.db")
    assert lines[1] == "b'not-a-real-sqlite-db-for-copy-check'"


def test_g195_2_reject_data_state_dir():
    """② state-dir 指向仓库 data/ ⇒ argparse error（退出码 2）。"""
    script = ROOT / "scripts" / "walk_server.py"
    r = subprocess.run([sys.executable, str(script),
                        "--state-dir", str(ROOT / "data"), "--no-web"],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == 2
    assert "⛔ 指向 data" in r.stderr


def test_g195_3_governance_headers_not_frozen_legacy():
    """③ GW-01/02：旧头部「最大 G083/K023」不再作为现读值宣称。"""
    g05 = (ROOT / "work" / "05-验收名册.md").read_text(encoding="utf-8")
    g03 = (ROOT / "work" / "03-踩坑记录.md").read_text(encoding="utf-8")
    assert "当前最大 **G083**" not in g05
    assert "当前最大 **K023**" not in g03


def test_g195_4_dead_html_channel_removed():
    """④ GW-10：el() 零调用 html 通道退场（innerHTML 其他显式渲染点不受影响）。"""
    ui = (ROOT / "apps" / "web" / "src" / "ui.ts").read_text(encoding="utf-8")
    assert "opts?.html" not in ui and 'html?: string' not in ui
