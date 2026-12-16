from __future__ import annotations

import calendar
import json
import os
import shutil
import sqlite3
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

GB = 1024**3


@dataclass
class Config:
    name: str = "my-vps"
    interface: str = "auto"
    quota_gb: float = 1000.0
    reset_day: int = 1
    billing_mode: str = "total"  # total | outbound | inbound | max
    calibration_offset_gb: float = 0.0
    expiry_date: str | None = None
    alert_thresholds: list[float] = field(default_factory=lambda: [70.0, 85.0, 95.0])
    disk_alert_percent: float = 90.0
    memory_alert_percent: float = 92.0
    webhook_url: str | None = None
    telegram_chat_id: str | None = None
    # Prefer environment variables for secrets:
    # VQW_TELEGRAM_BOT_TOKEN, VQW_WEBHOOK_URL, VQW_DASHBOARD_TOKEN

    @classmethod
    def load(cls, path: Path) -> "Config":
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def parse_net_dev(text: str) -> dict[str, tuple[int, int]]:
    """Parse Linux /proc/net/dev into {interface: (rx_bytes, tx_bytes)}."""
    result: dict[str, tuple[int, int]] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        parts = rest.split()
        if len(parts) < 16:
            continue
        try:
            result[name.strip()] = (int(parts[0]), int(parts[8]))
        except ValueError:
            continue
    return result


def choose_interface(counters: dict[str, tuple[int, int]], preferred: str = "auto") -> str:
    if preferred != "auto":
        if preferred not in counters:
            raise ValueError(f"interface not found: {preferred}; available: {', '.join(sorted(counters))}")
        return preferred
    candidates = {k: v for k, v in counters.items() if k != "lo"}
    if not candidates:
        raise ValueError("no non-loopback network interface found")
    return max(candidates, key=lambda k: candidates[k][0] + candidates[k][1])


def counter_delta(previous: int, current: int) -> int:
    """Delta between two counters, treating a decrease as a reboot/reset."""
    if current >= previous:
        return current - previous
    return current


def period_bounds(now: datetime, reset_day: int) -> tuple[datetime, datetime]:
    reset_day = min(max(reset_day, 1), 31)

    def clamped(year: int, month: int) -> datetime:
        day = min(reset_day, calendar.monthrange(year, month)[1])
        return datetime(year, month, day, tzinfo=now.tzinfo)

    start = clamped(now.year, now.month)
    if now < start:
        year, month = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)
        start = clamped(year, month)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    end = clamped(year, month)
    return start, end


def billed_bytes(rx_delta: int, tx_delta: int, mode: str) -> int:
    if mode == "outbound":
        return tx_delta
    if mode == "inbound":
        return rx_delta
    if mode == "max":
        return max(rx_delta, tx_delta)
    return rx_delta + tx_delta


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS samples (ts INTEGER NOT NULL, iface TEXT NOT NULL, rx INTEGER NOT NULL, tx INTEGER NOT NULL)"
        )
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS alerts_sent (period_start TEXT NOT NULL, threshold REAL NOT NULL, sent_at INTEGER NOT NULL, PRIMARY KEY(period_start, threshold))"
        )
        self.conn.commit()

    def add_sample(self, ts: int, iface: str, rx: int, tx: int) -> None:
        self.conn.execute("INSERT INTO samples VALUES (?, ?, ?, ?)", (ts, iface, rx, tx))
        self.conn.commit()

    def samples_between(self, start_ts: int, end_ts: int, iface: str) -> list[tuple[int, int, int]]:
        # Include the last sample before the period so the first in-period
        # delta can be computed instead of silently dropped.
        rows = self.conn.execute(
            "SELECT ts, rx, tx FROM samples WHERE iface=? AND ts<=? ORDER BY ts DESC LIMIT 1",
            (iface, start_ts),
        ).fetchall()
        rows += self.conn.execute(
            "SELECT ts, rx, tx FROM samples WHERE iface=? AND ts>? AND ts<? ORDER BY ts",
            (iface, start_ts, end_ts),
        ).fetchall()
        return [(int(a), int(b), int(c)) for a, b, c in rows]

    def alert_already_sent(self, period_start: str, threshold: float) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM alerts_sent WHERE period_start=? AND threshold=?",
            (period_start, threshold),
        ).fetchone()
        return row is not None

    def mark_alert_sent(self, period_start: str, threshold: float) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO alerts_sent VALUES (?, ?, ?)",
            (period_start, threshold, int(time.time())),
        )
        self.conn.commit()


