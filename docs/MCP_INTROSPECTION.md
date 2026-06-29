# MCP 的"自我介绍"信息从哪来

[English summary at bottom]

很多人以为 MCP 像 REST 服务那样"请求某个 URL 路径就返回一段自我介绍"。
其实不是。本 server 是部署在 Cloudflare 上的**远程 MCP**,走 **Streamable HTTP**
传输,客户端和它之间是 **JSON-RPC**。AI 客户端读到的"这个工具是干什么的、怎么调用",
全部来自下面两个 JSON-RPC 方法的返回值——客户端连上时自动拉取,不需要谁去读文档。

## 两层介绍信息

| 介绍信息 | 客户端怎么拿 | 来自代码 |
|---|---|---|
| 服务器身份(名字/版本) | `initialize` → `result.serverInfo` | `cloudflare/worker.js` 的 `SERVER_NAME`(`pager`)/`SERVER_VERSION` |
| 工具名 | `tools/list` → `result.tools[].name` | `worker.js` 的 `TOOL_NAME`(`page_user`) |
| **工具说明(最关键)** | `tools/list` → `result.tools[].description` | `worker.js` 里 `TOOL.description` |
| 参数 schema | `tools/list` → `result.tools[].inputSchema` | `worker.js` 里 `TOOL.inputSchema` |

**结论:AI 真正读到的"介绍",就是 `worker.js` 里 `TOOL` 对象的 description 和
inputSchema。** 改这段就改了 AI 看到的工具说明,`npx wrangler deploy` 后所有客户端
立即生效。`ABOUT.txt` / `README*.md` 都是给人看的,AI 看不到,也不影响工具行为。

## 握手与发现的完整流程

```
客户端                              Cloudflare Worker (/mcp, Streamable HTTP)
  │  initialize ──────────────────►  返回 serverInfo {name:"pager", version:...}
  │  notifications/initialized ───►  （202,无响应体,握手完成）
  │  tools/list ──────────────────►  返回 tools[]：name + description + inputSchema
  │  tools/call page_user ────────►  渲染消息 → 发 Telegram,返回 "ok" 或错误串
```

## 自己验证一下

不需要任何客户端,直接喂 JSON-RPC 给端点即可看到它"自我介绍"的原文。
注意:`*.workers.dev` 需经可用代理访问(CLI 平时靠继承的 `HTTPS_PROXY`)。

```bash
URL=https://<name>.<subdomain>.workers.dev/mcp
TOKEN=<AUTH_TOKEN>
# 服务器身份
curl -s -X POST "$URL" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}'
# 工具自我介绍
curl -s -X POST "$URL" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
```

- 第 1 条响应的 `serverInfo.name` = `pager`(服务器身份)。
- 第 2 条响应的 `tools[0].description` / `inputSchema` = AI 唯一读到的"这个工具是干什么的、怎么填"。

## 自我介绍信息的原文 JSON

### `initialize` 的响应 —— 服务器身份

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2025-06-18",
    "capabilities": { "tools": {} },
    "serverInfo": { "name": "pager", "version": "1.1.0" }
  }
}
```

### `tools/list` 的响应 —— 工具自我介绍

`description` 和 `inputSchema` 就是 AI 看到的全部。下面是字段结构(完整文案以
`worker.js` 为准):

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "tools": [
      {
        "name": "page_user",
        "description": "Proactively reach the user on their phone (push to Telegram) ... Always set `session` ... Set `host` ... and `agent` ... Use `table` for tabular data ...",
        "inputSchema": {
          "type": "object",
          "properties": {
            "message": { "type": "string" },
            "title":   { "type": "string" },
            "host":    { "type": "string" },
            "session": { "type": "string" },
            "agent":   { "type": "string" },
            "table":   { "type": "array", "items": { "type": "array", "items": { "type": "string" } } },
            "tag":     { "type": "string" }
          },
          "required": ["message"]
        }
      }
    ]
  }
}
```

## 关于"返回的信息是不是中文"

要分清两类内容,它们互不相干:

1. **介绍信息 / 工具返回值** —— 当前都是**英文**:工具说明来自 `worker.js` 的英文
   description;`page_user` 调用后回给 AI 的是 `"ok"` 或英文错误串。想中文化,改
   `worker.js` 后重新部署即可。
2. **真正推到手机(Telegram)的消息** —— 由 AI 传入的 `message` / `title` 等决定,
   AI 写中文就是中文,与上面的英文介绍无关。

## Legacy

旧的自建形态(`notify_mcp.py`,工具 `send_notification`)走的是 **stdio** JSON-RPC,
工具说明来自函数 **docstring**,服务器名是 `notify`。机制完全一样(都是 initialize +
tools/list),只是介绍信息来自 docstring 而非 `worker.js`。`tests/test_introspection.py`
仍对那套断言。

---

## English summary

MCP servers don't expose a "self-description URL". This server is a **remote MCP**
on Cloudflare speaking **Streamable HTTP** JSON-RPC. A client learns what it is and
does via two methods, fetched automatically on connect:

- `initialize` → `serverInfo.name` (`pager`, from `SERVER_NAME` in `worker.js`).
- `tools/list` → each tool's `name` (`page_user`), `description`, and `inputSchema`
  — all from the `TOOL` object in `cloudflare/worker.js`.

So the tool description the AI reads **is** the `TOOL.description` in `worker.js`;
edit it and `wrangler deploy` to update every client. `ABOUT.txt` / `README*.md`
are for humans only. The legacy stdio server (`notify_mcp.py`, tool
`send_notification`) worked the same way but sourced its description from the
function docstring; `tests/test_introspection.py` still locks that in.
