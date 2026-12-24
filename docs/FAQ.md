# 常见问题

只回答现有功能相关的问题。没覆盖到的，去 [Issues](https://github.com/Mengjiuya1/vps-quota-watch/issues/new/choose) 提问或报缺陷。

## 它和商家面板有什么区别？为什么数字可能对不上？

它不登录商家面板，直接读本机 Linux `/proc/net/dev` 网卡计数，SQLite 保存历史。商家可能在宿主机侧统计、包含或不包含内网流量，所以口径会有差异。第一次运行时用 `--calibration-offset-gb` 把面板已用流量填为校准值对齐起点，之后本地增量累计；长期仍建议偶尔和面板核对一次。

## 商家计费口径怎么选？

初始化时 `--billing-mode` 四选一：`total` 双向合计、`outbound` 只算出站、`inbound` 只算入站、`max` 取双向较大值。不确定就先看商家说明，或用 `total` 并观察几天与面板的差值再调整。

## 需要什么环境？支持 Windows / macOS 吗？

需要 Linux 和 Python >= 3.10，零第三方依赖。采集依赖 `/proc/net/dev`，所以只支持 Linux（VPS 的典型环境）。

## 一条命令安装失败怎么办？

- `python3: command not found` 或版本低于 3.10：先装/升级 Python（Debian/Ubuntu：`sudo apt install python3 python3-venv`）。
- 提示缺少 `venv`/`ensurepip`：`sudo apt install python3-venv` 后重跑安装命令。
- 下载超时：多为网络问题，确认能访问 github.com 后重跑同一条命令即可，脚本可重复执行。
- 装完提示 `vps-quota-watch: command not found`：`~/.local/bin` 不在 PATH 里，执行 `export PATH="$HOME/.local/bin:$PATH"` 并写进 `~/.bashrc`，或用完整路径 `~/.local/bin/vps-quota-watch`。

## 怎么确认装好了？

依次执行 `vps-quota-watch init ...`、`vps-quota-watch collect`、`vps-quota-watch status`，能看到流量、剩余、日均和系统状态即正常。`status --json` 可输出 JSON。

## 怎么定时采集？

用 `deploy/` 里的 systemd timer 每 5 分钟采集一次，或用 cron：`*/5 * * * * ~/.local/bin/vps-quota-watch collect >/dev/null 2>&1`。不定时采集的话，重启或网卡计数回绕期间的流量会漏记。

## 告警怎么设置？

流量达到 70% / 85% / 95% 时告警，同一周期同一阈值只发一次。通用 Webhook：设置环境变量 `VQW_WEBHOOK_URL`；Telegram：设置 `VQW_TELEGRAM_BOT_TOKEN` 并在初始化时加 `--telegram-chat-id`。用 `vps-quota-watch test-alert` 发测试通知确认。密钥只放环境变量，不要提交到 Git。

## 状态看板怎么打开？能暴露到公网吗？

`VQW_DASHBOARD_TOKEN=<你的Token> vps-quota-watch serve` 后打开 `http://127.0.0.1:8787/?token=<你的Token>`，JSON 接口为 `/api/status`。看板默认只监听本机；不要在没有 Token 和 HTTPS 的情况下直接把端口暴露到公网。

## 配置和数据存在哪？

默认在 `~/.local/share/vps-quota-watch/`：`config.json` 是配置，`usage.db` 是 SQLite 历史。可用 `--data-dir`、`--config`、`--db` 改路径。

## 演示页上的数据是真的吗？

不是。[演示看板](https://mengjiuya1.github.io/vps-quota-watch/) 全部是明确标注的示例数据，只展示看板样式和真实具备的功能字段。
