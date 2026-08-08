import json
import os
import shutil
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from uptime_kuma_api import MonitorType, UptimeKumaApi

KUMA_DATA_DIR = Path(os.getenv("KUMA_DATA_DIR", "/kuma-data"))
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
INTERVAL = int(os.getenv("POLL_INTERVAL", "30"))
KUMA_URL = os.getenv("KUMA_URL", "http://uptime-kuma:3001").strip()
KUMA_USERNAME = os.getenv("KUMA_USERNAME", "").strip()
KUMA_PASSWORD = os.getenv("KUMA_PASSWORD", "").strip()

OUTPUT_FILE = DATA_DIR / "kuma_status.json"
SOURCE_DB = KUMA_DATA_DIR / "kuma.db"
TEMP_DIR = Path("/tmp/kuma-snapshot")
TEMP_DB = TEMP_DIR / "kuma.db"

app = FastAPI(title="Network Sentinel Kuma Bridge", version="1.3.0")


class MonitorStateRequest(BaseModel):
    active: bool


class DeviceMonitorRequest(BaseModel):
    name: str
    ip: str
    web: bool = False
    rtsp: bool = False
    web_port: int = 80
    rtsp_port: int = 554
    interval: int = 60


class DeleteMonitorsRequest(BaseModel):
    monitor_ids: list[int]


class ReconcileDesiredRequest(BaseModel):
    name: str
    ip: str
    web: bool = False
    rtsp: bool = False
    web_port: int = 80
    rtsp_port: int = 554


def iso_now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def copy_database_snapshot():
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE_DB, TEMP_DB)
    for suffix in ("-wal", "-shm"):
        source = Path(f"{SOURCE_DB}{suffix}")
        target = Path(f"{TEMP_DB}{suffix}")
        if source.exists():
            shutil.copy2(source, target)
        elif target.exists():
            target.unlink()


def table_columns(connection, table):
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {row[1] for row in rows}


def extract_target(monitor):
    hostname = (monitor.get("hostname") or "").strip()
    if hostname:
        return hostname
    url = (monitor.get("url") or "").strip()
    if url and url not in {"https://", "http://"}:
        try:
            return urlparse(url).hostname or ""
        except Exception:
            return ""
    return ""


def friendly_type(monitor_type, port):
    if monitor_type == "port" and int(port or 0) == 554:
        return "rtsp"
    if monitor_type == "http":
        return "web"
    if monitor_type == "ping":
        return "ping"
    if monitor_type == "dns":
        return "dns"
    if monitor_type == "port":
        return "tcp"
    return monitor_type or "unknown"


def status_name(value):
    try:
        value = int(value)
    except Exception:
        return "unknown"
    return {0: "down", 1: "up", 2: "pending", 3: "maintenance"}.get(
        value, "unknown"
    )


