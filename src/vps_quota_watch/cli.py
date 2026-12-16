from __future__ import annotations

import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .alerts import check_thresholds, send_alert
from .core import Config, Store, collect, usage_report

DEFAULT_DIR = Path.home() / ".local" / "share" / "vps-quota-watch"


def _paths(args) -> tuple[Path, Path]:
    base = Path(args.data_dir).expanduser() if args.data_dir else DEFAULT_DIR
    config = Path(args.config).expanduser() if args.config else base / "config.json"
    db = Path(args.db).expanduser() if args.db else base / "usage.db"
    return config, db


def _load(args) -> tuple[Config, Store]:
    config_path, db_path = _paths(args)
    if not config_path.exists():
        raise SystemExit(f"config not found: {config_path}\nRun: vps-quota-watch init")
    return Config.load(config_path), Store(db_path)


def _print_report(report: dict) -> None:
    system = report["system"]
    print(f"{report['name']} ({report['interface']}, {report['billing_mode']})")
    print(
        f"流量 {report['used_gb']:.2f}/{report['quota_gb']:.0f} GB "
        f"({report['used_percent']:.1f}%)，剩余 {report['remaining_gb']:.2f} GB"
    )
    print(f"周期 {report['period_start']} 至 {report['period_end']}，日均 {report['daily_avg_gb']:.2f} GB")
    if report["projected_exhaustion_date"]:
        print(f"按当前日均预计用完日期：{report['projected_exhaustion_date']}")
    if report["expiry_date"]:
        print(f"到期 {report['expiry_date']}（还有 {report['expiry_days']} 天）")
    print(
        f"负载 {system['load_1m']}，内存 {system['memory_used_percent']}%，"
        f"磁盘 {system['disk_used_percent']}%，运行 {system['uptime_days']} 天"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vps-quota-watch",
        description="监控 VPS 月流量配额、剩余流量、预计用完日期和系统状态。",
    )
    parser.add_argument("--data-dir", help="数据目录，默认 ~/.local/share/vps-quota-watch")
    parser.add_argument("--config", help="配置文件路径")
    parser.add_argument("--db", help="SQLite 数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="创建配置文件")
    init.add_argument("--name", default="my-vps")
    init.add_argument("--interface", default="auto")
    init.add_argument("--quota-gb", type=float, default=1000.0)
    init.add_argument("--reset-day", type=int, default=1, help="每月流量重置日，1-31")
    init.add_argument("--billing-mode", choices=["total", "outbound", "inbound", "max"], default="total")
    init.add_argument("--calibration-offset-gb", type=float, default=0.0, help="与服务商面板对齐的已用流量校准值")
    init.add_argument("--expiry-date", help="到期日期，YYYY-MM-DD")
    init.add_argument("--telegram-chat-id")
    init.add_argument("--force", action="store_true")

    collect_cmd = sub.add_parser("collect", help="采集一次网卡计数并检查告警阈值")
    collect_cmd.add_argument("--interval", type=int, default=0, help="大于 0 时循环采集，单位秒")

    status = sub.add_parser("status", help="显示流量和系统状态")
    status.add_argument("--json", action="store_true")

    serve = sub.add_parser("serve", help="启动只读状态看板")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8787)

    sub.add_parser("test-alert", help="发送一条测试通知")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    config_path, db_path = _paths(args)

    if args.command == "init":
        if config_path.exists() and not args.force:
            raise SystemExit(f"config already exists: {config_path} (use --force to overwrite)")
        config = Config(
            name=args.name,
            interface=args.interface,
            quota_gb=args.quota_gb,
            reset_day=args.reset_day,
            billing_mode=args.billing_mode,
            calibration_offset_gb=args.calibration_offset_gb,
            expiry_date=args.expiry_date,
            telegram_chat_id=args.telegram_chat_id,
        )
        config.save(config_path)
        Store(db_path)
        print(f"config: {config_path}")
        print(f"database: {db_path}")
        print("next: vps-quota-watch collect && vps-quota-watch status")
        return 0

    config, store = _load(args)

    if args.command == "collect":
        while True:
            result = collect(config, store)
            report = usage_report(config, store)
            print(f"collected {result['interface']} rx={result['rx_bytes']} tx={result['tx_bytes']}")
            for message in check_thresholds(config, store, report):
                print(message)
            if args.interval <= 0:
                return 0
            time.sleep(args.interval)

    if args.command == "status":
        report = usage_report(config, store)
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _print_report(report)
        return 0

    if args.command == "test-alert":
        report = usage_report(config, store)
        sent = send_alert(config, f"[{config.name}] vps-quota-watch 测试通知", report)
        print(f"sent: {', '.join(sent) if sent else 'no channel configured'}")
        return 0 if sent else 2

    if args.command == "serve":
        token = os.environ.get("VQW_DASHBOARD_TOKEN")

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                parsed = urlparse(self.path)
                supplied = parse_qs(parsed.query).get("token", [None])[0] or self.headers.get("X-Token")
                if token and supplied != token:
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b"unauthorized")
                    return
                report = usage_report(config, store)
                if parsed.path == "/api/status":
                    body = json.dumps(report, ensure_ascii=False).encode("utf-8")
                    content_type = "application/json; charset=utf-8"
                elif parsed.path in {"/", "/index.html"}:
                    body = _dashboard_html(report).encode("utf-8")
                    content_type = "text/html; charset=utf-8"
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):  # noqa: A002
                return

        server = ThreadingHTTPServer((args.host, args.port), Handler)
        print(f"dashboard: http://{args.host}:{args.port}/")
        if args.host not in {"127.0.0.1", "localhost"} and not token:
            print("warning: dashboard is exposed without VQW_DASHBOARD_TOKEN")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


