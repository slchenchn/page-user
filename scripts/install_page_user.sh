#!/usr/bin/env bash
# Register the remote `page-user` MCP server with whichever clients are installed
# (Claude Code user scope + Codex CLI global). Idempotent: safe to re-run.
#
# The server is a Cloudflare Worker (see ../cloudflare/). Nothing runs locally —
# this only writes the URL + auth header into each client's config. `X-Host` is
# the machine name and `X-Agent` identifies the CLI; the Worker uses them as the
# defaults shown in each notification.
#
# Required:  PAGE_USER_TOKEN  bearer token (kept out of git on purpose)
# Optional:  PAGE_USER_URL    MCP endpoint (defaults to the deployed Worker)
#
# Usage:
#   PAGE_USER_TOKEN=<token> ./scripts/install_page_user.sh
set -euo pipefail

TOKEN="${PAGE_USER_TOKEN:?set PAGE_USER_TOKEN to the bearer token (AUTH_TOKEN)}"
URL="${PAGE_USER_URL:-https://pager-mcp.chenda1.workers.dev/mcp}"
HOST="$(hostname)"

if command -v claude >/dev/null 2>&1; then
  echo "==> Claude Code"
  claude mcp remove notify    -s user >/dev/null 2>&1 || true
  claude mcp remove notify           >/dev/null 2>&1 || true
  claude mcp remove page-user -s user >/dev/null 2>&1 || true
  claude mcp add --transport http page-user "$URL" \
    -H "Authorization: Bearer $TOKEN" \
    -H "X-Host: $HOST" \
    -H "X-Agent: claude-code" \
    -s user
else
  echo "==> Claude Code: 'claude' not found, skipped"
fi

if command -v codex >/dev/null 2>&1; then
  echo "==> Codex CLI"
  CFG="${CODEX_HOME:-$HOME/.codex}/config.toml"
  codex mcp remove notify    >/dev/null 2>&1 || true
  codex mcp remove page-user >/dev/null 2>&1 || true   # idempotent: drop then re-add
  mkdir -p "$(dirname "$CFG")"; touch "$CFG"
  cat >> "$CFG" <<EOF

[mcp_servers.page-user]
url = "$URL"
http_headers = { "Authorization" = "Bearer $TOKEN", "X-Host" = "$HOST", "X-Agent" = "codex" }
EOF
else
  echo "==> Codex CLI: 'codex' not found, skipped"
fi

echo "Done. Verify with:  claude mcp list   /   codex mcp list"
