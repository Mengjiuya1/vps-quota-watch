# 参与贡献

感谢你愿意一起维护 `vps-quota-watch`。

## 本地运行

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m vps_quota_watch.cli --help
```

项目只依赖 Python 标准库。新增依赖前请先开 Issue 讨论：目标机器往往只有 1GB 内存，稳定性优先。

## 提交代码

- 一个 PR 只解决一个问题，并为新行为补测试
- 涉及流量计算时，说明计费口径和重置日处理
- 不要提交真实服务器 IP、商家账号、Bot Token 或 Webhook 地址

## Issue

报告问题时请提供：Linux 发行版、Python 版本、网卡名、商家计费口径（双向/出站/较大值）、期望与实际结果。贴日志前请删掉 IP 和密钥。
