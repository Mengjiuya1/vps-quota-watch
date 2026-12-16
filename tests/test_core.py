import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from vps_quota_watch.core import (
    GB,
    Config,
    Store,
    billed_bytes,
    choose_interface,
    counter_delta,
    parse_net_dev,
    period_bounds,
    usage_report,
)

SAMPLE = """Inter-|   Receive                                                |  Transmit
 face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed
    lo: 1000 10 0 0 0 0 0 0 1000 10 0 0 0 0 0 0
  eth0: 2000 20 0 0 0 0 0 0 3000 30 0 0 0 0 0 0
"""


class CoreTests(unittest.TestCase):
    def test_parse_and_choose_interface(self):
        counters = parse_net_dev(SAMPLE)
        self.assertEqual(counters["eth0"], (2000, 3000))
        self.assertEqual(choose_interface(counters), "eth0")

    def test_counter_reset(self):
        self.assertEqual(counter_delta(100, 150), 50)
        self.assertEqual(counter_delta(100, 20), 20)

    def test_billing_modes(self):
        self.assertEqual(billed_bytes(10, 30, "total"), 40)
        self.assertEqual(billed_bytes(10, 30, "outbound"), 30)
        self.assertEqual(billed_bytes(10, 30, "max"), 30)

    def test_period_bounds_reset_day(self):
        now = datetime(2026, 12, 16, tzinfo=timezone.utc)
        start, end = period_bounds(now, 13)
        self.assertEqual(start.date().isoformat(), "2026-12-13")
        self.assertEqual(end.date().isoformat(), "2027-01-13")
        start, _ = period_bounds(datetime(2026, 12, 10, tzinfo=timezone.utc), 13)
        self.assertEqual(start.date().isoformat(), "2026-11-13")

    def test_usage_aggregation_and_calibration(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "usage.db")
            config = Config(
                interface="eth0",
                quota_gb=100,
                reset_day=1,
                calibration_offset_gb=5,
            )
            start = datetime(2026, 12, 1, tzinfo=timezone.utc)
            store.add_sample(int(start.timestamp()), "eth0", 0, 0)
            mid = datetime(2026, 12, 11, tzinfo=timezone.utc)
            store.add_sample(int(mid.timestamp()), "eth0", 10 * GB, 20 * GB)
            report = usage_report(config, store, now=mid)
            self.assertEqual(report["used_gb"], 35.0)
            self.assertEqual(report["remaining_gb"], 65.0)
            self.assertEqual(report["used_percent"], 35.0)


if __name__ == "__main__":
    unittest.main()
