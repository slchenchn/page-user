"""Unit tests for the MCP wrapper (notify_mcp.py).

Cover token resolution, the _post() HTTP wrapper (success / HTTP error /
network error), and the send_notification tool's return contract. No real
network or gateway is touched — urllib is stubbed.
"""

import io
import json
import urllib.error

import pytest

import notify_mcp

# --- _token() -------------------------------------------------------------


def test_token_prefers_env(monkeypatch):
    monkeypatch.setenv("NOTIFY_GATEWAY_TOKEN", "  envtok  ")
    assert notify_mcp._token() == "envtok"


def test_token_falls_back_to_file(monkeypatch, tmp_path):
    monkeypatch.delenv("NOTIFY_GATEWAY_TOKEN", raising=False)
    f = tmp_path / "tok"
    f.write_text("filetok\n")
    monkeypatch.setenv("NOTIFY_TOKEN_FILE", str(f))
    assert notify_mcp._token() == "filetok"


def test_token_missing_returns_empty(monkeypatch, tmp_path):
    monkeypatch.delenv("NOTIFY_GATEWAY_TOKEN", raising=False)
    monkeypatch.setenv("NOTIFY_TOKEN_FILE", str(tmp_path / "nope"))
    assert notify_mcp._token() == ""


# --- _post() --------------------------------------------------------------


class _FakeResp:
    """Minimal context-manager standing in for urllib's response object."""

    def __init__(self, payload: bytes):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._payload


class _FakeOpener:
    def __init__(self, on_open):
        self._on_open = on_open
        self.last_req = None

    def open(self, req, timeout=None):
        self.last_req = req
        return self._on_open(req)


@pytest.fixture(autouse=True)
def _quiet_token(monkeypatch):
    # Make _token() deterministic for every test in this module.
    monkeypatch.setenv("NOTIFY_GATEWAY_TOKEN", "T")


def _install_opener(monkeypatch, on_open):
    opener = _FakeOpener(on_open)
    monkeypatch.setattr(notify_mcp.urllib.request, "build_opener", lambda *a, **k: opener)
    return opener


def test_post_success(monkeypatch):
    resp = {"ok": True, "tag": "default", "targets": 1}
    opener = _install_opener(monkeypatch, lambda req: _FakeResp(json.dumps(resp).encode()))
    ok, detail = notify_mcp._post("hello", title="T", tag="default")
    assert ok is True
    assert json.loads(detail) == resp
    # Request was built correctly: right URL, POST body, bearer header.
    req = opener.last_req
    assert req.full_url == notify_mcp.GATEWAY_URL
    assert json.loads(req.data) == {"body": "hello", "title": "T", "tag": "default"}
    assert req.headers["Authorization"] == "Bearer T"


def test_post_gateway_reports_not_ok(monkeypatch):
    resp = {"ok": False, "error": "no targets for tag=x"}
    _install_opener(monkeypatch, lambda req: _FakeResp(json.dumps(resp).encode()))
    ok, detail = notify_mcp._post("hi", tag="x")
    assert ok is False
    assert "no targets" in detail


def test_post_http_error(monkeypatch):
    def boom(req):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"bad token"}')
        )

    _install_opener(monkeypatch, boom)
    ok, detail = notify_mcp._post("hi")
    assert ok is False
    assert detail.startswith("HTTP 401:")
    assert "bad token" in detail


def test_post_network_error(monkeypatch):
    def boom(req):
        raise OSError("connection refused")

    _install_opener(monkeypatch, boom)
    ok, detail = notify_mcp._post("hi")
    assert ok is False
    assert detail.startswith("error:")
    assert "connection refused" in detail


# --- send_notification tool ----------------------------------------------


def _call_tool(**kw):
    # The @mcp.tool() decorator keeps the original callable usable directly.
    return notify_mcp.send_notification(**kw)


def test_send_notification_ok(monkeypatch):
    monkeypatch.setattr(notify_mcp, "_post", lambda *a, **k: (True, "whatever"))
    assert _call_tool(message="done") == "ok"


def test_send_notification_returns_error_detail(monkeypatch):
    monkeypatch.setattr(notify_mcp, "_post", lambda *a, **k: (False, "HTTP 401: bad token"))
    assert _call_tool(message="done") == "HTTP 401: bad token"


def test_send_notification_passes_args_through(monkeypatch):
    seen = {}

    def fake_post(message, title="", tag="default"):
        seen.update(message=message, title=title, tag=tag)
        return True, "ok"

    monkeypatch.setattr(notify_mcp, "_post", fake_post)
    _call_tool(message="m", title="t", tag="urgent")
    assert seen == {"message": "m", "title": "t", "tag": "urgent"}
