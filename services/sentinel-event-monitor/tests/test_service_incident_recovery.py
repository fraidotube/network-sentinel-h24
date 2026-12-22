import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

TEST_DATA_DIR = tempfile.TemporaryDirectory()
os.environ["DATA_DIR"] = TEST_DATA_DIR.name

import event_monitor
from event_store import EventStore


class ServiceIncidentRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = EventStore(Path(self.temp.name) / "events.sqlite")
        self.db_patch = patch.object(event_monitor, "DB", self.store)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.temp.cleanup()

    def down(self, entity_id="kuma:8", correlation_key="shared"):
        return self.store.record(
            event_type="service.kuma.web.down", source="event_monitor",
            entity_type="service", entity_id=entity_id,
            lifecycle_status="open", started_at="2026-12-20T10:00:00+00:00",
            correlation_key=correlation_key,
        )

    def restored(self, ended_at="2026-12-20T10:05:00+00:00", continuous_event_id=None):
        return event_monitor.restore_open_service_incidents(
            "kuma:8", "service.kuma.web", "Kuma web", "shared", {},
            ended_at, continuous_event_id,
        )

    def row(self, event_id):
        with self.store.conn() as connection:
            row = connection.execute(
                "SELECT * FROM events WHERE id=?", (event_id,)
            ).fetchone()
            return dict(row)

    def test_restart_reuses_persisted_open_incident(self):
        incident_id = self.down()
        reopened_store = EventStore(self.store.path)
        state = {"stable": True, "open_event_id": None, "started_at": None}
        result = event_monitor.reconcile_persisted_service_state(
            reopened_store, "kuma:8", "service.kuma.web", state,
            "2026-12-20T10:04:59+00:00", "2026-12-20T10:05:00+00:00",
        )
        self.assertEqual([incident_id], [row["id"] for row in result["incidents"]])
        self.assertFalse(state["stable"])
        self.assertEqual(0, state["count"])
        self.assertEqual(incident_id, state["open_event_id"])
        self.assertIsNone(result["continuous_event_id"])
        self.assertEqual("open", self.row(incident_id)["lifecycle_status"])
        with reopened_store.readonly_conn() as connection:
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("UPDATE events SET lifecycle_status='resolved' WHERE id=?", (incident_id,))

    def test_unavailable_topology_does_not_resolve_open_drift(self):
        incident_id = self.store.record(
            event_type="topology.unexpected_port_link", severity="ATTENZIONE",
            source="event_monitor", entity_type="network", entity_id="port:fixture:3",
            lifecycle_status="open", correlation_key="topology_drift:fixture:3",
        )
        state = {"topology_drift": {"fixture:3": {"open_event_id": incident_id}}}
        keys = event_monitor.stale_topology_drift_keys(state, {}, False)
        self.assertEqual([], keys)
        self.assertEqual("open", self.row(incident_id)["lifecycle_status"])

    def test_multiple_open_incidents_resolve_and_parent_latest(self):
        older = self.down()
        newer = self.down()
        restored_id = self.restored(continuous_event_id=newer)
        self.assertIsNotNone(restored_id)
        self.assertEqual([], self.store.open_events(
            "service", "kuma:8", "service.kuma.web.down"
        ))
        restored_row = self.row(restored_id)
        self.assertEqual(newer, restored_row["parent_event_id"])
        import json
        details = json.loads(restored_row["details_json"])
        self.assertEqual([older, newer], details["reconciled_open_incident_ids"])
        self.assertIsNone(self.row(older)["ended_at"])
        self.assertIsNone(self.row(older)["duration_seconds"])
        self.assertIn("historical_reconciliation", json.loads(self.row(older)["details_json"]))
        self.assertEqual(300, self.row(newer)["duration_seconds"])

    def test_repeated_recovery_is_idempotent(self):
        self.down()
        open_id = self.store.open_events("service", "kuma:8", "service.kuma.web.down")[0]["id"]
        first = self.restored(continuous_event_id=open_id)
        second = self.restored()
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        with self.store.conn() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM events WHERE event_type='service.kuma.web.restored'"
            ).fetchone()[0]
        self.assertEqual(1, count)

    def test_shared_correlation_key_does_not_cross_entities(self):
        target = self.down("kuma:8", "same")
        other = self.down("kuma:9", "same")
        target_open = self.store.open_events("service", "kuma:8", "service.kuma.web.down")[0]["id"]
        self.restored(continuous_event_id=target_open)
        target_row = self.row(target)
        other_row = self.row(other)
        self.assertEqual("resolved", target_row["lifecycle_status"])
        self.assertEqual("open", other_row["lifecycle_status"])

    def test_historical_reconciliation_has_no_duration_or_restore_event(self):
        incident_id = self.down()
        self.assertIsNone(self.restored(continuous_event_id=None))
        row = self.row(incident_id)
        self.assertEqual("resolved", row["lifecycle_status"])
        self.assertIsNone(row["ended_at"])
        self.assertIsNone(row["duration_seconds"])
        import json
        self.assertIn("historical_reconciliation", json.loads(row["details_json"]))
        with self.store.conn() as connection:
            count = connection.execute(
                "SELECT COUNT(*) FROM events WHERE event_type='service.kuma.web.restored'"
            ).fetchone()[0]
        self.assertEqual(0, count)

    def test_continuous_incident_gets_observed_duration(self):
        incident_id = self.down()
        state = {"stable": False, "open_event_id": incident_id,
                 "started_at": "2026-12-20T10:00:00+00:00"}
        result = event_monitor.reconcile_persisted_service_state(
            self.store, "kuma:8", "service.kuma.web", state,
            "2026-12-20T10:04:59+00:00", "2026-12-20T10:05:00+00:00",
        )
        restored_id = self.restored(continuous_event_id=result["continuous_event_id"])
        self.assertIsNotNone(restored_id)
        self.assertEqual(300, self.row(incident_id)["duration_seconds"])

    def test_stale_monitor_state_marks_reconciliation_historical(self):
        incident_id = self.down()
        state = {"stable": False, "open_event_id": incident_id,
                 "started_at": "2026-12-20T10:00:00+00:00"}
        result = event_monitor.reconcile_persisted_service_state(
            self.store, "kuma:8", "service.kuma.web", state,
            "2026-12-20T09:00:00+00:00", "2026-12-20T10:05:00+00:00",
        )
        self.assertIsNone(result["continuous_event_id"])
        self.assertEqual("open", self.row(incident_id)["lifecycle_status"])

    def test_bootstrap_orphan_with_saved_up_state_reaches_recovery_confirmation(self):
        # Reproduces the saved kuma:8 shape: SQLite has an open DOWN, while
        # service_monitor_state.json says UP and has no in-memory incident id.
        incident_id = self.down()
        state = {
            "stable": True,
            "candidate": True,
            "count": 0,
            "candidate_since": None,
            "open_event_id": None,
            "started_at": None,
            "suppressed_by_port": False,
            "last_cycle_at": "2026-12-20T23:30:49+01:00",
        }

        # Mirror the per-service branch in main() for two UP observations.
        # This is the runtime interaction the helper-only tests did not cover.
        for observed_at in (
            "2026-12-21T19:36:34+01:00",
            "2026-12-21T19:37:04+01:00",
        ):
            event_monitor.reconcile_persisted_service_state(
                self.store, "kuma:8", "service.kuma.web", state,
                state["last_cycle_at"], observed_at,
            )
            current = True
            if state["stable"] == current:
                state["candidate"], state["count"] = current, 0
                state["candidate_since"] = None
            elif state["candidate"] != current:
                state["candidate"], state["count"] = current, 1
                state["candidate_since"] = observed_at
            else:
                state["count"] += 1
            if state["count"] >= event_monitor.CONFIRM_RECOVERIES:
                state["stable"], state["count"] = current, 0
                event_monitor.restore_open_service_incidents(
                    "kuma:8", "service.kuma.web", "Kuma web", "shared", {},
                    observed_at, state.get("continuous_open_event_id"),
                )
            state["last_cycle_at"] = observed_at

        self.assertTrue(
            state["stable"],
            "two consecutive UP observations should complete recovery confirmation",
        )
        self.assertEqual([], self.store.open_events(
            "service", "kuma:8", "service.kuma.web.down"
        ))
        self.assertEqual("resolved", self.row(incident_id)["lifecycle_status"])
        self.assertIsNone(self.row(incident_id)["ended_at"])
        self.assertIsNone(self.row(incident_id)["duration_seconds"])
        with self.store.conn() as connection:
            restored_count = connection.execute(
                "SELECT COUNT(*) FROM events WHERE event_type='service.kuma.web.restored'"
            ).fetchone()[0]
        self.assertEqual(0, restored_count)


if __name__ == "__main__":
    unittest.main()
