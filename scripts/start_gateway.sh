#!/usr/bin/env bash
# Start the Apprise push gateway (server.py) in the foreground.
# Needs ./token (bearer) and ./targets.json (recipient map) next to server.py.
# Env (override as needed):
#   HOST   bind address  (default 0.0.0.0)
#   PORT   listen port   (default 27319)
# If your chat platform is only reachable through a proxy, export HTTPS_PROXY
# yourself before running. See docs/NOTIFY_GATEWAY.md for an example deployment.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # repo root (this script lives in scripts/)

export HOST="${HOST:-0.0.0.0}"
export PORT="${PORT:-27319}"

# Prefer this repo's uv env (with the `gateway` extra) so apprise is present;
# fall back to a system python3 (e.g. a systemd deployment using the OS python).
if command -v uv >/dev/null 2>&1 && [ -f "$DIR/pyproject.toml" ]; then
  RUN=(uv run --directory "$DIR" --extra gateway python server.py)
else
  RUN=(python3 "$DIR/server.py")
  if ! python3 -c "import apprise" >/dev/null 2>&1; then
    echo "apprise not installed. Run: uv sync --extra gateway   (or: pip install apprise)" >&2
    exit 1
  fi
fi

[ -f "$DIR/token" ]       || echo "warning: $DIR/token missing — gateway will accept unauthenticated requests" >&2
[ -f "$DIR/targets.json" ] || echo "warning: $DIR/targets.json missing — no recipients configured (503 on send)" >&2

echo "Starting apprise gateway on $HOST:$PORT"
exec "${RUN[@]}"
