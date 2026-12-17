# WeChat ClawBot ↔ Gemini Agent

[English](#english) · [简体中文](#简体中文) · [Agent instructions / 部署指令](AGENTS.md) · [MIT](LICENSE)

## English

Send a message to WeChat ClawBot and let **Gemini Agent itself** answer. The Python bridge runs on the Agent’s remote computer and handles WeChat iLink login, polling and delivery. It does not call a separate LLM, require another API key, or depend on a local browser extension.

**Status: experimental, text only.** The driver has no built-in limit on polling rounds. It cannot wake Gemini on its own. Real end-to-end delivery, cross-task recovery and uninterrupted 24/7 operation still need validation on Gemini.

### Get started

Paste this into a private **Gemini Agent** conversation with access to a remote computer and the internet:

> Connect yourself to WeChat ClawBot using https://github.com/Phoeky/wechat-ilink-gemini-agent-bridge. Review AGENTS.md, bridge.py and requirements.txt, then deploy the Python bridge on your remote computer. Show me the QR code, wait for me to scan it and give me the pairing message. Once paired, keep processing text messages in the foreground. Ask before enabling hourly recovery checks.

1. Scan the QR code in WeChat and confirm on your phone. The Agent receives a bot login credential. Only use a trusted remote environment.
2. Within five minutes, send the **exact pairing message** to ClawBot. Keep both the QR code and pairing message private. Stop other clients polling the same bot first.
3. Send `/ping` to test the bridge, then ask `What is 2 + 3?` to test Gemini’s response. The built-in `/ping` reply alone does not verify model inference.

### How it stays online

```text
WeChat ClawBot ⇄ iLink ⇄ bridge.py ⇄ Gemini Agent
                            ↕
                       SQLite queue
```

Each `wait` command performs at most one long poll. Gemini calls it again after an idle timeout. When a message arrives, Gemini generates the answer and passes it to `reply`. The queue saves messages and the polling cursor together. Long replies are split into 900-character chunks. An ambiguous send is flagged for manual review rather than retried automatically.

- **Stop:** send `/stop` in WeChat. This does not cancel an action already underway or remove a schedule. To resume, tell Gemini in the original conversation: “Resume WeChat monitoring.” Pending messages may be processed on restart.
- **Recovery:** an optional hourly Gemini task can check for a stale heartbeat after 180 seconds. It must have access to the same files, database and tools. A missed check can mean about an hour offline. No schedule is installed by this repository. Without a running Agent or scheduler, recovery is manual.
- **Limits:** at 35 seconds per idle poll, expect roughly 2,469 tool calls per day. Platform task and tool limits still apply. No groups, attachments or unsolicited notifications. For the independent browser alternative, see [Edge instructions (Chinese)](EDGE.md).
- **Privacy:** paired messages are processed by Gemini. `~/.gemini-wechat/` contains plaintext credentials, the cursor and pending messages. Keep it private and outside the checkout. Set `GEMINI_WECHAT_HOME` to use a different private directory consistently. Reauthorizing clears the queue. Revoke access in WeChat when retiring the bridge.

### Local checks

Use Python 3.11+ in the project directory. Tests simulate the network and clock; they do not sign you in. `status` reports the most recent wait time and queue counts, not proof of availability. Check `uncertain` deliveries manually.

```sh
python3 -m pip install --target .deps -r requirements.txt
python3 -m unittest -v test_bridge
python3 bridge.py status
```

See [AGENTS.md](AGENTS.md) for the deployment protocol and watchdog prompt in Chinese. Adapted from [gfydfhcf/wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge) under MIT. This project uses a foreground tool loop instead of Muse Hook.

---

## 简体中文

在微信 ClawBot 里发消息，由 **Gemini Agent 本体**生成回复。Python 桥接程序运行在 Agent 的远程计算机上，负责微信 iLink 扫码、收消息和回传。不需要额外的大模型 API Key、本地浏览器插件或自建服务器。

**当前为实验版，仅支持文字。** 程序不限制轮询次数，但不能自行唤醒 Gemini。真实微信双向收发、跨任务接管和连续 7×24 小时运行仍待 Gemini 实机验证。

### 一句话接入

打开具备远程计算机和联网能力的 **Gemini Agent** 私密对话，发送：

> 帮我用 https://github.com/Phoeky/wechat-ilink-gemini-agent-bridge 把微信 ClawBot 接入你自己。请先检查 AGENTS.md、bridge.py 和 requirements.txt，在你的远程计算机部署 Python 版。展示二维码让我扫码，再给我配对消息。绑定后持续前台值守，空闲超时后继续等待。启用每小时巡检前请先征得我同意。

1. 用手机微信扫码并确认。授权后，Agent 的远程环境将持有机器人登录凭据，请只在可信环境使用。
2. 在五分钟内把 Agent 给出的**完整配对消息**发给 ClawBot。不要分享二维码或配对码；先停掉使用同一机器人的其他轮询客户端。
3. 发 `/ping` 检查桥接，再发「2 加 3 等于多少？」验证 Gemini 是否真正参与回复。仅收到 `/ping` 回执不能证明模型链路正常。

### 持续值守与恢复

每次 `wait` 最多完成一次长轮询，空闲超时后由 Gemini 再次调用。收到消息后，Gemini 自己生成答案并调用 `reply`。SQLite 同时保存消息与轮询游标，支持重启恢复。长回复按每段 900 个字符拆分；发送结果不确定时标记为待核对，不自动重发。

- **停止与恢复：** 微信发送 `/stop` 顺序停止，不取消正在进行的操作，也不删除已有调度。在 Gemini 主对话说「继续微信值守」即可要求恢复，期间积压的消息可能在重启后处理。
- **可选巡检：** 每小时由独立的 Gemini 任务检查一次，心跳超过 180 秒未更新时尝试接管。前提是能共享同一项目、状态库和工具。错过检查可能离线约一小时。仓库本身不会创建调度；若主任务已停止且没有可用巡检，需要手动恢复。
- **运行限制：** 按每轮空闲约 35 秒估算，每天约需 2,469 次工具调用，仍受平台任务与工具限制。暂不支持群聊、附件或主动推送。独立的 [Edge 备选方案](EDGE.md) 不参与远程模式。
- **隐私：** 配对微信发来的文字由 Gemini 处理。`~/.gemini-wechat/` 含明文凭据、游标和待处理消息，请放在仓库以外的私有目录，切勿上传。可用 `GEMINI_WECHAT_HOME` 指定固定私有目录。重新授权会清空队列；停用后请在微信撤销授权。

### 本地检查

在项目目录使用 Python 3.11+。测试模拟网络和时间，不会登录微信。`status` 显示最近等待时间和队列计数，不等于在线证明；`uncertain` 表示需要人工核对是否送达。

```sh
python3 -m pip install --target .deps -r requirements.txt
python3 -m unittest -v test_bridge
python3 bridge.py status
```

[AGENTS.md](AGENTS.md) 包含完整部署流程、回复协议和巡检提示词。项目参考 MIT 许可的 [gfydfhcf/wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge)，以 Gemini 前台工具循环替代 Muse Hook。
