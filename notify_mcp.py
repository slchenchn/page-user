#!/usr/bin/env python3
"""MCP server exposing a push-notification tool.

Thin wrapper over an Apprise push gateway. The tool just POSTs to the gateway;
all chat credentials / proxy / channels stay in the gateway. Point it at your
own gateway with NOTIFY_GATEWAY_URL. Config via env:

  NOTIFY_GATEWAY_URL    gateway notify endpoint (default http://localhost:27319/notify)
  NOTIFY_GATEWAY_TOKEN  bearer token (else read from NOTIFY_TOKEN_FILE)
  NOTIFY_TOKEN_FILE     path to a file holding the token (default: ./.token next to this script)
"""

import json
import os
import urllib.error
import urllib.request

from mcp.server.fastmcp import FastMCP

GATEWAY_URL = os.environ.get("NOTIFY_GATEWAY_URL", "http://localhost:27319/notify")


def _token() -> str:
    tok = os.environ.get("NOTIFY_GATEWAY_TOKEN")
    if tok:
        return tok.strip()
    path = os.environ.get(
        "NOTIFY_TOKEN_FILE",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), ".token"),
    )
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return ""


def _post(message: str, title: str = "", tag: str = "default"):
    """POST to the gateway, bypassing any HTTP(S)_PROXY. Returns (ok: bool, detail: str)."""
    payload = json.dumps({"body": message, "title": title, "tag": tag}).encode()
    req = urllib.request.Request(
        GATEWAY_URL,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {_token()}",
        },
    )
    # Empty ProxyHandler == never use a proxy for this request (gateway is on the LAN).
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=20) as r:
            resp = json.loads(r.read() or b"{}")
        return bool(resp.get("ok")), json.dumps(resp, ensure_ascii=False)
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')}"
    except Exception as e:
        return False, f"error: {e}"


mcp = FastMCP("notify")


@mcp.tool()
def send_notification(message: str, title: str = "", tag: str = "default") -> str:
    """Push a short notification to the user's phone (Telegram) via the local gateway.

    Use this to proactively reach the user when they may be away from the terminal:
    a long-running task finished, a build/training run succeeded or failed, or you
    have hit something that needs their decision before you can continue. Do NOT use
    it for routine progress chatter or to echo an answer they are clearly watching.

    Args:
        message: The notification body. Keep it one line and lead with what they'd
            act on (e.g. "train run failed: OOM at step 1200").
        title: Optional short bold title (e.g. the node or job name).
        tag: Which configured recipient group to send to (default "default").

    Returns "ok" on success, or an error string describing why it failed.
    """
    ok, detail = _post(message, title, tag)
    return "ok" if ok else detail


if __name__ == "__main__":
    mcp.run()
