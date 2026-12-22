from __future__ import annotations
import json, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")

class EventStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=10000")
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        try:
            yield c
            c.commit()
        finally:
            c.close()

    @contextmanager
    def readonly_conn(self):
        c = sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            yield c
        finally:
            c.close()

    def _init(self):
        with self.conn() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS events (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              event_uuid TEXT NOT NULL UNIQUE,
              occurred_at TEXT NOT NULL,
              recorded_at TEXT NOT NULL,
              event_type TEXT NOT NULL,
              severity TEXT NOT NULL,
              source TEXT NOT NULL,
              entity_type TEXT,
              entity_id TEXT,
              entity_name TEXT,
              previous_state TEXT,
              new_state TEXT,
              lifecycle_status TEXT NOT NULL DEFAULT 'instant',
              started_at TEXT,
              ended_at TEXT,
              duration_seconds INTEGER,
              parent_event_id INTEGER,
              correlation_key TEXT,
              notification_policy TEXT NOT NULL DEFAULT 'simple',
              channels_requested_json TEXT NOT NULL DEFAULT '[]',
              telegram_status TEXT NOT NULL DEFAULT 'not_requested',
              telegram_error TEXT,
              fcm_status TEXT NOT NULL DEFAULT 'not_requested',
              fcm_error TEXT,
              details_json TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_events_occurred_at ON events(occurred_at DESC);
            CREATE INDEX IF NOT EXISTS idx_events_correlation ON events(correlation_key);
            CREATE INDEX IF NOT EXISTS idx_events_lifecycle ON events(lifecycle_status);
            CREATE TABLE IF NOT EXISTS event_monitor_meta (
              key TEXT PRIMARY KEY,
              value TEXT NOT NULL
            );
            ''')
            c.execute(
                "INSERT OR IGNORE INTO event_monitor_meta(key, value) VALUES ('security_retention_start', ?)",
                (now_iso(),),
            )

    def record(self, **kw):
        now = now_iso()
        values = {
            "event_uuid": str(kw.get("event_uuid") or uuid.uuid4()),
            "occurred_at": kw.get("occurred_at") or now,
            "recorded_at": now,
            "event_type": kw["event_type"],
            "severity": kw.get("severity", "INFO").upper(),
            "source": kw["source"],
            "entity_type": kw.get("entity_type"),
            "entity_id": kw.get("entity_id"),
            "entity_name": kw.get("entity_name"),
            "previous_state": kw.get("previous_state"),
            "new_state": kw.get("new_state"),
            "lifecycle_status": kw.get("lifecycle_status", "instant"),
            "started_at": kw.get("started_at"),
            "ended_at": kw.get("ended_at"),
            "duration_seconds": kw.get("duration_seconds"),
            "parent_event_id": kw.get("parent_event_id"),
            "correlation_key": kw.get("correlation_key"),
            "notification_policy": kw.get("notification_policy", "simple"),
            "channels_requested_json": json.dumps(kw.get("channels_requested", [])),
            "telegram_status": kw.get("telegram_status", "not_requested"),
            "telegram_error": kw.get("telegram_error"),
            "fcm_status": kw.get("fcm_status", "not_requested"),
            "fcm_error": kw.get("fcm_error"),
            "details_json": json.dumps(kw.get("details", {}), ensure_ascii=False),
        }
        cols = ",".join(values)
        qs = ",".join("?" for _ in values)
        with self.conn() as c:
            c.execute(
                f"INSERT INTO events ({cols}) VALUES ({qs}) "
                "ON CONFLICT(event_uuid) DO UPDATE SET details_json=excluded.details_json, recorded_at=excluded.recorded_at",
                tuple(values.values()),
            )
            row = c.execute("SELECT id FROM events WHERE event_uuid=?", (values["event_uuid"],)).fetchone()
            return int(row[0])

    def resolve(self, event_id, ended_at, duration_seconds):
        with self.conn() as c:
            c.execute("UPDATE events SET lifecycle_status='resolved', ended_at=?, duration_seconds=? WHERE id=?",
                      (ended_at, duration_seconds, event_id))

    def open_events(self, entity_type, entity_id, event_type):
        """Return matching open incidents, oldest first; correlation is not identity."""
        with self.readonly_conn() as c:
            rows = c.execute(
                """SELECT id, started_at, notification_policy, details_json
                   FROM events
                   WHERE entity_type=? AND entity_id=? AND event_type=?
                     AND lifecycle_status='open'
                   ORDER BY id""",
                (entity_type, entity_id, event_type),
            ).fetchall()
            return [dict(row) for row in rows]

    def resolve_open_events(self, entity_type, entity_id, event_type, observed_at, continuous_event_id=None):
        """Resolve matching incidents; only a continuously observed one gets recovery timing."""
        with self.conn() as c:
            rows = c.execute(
                """SELECT id, started_at, notification_policy, details_json
                   FROM events
                   WHERE entity_type=? AND entity_id=? AND event_type=?
                     AND lifecycle_status='open'
                   ORDER BY id""",
                (entity_type, entity_id, event_type),
            ).fetchall()
            incidents = [dict(row) for row in rows]
            for incident in incidents:
                duration = None
                is_continuous = incident["id"] == continuous_event_id
                ended_at = observed_at if is_continuous else None
                if is_continuous and incident.get("started_at"):
                    try:
                        duration = int((datetime.fromisoformat(observed_at) - datetime.fromisoformat(incident["started_at"])).total_seconds())
                    except (TypeError, ValueError):
                        pass
                if not is_continuous:
                    try:
                        details = json.loads(incident.get("details_json") or "{}")
                        if not isinstance(details, dict):
                            details = {}
                    except (TypeError, ValueError):
                        details = {}
                    details["historical_reconciliation"] = {
                        "reason": "recovery_not_continuously_observed"
                    }
                    c.execute(
                        """UPDATE events
                           SET lifecycle_status='resolved', ended_at=NULL,
                               duration_seconds=NULL, details_json=?
                           WHERE id=? AND lifecycle_status='open'""",
                        (json.dumps(details, ensure_ascii=False), incident["id"]),
                    )
                    incident["historical_reconciliation"] = True
                    incident["duration_seconds"] = None
                    continue
                c.execute(
                    "UPDATE events SET lifecycle_status='resolved', ended_at=?, duration_seconds=? WHERE id=? AND lifecycle_status='open'",
                    (ended_at, duration, incident["id"]),
                )
                incident["duration_seconds"] = duration
            return incidents

    def update_notification_result(self, event_id, channels_requested, telegram_status, telegram_error, fcm_status, fcm_error):
        with self.conn() as c:
            c.execute(
                "UPDATE events SET channels_requested_json=?, telegram_status=?, telegram_error=?, fcm_status=?, fcm_error=? WHERE id=?",
                (
                    json.dumps(channels_requested or []),
                    telegram_status or "not_requested",
                    telegram_error,
                    fcm_status or "not_requested",
                    fcm_error,
                    event_id,
                ),
            )

    def update_open_event_policy(self, event_id, severity, notification_policy, details=None):
        with self.conn() as c:
            if details is None:
                c.execute(
                    "UPDATE events SET severity=?, notification_policy=? WHERE id=? AND lifecycle_status='open'",
                    (severity, notification_policy, event_id),
                )
            else:
                c.execute(
                    "UPDATE events SET severity=?, notification_policy=?, details_json=? WHERE id=? AND lifecycle_status='open'",
                    (severity, notification_policy, json.dumps(details, ensure_ascii=False), event_id),
                )

    def update_open_event_correlation(self, event_id, notification_policy, parent_event_id=None):
        with self.conn() as c:
            c.execute(
                "UPDATE events SET notification_policy=?, parent_event_id=? WHERE id=? AND lifecycle_status='open'",
                (notification_policy, parent_event_id, event_id),
            )

    def prune_security_info(self, retention_days=90, now=None):
        """Prune only new, silent Security INFO observations; preserve all pre-policy history."""
        now = now or datetime.now().astimezone()
        cutoff = (now - timedelta(days=max(1, int(retention_days)))).isoformat(timespec="seconds")
        with self.conn() as c:
            marker = c.execute(
                "SELECT value FROM event_monitor_meta WHERE key='security_retention_start'"
            ).fetchone()
            if not marker:
                return 0
            rows = c.execute(
                """SELECT id FROM events
                   WHERE source='security_collector' AND event_type='security.alert'
                     AND severity='INFO' AND notification_policy='silent'
                     AND lifecycle_status='instant'
                     AND julianday(occurred_at) < julianday(?)
                     AND julianday(occurred_at) >= julianday(?)""",
                (cutoff, marker[0]),
            ).fetchall()
            ids = [int(row[0]) for row in rows]
            tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if ids:
                placeholders = ",".join("?" for _ in ids)
                for table in ("event_reads", "event_acknowledgements"):
                    if table in tables:
                        c.execute(f"DELETE FROM {table} WHERE event_id IN ({placeholders})", ids)
                c.execute(f"DELETE FROM events WHERE id IN ({placeholders})", ids)
            return len(ids)
