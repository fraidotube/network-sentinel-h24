from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


SCHEMA_VERSION = 3


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(
        value if value is not None else {},
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _normalize_severity(value: str | None) -> str:
    return (value or "INFO").strip().upper()


_HIDDEN_EVENT_TYPES = {
    "user_action.register_push_device",
    "notifier.started",
    "event_monitor.started",
    "incident.batch_notification",
}


def _event_category(event: dict[str, Any]) -> str:
    event_type = str(event.get("event_type") or "")
    entity_type = str(event.get("entity_type") or "")
    entity_id = str(event.get("entity_id") or "")

    if "backup" in event_type:
        return "backup"
    if event_type.startswith("topology."):
        return "network"
    if event_type.startswith("user_action."):
        return "user"
    if entity_type == "device":
        return "devices"
    if entity_id.startswith("unknown") or "unknown" in event_type:
        return "unknown_devices"
    if entity_type == "service" or event_type.startswith("service."):
        return "services"
    if "internet" in event_type or "wan" in event_type or "network" in event_type:
        return "network"
    return "system"


def _event_visible(event: dict[str, Any]) -> bool:
    event_type = str(event.get("event_type") or "")
    severity = _normalize_severity(event.get("severity"))
    policy = str(event.get("notification_policy") or "")

    if event_type in _HIDDEN_EVENT_TYPES:
        return False
    if policy in {"correlated_child", "state_no_impact"}:
        return False
    if policy == "silent" and severity == "INFO":
        return False
    return True


def _attention_level(event: dict[str, Any]) -> str:
    if not _event_visible(event):
        return "none"
    severity = _normalize_severity(event.get("severity"))
    if severity == "CRITICO":
        return "critical"
    if severity == "ATTENZIONE":
        return "warning"
    return "none"


def _friendly_state(value: Any) -> str:
    mapping = {
        "UP": "raggiungibile",
        "DOWN": "non raggiungibile",
        "AVAILABLE": "disponibile",
        "UNAVAILABLE": "non disponibile",
        "RUNNING": "in esecuzione",
        "RESTARTED": "riavviato",
        "RESTORED": "ripristinato",
        "COMPLETED": "completata",
        "FAILED": "non riuscita",
        "BLOCKED": "bloccato",
        "ALLOWED": "consentito",
        "ENABLED": "attivata",
        "DISABLED": "disattivata",
    }
    text = str(value or "").strip()
    return mapping.get(text.upper(), text.lower() if text else "")


def _friendly_action(event_type: str) -> tuple[str, str]:
    action = event_type.removeprefix("user_action.")
    mapping = {
        "notification_settings_changed": (
            "Impostazioni notifiche aggiornate",
            "Le preferenze di notifica sono state modificate dall’utente.",
        ),
        "wake_device": (
            "Comando di accensione inviato",
            "È stato richiesto l’avvio del dispositivo.",
        ),
        "internet_access_changed": (
            "Accesso Internet modificato",
            "L’autorizzazione alla navigazione del dispositivo è stata aggiornata.",
        ),
        "emergency_mode_enabled": (
            "Modalità emergenza attivata",
            "La modalità emergenza è stata attivata dall’utente.",
        ),
        "emergency_mode_disabled": (
            "Modalità emergenza disattivata",
            "La modalità emergenza è stata disattivata dall’utente.",
        ),
        "restore_normal_mode": (
            "Modalità normale ripristinata",
            "Network Sentinel è tornato alla modalità normale.",
        ),
        "enable_emergency_mode": (
            "Modalità emergenza attivata",
            "Network Sentinel ha attivato la modalità emergenza.",
        ),
        "register_push_device": (
            "Registrazione notifiche completata",
            "Il dispositivo è stato registrato per ricevere notifiche push.",
        ),
    }
    if action in mapping:
        return mapping[action]
    readable = action.replace("_", " ").strip().capitalize()
    return (readable or "Operazione utente", "Operazione eseguita dall’utente.")


def _event_presentation(event: dict[str, Any]) -> dict[str, Any]:
    event_type = str(event.get("event_type") or "")
    entity = str(event.get("entity_name") or "").strip()
    previous = _friendly_state(event.get("previous_state"))
    current = _friendly_state(event.get("new_state"))
    severity = _normalize_severity(event.get("severity"))

    if event_type.startswith("user_action."):
        title, message = _friendly_action(event_type)
        if entity:
            message = f"{message} Dispositivo: {entity}."
    elif event_type == "system.monitoring_interruption":
        title = "Monitoraggio interrotto"
        message = "Network Sentinel ha rilevato un’interruzione generale del monitoraggio."
    elif event_type == "system.monitoring_restored":
        title = "Monitoraggio ripristinato"
        message = "Il monitoraggio di Network Sentinel è tornato operativo."
    elif event_type == "system.nas_restarted":
        title = "NAS riavviato"
        message = f"{entity or 'Il NAS'} è stato riavviato."
    elif event_type == "incident.batch_notification":
        title = "Riepilogo anomalie" if severity == "CRITICO" else "Riepilogo ripristini"
        message = "Sono stati raggruppati più cambiamenti rilevati nello stesso ciclo di controllo."
    elif event_type == "device.discovered":
        details = event.get("details") if isinstance(event.get("details"), dict) else {}
        ip = str(details.get("ip") or "").strip()
        title = "Nuovo dispositivo rilevato"
        message = f"{entity or 'Dispositivo sconosciuto'} non è ancora registrato."
        if ip and ip not in {"none", "unknown"}:
            message += f" IP: {ip}."
    elif event_type == "topology.unexpected_port_link":
        title = f"Collegamento inatteso — {entity or 'porta di rete'}"
        message = "La porta è configurata come libera ma risulta fisicamente attiva. Verificare il collegamento e aggiornare la topologia se previsto."
    elif event_type == "topology.unexpected_port_link.restored":
        title = f"Discrepanza topologica risolta — {entity or 'porta di rete'}"
        message = "La porta configurata come libera è tornata senza collegamento attivo."
    elif event_type == "network.switch_port.down":
        title = f"{entity or 'Porta di rete'} scollegata"
        message = "La porta configurata come attiva non rileva più il collegamento."
    elif event_type == "network.switch_port.restored":
        title = f"{entity or 'Porta di rete'} ripristinata"
        message = "Il collegamento della porta è tornato operativo."
    elif event_type.endswith(".down"):
        title = f"{entity or 'Servizio'} non raggiungibile"
        message = f"{entity or 'Il servizio'} non risponde ai controlli applicativi."
    elif event_type.endswith(".restored"):
        title = f"{entity or 'Servizio'} ripristinato"
        message = f"{entity or 'Il servizio'} è tornato raggiungibile."
    else:
        title = entity or event_type.replace(".", " ").replace("_", " ").strip().capitalize()
        if previous and current:
            message = f"Stato cambiato da {previous} a {current}."
        elif current:
            message = f"Nuovo stato: {current}."
        else:
            message = "Evento registrato da Network Sentinel."

    visible = _event_visible(event)
    return {
        "title": title or "Evento Network Sentinel",
        "message": message,
        "category": _event_category(event),
        "visible": visible,
        "counts_as_unread": visible,
        "attention_level": _attention_level(event),
    }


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

                CREATE TABLE IF NOT EXISTS event_read_cursors (
                    reader_id TEXT PRIMARY KEY,
                    last_read_event_id INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS event_reads (
                    reader_id TEXT NOT NULL,
                    event_id INTEGER NOT NULL,
                    read_at TEXT NOT NULL,
                    PRIMARY KEY(reader_id, event_id),
                    FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_event_reads_reader
                    ON event_reads(reader_id, event_id);

                CREATE TABLE IF NOT EXISTS event_acknowledgements (
                    reader_id TEXT NOT NULL,
                    event_id INTEGER NOT NULL,
                    acknowledged_at TEXT NOT NULL,
                    PRIMARY KEY(reader_id, event_id),
                    FOREIGN KEY(event_id) REFERENCES events(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_event_ack_reader
                    ON event_acknowledgements(reader_id, event_id);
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

    def get(self, event_id: int, *, reader_id: str = "owner") -> dict[str, Any] | None:
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if not row:
                return None
            event = self._row_to_dict(row)
            return self._with_acknowledgement(connection, event, reader_id)


    def incident_context(self, event_id: int, *, reader_id: str = "owner") -> dict[str, Any] | None:
        """Restituisce il contesto di incidente usando solo relazioni parent_event_id già decise dal motore eventi."""
        with self.connection() as connection:
            selected_row = connection.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if not selected_row:
                return None

            selected = self._with_acknowledgement(
                connection, self._row_to_dict(selected_row), reader_id
            )

            root = selected
            visited: set[int] = set()
            while root.get("parent_event_id") is not None:
                current_id = int(root["id"])
                if current_id in visited or len(visited) >= 32:
                    break
                visited.add(current_id)
                parent_row = connection.execute(
                    "SELECT * FROM events WHERE id = ?",
                    (int(root["parent_event_id"]),),
                ).fetchone()
                if not parent_row:
                    break
                root = self._with_acknowledgement(
                    connection, self._row_to_dict(parent_row), reader_id
                )

            root_id = int(root["id"])
            rows = connection.execute(
                """
                WITH RECURSIVE incident_tree(id) AS (
                    SELECT id FROM events WHERE id = ?
                    UNION
                    SELECT e.id
                    FROM events e
                    JOIN incident_tree t ON e.parent_event_id = t.id
                )
                SELECT e.*
                FROM events e
                JOIN incident_tree t ON t.id = e.id
                ORDER BY e.occurred_at ASC, e.id ASC
                """,
                (root_id,),
            ).fetchall()

            related = [
                self._with_acknowledgement(
                    connection, self._row_to_dict(row), reader_id
                )
                for row in rows
            ]

        by_parent: dict[int, list[dict[str, Any]]] = {}
        for item in related:
            parent_id = item.get("parent_event_id")
            if parent_id is not None:
                by_parent.setdefault(int(parent_id), []).append(item)

        consequences: list[dict[str, Any]] = []
        for item in related:
            if int(item.get("id", 0)) == root_id:
                continue
            if str(item.get("notification_policy") or "") != "correlated_child":
                continue
            if str(item.get("severity") or "").upper() == "RIPRISTINO":
                continue
            if str(item.get("lifecycle_status") or "") == "instant":
                continue
            recovery = next(
                (
                    child for child in by_parent.get(int(item["id"]), [])
                    if str(child.get("severity") or "").upper() == "RIPRISTINO"
                ),
                None,
            )
            consequence = dict(item)
            consequence["recovery_event"] = recovery
            consequences.append(consequence)

        timeline: list[dict[str, Any]] = []
        root_start = root.get("started_at") or root.get("occurred_at")
        if root_start:
            timeline.append({
                "kind": "opened",
                "at": root_start,
                "label": "Incidente aperto",
                "event_id": root_id,
            })

        if root.get("acknowledged") and root.get("acknowledged_at"):
            timeline.append({
                "kind": "acknowledged",
                "at": root.get("acknowledged_at"),
                "label": "Criticità riconosciuta",
                "event_id": root_id,
            })

        for consequence in consequences:
            consequence_at = consequence.get("started_at") or consequence.get("occurred_at")
            if consequence_at:
                timeline.append({
                    "kind": "consequence",
                    "at": consequence_at,
                    "label": f"Conseguenza rilevata: {consequence.get('entity_name') or consequence.get('event_type')}",
                    "event_id": int(consequence["id"]),
                })
            recovery = consequence.get("recovery_event")
            recovery_at = (recovery.get("ended_at") or recovery.get("occurred_at")) if isinstance(recovery, dict) else None
            if recovery_at:
                timeline.append({
                    "kind": "consequence_restored",
                    "at": recovery_at,
                    "label": f"Conseguenza ripristinata: {consequence.get('entity_name') or consequence.get('event_type')}",
                    "event_id": int(recovery["id"]),
                })

        if root.get("ended_at"):
            timeline.append({
                "kind": "resolved",
                "at": root.get("ended_at"),
                "label": "Incidente risolto",
                "event_id": root_id,
            })

        def _timeline_sort_key(item: dict[str, Any]) -> tuple[float, int]:
            try:
                stamp = datetime.fromisoformat(str(item.get("at") or "")).timestamp()
            except Exception:
                stamp = 0.0
            return (stamp, int(item.get("event_id") or 0))

        timeline.sort(key=_timeline_sort_key)

        recognition_seconds = None
        if root.get("acknowledged_at") and root_start:
            try:
                recognition_seconds = max(0, int((
                    datetime.fromisoformat(str(root["acknowledged_at"]))
                    - datetime.fromisoformat(str(root_start))
                ).total_seconds()))
            except Exception:
                recognition_seconds = None

        return {
            "selected_event_id": int(selected["id"]),
            "root_event_id": root_id,
            "is_root_event": int(selected["id"]) == root_id,
            "selected_event": selected,
            "cause": root,
            "consequences": consequences,
            "related_events": related,
            "timeline": timeline,
            "recognition_seconds": recognition_seconds,
            "duration_seconds": root.get("duration_seconds"),
        }

    def acknowledge(self, *, reader_id: str, event_id: int) -> dict[str, Any] | None:
        """Riconosce una criticità senza chiuderla o alterarne la severity."""
        with self.connection() as connection:
            row = connection.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if not row:
                return None
            event = self._row_to_dict(row)
            if _normalize_severity(event.get("severity")) != "CRITICO":
                raise ValueError("only_critical_events_can_be_acknowledged")
            if str(event.get("lifecycle_status") or "") != "open":
                raise ValueError("only_open_events_can_be_acknowledged")
            now = _now()
            connection.execute(
                """
                INSERT INTO event_acknowledgements(reader_id, event_id, acknowledged_at)
                VALUES(?, ?, ?)
                ON CONFLICT(reader_id, event_id)
                DO UPDATE SET acknowledged_at = excluded.acknowledged_at
                """,
                (reader_id, event_id, now),
            )
            return self._with_acknowledgement(connection, event, reader_id)

    @staticmethod
    def _with_acknowledgement(
        connection: sqlite3.Connection,
        event: dict[str, Any],
        reader_id: str,
    ) -> dict[str, Any]:
        row = connection.execute(
            """
            SELECT acknowledged_at
            FROM event_acknowledgements
            WHERE reader_id = ? AND event_id = ?
            """,
            (reader_id, int(event["id"])),
        ).fetchone()
        enriched = dict(event)
        enriched["acknowledged"] = bool(row)
        enriched["acknowledged_at"] = row["acknowledged_at"] if row else None
        return enriched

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


    def _reader_cursor(self, connection: sqlite3.Connection, reader_id: str) -> int:
        row = connection.execute(
            "SELECT last_read_event_id FROM event_read_cursors WHERE reader_id = ?",
            (reader_id,),
        ).fetchone()
        if row:
            return int(row["last_read_event_id"])

        latest = connection.execute(
            "SELECT COALESCE(MAX(id), 0) AS max_id FROM events"
        ).fetchone()
        baseline = int(latest["max_id"])
        connection.execute(
            """
            INSERT INTO event_read_cursors(reader_id, last_read_event_id, updated_at)
            VALUES(?, ?, ?)
            """,
            (reader_id, baseline, _now()),
        )
        return baseline

    def mark_read(self, *, reader_id: str, event_id: int) -> bool:
        with self.connection() as connection:
            exists = connection.execute(
                "SELECT 1 FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if not exists:
                return False
            cursor = self._reader_cursor(connection, reader_id)
            if event_id <= cursor:
                return True
            connection.execute(
                """
                INSERT INTO event_reads(reader_id, event_id, read_at)
                VALUES(?, ?, ?)
                ON CONFLICT(reader_id, event_id)
                DO UPDATE SET read_at = excluded.read_at
                """,
                (reader_id, event_id, _now()),
            )
        return True

    def mark_all_read(self, *, reader_id: str, up_to_event_id: int | None = None) -> int:
        with self.connection() as connection:
            if up_to_event_id is None:
                row = connection.execute(
                    "SELECT COALESCE(MAX(id), 0) AS max_id FROM events"
                ).fetchone()
                up_to_event_id = int(row["max_id"])
            else:
                up_to_event_id = max(0, int(up_to_event_id))

            connection.execute(
                """
                INSERT INTO event_read_cursors(reader_id, last_read_event_id, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(reader_id) DO UPDATE SET
                    last_read_event_id = MAX(last_read_event_id, excluded.last_read_event_id),
                    updated_at = excluded.updated_at
                """,
                (reader_id, up_to_event_id, _now()),
            )
            connection.execute(
                "DELETE FROM event_reads WHERE reader_id = ? AND event_id <= ?",
                (reader_id, up_to_event_id),
            )
        return up_to_event_id

    def unread_summary(self, *, reader_id: str, since: str | None = None) -> dict[str, Any]:
        clauses = [
            "e.id > ?",
            "r.event_id IS NULL",
        ]
        parameters: list[Any] = []

        with self.connection() as connection:
            cursor = self._reader_cursor(connection, reader_id)
            parameters.append(cursor)
            if since:
                clauses.append("e.occurred_at >= ?")
                parameters.append(since)
            where = " AND ".join(clauses)
            rows = connection.execute(
                f"""
                SELECT e.*
                FROM events e
                LEFT JOIN event_reads r
                  ON r.reader_id = ? AND r.event_id = e.id
                WHERE {where}
                ORDER BY e.id ASC
                """,
                [reader_id, *parameters],
            ).fetchall()
            max_row = connection.execute(
                "SELECT COALESCE(MAX(id), 0) AS max_id FROM events"
            ).fetchone()

        visible_events = []
        hidden_total = 0
        for row in rows:
            event = self._row_to_dict(row)
            if event["ui"]["counts_as_unread"]:
                visible_events.append(event)
            else:
                hidden_total += 1

        by_severity: dict[str, int] = {}
        by_category: dict[str, int] = {}
        attention_level = "none"
        priority = {"none": 0, "warning": 1, "critical": 2}

        for event in visible_events:
            severity = _normalize_severity(event.get("severity"))
            category = str(event["ui"]["category"])
            level = str(event["ui"]["attention_level"])
            by_severity[severity] = by_severity.get(severity, 0) + 1
            by_category[category] = by_category.get(category, 0) + 1
            if priority[level] > priority[attention_level]:
                attention_level = level

        return {
            "reader_id": reader_id,
            "total": len(visible_events),
            "by_severity": by_severity,
            "by_category": by_category,
            "attention_level": attention_level,
            "hidden_unread_excluded": hidden_total,
            "last_read_event_id": cursor,
            "latest_event_id": int(max_row["max_id"]),
        }

    def attention_summary(self, *, reader_id: str) -> dict[str, Any]:
        """Riepilogo UI separando eventi non letti e condizioni ancora attive."""
        unread = self.unread_summary(reader_id=reader_id)

        with self.connection() as connection:
            critical_rows = connection.execute(
                """
                SELECT *
                FROM events
                WHERE severity = 'CRITICO'
                  AND lifecycle_status = 'open'
                ORDER BY occurred_at DESC, id DESC
                """
            ).fetchall()
            warning_rows = connection.execute(
                """
                SELECT *
                FROM events
                WHERE severity = 'ATTENZIONE'
                  AND lifecycle_status = 'open'
                  AND event_type != 'incident.batch_notification'
                ORDER BY
                  CASE
                    WHEN event_type = 'network.switch_port.down' THEN 0
                    WHEN entity_type = 'device' THEN 1
                    WHEN event_type LIKE 'service.kuma.%' THEN 2
                    ELSE 3
                  END,
                  occurred_at DESC,
                  id DESC
                """
            ).fetchall()

        with self.connection() as connection:
            active_critical = [
                self._with_acknowledgement(connection, self._row_to_dict(row), reader_id)
                for row in critical_rows
            ]
        active_warning = [
            self._row_to_dict(row)
            for row in warning_rows
            if self._row_to_dict(row)["ui"]["visible"]
        ]
        unread["active_critical_total"] = len(active_critical)
        unread["active_critical"] = active_critical
        unread["has_active_critical"] = bool(active_critical)
        unread["active_critical_acknowledged_total"] = sum(
            1 for event in active_critical if event.get("acknowledged") is True
        )
        unread["active_critical_unacknowledged_total"] = sum(
            1 for event in active_critical if event.get("acknowledged") is not True
        )
        unread["primary_active_critical"] = next(
            (event for event in active_critical if event.get("acknowledged") is not True),
            active_critical[0] if active_critical else None,
        )
        unread["active_warning_total"] = len(active_warning)
        unread["active_warning"] = active_warning
        unread["has_active_warning"] = bool(active_warning)
        unread["primary_active_warning"] = (
            active_warning[0] if active_warning else None
        )
        if active_critical:
            unread["attention_level"] = "critical"
        elif active_warning:
            unread["attention_level"] = "warning"
        return unread

    def list_for_reader(
        self,
        *,
        reader_id: str,
        unread_only: bool = False,
        limit: int = 100,
        severity: str | None = None,
        event_type: str | None = None,
        source: str | None = None,
        entity_id: str | None = None,
        lifecycle_status: str | None = None,
        since: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        parameters: list[Any] = [reader_id]

        for column, value in (
            ("e.severity", severity.upper() if severity else None),
            ("e.event_type", event_type),
            ("e.source", source),
            ("e.entity_id", entity_id),
            ("e.lifecycle_status", lifecycle_status),
        ):
            if value:
                clauses.append(f"{column} = ?")
                parameters.append(value)
        if since:
            clauses.append("e.occurred_at >= ?")
            parameters.append(since)

        with self.connection() as connection:
            cursor = self._reader_cursor(connection, reader_id)
            if unread_only:
                clauses.append("e.id > ?")
                parameters.append(cursor)
                clauses.append("r.event_id IS NULL")
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            parameters.append(max(1, min(limit, 1000)))
            rows = connection.execute(
                f"""
                SELECT e.*,
                       CASE WHEN e.id <= ? OR r.event_id IS NOT NULL THEN 1 ELSE 0 END AS is_read
                FROM events e
                LEFT JOIN event_reads r
                  ON r.reader_id = ? AND r.event_id = e.id
                {where}
                ORDER BY e.occurred_at DESC, e.id DESC
                LIMIT ?
                """,
                [cursor, *parameters],
            ).fetchall()

        result = []
        with self.connection() as connection:
            for row in rows:
                item = self._row_to_dict(row)
                item["is_read"] = bool(item.get("is_read"))
                item = self._with_acknowledgement(connection, item, reader_id)
                result.append(item)
        return result

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        result["channels_requested"] = json.loads(
            result.pop("channels_requested_json") or "[]"
        )
        result["details"] = json.loads(
            result.pop("details_json") or "{}"
        )
        result["ui"] = _event_presentation(result)
        return result
