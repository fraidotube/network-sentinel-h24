from __future__ import annotations
import json, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime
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
            ''')

    def record(self, **kw):
        now = now_iso()
        values = {
            "event_uuid": str(uuid.uuid4()),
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
            cur = c.execute(f"INSERT INTO events ({cols}) VALUES ({qs})", tuple(values.values()))
            return int(cur.lastrowid)

    def resolve(self, event_id, ended_at, duration_seconds):
        with self.conn() as c:
            c.execute("UPDATE events SET lifecycle_status='resolved', ended_at=?, duration_seconds=? WHERE id=?",
                      (ended_at, duration_seconds, event_id))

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
