import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from src.heartbeat_monitor import is_stale, parse_timestamp, process_device


class HeartbeatMonitorTests(unittest.TestCase):
    def test_parse_timestamp_normalizes_naive_and_iso_values(self):
        naive = datetime(2026, 12, 4, 10, 0)
        iso = "2026-12-04T10:00:00Z"

        self.assertEqual(
            parse_timestamp(naive),
            datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(parse_timestamp(iso), datetime(2026, 12, 4, 10, tzinfo=timezone.utc))
        self.assertIsNone(parse_timestamp("invalid"))

    def test_timeout_boundary_is_strictly_greater_than_threshold(self):
        now = datetime(2026, 12, 4, 10, 2, tzinfo=timezone.utc)

        self.assertFalse(is_stale(now - timedelta(seconds=120), now, 120))
        self.assertTrue(is_stale(now - timedelta(seconds=121), now, 120))

    def test_creates_one_active_alert_after_device_times_out(self):
        raw = Mock()
        alerts = Mock()
        raw.find_one.return_value = None
        alerts.find_one.return_value = None
        started = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
        device = {
            "device_id": "SW-B01-01",
            "device_type": "switch",
            "building_id": "B-01",
        }

        process_device(
            raw,
            alerts,
            device,
            now=started + timedelta(seconds=121),
            started_at=started,
            timeout_seconds=120,
        )

        alerts.update_one.assert_called_once()
        self.assertEqual(
            alerts.update_one.call_args.args[1]["$set"]["alert_code"],
            "missing_heartbeat",
        )

    def test_resolves_alert_when_device_recovers(self):
        raw = Mock()
        alerts = Mock()
        now = datetime(2026, 12, 4, 10, 2, tzinfo=timezone.utc)
        raw.find_one.return_value = {
            "received_at": now - timedelta(seconds=10),
        }
        alerts.find_one.return_value = {"status": "active"}
        device = {
            "device_id": "SW-B01-01",
            "device_type": "switch",
            "building_id": "B-01",
        }

        process_device(
            raw,
            alerts,
            device,
            now=now,
            started_at=now - timedelta(minutes=5),
            timeout_seconds=120,
        )

        self.assertEqual(
            alerts.update_one.call_args.args[1]["$set"]["status"],
            "resolved",
        )


if __name__ == "__main__":
    unittest.main()
