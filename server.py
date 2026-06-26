#!/usr/bin/env python3
"""Apprise push gateway. POST /notify {"body","title","tag"}; GET /health.

Listens on HOST:PORT (default 0.0.0.0:27319). Reads the bearer token from
./token and the recipient map from ./targets.json (both next to this file,
hot-reloaded per request). Forwards messages to chat platforms via apprise.
See docs/NOTIFY_GATEWAY.md for an example deployment.
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, "targets.json")
TOKENF = os.path.join(BASE, "token")


def load_json(p, default):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return default


def auth_token():
    try:
        with open(TOKENF) as f:
            return f.read().strip()
    except Exception:
        return None


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/health"):
            return self._send(200, {"ok": True})
        self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self.path.startswith("/notify"):
            return self._send(404, {"ok": False, "error": "use POST /notify"})
        tok = auth_token()
        if tok:
            got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if got != tok:
                return self._send(401, {"ok": False, "error": "bad token"})
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, {"ok": False, "error": "bad json"})
        body = str(d.get("body") or d.get("text") or "")
        if not body:
            return self._send(400, {"ok": False, "error": "empty body"})
        title = str(d.get("title", ""))
        tag = str(d.get("tag", "default"))
        targets = load_json(CONFIG, {})
        urls = targets.get(tag) or targets.get("default") or []
        if not urls:
            return self._send(503, {"ok": False, "error": f"no targets for tag={tag}"})
        import apprise

        ap = apprise.Apprise()
        for u in urls:
            ap.add(u)
        ok = ap.notify(body=body, title=title)
        self._send(200 if ok else 502, {"ok": bool(ok), "tag": tag, "targets": len(urls)})

    def log_message(self, fmt, *a):
        sys.stderr.write(f"{self.address_string()} - {fmt % a}\n")


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "27319"))
    sys.stderr.write(f"apprise-push listening on {host}:{port}\n")
    ThreadingHTTPServer((host, port), H).serve_forever()
