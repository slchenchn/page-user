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
                                              apprise 网关 ──► Telegram / 飞书 / ...
```

用 `NOTIFY_GATEWAY_URL` 把封装指向你自己的网关（见「配置」）。网关本身（服务 +
如何部署）的文档见 [`docs/NOTIFY_GATEWAY.md`](./docs/NOTIFY_GATEWAY.md)；那份文档
描述的是**一个示例部署**（Linux + systemd），主机、端口、代理在不同机器上各不相同。

## 工具

`send_notification(message: str, title: str = "", tag: str = "default") -> str`
—— 把 `message`（可带一个加粗的 `title`）推送到收件人分组 `tag`。
成功返回 `"ok"`，失败返回错误信息字符串。

## 安装

依赖用 [uv](https://docs.astral.sh/uv/) 管理（Python 3.12，已在 `.python-version`
固定；锁文件 `uv.lock` 已提交）：

```bash
uv sync                    # 封装依赖（mcp）+ 开发工具（pytest、pre-commit）
uv sync --extra gateway    # 额外装 apprise，用于本地运行网关
```

## 脚本

| 脚本 | 作用 |
|---|---|
| `scripts/install_mcp.sh` | 把本 MCP 注册到已安装的客户端（Claude Code 用户级 + Codex CLI 全局）。可重复执行。 |
| `scripts/start_gateway.sh` | 在前台运行 Apprise 推送网关（`server.py`），自带 HOST/PORT 默认值。 |

```bash
./scripts/install_mcp.sh      # 把 MCP 加到 Claude Code + Codex CLI
./scripts/start_gateway.sh    # 启动网关（需要 ./token 和 ./targets.json）
```

实际部署通常用服务管理器（如 systemd）托管网关，见
[`docs/NOTIFY_GATEWAY.md`](./docs/NOTIFY_GATEWAY.md)；`start_gateway.sh` 用于本地 / 手动运行。

## 配置

通过环境变量配置（工具在运行时读取）：

| 环境变量 | 默认值 | 含义 |
|---|---|---|
| `NOTIFY_GATEWAY_URL` | `http://localhost:27319/notify` | 网关端点 —— 设成你的网关 host:port |
| `NOTIFY_GATEWAY_TOKEN` | —— | bearer token（优先级高于文件） |
| `NOTIFY_TOKEN_FILE` | 脚本同目录下的 `./.token` | 存放 bearer token 的文件 |

默认值假设网关跑在同一台机器上。在其它机器上，把 `NOTIFY_GATEWAY_URL` 设成网关
实际监听的地址（注册时先 `export NOTIFY_GATEWAY_URL=...`，`./scripts/install_mcp.sh` 会把它
写进注册命令）。

把网关的 bearer token 放进一个**被 gitignore 忽略**的 `.token` 文件（推荐做法 ——
可以让密钥既不进 git，也不进 MCP 客户端配置）：

```bash
printf '%s' '<BEARER_TOKEN>' > .token && chmod 600 .token
```

## 注册到 Claude Code / Codex CLI

最简单：在仓库目录下运行安装脚本（它自动识别仓库路径，并用 `uv run` 启动命令
把 MCP 注册到两个客户端，这样 server 使用本仓库锁定的依赖）：

```bash
# 可先指向你的网关，它会被写进注册命令：
export NOTIFY_GATEWAY_URL=http://<gateway-host>:<port>/notify
./scripts/install_mcp.sh
```

也可以手动注册（把 `<repo>` 换成本仓库的绝对路径）：

```bash
# Claude Code，用户级作用域（每个项目都可用）：
claude mcp add notify -s user -- uv run --directory <repo> python notify_mcp.py

# Codex CLI（写入 ~/.codex/config.toml，用 `codex mcp list` 验证）：
codex mcp add notify -- uv run --directory <repo> python notify_mcp.py
```

重启 / 重新连接客户端，使其加载新的服务器。之后 `send_notification` 工具会自动
出现在工具列表中 —— AI 读取的是工具描述，而不是这份 README。

要指向网关，加上 `-e NOTIFY_GATEWAY_URL=http://<gateway-host>:<port>/notify`
（Claude）/ `--env ...`（Codex）。

> **Windows：** `.sh` 脚本需要 Git Bash / WSL。没有的话就按上面手动注册
> （用 `where uv` 确认 `uv` 在 PATH 上），`<repo>` 用原生路径。

## 测试（无需 MCP 客户端）

```bash
uv run python -c "from notify_mcp import _post; print(_post('test from notify-mcp', title='hello'))"
# -> (True, '{"ok": true, ...}')  并且会收到一条聊天消息
```

## 单元测试

```bash
uv run pytest -q    # 28 个用例，无需联网
```

`tests/` 覆盖：封装层（`test_notify_mcp.py`）、网关（用桩 `apprise` 模块，
`test_server.py`）、以及 MCP 自我介绍契约（`test_introspection.py`）。
全部不触碰真实网络或网关。

## 代码检查 / 格式化（pre-commit）

用 [ruff](https://docs.astral.sh/ruff/) 通过 pre-commit 强制格式化和 lint；
`uv-lock` 钩子保证 `uv.lock` 与 `pyproject.toml` 同步。

```bash
uv run pre-commit install        # 每个克隆执行一次 —— 之后每次提交自动跑钩子
uv run pre-commit run --all-files
```

## 文档

全部在 [`docs/`](./docs) 下：

- [`docs/NOTIFY_GATEWAY.md`](./docs/NOTIFY_GATEWAY.md) —— 网关的示例部署（systemd、代理、Telegram/飞书）。
- [`docs/MCP_INTROSPECTION.md`](./docs/MCP_INTROSPECTION.md) —— 客户端如何发现本 server 的身份和工具
  （工具说明就是 `send_notification` 的 docstring，没有 URL 路径）。
- [`docs/ABOUT.txt`](./docs/ABOUT.txt) —— 简短的中文介绍。
