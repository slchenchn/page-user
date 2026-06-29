# `page_user` — remote MCP push tool on Cloudflare

A single Cloudflare Worker that acts as a **remote MCP server**. It exposes one
tool, `page_user`, which pushes a short message to your phone via Telegram. Both
Claude Code and Codex CLI connect to it by URL — **nothing runs on your
clusters**, and you update everyone at once by redeploying the Worker.

```
Claude Code / Codex ── page_user(message, title?, tag?) ──► Cloudflare Worker ──► Telegram
        (just a URL + token in config)                       (this folder)
```

Files here: `worker.js` (the server), `wrangler.toml` (config). Secrets are set
with `wrangler secret put` and never committed.

---

## What you need first

- **Node.js** (for the `npx wrangler` CLI). Check with `node -v`; if missing,
  install from <https://nodejs.org> (LTS).
- A **Telegram bot** + your **chat id** (Step 1).
- A free **Cloudflare account** (Step 2).

You can do all of this from your laptop — it does not have to be the cluster.

---

## Step 1 — Create a Telegram bot and get your chat id

1. In Telegram, open **@BotFather**, send `/newbot`, follow the prompts. It gives
   you a **bot token** like `123456:ABC-DEF...`. Keep it.
2. Open your new bot and send it any message (e.g. `hi`) — this is required so it
   can see your chat.
3. Get your **chat id**: open this URL in a browser (paste your token in):

   ```
   https://api.telegram.org/bot<BOT_TOKEN>/getUpdates
   ```

   Look for `"chat":{"id":123456789,...}`. That number is your chat id.

---

## Step 2 — Create a Cloudflare account

Sign up (free) at <https://dash.cloudflare.com/sign-up>. No domain or credit card
is needed for Workers on the free plan.

---

## Step 3 — Log in with wrangler

From **this folder** (`cloudflare/`):

```bash
npx wrangler login
```

This opens a browser to authorize. (Headless server with no browser? Instead
create an API token in the dashboard — *My Profile → API Tokens → Create Token →
"Edit Cloudflare Workers" template* — and export it: `export
CLOUDFLARE_API_TOKEN=<token>`, then skip `wrangler login`.)

---

## Step 4 — Set the secrets

Run each command and paste the value when prompted:

```bash
npx wrangler secret put AUTH_TOKEN    # invent a long random string; the CLIs send this
npx wrangler secret put BOT_TOKEN     # the @BotFather token from Step 1
npx wrangler secret put TARGETS       # paste: {"default":"<your chat id>"}
```

`AUTH_TOKEN` is your own password protecting the endpoint — generate one with
`openssl rand -hex 32`. Add more recipient groups any time by putting more keys
in `TARGETS`, e.g. `{"default":"111","urgent":"222"}`.

---

## Step 5 — Deploy

```bash
npx wrangler deploy
```

It prints your URL, e.g. `https://pager-mcp.<your-subdomain>.workers.dev`. Your
**MCP endpoint** is that URL **+ `/mcp`**. Save it.

---

## Step 6 — Test it works

```bash
# health check (no auth)
curl https://pager-mcp.<your-subdomain>.workers.dev/

# send a real push through the tool
curl -X POST https://pager-mcp.<your-subdomain>.workers.dev/mcp \
  -H "Authorization: Bearer <AUTH_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"page_user","arguments":{"message":"hello from cloudflare"}}}'
```

You should get a Telegram message and a JSON reply containing `"text":"ok"`.

---

## Step 7 — Connect Claude Code

On each machine, store the token in an env var, then register the remote server:

```bash
export NOTIFY_TOKEN=<AUTH_TOKEN>
claude mcp add --transport http pager \
  https://pager-mcp.<your-subdomain>.workers.dev/mcp \
  --header "Authorization: Bearer ${NOTIFY_TOKEN}"
```

Verify with `claude mcp list`. The model now has a `page_user` tool.

---

## Step 8 — Connect Codex CLI

Add to `~/.codex/config.toml`:

```toml
[mcp_servers.pager]
url = "https://pager-mcp.<your-subdomain>.workers.dev/mcp"
bearer_token_env_var = "NOTIFY_TOKEN"
```

Make sure `NOTIFY_TOKEN` is exported in the shell that launches Codex. Verify with
`codex mcp list`.

---

## Step 9 (optional) — Periodic progress updates

The tool lets the AI push *when it decides to*. To get **timed** progress
reports, drive it on an interval:

- **Claude Code:** `/loop 30m check progress; if there's a meaningful change or
  anything failed, call page_user; otherwise stay quiet`
- **Codex CLI:** there is no `/loop`; use system cron, e.g. every 30 min run
  `codex exec "check progress and call page_user if something needs my attention"`.

---

## Updating later

Edit `worker.js` (e.g. tweak the tool description or rename the tool at the
`TOOL_NAME` constant) and run `npx wrangler deploy` again. **Every cluster picks
up the change immediately** — no reinstall on the clients. Only if you *rename*
the tool do you need to tell the CLIs (re-run Step 7/8); changing behavior or the
description needs nothing on the client side.

## Free-tier note

Workers free plan covers this easily (100k requests/day). The server is
stateless — no Durable Objects, KV, or storage are used. Your clusters must be
able to reach `*.workers.dev` over the public internet (via your proxy if
required).
