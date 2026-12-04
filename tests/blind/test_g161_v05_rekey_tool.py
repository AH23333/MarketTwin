# G161 证人：B259/V-05 收口——rekey 旋转工具零测试 + G131 棘轮正则旁路 + 扫描面
# 目录约定三洞（zcode 卷 09 V-05：① rekey 全套（碰撞 abort/幂等密码学判定/
# audit 同源闸）无任何测试；② G131 负锚 ^SECRET\s*=\s*["\'] 被括号/间接/
# 重赋值形态绕过；③ 缺省扫描漏 apps/web/snapshot.json）。
# 臂序：① e2e 正件（原窗重钥 + 正反双证 + sentiment 连坐 + audit 连坐）
#       ② 幂等容错（已旋快照 skip——密码学判定强于审计启发）
#       ③ abort 非本 secret 产物（⛔ 100% 复原才继续——半钥快照停）
#       ④ abort 碰撞（monkeypatch rand_id 确定性碰撞）
#       ⑤ audit 同源闸（season 不符/无 season_id ⇒ ⛔ mk01_rekey 连坐）
#       ⑥ 缺省扫描面 = probes glob + apps/web/snapshot.json（B259 刀三）
#       ⑦ 源码锚（刀三 web 入扫行在位）
# 变异臂：MB 幂等分支旁路 ⇒ ②红；MC audit 同源闸旁路 ⇒ ⑤红；MD web 扫描
#         退场 ⇒ ⑥红；MA（G131 旁路重赋值）主人 = test_g131 收紧环（同批升级）。
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from blind.obfuscate import brute_force_guard, obfuscate, rand_id

ROOT = Path(__file__).resolve().parents[2]
REKEY_SRC = (ROOT / "scripts" / "rekey_blind_snapshots.py").read_text(encoding="utf-8")

_spec = importlib.util.spec_from_file_location(
    "rekey_blind_snapshots", ROOT / "scripts" / "rekey_blind_snapshots.py")
rekey_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rekey_mod)

OLD = rekey_mod.OLD_SECRET            # "demo-server-secret-B028"（旋转源——git 史公共知识）
NEW = "mt-blind-new-key-G161-0001"    # 26 字符合格新钥（> BLIND_SECRET_MIN_LEN）
CANDS = ("600519", "000001", "300750")


def _bars():
    return [
        {"symbol_id": "600519", "ts": "2026-01-05", "close": "10.5", "volume": 100},
        {"symbol_id": "600519", "ts": "2026-01-06", "close": "10.6", "volume": 101},
        {"symbol_id": "000001", "ts": "2026-01-05", "close": "20.2", "volume": 200},
    ]


def _make_snapshot(d: Path, *, season="S1", secret=OLD):
    """造一份待旋快照（secret 混淆产物）+ 同源 audit（B229 前形）。"""
    blind, sm = obfuscate(_bars(), season_id=season, secret=secret)
    snap = {"season_id": season, "blind_bars": blind, "reveal_schedule": []}
    snap["sentiment_signals"] = [
        {"rand_id": sm["symbols"]["600519"], "headline": "h"}]
    (d / "snapshot.json").write_text(
        json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    (d / "audit.json").write_text(json.dumps(
        {"season_id": season, "leak_clean": True,
         "brute_force_guard_clean": True}, ensure_ascii=False), encoding="utf-8")
    return snap


def test_g161_rekey_e2e(tmp_path):
    # 臂①：e2e 正件——原窗原数据重钥（content 零漂移——仅 rand_id 重派生）
    d = tmp_path / "p1"
    d.mkdir()
    _make_snapshot(d)
    before = json.loads((d / "snapshot.json").read_text(encoding="utf-8"))
    r = rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)
    assert r["rids"] == 2 and r["old_after"] == 0 and r["new_after"] == 2
    after = json.loads((d / "snapshot.json").read_text(encoding="utf-8"))
    # 正反双证：旧钥 0 复原 + 新钥全量复原
    assert brute_force_guard(after["blind_bars"], CANDS, "S1", [OLD]) == {OLD: 0}
    assert brute_force_guard(after["blind_bars"], CANDS, "S1", [NEW]) == {NEW: 2}
    # 新 rid 确定性对拍（rand_id 单源派生）
    assert {b["symbol_id"] for b in after["blind_bars"]} == {
        rand_id("600519", "S1", NEW), rand_id("000001", "S1", NEW)}
    # 原窗原数据：bars 数/ts/close/volume 逐位原样（⛔ 全管道重产）
    assert len(after["blind_bars"]) == len(before["blind_bars"])
    assert [b["ts"] for b in after["blind_bars"]] == \
        [b["ts"] for b in before["blind_bars"]]
    assert [b["close"] for b in after["blind_bars"]] == \
        [b["close"] for b in before["blind_bars"]]
    assert [b["volume"] for b in after["blind_bars"]] == \
        [b["volume"] for b in before["blind_bars"]]
    # sentiment_signals 连坐重映射（rand_id 引用随盘换新——B085-with-signal 形）
    assert after["sentiment_signals"][0]["rand_id"] == rand_id("600519", "S1", NEW)
    # audit 同源连坐：mk01_rekey 写入 + 原字段全保留
    audit = json.loads((d / "audit.json").read_text(encoding="utf-8"))
    assert audit["mk01_rekey"]["rids_rekeyed"] == 2
    assert audit["leak_clean"] is True
    assert audit["brute_force_guard_clean"] is True