def _dashboard_html(report: dict) -> str:
    percent = min(max(report["used_percent"], 0), 100)
    system = report["system"]
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{report['name']} · VPS 状态</title>
<style>
body{{font-family:system-ui,-apple-system,'PingFang SC',sans-serif;margin:0;background:#f6f7f9;color:#16181d}}
main{{max-width:760px;margin:0 auto;padding:32px 18px}}
.card{{background:#fff;border:1px solid #e3e6ec;border-radius:16px;padding:22px;margin:14px 0}}
.big{{font-size:42px;font-weight:750}}
.bar{{height:14px;background:#e8ebf0;border-radius:99px;overflow:hidden}}
.fill{{height:100%;width:{percent:.2f}%;background:#2563eb}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.label{{color:#6b7280;font-size:13px}} .value{{font-size:22px;font-weight:650;margin-top:4px}}
</style></head><body><main>
<h1>{report['name']}</h1>
<div class="card"><div class="label">剩余流量</div>
<div class="big">{report['remaining_gb']:.2f} GB</div>
<div class="bar"><div class="fill"></div></div>
<p>已用 {report['used_gb']:.2f} / {report['quota_gb']:.0f} GB（{report['used_percent']:.1f}%）· 周期 {report['period_start']} 至 {report['period_end']}</p></div>
<div class="grid">
<div class="card"><div class="label">日均流量</div><div class="value">{report['daily_avg_gb']:.2f} GB</div></div>
<div class="card"><div class="label">预计用完</div><div class="value">{report['projected_exhaustion_date'] or '—'}</div></div>
<div class="card"><div class="label">内存</div><div class="value">{system['memory_used_percent']}%</div></div>
<div class="card"><div class="label">磁盘</div><div class="value">{system['disk_used_percent']}%</div></div>
<div class="card"><div class="label">负载 (1m)</div><div class="value">{system['load_1m']}</div></div>
<div class="card"><div class="label">到期</div><div class="value">{report['expiry_date'] or '—'}</div></div>
</div>
<p class="label">更新时间 {report['generated_at']} · 网卡 {report['interface']} · 计费口径 {report['billing_mode']}</p>
</main></body></html>"""


if __name__ == "__main__":
    raise SystemExit(main())