def read_status():
    if not SOURCE_DB.exists():
        raise FileNotFoundError(f"Database Kuma non trovato: {SOURCE_DB}")

    copy_database_snapshot()
    connection = sqlite3.connect(
        f"file:{TEMP_DB}?mode=ro",
        uri=True,
        timeout=10,
    )
    connection.row_factory = sqlite3.Row

    monitor_columns = table_columns(connection, "monitor")
    heartbeat_columns = table_columns(connection, "heartbeat")
    monitor_select = [
        column
        for column in [
            "id",
            "name",
            "type",
            "active",
            "hostname",
            "url",
            "port",
            "interval",
            "retry_interval",
            "maxretries",
        ]
        if column in monitor_columns
    ]

    heartbeat_time = (
        "time"
        if "time" in heartbeat_columns
        else "created_date"
        if "created_date" in heartbeat_columns
        else None
    )
    heartbeat_message = (
        "msg"
        if "msg" in heartbeat_columns
        else "message"
        if "message" in heartbeat_columns
        else None
    )

    monitors = []
    rows = connection.execute(
        f"SELECT {', '.join(monitor_select)} FROM monitor ORDER BY id"
    ).fetchall()

    for row in rows:
        monitor = dict(row)
        monitor_id = int(monitor["id"])
        heartbeat = None

        if heartbeat_time:
            fields = ["status", heartbeat_time]
            if heartbeat_message:
                fields.append(heartbeat_message)
            heartbeat = connection.execute(
                f"SELECT {', '.join(fields)} FROM heartbeat "
                "WHERE monitor_id = ? "
                f"ORDER BY {heartbeat_time} DESC, id DESC LIMIT 1",
                (monitor_id,),
            ).fetchone()

        current_status = "unknown"
        checked_at = None
        message = None
        if heartbeat is not None:
            heartbeat = dict(heartbeat)
            current_status = status_name(heartbeat.get("status"))
            checked_at = heartbeat.get(heartbeat_time)
            if heartbeat_message:
                message = heartbeat.get(heartbeat_message)

        monitor_type = friendly_type(
            str(monitor.get("type") or ""),
            monitor.get("port"),
        )

        monitors.append(
            {
                "id": monitor_id,
                "name": monitor.get("name") or f"Monitor {monitor_id}",
                "type": monitor_type,
                "kuma_type": monitor.get("type"),
                "target": extract_target(monitor),
                "hostname": monitor.get("hostname"),
                "url": monitor.get("url"),
                "port": monitor.get("port"),
                "active": bool(monitor.get("active")),
                "status": current_status,
                "checked_at": checked_at,
                "message": message,
                "interval": monitor.get("interval"),
                "retry_interval": monitor.get("retry_interval"),
                "max_retries": monitor.get("maxretries"),
            }
        )

    connection.close()
    active = [item for item in monitors if item["active"]]
    summary = {
        "total": len(active),
        "up": sum(item["status"] == "up" for item in active),
        "down": sum(item["status"] == "down" for item in active),
        "pending": sum(item["status"] == "pending" for item in active),
        "maintenance": sum(
            item["status"] == "maintenance" for item in active
        ),
        "unknown": sum(item["status"] == "unknown" for item in active),
    }

    return {
        "generated_at": iso_now(),
        "source": "uptime-kuma-sqlite-readonly",
        "read_only": False,
        "control_available": bool(KUMA_USERNAME and KUMA_PASSWORD),
        "summary": summary,
        "monitors": monitors,
    }