def test_g161_rekey_idempotent_skip(tmp_path):
    # 臂②：幂等容错（密码学判定——已旋快照 = 旧钥 0 复原 + 新钥 100% 复验 ⇒ skip）
    d = tmp_path / "p1"
    d.mkdir()
    _make_snapshot(d)
    rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)
    snap_txt = (d / "snapshot.json").read_text(encoding="utf-8")
    audit_txt = (d / "audit.json").read_text(encoding="utf-8")
    r2 = rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)
    assert r2.get("status") == "already-rotated"
    assert (d / "snapshot.json").read_text(encoding="utf-8") == snap_txt  # 快照零改写
    assert (d / "audit.json").read_text(encoding="utf-8") == audit_txt   # 审计零改写


def test_g161_rekey_abort_not_this_secret(tmp_path):
    # 臂③：abort 非本 secret 产物——旧 secret 复原 ⛔ 100% 即停（⛔ 半钥快照）
    d = tmp_path / "p1"
    d.mkdir()
    other = "totally-other-secret-XYZ"
    _make_snapshot(d, secret=other)
    with pytest.raises(SystemExit, match="非本 secret 产物"):
        rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)
    # abort 早于落盘——文件原样（混淆键未被动过）
    after = json.loads((d / "snapshot.json").read_text(encoding="utf-8"))
    assert brute_force_guard(after["blind_bars"], CANDS, "S1",
                             [other]) == {other: 2}


def test_g161_rekey_abort_collision(tmp_path, monkeypatch):
    # 臂④：abort 旧 secret 复原碰撞——多候选撞同一 rid ⇒ ⛔ 半钥快照停
    d = tmp_path / "p1"
    d.mkdir()
    (d / "snapshot.json").write_text(json.dumps(
        {"season_id": "S1",
         "blind_bars": [{"symbol_id": "B-COLLIDE1", "ts": "B-0001", "close": "1"}]},
        ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(rekey_mod, "rand_id",
                        lambda s, se, sec: "B-COLLIDE1")   # 全候选同 rid ⇒ 确定性碰撞
    with pytest.raises(SystemExit, match="碰撞"):
        rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)


def test_g161_rekey_audit_gate_season_mismatch(tmp_path, capsys):
    # 臂⑤：audit 同源闸——season 不符 / 无 season_id（apps/web/audit.json 教学
    # 自评残留实形）⇒ ⛔ mk01_rekey 误连坐（B229 教训），[warn] 提示
    for name, audit_obj in (("mismatch", {"season_id": "S9999", "note": "x"}),
                            ("nokey", {"self_eval": 1})):
        d = tmp_path / name
        d.mkdir()
        _make_snapshot(d)
        (d / "audit.json").write_text(json.dumps(audit_obj), encoding="utf-8")
        before = (d / "audit.json").read_text(encoding="utf-8")
        rekey_mod.rekey(d / "snapshot.json", CANDS, NEW)
        assert (d / "audit.json").read_text(encoding="utf-8") == before
        assert "跳过审计连坐" in capsys.readouterr().out


def test_g161_rekey_default_scan_includes_web(tmp_path, monkeypatch):
    # 臂⑥：缺省扫描面（B259 刀三）——probes glob + apps/web/snapshot.json
    # （gitignore 本地副本）缺省全入扫 ⛔ 靠人记得显式传参
    probe = tmp_path / "probes" / "p1"
    probe.mkdir(parents=True)
    _make_snapshot(probe)
    web = tmp_path / "apps" / "web"
    web.mkdir(parents=True)
    _make_snapshot(web)
    monkeypatch.setattr(rekey_mod, "ROOT", tmp_path)
    monkeypatch.setattr(rekey_mod, "candidate_symbols", lambda: list(CANDS))
    monkeypatch.setattr(rekey_mod, "load_or_make_blind_secret", lambda: NEW)
    monkeypatch.setattr(sys, "argv", ["rekey_blind_snapshots.py"])
    rekey_mod.main()
    rep = json.loads((tmp_path / "probes" / "b229-mk01-secret" /
                      "rekey_report.json").read_text(encoding="utf-8"))["report"]
    paths = {Path(r["path"]).as_posix() for r in rep}
    assert (probe / "snapshot.json").as_posix() in paths
    assert (web / "snapshot.json").as_posix() in paths          # web 缺省在扫
    for f in (probe / "snapshot.json", web / "snapshot.json"):
        bars = json.loads(f.read_text(encoding="utf-8"))["blind_bars"]
        assert brute_force_guard(bars, CANDS, "S1", [NEW]) == {NEW: 2}


def test_g161_v05_source_anchors():
    # 臂⑦：源码锚——刀三 web 入扫行在位（MD 变异 ⇒ 本臂红 + 臂⑥红）
    assert 'web = ROOT / "apps" / "web" / "snapshot.json"' in REKEY_SRC
    assert "if web.exists():" in REKEY_SRC
    # B300/GW-11：write-only 报告键形消费臂——报告是 schema 契约，⛔ 无人读致漂移。
    report_path = (ROOT / "probes" / "b229-mk01-secret" / "rekey_report.json")
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        assert isinstance(report.get("report"), list)
        assert report["report"], "rekey_report 空列表——键形/产物异常"
        for row in report["report"]:
            assert {"path", "season", "status", "old_after", "new_after", "rids"} <= set(row), \
                f"rekey_report 行键漂移：{sorted(row)}"
