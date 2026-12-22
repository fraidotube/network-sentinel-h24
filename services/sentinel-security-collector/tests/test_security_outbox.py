from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import security_sensor as sensor  # noqa: E402


class SecurityOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "outbox.sqlite3"
        self.start = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        self.device_patch = patch.object(sensor, "device_index", return_value={})
        self.device_patch.start()
        self.outbox_patch = patch.object(sensor, "OUTBOX_PATH", self.path)
        self.outbox_patch.start()
        sensor.records.clear()
        sensor.record_ids.clear()

    def tearDown(self):
        self.outbox_patch.stop()
        self.device_patch.stop()
        sensor.records.clear()
        sensor.record_ids.clear()
        self.temp.cleanup()

    def alert(self, seconds=0, severity=1, flow_id=88):
        timestamp = (self.start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")
        event = {
            "event_type": "alert", "timestamp": timestamp,
            "src_ip": "192.0.2.10", "src_port": 41000,
            "dest_ip": "198.51.100.8", "dest_port": 443, "proto": "TCP", "flow_id": flow_id,
            "alert": {"signature_id": 90001, "signature": "test observation", "category": "test",
                      "severity": severity, "action": "allowed"},
        }
        return event, sensor.normalize_event(event)

    def read_rows(self):
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(
                "SELECT event_uuid, repeat_count, revision, details_json, delivered_at FROM security_alerts"
            ).fetchall()

    def test_restart_rotation_and_replay_keep_stable_identity(self):
        event, _row = self.alert()
        file_a = Path(self.temp.name) / "eve.json"
        file_b = Path(self.temp.name) / "eve.json.rotated"
        file_a.write_text(json.dumps(event), encoding="utf-8")
        file_b.write_text(file_a.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertTrue(sensor.append_event(json.loads(file_a.read_text(encoding="utf-8"))))
        first_id = self.read_rows()[0][0]
        # A restarted collector reading the same EVE line from a rotated file is a replay.
        self.assertTrue(sensor.append_event(json.loads(file_b.read_text(encoding="utf-8"))))
        rows = self.read_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], first_id)
        self.assertEqual(rows[0][1], 1)

    def test_tail_checkpoint_skips_initial_history_and_reads_new_rotation(self):
        legacy = Path(self.temp.name) / "eve.json"
        rotated = Path(self.temp.name) / "eve-2026-12-22-01.json"
        historical, _ = self.alert(seconds=0, flow_id=10)
        legacy.write_text(json.dumps(historical) + "\n", encoding="utf-8")
        pattern = str(Path(self.temp.name) / "eve*.json")
        self.assertTrue(sensor.process_eve_files(pattern, self.path))
        self.assertEqual(self.read_rows(), [])  # first start checkpoints at EOF
        current, _ = self.alert(seconds=10, flow_id=11)
        with legacy.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(current) + "\n")
        self.assertTrue(sensor.process_eve_files(pattern, self.path))
        rotated.write_text(json.dumps(self.alert(seconds=20, flow_id=12)[0]) + "\n", encoding="utf-8")
        self.assertTrue(sensor.process_eve_files(pattern, self.path))
        rows = self.read_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 2)
        self.assertTrue(sensor.process_eve_files(pattern, self.path))  # restart/replay at saved offsets
        self.assertEqual(len(self.read_rows()), 1)

    def test_snapshot_reports_dedicated_rotated_eve_without_legacy_file(self):
        rotated = Path(self.temp.name) / "eve-2026-12-22-01.json"
        rotated.write_text("{}\n", encoding="utf-8")
        with patch.object(sensor, "EVE_GLOB", str(Path(self.temp.name) / "eve*.json")), \
             patch.object(sensor, "EVE_PATH", Path(self.temp.name) / "eve.json"), \
             patch.object(sensor, "OUTBOX_PATH", self.path):
            snapshot = sensor.build_snapshot()
        self.assertTrue(snapshot["sensor"]["eve_present"])
        self.assertEqual(snapshot["sensor"]["eve_path"], str(rotated))

    def test_initial_scan_of_rotated_eve_populates_snapshot_without_importing_alerts(self):
        rotated = Path(self.temp.name) / "eve-2026-12-22-01.json"
        event, _row = self.alert(seconds=12 * 3600, flow_id=41)
        rotated.write_text(json.dumps(event) + "\n", encoding="utf-8")
        with patch.object(sensor, "EVE_GLOB", str(Path(self.temp.name) / "eve*.json")):
            with patch.object(sensor, "EVE_PATH", Path(self.temp.name) / "eve.json"):
                with patch.object(sensor, "OUTBOX_PATH", self.path):
                    self.assertEqual(sensor.initial_scan(), 1)
        self.assertEqual(len(sensor.records), 1)
        self.assertEqual(sensor.records[0]["signature"], "test observation")
        self.assertFalse(self.path.exists())

    def test_non_alert_checkpoints_are_batched_and_flushed_at_eof(self):
        source = Path(self.temp.name) / "eve-2026-12-22-01.json"
        rows = []
        for index in range(300):
            event = {
                "event_type": "dns", "timestamp": (self.start + timedelta(seconds=index)).isoformat(),
                "src_ip": "192.0.2.10", "dest_ip": "192.0.2.1", "proto": "UDP",
                "dns": {"rrname": f"host-{index}.example", "rrtype": "A"},
            }
            rows.append(json.dumps(event))
        source.write_text("\n".join(rows) + "\n", encoding="utf-8")
        original_save = sensor._save_eve_cursor
        with patch.object(sensor, "_save_eve_cursor", wraps=original_save) as save_cursor:
            self.assertTrue(sensor.process_eve_files(str(Path(self.temp.name) / "eve*.json"), self.path))
        self.assertEqual(save_cursor.call_count, 3)  # 128 + 128 + EOF flush
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute(
                "SELECT byte_offset FROM security_source_cursors WHERE file_name=?", (source.name,)
            ).fetchone()[0], source.stat().st_size)

    def test_failed_alert_persistence_does_not_checkpoint_the_alert_line(self):
        source = Path(self.temp.name) / "eve-2026-12-22-01.json"
        event, _ = self.alert(seconds=5)
        telemetry = {
            "event_type": "dns", "timestamp": self.start.isoformat(), "src_ip": "192.0.2.10",
            "dest_ip": "192.0.2.1", "proto": "UDP", "dns": {"rrname": "probe.example"},
        }
        source.write_text(json.dumps(telemetry) + "\n" + json.dumps(event) + "\n", encoding="utf-8")
        with patch.object(sensor, "persist_security_alert", return_value=False):
            self.assertFalse(sensor.process_eve_files(str(Path(self.temp.name) / "eve*.json"), self.path))
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute(
                "SELECT byte_offset FROM security_source_cursors WHERE file_name=?", (source.name,)
            ).fetchone()[0], 0)

    def test_retention_prunes_only_old_fully_checkpointed_rotations(self):
        legacy = Path(self.temp.name) / "eve.json"
        old_file = Path(self.temp.name) / "eve-2026-11-20-10.json"
        newest = Path(self.temp.name) / "eve-2026-12-22-01.json"
        old_event, _ = self.alert(seconds=1, flow_id=30)
        legacy.write_text(json.dumps(old_event) + "\n", encoding="utf-8")
        old_file.write_text(json.dumps(self.alert(seconds=2, flow_id=31)[0]) + "\n", encoding="utf-8")
        pattern = str(Path(self.temp.name) / "eve*.json")
        self.assertTrue(sensor.process_eve_files(pattern, self.path))
        newest.write_text(json.dumps(self.alert(seconds=3, flow_id=32)[0]) + "\n", encoding="utf-8")
        self.assertTrue(sensor.process_eve_files(pattern, self.path))
        os.utime(old_file, (1, 1))
        self.assertEqual(sensor.prune_rotated_eve_files(pattern, self.path, retention_days=30,
                                                         now_epoch=31 * 86400), 1)
        self.assertTrue(legacy.exists())
        self.assertFalse(old_file.exists())
        self.assertTrue(newest.exists())

    def test_repeated_alerts_are_aggregated_and_keep_suricata_severity(self):
        for seconds, severity in ((1, 1), (2, 2)):
            event, row = self.alert(seconds=seconds, severity=severity)
            self.assertTrue(sensor.persist_security_alert(event, row, self.path))
        rows = self.read_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], 2)
        self.assertEqual(json.loads(rows[0][3])["suricata_severities"], [1, 2])

    def test_engine_diagnostics_stay_out_of_event_store_outbox(self):
        event, _row = self.alert()
        event["alert"]["signature"] = "SURICATA TCP invalid checksum"
        row = sensor.normalize_event(event)
        self.assertTrue(sensor.persist_security_alert(event, row, self.path))
        self.assertFalse(self.path.exists())

    def test_pending_overflow_is_visible_and_blocks_without_dropping_line(self):
        event, row = self.alert(seconds=1)
        self.assertTrue(sensor.persist_security_alert(event, row, self.path, max_pending=1))
        event2, row2 = self.alert(seconds=301, flow_id=89)
        self.assertFalse(sensor.persist_security_alert(event2, row2, self.path, max_pending=1))
        with closing(sqlite3.connect(self.path)) as connection:
            overflow = connection.execute(
                "SELECT value FROM security_outbox_meta WHERE key='overflow_total'"
            ).fetchone()[0]
            held = connection.execute("SELECT COUNT(*) FROM security_overflow").fetchone()[0]
        self.assertEqual(overflow, 1)
        self.assertEqual(held, 1)
        self.assertEqual(len(self.read_rows()), 1)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("UPDATE security_alerts SET delivered_at=?", (time.time(),))
            connection.commit()
        self.assertTrue(sensor.persist_security_alert(event2, row2, self.path, max_pending=1))
        self.assertEqual(len(self.read_rows()), 2)
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM security_overflow").fetchone()[0], 0)

    def test_persistence_error_blocks_collector_progress(self):
        event, row = self.alert()
        blocked_path = Path(self.temp.name) / "not-a-database-dir"
        blocked_path.mkdir()
        self.assertFalse(sensor.persist_security_alert(event, row, blocked_path))

    def test_outbox_retention_expires_delivered_rows_but_keeps_pending(self):
        event, row = self.alert()
        self.assertTrue(sensor.persist_security_alert(event, row, self.path))
        event2, row2 = self.alert(seconds=301, flow_id=91)
        self.assertTrue(sensor.persist_security_alert(event2, row2, self.path))
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("UPDATE security_alerts SET delivered_at=1 WHERE event_uuid IN "
                               "(SELECT event_uuid FROM security_alerts ORDER BY first_seen LIMIT 1)")
            connection.commit()
        deleted_alerts, _deleted_seen = sensor.prune_security_outbox(self.path, now_epoch=time.time() + 90000,
                                                                     retention_seconds=86400)
        self.assertEqual(deleted_alerts, 1)
        rows = self.read_rows()
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0][4])


if __name__ == "__main__":
    unittest.main()