def write_atomic(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(OUTPUT_FILE)


def refresh_snapshot():
    data = read_status()
    write_atomic(data)
    return data


def snapshot_loop():
    print(
        "Network Sentinel Kuma Bridge v1.3.0 avviato - "
        "lettura + controllo pause/resume"
    )
    while True:
        try:
            data = refresh_snapshot()
            summary = data["summary"]
            print(
                f"Kuma: {summary['up']} UP, "
                f"{summary['down']} DOWN, "
                f"{summary['total']} monitor attivi"
            )
        except Exception as error:
            print(f"Errore lettura Uptime Kuma: {error}")
        time.sleep(max(INTERVAL, 15))


def kuma_login():
    if not KUMA_USERNAME or not KUMA_PASSWORD:
        raise HTTPException(
            status_code=503,
            detail="Credenziali di controllo Kuma non configurate",
        )
    api = UptimeKumaApi(KUMA_URL, timeout=20)
    api.login(KUMA_USERNAME, KUMA_PASSWORD)
    return api


def enum_value(value):
    return getattr(value, "value", value)


def monitor_identity(monitor):
    monitor_type = str(enum_value(monitor.get("type")) or "").lower()
    hostname = str(monitor.get("hostname") or "").strip()
    url = str(monitor.get("url") or "").strip().rstrip("/")
    port = int(monitor.get("port") or 0)
    return monitor_type, hostname, url, port


def find_equivalent(monitors, kind, ip, port):
    wanted_url = f"http://{ip}".rstrip("/")
    wanted_url_with_port = f"http://{ip}:{port}".rstrip("/")

    for monitor in monitors:
        monitor_type, hostname, url, current_port = monitor_identity(monitor)
        if kind == "web":
            if monitor_type == "http" and url in {
                wanted_url,
                wanted_url_with_port,
            }:
                return monitor
        elif kind == "rtsp":
            if (
                monitor_type == "port"
                and hostname == ip
                and current_port == port
            ):
                return monitor
    return None


def reconcile_device_monitors(request):
    api = kuma_login()
    try:
        monitors = api.get_monitors()
        result = []

        wanted = []
        if request.web:
            wanted.append(("web", request.web_port))
        if request.rtsp:
            wanted.append(("rtsp", request.rtsp_port))

        for kind, port in wanted:
            existing = find_equivalent(monitors, kind, request.ip, port)
            if existing is not None:
                result.append({
                    "id": int(existing["id"]),
                    "kind": kind,
                    "action": "adopted",
                    "name": existing.get("name"),
                })
                continue

            if kind == "web":
                url = (
                    f"http://{request.ip}"
                    if port == 80
                    else f"http://{request.ip}:{port}"
                )
                # Chiamata volutamente minimale: Kuma applica i propri
                # valori predefiniti. Evitiamo campi opzionali che,
                # su alcune build 1.23.x, possono causare errore interno.
                response = api.add_monitor(
                    type=MonitorType.HTTP,
                    name=f"{request.name} - Web",
                    url=url,
                )
            else:
                response = api.add_monitor(
                    type=MonitorType.PORT,
                    name=f"{request.name} - RTSP",
                    hostname=request.ip,
                    port=port,
                )

            monitor_id = (
                response.get("monitorID")
                or response.get("monitorId")
                or response.get("id")
            )
            if monitor_id is None:
                raise RuntimeError(
                    f"Kuma non ha restituito l'ID del monitor {kind}"
                )

            result.append({
                "id": int(monitor_id),
                "kind": kind,
                "action": "created",
                "name": f"{request.name} - {'Web' if kind == 'web' else 'RTSP'}",
            })

        time.sleep(1)
        refresh_snapshot()
        return result
    finally:
        api.disconnect()


def delete_monitors(monitor_ids):
    api = kuma_login()
    deleted = []
    try:
        existing_ids = {
            int(monitor["id"])
            for monitor in api.get_monitors()
        }
        for monitor_id in sorted(set(monitor_ids)):
            if monitor_id not in existing_ids:
                deleted.append({
                    "id": monitor_id,
                    "action": "already_missing",
                })
                continue
            api.delete_monitor(monitor_id)
            deleted.append({
                "id": monitor_id,
                "action": "deleted",
            })
        time.sleep(1)
        refresh_snapshot()
        return deleted
    finally:
        api.disconnect()


def matching_device_service_monitors(monitors, ip):
    result = []
    for monitor in monitors:
        monitor_type, hostname, url, port = monitor_identity(monitor)
        if monitor_type == "http":
            try:
                target = urlparse(url).hostname or ""
            except Exception:
                target = ""
            if target == ip:
                result.append({
                    "id": int(monitor["id"]),
                    "kind": "web",
                    "name": monitor.get("name"),
                })
        elif monitor_type == "port" and hostname == ip and port == 554:
            result.append({
                "id": int(monitor["id"]),
                "kind": "rtsp",
                "name": monitor.get("name"),
            })
    return result


def reconcile_desired_device_services(request):
    api = kuma_login()
    try:
        monitors = api.get_monitors()
        existing = matching_device_service_monitors(monitors, request.ip)
        existing_by_kind = {item["kind"]: item for item in existing}
        wanted = {
            "web": request.web,
            "rtsp": request.rtsp,
        }

        created_or_adopted = []
        for kind, enabled in wanted.items():
            if not enabled:
                continue
            if kind in existing_by_kind:
                item = dict(existing_by_kind[kind])
                item["action"] = "adopted"
                created_or_adopted.append(item)
                continue

            partial = DeviceMonitorRequest(
                name=request.name,
                ip=request.ip,
                web=(kind == "web"),
                rtsp=(kind == "rtsp"),
                web_port=request.web_port,
                rtsp_port=request.rtsp_port,
            )
            # Reuse tested creation logic in a separate connection only
            # after closing this one.
            api.disconnect()
            api = None
            created_or_adopted.extend(reconcile_device_monitors(partial))
            api = kuma_login()
            monitors = api.get_monitors()

        to_delete = [
            item["id"]
            for item in existing
            if not wanted.get(item["kind"], False)
        ]
        deleted = []
        for monitor_id in to_delete:
            api.delete_monitor(monitor_id)
            deleted.append({"id": monitor_id, "action": "deleted"})

        time.sleep(1)
        refresh_snapshot()
        return {
            "active": created_or_adopted,
            "deleted": deleted,
        }
    finally:
        if api is not None:
            api.disconnect()


def integration_cleanup_preview():
    api = kuma_login()
    try:
        monitors = api.get_monitors()
        notifications = api.get_notifications()
        ping_monitors = [
            {
                "id": int(item["id"]),
                "name": item.get("name"),
            }
            for item in monitors
            if str(enum_value(item.get("type"))).lower() == "ping"
        ]
        assigned = [
            {
                "id": int(item["id"]),
                "name": item.get("name"),
                "notification_ids": list(
                    item.get("notificationIDList") or []
                ),
            }
            for item in monitors
            if item.get("notificationIDList")
        ]
        return {
            "ping_monitors": ping_monitors,
            "notifications": [
                {
                    "id": int(item["id"]),
                    "name": item.get("name"),
                    "type": str(enum_value(item.get("type"))),
                }
                for item in notifications
            ],
            "monitors_with_native_notifications": assigned,
        }
    finally:
        api.disconnect()


def finalize_sentinel_integration():
    api = kuma_login()
    result = {
        "detached_notifications": [],
        "deleted_ping_monitors": [],
        "deleted_notifications": [],
    }
    try:
        monitors = api.get_monitors()

        # First remove every native notification association.
        for monitor in monitors:
            notification_ids = list(
                monitor.get("notificationIDList") or []
            )
            if not notification_ids:
                continue
            api.edit_monitor(
                int(monitor["id"]),
                notificationIDList=[],
            )
            result["detached_notifications"].append(
                int(monitor["id"])
            )

        # Then remove redundant ping monitors.
        for monitor in monitors:
            if str(enum_value(monitor.get("type"))).lower() != "ping":
                continue
            api.delete_monitor(int(monitor["id"]))
            result["deleted_ping_monitors"].append(
                int(monitor["id"])
            )

        # Finally remove native notification configurations themselves.
        for notification in api.get_notifications():
            api.delete_notification(int(notification["id"]))
            result["deleted_notifications"].append(
                int(notification["id"])
            )

        time.sleep(1)
        refresh_snapshot()
        return result
    finally:
        api.disconnect()


def control_monitor(monitor_id, active):
    if not KUMA_USERNAME or not KUMA_PASSWORD:
        raise HTTPException(
            status_code=503,
            detail="Credenziali di controllo Kuma non configurate",
        )

    try:
        with UptimeKumaApi(KUMA_URL, timeout=15) as api:
            api.login(KUMA_USERNAME, KUMA_PASSWORD)
            result = (
                api.resume_monitor(monitor_id)
                if active
                else api.pause_monitor(monitor_id)
            )
        time.sleep(1)
        refresh_snapshot()
        return result
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.get("/health")
def health():
    return {
        "status": "ok",
        "control_available": bool(KUMA_USERNAME and KUMA_PASSWORD),
        "kuma_url": KUMA_URL,
    }


@app.put("/devices/reconcile")
def reconcile_device(request: DeviceMonitorRequest):
    try:
        monitors = reconcile_device_monitors(request)
        return {
            "status": "ok",
            "ip": request.ip,
            "monitors": monitors,
        }
    except HTTPException:
        raise
    except Exception as error:
        print(
            "Errore creazione/adozione monitor Kuma per "
            f"{request.ip}: {type(error).__name__}: {error}"
        )
        raise HTTPException(
            status_code=502,
            detail=(
                f"{type(error).__name__}: {error}"
            ),
        ) from error


@app.put("/monitors/delete")
def remove_monitors(request: DeleteMonitorsRequest):
    return {
        "status": "ok",
        "monitors": delete_monitors(request.monitor_ids),
    }


@app.put("/devices/reconcile-desired")
def reconcile_desired(request: ReconcileDesiredRequest):
    try:
        result = reconcile_desired_device_services(request)
        return {
            "status": "ok",
            "ip": request.ip,
            **result,
        }
    except HTTPException:
        raise
    except Exception as error:
        print(
            "Errore sincronizzazione controlli Kuma per "
            f"{request.ip}: {type(error).__name__}: {error}"
        )
        raise HTTPException(
            status_code=502,
            detail=f"{type(error).__name__}: {error}",
        ) from error


@app.get("/integration/finalize-preview")
def finalize_preview():
    return integration_cleanup_preview()


@app.put("/integration/finalize")
def finalize_integration():
    return {
        "status": "ok",
        **finalize_sentinel_integration(),
    }


@app.put("/monitors/{monitor_id}/state")
def set_monitor_state(
    monitor_id: int,
    request: MonitorStateRequest,
):
    result = control_monitor(monitor_id, request.active)
    return {
        "status": "active" if request.active else "paused",
        "monitor_id": monitor_id,
        "result": result,
    }


if __name__ == "__main__":
    threading.Thread(target=snapshot_loop, daemon=True).start()
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8091)
