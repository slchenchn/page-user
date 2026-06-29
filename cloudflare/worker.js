// Cloudflare Worker: a remote MCP server exposing a `page_user` tool.
//
// Zero dependencies. Implements MCP over Streamable HTTP (stateless — no
// Durable Objects), authenticated with a bearer token, and pushes a richly
// formatted message to Telegram. Both Claude Code and Codex CLI connect by URL.
//
// Secrets (set once with `wrangler secret put <NAME>`):
//   AUTH_TOKEN  bearer token the CLIs must send (Authorization: Bearer <...>)
//   BOT_TOKEN   Telegram bot token from @BotFather
//   TARGETS     JSON map of tag -> chat_id, e.g. {"default":"123456789"}
//               (optional; falls back to CHAT_ID for every tag if unset)
//   CHAT_ID     single chat id used when TARGETS is absent (optional)
//
// The calling machine's hostname and the coding CLI can also be supplied
// per-machine via `X-Host` and `X-Agent` request headers (set at
// MCP-registration time), used as defaults when the tool call omits them.

const TOOL_NAME = "page_user"; // <-- the name the model sees; change here to rename
const SERVER_NAME = "pager";
const SERVER_VERSION = "1.1.0";
const DEFAULT_PROTOCOL = "2025-06-18";

const TOOL = {
  name: TOOL_NAME,
  description:
    "Proactively reach the user on their phone (push to Telegram) when they may be away " +
    "from the terminal: a long-running task finished, a build/training run succeeded or " +
    "failed, you hit something that needs their decision before continuing, or they asked " +
    "for periodic progress updates. Do NOT use it for routine chatter or to echo an answer " +
    "they are clearly watching. Always set `session` to a short label of the task/session " +
    "so the user knows which run this is about. Set `host` to the machine name (run " +
    "`hostname` if unsure) and `agent` to which coding CLI you are (e.g. 'claude-code', " +
    "'codex'). Keep `message` short and glanceable — a phone alert, not a report: the " +
    "takeaway plus at most a few short lines (newlines / '- ' bullets); point to a file " +
    "or location for detail instead of inlining it. Only use `table` for genuinely " +
    "numeric tabular data — never to format prose, key-value pairs, or conclusions.",
  inputSchema: {
    type: "object",
    properties: {
      message: {
        type: "string",
        description:
          "The notification body — a glanceable phone alert, NOT a report. Keep it short: " +
          "the key takeaway plus at most a few short lines (break with newlines / '- ' " +
          "bullets). Don't inline full analysis or long enumerations — state the conclusion " +
          "and point to a file/location for the details.",
      },
      title: { type: "string", description: "Optional short title / headline shown in bold." },
      host: {
        type: "string",
        description: "Machine name this is coming from (e.g. output of `hostname`).",
      },
      session: {
        type: "string",
        description: "Short label of the current task or session this report is about.",
      },
      agent: {
        type: "string",
        description: "Which coding CLI is sending this, e.g. 'claude-code', 'codex', or other.",
      },
      table: {
        type: "array",
        description:
          "Optional. ONLY for genuinely numeric tabular data — multiple rows of values " +
          "under column headers (e.g. step/loss/acc over time). Array of rows; each row is " +
          "an array of cell strings; the first row is the header, e.g. " +
          '[["step","loss","acc"],["1200","1.03","0.71"]]. Do NOT use it to format prose, ' +
          "key-value pairs, or conclusions — put those in `message` as short lines.",
        items: { type: "array", items: { type: "string" } },
      },
      tag: {
        type: "string",
        description: "Which configured recipient group to send to. Defaults to 'default'.",
      },
    },
    required: ["message"],
  },
};

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const rpcResult = (id, result) => json({ jsonrpc: "2.0", id, result });
const rpcError = (id, code, message) => json({ jsonrpc: "2.0", id, error: { code, message } });

const esc = (s) =>
  String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

// Render rows of strings as an aligned monospace table. Widths are computed on
// the raw (pre-escape) text so alignment survives HTML-escaping inside <pre>.
function renderTable(rows) {
  const ncol = Math.max(...rows.map((r) => r.length));
  const norm = rows.map((r) => {
    const a = r.map((c) => String(c ?? ""));
    while (a.length < ncol) a.push("");
    return a;
  });
  const w = [];
  for (let c = 0; c < ncol; c++) w[c] = Math.max(...norm.map((r) => r[c].length));
  const pad = (s, n) => s + " ".repeat(n - s.length);
  const line = (r) => r.map((c, i) => pad(c, w[i])).join("  ");
  const lines = [line(norm[0]), w.map((n) => "-".repeat(n)).join("  ")];
  for (let i = 1; i < norm.length; i++) lines.push(line(norm[i]));
  return lines.join("\n");
}

