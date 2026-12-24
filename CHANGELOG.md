# Changelog

## Unreleased

- 新增示例数据演示看板（`docs/index.html`，GitHub Pages 发布，页面明确标注示例数据）
- 新增 `install.sh` 一键安装脚本，README 改为一条命令安装并给出常见失败处理；修正此前未发布到 PyPI 却写 `pip install vps-quota-watch` 的错误说明
- 新增使用提问 issue 模板与模板选择页 FAQ 入口，新增 `docs/FAQ.md` 常见问题

## 0.1.0 - 2026-12-16

- 首个版本：本地网卡计数采集、SQLite 历史、月配额与剩余流量计算
- 支持重置日、四种计费口径和面板校准值
- 日均用量、预计用完日期、到期倒计时和系统状态
- 70% / 85% / 95% 阈值告警，支持通用 Webhook 和 Telegram
- 只读状态看板与 JSON 接口，支持 Token 保护
