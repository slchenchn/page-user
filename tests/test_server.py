"""Unit tests for the Apprise gateway (server.py).

`apprise` is not a test dependency: a fake module is injected so the gateway's
send path is exercised without touching the network. The HTTP handler is driven
end-to-end through a real ThreadingHTTPServer on an ephemeral port.
"""

import json
import sys
import types
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

import server

# --- pure helpers ---------------------------------------------------------


def test_load_json_good(tmp_path):
    p = tmp_path / "t.json"
    p.write_text('{"a": 1}')
    assert server.load_json(str(p), {}) == {"a": 1}


def test_load_json_missing_returns_default(tmp_path):
    assert server.load_json(str(tmp_path / "nope.json"), {"d": 1}) == {"d": 1}


def test_load_json_bad_returns_default(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json")
    assert server.load_json(str(p), []) == []


def test_auth_token_reads_file(tmp_path, monkeypatch):
    f = tmp_path / "token"
    f.write_text("  secret\n")
    monkeypatch.setattr(server, "TOKENF", str(f))
    assert server.auth_token() == "secret"


def test_auth_token_missing_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "TOKENF", str(tmp_path / "nope"))
    assert server.auth_token() is None


# --- end-to-end over HTTP -------------------------------------------------


class _FakeApprise:
    """Records added URLs and lets a test force notify() success/failure."""

    last = None
    next_ok = True

    def __init__(self):
        self.urls = []
        _FakeApprise.last = self

    def add(self, url):
        self.urls.append(url)

    def notify(self, body, title=""):
        self.body, self.title = body, title
        return _FakeApprise.next_ok


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    # Point the gateway at temp token/targets and inject a fake apprise module.
    tokenf = tmp_path / "token"
    tokenf.write_text("secret")
    targets = tmp_path / "targets.json"
    targets.write_text(json.dumps({"default": ["tgram://x/y"], "urgent": ["feishu://z"]}))
    monkeypatch.setattr(server, "TOKENF", str(tokenf))
    monkeypatch.setattr(server, "CONFIG", str(targets))

    fake = types.ModuleType("apprise")
    fake.Apprise = _FakeApprise
    monkeypatch.setitem(sys.modules, "apprise", fake)
    _FakeApprise.next_ok = True

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
    Thread(target=httpd.serve_forever, daemon=True).start()
    host, port = httpd.server_address
    base = f"http://{host}:{port}"
    try:
        yield base
    finally:
        httpd.shutdown()


def _post(base, body, token="secret", path="/notify"):
    data = json.dumps(body).encode() if body is not None else b"{bad"
    req = urllib.request.Request(base + path, data=data, method="POST")
    if token is not None:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_health(gateway):
    with urllib.request.urlopen(gateway + "/health", timeout=5) as r:
        assert r.status == 200
        assert json.loads(r.read()) == {"ok": True}


def test_notify_success(gateway):
    code, resp = _post(gateway, {"body": "hi", "title": "T"})
    assert code == 200
    assert resp == {"ok": True, "tag": "default", "targets": 1}
    assert _FakeApprise.last.urls == ["tgram://x/y"]
    assert _FakeApprise.last.body == "hi"


def test_notify_tag_selects_group(gateway):
    code, resp = _post(gateway, {"body": "hi", "tag": "urgent"})
    assert code == 200 and resp["tag"] == "urgent"
    assert _FakeApprise.last.urls == ["feishu://z"]


def test_notify_unknown_tag_falls_back_to_default(gateway):
    code, resp = _post(gateway, {"body": "hi", "tag": "ghost"})
    assert code == 200
    assert _FakeApprise.last.urls == ["tgram://x/y"]


def test_bad_token_rejected(gateway):
    code, resp = _post(gateway, {"body": "hi"}, token="wrong")
    assert code == 401
    assert resp["error"] == "bad token"


def test_empty_body_rejected(gateway):
    code, resp = _post(gateway, {"title": "T"})
    assert code == 400
    assert resp["error"] == "empty body"


def test_bad_json_rejected(gateway):
    code, resp = _post(gateway, None)  # sends malformed bytes
    assert code == 400
    assert resp["error"] == "bad json"


def test_apprise_failure_returns_502(gateway):
    _FakeApprise.next_ok = False
    code, resp = _post(gateway, {"body": "hi"})
    assert code == 502
    assert resp["ok"] is False


def test_wrong_path_404(gateway):
    code, resp = _post(gateway, {"body": "hi"}, path="/send")
    assert code == 404
