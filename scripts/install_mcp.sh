#!/usr/bin/env bash
# Register the notify MCP server with whichever clients are installed
# (Claude Code + Codex CLI). Idempotent: re-run after editing this repo's path.
#
# Launch command: prefers `uv run` (uses this repo's locked deps / .venv) when
# uv + pyproject.toml are present; otherwise falls back to a plain python3.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # repo root (this script lives in scripts/)
NAME="notify"

if command -v uv >/dev/null 2>&1 && [ -f "$DIR/pyproject.toml" ]; then
  CMD=(uv run --directory "$DIR" python notify_mcp.py)
else
  CMD=(python3 "$DIR/notify_mcp.py")
fi

# Per-machine gateway location: export NOTIFY_GATEWAY_URL before running this
# script to bake it into the registration (defaults to http://localhost:27319/notify).
echo "MCP launch: ${CMD[*]}"
[ -n "${NOTIFY_GATEWAY_URL:-}" ] && echo "Gateway URL: $NOTIFY_GATEWAY_URL"

if command -v claude >/dev/null 2>&1; then
  echo "==> Claude Code"
  claude mcp remove "$NAME" -s user >/dev/null 2>&1 || true
  if [ -n "${NOTIFY_GATEWAY_URL:-}" ]; then
    claude mcp add "$NAME" -s user -e "NOTIFY_GATEWAY_URL=$NOTIFY_GATEWAY_URL" -- "${CMD[@]}"
  else
    claude mcp add "$NAME" -s user -- "${CMD[@]}"
  fi
else
  echo "==> Claude Code: 'claude' not found, skipped"
fi

if command -v codex >/dev/null 2>&1; then
  echo "==> Codex CLI"
  codex mcp remove "$NAME" >/dev/null 2>&1 || true
  if [ -n "${NOTIFY_GATEWAY_URL:-}" ]; then
    codex mcp add "$NAME" --env "NOTIFY_GATEWAY_URL=$NOTIFY_GATEWAY_URL" -- "${CMD[@]}"
  else
    codex mcp add "$NAME" -- "${CMD[@]}"
  fi
else
  echo "==> Codex CLI: 'codex' not found, skipped"
fi

echo "Done. Verify with:  claude mcp list   /   codex mcp list"
