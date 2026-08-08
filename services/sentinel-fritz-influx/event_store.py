from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


SCHEMA_VERSION = 1


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(
        value if value is not None else {},
        ensure_ascii=False,
        separators=(",", ":"),
    )


class EventStore:
    """Registro eventi persistente di Network Sentinel H24."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(
            self.database_path,
            timeout=10,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = NORMAL")
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS event_store_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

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
                    details_json TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY(parent_event_id) REFERENCES events(id)
                );

                CREATE INDEX IF NOT EXISTS idx_events_occurred_at
                    ON events(occurred_at DESC);
                CREATE INDEX IF NOT EXISTS idx_events_type
                    ON events(event_type);
                CREATE INDEX IF NOT EXISTS idx_events_severity
                    ON events(severity);
                CREATE INDEX IF NOT EXISTS idx_events_source
                    ON events(source);
                CREATE INDEX IF NOT EXISTS idx_events_entity
                    ON events(entity_type, entity_id);
                CREATE INDEX IF NOT EXISTS idx_events_correlation
                    ON events(correlation_key);
                CREATE INDEX IF NOT EXISTS idx_events_lifecycle
                    ON events(lifecycle_status);
                """
            )
            connection.execute(
                """
                INSERT INTO event_store_meta(key, value)
                VALUES('schema_version', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (str(SCHEMA_VERSION),),
            )

    def record(
        self,
        *,
        event_type: str,
        severity: str,
        source: str,
        occurred_at: str | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        entity_name: str | None = None,
        previous_state: str | None = None,
        new_state: str | None = None,
        lifecycle_status: str = "instant",
        started_at: str | None = None,
        ended_at: str | None = None,
        duration_seconds: int | None = None,
        parent_event_id: int | None = None,
        correlation_key: str | None = None,
        notification_policy: str = "simple",
        channels_requested: list[str] | None = None,
        telegram_status: str = "not_requested",
        telegram_error: str | None = None,
        fcm_status: str = "not_requested",
        fcm_error: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> int:
        event_uuid = str(uuid.uuid4())
        recorded_at = _now()
        occurred_at = occurred_at or recorded_at

        with self.connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO events(
                    event_uuid,
                    occurred_at,
                    recorded_at,
                    event_type,
                    severity,
                    source,
                    entity_type,
                    entity_id,
                    entity_name,
                    previous_state,
                    new_state,
                    lifecycle_status,
                    started_at,
                    ended_at,
                    duration_seconds,
                    parent_event_id,
                    correlation_key,
                    notification_policy,
                    channels_requested_json,
                    telegram_status,
                    telegram_error,
                    fcm_status,
                    fcm_error,
                    details_json
                )
                VALUES(
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    event_uuid,
                    occurred_at,
                    recorded_at,
                    event_type,
                    severity.upper(),
                    source,
                    entity_type,
                    entity_id,
                    entity_name,
                    previous_state,
                    new_state,
                    lifecycle_status,
                    started_at,
                    ended_at,
                    duration_seconds,
                    parent_event_id,
                    correlation_key,
                    notification_policy,
                    _json(channels_requested or []),
                    telegram_status,
                    telegram_error,
                    fcm_status,
                    fcm_error,
                    _json(details or {}),
                ),
            )
            return int(cursor.lastrowid)

    def get(self, event_id: int) -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list(
        self,
        *,
        limit: int = 100,
        severity: str | None = None,
        event_type: str | None = None,
        source: str | None = None,
        entity_id: str | None = None,
        lifecycle_status: str | None = None,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[Any] = []

        for column, value in (
            ("severity", severity.upper() if severity else None),
            ("event_type", event_type),
            ("source", source),
            ("entity_id", entity_id),
            ("lifecycle_status", lifecycle_status),
        ):
            if value:
                clauses.append(f"{column} = ?")
                parameters.append(value)

        if since:
            clauses.append("occurred_at >= ?")
            parameters.append(since)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        parameters.append(max(1, min(limit, 1000)))

        with self.connection() as connection:
            rows = connection.execute(
                f"""
                SELECT *
                FROM events
                {where}
                ORDER BY occurred_at DESC, id DESC
                LIMIT ?
                """,
                parameters,
            ).fetchall()

        return [self._row_to_dict(row) for row in rows]

    def summary(self, *, since: str | None = None) -> dict[str, Any]:
        where = ""
        parameters: list[Any] = []
        if since:
            where = "WHERE occurred_at >= ?"
            parameters.append(since)

        with self.connection() as connection:
            total = connection.execute(
                f"SELECT COUNT(*) AS count FROM events {where}",
                parameters,
            ).fetchone()["count"]

            severities = connection.execute(
                f"""
                SELECT severity, COUNT(*) AS count
                FROM events
                {where}
                GROUP BY severity
                """,
                parameters,
            ).fetchall()

            types = connection.execute(
                f"""
                SELECT event_type, COUNT(*) AS count
                FROM events
                {where}
                GROUP BY event_type
                ORDER BY count DESC
                LIMIT 20
                """,
                parameters,
            ).fetchall()

        return {
            "total": int(total),
            "by_severity": {
                row["severity"]: int(row["count"])
                for row in severities
            },
            "top_event_types": [
                {
                    "event_type": row["event_type"],
                    "count": int(row["count"]),
                }
                for row in types
            ],
        }

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["channels_requested"] = json.loads(
            result.pop("channels_requested_json") or "[]"
        )
        result["details"] = json.loads(
            result.pop("details_json") or "{}"
        )
        return result
