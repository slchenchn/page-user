# Push Notification Gateway (Apprise) — LEGACY

> **这是 legacy 自建方案。** 推荐用 Cloudflare 远程 MCP(见 [`../cloudflare/README.md`](../cloudflare/README.md)),
> 它无需自建网关、无需每台机器部署。本文档保留给不便使用 Cloudflare 的场景。

一个部署在 **node64** 上的本地 HTTP 推送网关:任何 AI / 脚本 `POST` 一条消息,它经
[Apprise](https://github.com/caronc/apprise) 转发到聊天软件(当前接 **Telegram**)。
目的是让长任务、训练、Agent 自己把状态推给你,不用一直盯着终端。

聊天平台凭据只集中在网关一处;调用方只需要会 `curl` 一个内网地址。

## 怎么用(调用方)

```bash
curl -s --noproxy '*' -m 20 -X POST node64:27319/notify \
  -H "Authorization: Bearer <BEARER_TOKEN>" \
  -d '{"title":"node64","body":"训练第3轮跑完 loss=1.23"}'
```

> `<BEARER_TOKEN>` 由部署时生成,使用者自行填入。

- 成功返回 `{"ok": true, "tag": "default", "targets": 1}`;失败 `ok:false`(见排查)。
- `--noproxy '*'` 必加:本机/内网请求不要走 clash 代理,否则被代理拦。
- 请求体字段:`body`(必填,消息正文)、`title`(可选,粗体标题)、`tag`(可选,选哪组接收方,默认 `default`)。
- 调用方在 node64 上用 `localhost:27319`;在同集群其它节点上用 `10.11.2.164:27319`。

## 关键参数一览

| 项 | 值 |
|---|---|
| 服务名 | `apprise-push.service`(systemd,开机自启 + 崩溃自重启) |
| 监听 | `0.0.0.0:27319`(node64 内网 IP `10.11.2.164`) |
| 代码 | `/root/apprise-push/server.py`(纯标准库 + apprise) |
| 接收方配置 | `/root/apprise-push/targets.json` |
| 访问 token | Bearer 鉴权,部署时由 `openssl rand` 生成,使用者填入请求头 |
| 出口代理 | `HTTPS_PROXY=http://127.0.0.1:7883`(clash-rs,发 Telegram 必经) |
| 当前通道 | Telegram bot `@Msg_H20_bot` → chat `8969334256` |

## 架构

```
任意 AI / 脚本 ──POST /notify──►  apprise-push (node64:27319)  ──HTTPS via clash:7883──►  Telegram
   (Codex / Claude / curl)        持有 bot token + chat_id                                @Msg_H20_bot
```

Telegram 的 `api.telegram.org` 在本环境**直连不通**,必须经 clash 代理(`127.0.0.1:7883`)出去;
飞书 `open.feishu.cn` 则可直连(见“切换到飞书”)。

## 接收方配置:targets.json

```json
{"default": ["tgram://<bot_token>/<chat_id>"]}
```

- 键是 `tag`,值是 Apprise URL 列表(可多条 = 同时发多个目标 / 多平台)。
- 每次请求**热加载**此文件,改完无需重启。
- 多通道示例:`{"default": ["tgram://.../..."], "urgent": ["tgram://.../...", "tgram://.../<群id>"]}`,
  调用时传 `"tag":"urgent"` 即走第二组。

### Telegram URL 怎么来
1. Telegram 搜 `@BotFather` → `/newbot` → 拿 **bot token**(形如 `123456789:AAH...`)。
2. 给新 bot 发任意一条消息(bot 不能主动发给从未联系它的人)。
3. 取 chat_id(经代理调 `getUpdates`):
   ```bash
   ssh node64 'curl -s -x http://127.0.0.1:7883 \
     "https://api.telegram.org/bot<bot_token>/getUpdates"' | python3 -m json.tool
   # 在 result[].message.chat.id 里
   ```
4. 写成 `tgram://<bot_token>/<chat_id>`。

## 从零部署(node64 可复现)

```bash
ssh node64
pip install apprise                      # 系统级,供 systemd 的 /usr/bin/python3 使用
mkdir -p /root/apprise-push
# 1) server.py —— 见仓库内本节末尾的完整代码,落到 /root/apprise-push/server.py
# 2) 生成访问 token
openssl rand -hex 16 > /root/apprise-push/token && chmod 600 /root/apprise-push/token
# 3) 接收方
echo '{"default": ["tgram://<bot_token>/<chat_id>"]}' > /root/apprise-push/targets.json
# 4) systemd unit
cat > /etc/systemd/system/apprise-push.service << 'EOF'
[Unit]
Description=Apprise push gateway
After=network.target

[Service]
Type=simple
WorkingDirectory=/root/apprise-push
Environment=HOST=0.0.0.0
Environment=PORT=27319
Environment=HTTPS_PROXY=http://127.0.0.1:7883
Environment=HTTP_PROXY=http://127.0.0.1:7883
Environment=NO_PROXY=localhost,127.0.0.1
ExecStart=/usr/bin/python3 /root/apprise-push/server.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable --now apprise-push
```

`server.py`(纯标准库,无额外依赖;接收 `/notify`,鉴权,热加载 targets,调 apprise 发送):

```python
#!/usr/bin/env python3
"""Apprise push gateway. POST /notify {"body","title","tag"}; GET /health."""
import json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, "targets.json")
TOKENF = os.path.join(BASE, "token")

def load_json(p, default):
    try:
        with open(p) as f: return json.load(f)
    except Exception: return default

def auth_token():
    try:
        with open(TOKENF) as f: return f.read().strip()
    except Exception: return None

class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path.startswith("/health"): return self._send(200, {"ok": True})
        self._send(404, {"ok": False, "error": "not found"})
    def do_POST(self):
        if not self.path.startswith("/notify"):
            return self._send(404, {"ok": False, "error": "use POST /notify"})
        tok = auth_token()
        if tok:
            got = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
            if got != tok: return self._send(401, {"ok": False, "error": "bad token"})
        n = int(self.headers.get("Content-Length", 0) or 0)
        try: d = json.loads(self.rfile.read(n) or b"{}")
        except Exception: return self._send(400, {"ok": False, "error": "bad json"})
        body = str(d.get("body") or d.get("text") or "")
        if not body: return self._send(400, {"ok": False, "error": "empty body"})
        title = str(d.get("title", ""))
        tag = str(d.get("tag", "default"))
        targets = load_json(CONFIG, {})
        urls = targets.get(tag) or targets.get("default") or []
        if not urls: return self._send(503, {"ok": False, "error": "no targets for tag=%s" % tag})
        import apprise
        ap = apprise.Apprise()
        for u in urls: ap.add(u)
        ok = ap.notify(body=body, title=title)
        self._send(200 if ok else 502, {"ok": bool(ok), "tag": tag, "targets": len(urls)})
    def log_message(self, fmt, *a):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % a))

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "27319"))
    sys.stderr.write("apprise-push listening on %s:%d\n" % (host, port))
    ThreadingHTTPServer((host, port), H).serve_forever()
```

## 运维 / 排查

| 现象 | 原因 / 处理 |
|---|---|
| **改了 unit 或环境后行为没变** | 本机 `systemctl restart` 有时不真正重启(踩过)。**必须 `systemctl stop` 然后 `systemctl start`**,并 `tr '\0' '\n' < /proc/$(systemctl show -p MainPID --value apprise-push)/environ \| grep -i proxy` 确认新进程拿到了代理变量。 |
| `ok:false` / 502 | apprise 发送失败。先确认服务进程有代理环境变量;再手动复现:`ssh node64 'export HTTPS_PROXY=http://127.0.0.1:7883; python3 -c "import logging,apprise;logging.basicConfig(level=logging.DEBUG);a=apprise.Apprise();a.add(open(\"/root/apprise-push/targets.json\").read());..."'`(或直接 `getMe`/`sendMessage` 调 Telegram API 看返回)。 |
| 401 bad token | 缺 `Authorization: Bearer <BEARER_TOKEN>` 头,或值不对。 |
| 503 no targets | `targets.json` 里该 `tag` 没有 URL。 |
| 完全发不出去 | clash 代理(7883)是否还活着:`ssh node64 'curl -s -m6 -x http://127.0.0.1:7883 -o /dev/null -w "%{http_code}\n" https://api.telegram.org/'`(302 = 通)。 |
| 看日志 | `ssh node64 'journalctl -u apprise-push -n 50 --no-pager'` |

## 已知风险

- **依赖 clash 代理(7883)**:它是个人订阅(`/mnt/md1/chenshuailin/set_env/clash`)起的进程,挂了 Telegram 推送即失效 —— 而“出事告警”恰恰这时发不出来。把它当尽力而为的通知,别当强保证。
- **每套环境独立**:本网关只服务 node64 所在环境;另一套不互通的环境需各自部署一个,都指向同一个 bot/chat,用 `title` 前缀区分来源即可。

## 切换到飞书(无代理依赖,更稳)

飞书 `open.feishu.cn` 在本环境直连可达,不依赖 clash。Apprise 1.11 原生支持 `feishu://`:
1. 飞书群 → 群机器人 → 添加自定义机器人 → 复制 webhook `https://open.feishu.cn/open-apis/bot/v2/hook/<token>`。
2. `targets.json` 改为 `{"default": ["feishu://<token>"]}`(改完热加载,无需重启)。
3. 若该环境无需代理,可从 unit 删掉 `*_PROXY` 行(stop→start 生效)。