// Build both an HTML body (preferred) and a plain-text fallback.
function compose(args, defaults) {
  const title = String(args.title || "");
  const host = String(args.host || defaults.host || "");
  const agent = String(args.agent || defaults.agent || "");
  const session = String(args.session || "");
  const message = String(args.message || "");
  const hasTable = Array.isArray(args.table) && args.table.length > 0;

  const meta = [];
  if (host) meta.push({ h: `🖥 ${esc(host)}`, p: `🖥 ${host}` });
  if (agent) meta.push({ h: `🤖 ${esc(agent)}`, p: `🤖 ${agent}` });
  if (session) meta.push({ h: `🧵 ${esc(session)}`, p: `🧵 ${session}` });

  const html = [];
  const plain = [];
  if (title) {
    html.push(`<b>${esc(title)}</b>`);
    plain.push(title);
  }
  if (meta.length) {
    html.push(meta.map((m) => m.h).join("  ·  "));
    plain.push(meta.map((m) => m.p).join("  ·  "));
  }
  if (message) {
    html.push(esc(message));
    plain.push(message);
  }
  if (hasTable) {
    const t = renderTable(args.table);
    html.push(`<pre>${esc(t)}</pre>`);
    plain.push(t);
  }
  return { html: html.join("\n"), plain: plain.join("\n") };
}

async function sendTelegram(env, tag, args, defaults) {
  if (!env.BOT_TOKEN) return { ok: false, detail: "BOT_TOKEN not configured" };

  let targets = {};
  if (env.TARGETS) {
    try {
      targets = JSON.parse(env.TARGETS);
    } catch {
      return { ok: false, detail: "TARGETS is not valid JSON" };
    }
  }
  const chatId = targets[tag] || targets.default || env.CHAT_ID;
  if (!chatId) return { ok: false, detail: `no chat id for tag=${tag}` };

  const { html, plain } = compose(args, defaults);
  const url = `https://api.telegram.org/bot${env.BOT_TOKEN}/sendMessage`;
  const post = (body) =>
    fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId, disable_web_page_preview: true, ...body }),
    });

  // Prefer HTML; if Telegram rejects it (e.g. parse error), fall back to plain.
  let r = await post({ text: html, parse_mode: "HTML" });
  if (!r.ok) r = await post({ text: plain });
  if (r.ok) return { ok: true, detail: "ok" };
  return { ok: false, detail: `telegram HTTP ${r.status}: ${await r.text()}` };
}

async function handleRpc(msg, env, defaults) {
  const { id, method, params } = msg;
  if (id === undefined || id === null) return new Response(null, { status: 202 });

  switch (method) {
    case "initialize":
      return rpcResult(id, {
        protocolVersion: params?.protocolVersion || DEFAULT_PROTOCOL,
        capabilities: { tools: {} },
        serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
      });

    case "ping":
      return rpcResult(id, {});

    case "tools/list":
      return rpcResult(id, { tools: [TOOL] });

    case "tools/call": {
      if (params?.name !== TOOL_NAME) return rpcError(id, -32602, `unknown tool: ${params?.name}`);
      const args = params.arguments || {};
      if (!String(args.message || "")) {
        return rpcResult(id, {
          content: [{ type: "text", text: "error: empty message" }],
          isError: true,
        });
      }
      const res = await sendTelegram(env, String(args.tag || "default"), args, defaults);
      return rpcResult(id, {
        content: [{ type: "text", text: res.ok ? "ok" : res.detail }],
        isError: !res.ok,
      });
    }

    default:
      return rpcError(id, -32601, `method not found: ${method}`);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/") {
      return new Response("pager MCP server up\n", { status: 200 });
    }
    if (url.pathname !== "/mcp") return json({ error: "not found" }, 404);
    if (request.method !== "POST") return new Response("Method Not Allowed", { status: 405 });

    if (env.AUTH_TOKEN) {
      const got = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "").trim();
      if (got !== env.AUTH_TOKEN) return json({ error: "unauthorized" }, 401);
    }

    let msg;
    try {
      msg = await request.json();
    } catch {
      return rpcError(null, -32700, "parse error");
    }
    if (Array.isArray(msg)) return rpcError(null, -32600, "batch requests are not supported");

    return handleRpc(msg, env, {
      host: request.headers.get("X-Host") || "",
      agent: request.headers.get("X-Agent") || "",
    });
  },
};
