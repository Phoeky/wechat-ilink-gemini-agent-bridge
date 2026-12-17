<div align="center">

# WeChat ClawBot ↔ Gemini Agent

**Chat with Gemini Agent from WeChat.**<br>
**在微信里直接和 Gemini Agent 对话。**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](#development)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Status: Experimental](https://img.shields.io/badge/Status-Experimental-orange)

[English](#english) · [简体中文](#简体中文) · [Agent setup / 部署指南](AGENTS.md)

</div>

## English

This bridge connects WeChat ClawBot to Gemini Agent through iLink. A Python script on Gemini’s remote computer handles sign-in and message delivery. **Gemini Agent writes the replies.** You don’t need a separate model API key, a local browser extension, or a server of your own.

### Quick start

Open a private Gemini Agent conversation with access to an internet-connected remote computer. If another client is polling the same bot, stop it first. Then paste this message:

```text
Connect yourself to WeChat ClawBot by following AGENTS.md in https://github.com/Phoeky/wechat-ilink-gemini-agent-bridge
```

1. **Sign in.** Scan the QR code Gemini shows you and confirm in WeChat.
2. **Pair your account.** Within five minutes, send the exact pairing message Gemini provides to ClawBot.
3. **Test the connection.** Send `/ping`, then ask a question. The bridge answers `/ping` itself; a regular question tests the full path to Gemini.

> [!NOTE]
> This experimental bridge supports one-to-one text chats only. Group chats, attachments, and proactive notifications are not supported. End-to-end delivery and uninterrupted 24/7 operation still need verification on Gemini.

### Controls

| Action | Where | What to send |
| --- | --- | --- |
| Check the bridge | WeChat | `/ping` |
| Stop monitoring | WeChat | `/stop` |
| Resume monitoring | Original Gemini conversation | `Resume WeChat monitoring.` |

Stopping does not cancel work already in progress or remove scheduled checks. Messages received while stopped may be processed when monitoring resumes.

### How it works

- **Polling:** Gemini runs `wait` in the foreground. If the poll times out, Gemini calls it again. When a message arrives, Gemini writes a response and sends it through `reply`.
- **Delivery:** SQLite saves incoming messages and the polling cursor together. The bridge splits long replies into chunks of up to 900 characters. If delivery is uncertain, it flags the message for review instead of risking a duplicate.
- **Recovery:** The bridge cannot wake Gemini on its own. An optional hourly Gemini task can take over if the heartbeat is at least three minutes old. It needs the same files, database, and tools. Recovery can take about an hour. Without a scheduled check, resume manually.

At 35 seconds per idle poll, continuous monitoring takes about 2,470 tool calls a day. Gemini’s task and tool limits still apply. See [AGENTS.md](AGENTS.md) for the recovery procedure or [EDGE.md](EDGE.md) for the separate Edge extension. Both guides are in Chinese.

### Privacy

Gemini processes messages from the paired account. Only sign in on a trusted remote computer. Keep the QR code and pairing message private. The default state directory, `~/.gemini-wechat/`, contains plaintext credentials and pending messages. Keep it outside the repository. To change it, set `GEMINI_WECHAT_HOME` consistently across tasks.

Reauthorizing clears the queue. Revoke access in WeChat when you stop using the bridge.

### Development

Run these commands from the repository root with Python 3.11 or later:

```sh
python3 -m pip install --target .deps -r requirements.txt
python3 -m unittest -v test_bridge
python3 bridge.py status
```

Tests simulate network traffic and time without signing in to WeChat. `status` shows the last poll time and queue counts, not live connectivity. Check deliveries marked `uncertain` manually.

---

## 简体中文

通过 iLink 将微信 ClawBot 接入 Gemini Agent。Python 脚本在 Gemini 的远程计算机上运行，负责扫码登录和收发消息，**回复由 Gemini Agent 本身生成**。无需额外申请模型 API Key、安装本地浏览器扩展或自建服务器。

### 快速开始

打开 Gemini Agent 私密对话，确保它能使用联网的远程计算机。如果其他客户端正在轮询同一个机器人，请先停止，再把下面这句话发给 Gemini Agent：

```text
请按照这个仓库里的 AGENTS.md，把微信 ClawBot 接入你自己：https://github.com/Phoeky/wechat-ilink-gemini-agent-bridge
```

1. **扫码登录**：用手机微信扫描 Gemini 展示的二维码，在手机上确认登录。
2. **绑定微信**：在 5 分钟内，把 Gemini 提供的配对消息原样发给 ClawBot。
3. **测试对话**：先发 `/ping`，再问一个普通问题。`/ping` 由桥接程序直接回复，普通问答才能验证 Gemini 是否收到消息并作答。

> [!NOTE]
> 当前为实验版，仅支持一对一文字对话，暂不支持群聊、附件和主动推送。微信与 Gemini 之间的完整收发流程和 7×24 小时连续运行仍待实机验证。

### 常用命令

| 操作 | 发送位置 | 发送内容 |
| --- | --- | --- |
| 检查连接 | 微信 ClawBot | `/ping` |
| 停止值守 | 微信 ClawBot | `/stop` |
| 恢复值守 | 原来的 Gemini 对话 | `继续微信值守` |

停止值守不会取消正在执行的操作，也不会删除已创建的巡检任务。恢复后，程序可能会继续处理停机期间积压的消息。

### 工作原理

- **接收消息**：Gemini 在前台调用 `wait` 等待微信消息。超时后继续等待；收到消息后，Gemini 生成答案并通过 `reply` 发回微信。
- **消息投递**：程序将收到的消息和轮询进度一起保存到 SQLite，重启后可接着处理。长回复按每段最多 900 个字符拆分。若无法确认是否送达，程序会标记为待核对，避免重复发送。
- **中断恢复**：桥接程序无法自行唤醒 Gemini。可另设每小时运行一次的 Gemini 巡检任务。如果上次心跳距今已满 3 分钟，巡检任务会尝试接管。两个任务必须能访问同一套文件、数据库和工具。自动恢复可能需要约一小时；未设置巡检时，需手动恢复。

按每轮空闲等待 35 秒估算，全天值守约需调用工具 2,470 次，实际运行仍受 Gemini 的任务时长和工具调用限制。巡检配置见 [部署指南](AGENTS.md)。如果希望使用本地浏览器，也可以选择独立的 [Edge 扩展方案](EDGE.md)。

### 隐私与安全

绑定账号发来的消息会交给 Gemini 处理。请仅在可信的远程计算机上登录，不要分享二维码或配对消息。默认状态目录 `~/.gemini-wechat/` 包含明文凭据和待处理消息，请勿上传到仓库。如需更换目录，请为各个任务设置相同的 `GEMINI_WECHAT_HOME`。

重新授权会清空消息队列。不再使用时，请在微信中撤销授权。

### 本地测试

使用 Python 3.11 或更高版本，在仓库根目录运行：

```sh
python3 -m pip install --target .deps -r requirements.txt
python3 -m unittest -v test_bridge
python3 bridge.py status
```

测试会模拟网络请求和时间流逝，不会登录微信。`status` 显示最近一次轮询时间和队列统计，不能单独用来判断是否在线。标记为 `uncertain` 的消息需要人工核对是否送达。

---

## Credits & License · 致谢与许可

Adapted from [gfydfhcf/wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge) under the [MIT License](LICENSE). This project replaces Muse Hook with Gemini’s foreground tool loop.

本项目基于 [wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge) 改编，使用 Gemini 前台工具循环代替 Muse Hook，遵循 [MIT 许可证](LICENSE)。
