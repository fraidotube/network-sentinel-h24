from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
MONITOR_DIR = ROOT / "services" / "sentinel-event-monitor"
COLLECTOR_DIR = ROOT / "services" / "sentinel-security-collector"
API_EVENT_STORE = ROOT / "services" / "sentinel-api" / "event_store.py"
TEMP_DATA = tempfile.TemporaryDirectory()
os.environ["DATA_DIR"] = TEMP_DATA.name
sys.path.insert(0, str(MONITOR_DIR))
sys.path.insert(0, str(COLLECTOR_DIR))
import event_monitor  # noqa: E402
import security_sensor  # noqa: E402
from event_store import EventStore  # noqa: E402

spec = importlib.util.spec_from_file_location("sentinel_api_event_store_test", API_EVENT_STORE)
api_event_store_module = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(api_event_store_module)


class FailingStore:
    def record(self, **_kwargs):
        raise OSError("fixture persistence failure")


class SecurityOutboxDeliveryTests(unittest.TestCase):
    def setUp(self):
        event_monitor.SECURITY_CRITICAL_POLICY_ENABLED = False
        event_monitor.SECURITY_CRITICAL_SIGNATURE_IDS = set()
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.outbox = self.data / "security_alert_outbox.sqlite3"
        self.database = self.data / "events.sqlite3"
        event = {
            "event_type": "alert", "timestamp": "2026-12-21T12:00:00Z",
            "src_ip": "192.0.2.10", "dest_ip": "198.51.100.8", "flow_id": 55,
            "alert": {"signature_id": 7, "signature": "test", "category": "test", "severity": 1,
                      "action": "allowed"},
        }
        row = security_sensor.normalize_event(event)
        self.assertTrue(security_sensor.persist_security_alert(event, row, self.outbox))
        self.store = EventStore(self.database)

    def tearDown(self):
        self.temp.cleanup()

    def test_delivery_is_idempotent_after_event_monitor_restart(self):
        self.assertEqual(event_monitor.consume_security_outbox(self.store, self.outbox), 1)
        restarted_store = EventStore(self.database)
        self.assertEqual(event_monitor.consume_security_outbox(restarted_store, self.outbox), 0)
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute("SELECT severity, notification_policy, lifecycle_status, channels_requested_json, "
                                      "telegram_status, fcm_status, event_uuid FROM events").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:6], ("INFO", "silent", "instant", "[]", "not_requested", "not_requested"))

    def test_silent_info_is_hidden_from_unread_and_attention_api(self):
        event_monitor.consume_security_outbox(self.store, self.outbox)
        api_store = api_event_store_module.EventStore(self.database)
        summary = api_store.attention_summary(reader_id="owner")
        self.assertEqual(summary["total"], 0)
        self.assertEqual(summary["attention_level"], "none")
        self.assertEqual(summary["active_critical_total"], 0)
        self.assertEqual(summary["active_warning_total"], 0)

    def test_event_store_failure_leaves_outbox_pending_for_retry(self):
        with self.assertRaises(OSError):
            event_monitor.consume_security_outbox(FailingStore(), self.outbox)
        with closing(sqlite3.connect(self.outbox)) as connection:
            delivered = connection.execute("SELECT delivered_at FROM security_alerts").fetchone()[0]
        self.assertIsNone(delivered)
        self.assertEqual(event_monitor.consume_security_outbox(self.store, self.outbox), 1)

    def test_aggregate_update_reuses_event_uuid_and_event_store_row(self):
        event_monitor.consume_security_outbox(self.store, self.outbox)
        event = {
            "event_type": "alert", "timestamp": "2026-12-21T12:00:02Z",
            "src_ip": "192.0.2.10", "dest_ip": "198.51.100.8", "flow_id": 55,
            "alert": {"signature_id": 7, "signature": "test", "category": "test", "severity": 2,
                      "action": "allowed"},
        }
        row = security_sensor.normalize_event(event)
        self.assertTrue(security_sensor.persist_security_alert(event, row, self.outbox))
        self.assertEqual(event_monitor.consume_security_outbox(self.store, self.outbox), 1)
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute("SELECT details_json FROM events").fetchall()
        self.assertEqual(len(rows), 1)
        details = json.loads(rows[0][0])
        self.assertEqual(details["aggregation"]["repeat_count"], 2)
        self.assertEqual(details["suricata_severities"], [1, 2])

    def test_critical_allowlist_is_disabled_by_default(self):
        event_monitor.SECURITY_CRITICAL_SIGNATURE_IDS = {"7"}
        event_monitor.consume_security_outbox(self.store, self.outbox)
        with closing(sqlite3.connect(self.database)) as connection:
            severity = connection.execute("SELECT severity FROM events").fetchone()[0]
        self.assertEqual(severity, "INFO")

    def test_explicit_critical_allowlist_promotes_without_notification(self):
        event_monitor.SECURITY_CRITICAL_POLICY_ENABLED = True
        event_monitor.SECURITY_CRITICAL_SIGNATURE_IDS = {"7"}
        event_monitor.consume_security_outbox(self.store, self.outbox)
        with closing(sqlite3.connect(self.database)) as connection:
            row = connection.execute(
                "SELECT severity, channels_requested_json, telegram_status, fcm_status FROM events"
            ).fetchone()
        self.assertEqual(row, ("CRITICO", "[]", "not_requested", "not_requested"))

    def test_security_retention_expires_only_post_policy_info_rows(self):
        marker = "2026-09-01T00:00:00+00:00"
        with self.store.conn() as connection:
            connection.execute(
                "UPDATE event_monitor_meta SET value=? WHERE key='security_retention_start'", (marker,)
            )
        common = dict(event_type="security.alert", severity="INFO", source="security_collector",
                      lifecycle_status="instant", notification_policy="silent")
        before_policy = self.store.record(**common, occurred_at="2026-08-31T23:59:00+00:00")
        expired = self.store.record(**common, occurred_at="2026-09-02T00:00:00+00:00")
        recent = self.store.record(**common, occurred_at="2026-12-01T00:00:00+00:00")
        unrelated = self.store.record(event_type="system.test", severity="INFO", source="event_monitor",
                                      occurred_at="2026-08-01T00:00:00+00:00")
        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        self.assertEqual(self.store.prune_security_info(90, now=now), 1)
        with closing(sqlite3.connect(self.database)) as connection:
            present = {row[0] for row in connection.execute("SELECT id FROM events")}
        self.assertNotIn(expired, present)
        self.assertIn(before_policy, present)
        self.assertIn(recent, present)
        self.assertIn(unrelated, present)


if __name__ == "__main__":
    unittest.main()
