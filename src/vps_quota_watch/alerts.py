from __future__ import annotations

import json
import os
import urllib.request

from .core import Config, Store


def _post_json(url: str, payload: dict, timeout: int = 10) -> None:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        response.read()


def send_alert(config: Config, message: str, report: dict) -> list[str]:
    """Send to configured channels. Returns channel names that succeeded."""
    sent: list[str] = []
    webhook_url = os.environ.get("VQW_WEBHOOK_URL") or config.webhook_url
    if webhook_url:
        _post_json(webhook_url, {"text": message, "report": report})
        sent.append("webhook")

    token = os.environ.get("VQW_TELEGRAM_BOT_TOKEN")
    if token and config.telegram_chat_id:
        _post_json(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": config.telegram_chat_id, "text": message},
        )
        sent.append("telegram")
    return sent


def check_thresholds(config: Config, store: Store, report: dict) -> list[str]:
    messages: list[str] = []
    for threshold in sorted(config.alert_thresholds):
        if report["used_percent"] < threshold:
            continue
        if store.alert_already_sent(report["period_start"], threshold):
            continue
        message = (
            f"[{config.name}] 流量已用 {report['used_percent']:.1f}% "
            f"({report['used_gb']:.2f}/{report['quota_gb']:.0f} GB)，"
            f"剩余 {report['remaining_gb']:.2f} GB，周期至 {report['period_end']}。"
        )
        if report.get("projected_exhaustion_date"):
            message += f" 按当前日均预计 {report['projected_exhaustion_date']} 用完。"
        sent = send_alert(config, message, report)
        # Mark as handled even with no channel configured, so a later channel
        # setup does not replay stale threshold alerts. The CLI prints it.
        store.mark_alert_sent(report["period_start"], threshold)
        messages.append(message + (f" 已发送: {', '.join(sent)}" if sent else " 未配置通知渠道"))
    return messages