def system_status() -> dict:
    status: dict = {}
    try:
        status["load_1m"] = round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        status["load_1m"] = None
    try:
        uptime_seconds = float(Path("/proc/uptime").read_text().split()[0])
        status["uptime_days"] = round(uptime_seconds / 86400, 2)
    except (OSError, ValueError, IndexError):
        status["uptime_days"] = None
    try:
        meminfo = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            meminfo[key] = int(rest.split()[0]) * 1024
        total = meminfo.get("MemTotal", 0)
        available = meminfo.get("MemAvailable", 0)
        status["memory_total_gb"] = round(total / GB, 2)
        status["memory_used_percent"] = round((total - available) / total * 100, 1) if total else None
    except (OSError, ValueError, IndexError):
        status["memory_total_gb"] = None
        status["memory_used_percent"] = None
    disk = shutil.disk_usage("/")
    status["disk_total_gb"] = round(disk.total / GB, 2)
    status["disk_used_percent"] = round(disk.used / disk.total * 100, 1)
    return status


def collect(config: Config, store: Store, proc_net_dev: str = "/proc/net/dev") -> dict:
    counters = parse_net_dev(Path(proc_net_dev).read_text(encoding="utf-8"))
    iface = choose_interface(counters, config.interface)
    rx, tx = counters[iface]
    store.add_sample(int(time.time()), iface, rx, tx)
    return {"interface": iface, "rx_bytes": rx, "tx_bytes": tx}


def usage_report(config: Config, store: Store, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    start, end = period_bounds(now, config.reset_day)
    counters = {}
    try:
        counters = parse_net_dev(Path("/proc/net/dev").read_text(encoding="utf-8"))
        iface = choose_interface(counters, config.interface)
    except (OSError, ValueError):
        iface = config.interface if config.interface != "auto" else "unknown"

    samples = store.samples_between(int(start.timestamp()), int(end.timestamp()), iface)
    rx_delta = tx_delta = 0
    for (_, prev_rx, prev_tx), (_, cur_rx, cur_tx) in zip(samples, samples[1:]):
        rx_delta += counter_delta(prev_rx, cur_rx)
        tx_delta += counter_delta(prev_tx, cur_tx)

    used_bytes = billed_bytes(rx_delta, tx_delta, config.billing_mode)
    used_gb = used_bytes / GB + config.calibration_offset_gb
    quota_gb = config.quota_gb
    percent = used_gb / quota_gb * 100 if quota_gb else 0.0
    elapsed_days = max((now - start).total_seconds() / 86400, 0.01)
    period_days = (end - start).total_seconds() / 86400
    daily_avg_gb = used_gb / elapsed_days
    projected_gb = daily_avg_gb * period_days
    exhaustion_date = None
    if daily_avg_gb > 0 and used_gb < quota_gb:
        exhaustion_date = (now + timedelta(days=(quota_gb - used_gb) / daily_avg_gb)).date().isoformat()
    elif used_gb >= quota_gb:
        exhaustion_date = now.date().isoformat()

    expiry_days = None
    if config.expiry_date:
        try:
            expiry_days = (date.fromisoformat(config.expiry_date) - now.date()).days
        except ValueError:
            expiry_days = None

    return {
        "name": config.name,
        "interface": iface,
        "billing_mode": config.billing_mode,
        "period_start": start.date().isoformat(),
        "period_end": end.date().isoformat(),
        "used_gb": round(used_gb, 3),
        "quota_gb": quota_gb,
        "remaining_gb": round(max(quota_gb - used_gb, 0.0), 3),
        "used_percent": round(percent, 2),
        "daily_avg_gb": round(daily_avg_gb, 3),
        "projected_gb": round(projected_gb, 2),
        "projected_exhaustion_date": exhaustion_date,
        "expiry_date": config.expiry_date,
        "expiry_days": expiry_days,
        "samples_in_period": max(len(samples) - 1, 0),
        "system": system_status(),
        "generated_at": now.isoformat(),
    }
