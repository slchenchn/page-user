# messagers —— MCP 推送通知工具

[English](README.md) | 简体中文

一个 MCP 服务器，为任意 MCP 客户端（Claude Code 等）提供一个 `send_notification`
工具。AI 主动调用它，把一条简短消息推送到你的手机 —— 无需查阅任何文档，也不用
记 curl 命令或 token。它是一个**薄封装**：该工具只是向 Apprise 推送网关发起
`POST` 请求；所有聊天凭据 / 代理 / 频道配置都放在网关里。

```
Claude / MCP 客户端 ── send_notification(message, title?, tag?) ──► notify_mcp.py
                                                                       │ HTTP POST (+bearer)
                                                                       ▼
                                          apprise 网关 (node64:27319) ──► Telegram
```

网关本身（服务、systemd、Telegram/飞书 配置、代理）的文档在 slime 仓库的
`NOTIFY_GATEWAY.md` 中。

## 工具

`send_notification(message: str, title: str = "", tag: str = "default") -> str`
—— 把 `message`（可带一个加粗的 `title`）推送到收件人分组 `tag`。
成功返回 `"ok"`，失败返回错误信息字符串。

## 安装

```bash
pip install -r requirements.txt    # 仅依赖 `mcp`
```

## 配置

通过环境变量配置（工具在运行时读取）：

| 环境变量 | 默认值 | 含义 |
|---|---|---|
| `NOTIFY_GATEWAY_URL` | `http://node64:27319/notify` | 网关端点 |
| `NOTIFY_GATEWAY_TOKEN` | —— | bearer token（优先级高于文件） |
| `NOTIFY_TOKEN_FILE` | 脚本同目录下的 `./.token` | 存放 bearer token 的文件 |

把网关的 bearer token 放进一个**被 gitignore 忽略**的 `.token` 文件（推荐做法 ——
可以让密钥既不进 git，也不进 MCP 客户端配置）：

```bash
printf '%s' '<BEARER_TOKEN>' > .token && chmod 600 .token
```

## 注册到 Claude Code

用户级作用域（在每个项目中都可用）：

```bash
claude mcp add notify -s user -- python3 /nfs/FM/chenshuailin/projects/messagers/notify-mcp/notify_mcp.py
```

重启 / 重新连接 Claude Code，使其加载新的服务器。之后 `send_notification`
工具会自动出现在工具列表中 —— AI 读取的是工具描述，而不是这份 README。

要指向另一个网关，加上 `-e NOTIFY_GATEWAY_URL=http://<host>:<port>/notify`。

## 测试（无需 MCP 客户端）

```bash
python3 -c "from notify_mcp import _post; print(_post('messagers MCP test','node64'))"
# -> (True, '{"ok": true, ...}')  并且会收到一条 Telegram 消息
```
