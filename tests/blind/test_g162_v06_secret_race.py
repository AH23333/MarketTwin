# G162 证人：B260/V-06 收口——load_or_make_blind_secret 并发首跑竞态（zcode 卷 09
# V-06：check-then-write 非原子——两进程同时无文件首跑 ⇒ 各生成不同 token_hex ⇒
# 后写者覆盘 ⇒ 先跑管道持被覆盖的钥产快照 ⇒ 快照钥与落盘钥分裂、复验红）。
# 修法（D266）：tmp 全量先写 + os.link 独占原子发布——恰一进程赢发布权（发布
# 即含全量内容 ⛔ O_EXCL 裸建「创建-写入空窗」被 exists 支读成空壳遭覆写分裂，
# 8 线程锤全量实跑抓获）；输家让位读赢家值（⛔ 各写各值）；空壳 = degenerate
# 再生（G131 契约）。
# 臂序：① 独占发布正件（fresh 生成落盘一致 + 二读复用）
#       ② 竞态注入输家让位（exists 打桩注 check 时刻无文件 + 对端已发布 ⇒
#          让位读对端值、盘值不被覆写——原伤形态「各写各值」注入下必现）
#       ③ 空壳再生契约（盘上空壳 ⇒ 原子覆写再生——G131 单线程语义）
#       ④ 8 线程 barrier 并发首跑锤（恰一胜者——全员返回同值 == 盘值）
#       ⑤ 源码锚（link 独占发布/让位/原子覆写在位）
# 变异臂：MA 输家让位退场（return cur → return v）⇒ ②④红；MB 独占发布退场
#         （os.link → os.replace——发布权不再互斥）⇒ ②④⑤红；MC 空壳再生
#         落盘退场（_atomic_write → pass）⇒ ③红。
import threading
from pathlib import Path

from blind.obfuscate import load_or_make_blind_secret

ROOT = Path(__file__).resolve().parents[2]
OBFUSCATE_SRC = (ROOT / "packages" / "blind" / "obfuscate.py").read_text(encoding="utf-8")

PEER_WIN = "mt-blind-peer-winner-v06-g162-0001"   # 对端已发布值（≥16 过强度闸）


def test_g162_exclusive_publish_wins_and_persists(monkeypatch, tmp_path):
    """臂①：fresh 路径首跑——独占发布 + 落盘一致 + 口径达标。"""
    f = tmp_path / "s.txt"
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    v = load_or_make_blind_secret(f)
    assert v.startswith("mt-blind-")                    # token_hex 生成口径
    assert len(v) >= 16                                  # BLIND_SECRET_MIN_LEN 闸
    assert f.read_text(encoding="utf-8").strip() == v    # 落盘 == 返回值（⛔ 分裂）
    assert load_or_make_blind_secret(f) == v             # 二读复用（单源）
    assert not list(tmp_path.glob("*.tmp"))              # tmp 清理净（finally unlink）


def test_g162_race_injection_loser_yields_to_winner(monkeypatch, tmp_path):
    """臂②：竞态注入——exists 打桩注「check 时刻无文件」+ 对端已发布 ⇒
    我方进生成支、link 落败、让位读对端值（原伤形态下此处各写各值必分裂）。"""
    f = tmp_path / "s.txt"
    f.write_text(PEER_WIN, encoding="utf-8")             # 对端已独占发布
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    real_exists = Path.exists

    def fake_exists(self):
        if self == f:
            return False                                 # 注入 check 时刻无文件（竞态窗）
        return real_exists(self)

    monkeypatch.setattr(Path, "exists", fake_exists)
    got = load_or_make_blind_secret(f)
    assert got == PEER_WIN                               # 输家让位读赢家值 ⛔ 各写各值
    assert f.read_text(encoding="utf-8").strip() == PEER_WIN   # 盘值不被输家覆写


def test_g162_empty_shell_regeneration_contract(monkeypatch, tmp_path):
    """臂③：盘上空壳（degenerate）——原子覆写再生（G131 单线程契约 e2e）。"""
    f = tmp_path / "s.txt"
    f.write_text("", encoding="utf-8")                   # 空壳（无钥）
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    v = load_or_make_blind_secret(f)
    assert v.startswith("mt-blind-")                     # 再生口径
    assert f.read_text(encoding="utf-8").strip() == v    # 原子覆写落盘 == 返回值
    assert load_or_make_blind_secret(f) == v             # 再生后单源复用


def test_g162_concurrent_first_run_single_winner(monkeypatch, tmp_path):
    """臂④：8 线程 barrier 同步首跑——恰一胜者，全员返回同值 == 盘值
    （link 发布含全量内容——⛔ O_EXCL 空窗被 exists 支读成空壳遭覆写分裂）。"""
    f = tmp_path / "s.txt"
    monkeypatch.delenv("MARKETTWIN_BLIND_SECRET", raising=False)
    n = 8
    barrier = threading.Barrier(n)
    results = [None] * n

    def worker(i):
        barrier.wait()
        results[i] = load_or_make_blind_secret(f)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    disk = f.read_text(encoding="utf-8").strip()
    assert disk.startswith("mt-blind-")                  # 生成口径未被污染
    assert all(r == disk for r in results)               # 全员同值 == 盘值 ⛔ 钥分裂
    assert not list(tmp_path.glob("*.tmp"))              # 输家 tmp 清理净


def test_g162_source_anchors_v06_race_protocol():
    """臂⑤：源码锚——V-06 竞态协议三件在位（MA/MB/MC 变异锚定）。"""
    assert "os.link(tmp, p)" in OBFUSCATE_SRC            # 独占原子发布（MB 锚）
    assert "return cur" in OBFUSCATE_SRC                 # 输家让位（MA 锚）
    assert "os.replace(tmp, p)" in OBFUSCATE_SRC         # 原子覆写（MC 锚）
