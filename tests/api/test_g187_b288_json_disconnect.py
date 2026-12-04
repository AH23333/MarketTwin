# tests/api/test_g187_b288_json_disconnect.py —— G187 写面断连噪声收口（B288/ENG）
# 背景：B283 run4 实录 srv_log 六条 ConnectionAbortedError——客户端导航/超时 abort 后
# 服务端写 200 响应抛异常，逃到 do_GET 兜底再写 500 ⇒ 二次异常 + 双 traceback
# （淹没真错）。判据：
#   ① 写面断连（ConnectionAbortedError）⇒ _json 静默收口（⛔ 外抛）。
#   ② BrokenPipeError / ConnectionResetError 同族（Windows 10053/10054 两码）。
#   ③ 正常路径零漂移：响应体字节与 Content-Length 照旧。
#   ④ 源码锚：_json 内含三类断连异常捕获（防复辟）。
from pathlib import Path
from types import SimpleNamespace

from api.server import make_handler

_ROOT = Path(__file__).resolve().parents[2]


class _DeadWFile:
    def __init__(self, exc):
        self.exc = exc

    def write(self, b):
        raise self.exc


def _fake_self(exc):
    calls = {"response": None, "headers": [], "ended": 0}

    def _send_response(code):
        calls["response"] = code

    def _send_header(k, v):
        calls["headers"].append((k, v))

    def _end_headers():
        calls["ended"] += 1

    self = SimpleNamespace(send_response=_send_response, send_header=_send_header,
                           end_headers=_end_headers,
                           wfile=_DeadWFile(exc))
    return self, calls


def _handler_cls(tmp_path):
    return make_handler(probes_root=tmp_path, db_path=tmp_path / "g187.db",
                        secret="witness-secret-B288")


def test_g187_1_aborted_write_silent(tmp_path):
    """① ConnectionAbortedError ⇒ 不抛（客户端已走）。"""
    H = _handler_cls(tmp_path)
    fake, calls = _fake_self(ConnectionAbortedError(10053, "aborted"))
    H._json(fake, 200, {"ok": True})     # 不抛即过
    assert calls["response"] == 200 and calls["ended"] == 1


def test_g187_2_broken_pipe_and_reset_silent(tmp_path):
    """② BrokenPipe / ConnectionReset 同族静默。"""
    H = _handler_cls(tmp_path)
    for exc in (BrokenPipeError(32, "pipe"), ConnectionResetError(10054, "reset")):
        fake, _ = _fake_self(exc)
        H._json(fake, 500, {"error": "x"})


def test_g187_3_normal_path_unchanged(tmp_path):
    """③ 正常写面：JSON 字节 + Content-Length 照旧。"""
    H = _handler_cls(tmp_path)
    captured = {}

    class _W:
        def write(self, b):
            captured["body"] = b

    fake = SimpleNamespace(send_response=lambda c: captured.setdefault("code", c),
                           send_header=lambda k, v: captured.setdefault("headers", []).append((k, v)),
                           end_headers=lambda: None, wfile=_W())
    H._json(fake, 200, {"ok": True, "名": "值"})
    body = captured["body"]
    assert captured["code"] == 200
    assert body.decode("utf-8") == '{"ok": true, "名": "值"}'
    assert ("Content-Length", str(len(body))) in captured["headers"]


def test_g187_4_source_anchor():
    """④ 源码锚：三类断连异常捕获在位。"""
    src = (_ROOT / "packages" / "api" / "server.py").read_text(encoding="utf-8")
    seg = src.split("def _json", 1)[1].split("def do_OPTIONS", 1)[0]
    assert "BrokenPipeError" in seg
    assert "ConnectionAbortedError" in seg
    assert "ConnectionResetError" in seg
