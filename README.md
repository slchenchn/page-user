# messagers — MCP push-notification tool

English | [简体中文](README.zh-CN.md)

An MCP server that gives any MCP client (Claude Code, etc.) a `send_notification`
tool. The AI calls it to proactively push a short message to your phone — no need
to read any doc or remember a curl/token. It is a **thin wrapper**: the tool just
`POST`s to the Apprise push gateway; all chat credentials / proxy / channels live
in the gateway.

```
Claude / MCP client ── send_notification(message, title?, tag?) ──► notify_mcp.py
                                                                        │ HTTP POST (+bearer)
                                                                        ▼
                                              apprise gateway (node64:27319) ──► Telegram
```

The gateway itself (server, systemd, Telegram/Feishu config, proxy) is documented in
[`NOTIFY_GATEWAY.md`](./NOTIFY_GATEWAY.md) in this repo.

## The tool

`send_notification(message: str, title: str = "", tag: str = "default") -> str`
— pushes `message` (with optional bold `title`) to the recipient group `tag`.
Returns `"ok"` or an error string.

## Install

```bash
pip install -r requirements.txt    # just `mcp`
```

## Configure

Config is via environment variables (the tool reads them at runtime):

| Env | Default | Meaning |
|---|---|---|
| `NOTIFY_GATEWAY_URL` | `http://node64:27319/notify` | gateway endpoint |
| `NOTIFY_GATEWAY_TOKEN` | — | bearer token (overrides the file) |
| `NOTIFY_TOKEN_FILE` | `./.token` next to the script | file holding the bearer token |

Put the gateway bearer token in a **gitignored** `.token` file (recommended — keeps
the secret out of both git and the MCP client config):

```bash
printf '%s' '<BEARER_TOKEN>' > .token && chmod 600 .token
```

## Register with Claude Code

User scope (available in every project):

```bash
claude mcp add notify -s user -- python3 /nfs/FM/chenshuailin/projects/messagers/notify-mcp/notify_mcp.py
```

Restart / reconnect Claude Code so it picks up the new server. After that the
`send_notification` tool appears in the tool list automatically — the AI reads the
tool description, not this README.

To point at a different gateway, add `-e NOTIFY_GATEWAY_URL=http://<host>:<port>/notify`.

## Test (without an MCP client)

```bash
python3 -c "from notify_mcp import _post; print(_post('messagers MCP test','node64'))"
# -> (True, '{"ok": true, ...}')  and a Telegram message arrives
```
