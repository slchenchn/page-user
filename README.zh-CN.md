# page-user — AI 主动推送通知的 MCP

[English](README.md) | 简体中文

一个 MCP 服务器,给任意 MCP 客户端(Claude Code、Codex CLI 等)提供 `page_user`
工具。AI 在需要时主动调用它,通过 Telegram 把简讯推到你手机——长任务完成、运行
失败、需要你决策、或你要求定时汇报进度时。每条消息都带上**机器名**、**哪个 CLI**
发的、**session 标签**,以及可选的**表格**(自动对齐渲染)。

```
Claude Code / Codex ── page_user(message, title?, host?, session?, agent?, table?, tag?) ──►
        (配置里只是一个 URL + token)                                                         │
                                                                                             ▼
                                              Cloudflare Worker(远程 MCP) ──► Telegram
```

有两种形态。**推荐用 Cloudflare 远程 MCP**;最初的**自建 Apprise 网关**作为
legacy 备选保留(见文末)。

## 推荐:Cloudflare 上的远程 MCP

整个服务器就是 [`cloudflare/`](./cloudflare) 里的一个 Cloudflare Worker——无状态
MCP(Streamable HTTP)、bearer 鉴权、直连 Telegram。机器上不跑任何进程;改一次
重新部署,所有客户端立即生效。

1. **部署** Worker 并设置 secret——完整保姆级步骤见
   [`cloudflare/README.md`](./cloudflare/README.md)。最终得到形如
   `https://<name>.<subdomain>.workers.dev/mcp` 的端点和一个 bearer `AUTH_TOKEN`。

2. **注册**到每台机器的 CLI:

   ```bash
   PAGE_USER_TOKEN=<AUTH_TOKEN> ./scripts/install_page_user.sh
   ```

   它会删掉旧的 `notify`,并把 `page-user` 加进 Claude Code(user scope)和 Codex
   (`~/.codex/config.toml`),自动写入本机 hostname(`X-Host`)和 CLI 名
   (`X-Agent`)。部署名不同就用 `PAGE_USER_URL` 覆盖端点。

3. **验证**:`claude mcp list`(应显示 `page-user … ✔ Connected`)和
   `codex mcp list`。

> **出网前提**:客户端必须能访问 `*.workers.dev`(这个默认域名直连常被阻断——
> 环境里有可用的 HTTP(S) 代理即可,CLI 会继承 `HTTPS_PROXY`)。若某台机器完全连不上
> `*.workers.dev`,改为给 Worker 绑定自定义域名。

### 这个工具

`page_user(message, title?, host?, session?, agent?, table?, tag?)`——推送一条
格式化通知。只有 `message` 必填;`host`/`agent` 默认取注册时设的 `X-Host`/`X-Agent`
头,`tag` 选收件组(`TARGETS` secret),`table` 是二维字符串数组,渲染成对齐的
等宽表格。模型是从 MCP 的 schema 自动学会怎么用的——它**不读**这个 README。要改
工具或其说明,编辑 `cloudflare/worker.js` 后 `npx wrangler deploy`,所有客户端即时更新。

### 手动注册

```bash
# Claude Code(user scope):
claude mcp add --transport http page-user https://<name>.<subdomain>.workers.dev/mcp \
  -H "Authorization: Bearer <AUTH_TOKEN>" -H "X-Host: $(hostname)" -H "X-Agent: claude-code" -s user

# Codex——加到 ~/.codex/config.toml:
# [mcp_servers.page-user]
# url = "https://<name>.<subdomain>.workers.dev/mcp"
# http_headers = { "Authorization" = "Bearer <AUTH_TOKEN>", "X-Host" = "<host>", "X-Agent" = "codex" }
```

---

## Legacy:自建 Apprise 网关

最初的设计是一个轻量 Python MCP 包装(`notify_mcp.py`,工具 `send_notification`),
它 POST 到自建的 Apprise 网关(`server.py`),再由网关转发到 Telegram/飞书 等。
无法或不想用 Cloudflare 时可用这套。依赖用 [uv](https://docs.astral.sh/uv/) 管理:

```bash
uv sync --extra gateway       # 包装 + apprise
./scripts/start_gateway.sh    # 启动网关(需要 ./token 和 ./targets.json)
./scripts/install_mcp.sh      # 把 `notify` MCP 注册到 Claude Code + Codex
```

详情:

- [`docs/NOTIFY_GATEWAY.md`](./docs/NOTIFY_GATEWAY.md) — 网关部署示例(systemd、代理、Telegram/飞书)。
- [`docs/MCP_INTROSPECTION.md`](./docs/MCP_INTROSPECTION.md) — 客户端如何发现服务器身份与工具。
- [`docs/ABOUT.txt`](./docs/ABOUT.txt) — 简短的人类向介绍。

## 单元测试(legacy Python 代码)

```bash
uv run pytest -q                   # 无需联网
uv run pre-commit run --all-files  # ruff 格式化/检查
```
