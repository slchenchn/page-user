# MCP 的"自我介绍"信息从哪来

[English summary at bottom]

很多人以为 MCP 像 REST 服务那样"请求某个 URL 路径就返回一段自我介绍"。
其实不是。本 server 走 **stdio**（`mcp.run()` 默认），客户端和它之间是
**JSON-RPC**，没有 URL 路径。AI 客户端读到的"这个工具是干什么的、怎么调用"，
全部来自下面两个 JSON-RPC 方法的返回值。

## 两层介绍信息

| 介绍信息 | 客户端怎么拿 | 来自代码 | 语言 |
|---|---|---|---|
| 服务器身份（名字/版本） | `initialize` → `result.serverInfo` | `notify_mcp.py` 里 `FastMCP("notify")` | `notify` |
| 工具名 | `tools/list` → `result.tools[].name` | 函数名 `send_notification` | 英文 |
| **工具说明（最关键）** | `tools/list` → `result.tools[].description` | `send_notification` 的 **docstring** | **英文** |
| 参数 schema | `tools/list` → `result.tools[].inputSchema` | 由函数类型注解自动生成 | 英文 |

**结论：AI 真正读到的"介绍"，就是 `send_notification` 函数的 docstring。**
改这段 docstring，就改了 AI 看到的工具说明。`ABOUT.txt` / `README*.md` 都是
给人看的，AI 看不到，也不影响工具行为。

## 握手与发现的完整流程

```
客户端                          notify_mcp.py (stdio)
  │  initialize ──────────────────►  返回 serverInfo {name:"notify", version:...}
  │  notifications/initialized ───►  （无响应，握手完成）
  │  tools/list ──────────────────►  返回 tools[]：name + description(docstring) + inputSchema
  │  tools/call send_notification ►  执行 _post() → 推送，返回 "ok" 或错误串
```

## 自己验证一下

不需要任何客户端，直接喂 JSON-RPC 给脚本即可看到它"自我介绍"的原文：

在仓库根目录运行：

```bash
printf '%s\n' \
'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' \
'{"jsonrpc":"2.0","method":"notifications/initialized"}' \
'{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
| uv run python notify_mcp.py 2>/dev/null
```

- 第 1 条响应的 `serverInfo.name` = `notify`（服务器身份）。
- 第 2 条响应的 `tools[0].description` = `send_notification` 的 docstring（工具说明）。

`tests/test_introspection.py` 把上面这些断言固化成了单元测试。

## 自我介绍信息的原文 JSON

下面是上面命令实际返回的两段 JSON（截取自本仓库当前代码；`version` 由
安装的 `mcp` 包决定，可能随版本变化）。

### `initialize` 的响应 —— 服务器身份

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2024-11-05",
    "capabilities": {
      "experimental": {},
      "prompts": { "listChanged": false },
      "resources": { "subscribe": false, "listChanged": false },
      "tools": { "listChanged": false }
    },
    "serverInfo": {
      "name": "notify",
      "version": "1.27.2"
    }
  }
}
```

### `tools/list` 的响应 —— 工具自我介绍

`description` 字段（带 `\n` 的多行字符串）就是 `send_notification` 的 docstring，
也是 AI 唯一读到的"这个工具是干什么的"。`inputSchema` 由函数类型注解自动生成。

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "tools": [
      {
        "name": "send_notification",
        "description": "Push a short notification to the user's phone (Telegram) via the local gateway.\n\n    Use this to proactively reach the user when they may be away from the terminal:\n    a long-running task finished, a build/training run succeeded or failed, or you\n    have hit something that needs their decision before you can continue. Do NOT use\n    it for routine progress chatter or to echo an answer they are clearly watching.\n\n    Args:\n        message: The notification body. Keep it one line and lead with what they'd\n            act on (e.g. \"train run failed: OOM at step 1200\").\n        title: Optional short bold title (e.g. the node or job name).\n        tag: Which configured recipient group to send to (default \"default\").\n\n    Returns \"ok\" on success, or an error string describing why it failed.\n    ",
        "inputSchema": {
          "properties": {
            "message": { "title": "Message", "type": "string" },
            "title": { "default": "", "title": "Title", "type": "string" },
            "tag": { "default": "default", "title": "Tag", "type": "string" }
          },
          "required": ["message"],
          "title": "send_notificationArguments",
          "type": "object"
        },
        "outputSchema": {
          "properties": {
            "result": { "title": "Result", "type": "string" }
          },
          "required": ["result"],
          "title": "send_notificationOutput",
          "type": "object"
        }
      }
    ]
  }
}
```

## 关于"返回的信息是不是中文"

要分清两类内容，它们互不相干：

1. **介绍信息 / 工具返回值** —— 当前都是**英文**：
   - 工具说明来自英文 docstring；
   - `send_notification` 调用后回给 AI 的是 `"ok"` 或英文错误串
     （如 `HTTP 401: {"ok": false, "error": "bad token"}`）。
   想中文化，改 `notify_mcp.py` 的 docstring 和 `_post()` 的错误串即可。

2. **真正推到手机(Telegram)的消息** —— 由 AI 传入的 `message` / `title` 决定，
   AI 写中文就是中文，与上面的英文介绍无关。

---

## English summary

MCP servers don't expose a "self-description URL". This server speaks **stdio
JSON-RPC**. A client learns what the server is and does via two methods:

- `initialize` → `serverInfo.name` (`notify`, from `FastMCP("notify")`).
- `tools/list` → each tool's `name`, `description` (the function **docstring**),
  and `inputSchema` (derived from type hints).

So the tool's description that the AI reads **is** the `send_notification`
docstring in `notify_mcp.py`. `ABOUT.txt` / `README*.md` are for humans only.
`tests/test_introspection.py` locks these facts in as assertions.
