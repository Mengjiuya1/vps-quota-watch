# vps-quota-watch

轻量 VPS 流量与状态监控：月流量配额、剩余流量、日均用量、预计用完日期、到期倒计时，以及内存、磁盘、负载和运行时间。

为低价年付 VPS 设计。很多商家只给 500GB～1TB 月流量，面板还经常显示不准或直接挂掉；等收到超额停机通知时已经晚了。

👉 [在线演示看板](https://mengjiuya1.github.io/vps-quota-watch/)（示例数据，仅展示样式） · [常见问题 FAQ](docs/FAQ.md)

## 设计原则：稳定优先

- **不抓商家面板**：不登录 WHMCS / vePortal，不存商家账号密码，商家改版不会让它失效
- **本地采集**：直接读 Linux `/proc/net/dev` 网卡计数，SQLite 保存历史
- **零第三方依赖**：只用 Python 标准库，适合 1GB 内存的小机器
- **可校准**：第一次运行时把商家面板的已用流量填为校准值，之后本地增量累计
- **计费口径可选**：双向合计、只算出站、只算入站、取双向较大值

## 快速开始

一条命令安装（需要 Linux + Python >= 3.10，不需要 sudo；脚本建独立 venv 并链接到 `~/.local/bin`，可重复执行）：

```bash
curl -fsSL https://raw.githubusercontent.com/Mengjiuya1/vps-quota-watch/main/install.sh | sh
```

装完确认：依次执行下面的 `init`、`collect`、`status`，能看到流量与系统状态即安装成功。

常见安装失败：没装 Python 或版本太低、缺 `python3-venv`、下载超时、`~/.local/bin` 不在 PATH——处理办法见 [FAQ](docs/FAQ.md#一条命令安装失败怎么办)。也可以手动装：`pip install git+https://github.com/Mengjiuya1/vps-quota-watch.git`（注意：本包未发布到 PyPI，不要用 `pip install vps-quota-watch`）。

```bash
# 1TB 月流量、每月 13 日重置、2027-12-12 到期、面板当前已用 5.09GB
vps-quota-watch init \
  --name my-vps \
  --quota-gb 1000 \
  --reset-day 13 \
  --billing-mode total \
  --calibration-offset-gb 5.09 \
  --expiry-date 2027-12-12

vps-quota-watch collect
vps-quota-watch status
```

输出示例：

```text
my-vps (eth0, total)
流量 5.09/1000 GB (0.5%)，剩余 994.91 GB
周期 2026-12-13 至 2027-01-13，日均 1.70 GB
按当前日均预计用完日期：2028-07-25
到期 2027-12-12（还有 361 天）
负载 0.12，内存 43.0%，磁盘 38.5%，运行 12.3 天
```

## 定时采集

用 systemd timer 每 5 分钟采集一次，示例见 `deploy/`：

```bash
sudo cp deploy/vps-quota-watch.service deploy/vps-quota-watch.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now vps-quota-watch.timer
```

也可以用 cron：

```cron
*/5 * * * * /usr/local/bin/vps-quota-watch collect >/dev/null 2>&1
```

## 状态看板

```bash
VQW_DASHBOARD_TOKEN=change-me vps-quota-watch serve --host 127.0.0.1 --port 8787
```

浏览器打开 `http://127.0.0.1:8787/?token=change-me`，或通过反向代理对外提供。JSON 接口为 `/api/status`。

> 看板默认只监听本机。不要在没有 Token 和 HTTPS 的情况下直接把端口暴露到公网。

## 告警

流量达到 70% / 85% / 95% 时告警，同一周期同一阈值只发一次。

通用 Webhook（POST JSON，包含 `text` 和完整 `report`）：

```bash
export VQW_WEBHOOK_URL="https://example.com/hook"
vps-quota-watch test-alert
```

Telegram：

```bash
export VQW_TELEGRAM_BOT_TOKEN="123456:..."
# 初始化时加 --telegram-chat-id <chat_id>，或直接改配置文件
vps-quota-watch test-alert
```

密钥请放在环境变量里，不要提交到 Git。

## 配置说明

配置文件默认在 `~/.local/share/vps-quota-watch/config.json`，数据库在同目录 `usage.db`。

| 字段 | 说明 |
|---|---|
| `interface` | 网卡名，`auto` 为自动选择流量最大的非回环网卡 |
| `quota_gb` | 月流量配额（GB） |
| `reset_day` | 每月流量重置日 |
| `billing_mode` | `total` / `outbound` / `inbound` / `max` |
| `calibration_offset_gb` | 与商家面板对齐的已用流量校准值 |
| `expiry_date` | 服务到期日期 |
| `alert_thresholds` | 告警阈值百分比列表 |

注意：本地网卡计数与商家计费可能有口径差异（例如商家在宿主机侧统计、包含或不包含内网流量）。校准值只能对齐起点，长期仍建议偶尔和面板核对一次。

## 路线图

- [ ] 多台 VPS 汇总看板
- [ ] 邮件告警
- [ ] 每日 / 每周用量报表导出
- [ ] Docker 镜像
- [ ] vnstat 数据导入

## 参与贡献与反馈

见 [CONTRIBUTING.md](CONTRIBUTING.md)。特别欢迎不同商家、不同计费口径的真实使用反馈。提问或报缺陷走 [Issues](https://github.com/Mengjiuya1/vps-quota-watch/issues/new/choose)（有使用提问与 Bug 报告模板），提问前可先看 [FAQ](docs/FAQ.md)。

## License

MIT
