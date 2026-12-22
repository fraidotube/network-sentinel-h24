import json
import copy
import os
import subprocess
import csv
import io
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from datetime import datetime, timedelta
from threading import Lock
from time import monotonic

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query
from fritzconnection import FritzConnection
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from event_store import EventStore

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
API_VERSION = Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip()
API_KEY = os.getenv("SENTINEL_API_KEY", "").strip()
GRAFANA_URL = os.getenv("GRAFANA_URL", "http://192.168.10.150:3002").strip()
KUMA_URL = os.getenv("KUMA_URL", "http://192.168.10.150:3001").strip()
KUMA_BRIDGE_URL = os.getenv(
    "KUMA_BRIDGE_URL", "http://sentinel-kuma-bridge:8091"
).rstrip("/")
FRITZ_ADDRESS = os.getenv("FRITZ_ADDRESS", "192.168.10.1").strip()
FRITZ_USER = os.getenv("FRITZ_USER", "").strip()
FRITZ_PASSWORD = os.getenv("FRITZ_PASSWORD", "").strip()
INFLUX_URL = os.getenv("INFLUX_URL", "http://influxdb:8086").rstrip("/")
INFLUX_ORG = os.getenv("INFLUX_ORG", "CeccaHome").strip()
INFLUX_BUCKET = os.getenv("INFLUX_BUCKET", "network_sentinel").strip()
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN", "").strip()
MAINTENANCE_URL = os.getenv(
    "MAINTENANCE_URL", "http://sentinel-maintenance:8092"
).rstrip("/")
MAINTENANCE_API_KEY = os.getenv("SENTINEL_MAINTENANCE_API_KEY", "").strip()
ADMIN_API_KEY = os.getenv("SENTINEL_ADMIN_API_KEY", "").strip()
HEALTHCHECKS_API_KEY = os.getenv("HEALTHCHECKS_API_KEY", "").strip()
HEALTHCHECKS_CHECK_UUID = os.getenv("HEALTHCHECKS_CHECK_UUID", "").strip()
HEALTHCHECKS_API_BASE = "https://healthchecks.io/api/v3"
HEALTHCHECKS_CACHE_TTL = 30.0
HEALTHCHECKS_CACHE: dict[str, Any] = {"updated_at": 0.0, "value": None}

FILES = {
    "authorized": DATA_DIR / "authorized_hosts.json",
    "states": DATA_DIR / "device_states.json",
    "pending": DATA_DIR / "pending_devices.json",
    "mode": DATA_DIR / "system_mode.json",
    "conflicts": DATA_DIR / "ip_conflicts.json",
    "wol": DATA_DIR / "wol_devices.json",
    "emergency_snapshot": DATA_DIR / "emergency_snapshot.json",
    "notified": DATA_DIR / "telegram_notified.json",
    "actions": DATA_DIR / "api_actions.json",
    "reachability": DATA_DIR / "reachability.json",
    "state_notifications": DATA_DIR / "state_notifications.json",
    "state_notification_cache": DATA_DIR / "state_notification_cache.json",
    "fcm_tokens": DATA_DIR / "fcm_tokens.json",
    "events_db": DATA_DIR / "sentinel_events.db",
    "notification_settings": DATA_DIR / "notification_settings.json",
    "quiet_mode": DATA_DIR / "quiet_mode.json",
    "network_topology": DATA_DIR / "network_topology.json",
    "network_topology_history": DATA_DIR / "network_topology_history.json",
    "kuma_status": DATA_DIR / "kuma_status.json",
    "kuma_policies": DATA_DIR / "kuma_service_policies.json",
    "kuma_bindings": DATA_DIR / "kuma_device_bindings.json",
    "monitoring_status": DATA_DIR / "monitoring_status.json",
    "collector_status": DATA_DIR / "collector_status.json",
    "discovery_decisions": DATA_DIR / "device_discovery_decisions.json",
    "security_sensor": DATA_DIR / "security_sensor_snapshot.json",
}

app = FastAPI(
    title="Network Sentinel API",
    version=API_VERSION,
    description="API locale Network Sentinel H24 con monitoraggio e gestione dispositivi",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="SENTINEL_API_KEY non configurata")
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="API key non valida")

def require_admin_key(x_admin_key: str | None = Header(default=None)) -> None:
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=503, detail="SENTINEL_ADMIN_API_KEY non configurata")
    if x_admin_key != ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Chiave amministrativa non valida")

def fritz() -> FritzConnection:
    if not FRITZ_USER or not FRITZ_PASSWORD:
        raise HTTPException(
            status_code=503,
            detail="Credenziali FRITZ!Box non configurate in sentinel-api",
        )
    return FritzConnection(
        address=FRITZ_ADDRESS,
        user=FRITZ_USER,
        password=FRITZ_PASSWORD,
        use_cache=True,
    )

def host_reachable(ip: str | None) -> bool:
    if not ip or ip in {"none", "unknown"}:
        return False

    result = subprocess.run(
        ["ping", "-c", "1", "-W", "1", ip],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=3,
        check=False,
    )
    return result.returncode == 0

ALLOWED_METRIC_RANGES = {
    "6h": ("-6h", "5m"),
    "24h": ("-24h", "15m"),
    "7d": ("-7d", "1h"),
}

def influx_query(flux: str) -> list[dict[str, str]]:
    if not INFLUX_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="INFLUX_TOKEN non configurato in sentinel-api",
        )

    request = urllib.request.Request(
        f"{INFLUX_URL}/api/v2/query?org={INFLUX_ORG}",
        data=flux.encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Token {INFLUX_TOKEN}",
            "Content-Type": "application/vnd.flux",
            "Accept": "application/csv",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(
            status_code=502,
            detail=f"InfluxDB HTTP {exc.code}: {details}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Connessione a InfluxDB non riuscita: {exc}",
        ) from exc

    rows = []
    reader = csv.DictReader(
        line
        for line in io.StringIO(body)
        if line.strip() and not line.startswith("#")
    )
    for row in reader:
        # Le query storiche QNAP contengono _time.
        # Le query aggregate di rete, dopo keep/sum/last, possono invece
        # contenere soltanto if_description e _value.
        if row.get("_time") == "_time" or row.get("_value") == "_value":
            continue

        has_useful_value = any(
            row.get(column) not in (None, "")
            for column in ("_time", "_value", "if_description")
        )
        if has_useful_value:
            rows.append(row)

    return rows

def number_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

PORT_NAMES = {
    "port1": "Porta 1 - Libera",
    "port2": "Porta 2 - Telecamera ingresso",
    "port3": "Porta 3 - Telecamera scale",
    "port4": "Porta 4 - Router FRITZ!Box 7590",
    "port5": "Porta 5 - CeccaNAS",
    "port6": "Porta 6 - Switch sala",
    "port7": "Porta 7 - FRITZ!Box piano 2",
    "port8": "Porta 8 - Libera",
}

FREE_PORTS = {"port1", "port8"}

def port_sort_key(port_id: str) -> int:
    try:
        return int(port_id.replace("port", ""))
    except ValueError:
        return 999

def network_metric_totals(fields: list[str], start: str) -> dict[str, float]:
    field_filter = " or ".join(
        f'r["_field"] == "{field}"' for field in fields
    )
    flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: {start})
  |> filter(fn: (r) => r["_measurement"] == "dlink_interfaces")
  |> filter(fn: (r) => {field_filter})
  |> difference(nonNegative: true)
  |> group(columns: ["if_description"])
  |> sum(column: "_value")
  |> keep(columns: ["if_description", "_value"])
  |> group()
  |> sort(columns: ["if_description"])
"""
    totals: dict[str, float] = {}
    for row in influx_query(flux):
        port_id = str(row.get("if_description") or "").strip()
        value = number_or_none(row.get("_value"))
        if port_id and value is not None:
            totals[port_id] = totals.get(port_id, 0.0) + value
    return totals

def network_port_status() -> dict[str, int]:
    flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "dlink_interfaces")
  |> filter(fn: (r) => r["_field"] == "if_oper_status")
  |> group(columns: ["if_description"])
  |> last()
  |> keep(columns: ["if_description", "_value"])
  |> group()
  |> sort(columns: ["if_description"])
"""
    status: dict[str, int] = {}
    for row in influx_query(flux):
        port_id = str(row.get("if_description") or "").strip()
        value = number_or_none(row.get("_value"))
        if port_id and value is not None:
            status[port_id] = int(value)
    return status

def network_port_speeds() -> dict[str, float]:
    flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "dlink_interfaces")
  |> filter(fn: (r) => r["_field"] == "if_speed_bps")
  |> group(columns: ["if_description"])
  |> last()
  |> keep(columns: ["if_description", "_value"])
  |> group()
  |> sort(columns: ["if_description"])
"""
    speeds: dict[str, float] = {}
    for row in influx_query(flux):
        port_id = str(row.get("if_description") or "").strip()
        value = number_or_none(row.get("_value"))
        if port_id and value is not None:
            speeds[port_id] = value
    return speeds

def _state_label(state: str) -> str:
    return {
        "up": "Operativo",
        "warning": "Attenzione",
        "critical": "Critico",
        "unknown": "Non verificabile",
    }.get(state, "Non verificabile")

def _monitor_service_state(item: Any) -> str:
    if not isinstance(item, dict):
        return "unknown"
    value = str(item.get("state", "unknown")).strip().lower()
    return value if value in {"up", "down", "unknown"} else "unknown"

def _aggregate_component_group(
    components: list[dict[str, Any]],
    *,
    critical_if_all_down: bool = False,
    critical_names: set[str] | None = None,
) -> dict[str, Any]:
    critical_names = critical_names or set()
    down = [item for item in components if item.get("state") == "down"]
    unknown = [item for item in components if item.get("state") == "unknown"]
    up = [item for item in components if item.get("state") == "up"]
    if any(item.get("key") in critical_names for item in down):
        state = "critical"
    elif down and critical_if_all_down and not up and not unknown:
        state = "critical"
    elif down:
        state = "warning"
    elif unknown:
        state = "unknown"
    else:
        state = "up"
    return {
        "state": state,
        "label": _state_label(state),
        "components": components,
        "counts": {
            "total": len(components),
            "up": len(up),
            "down": len(down),
            "unknown": len(unknown),
        },
    }

def _monitoring_file_snapshot() -> dict[str, Any]:
    data = load_json(FILES["monitoring_status"], {})
    return data if isinstance(data, dict) else {}

def _collector_identity_snapshot() -> dict[str, Any]:
    data = load_json(FILES["collector_status"], {})
    if not isinstance(data, dict):
        return {}
    producer = data.get("producer", {})
    if not isinstance(producer, dict):
        return {}
    if str(producer.get("service") or "").strip() != "fritz_collector":
        return {}
    return data

def _kuma_active_monitors() -> list[dict[str, Any]]:
    data = load_json(FILES["kuma_status"], {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    policies = kuma_policies()
    result = []
    for raw in monitors:
        if not isinstance(raw, dict) or raw.get("active") is not True:
            continue
        if str(raw.get("type", "")).strip().lower() == "ping":
            continue
        if policies.get(str(raw.get("id")), {}).get("alerts_enabled", True) is not True:
            continue
        item = dict(raw)
        status = str(item.get("status", "unknown")).strip().lower()
        item["state"] = status if status in {"up", "down"} else "unknown"
        result.append(item)
    return result

@app.get("/api/v1/system-status", dependencies=[Depends(require_api_key)])
def system_status() -> dict[str, Any]:
    topology_available = read_topology_for_enrichment() is not None
    monitoring = _monitoring_file_snapshot()
    services = monitoring.get("services", {}) if isinstance(monitoring, dict) else {}
    if not isinstance(services, dict):
        services = {}

    def component(key: str, label: str | None = None) -> dict[str, Any]:
        raw = services.get(key, {})
        return {
            "key": key,
            "name": label or (raw.get("label") if isinstance(raw, dict) else None) or key,
            "state": _monitor_service_state(raw),
            "reason": raw.get("reason") if isinstance(raw, dict) else "missing_status",
        }

    internet_components = [component("internet", "Internet"), component("dsl", "DSL")]
    internet = _aggregate_component_group(internet_components, critical_names={"internet", "dsl"})
    internet["title"] = "Internet"
    internet["summary"] = (
        "Connessione e DSL operative" if internet["state"] == "up"
        else "Connessione Internet non disponibile" if internet["state"] == "critical"
        else "Stato Internet da verificare"
    )

    monitor_components = [
        component("api", "API"),
        component("reachability", "Reachability"),
        component("collector", "Collector FRITZ!Box"),
        component("influxdb", "InfluxDB"),
        component("grafana", "Grafana"),
    ]
    updated_at = monitoring.get("updated_at") if isinstance(monitoring, dict) else None
    event_monitor_state = "unknown"
    if updated_at:
        try:
            age = (datetime.now().astimezone() - datetime.fromisoformat(str(updated_at))).total_seconds()
            event_monitor_state = "up" if age <= 180 else "unknown"
        except Exception:
            event_monitor_state = "unknown"
    monitor_components.append({
        "key": "event_monitor",
        "name": "Event Monitor",
        "state": event_monitor_state,
        "reason": None if event_monitor_state == "up" else "monitoring_status_not_fresh",
    })
    monitoring_group = _aggregate_component_group(monitor_components, critical_names={"influxdb"})
    monitoring_group["title"] = "Monitoraggio"
    monitoring_group["summary"] = (
        "Motore interno di monitoraggio operativo" if monitoring_group["state"] == "up"
        else "InfluxDB non disponibile" if any(i["key"] == "influxdb" and i["state"] == "down" for i in monitor_components)
        else "Componenti di monitoraggio da verificare"
    )

    kuma = _kuma_active_monitors()
    dns_monitors = [item for item in kuma if str(item.get("type", "")).lower() == "dns"]
    dns_components = [{
        "key": f"kuma:{item.get('id')}",
        "name": item.get("name") or f"DNS {item.get('id')}",
        "state": item.get("state", "unknown"),
        "reason": item.get("message") or None,
    } for item in dns_monitors]
    dns = _aggregate_component_group(dns_components, critical_if_all_down=True) if dns_components else {
        "state": "unknown", "label": "Non verificabile", "components": [],
        "counts": {"total": 0, "up": 0, "down": 0, "unknown": 0},
    }
    dns["title"] = "DNS"
    dns["summary"] = (
        "Risoluzione DNS operativa" if dns["state"] == "up"
        else "Tutti i controlli DNS non disponibili" if dns["state"] == "critical"
        else "Controlli DNS da verificare"
    )

    app_monitors = [item for item in kuma if str(item.get("type", "")).lower() != "dns"]
    app_components = [{
        "key": f"kuma:{item.get('id')}",
        "name": item.get("name") or f"Servizio {item.get('id')}",
        "state": item.get("state", "unknown"),
        "reason": item.get("message") or None,
    } for item in app_monitors]
    app_services = _aggregate_component_group(app_components, critical_if_all_down=True) if app_components else {
        "state": "unknown", "label": "Non verificabile", "components": [],
        "counts": {"total": 0, "up": 0, "down": 0, "unknown": 0},
    }
    app_services["title"] = "Servizi"
    app_services["summary"] = (
        f"{app_services['counts']['up']} controlli applicativi operativi" if app_services["state"] == "up"
        else f"{app_services['counts']['down']} controlli applicativi non disponibili" if app_services["counts"]["down"]
        else "Controlli applicativi da verificare"
    )
    return {
        "topology_available": topology_available,
        "updated_at": updated_at,
        "internet": internet,
        "dns": dns,
        "monitoring": monitoring_group,
        "services": app_services,
    }

def _sentinel_host_component(raw: Any, key: str, label: str) -> dict[str, Any]:
    item = raw if isinstance(raw, dict) else {}
    return {
        "key": key,
        "name": label,
        "state": _monitor_service_state(item),
        "reason": item.get("reason"),
        "details": item.get("details", {}) if isinstance(item.get("details", {}), dict) else {},
    }

def _healthchecks_watchdog_status() -> dict[str, Any]:
    """Legge il check esterno Healthchecks.io senza trasformarlo in allarmistica interna."""
    if not HEALTHCHECKS_API_KEY or not HEALTHCHECKS_CHECK_UUID:
        return {
            "configured": False,
            "state": "unknown",
            "raw_status": None,
            "name": "Healthchecks.io",
            "summary": "Watchdog esterno non configurato nell'API Sentinel",
            "last_ping": None,
            "next_ping": None,
            "source": "healthchecks.io",
            "external_authoritative": True,
            "authoritative_inside_sentinel": False,
            "affects_system_status": False,
        }

    now = monotonic()
    cached = HEALTHCHECKS_CACHE.get("value")
    if isinstance(cached, dict) and now - float(HEALTHCHECKS_CACHE.get("updated_at") or 0.0) < HEALTHCHECKS_CACHE_TTL:
        return dict(cached)

    url = f"{HEALTHCHECKS_API_BASE}/checks/{urllib.parse.quote(HEALTHCHECKS_CHECK_UUID, safe='')}"
    request = urllib.request.Request(
        url,
        headers={
            "X-Api-Key": HEALTHCHECKS_API_KEY,
            "Accept": "application/json",
            "User-Agent": "Network-Sentinel-H24/6.22",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Risposta Healthchecks non valida")

        raw_status = str(payload.get("status") or "").strip().lower()
        state = {
            "up": "up",
            "grace": "warning",
            "down": "critical",
            "new": "unknown",
            "paused": "unknown",
        }.get(raw_status, "unknown")
        summary = {
            "up": "Heartbeat esterno regolare",
            "grace": "Heartbeat esterno in ritardo, entro il periodo di grazia",
            "down": "Heartbeat esterno scaduto",
            "new": "Healthchecks.io non ha ancora confermato un heartbeat",
            "paused": "Controllo Healthchecks.io in pausa",
        }.get(raw_status, "Stato Healthchecks.io non riconosciuto")

        value = {
            "configured": True,
            "reachable": True,
            "state": state,
            "raw_status": raw_status or None,
            "name": payload.get("name") or "Healthchecks.io",
            "summary": summary,
            "last_ping": payload.get("last_ping"),
            "next_ping": payload.get("next_ping"),
            "grace_seconds": payload.get("grace"),
            "timeout_seconds": payload.get("timeout"),
            "source": "healthchecks.io",
            "external_authoritative": True,
            "authoritative_inside_sentinel": False,
            "affects_system_status": False,
        }
    except urllib.error.HTTPError as exc:
        value = {
            "configured": True,
            "reachable": False,
            "state": "unknown",
            "raw_status": None,
            "name": "Healthchecks.io",
            "summary": f"Healthchecks.io non interrogabile (HTTP {exc.code})",
            "last_ping": None,
            "next_ping": None,
            "source": "healthchecks.io",
            "external_authoritative": True,
            "authoritative_inside_sentinel": False,
            "affects_system_status": False,
        }
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
        value = {
            "configured": True,
            "reachable": False,
            "state": "unknown",
            "raw_status": None,
            "name": "Healthchecks.io",
            "summary": "Healthchecks.io temporaneamente non interrogabile",
            "last_ping": None,
            "next_ping": None,
            "source": "healthchecks.io",
            "external_authoritative": True,
            "authoritative_inside_sentinel": False,
            "affects_system_status": False,
        }

    HEALTHCHECKS_CACHE["updated_at"] = now
    HEALTHCHECKS_CACHE["value"] = dict(value)
    return value

@app.get("/api/v1/sentinel-host-status", dependencies=[Depends(require_api_key)])
def sentinel_host_status() -> dict[str, Any]:
    """Vista interna dell'host Sentinel senza autocertificarne la disponibilita' esterna."""
    topology = read_topology_for_enrichment()
    topology_available = topology is not None
    if topology is None:
        topology = {"nodes": [], "links": [], "port_assignments": []}
    nodes = topology.get("nodes", []) if isinstance(topology, dict) else []
    links = topology.get("links", []) if isinstance(topology, dict) else []
    assignments = topology.get("port_assignments", []) if isinstance(topology, dict) else []

    host_node = next(
        (item for item in nodes if isinstance(item, dict) and str(item.get("type") or "") == "sentinel_host"),
        None,
    )
    host_device = None
    host_mac = normalize_mac(host_node.get("device_id")) if isinstance(host_node, dict) else None
    if host_mac:
        host_device = next((item for item in merged_devices() if item.get("mac") == host_mac), None)

    host_id = str(host_node.get("id") or "") if isinstance(host_node, dict) else ""
    first_node = None
    primary_port = None
    for link in links:
        if not isinstance(link, dict) or link.get("enabled", True) is False:
            continue
        if str(link.get("from_node") or "") != host_id:
            continue
        target_id = str(link.get("to_node") or "")
        first_node = next((n for n in nodes if isinstance(n, dict) and str(n.get("id") or "") == target_id), None)
        try:
            primary_port = int(link.get("to_port")) if link.get("to_port") not in (None, "") else None
        except (TypeError, ValueError):
            primary_port = None
        break
    if primary_port is None and host_id:
        for item in assignments:
            if not isinstance(item, dict):
                continue
            if str(item.get("upstream_node_id") or "") != host_id:
                continue
            try:
                primary_port = int(item.get("port"))
            except (TypeError, ValueError):
                primary_port = None
            if first_node is None:
                node_id = str(item.get("node_id") or "")
                first_node = next((n for n in nodes if isinstance(n, dict) and str(n.get("id") or "") == node_id), None)
            break

    monitoring = _monitoring_file_snapshot()
    services = monitoring.get("services", {}) if isinstance(monitoring, dict) else {}
    if not isinstance(services, dict):
        services = {}

    runtime_keys = [
        ("api", "Sentinel API"),
        ("reachability", "Reachability"),
        ("collector", "Collector FRITZ!Box"),
        ("influxdb", "InfluxDB"),
        ("grafana", "Grafana"),
    ]
    runtime = [_sentinel_host_component(services.get(key), key, label) for key, label in runtime_keys]
    updated_at = monitoring.get("updated_at") if isinstance(monitoring, dict) else None
    event_monitor_state = "unknown"
    if updated_at:
        try:
            age = (datetime.now().astimezone() - datetime.fromisoformat(str(updated_at))).total_seconds()
            event_monitor_state = "up" if age <= 180 else "unknown"
        except Exception:
            pass
    runtime.append({
        "key": "event_monitor",
        "name": "Event Monitor",
        "state": event_monitor_state,
        "reason": None if event_monitor_state == "up" else "monitoring_status_not_fresh",
        "details": {},
    })
    runtime_group = _aggregate_component_group(runtime, critical_names={"influxdb"})

    hardware_keys = [
        ("nas_cpu_temperature", "Temperatura CPU"),
        ("nas_cpu_usage", "Utilizzo CPU"),
        ("nas_memory_usage", "Utilizzo RAM"),
        ("nas_volume_usage", "Spazio volume"),
        ("nas_disk_temperature", "Temperatura dischi"),
    ]
    hardware = [_sentinel_host_component(services.get(key), key, label) for key, label in hardware_keys]
    hardware_group = _aggregate_component_group(hardware)

    path = []
    if isinstance(host_node, dict):
        path.append({"kind": "host", "label": host_node.get("name") or "Host Sentinel"})
    if primary_port:
        path.append({"kind": "primary_port", "label": f"Porta principale Sentinel {primary_port}", "port": primary_port})
    if isinstance(first_node, dict):
        path.append({"kind": "node", "label": first_node.get("name") or first_node.get("id")})

    return {
        "updated_at": updated_at,
        "perspective": "self",
        "host": {
            "configured": isinstance(host_node, dict),
            "node_id": host_id or None,
            "name": (host_node.get("name") if isinstance(host_node, dict) else None) or "Host Sentinel",
            "device_id": host_mac,
            "ip": host_device.get("ip") if isinstance(host_device, dict) else None,
            "system_role": "sentinel_host",
            "self_reachability_ignored": True,
        },
        "observation_path": {
            "primary_port": primary_port,
            "first_node_id": first_node.get("id") if isinstance(first_node, dict) else None,
            "first_node_name": first_node.get("name") if isinstance(first_node, dict) else None,
            "path": path,
        },
        "runtime": {**runtime_group, "components": runtime},
        "hardware": {**hardware_group, "components": hardware},
        "external_watchdog": _healthchecks_watchdog_status(),
    }

WRITE_LOCK = Lock()

INTERNET_STATE_CACHE: dict[str, Any] = {
    "updated_at": 0.0,
    "values": {},
}
INTERNET_STATE_CACHE_TTL = 15.0
EVENT_STORE = EventStore(FILES["events_db"])

class NicknameRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=64)

class RegisterRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=64)
    category: str = "other"
    service_controls: list[str] = []

class InternetAccessRequest(BaseModel):
    blocked: bool

class StateNotificationRequest(BaseModel):
    enabled: bool
    impact: str | None = None

class DeviceMonitoringProfileRequest(BaseModel):
    notifications_enabled: bool
    impact: str = "none"
    attachment_type: str = "none"
    parent_node_id: str | None = None
    parent_port: int | None = None
    assignment_source: str = "manual"

class DeviceTopologyAttachmentRequest(BaseModel):
    attachment_type: str = "none"
    parent_node_id: str | None = None
    parent_port: int | None = None
    assignment_source: str = "manual"

class FcmTokenRequest(BaseModel):
    token: str
    platform: str = "android"
    device_name: str = "Network Sentinel Android"

class DeviceCategoryRequest(BaseModel):
    category: str

class RemoveDeviceRequest(BaseModel):
    remove_service_controls: bool = False

class DeviceServiceControlsRequest(BaseModel):
    controls: list[str] = []

class KumaMonitorControlRequest(BaseModel):
    active: bool | None = None
    alerts_enabled: bool | None = None

class TopologyNode(BaseModel):
    id: str
    name: str
    type: str
    device_id: str | None = None
    binding_source: str = "unknown"
    ip: str = ""
    model: str = ""
    vendor: str = ""
    location: str = ""
    enabled: bool = True
    monitor: bool = True
    monitoring_mode: str = "ping"
    snmp_profile: str = "generic_managed_switch"
    snmp_source: str = ""
    snmp_status: str = "not_verified"
    capabilities: list[str] = []
    ports: int = 0
    # Physical ports on an unmanaged switch are declarative only. They are
    # intentionally separate from `ports`, which is the managed/SNMP count.
    physical_ports: int = 0
    physical_port_labels: dict[str, str] = Field(default_factory=dict)
    notes: str = ""

class TopologyNodeConfigurationRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    vendor: str | None = Field(default=None, max_length=120)
    location: str | None = Field(default=None, max_length=160)
    physical_ports: int | None = Field(default=None, ge=0, le=256)
    physical_port_labels: dict[str, str] | None = None

class TopologyLink(BaseModel):
    id: str
    from_node: str
    from_port: int | None = None
    to_node: str
    to_port: int | None = None
    enabled: bool = True

class TopologyPortAssignment(BaseModel):
    node_id: str
    port: int
    label: str = ""
    device_id: str | None = None
    assignment_source: str = "unknown"
    enabled: bool = True
    role: str = "access"
    monitor_link: bool = False
    alert_errors: bool = False
    alert_discards: bool = False
    error_threshold: int = 1
    discard_threshold: int = 1
    expected_up: bool = False
    downstream_node_id: str | None = None
    upstream_node_id: str | None = None
    # A SPAN destination is an observation interface, not a device binding.
    sensor_target_device_id: str | None = None
    sensor_host_node_id: str | None = None

class PortConfigurationRequest(BaseModel):
    label: str = ""
    device_id: str | None = None
    assignment_source: str | None = None
    passive_device_ids: list[str] | None = None
    enabled: bool = True
    role: str = "access"
    monitor_link: bool = False
    alert_errors: bool = False
    alert_discards: bool = False
    error_threshold: int = 1
    discard_threshold: int = 1
    expected_up: bool = False
    downstream_node_id: str | None = None
    upstream_node_id: str | None = None
    sensor_target_device_id: str | None = None
    sensor_host_node_id: str | None = None

class TopologyWirelessAssignment(BaseModel):
    device_id: str
    parent_node_id: str
    assignment_source: str = "unknown"

class TopologyPassiveAssignment(BaseModel):
    device_id: str
    parent_node_id: str
    parent_port: int | None = None
    assignment_source: str = "unknown"

class TopologyRequest(BaseModel):
    version: int = 1
    nodes: list[TopologyNode]
    links: list[TopologyLink]
    port_assignments: list[TopologyPortAssignment] = []
    wireless_assignments: list[TopologyWirelessAssignment] = []
    passive_assignments: list[TopologyPassiveAssignment] = []

class NotificationChannelSettings(BaseModel):
    enabled: bool = True
    devices: bool = True
    services: bool = True
    critical: bool = True
    recovery: bool = True
    info: bool = True

class NotificationSettingsRequest(BaseModel):
    telegram: NotificationChannelSettings
    fcm: NotificationChannelSettings

class QuietModeRequest(BaseModel):
    enabled: bool

class EventReadRequest(BaseModel):
    reader_id: str = Field(default="owner", min_length=1, max_length=64)

class EventAcknowledgeRequest(BaseModel):
    reader_id: str = Field(default="owner", min_length=1, max_length=64)

class NormalModeRequest(BaseModel):
    restore_previous: bool = True

def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    temporary.replace(path)

NOTIFICATION_DEFAULTS = {
    "telegram": {
        "enabled": True,
        "devices": True,
        "services": True,
        "critical": True,
        "recovery": True,
        "info": True
    },
    "fcm": {
        "enabled": True,
        "devices": True,
        "services": True,
        "critical": True,
        "recovery": True,
        "info": True
    }
}

def notification_settings() -> dict[str, Any]:
    raw = load_json(FILES["notification_settings"], {})
    result: dict[str, Any] = {}

    for channel in ("telegram", "fcm"):
        current = raw.get(channel, {}) if isinstance(raw, dict) else {}
        if not isinstance(current, dict):
            current = {}

        result[channel] = {
            key: bool(current.get(key, default_value))
            for key, default_value in
            NOTIFICATION_DEFAULTS[channel].items()
        }

    return result

def save_notification_settings(data: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for channel in ("telegram", "fcm"):
        current = data.get(channel, {})
        normalized[channel] = {
            key: bool(current.get(key, default_value))
            for key, default_value in
            NOTIFICATION_DEFAULTS[channel].items()
        }

    normalized["updated_at"] = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )
    save_json(FILES["notification_settings"], normalized)
    return normalized

def quiet_mode() -> dict[str, Any]:
    raw = load_json(FILES["quiet_mode"], {})
    if not isinstance(raw, dict):
        raw = {}
    return {
        "enabled": bool(raw.get("enabled", False)),
        "updated_at": raw.get("updated_at"),
    }

def save_quiet_mode(enabled: bool) -> dict[str, Any]:
    data = {
        "enabled": bool(enabled),
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    save_json(FILES["quiet_mode"], data)
    return data

DEFAULT_NETWORK_TOPOLOGY = {'version': 1, 'updated_at': None, 'nodes': [{'id': 'ceccabox', 'name': 'CeccaBox', 'type': 'router', 'ip': '192.168.10.1', 'model': 'FRITZ!Box 7590', 'location': 'Casa', 'enabled': True, 'monitor': True, 'ports': 4, 'notes': ''}, {'id': 'switch-principale', 'name': 'SwitchPrincipale', 'type': 'switch', 'ip': '192.168.10.250', 'model': 'D-Link DGS-1100-08PV2 A1', 'location': 'Locale tecnico', 'enabled': True, 'monitor': True, 'ports': 8, 'notes': ''}], 'links': [{'id': 'link-ceccabox-switch-principale', 'from_node': 'ceccabox', 'from_port': 4, 'to_node': 'switch-principale', 'to_port': 4, 'enabled': True}], 'port_assignments': [{'node_id': 'switch-principale', 'port': 1, 'label': 'Libera', 'device_id': None, 'enabled': False}, {'node_id': 'switch-principale', 'port': 2, 'label': 'Camera ingresso', 'device_id': None, 'enabled': True}, {'node_id': 'switch-principale', 'port': 3, 'label': 'Camera scale', 'device_id': None, 'enabled': True}, {'node_id': 'switch-principale', 'port': 4, 'label': 'Uplink CeccaBox', 'device_id': 'ceccabox', 'enabled': True}, {'node_id': 'switch-principale', 'port': 5, 'label': 'CeccaNAS', 'device_id': 'ceccanas', 'enabled': True}, {'node_id': 'switch-principale', 'port': 6, 'label': 'Switch sala', 'device_id': None, 'enabled': True}, {'node_id': 'switch-principale', 'port': 7, 'label': 'FRITZ!Box piano 2', 'device_id': None, 'enabled': True}, {'node_id': 'switch-principale', 'port': 8, 'label': 'Libera', 'device_id': None, 'enabled': False}]}

ALLOWED_PORT_ROLES = {"access", "uplink", "downlink", "free", "ignored", "sensor"}

def normalize_port_role(value: Any) -> str:
    role = str(value or "access").strip().lower()
    if role == "unused":
        role = "free"
    return role if role in ALLOWED_PORT_ROLES else "access"

def default_port_assignment(
    node_id: str,
    port: int,
) -> dict[str, Any]:
    return {
        "node_id": node_id,
        "port": port,
        "label": f"Porta {port}",
        "device_id": None,
        "enabled": True,
        "role": "access",
        "monitor_link": False,
        "alert_errors": False,
        "alert_discards": False,
        "error_threshold": 1,
        "discard_threshold": 1,
        "expected_up": False,
        "downstream_node_id": None,
        "upstream_node_id": None,
    }

def normalize_topology_ports(
    topology: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    changed = False
    nodes = {
        str(node.get("id")): node
        for node in topology.get("nodes", [])
    }
    current_by_key = {}
    for item in topology.get("port_assignments", []):
        try:
            current_by_key[
                (str(item.get("node_id")), int(item.get("port")))
            ] = item
        except Exception:
            changed = True

    normalized = []
    for node_id, node in nodes.items():
        count = int(node.get("ports", 0) or 0)
        for port in range(1, count + 1):
            defaults = default_port_assignment(node_id, port)
            current = current_by_key.get((node_id, port))
            if current is None:
                current = defaults
                changed = True
            else:
                for key, value in defaults.items():
                    if key not in current:
                        current[key] = value
                        changed = True
            if not str(current.get("label", "")).strip():
                current["label"] = f"Porta {port}"
                changed = True
            role = normalize_port_role(current.get("role"))
            if current.get("role") != role:
                current["role"] = role
                changed = True
            if role == "sensor":
                # Porta di destinazione SPAN/mirror: non rappresenta un endpoint LAN.
                # Viene monitorato soltanto il link fisico; nessun device/nodo viene
                # associato e gli alert sui contatori restano disattivati.
                sensor_defaults = {
                    "enabled": True,
                    "monitor_link": True,
                    "expected_up": True,
                    "alert_errors": False,
                    "alert_discards": False,
                    "device_id": None,
                    "downstream_node_id": None,
                    "upstream_node_id": None,
                }
                for key, value in sensor_defaults.items():
                    if current.get(key) != value:
                        current[key] = value
                        changed = True
            normalized.append(current)

    if topology.get("port_assignments", []) != normalized:
        topology["port_assignments"] = normalized
        changed = True
    return topology, changed

def normalize_topology_profiles(
    topology: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    changed = False

    for node in topology.get("nodes", []):
        model = str(node.get("model", "")).lower()
        node_id = str(node.get("id", "")).lower()
        node_name = str(node.get("name", "")).lower()

        is_current_dlink = (
            "dgs-1100-08pv2" in model
            or node_id == "switch-principale"
            or node_name == "switchprincipale"
        )

        if is_current_dlink:
            expected = {
                "vendor": "D-Link",
                "snmp_profile": "dlink_dgs1100_08pv2_a1",
                "snmp_source": "existing_telegraf",
                "snmp_status": "verified",
                "monitoring_mode": "snmp",
                "capabilities": [
                    "reachability",
                    "port_status",
                    "port_speed",
                    "errors",
                    "discards",
                ],
            }
        else:
            current_profile = str(
                node.get("snmp_profile", "generic_managed_switch")
            )
            if current_profile in {"", "generic"}:
                current_profile = "generic_managed_switch"

            expected = {
                "snmp_profile": current_profile,
                "snmp_source": node.get("snmp_source", ""),
                "snmp_status": node.get(
                    "snmp_status",
                    "not_verified",
                ),
                "capabilities": node.get("capabilities", []),
            }

        for key, value in expected.items():
            if node.get(key) != value:
                node[key] = value
                changed = True

    return topology, changed

ASSIGNMENT_SOURCES = {"automatic", "manual", "suggested", "unknown"}


def normalize_assignment_source(value: Any) -> str:
    source = str(value or "unknown").strip().lower()
    if source not in ASSIGNMENT_SOURCES:
        raise HTTPException(status_code=400, detail="Provenienza associazione non valida")
    return source


def preserve_topology_assignment_sources(
    data: dict[str, Any], previous: dict[str, Any]
) -> dict[str, Any]:
    """Keep provenance for unchanged bindings sent by older clients."""
    old_nodes = {
        str(item.get("id")): item
        for item in previous.get("nodes", []) if isinstance(item, dict)
    }
    for node in data.get("nodes", []):
        if not isinstance(node, dict):
            continue
        old = old_nodes.get(str(node.get("id")), {})
        device_id = normalize_mac(node.get("device_id"))
        if device_id and device_id == normalize_mac(old.get("device_id")):
            if normalize_assignment_source(node.get("binding_source")) == "unknown":
                node["binding_source"] = normalize_assignment_source(old.get("binding_source"))

    old_ports = {
        (str(item.get("node_id")), int(item.get("port", 0) or 0)): item
        for item in previous.get("port_assignments", []) if isinstance(item, dict)
    }
    for item in data.get("port_assignments", []):
        if not isinstance(item, dict):
            continue
        key = (str(item.get("node_id")), int(item.get("port", 0) or 0))
        old = old_ports.get(key, {})
        same_binding = all(
            (normalize_mac(item.get("device_id")) if field == "device_id" else str(item.get(field) or ""))
            == (normalize_mac(old.get("device_id")) if field == "device_id" else str(old.get(field) or ""))
            for field in ("device_id", "downstream_node_id", "upstream_node_id")
        )
        if same_binding and normalize_assignment_source(item.get("assignment_source")) == "unknown":
            item["assignment_source"] = normalize_assignment_source(old.get("assignment_source"))

    for collection in ("wireless_assignments", "passive_assignments"):
        old_items = {
            (normalize_mac(item.get("device_id")), str(item.get("parent_node_id") or "")): item
            for item in previous.get(collection, []) if isinstance(item, dict)
        }
        for item in data.get(collection, []):
            if not isinstance(item, dict):
                continue
            key = (normalize_mac(item.get("device_id")), str(item.get("parent_node_id") or ""))
            old = old_items.get(key, {})
            if key in old_items and normalize_assignment_source(item.get("assignment_source")) == "unknown":
                item["assignment_source"] = normalize_assignment_source(old.get("assignment_source"))
    for node in data.get("nodes", []):
        if isinstance(node, dict):
            node["binding_source"] = normalize_assignment_source(node.get("binding_source"))
    for collection in ("port_assignments", "wireless_assignments", "passive_assignments"):
        for item in data.get(collection, []):
            if isinstance(item, dict):
                item["assignment_source"] = normalize_assignment_source(item.get("assignment_source"))
    return data


def network_topology() -> dict[str, Any]:
    current = load_json(FILES["network_topology"], {})
    if not isinstance(current, dict) or not current.get("nodes"):
        current = json.loads(json.dumps(DEFAULT_NETWORK_TOPOLOGY))
        current["updated_at"] = datetime.now().astimezone().isoformat(
            timespec="seconds"
        )

    current.setdefault("wireless_assignments", [])
    current.setdefault("passive_assignments", [])
    current, profile_changed = normalize_topology_profiles(current)
    current, port_changed = normalize_topology_ports(current)
    if (
        profile_changed
        or port_changed
        or not FILES["network_topology"].exists()
    ):
        save_json(FILES["network_topology"], current)

    return current


def read_topology_for_enrichment() -> dict[str, Any] | None:
    """Read topology without initializing, normalizing or writing it.

    Core inventory and readiness may enrich responses from topology, but a
    missing, malformed or unreadable file must not block or mutate discovery,
    onboarding, monitoring or persisted topology state.
    """
    try:
        value = json.loads(FILES["network_topology"].read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("nodes"), list):
            return value
    except Exception:
        pass
    return None

def require_readable_topology() -> dict[str, Any]:
    topology = read_topology_for_enrichment()
    if topology is None:
        raise HTTPException(status_code=503, detail="Topologia non disponibile; nessuna modifica applicata")
    return topology

def validate_topology(data: dict[str, Any]) -> None:
    nodes = data.get("nodes", [])
    links = data.get("links", [])
    ids = [str(node.get("id", "")).strip() for node in nodes]

    if not ids or any(not item for item in ids):
        raise HTTPException(status_code=400, detail="Ogni apparato deve avere un ID")
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=400, detail="ID apparato duplicato")

    node_ids = set(ids)
    node_map = {str(node.get('id')): node for node in nodes}
    valid_node_types = {'router', 'switch', 'access_point', 'unmanaged_switch', 'sentinel_host'}
    for node in nodes:
        node_type = str(node.get('type', '')).strip()
        if node_type not in valid_node_types:
            raise HTTPException(status_code=400, detail='Tipo apparato non valido')
        if node_type == 'unmanaged_switch':
            if bool(node.get('monitor', False)):
                raise HTTPException(status_code=400, detail='Uno switch unmanaged non puÃ² avere monitoraggio proprio')
            if str(node.get('monitoring_mode', 'disabled')) != 'disabled':
                raise HTTPException(status_code=400, detail='Uno switch unmanaged deve avere monitoraggio disabilitato')
            if int(node.get('ports', 0) or 0) != 0:
                raise HTTPException(status_code=400, detail='Le porte di uno switch unmanaged non sono modellate come porte monitorabili')
            physical_ports = int(node.get('physical_ports', 0) or 0)
            labels = node.get('physical_port_labels', {})
            if physical_ports < 0 or physical_ports > 256 or not isinstance(labels, dict):
                raise HTTPException(status_code=400, detail='Configurazione porte fisiche unmanaged non valida')
            for raw_port, label in labels.items():
                try:
                    label_port = int(raw_port)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail='Etichetta porta unmanaged con numero non valido')
                if label_port < 1 or label_port > physical_ports or not isinstance(label, str) or len(label) > 120:
                    raise HTTPException(status_code=400, detail='Etichetta fuori dal numero porte unmanaged dichiarato')
        elif int(node.get('physical_ports', 0) or 0) != 0 or node.get('physical_port_labels'):
            raise HTTPException(status_code=400, detail='Le porte fisiche unmanaged si dichiarano solo su uno switch unmanaged')
        if node_type == 'sentinel_host':
            if bool(node.get('monitor', False)):
                raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel non puÃ² monitorare sÃ© stesso come nodo ordinario')
            if str(node.get('monitoring_mode', 'disabled')) != 'disabled':
                raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel deve avere monitoraggio nodo disabilitato')
            if int(node.get('ports', 0) or 0) != 0:
                raise HTTPException(status_code=400, detail='Le porte fisiche dellâ€™Host Sentinel non sono modellate come porte SNMP')
            host_mac = normalize_mac(node.get('device_id'))
            if not host_mac:
                raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel deve essere associato a un dispositivo registrato')
            if host_mac not in authorized_hosts():
                raise HTTPException(status_code=400, detail='Il dispositivo scelto come Host Sentinel deve essere registrato')

    sentinel_hosts = [node for node in nodes if str(node.get('type')) == 'sentinel_host']
    if len(sentinel_hosts) > 1:
        raise HTTPException(status_code=400, detail='PuÃ² esistere un solo Host Sentinel')
    sentinel_host_id = str(sentinel_hosts[0].get('id')) if sentinel_hosts else None
    sentinel_host_mac = normalize_mac(sentinel_hosts[0].get('device_id')) if sentinel_hosts else None

    # Binding canonico 1:1 tra nodi infrastrutturali e dispositivi registrati.
    # Non Ã¨ una seconda dipendenza: il device rappresenta lo stesso oggetto fisico del nodo.
    infrastructure_device_seen: set[str] = set()
    for node in nodes:
        node_type = str(node.get('type') or '')
        if node_type == 'sentinel_host':
            continue
        node_device = normalize_mac(node.get('device_id'))
        if not node_device:
            continue
        if node_type not in {'router', 'switch', 'access_point'}:
            raise HTTPException(status_code=400, detail='Solo router, switch managed e access point possono essere associati a un dispositivo registrato')
        if node_device not in authorized_hosts():
            raise HTTPException(status_code=400, detail='Il dispositivo associato al nodo infrastrutturale deve essere registrato')
        if node_device in infrastructure_device_seen:
            raise HTTPException(status_code=400, detail='Lo stesso dispositivo non puÃ² rappresentare piÃ¹ nodi infrastrutturali')
        infrastructure_device_seen.add(node_device)

    parents: dict[str, str] = {}
    used_parent_ports: set[tuple[str, int]] = set()
    structural_links: dict[str, tuple[str, int]] = {}
    for link in links:
        if not link.get("enabled", True):
            continue
        source = str(link.get("from_node", ""))
        target = str(link.get("to_node", ""))
        if source not in node_ids or target not in node_ids:
            raise HTTPException(
                status_code=400,
                detail="Collegamento riferito a un apparato inesistente",
            )
        if source == target:
            raise HTTPException(status_code=400, detail="Collegamento circolare")
        if target in parents:
            raise HTTPException(
                status_code=400,
                detail="Un apparato puÃ² avere un solo collegamento a monte",
            )
        parents[target] = source

        source_type = str(node_map[source].get('type') or '')
        target_type = str(node_map[target].get('type') or '')
        if target_type == 'sentinel_host':
            raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel Ã¨ la radice e non puÃ² avere un apparato a monte')

        from_port = link.get('from_port')
        to_port = link.get('to_port')

        if source_type == 'sentinel_host':
            if from_port is not None:
                raise HTTPException(status_code=400, detail='La radice Sentinel non usa una porta managed a monte')
            if to_port is None:
                raise HTTPException(status_code=400, detail='Specificare la porta principale Sentinel sul primo apparato managed')
            to_port = int(to_port)
            target_ports = int(node_map[target].get('ports', 0) or 0)
            if to_port < 1 or to_port > target_ports:
                raise HTTPException(status_code=400, detail='Porta principale Sentinel fuori intervallo')
        else:
            if from_port is not None:
                from_port = int(from_port)
                parent_ports = int(node_map[source].get('ports', 0) or 0)
                if from_port < 1 or from_port > parent_ports:
                    raise HTTPException(status_code=400, detail='Porta a monte fuori intervallo')
                key = (source, from_port)
                if key in used_parent_ports:
                    raise HTTPException(status_code=400, detail='La stessa porta a monte collega piÃ¹ apparati')
                used_parent_ports.add(key)
                structural_links[target] = key
            if to_port is not None:
                to_port = int(to_port)
                target_ports = int(node_map[target].get('ports', 0) or 0)
                if to_port < 1 or to_port > target_ports:
                    raise HTTPException(status_code=400, detail='Porta a valle fuori intervallo')

    if sentinel_host_id and sentinel_host_id in parents:
        raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel non puÃ² avere un collegamento a monte')

    for node_id in node_ids:
        visited: set[str] = set()
        current = node_id
        while current in parents:
            if current in visited:
                raise HTTPException(
                    status_code=400,
                    detail="La topologia contiene un ciclo",
                )
            visited.add(current)
            current = parents[current]

    supported_profiles = {
        item["id"] for item in SUPPORTED_SNMP_PROFILES
    }

    valid_port_roles = {
        "access",
        "free",
        "ignored",
        "uplink",
        "downlink",
        "sensor",
    }
    sensor_targets: set[str] = set()
    for assignment in data.get("port_assignments", []):
        node_id = str(assignment.get("node_id", ""))
        port = int(assignment.get("port", 0) or 0)
        node = next(
            (
                item for item in nodes
                if str(item.get("id")) == node_id
            ),
            None,
        )
        if node is None:
            raise HTTPException(
                status_code=400,
                detail="Porta riferita a un apparato inesistente",
            )
        if port < 1 or port > int(node.get("ports", 0) or 0):
            raise HTTPException(
                status_code=400,
                detail="Numero porta fuori intervallo",
            )
        if str(assignment.get("role", "access")) not in valid_port_roles:
            raise HTTPException(
                status_code=400,
                detail="Ruolo porta non valido",
            )
        role = normalize_port_role(assignment.get("role"))
        sensor_target = normalize_mac(assignment.get("sensor_target_device_id"))
        sensor_host = str(assignment.get("sensor_host_node_id") or "").strip()
        if bool(sensor_target) != bool(sensor_host):
            raise HTTPException(status_code=400, detail="Il collegamento SPAN richiede sia l'interfaccia sensore sia l'Host Sentinel")
        if sensor_target or sensor_host:
            if role != "sensor":
                raise HTTPException(status_code=400, detail="La destinazione SPAN Ã¨ ammessa solo su una porta sensor")
            if sensor_target not in authorized_hosts():
                raise HTTPException(status_code=400, detail="L'interfaccia Security Sensor deve essere un dispositivo registrato")
            if sensor_host not in node_ids or str(node_map[sensor_host].get("type")) != "sentinel_host":
                raise HTTPException(status_code=400, detail="La destinazione SPAN deve appartenere all'Host Sentinel")
            if sensor_target in sensor_targets:
                raise HTTPException(status_code=409, detail="L'interfaccia Security Sensor Ã¨ giÃ  collegata a un'altra porta SPAN")
            sensor_targets.add(sensor_target)
        if int(assignment.get("error_threshold", 1) or 1) < 1:
            raise HTTPException(
                status_code=400,
                detail="Soglia errori non valida",
            )
        if int(assignment.get("discard_threshold", 1) or 1) < 1:
            raise HTTPException(
                status_code=400,
                detail="Soglia discards non valida",
            )

    downstream_seen: set[str] = set()
    direct_device_seen: set[str] = set()
    assignment_by_port: dict[tuple[str, int], dict[str, Any]] = {}
    for assignment in data.get('port_assignments', []):
        node_id = str(assignment.get('node_id', ''))
        port = int(assignment.get('port', 0) or 0)
        assignment_by_port[(node_id, port)] = assignment
        downstream = str(assignment.get('downstream_node_id') or '').strip()
        upstream = str(assignment.get('upstream_node_id') or '').strip()
        device_id = normalize_mac(assignment.get('device_id'))
        if normalize_port_role(assignment.get("role")) == "sensor" and any((device_id, downstream, upstream)):
            raise HTTPException(status_code=400, detail="Una porta sensor non puÃ² avere associazioni LAN o strutturali ordinarie")
        if normalize_port_role(assignment.get("role")) == "sensor" and (assignment.get("alert_errors") or assignment.get("alert_discards")):
            raise HTTPException(status_code=400, detail="Una porta sensor non ammette alert ordinari sui contatori")
        if sum(bool(value) for value in (downstream, upstream, device_id)) > 1:
            raise HTTPException(status_code=400, detail='Una porta puÃ² avere una sola relazione strutturale')
        if upstream:
            if not sentinel_host_id or upstream != sentinel_host_id:
                raise HTTPException(status_code=400, detail='La porta upstream puÃ² riferirsi solo allâ€™Host Sentinel')
            if str(assignment.get('role', 'access')) != 'uplink':
                raise HTTPException(status_code=400, detail='La porta principale Sentinel deve avere ruolo uplink')
        if device_id:
            if device_id in direct_device_seen:
                raise HTTPException(status_code=400, detail='Dispositivo diretto assegnato a piÃ¹ porte')
            direct_device_seen.add(device_id)
        if downstream:
            if downstream not in node_ids:
                raise HTTPException(status_code=400, detail='Apparato a valle inesistente')
            if downstream == node_id:
                raise HTTPException(status_code=400, detail='Una porta non puÃ² puntare al proprio apparato')
            if downstream in downstream_seen:
                raise HTTPException(status_code=400, detail='Apparato a valle assegnato a piÃ¹ porte')
            downstream_seen.add(downstream)
            if device_id:
                raise HTTPException(status_code=400, detail='Una porta strutturale non puÃ² avere anche un dispositivo diretto')
            expected = structural_links.get(downstream)
            if expected != (node_id, port):
                raise HTTPException(status_code=400, detail='Dipendenza porta/apparato non coerente con il collegamento topologico')

    for downstream, key in structural_links.items():
        assignment = assignment_by_port.get(key)
        if assignment is None or str(assignment.get('downstream_node_id') or '').strip() != downstream:
            raise HTTPException(status_code=400, detail='Collegamento strutturale privo della corrispondente assegnazione di porta')

    # Coerenza speciale della radice di osservazione: il primo apparato managed
    # usa una propria porta fisica come "porta principale Sentinel".
    if sentinel_host_id:
        root_links = [
            link for link in links
            if link.get('enabled', True)
            and str(link.get('from_node') or '') == sentinel_host_id
        ]
        if len(root_links) > 1:
            raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel puÃ² avere un solo primo apparato managed')
        if root_links:
            root_link = root_links[0]
            child_id = str(root_link.get('to_node') or '')
            child_port = int(root_link.get('to_port') or 0)
            assignment = assignment_by_port.get((child_id, child_port))
            if assignment is None:
                raise HTTPException(status_code=400, detail='Manca la configurazione della porta principale Sentinel')
            if str(assignment.get('upstream_node_id') or '') != sentinel_host_id:
                raise HTTPException(status_code=400, detail='La porta principale Sentinel non coincide con il collegamento della radice')

    seen_wireless_devices: set[str] = set()
    if sentinel_host_mac:
        if sentinel_host_mac in direct_device_seen or sentinel_host_mac in infrastructure_device_seen:
            raise HTTPException(status_code=400, detail='Lâ€™Host Sentinel non puÃ² avere una seconda dipendenza topologica')
        direct_device_seen.add(sentinel_host_mac)
    for node_device in infrastructure_device_seen:
        if node_device in direct_device_seen:
            raise HTTPException(status_code=400, detail='Un dispositivo che rappresenta un nodo infrastrutturale non puÃ² essere anche collegato direttamente a una porta')
        direct_device_seen.add(node_device)

    for assignment in data.get("wireless_assignments", []):
        device_id = normalize_mac(assignment.get("device_id"))
        parent_node_id = str(assignment.get("parent_node_id", "")).strip()
        if not device_id:
            raise HTTPException(status_code=400, detail="Dispositivo Wi-Fi non valido")
        if device_id in seen_wireless_devices:
            raise HTTPException(status_code=400, detail="Dispositivo Wi-Fi duplicato")
        if device_id in direct_device_seen:
            raise HTTPException(status_code=400, detail="Un dispositivo non puÃ² essere contemporaneamente cablato diretto e Wi-Fi")
        seen_wireless_devices.add(device_id)
        if parent_node_id not in node_ids:
            raise HTTPException(status_code=400, detail="Nodo Wi-Fi padre inesistente")

    seen_passive_devices: set[str] = set()
    seen_passive_ports: set[tuple[str, int]] = set()
    direct_devices = direct_device_seen
    for assignment in data.get("passive_assignments", []):
        device_id = normalize_mac(assignment.get("device_id"))
        parent_node_id = str(assignment.get("parent_node_id", "")).strip()
        if not device_id:
            raise HTTPException(status_code=400, detail="Dispositivo su segmento passivo non valido")
        if device_id in seen_passive_devices:
            raise HTTPException(status_code=400, detail="Dispositivo duplicato sul segmento passivo")
        if device_id in seen_wireless_devices or device_id in direct_devices:
            raise HTTPException(status_code=400, detail="Un dispositivo non puÃ² avere piÃ¹ dipendenze topologiche")
        seen_passive_devices.add(device_id)
        parent = node_map.get(parent_node_id)
        if parent is None or str(parent.get("type")) != "unmanaged_switch":
            raise HTTPException(status_code=400, detail="Il segmento passivo deve essere uno switch unmanaged")
        raw_port = assignment.get("parent_port")
        if raw_port not in (None, ""):
            try:
                parent_port = int(raw_port)
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="Porta unmanaged non valida")
            physical_ports = int(parent.get("physical_ports", 0) or 0)
            if parent_port < 1 or parent_port > physical_ports:
                raise HTTPException(status_code=400, detail="Porta fisica unmanaged fuori dall'intervallo dichiarato")
            key = (parent_node_id, parent_port)
            if key in seen_passive_ports:
                raise HTTPException(status_code=409, detail="Porta fisica unmanaged giÃ  assegnata")
            seen_passive_ports.add(key)

    conflicting_sensor_target = sensor_targets.intersection(
        direct_device_seen | infrastructure_device_seen | seen_wireless_devices | seen_passive_devices
    )
    if conflicting_sensor_target:
        raise HTTPException(status_code=409, detail="Un'interfaccia Security Sensor non puÃ² essere anche un attachment o una dipendenza LAN/Wi-Fi")

    for node in nodes:
        ports = int(node.get("ports", 0) or 0)
        if ports < 0 or ports > 256:
            raise HTTPException(
                status_code=400,
                detail="Numero porte non valido",
            )

        mode = str(node.get("monitoring_mode", "ping"))
        if mode not in {"disabled", "ping", "snmp"}:
            raise HTTPException(
                status_code=400,
                detail="ModalitÃ  di monitoraggio non valida",
            )

        profile = str(
            node.get("snmp_profile", "generic_managed_switch")
        )
        if profile not in supported_profiles:
            raise HTTPException(
                status_code=400,
                detail="Profilo SNMP non supportato",
            )

        if mode == "snmp" and not str(node.get("ip", "")).strip():
            raise HTTPException(
                status_code=400,
                detail="Indirizzo IP richiesto per il monitoraggio SNMP",
            )

def save_network_topology(data: dict[str, Any]) -> dict[str, Any]:
    data, _ = normalize_topology_profiles(data)
    data, _ = normalize_topology_ports(data)
    validate_topology(data)
    for node in data.get("nodes", []):
        normalize_assignment_source(node.get("binding_source"))
    for collection in ("port_assignments", "wireless_assignments", "passive_assignments"):
        for item in data.get(collection, []):
            normalize_assignment_source(item.get("assignment_source"))
    previous = network_topology()
    data = preserve_topology_assignment_sources(data, previous)
    history = load_json(FILES["network_topology_history"], [])
    if not isinstance(history, list):
        history = []
    history.append(previous)
    history = history[-20:]
    save_json(FILES["network_topology_history"], history)

    data["version"] = int(previous.get("version", 0)) + 1
    data["updated_at"] = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )
    save_json(FILES["network_topology"], data)
    return data

def save_authorized(items: dict[str, dict[str, Any]]) -> None:
    save_json(
        FILES["authorized"],
        {
            "authorized_hosts": items,
            "_comment": "Gestito da Network Sentinel API v5.1",
        },
    )

def mode_data() -> dict[str, Any]:
    data = load_json(FILES["mode"], {})
    if not isinstance(data, dict):
        data = {}
    return {
        "mode": str(data.get("mode", "normal")),
        "changed_at": data.get("changed_at"),
    }

def emergency_active() -> bool:
    return mode_data()["mode"] == "emergency"

def append_action(
    action: str,
    *,
    mac: str | None = None,
    ip: str | None = None,
    result: str = "completed",
    details: dict[str, Any] | None = None,
) -> None:
    data = load_json(FILES["actions"], {"actions": []})
    rows = data.get("actions", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        rows = []

    rows.append({
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "action": action,
        "mac": mac,
        "ip": ip,
        "result": result,
        "details": details or {},
    })

    save_json(FILES["actions"], {"actions": rows[-200:]})

    EVENT_STORE.record(
        event_type=f"user_action.{action}",
        severity="INFO" if result == "completed" else "ATTENZIONE",
        source="sentinel_api",
        entity_type="device" if mac else "system",
        entity_id=mac or ip,
        previous_state=None,
        new_state=result.upper(),
        lifecycle_status="instant",
        correlation_key=f"action:{action}:{mac or ip or 'system'}",
        notification_policy="silent",
        details={
            "ip": ip,
            "result": result,
            **(details or {}),
        },
    )

def live_wan_status(ip: str) -> bool:
    try:
        result = fritz().call_action(
            "X_AVM-DE_HostFilter1",
            "GetWANAccessByIP",
            NewIPv4Address=ip,
        )
        return bool(result.get("NewDisallow"))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Verifica accesso Internet non riuscita: {exc}",
        ) from exc

def set_wan_access(ip: str, blocked: bool) -> bool:
    try:
        connection = fritz()
        connection.call_action(
            "X_AVM-DE_HostFilter1",
            "DisallowWANAccessByIP",
            NewIPv4Address=ip,
            NewDisallow=bool(blocked),
        )

        import time
        for _ in range(6):
            time.sleep(1)
            result = connection.call_action(
                "X_AVM-DE_HostFilter1",
                "GetWANAccessByIP",
                NewIPv4Address=ip,
            )
            if bool(result.get("NewDisallow")) == bool(blocked):
                return True
        return False
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Modifica accesso Internet non riuscita: {exc}",
        ) from exc

def state_for_mac(mac: str) -> dict[str, Any]:
    state = device_states().get(mac)
    if state is None:
        raise HTTPException(status_code=404, detail="Dispositivo non trovato")
    return state

def valid_ipv4_from_state(state: dict[str, Any]) -> str:
    ip = str(state.get("ip") or "").strip()
    if not ip or ip in {"none", "unknown"}:
        raise HTTPException(
            status_code=409,
            detail="IPv4 non disponibile per questo dispositivo",
        )
    return ip

def load_json(path: Path, default: Any) -> Any:
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default

def normalize_mac(value: Any) -> str:
    return str(value or "").upper().replace("-", ":").strip()

def authorized_hosts() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["authorized"], {})
    raw = data.get("authorized_hosts", {}) if isinstance(data, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    for mac, details in raw.items():
        if not isinstance(details, dict):
            details = {}
        result[normalize_mac(mac)] = details
    return result

def discovery_decisions() -> dict[str, dict[str, Any]]:
    raw = load_json(FILES["discovery_decisions"], {"devices": {}})
    devices = raw.get("devices", {}) if isinstance(raw, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    if isinstance(devices, dict):
        for mac, details in devices.items():
            normalized = normalize_mac(mac)
            if normalized and isinstance(details, dict):
                result[normalized] = details
    return result

def save_discovery_decisions(items: dict[str, dict[str, Any]]) -> None:
    save_json(FILES["discovery_decisions"], {"devices": items})

def clear_discovery_decision(mac: str) -> None:
    items = discovery_decisions()
    if mac in items:
        items.pop(mac, None)
        save_discovery_decisions(items)

def device_states() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["states"], [])
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(data, list):
        return result
    for row in data:
        if not isinstance(row, dict):
            continue
        mac = normalize_mac(row.get("mac"))
        if mac:
            result[mac] = row
    return result

def reachability_states() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["reachability"], {"devices": {}})
    raw = data.get("devices", {}) if isinstance(data, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(raw, dict):
        return result
    for mac, details in raw.items():
        if isinstance(details, dict):
            result[normalize_mac(mac)] = details
    return result

def reachability_for(mac: str, state: dict[str, Any]) -> dict[str, Any]:
    item = reachability_states().get(mac)
    if isinstance(item, dict):
        return item
    # Fase di avvio: il motore ping non ha ancora prodotto il primo ciclo.
    return {
        "ping_reachable": None,
        "latency_ms": None,
        "fritz_active": bool(state.get("active")),
        "final_status": "PENDING",
        "discordant": False,
        "checked_at": None,
    }

def conflict_macs() -> set[str]:
    data = load_json(FILES["conflicts"], {"conflicts": {}})
    result: set[str] = set()
    if not isinstance(data, dict):
        return result

    conflicts = data.get("conflicts", {})
    if not isinstance(conflicts, dict):
        return result

    for item in conflicts.values():
        if isinstance(item, dict):
            mac = normalize_mac(item.get("mac"))
            if mac:
                result.add(mac)
    return result

def is_synthetic_mac(mac: str) -> bool:
    return mac.startswith("FA:CE:")

def bulk_internet_states(
    states: dict[str, dict[str, Any]],
) -> dict[str, bool | None]:
    # SAFE recovery:
    # il controllo massivo TR-064 non deve bloccare /devices e /summary.
    # In assenza di una risposta WAN affidabile il dato resta Non verificabile.
    now = monotonic()
    values: dict[str, bool | None] = {mac: None for mac in states}
    INTERNET_STATE_CACHE["updated_at"] = now
    INTERNET_STATE_CACHE["values"] = values
    return values

def load_fcm_tokens() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["fcm_tokens"], {"tokens": {}})
    tokens = data.get("tokens", {}) if isinstance(data, dict) else {}
    return tokens if isinstance(tokens, dict) else {}

def save_fcm_token(
    token: str,
    platform: str,
    device_name: str,
) -> dict[str, Any]:
    clean_token = token.strip()
    if not clean_token:
        raise HTTPException(status_code=400, detail="Token FCM mancante")

    tokens = load_fcm_tokens()
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    current = tokens.get(clean_token, {})
    if not isinstance(current, dict):
        current = {}

    current.update(
        {
            "token": clean_token,
            "platform": platform.strip() or "android",
            "device_name": device_name.strip()
            or "Network Sentinel Android",
            "enabled": True,
            "updated_at": now,
            "created_at": current.get("created_at") or now,
        }
    )
    tokens[clean_token] = current
    save_json(FILES["fcm_tokens"], {"tokens": tokens})
    return current

def state_notification_policies() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["state_notifications"], {"devices": {}})
    devices = data.get("devices", {}) if isinstance(data, dict) else {}
    result: dict[str, dict[str, Any]] = {}
    valid_impacts = {"none", "info", "warning", "critical"}

    if not isinstance(devices, dict):
        return result

    for mac, details in devices.items():
        normalized = normalize_mac(mac)
        if not normalized:
            continue
        if not isinstance(details, dict):
            details = {}
        impact = str(details.get("impact", "none")).strip().lower()
        if impact not in valid_impacts:
            impact = "none"
        result[normalized] = {
            "enabled": bool(details.get("enabled", True)),
            "impact": impact,
        }
    return result

def state_notification_preferences() -> dict[str, bool]:
    return {mac: bool(item.get("enabled", True)) for mac, item in state_notification_policies().items()}

def save_state_notification_preference(mac: str, enabled: bool, impact: str | None = None) -> None:
    data = load_json(FILES["state_notifications"], {"devices": {}})
    devices = data.get("devices", {}) if isinstance(data, dict) else {}
    if not isinstance(devices, dict):
        devices = {}

    current = devices.get(mac, {})
    if not isinstance(current, dict):
        current = {}

    current["enabled"] = bool(enabled)
    if impact is not None:
        wanted_impact = str(impact).strip().lower()
        if wanted_impact not in {"none", "info", "warning", "critical"}:
            raise HTTPException(status_code=400, detail="Impatto dispositivo non valido")
        current["impact"] = wanted_impact
    else:
        current.setdefault("impact", "none")
    current["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    devices[mac] = current
    save_json(FILES["state_notifications"], {"devices": devices})

def device_attachment(mac: str, topology: dict[str, Any] | None = None) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    if topology is None:
        topology = read_topology_for_enrichment() or {"nodes": [], "links": [], "port_assignments": [], "wireless_assignments": [], "passive_assignments": []}
    host_node = next(
        (
            node for node in topology.get("nodes", [])
            if str(node.get("type") or "") == "sentinel_host"
            and normalize_mac(node.get("device_id")) == wanted
        ),
        None,
    )
    if host_node is not None:
        return {
            "attachment_type": "sentinel_host",
            "parent_node_id": None,
            "parent_node_name": None,
            "parent_port": None,
            "sentinel_host_node_id": str(host_node.get("id") or ""),
        }
    infrastructure_node = next(
        (
            node for node in topology.get("nodes", [])
            if str(node.get("type") or "") in {"router", "switch", "access_point"}
            and normalize_mac(node.get("device_id")) == wanted
        ),
        None,
    )
    if infrastructure_node is not None:
        node_id = str(infrastructure_node.get("id") or "")
        return {
            "attachment_type": "infrastructure",
            "parent_node_id": node_id,
            "parent_node_name": str(infrastructure_node.get("name") or node_id),
            "parent_port": None,
            "assignment_source": normalize_assignment_source(infrastructure_node.get("binding_source")),
            "represented_node_id": node_id,
            "represented_node_type": str(infrastructure_node.get("type") or ""),
        }
    nodes = {str(item.get("id")): item for item in topology.get("nodes", [])}
    for assignment in topology.get("port_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            node_id = str(assignment.get("node_id") or "")
            return {
                "attachment_type": "wired",
                "parent_node_id": node_id,
                "parent_node_name": str(nodes.get(node_id, {}).get("name") or node_id),
                "parent_port": int(assignment.get("port", 0) or 0),
                "assignment_source": normalize_assignment_source(assignment.get("assignment_source")),
            }
    for assignment in topology.get("wireless_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            node_id = str(assignment.get("parent_node_id") or "")
            return {
                "attachment_type": "wifi",
                "parent_node_id": node_id,
                "parent_node_name": str(nodes.get(node_id, {}).get("name") or node_id),
                "parent_port": None,
                "assignment_source": normalize_assignment_source(assignment.get("assignment_source")),
            }
    for assignment in topology.get("passive_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            node_id = str(assignment.get("parent_node_id") or "")
            return {
                "attachment_type": "passive",
                "parent_node_id": node_id,
                "parent_node_name": str(nodes.get(node_id, {}).get("name") or node_id),
                "parent_port": int(assignment.get("parent_port")) if assignment.get("parent_port") not in (None, "") else None,
                "assignment_source": normalize_assignment_source(assignment.get("assignment_source")),
            }
    return {"attachment_type": "none", "parent_node_id": None, "parent_node_name": None, "parent_port": None, "assignment_source": "unknown"}

def apply_device_attachment(topology: dict[str, Any], mac: str, attachment_type: str, parent_node_id: str | None, parent_port: int | None, assignment_source: str = "manual") -> dict[str, Any]:
    # Validate/apply on a private candidate. A rejected association must never
    # clear a previously valid binding in the caller's in-memory topology.
    topology = copy.deepcopy(topology)
    wanted = normalize_mac(mac)
    kind = str(attachment_type or "none").strip().lower()
    source = normalize_assignment_source(assignment_source)
    if kind not in {"none", "wired", "wifi", "passive", "infrastructure"}:
        raise HTTPException(status_code=400, detail="Tipo collegamento non valido")

    if kind != "none" and any(
        normalize_mac(item.get("sensor_target_device_id")) == wanted
        for item in topology.get("port_assignments", [])
    ):
        raise HTTPException(status_code=409, detail="L'interfaccia Ã¨ dichiarata come endpoint Security Sensor passivo e non puÃ² ricevere un attachment LAN/Wi-Fi")

    nodes = {str(item.get("id")): item for item in topology.get("nodes", [])}
    if kind != "none":
        parent = str(parent_node_id or "").strip()
        if parent not in nodes:
            raise HTTPException(status_code=400, detail="Apparato padre non valido")
    else:
        parent = ""

    for node in topology.get("nodes", []):
        if str(node.get("type") or "") != "sentinel_host" and normalize_mac(node.get("device_id")) == wanted:
            node["device_id"] = None
            node["binding_source"] = "unknown"
    for assignment in topology.get("port_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            assignment["device_id"] = None
            assignment["assignment_source"] = "unknown"
    topology["wireless_assignments"] = [
        item for item in topology.get("wireless_assignments", [])
        if normalize_mac(item.get("device_id")) != wanted
    ]
    topology["passive_assignments"] = [
        item for item in topology.get("passive_assignments", [])
        if normalize_mac(item.get("device_id")) != wanted
    ]

    if kind == "infrastructure":
        target_node = nodes[parent]
        if str(target_node.get("type") or "") not in {"router", "switch", "access_point"}:
            raise HTTPException(status_code=400, detail="Il dispositivo puÃ² rappresentare solo un router, switch managed o access point")
        existing_device = normalize_mac(target_node.get("device_id"))
        if existing_device and existing_device != wanted:
            raise HTTPException(status_code=409, detail="Il nodo infrastrutturale Ã¨ giÃ  associato a un altro dispositivo")
        target_node["device_id"] = wanted
        target_node["binding_source"] = source
    elif kind == "wired":
        if parent_port is None:
            raise HTTPException(status_code=400, detail="Porta padre richiesta")
        port = int(parent_port)
        parent_node = nodes[parent]
        if str(parent_node.get("type")) == "unmanaged_switch":
            raise HTTPException(status_code=400, detail="Per uno switch unmanaged usa il collegamento tramite segmento passivo")
        if port < 1 or port > int(parent_node.get("ports", 0) or 0):
            raise HTTPException(status_code=400, detail="Porta padre non valida")
        assignments = topology.setdefault("port_assignments", [])
        target = next((item for item in assignments if str(item.get("node_id")) == parent and int(item.get("port", 0) or 0) == port), None)
        if target is None:
            target = default_port_assignment(parent, port)
            assignments.append(target)
        if normalize_port_role(target.get("role")) != "access":
            raise HTTPException(status_code=409, detail="Il dispositivo puÃ² essere associato solo a una porta access disponibile")
        existing_device = normalize_mac(target.get("device_id"))
        if existing_device and existing_device != wanted:
            raise HTTPException(status_code=409, detail="La porta Ã¨ giÃ  associata a un altro dispositivo")
        if target.get("downstream_node_id"):
            raise HTTPException(status_code=409, detail="La porta Ã¨ giÃ  usata come collegamento verso un apparato a valle")
        target["device_id"] = wanted
        target["assignment_source"] = source
    elif kind == "wifi":
        if str(nodes[parent].get("type")) not in {"router", "access_point"}:
            raise HTTPException(status_code=400, detail="Il padre Wi-Fi deve essere un router o access point")
        topology.setdefault("wireless_assignments", []).append({"device_id": wanted, "parent_node_id": parent, "assignment_source": source})
    elif kind == "passive":
        parent_node = nodes[parent]
        if str(parent_node.get("type")) != "unmanaged_switch":
            raise HTTPException(status_code=400, detail="Il padre deve essere uno switch unmanaged")
        if parent_port is not None:
            port = int(parent_port)
            if port < 1 or port > int(parent_node.get("physical_ports", 0) or 0):
                raise HTTPException(status_code=400, detail="Porta fisica unmanaged fuori dall'intervallo dichiarato")
            if any(
                str(item.get("parent_node_id") or "") == parent
                and item.get("parent_port") not in (None, "")
                and int(item.get("parent_port")) == port
                for item in topology.get("passive_assignments", [])
            ):
                raise HTTPException(status_code=409, detail="Porta fisica unmanaged gia' assegnata")
        topology.setdefault("passive_assignments", []).append({"device_id": wanted, "parent_node_id": parent, "parent_port": parent_port, "assignment_source": source})

    return topology

def merged_devices() -> list[dict[str, Any]]:
    auth = authorized_hosts()
    states = device_states()
    pending_raw = load_json(FILES["pending"], [])
    pending_map: dict[str, dict[str, Any]] = {}
    if isinstance(pending_raw, list):
        for row in pending_raw:
            if not isinstance(row, dict):
                continue
            pending_mac = normalize_mac(row.get("mac"))
            if pending_mac:
                pending_map[pending_mac] = row
    conflicts = conflict_macs()
    wol_data = load_json(FILES["wol"], {"devices": {}})
    wol = wol_data.get("devices", {}) if isinstance(wol_data, dict) else {}
    # I pending devono essere una superficie API/UI di prima classe: la loro
    # presenza nel FRITZ collector non implica una collocazione topologica.
    all_macs = set(auth) | set(states) | set(pending_map)
    internet_states = bulk_internet_states(states)
    notification_preferences = state_notification_preferences()
    notification_policies = state_notification_policies()
    topology = read_topology_for_enrichment()
    topology_available = topology is not None
    if topology is None:
        topology = {"nodes": [], "links": [], "port_assignments": [], "wireless_assignments": [], "passive_assignments": []}
    decisions = discovery_decisions()
    # V2 Alpha3: una decisione IGNORED e' uno stato persistente di onboarding.
    # Deve restare consultabile anche se il record non e' piu' presente nel
    # pending corrente o nello stato FRITZ. Nessuna topologia viene dedotta.
    all_macs |= set(decisions)
    sentinel_host_node = next(
        (
            node for node in topology.get("nodes", [])
            if str(node.get("type") or "") == "sentinel_host"
        ),
        None,
    )
    sentinel_host_mac = normalize_mac(
        sentinel_host_node.get("device_id") if sentinel_host_node else None
    )

    # Mappa degli IPv4 correnti appartenenti a dispositivi registrati.
    # Serve a escludere subito dall'inventario eventuali record secondari
    # che il FRITZ!Box presenta con lo stesso IP e un MAC differente,
    # anche prima che siano entrati nello storico ip_conflicts.json.
    registered_ip_owner: dict[str, str] = {}
    for registered_mac in auth:
        state = states.get(registered_mac, {})
        ip = str(state.get("ip") or "").strip()
        if ip and ip not in {"none", "unknown"}:
            registered_ip_owner[ip] = registered_mac

    result = []
    for mac in all_macs:
        state = dict(pending_map.get(mac, {}))
        state.update(states.get(mac, {}))
        ip = str(state.get("ip") or "").strip()
        duplicate_registered_ip = (
            mac not in auth
            and ip in registered_ip_owner
            and registered_ip_owner[ip] != mac
        )

        # I record sintetici, i conflitti giÃ  storicizzati e i duplicati IP
        # correnti restano consultabili negli endpoint evento, ma non entrano
        # nell'inventario principale dell'app.
        if is_synthetic_mac(mac) or duplicate_registered_ip:
            continue

        auth_item = auth.get(mac, {})
        nickname = str(auth_item.get("nickname", "")).strip()
        hostname = str(state.get("hostname", "")).strip()
        verified = reachability_for(mac, state)
        ping_reachable = verified.get("ping_reachable")
        result.append({
            "mac": mac,
            "name": nickname or hostname or mac,
            "nickname": nickname or None,
            "category": auth_item.get("category", "other"),
            "hostname": hostname or None,
            "ip": state.get("ip"),
            "interface": state.get("interface"),
            "online": ping_reachable is True,
            "ping_reachable": ping_reachable,
            "latency_ms": verified.get("latency_ms"),
            "fritz_active": bool(verified.get("fritz_active", state.get("active"))),
            "final_status": str(verified.get("final_status", "PENDING")),
            "discordant": bool(verified.get("discordant", False)),
            "last_reachability_check": verified.get("checked_at"),
            "registered": mac in auth,
            "discovery_status": (
                "registered" if mac in auth else
                "ignored" if str(decisions.get(mac, {}).get("decision", "")).lower() == "ignored" else
                "pending"
            ),
            "system_role": "sentinel_host" if mac == sentinel_host_mac else None,
            "is_sentinel_host": mac == sentinel_host_mac,
            "topology_available": topology_available,
            "is_security_sensor_endpoint": any(
                normalize_mac(assignment.get("sensor_target_device_id")) == mac
                for assignment in topology.get("port_assignments", [])
            ),
            "internet_manageable": bool(
                ip and ip not in {"none", "unknown"}
            ),
            "internet_blocked": internet_states.get(mac),
            "state_notifications_enabled": (
                notification_preferences.get(mac, True)
                if mac in auth
                else False
            ),
            "state_impact": (
                notification_policies.get(mac, {}).get("impact", "none")
                if mac in auth else "none"
            ),
            **device_attachment(mac, topology),
            "wake_on_lan": bool(
                isinstance(wol, dict)
                and isinstance(wol.get(mac), dict)
                and wol[mac].get("enabled", True)
            ),
        })

    return sorted(result, key=lambda item: str(item["name"]).lower())

@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "sentinel-api",
        "version": API_VERSION,
        "mode": "controlled-write",
    }

def _core_topology_summary() -> dict[str, Any]:
    topology = read_topology_for_enrichment()
    if topology is None:
        return {
            "complete": False,
            "topology_available": False,
            "sentinel_host_count": 0,
            "host_linked": False,
            "unassigned_devices": None,
            "incomplete_links": None,
        }
    nodes = [item for item in topology.get("nodes", []) if isinstance(item, dict)]
    links = [item for item in topology.get("links", []) if isinstance(item, dict) and item.get("enabled", True) is not False]
    roots = [item for item in nodes if str(item.get("type", "")).strip().lower() == "sentinel_host"]
    root_id = str(roots[0].get("id")) if len(roots) == 1 else None

    incomplete_links = []
    for link in links:
        if root_id and str(link.get("from_node")) == root_id:
            port_ok = link.get("to_port") is not None
        else:
            port_ok = link.get("from_port") is not None
        if not port_ok:
            incomplete_links.append(str(link.get("id") or "link"))

    registered = [item for item in merged_devices() if item.get("registered") is True]
    uncovered = []
    for item in registered:
        if item.get("is_sentinel_host") is True:
            continue
        if item.get("is_security_sensor_endpoint") is True:
            continue
        attachment = str(item.get("attachment_type") or "none").strip().lower()
        if attachment == "none":
            uncovered.append(str(item.get("mac") or item.get("name") or "device"))

    host_linked = False
    if root_id:
        host_linked = any(
            str(link.get("from_node")) == root_id and link.get("to_port") is not None
            for link in links
        )

    complete = len(roots) == 1 and host_linked and not incomplete_links and not uncovered
    return {
        "complete": complete,
        "topology_available": True,
        "sentinel_host_count": len(roots),
        "host_linked": host_linked,
        "unassigned_devices": len(uncovered),
        "incomplete_links": len(incomplete_links),
    }

@app.get("/api/v1/core-readiness", dependencies=[Depends(require_api_key)])
def core_readiness() -> dict[str, Any]:
    monitoring = _monitoring_file_snapshot()
    producer = monitoring.get("producer", {}) if isinstance(monitoring, dict) else {}
    if not isinstance(producer, dict):
        producer = {}
    notification_pipeline = monitoring.get("notification_pipeline", {}) if isinstance(monitoring, dict) else {}
    if not isinstance(notification_pipeline, dict):
        notification_pipeline = {}

    essential = system_status()
    host = sentinel_host_status()
    topology_summary = _core_topology_summary()
    attention = EVENT_STORE.attention_summary(reader_id="owner")

    event_monitor_version = str(producer.get("version") or "").strip() or None
    collector_identity = _collector_identity_snapshot()
    collector_producer = collector_identity.get("producer", {}) if isinstance(collector_identity, dict) else {}
    if not isinstance(collector_producer, dict):
        collector_producer = {}
    collector_version = str(collector_producer.get("version") or "").strip() or None
    telegram = notification_pipeline.get("telegram", {}) if isinstance(notification_pipeline.get("telegram"), dict) else {}
    android = notification_pipeline.get("android", {}) if isinstance(notification_pipeline.get("android"), dict) else {}
    pipeline_authority = str(notification_pipeline.get("authority") or "").strip() or None

    watchdog = host.get("external_watchdog", {}) if isinstance(host.get("external_watchdog"), dict) else {}
    runtime = host.get("runtime", {}) if isinstance(host.get("runtime"), dict) else {}

    essential_states = {
        key: (essential.get(key, {}) or {}).get("state")
        for key in ("internet", "dns", "monitoring", "services")
    }
    unknown_essential = [key for key, value in essential_states.items() if value == "unknown"]
    critical_essential = [key for key, value in essential_states.items() if value in {"critical", "down"}]
    warning_essential = [key for key, value in essential_states.items() if value == "warning"]

    configuration_ready = bool(
        topology_summary.get("complete")
        and watchdog.get("configured") is True
        and pipeline_authority == "event_monitor"
        and event_monitor_version
    )
    versions_authoritative = bool(event_monitor_version and collector_version)
    freeze_candidate = bool(configuration_ready and versions_authoritative)

    active_critical = int(attention.get("active_critical_total") or 0)
    active_warning = int(attention.get("active_warning_total") or 0)
    active_critical_unacknowledged = int(
        attention.get("active_critical_unacknowledged_total") or 0
    )

    # core-readiness deve riflettere anche l'attenzione autorevole giÃ 
    # calcolata dall'Event Store. Un ACK non risolve una criticitÃ :
    # finchÃ© l'incidente critico Ã¨ attivo, lo stato resta critical.
    if active_critical > 0 or critical_essential or runtime.get("state") in {"critical", "down"}:
        operational_state = "critical"
    elif unknown_essential or runtime.get("state") == "unknown":
        operational_state = "unknown"
    elif (
        active_warning > 0
        or warning_essential
        or runtime.get("state") == "warning"
        or watchdog.get("state") == "warning"
    ):
        operational_state = "warning"
    else:
        operational_state = "up"

    return {
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "configuration_ready": configuration_ready,
        "freeze_candidate": freeze_candidate,
        "operational_state": operational_state,
        "versions": {
            "api": API_VERSION,
            "event_monitor": event_monitor_version,
            "collector": collector_version,
            "collector_note": None if collector_version else "version_not_exposed_by_authoritative_source",
        },
        "topology": topology_summary,
        "notification_pipeline": {
            "authority": pipeline_authority,
            "telegram_configured": bool(telegram.get("configured", False)),
            "android_credentials_configured": bool(android.get("credentials_configured", False)),
            "android_registered_devices": int(android.get("registered_devices") or 0),
        },
        "modes": {
            "quiet": bool(quiet_mode().get("enabled", False)),
            "emergency": emergency_active(),
        },
        "essential_services": essential_states,
        "watchdog": {
            "configured": bool(watchdog.get("configured", False)),
            "reachable": watchdog.get("reachable"),
            "state": watchdog.get("state", "unknown"),
        },
        "active_attention": {
            "critical": active_critical,
            "warning": active_warning,
            "critical_unacknowledged": active_critical_unacknowledged,
        },
        "principles": {
            "notification_authority": "event_monitor",
            "missing_data_is_failure": False,
            "external_watchdog_affects_internal_alarm_state": False,
        },
    }

@app.get("/api/v1/summary", dependencies=[Depends(require_api_key)])
def summary() -> dict[str, Any]:
    devices = merged_devices()
    ordinary_devices = [
        item for item in devices
        if item.get("is_sentinel_host") is not True
    ]
    operational_devices = [
        item for item in ordinary_devices
        if item.get("registered") is True
    ]
    pending = load_json(FILES["pending"], [])
    mode = load_json(FILES["mode"], {"mode": "normal"})
    conflicts = load_json(FILES["conflicts"], {"conflicts": {}})

    conflict_count = 0
    if isinstance(conflicts, dict) and isinstance(conflicts.get("conflicts"), dict):
        conflict_count = len(conflicts["conflicts"])

    return {
        "system_mode": mode.get("mode", "normal") if isinstance(mode, dict) else "normal",
        "quiet_mode": quiet_mode(),
        "devices_total": len(ordinary_devices),
        "devices_online": sum(1 for item in operational_devices if item["online"]),
        "devices_offline": sum(1 for item in operational_devices if item["final_status"] == "OFFLINE"),
        "devices_power_saving": sum(1 for item in operational_devices if item["final_status"] == "POWER_SAVING"),
        "devices_discordant": sum(1 for item in operational_devices if item["discordant"]),
        "devices_unreachable": sum(1 for item in operational_devices if item["final_status"] == "UNREACHABLE"),
        "devices_registered": sum(1 for item in ordinary_devices if item["registered"]),
        "devices_unknown": sum(
            1 for item in ordinary_devices
            if item.get("discovery_status") == "pending"
        ),
        "devices_ignored": sum(
            1 for item in ordinary_devices
            if item.get("discovery_status") == "ignored"
        ),
        "ip_conflicts_tracked": conflict_count,
        "links": {
            "grafana": GRAFANA_URL,
            "uptime_kuma": KUMA_URL,
        },
    }

@app.get(
    "/api/v1/notification-settings",
    dependencies=[Depends(require_api_key)],
)
def get_notification_settings() -> dict[str, Any]:
    return notification_settings()

@app.post(
    "/api/v1/notification-settings",
    dependencies=[Depends(require_api_key)],
)
def update_notification_settings(
    request: NotificationSettingsRequest,
) -> dict[str, Any]:
    saved = save_notification_settings(request.model_dump())
    append_action(
        "notification_settings_changed",
        details={
            "telegram": saved["telegram"],
            "fcm": saved["fcm"],
        },
    )
    return saved

@app.get(
    "/api/v1/quiet-mode",
    dependencies=[Depends(require_api_key)],
)
def get_quiet_mode() -> dict[str, Any]:
    return quiet_mode()

@app.post(
    "/api/v1/quiet-mode",
    dependencies=[Depends(require_api_key)],
)
def update_quiet_mode(request: QuietModeRequest) -> dict[str, Any]:
    previous = quiet_mode()["enabled"]
    saved = save_quiet_mode(request.enabled)
    if previous != saved["enabled"]:
        append_action(
            "quiet_mode_enabled" if saved["enabled"] else "quiet_mode_disabled",
            details={
                "enabled": saved["enabled"],
                "monitoring_active": True,
                "telegram_silenced": saved["enabled"],
                "fcm_silenced": saved["enabled"],
            },
        )
    return saved

SUPPORTED_SNMP_PROFILES = [
    {
        "id": "dlink_dgs1100_08pv2_a1",
        "name": "D-Link DGS-1100-08PV2 A1",
        "verified": True,
        "status_label": "Profilo verificato",
        "capabilities": [
            "reachability",
            "port_status",
            "port_speed",
            "errors",
            "discards",
        ],
        "description": (
            "Profilo verificato sullo SwitchPrincipale. "
            "Le statistiche SNMP sono giÃ  raccolte da Telegraf."
        ),
    },
    {
        "id": "generic_managed_switch",
        "name": "Switch managed generico",
        "verified": False,
        "status_label": "CompatibilitÃ  da verificare",
        "capabilities": [
            "reachability",
            "port_status",
            "port_speed",
            "errors",
            "discards",
        ],
        "description": (
            "Profilo basato sulle informazioni standard normalmente "
            "disponibili sugli switch managed. Le funzioni non "
            "disponibili sul modello vengono semplicemente escluse."
        ),
    },
]

@app.get(
    "/api/v1/network-topology/snmp-profiles",
    dependencies=[Depends(require_api_key)],
)
def get_snmp_profiles() -> list[dict[str, Any]]:
    return SUPPORTED_SNMP_PROFILES

@app.get(
    "/api/v1/network-topology",
    dependencies=[Depends(require_api_key)],
)
def get_network_topology() -> dict[str, Any]:
    return network_topology()

@app.put(
    "/api/v1/network-topology",
    dependencies=[Depends(require_api_key)],
)
def update_network_topology(
    request: TopologyRequest,
) -> dict[str, Any]:
    require_readable_topology()
    saved = save_network_topology(request.model_dump())
    append_action(
        "network_topology_changed",
        details={
            "version": saved["version"],
            "nodes": len(saved["nodes"]),
            "links": len(saved["links"]),
        },
    )
    return saved

@app.patch(
    "/api/v1/network-topology/nodes/{node_id}",
    dependencies=[Depends(require_api_key)],
)
def update_topology_node(node_id: str, request: TopologyNodeConfigurationRequest) -> dict[str, Any]:
    topology = require_readable_topology()
    node = next((item for item in topology.get("nodes", []) if str(item.get("id")) == node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail="Apparato non trovato")
    changes = request.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Nessuna modifica dichiarata")
    if any(key in changes for key in ("physical_ports", "physical_port_labels")) and str(node.get("type")) != "unmanaged_switch":
        raise HTTPException(status_code=400, detail="Le porte fisiche configurabili sono riservate agli switch unmanaged")
    node.update(changes)
    saved = save_network_topology(topology)
    return next(item for item in saved["nodes"] if str(item.get("id")) == node_id)

@app.patch(
    "/api/v1/network-topology/nodes/{node_id}/ports/{port}",
    dependencies=[Depends(require_api_key)],
)
def update_topology_port(
    node_id: str,
    port: int,
    request: PortConfigurationRequest,
) -> dict[str, Any]:
    topology = require_readable_topology()
    node = next(
        (
            item for item in topology.get("nodes", [])
            if str(item.get("id")) == node_id
        ),
        None,
    )
    if node is None:
        raise HTTPException(status_code=404, detail="Apparato non trovato")
    if port < 1 or port > int(node.get("ports", 0) or 0):
        raise HTTPException(status_code=404, detail="Porta non trovata")

    assignments = topology.setdefault("port_assignments", [])
    current = next(
        (
            item for item in assignments
            if str(item.get("node_id")) == node_id
            and int(item.get("port", 0)) == port
        ),
        None,
    )
    if current is None:
        current = default_port_assignment(node_id, port)
        assignments.append(current)

    previous_downstream = str(current.get("downstream_node_id") or "").strip()
    previous_upstream = str(current.get("upstream_node_id") or "").strip()
    previous_device = normalize_mac(current.get("device_id"))
    requested = request.model_dump()
    passive_device_ids = requested.pop("passive_device_ids", None)
    requested_source = requested.pop("assignment_source", None)
    requested_role = normalize_port_role(requested.get("role"))
    requested["role"] = requested_role
    requested_device = normalize_mac(requested.get("device_id"))
    requested_downstream = str(requested.get("downstream_node_id") or "").strip()
    requested_upstream = str(requested.get("upstream_node_id") or "").strip()
    relation_changed = (
        previous_device != requested_device
        or previous_downstream != requested_downstream
        or previous_upstream != requested_upstream
    )
    if requested_source is None:
        requested["assignment_source"] = (
            "manual" if relation_changed and any((requested_device, requested_downstream, requested_upstream))
            else normalize_assignment_source(current.get("assignment_source"))
            if any((requested_device, requested_downstream, requested_upstream))
            else "unknown"
        )
    else:
        requested["assignment_source"] = normalize_assignment_source(requested_source)
        if requested["assignment_source"] not in {"manual", "unknown"}:
            raise HTTPException(status_code=400, detail="Questa operazione accetta soltanto un'associazione manuale")

    if requested_role == "sensor":
        # Una porta sensor e' una destinazione SPAN/mirror, non un device
        # raggiungibile. Non deve acquisire automaticamente MAC o relazioni
        # strutturali osservate nel traffico duplicato.
        requested.update({
            "enabled": True,
            "monitor_link": True,
            "expected_up": True,
            "alert_errors": False,
            "alert_discards": False,
            "device_id": None,
            "downstream_node_id": None,
            "upstream_node_id": None,
        })
        requested_device = ""
        requested_downstream = ""
        requested_upstream = ""
        passive_device_ids = []

    if sum(bool(value) for value in (requested_device, requested_downstream, requested_upstream)) > 1:
        raise HTTPException(status_code=400, detail="Una porta puÃ² avere una sola relazione strutturale")

    if requested_device:
        represented_node = next(
            (
                item for item in topology.get("nodes", [])
                if str(item.get("type") or "") != "sentinel_host"
                and normalize_mac(item.get("device_id")) == requested_device
            ),
            None,
        )
        if represented_node is not None:
            raise HTTPException(
                status_code=409,
                detail="Il dispositivo rappresenta giÃ  un nodo infrastrutturale: modifica il binding dalla topologia o dal profilo dispositivo",
            )
        # Una sola dipendenza canonica per dispositivo: sposta l'associazione,
        # senza creare configurazioni parallele.
        for assignment in assignments:
            if normalize_mac(assignment.get("device_id")) == requested_device:
                assignment["device_id"] = None
        topology["wireless_assignments"] = [
            item for item in topology.get("wireless_assignments", [])
            if normalize_mac(item.get("device_id")) != requested_device
        ]
        topology["passive_assignments"] = [
            item for item in topology.get("passive_assignments", [])
            if normalize_mac(item.get("device_id")) != requested_device
        ]

    if requested_downstream:
        downstream_node = next(
            (item for item in topology.get("nodes", []) if str(item.get("id")) == requested_downstream),
            None,
        )
        if downstream_node is None:
            raise HTTPException(status_code=400, detail="Apparato a valle inesistente")
        existing_parent = next(
            (
                item for item in assignments
                if str(item.get("downstream_node_id") or "").strip() == requested_downstream
                and not (
                    str(item.get("node_id")) == node_id
                    and int(item.get("port", 0) or 0) == port
                )
            ),
            None,
        )
        if existing_parent is not None:
            raise HTTPException(status_code=409, detail="L'apparato a valle Ã¨ giÃ  collegato a un'altra porta")

        if passive_device_ids is not None:
            if str(downstream_node.get("type")) != "unmanaged_switch":
                if passive_device_ids:
                    raise HTTPException(status_code=400, detail="PiÃ¹ dispositivi sulla stessa porta sono ammessi solo tramite uno switch unmanaged")
            else:
                normalized_passive = []
                seen_passive: set[str] = set()
                for raw_device in passive_device_ids:
                    device_mac = normalize_mac(raw_device)
                    if not device_mac or device_mac in seen_passive:
                        continue
                    seen_passive.add(device_mac)
                    normalized_passive.append(device_mac)
                # Rimuove questi dispositivi da altre dipendenze canoniche.
                for device_mac in normalized_passive:
                    for assignment in assignments:
                        if normalize_mac(assignment.get("device_id")) == device_mac:
                            assignment["device_id"] = None
                    topology["wireless_assignments"] = [
                        item for item in topology.get("wireless_assignments", [])
                        if normalize_mac(item.get("device_id")) != device_mac
                    ]
                    topology["passive_assignments"] = [
                        item for item in topology.get("passive_assignments", [])
                        if normalize_mac(item.get("device_id")) != device_mac
                    ]
                # Sostituisce soltanto i membri del segmento passivo selezionato.
                topology["passive_assignments"] = [
                    item for item in topology.get("passive_assignments", [])
                    if str(item.get("parent_node_id") or "") != requested_downstream
                ]
                topology.setdefault("passive_assignments", []).extend(
                    {"device_id": device_mac, "parent_node_id": requested_downstream}
                    for device_mac in normalized_passive
                )

    if requested_upstream:
        root_node = next(
            (
                item for item in topology.get("nodes", [])
                if str(item.get("id")) == requested_upstream
            ),
            None,
        )
        if root_node is None or str(root_node.get("type")) != "sentinel_host":
            raise HTTPException(status_code=400, detail="La porta upstream puÃ² riferirsi solo allâ€™Host Sentinel")

        # Un solo primo apparato managed puÃ² essere collegato alla radice.
        for assignment in assignments:
            if (
                str(assignment.get("upstream_node_id") or "").strip() == requested_upstream
                and not (
                    str(assignment.get("node_id")) == node_id
                    and int(assignment.get("port", 0) or 0) == port
                )
            ):
                raise HTTPException(status_code=409, detail="Lâ€™Host Sentinel Ã¨ giÃ  collegato a un altro primo apparato managed")

        # La porta principale Sentinel non rappresenta un device downstream.
        requested["device_id"] = None
        requested["downstream_node_id"] = None
        requested["role"] = "uplink"

    current.update(requested)
    current["device_id"] = requested_device or None
    current["downstream_node_id"] = requested_downstream or None
    current["upstream_node_id"] = requested_upstream or None
    current["node_id"] = node_id
    current["port"] = port

    # Il PATCH della porta mantiene coerente la stessa relazione strutturale
    # usata dall'editor topologia. Nessuna seconda sorgente dati.
    # Mantiene una sola relazione canonica: downlink verso un figlio oppure
    # uplink del primo apparato managed verso la radice Sentinel.
    topology["links"] = [
        link for link in topology.get("links", [])
        if not (
            (
                str(link.get("to_node") or "") in {previous_downstream, requested_downstream}
                and str(link.get("to_node") or "")
            )
            or (
                str(link.get("to_node") or "") == node_id
                and str(link.get("from_node") or "") in {previous_upstream, requested_upstream}
                and str(link.get("from_node") or "")
            )
        )
    ]
    if requested_downstream:
        topology.setdefault("links", []).append({
            "id": f"link-{node_id}-{requested_downstream}",
            "from_node": node_id,
            "from_port": port,
            "to_node": requested_downstream,
            "to_port": None,
            "enabled": True,
        })
    elif requested_upstream:
        topology.setdefault("links", []).append({
            "id": f"link-{requested_upstream}-{node_id}",
            "from_node": requested_upstream,
            "from_port": None,
            "to_node": node_id,
            "to_port": port,
            "enabled": True,
        })

    saved = save_network_topology(topology)
    append_action(
        "network_port_changed",
        details={
            "node_id": node_id,
            "port": port,
            "label": current.get("label"),
            "role": current.get("role"),
            "monitor_link": current.get("monitor_link"),
        },
    )
    return next(
        item for item in saved["port_assignments"]
        if item["node_id"] == node_id and item["port"] == port
    )

@app.get(
    "/api/v1/network-topology/history",
    dependencies=[Depends(require_api_key)],
)
def get_network_topology_history() -> list[dict[str, Any]]:
    history = load_json(FILES["network_topology_history"], [])
    return history if isinstance(history, list) else []

@app.post(
    "/api/v1/network-topology/rollback/{version}",
    dependencies=[Depends(require_api_key)],
)
def rollback_network_topology(version: int) -> dict[str, Any]:
    history = load_json(FILES["network_topology_history"], [])
    if not isinstance(history, list):
        raise HTTPException(status_code=404, detail="Storico non disponibile")

    selected = next(
        (
            item for item in reversed(history)
            if int(item.get("version", -1)) == version
        ),
        None,
    )
    if selected is None:
        raise HTTPException(status_code=404, detail="Versione non trovata")

    return save_network_topology(selected)

@app.get(
    "/api/v1/kuma/status",
    dependencies=[Depends(require_api_key)],
)
def get_kuma_status() -> dict[str, Any]:
    data = load_json(FILES["kuma_status"], {})
    if not isinstance(data, dict) or not data:
        return {
            "available": False,
            "read_only": True,
            "summary": {
                "total": 0,
                "up": 0,
                "down": 0,
                "pending": 0,
                "maintenance": 0,
                "unknown": 0,
            },
            "monitors": [],
        }

    data["available"] = not bool(data.get("error"))
    return data

@app.get(
    "/api/v1/kuma/device-services",
    dependencies=[Depends(require_api_key)],
)
def get_kuma_device_services(
    ip: str = Query(..., min_length=3, max_length=255),
) -> dict[str, Any]:
    data = load_json(FILES["kuma_status"], {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    policies = kuma_policies()
    matching = []
    for monitor in monitors:
        if str(monitor.get("target", "")).strip() != ip.strip():
            continue

        # Il ping dei dispositivi Ã¨ giÃ  gestito da Sentinel Reachability.
        # Kuma espone qui soltanto controlli applicativi aggiuntivi.
        monitor_type = str(monitor.get("type", "")).strip().lower()
        if monitor_type == "ping":
            continue

        item = dict(monitor)
        policy = policies.get(str(item.get("id")), {})
        item["alerts_enabled"] = policy.get("alerts_enabled", True)
        matching.append(item)

    active = [item for item in matching if item.get("active", False)]
    return {
        "available": not bool(data.get("error")) if data else False,
        "read_only": True,
        "ip": ip,
        "summary": {
            "total": len(active),
            "up": sum(item.get("status") == "up" for item in active),
            "down": sum(item.get("status") == "down" for item in active),
            "pending": sum(
                item.get("status") == "pending" for item in active
            ),
            "unknown": sum(
                item.get("status") == "unknown" for item in active
            ),
        },
        "services": matching,
    }

def kuma_bindings() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["kuma_bindings"], {})
    return data if isinstance(data, dict) else {}

def save_kuma_bindings(data: dict[str, dict[str, Any]]) -> None:
    save_json(FILES["kuma_bindings"], data)

def service_monitors_for_ip(ip: str) -> list[dict[str, Any]]:
    data = load_json(FILES["kuma_status"], {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    result = []
    for monitor in monitors:
        if str(monitor.get("target", "")).strip() != ip.strip():
            continue
        if str(monitor.get("type", "")).lower() not in {
            "web",
            "rtsp",
            "tcp",
        }:
            continue
        result.append(dict(monitor))
    return result

def reconcile_device_services(
    mac: str,
    name: str,
    ip: str,
    controls: list[str],
) -> list[dict[str, Any]]:
    wanted = {
        item.strip().lower()
        for item in controls
        if item.strip().lower() in {"web", "rtsp"}
    }
    if not wanted or not ip:
        return []

    response = bridge_request(
        "/devices/reconcile",
        {
            "name": name,
            "ip": ip,
            "web": "web" in wanted,
            "rtsp": "rtsp" in wanted,
            "web_port": 80,
            "rtsp_port": 554,
            "interval": 60,
        },
    )
    monitors = response.get("monitors", [])
    bindings = kuma_bindings()
    bindings[mac] = {
        "ip": ip,
        "updated_at": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "monitors": monitors,
    }
    save_kuma_bindings(bindings)

    policies = kuma_policies()
    for monitor in monitors:
        policies.setdefault(
            str(monitor.get("id")),
            {"alerts_enabled": True},
        )
    save_kuma_policies(policies)
    return monitors

def remove_bound_services(
    mac: str,
    ip: str,
    remove_matching: bool,
) -> list[dict[str, Any]]:
    bindings = kuma_bindings()
    bound = bindings.get(mac, {})
    monitor_ids = {
        int(item.get("id"))
        for item in bound.get("monitors", [])
        if item.get("id") is not None
    }

    if remove_matching:
        monitor_ids.update(
            int(item["id"])
            for item in service_monitors_for_ip(ip)
            if item.get("id") is not None
        )

    deleted = []
    if monitor_ids:
        response = bridge_request(
            "/monitors/delete",
            {"monitor_ids": sorted(monitor_ids)},
        )
        deleted = response.get("monitors", [])

    bindings.pop(mac, None)
    save_kuma_bindings(bindings)

    policies = kuma_policies()
    for monitor_id in monitor_ids:
        policies.pop(str(monitor_id), None)
    save_kuma_policies(policies)
    return deleted

DEVICE_CATEGORIES = {
    "camera": "Telecamera",
    "network": "Infrastruttura di rete",
    "server": "Server / NAS",
    "computer": "Computer",
    "mobile": "Telefono / Tablet",
    "multimedia": "TV / Multimedia",
    "iot": "Domotica / IoT",
    "other": "Altro",
}

def kuma_policies() -> dict[str, dict[str, Any]]:
    data = load_json(FILES["kuma_policies"], {})
    return data if isinstance(data, dict) else {}

def save_kuma_policies(data: dict[str, dict[str, Any]]) -> None:
    save_json(FILES["kuma_policies"], data)

def bridge_request(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{KUMA_BRIDGE_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="PUT",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw_detail = error.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_detail)
            detail = parsed.get("detail", raw_detail)
        except Exception:
            detail = raw_detail
        raise HTTPException(
            status_code=502,
            detail=f"Kuma Bridge: {detail}",
        ) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

@app.get(
    "/api/v1/device-categories",
    dependencies=[Depends(require_api_key)],
)
def get_device_categories() -> dict[str, str]:
    return DEVICE_CATEGORIES

@app.put(
    "/api/v1/devices/{mac}/category",
    dependencies=[Depends(require_api_key)],
)
def set_device_category(
    mac: str,
    request: DeviceCategoryRequest,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    if request.category not in DEVICE_CATEGORIES:
        raise HTTPException(status_code=400, detail="Categoria non valida")

    with WRITE_LOCK:
        items = authorized_hosts()
        existing = items.get(wanted)
        if existing is None:
            raise HTTPException(
                status_code=409,
                detail="Il dispositivo deve essere registrato",
            )
        existing["category"] = request.category
        items[wanted] = existing
        save_authorized(items)
        append_action(
            "device_category_changed",
            mac=wanted,
            details={"category": request.category},
        )

    return {
        "status": "updated",
        "mac": wanted,
        "category": request.category,
        "category_label": DEVICE_CATEGORIES[request.category],
    }

@app.put(
    "/api/v1/kuma/monitors/{monitor_id}",
    dependencies=[Depends(require_api_key)],
)
def control_kuma_monitor(
    monitor_id: int,
    request: KumaMonitorControlRequest,
) -> dict[str, Any]:
    result: dict[str, Any] = {"monitor_id": monitor_id}

    if request.active is not None:
        result["kuma"] = bridge_request(
            f"/monitors/{monitor_id}/state",
            {"active": request.active},
        )

    if request.alerts_enabled is not None:
        with WRITE_LOCK:
            policies = kuma_policies()
            current = policies.get(str(monitor_id), {})
            current["alerts_enabled"] = request.alerts_enabled
            policies[str(monitor_id)] = current
            save_kuma_policies(policies)
        result["alerts_enabled"] = request.alerts_enabled

    append_action(
        "kuma_monitor_changed",
        details={
            "monitor_id": monitor_id,
            "active": request.active,
            "alerts_enabled": request.alerts_enabled,
        },
    )
    return result

def registered_device_ips() -> set[str]:
    result: set[str] = set()
    for device in merged_devices():
        if device.get("registered") is not True:
            continue
        ip = str(device.get("ip", "")).strip()
        if ip:
            result.add(ip)
    return result

@app.get(
    "/api/v1/kuma/finalize-preview",
    dependencies=[Depends(require_api_key)],
)
def kuma_finalize_preview() -> dict[str, Any]:
    request = urllib.request.Request(
        f"{KUMA_BRIDGE_URL}/integration/finalize-preview",
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

@app.put(
    "/api/v1/kuma/finalize",
    dependencies=[Depends(require_api_key)],
)
def kuma_finalize() -> dict[str, Any]:
    result = bridge_request("/integration/finalize", {})
    append_action(
        "kuma_integration_finalized",
        details=result,
    )
    return result

@app.put(
    "/api/v1/devices/{mac}/service-controls",
    dependencies=[Depends(require_api_key)],
)
def update_device_service_controls(
    mac: str,
    request: DeviceServiceControlsRequest,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    devices = authorized_hosts()
    if wanted not in devices:
        raise HTTPException(
            status_code=409,
            detail="Il dispositivo deve essere registrato",
        )

    state = state_for_mac(wanted)
    ip = str(state.get("ip") or "")
    if not ip:
        raise HTTPException(
            status_code=409,
            detail="Indirizzo IP del dispositivo non disponibile",
        )

    name = (
        devices[wanted].get("nickname")
        or state.get("name")
        or state.get("hostname")
        or wanted
    )
    controls = {
        item.strip().lower()
        for item in request.controls
        if item.strip().lower() in {"web", "rtsp"}
    }

    result = bridge_request(
        "/devices/reconcile-desired",
        {
            "name": name,
            "ip": ip,
            "web": "web" in controls,
            "rtsp": "rtsp" in controls,
            "web_port": 80,
            "rtsp_port": 554,
        },
    )

    active = result.get("active", [])
    bindings = kuma_bindings()
    bindings[wanted] = {
        "ip": ip,
        "updated_at": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "monitors": active,
    }
    save_kuma_bindings(bindings)

    policies = kuma_policies()
    for item in active:
        policies.setdefault(
            str(item.get("id")),
            {"alerts_enabled": True},
        )
    for item in result.get("deleted", []):
        policies.pop(str(item.get("id")), None)
    save_kuma_policies(policies)

    append_action(
        "device_service_controls_changed",
        mac=wanted,
        details={
            "controls": sorted(controls),
            "result": result,
        },
    )
    return result

@app.get(
    "/api/v1/kuma/general-services",
    dependencies=[Depends(require_api_key)],
)
def get_kuma_general_services() -> dict[str, Any]:
    data = load_json(FILES["kuma_status"], {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    policies = kuma_policies()
    device_ips = registered_device_ips()

    services = []
    for monitor in monitors:
        monitor_type = str(monitor.get("type", "")).strip().lower()
        if monitor_type == "ping":
            continue

        target = str(monitor.get("target", "")).strip()
        if target and target in device_ips:
            continue

        item = dict(monitor)
        policy = policies.get(str(item.get("id")), {})
        item["alerts_enabled"] = policy.get("alerts_enabled", True)
        item["scope"] = "general_service"
        services.append(item)

    active = [item for item in services if item.get("active", False)]
    return {
        "available": not bool(data.get("error")) if data else False,
        "read_only": False,
        "summary": {
            "total": len(active),
            "up": sum(item.get("status") == "up" for item in active),
            "down": sum(item.get("status") == "down" for item in active),
            "pending": sum(
                item.get("status") == "pending" for item in active
            ),
            "unknown": sum(
                item.get("status") == "unknown" for item in active
            ),
        },
        "services": services,
    }

@app.get("/api/v1/devices", dependencies=[Depends(require_api_key)])
def devices() -> list[dict[str, Any]]:
    return merged_devices()

@app.get("/api/v1/devices/{mac}", dependencies=[Depends(require_api_key)])
def device(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    for item in merged_devices():
        if item["mac"] != wanted:
            continue

        ip = str(item.get("ip") or "").strip()
        item["internet_manageable"] = bool(
            ip and ip not in {"none", "unknown"}
        )
        item["internet_blocked"] = None

        if item["internet_manageable"]:
            try:
                item["internet_blocked"] = live_wan_status(ip)
            except HTTPException:
                item["internet_blocked"] = None

        return item

    raise HTTPException(status_code=404, detail="Dispositivo non trovato")

@app.get("/api/v1/events/ip-conflicts", dependencies=[Depends(require_api_key)])
def ip_conflicts() -> dict[str, Any]:
    return load_json(FILES["conflicts"], {"conflicts": {}})

@app.get("/api/v1/events/synthetic-records", dependencies=[Depends(require_api_key)])
def synthetic_records() -> list[dict[str, Any]]:
    auth = authorized_hosts()
    states = device_states()
    result = []
    for mac in sorted(set(auth) | set(states)):
        if not is_synthetic_mac(mac):
            continue
        state = states.get(mac, {})
        auth_item = auth.get(mac, {})
        result.append({
            "mac": mac,
            "nickname": auth_item.get("nickname"),
            "hostname": state.get("hostname"),
            "ip": state.get("ip"),
            "online": bool(state.get("active")),
            "state_source": "fritz_tr064",
            "registered": mac in auth,
        })
    return result

@app.get("/api/v1/devices/{mac}/reachability", dependencies=[Depends(require_api_key)])
def device_reachability(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = device_states().get(wanted)
    if state is None:
        raise HTTPException(status_code=404, detail="Dispositivo non trovato")

    ip = str(state.get("ip") or "").strip()
    reachable = host_reachable(ip)
    fritz_active = bool(state.get("active"))
    return {
        "mac": wanted,
        "ip": ip or None,
        "reachable": reachable,
        "ping_reachable": reachable,
        "fritz_active": fritz_active,
        "discordant": reachable != fritz_active,
    }

@app.post("/api/v1/devices/{mac}/wake", dependencies=[Depends(require_api_key)])
def wake_device(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    states = device_states()
    state = states.get(wanted)
    if state is None:
        raise HTTPException(status_code=404, detail="Dispositivo non trovato")

    wol_data = load_json(FILES["wol"], {"devices": {}})
    devices = wol_data.get("devices", {}) if isinstance(wol_data, dict) else {}
    wol_entry = devices.get(wanted) if isinstance(devices, dict) else None

    if not isinstance(wol_entry, dict) or not wol_entry.get("enabled", True):
        raise HTTPException(
            status_code=409,
            detail="Wake-on-LAN non configurato per questo dispositivo",
        )

    ip = str(state.get("ip") or "").strip()
    if host_reachable(ip):
        return {
            "status": "already_online",
            "mac": wanted,
            "ip": ip or None,
            "message": "Il dispositivo risponde giÃ  al ping.",
        }

    try:
        result = fritz().call_action(
            "Hosts1",
            "X_AVM-DE_WakeOnLANByMACAddress",
            NewMACAddress=wanted,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Errore FRITZ!Box durante il Wake-on-LAN: {exc}",
        ) from exc

    return {
        "status": "wake_requested",
        "mac": wanted,
        "ip": ip or None,
        "message": "Comando Wake-on-LAN inviato tramite FRITZ!Box.",
        "fritz_result": result,
    }

@app.post("/api/v1/devices/{mac}/register", dependencies=[Depends(require_api_key)])
def register_device(
    mac: str,
    request: RegisterRequest,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    hostname = str(state.get("hostname") or "").strip()
    nickname = str(request.nickname or "").strip() or hostname or wanted

    with WRITE_LOCK:
        items = authorized_hosts()
        existing = items.get(wanted, {})
        category = (
            request.category
            if request.category in DEVICE_CATEGORIES
            else existing.get("category", "other")
        )
        items[wanted] = {
            "nickname": nickname,
            "category": category,
            "registered_at": existing.get("registered_at")
            or datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        save_authorized(items)
        clear_discovery_decision(wanted)
        save_state_notification_preference(wanted, True)
        append_action(
            "register_device",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={"nickname": nickname},
        )

    service_monitors = reconcile_device_services(
        wanted,
        nickname,
        str(state.get("ip") or ""),
        request.service_controls,
    )

    return {
        "status": "registered",
        "mac": wanted,
        "nickname": nickname,
        "category": items[wanted].get("category", "other"),
        "service_monitors": service_monitors,
    }

@app.post("/api/v1/devices/{mac}/ignore", dependencies=[Depends(require_api_key)])
def ignore_discovered_device(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    if wanted in authorized_hosts():
        raise HTTPException(status_code=409, detail="Il dispositivo Ã¨ giÃ  registrato")

    with WRITE_LOCK:
        decisions = discovery_decisions()
        decisions[wanted] = {
            "decision": "ignored",
            "decided_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        save_discovery_decisions(decisions)
        append_action(
            "ignore_discovered_device",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={"decision": "ignored"},
        )

    return {"status": "ignored", "mac": wanted}

@app.post(
    "/api/v1/devices/{mac}/restore-pending",
    dependencies=[Depends(require_api_key)],
)
def restore_discovered_device_to_pending(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    if wanted in authorized_hosts():
        raise HTTPException(
            status_code=409,
            detail="Il dispositivo e' gia' registrato",
        )

    with WRITE_LOCK:
        decisions = discovery_decisions()
        current = decisions.get(wanted, {})
        if str(current.get("decision", "")).lower() != "ignored":
            raise HTTPException(
                status_code=409,
                detail="Il dispositivo non risulta ignorato",
            )
        decisions.pop(wanted, None)
        save_discovery_decisions(decisions)
        state = device_states().get(wanted, {})
        append_action(
            "restore_discovered_device_to_pending",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={"decision": "pending"},
        )

    return {"status": "pending", "mac": wanted}

@app.post("/api/v1/devices/{mac}/rename", dependencies=[Depends(require_api_key)])
def rename_device(mac: str, request: NicknameRequest) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state_for_mac(wanted)
    nickname = request.nickname.strip()

    with WRITE_LOCK:
        items = authorized_hosts()
        existing = items.get(wanted)
        if existing is None:
            raise HTTPException(
                status_code=409,
                detail="Il dispositivo deve essere registrato prima di rinominarlo",
            )

        items[wanted] = {
            "nickname": nickname,
            "category": existing.get("category", "other"),
            "registered_at": existing.get("registered_at")
            or datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        save_authorized(items)
        append_action(
            "rename_device",
            mac=wanted,
            details={"nickname": nickname},
        )

    return {
        "status": "renamed",
        "mac": wanted,
        "nickname": nickname,
    }

@app.get(
    "/api/v1/devices/{mac}/removal-preview",
    dependencies=[Depends(require_api_key)],
)
def device_removal_preview(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    ip = str(state.get("ip") or "")
    bindings = kuma_bindings().get(wanted, {})
    bound_ids = {
        int(item.get("id"))
        for item in bindings.get("monitors", [])
        if item.get("id") is not None
    }

    services = service_monitors_for_ip(ip)
    for service in services:
        service["bound"] = int(service.get("id", -1)) in bound_ids

    return {
        "mac": wanted,
        "ip": ip,
        "services": services,
        "service_count": len(services),
    }

@app.post("/api/v1/devices/{mac}/remove", dependencies=[Depends(require_api_key)])
def remove_device(
    mac: str,
    request: RemoveDeviceRequest | None = None,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    current_attachment = device_attachment(wanted)
    if current_attachment.get("attachment_type") in {"sentinel_host", "infrastructure"}:
        raise HTTPException(
            status_code=409,
            detail="Il dispositivo rappresenta un nodo della topologia: rimuovi prima il binding dalla topologia di rete",
        )
    remove_controls = bool(
        request.remove_service_controls
        if request is not None
        else False
    )
    deleted_services = remove_bound_services(
        wanted,
        str(state.get("ip") or ""),
        remove_controls,
    )

    with WRITE_LOCK:
        items = authorized_hosts()
        if wanted not in items:
            raise HTTPException(
                status_code=409,
                detail="Il dispositivo non risulta registrato",
            )

        items.pop(wanted, None)
        save_authorized(items)
        clear_discovery_decision(wanted)

        notification_data = load_json(
            FILES["state_notifications"],
            {"devices": {}},
        )
        notification_devices = (
            notification_data.get("devices", {})
            if isinstance(notification_data, dict)
            else {}
        )
        if isinstance(notification_devices, dict):
            notification_devices.pop(wanted, None)
            save_json(
                FILES["state_notifications"],
                {"devices": notification_devices},
            )

        notification_cache = load_json(
            FILES["state_notification_cache"],
            {},
        )
        if isinstance(notification_cache, dict):
            notification_cache.pop(wanted, None)
            save_json(
                FILES["state_notification_cache"],
                notification_cache,
            )

        notified = load_json(FILES["notified"], [])
        if isinstance(notified, list):
            normalized = {
                normalize_mac(item)
                for item in notified
                if normalize_mac(item)
            }
            normalized.discard(wanted)
            save_json(FILES["notified"], sorted(normalized))

        topology = read_topology_for_enrichment()
        topology_changed = False
        topology_cleanup = "unavailable"
        if topology is not None:
            for assignment in topology.get("port_assignments", []):
                if normalize_mac(assignment.get("device_id")) == wanted:
                    assignment["device_id"] = None
                    topology_changed = True
            before_wireless = len(topology.get("wireless_assignments", []))
            topology["wireless_assignments"] = [
                item for item in topology.get("wireless_assignments", [])
                if normalize_mac(item.get("device_id")) != wanted
            ]
            topology_changed = topology_changed or len(topology["wireless_assignments"]) != before_wireless
            before_passive = len(topology.get("passive_assignments", []))
            topology["passive_assignments"] = [
                item for item in topology.get("passive_assignments", [])
                if normalize_mac(item.get("device_id")) != wanted
            ]
            topology_changed = topology_changed or len(topology["passive_assignments"]) != before_passive
            try:
                if topology_changed:
                    save_network_topology(topology)
                topology_cleanup = "completed" if topology_changed else "not_required"
            except Exception:
                # Device registration/removal is core state. A topology-store
                # write failure must not roll back or obscure that operation.
                topology_cleanup = "deferred"

        append_action(
            "remove_device",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={"topology_cleanup": topology_cleanup},
        )

    return {
        "status": "removed",
        "mac": wanted,
        "deleted_service_monitors": deleted_services,
        "topology_cleanup": topology_cleanup,
    }

@app.post(
    "/api/v1/push/register",
    dependencies=[Depends(require_api_key)],
)
def register_push_device(request: FcmTokenRequest) -> dict[str, Any]:
    with WRITE_LOCK:
        saved = save_fcm_token(
            request.token,
            request.platform,
            request.device_name,
        )
        append_action(
            "register_push_device",
            details={
                "platform": saved["platform"],
                "device_name": saved["device_name"],
            },
        )

    return {
        "status": "registered",
        "platform": saved["platform"],
        "device_name": saved["device_name"],
        "updated_at": saved["updated_at"],
    }

@app.get(
    "/api/v1/push/status",
    dependencies=[Depends(require_api_key)],
)
def push_status() -> dict[str, Any]:
    tokens = load_fcm_tokens()
    enabled = [
        item
        for item in tokens.values()
        if isinstance(item, dict) and item.get("enabled", True)
    ]
    return {
        "registered_tokens": len(tokens),
        "enabled_tokens": len(enabled),
        "firebase_sender_configured": False,
        "phase": "token_registration",
    }

@app.get(
    "/api/v1/devices/{mac}/notifications",
    dependencies=[Depends(require_api_key)],
)
def device_state_notification_status(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state_for_mac(wanted)

    if wanted not in authorized_hosts():
        raise HTTPException(
            status_code=409,
            detail="Il dispositivo deve essere registrato",
        )

    policy = state_notification_policies().get(wanted, {"enabled": True, "impact": "none"})
    return {
        "mac": wanted,
        "enabled": bool(policy.get("enabled", True)),
        "impact": str(policy.get("impact", "none")),
        "channel": "centralized",
        "source": "ping_reachability",
    }

@app.post(
    "/api/v1/devices/{mac}/notifications",
    dependencies=[Depends(require_api_key)],
)
def change_device_state_notifications(
    mac: str,
    request: StateNotificationRequest,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)

    if wanted not in authorized_hosts():
        raise HTTPException(
            status_code=409,
            detail="Il dispositivo deve essere registrato",
        )

    with WRITE_LOCK:
        save_state_notification_preference(wanted, request.enabled, request.impact)
        append_action(
            "change_state_notifications",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={"enabled": bool(request.enabled), "impact": request.impact},
        )

    return {
        "status": "updated",
        "mac": wanted,
        "enabled": bool(request.enabled),
        "impact": state_notification_policies().get(wanted, {}).get("impact", "none"),
        "channel": "centralized",
        "source": "ping_reachability",
    }

@app.put(
    "/api/v1/devices/{mac}/monitoring-profile",
    dependencies=[Depends(require_api_key)],
)
def update_device_monitoring_profile(mac: str, request: DeviceMonitoringProfileRequest) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    current_attachment = device_attachment(wanted)
    if current_attachment.get("attachment_type") == "sentinel_host":
        raise HTTPException(
            status_code=409,
            detail="Lâ€™Host Sentinel si gestisce dalla topologia di rete, non come dispositivo ordinario",
        )
    state = state_for_mac(wanted)
    if wanted not in authorized_hosts():
        raise HTTPException(status_code=409, detail="Il dispositivo deve essere registrato")

    impact = str(request.impact).strip().lower()
    if impact not in {"none", "info", "warning", "critical"}:
        raise HTTPException(status_code=400, detail="Impatto dispositivo non valido")
    assignment_source = normalize_assignment_source(request.assignment_source)
    if assignment_source != "manual":
        raise HTTPException(status_code=400, detail="Questa operazione accetta soltanto un'associazione manuale")

    with WRITE_LOCK:
        topology = require_readable_topology()
        updated_topology = apply_device_attachment(
            topology, wanted, request.attachment_type, request.parent_node_id, request.parent_port,
            assignment_source,
        )
        saved_topology = save_network_topology(updated_topology)
        save_state_notification_preference(wanted, request.notifications_enabled, impact)
        append_action(
            "device_monitoring_profile_changed",
            mac=wanted,
            ip=str(state.get("ip") or ""),
            details={
                "notifications_enabled": bool(request.notifications_enabled),
                "impact": impact,
                "attachment": device_attachment(wanted, saved_topology),
            },
        )

    return {
        "status": "updated",
        "mac": wanted,
        "notifications_enabled": bool(request.notifications_enabled),
        "impact": impact,
        **device_attachment(wanted, saved_topology),
    }

@app.put(
    "/api/v1/devices/{mac}/topology-attachment",
    dependencies=[Depends(require_api_key)],
)
def update_device_topology_attachment(mac: str, request: DeviceTopologyAttachmentRequest) -> dict[str, Any]:
    """Change only the physical topology association of a registered device."""
    wanted = normalize_mac(mac)
    if wanted not in authorized_hosts():
        raise HTTPException(status_code=409, detail="Il dispositivo deve essere registrato")
    if device_attachment(wanted).get("attachment_type") == "sentinel_host":
        raise HTTPException(status_code=409, detail="L'Host Sentinel si gestisce dalla topologia di rete")
    assignment_source = normalize_assignment_source(request.assignment_source)
    if assignment_source != "manual":
        raise HTTPException(status_code=400, detail="Questa operazione accetta soltanto un'associazione manuale")

    with WRITE_LOCK:
        topology = require_readable_topology()
        updated_topology = apply_device_attachment(
            topology, wanted, request.attachment_type, request.parent_node_id,
            request.parent_port, assignment_source,
        )
        saved_topology = save_network_topology(updated_topology)
        append_action(
            "device_topology_attachment_changed",
            mac=wanted,
            details={"attachment": device_attachment(wanted, saved_topology)},
        )
    return {"status": "updated", "mac": wanted, **device_attachment(wanted, saved_topology)}

@app.get("/api/v1/devices/{mac}/internet", dependencies=[Depends(require_api_key)])
def internet_status(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    ip = valid_ipv4_from_state(state)
    blocked = live_wan_status(ip)
    return {
        "mac": wanted,
        "ip": ip,
        "blocked": blocked,
        "access": "blocked" if blocked else "allowed",
    }

@app.post("/api/v1/devices/{mac}/internet", dependencies=[Depends(require_api_key)])
def change_internet_access(
    mac: str,
    request: InternetAccessRequest,
) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    state = state_for_mac(wanted)
    ip = valid_ipv4_from_state(state)

    if emergency_active() and request.blocked:
        raise HTTPException(
            status_code=409,
            detail="Il blocco Internet Ã¨ sospeso durante la modalitÃ  emergenza",
        )

    verified = set_wan_access(ip, request.blocked)
    blocked_now = live_wan_status(ip)
    INTERNET_STATE_CACHE["updated_at"] = 0.0

    append_action(
        "block_internet" if request.blocked else "allow_internet",
        mac=wanted,
        ip=ip,
        result="verified" if verified else "not_verified",
        details={"blocked": blocked_now},
    )

    return {
        "status": "updated",
        "mac": wanted,
        "ip": ip,
        "blocked": blocked_now,
        "verified": verified,
    }

@app.post("/api/v1/system-mode/emergency", dependencies=[Depends(require_api_key)])
def enable_emergency_mode() -> dict[str, Any]:
    if emergency_active():
        return {
            "status": "already_emergency",
            "mode": "emergency",
        }

    snapshot: dict[str, dict[str, Any]] = {}
    errors: list[str] = []

    for mac, state in device_states().items():
        ip = str(state.get("ip") or "").strip()
        if not ip or ip in {"none", "unknown"}:
            continue

        try:
            blocked = live_wan_status(ip)
            snapshot[mac] = {"ip": ip, "blocked": blocked}
            if blocked:
                verified = set_wan_access(ip, False)
                if not verified:
                    errors.append(
                        f"{mac}: sblocco Internet non verificato dopo la modifica"
                    )
        except Exception as exc:
            errors.append(f"{mac}: {exc}")

    with WRITE_LOCK:
        save_json(
            FILES["emergency_snapshot"],
            {
                "created_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
                "devices": snapshot,
            },
        )
        save_json(
            FILES["mode"],
            {
                "mode": "emergency",
                "changed_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
            },
        )
        append_action(
            "enable_emergency_mode",
            result="completed_with_errors" if errors else "completed",
            details={
                "devices_checked": len(snapshot),
                "errors": errors,
            },
        )

    return {
        "status": "emergency_enabled",
        "mode": "emergency",
        "devices_checked": len(snapshot),
        "errors": errors,
    }

@app.post("/api/v1/system-mode/normal", dependencies=[Depends(require_api_key)])
def restore_normal_mode(request: NormalModeRequest) -> dict[str, Any]:
    restored = 0
    errors: list[str] = []

    if request.restore_previous:
        snapshot = load_json(
            FILES["emergency_snapshot"],
            {"devices": {}},
        )
        devices = (
            snapshot.get("devices", {})
            if isinstance(snapshot, dict)
            else {}
        )

        if isinstance(devices, dict):
            for mac, details in devices.items():
                if not isinstance(details, dict):
                    continue
                ip = str(details.get("ip") or "").strip()
                if not ip:
                    continue
                try:
                    desired_blocked = bool(details.get("blocked"))
                    current_blocked = live_wan_status(ip)

                    # Evita scritture ridondanti: se il FRITZ!Box Ã¨ giÃ  nello
                    # stato salvato nello snapshot, non c'Ã¨ nulla da ripristinare.
                    if current_blocked == desired_blocked:
                        continue

                    verified = set_wan_access(ip, desired_blocked)
                    if verified:
                        restored += 1
                    else:
                        errors.append(
                            f"{mac}: ripristino accesso Internet non verificato"
                        )
                except Exception as exc:
                    errors.append(f"{mac}: {exc}")

    with WRITE_LOCK:
        save_json(
            FILES["mode"],
            {
                "mode": "normal",
                "changed_at": datetime.now().astimezone().isoformat(
                    timespec="seconds"
                ),
            },
        )
        append_action(
            "restore_normal_mode",
            result="completed_with_errors" if errors else "completed",
            details={
                "restore_previous": request.restore_previous,
                "states_restored": restored,
                "errors": errors,
            },
        )

    return {
        "status": "normal_enabled",
        "mode": "normal",
        "restore_previous": request.restore_previous,
        "states_restored": restored,
        "errors": errors,
    }

def _topology_path_to_node(node_id: str, topology: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Percorso descrittivo dalla radice Sentinel a un nodo, senza deduzioni per nome."""
    if topology is None:
        topology = read_topology_for_enrichment() or {"nodes": [], "links": [], "port_assignments": []}
    nodes = {
        str(node.get("id") or ""): node
        for node in topology.get("nodes", [])
        if str(node.get("id") or "")
    }
    if node_id not in nodes:
        return []

    parent_link: dict[str, dict[str, Any]] = {}
    for link in topology.get("links", []):
        if not link.get("enabled", True):
            continue
        target = str(link.get("to_node") or "")
        if target and target not in parent_link:
            parent_link[target] = link

    chain: list[tuple[str, dict[str, Any] | None]] = []
    current = node_id
    visited: set[str] = set()
    while current in nodes and current not in visited:
        visited.add(current)
        link = parent_link.get(current)
        chain.append((current, link))
        if not link:
            break
        current = str(link.get("from_node") or "")
    chain.reverse()

    result: list[dict[str, Any]] = []
    for index, (current_id, incoming) in enumerate(chain):
        node = nodes[current_id]
        if index > 0 and incoming:
            source_id = str(incoming.get("from_node") or "")
            source_type = str(nodes.get(source_id, {}).get("type") or "")
            port = incoming.get("to_port") if source_type == "sentinel_host" else incoming.get("from_port")
            if port is not None:
                port_number = int(port)
                if source_type == "sentinel_host":
                    port_label = f"Porta principale Sentinel {port_number}"
                else:
                    assignment = next(
                        (
                            item for item in topology.get("port_assignments", [])
                            if str(item.get("node_id") or "") == source_id
                            and int(item.get("port", 0) or 0) == port_number
                        ),
                        {},
                    )
                    configured = str(assignment.get("label") or "").strip()
                    port_label = f"Porta {port_number}" + (f" Â· {configured}" if configured else "")
                result.append({"kind": "port", "label": port_label, "port": port_number, "node_id": source_id})
        result.append({
            "kind": "node",
            "label": str(node.get("name") or current_id),
            "node_id": current_id,
            "node_type": str(node.get("type") or ""),
        })
    return result

def _event_topology_path(event: dict[str, Any]) -> list[dict[str, Any]]:
    """Espone solo percorsi strutturali verificabili dalla topologia canonica."""
    topology = read_topology_for_enrichment()
    if topology is None:
        return []
    entity_id = str(event.get("entity_id") or "")
    entity_type = str(event.get("entity_type") or "")
    entity_name = str(event.get("entity_name") or "").strip()
    details = event.get("details") if isinstance(event.get("details"), dict) else {}

    if entity_id.startswith("port:"):
        parts = entity_id.split(":", 2)
        if len(parts) == 3:
            node_id = parts[1]
            try:
                port = int(parts[2])
            except ValueError:
                return []
            path = _topology_path_to_node(node_id, topology)
            assignment = next(
                (
                    item for item in topology.get("port_assignments", [])
                    if str(item.get("node_id") or "") == node_id
                    and int(item.get("port", 0) or 0) == port
                ),
                {},
            )
            label = str(assignment.get("label") or "").strip()
            path.append({
                "kind": "port",
                "label": f"Porta {port}" + (f" Â· {label}" if label else ""),
                "port": port,
                "node_id": node_id,
            })
            return path

    device_id = None
    if entity_type == "device":
        device_id = normalize_mac(entity_id)
    elif entity_id.startswith("kuma:"):
        dependency = details.get("dependency") if isinstance(details.get("dependency"), dict) else {}
        device_id = normalize_mac(dependency.get("device_id"))

    if device_id:
        attachment = device_attachment(device_id, topology)
        kind = str(attachment.get("attachment_type") or "none")
        target_node = None
        if kind in {"infrastructure", "sentinel_host"}:
            target_node = str(
                attachment.get("represented_node_id")
                or attachment.get("sentinel_host_node_id")
                or attachment.get("parent_node_id")
                or ""
            )
        elif kind in {"wired", "wifi", "passive"}:
            target_node = str(attachment.get("parent_node_id") or "")
        path = _topology_path_to_node(target_node, topology) if target_node else []
        if kind == "wired" and attachment.get("parent_port") is not None:
            port = int(attachment["parent_port"])
            assignment = next(
                (
                    item for item in topology.get("port_assignments", [])
                    if str(item.get("node_id") or "") == target_node
                    and int(item.get("port", 0) or 0) == port
                ),
                {},
            )
            label = str(assignment.get("label") or "").strip()
            path.append({"kind": "port", "label": f"Porta {port}" + (f" Â· {label}" if label else ""), "port": port, "node_id": target_node})
        elif kind == "wifi":
            path.append({"kind": "medium", "label": "Wi-Fi"})
        elif kind == "passive":
            path.append({"kind": "medium", "label": "Segmento unmanaged"})

        if entity_name and kind not in {"infrastructure", "sentinel_host"}:
            path.append({"kind": "device", "label": entity_name, "device_id": device_id})
        if entity_id.startswith("kuma:") and entity_name:
            path.append({"kind": "service", "label": entity_name})
        return path

    return []

def _enrich_incident_context_paths(context: dict[str, Any]) -> dict[str, Any]:
    cause = context.get("cause")
    if isinstance(cause, dict):
        cause["topology_path"] = _event_topology_path(cause)
    selected = context.get("selected_event")
    if isinstance(selected, dict):
        selected["topology_path"] = _event_topology_path(selected)
    consequences = context.get("consequences")
    if isinstance(consequences, list):
        for consequence in consequences:
            if isinstance(consequence, dict):
                consequence["topology_path"] = _event_topology_path(consequence)
    return context

@app.get("/api/v1/actions", dependencies=[Depends(require_api_key)])
def recent_actions(
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    data = load_json(FILES["actions"], {"actions": []})
    rows = data.get("actions", []) if isinstance(data, dict) else []
    if not isinstance(rows, list):
        rows = []
    return {"actions": list(reversed(rows[-limit:]))}

@app.get(
    "/api/v1/event-log",
    dependencies=[Depends(require_api_key)],
)
def event_log(
    limit: int = Query(default=100, ge=1, le=1000),
    severity: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    source: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    lifecycle_status: str | None = Query(default=None),
    hours: int | None = Query(default=None, ge=1, le=8760),
    reader_id: str = Query(default="owner", min_length=1, max_length=64),
    unread_only: bool = Query(default=False),
) -> list[dict[str, Any]]:
    since = None
    if hours is not None:
        since = (
            datetime.now().astimezone() - timedelta(hours=hours)
        ).isoformat(timespec="seconds")

    return EVENT_STORE.list_for_reader(
        reader_id=reader_id,
        unread_only=unread_only,
        limit=limit,
        severity=severity,
        event_type=event_type,
        source=source,
        entity_id=entity_id,
        lifecycle_status=lifecycle_status,
        since=since,
    )

@app.get(
    "/api/v1/event-log/summary",
    dependencies=[Depends(require_api_key)],
)
def event_log_summary(
    hours: int | None = Query(default=24, ge=1, le=8760),
) -> dict[str, Any]:
    since = None
    if hours is not None:
        since = (
            datetime.now().astimezone() - timedelta(hours=hours)
        ).isoformat(timespec="seconds")

    return {
        "hours": hours,
        **EVENT_STORE.summary(since=since),
    }

@app.get(
    "/api/v1/event-log/unread-summary",
    dependencies=[Depends(require_api_key)],
)
def event_log_unread_summary(
    reader_id: str = Query(default="owner", min_length=1, max_length=64),
    hours: int | None = Query(default=None, ge=1, le=8760),
) -> dict[str, Any]:
    since = None
    if hours is not None:
        since = (
            datetime.now().astimezone() - timedelta(hours=hours)
        ).isoformat(timespec="seconds")
    return EVENT_STORE.unread_summary(reader_id=reader_id, since=since)

@app.get(
    "/api/v1/event-log/attention-summary",
    dependencies=[Depends(require_api_key)],
)
def event_log_attention_summary(
    reader_id: str = Query(default="owner", min_length=1, max_length=64),
) -> dict[str, Any]:
    """Riepilogo UI: non letti + critical ancora aperti."""
    return EVENT_STORE.attention_summary(reader_id=reader_id)

@app.post(
    "/api/v1/event-log/{event_id}/read",
    dependencies=[Depends(require_api_key)],
)
def event_log_mark_read(event_id: int, request: EventReadRequest) -> dict[str, Any]:
    if not EVENT_STORE.mark_read(reader_id=request.reader_id, event_id=event_id):
        raise HTTPException(status_code=404, detail="Evento non trovato")
    return {
        "ok": True,
        "event_id": event_id,
        "reader_id": request.reader_id,
    }

@app.post(
    "/api/v1/event-log/read-all",
    dependencies=[Depends(require_api_key)],
)
def event_log_mark_all_read(request: EventReadRequest) -> dict[str, Any]:
    up_to_event_id = EVENT_STORE.mark_all_read(reader_id=request.reader_id)
    return {
        "ok": True,
        "reader_id": request.reader_id,
        "up_to_event_id": up_to_event_id,
    }

@app.post(
    "/api/v1/event-log/{event_id}/acknowledge",
    dependencies=[Depends(require_api_key)],
)
def event_log_acknowledge(
    event_id: int,
    request: EventAcknowledgeRequest,
) -> dict[str, Any]:
    try:
        event = EVENT_STORE.acknowledge(
            reader_id=request.reader_id,
            event_id=event_id,
        )
    except ValueError as error:
        detail = str(error)
        if detail == "only_critical_events_can_be_acknowledged":
            raise HTTPException(
                status_code=409,
                detail="Solo gli eventi critici possono essere riconosciuti",
            ) from error
        if detail == "only_open_events_can_be_acknowledged":
            raise HTTPException(
                status_code=409,
                detail="L'evento non Ã¨ piÃ¹ attivo",
            ) from error
        raise
    if event is None:
        raise HTTPException(status_code=404, detail="Evento non trovato")
    EVENT_STORE.mark_read(reader_id=request.reader_id, event_id=event_id)
    return {
        "ok": True,
        "event_id": event_id,
        "reader_id": request.reader_id,
        "acknowledged": True,
        "acknowledged_at": event.get("acknowledged_at"),
        "lifecycle_status": event.get("lifecycle_status"),
        "severity": event.get("severity"),
    }

@app.get(
    "/api/v1/event-log/{event_id}/incident-context",
    dependencies=[Depends(require_api_key)],
)
def event_log_incident_context(
    event_id: int,
    reader_id: str = Query(default="owner", min_length=1, max_length=64),
) -> dict[str, Any]:
    """Diagnostica causale: espone relazioni giÃ  persistite dall'Event Monitor."""
    context = EVENT_STORE.incident_context(event_id, reader_id=reader_id)
    if context is None:
        raise HTTPException(status_code=404, detail="Evento non trovato")
    return _enrich_incident_context_paths(context)

@app.get(
    "/api/v1/event-log/{event_id}",
    dependencies=[Depends(require_api_key)],
)
def event_log_item(
    event_id: int,
    reader_id: str = Query(default="owner", min_length=1, max_length=64),
) -> dict[str, Any]:
    event = EVENT_STORE.get(event_id, reader_id=reader_id)
    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Evento non trovato",
        )
    return event

@app.get("/api/v1/metrics/qnap", dependencies=[Depends(require_api_key)])
def qnap_metrics(range: str = "6h") -> dict[str, Any]:
    selected = ALLOWED_METRIC_RANGES.get(range)
    if selected is None:
        raise HTTPException(
            status_code=400,
            detail="Intervallo non valido. Valori ammessi: 6h, 24h, 7d",
        )

    start, window = selected
    flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: {start})
  |> filter(fn: (r) =>
    r["_measurement"] == "qnap_system" and
    (
      r["_field"] == "cpu_usage_percent" or
      r["_field"] == "memory_used" or
      r["_field"] == "memory_total" or
      r["_field"] == "cpu_temperature_c" or
      r["_field"] == "system_temperature_c"
    )
  )
  |> aggregateWindow(every: {window}, fn: mean, createEmpty: false)
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> keep(columns: [
    "_time",
    "cpu_usage_percent",
    "memory_used",
    "memory_total",
    "cpu_temperature_c",
    "system_temperature_c"
  ])
  |> sort(columns: ["_time"])
"""

    rows = influx_query(flux)
    points = []

    for row in rows:
        memory_used = number_or_none(row.get("memory_used"))
        memory_total = number_or_none(row.get("memory_total"))
        memory_percent = None
        if memory_used is not None and memory_total not in (None, 0):
            memory_percent = (memory_used / memory_total) * 100.0

        points.append({
            "time": row.get("_time"),
            "cpu_percent": number_or_none(row.get("cpu_usage_percent")),
            "memory_percent": memory_percent,
            "cpu_temperature_c": number_or_none(row.get("cpu_temperature_c")),
            "system_temperature_c": number_or_none(
                row.get("system_temperature_c")
            ),
        })

    return {
        "source": "InfluxDB",
        "measurement": "qnap_system",
        "range": range,
        "window": window,
        "points": points,
    }

@app.get("/api/v1/metrics/network", dependencies=[Depends(require_api_key)])
def network_metrics(range: str = "6h") -> dict[str, Any]:
    selected = ALLOWED_METRIC_RANGES.get(range)
    if selected is None:
        raise HTTPException(
            status_code=400,
            detail="Intervallo non valido. Valori ammessi: 6h, 24h, 7d",
        )

    start, _window = selected
    statuses = network_port_status()
    errors = network_metric_totals(
        ["if_in_errors", "if_out_errors"],
        start,
    )
    discards = network_metric_totals(
        ["if_in_discards", "if_out_discards"],
        start,
    )
    speeds = network_port_speeds()

    all_ports = sorted(
        set(PORT_NAMES) | set(statuses) | set(errors) | set(discards) | set(speeds),
        key=port_sort_key,
    )

    topology = read_topology_for_enrichment() or {"nodes": [], "links": [], "port_assignments": []}
    switch_node = next(
        (
            node for node in topology.get("nodes", [])
            if str(node.get("id")) == "switch-principale"
            or str(node.get("name", "")).lower() == "switchprincipale"
        ),
        None,
    )
    switch_id = (
        str(switch_node.get("id"))
        if switch_node is not None
        else "switch-principale"
    )
    configured_ports = {
        int(item.get("port")): item
        for item in topology.get("port_assignments", [])
        if str(item.get("node_id")) == switch_id
    }

    ports = []
    for port_id in all_ports:
        port_number = port_sort_key(port_id)
        configured = configured_ports.get(port_number, {})
        oper_status = statuses.get(port_id)
        is_up = oper_status == 1
        role = str(configured.get("role", "access"))
        is_free = role in {"free", "ignored"} or (
            not configured and port_id in FREE_PORTS
        )

        ports.append({
            "node_id": switch_id,
            "port_number": port_number,
            "port_id": port_id,
            "name": configured.get(
                "label",
                PORT_NAMES.get(port_id, port_id),
            ),
            "oper_status": oper_status,
            "is_up": is_up,
            "is_free": is_free,
            "enabled": configured.get("enabled", True),
            "role": role,
            "monitor_link": configured.get("monitor_link", False),
            "expected_up": configured.get("expected_up", False),
            "alert_errors": configured.get("alert_errors", False),
            "alert_discards": configured.get("alert_discards", False),
            "error_threshold": configured.get("error_threshold", 1),
            "discard_threshold": configured.get(
                "discard_threshold",
                1,
            ),
            "device_id": configured.get("device_id"),
            "downstream_node_id": configured.get(
                "downstream_node_id"
            ),
            "health": (
                "ignored"
                if role == "ignored"
                else "free"
                if is_free
                else "up"
                if is_up
                else "down"
            ),
            "errors": errors.get(port_id, 0.0),
            "discards": discards.get(port_id, 0.0),
            "speed_bps": speeds.get(port_id),
        })

    return {
        "source": "InfluxDB",
        "measurement": "dlink_interfaces",
        "range": range,
        "ports": ports,
        "summary": {
            "ports_total": len(ports),
            "ports_up": sum(
                1 for port in ports
                if port["is_up"] and not port["is_free"]
            ),
            "ports_down": sum(
                1 for port in ports
                if not port["is_up"] and not port["is_free"]
            ),
            "ports_free": sum(1 for port in ports if port["is_free"]),
            "ports_alert": sum(
                1
                for port in ports
                if port["enabled"]
                and port["role"] not in {"free", "ignored"}
                and not port["is_free"]
                and (
                    (
                        port["monitor_link"]
                        and port["expected_up"]
                        and not port["is_up"]
                    )
                    or (
                        port["alert_errors"]
                        and port["errors"] >= port["error_threshold"]
                    )
                    or (
                        port["alert_discards"]
                        and port["discards"] >= port["discard_threshold"]
                    )
                )
            ),
            "errors_total": sum(port["errors"] for port in ports),
            "discards_total": sum(port["discards"] for port in ports),
        },
    }

@app.get(
    "/api/v1/metrics/network/ports/{node_id}/{port_number}",
    dependencies=[Depends(require_api_key)],
)
def network_port_metrics(
    node_id: str,
    port_number: int,
    range: str = "6h",
) -> dict[str, Any]:
    selected = ALLOWED_METRIC_RANGES.get(range)
    if selected is None:
        raise HTTPException(status_code=400, detail="Intervallo non valido. Valori ammessi: 6h, 24h, 7d")
    if port_number < 1 or port_number > 256:
        raise HTTPException(status_code=400, detail="Numero porta non valido")
    topology = network_topology()
    node = next((item for item in topology.get("nodes", []) if str(item.get("id")) == node_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail="Apparato di rete non trovato")
    assignment = next((item for item in topology.get("port_assignments", []) if str(item.get("node_id")) == node_id and int(item.get("port", 0) or 0) == port_number), {})
    start, window = selected
    port_id = f"port{port_number}"
    flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: {start})
  |> filter(fn: (r) => r["_measurement"] == "dlink_interfaces")
  |> filter(fn: (r) => r["if_description"] == "{port_id}")
  |> filter(fn: (r) => r["_field"] == "if_in_octets" or r["_field"] == "if_out_octets")
  |> derivative(unit: 1s, nonNegative: true)
  |> map(fn: (r) => ({{r with _value: float(v: r._value) * 8.0}}))
  |> aggregateWindow(every: {window}, fn: mean, createEmpty: false)
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> keep(columns: ["_time", "if_in_octets", "if_out_octets"])
  |> sort(columns: ["_time"])
"""
    points = [{
        "time": row.get("_time"),
        "rx_bps": number_or_none(row.get("if_in_octets")),
        "tx_bps": number_or_none(row.get("if_out_octets")),
    } for row in influx_query(flux)]
    statuses = network_port_status()
    speeds = network_port_speeds()
    errors = network_metric_totals(["if_in_errors", "if_out_errors"], start)
    discards = network_metric_totals(["if_in_discards", "if_out_discards"], start)
    oper_status = statuses.get(port_id)
    return {
        "source": "InfluxDB",
        "measurement": "dlink_interfaces",
        "range": range,
        "window": window,
        "node_id": node_id,
        "node_name": node.get("name") or node_id,
        "port_number": port_number,
        "port_id": port_id,
        "name": assignment.get("label") or PORT_NAMES.get(port_id, f"Porta {port_number}"),
        "is_up": oper_status == 1,
        "oper_status": oper_status,
        "speed_bps": speeds.get(port_id),
        "errors": errors.get(port_id, 0.0),
        "discards": discards.get(port_id, 0.0),
        "points": points,
    }

@app.get("/api/v1/metrics/fritz-network", dependencies=[Depends(require_api_key)])
def fritz_network_metrics(range: str = "6h") -> dict[str, Any]:
    selected = ALLOWED_METRIC_RANGES.get(range)
    if selected is None:
        raise HTTPException(
            status_code=400,
            detail="Intervallo non valido. Valori ammessi: 6h, 24h, 7d",
        )

    start, window = selected

    wan_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: {start})
  |> filter(fn: (r) => r["_measurement"] == "fritz_wan")
  |> filter(fn: (r) =>
    r["_field"] == "rx_bits_per_second" or
    r["_field"] == "tx_bits_per_second"
  )
  |> aggregateWindow(every: {window}, fn: mean, createEmpty: false)
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> keep(columns: ["_time", "rx_bits_per_second", "tx_bits_per_second"])
  |> sort(columns: ["_time"])
"""

    current_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "fritz_wan")
  |> filter(fn: (r) =>
    r["_field"] == "internet_connected" or
    r["_field"] == "uptime_seconds" or
    r["_field"] == "total_bytes_received" or
    r["_field"] == "total_bytes_sent"
  )
  |> last()
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
"""

    lan_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: {start})
  |> filter(fn: (r) => r["_measurement"] == "fritz_lan")
  |> filter(fn: (r) =>
    r["_field"] == "bytes_received" or
    r["_field"] == "bytes_sent"
  )
  |> difference(nonNegative: true)
  |> aggregateWindow(every: {window}, fn: sum, createEmpty: false)
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
  |> keep(columns: ["_time", "bytes_received", "bytes_sent"])
  |> sort(columns: ["_time"])
"""

    dsl_current_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "fritz_dsl")
  |> filter(fn: (r) =>
    r["_field"] == "link_up" or
    r["_field"] == "downstream_current_kbps" or
    r["_field"] == "upstream_current_kbps"
  )
  |> last()
  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")
"""

    fritz_system_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "fritz_system")
  |> filter(fn: (r) => r["_field"] == "uptime_seconds")
  |> last()
"""

    wlan_flux = f"""from(bucket: "{INFLUX_BUCKET}")
  |> range(start: -10m)
  |> filter(fn: (r) => r["_measurement"] == "fritz_wlan")
  |> filter(fn: (r) =>
    r["_field"] == "associations" or
    r["_field"] == "radio_up" or
    r["_field"] == "channel"
  )
  |> filter(fn: (r) =>
    r["frequency_band"] == "2.4 GHz" or
    r["frequency_band"] == "5 GHz"
  )
  |> group(columns: ["frequency_band", "_field"])
  |> last()
  |> pivot(
      rowKey: ["frequency_band"],
      columnKey: ["_field"],
      valueColumn: "_value"
  )
  |> keep(columns: [
      "frequency_band",
      "associations",
      "radio_up",
      "channel"
  ])
  |> sort(columns: ["frequency_band"])
"""

    wan_rows = influx_query(wan_flux)
    current_rows = influx_query(current_flux)
    lan_rows = influx_query(lan_flux)
    dsl_current_rows = influx_query(dsl_current_flux)
    fritz_system_rows = influx_query(fritz_system_flux)
    wlan_rows = influx_query(wlan_flux)

    wan_points = [
        {
            "time": row.get("_time"),
            "download_bps": number_or_none(
                row.get("rx_bits_per_second")
            ),
            "upload_bps": number_or_none(
                row.get("tx_bits_per_second")
            ),
        }
        for row in wan_rows
    ]

    lan_points = [
        {
            "time": row.get("_time"),
            "received_bytes": number_or_none(
                row.get("bytes_received")
            ),
            "sent_bytes": number_or_none(
                row.get("bytes_sent")
            ),
        }
        for row in lan_rows
    ]

    current = {
        "internet_connected": None,
        "uptime_seconds": None,
        "total_bytes_received": None,
        "total_bytes_sent": None,
        "dsl_link_up": None,
        "dsl_downstream_mbps": None,
        "dsl_upstream_mbps": None,
        "fritz_uptime_seconds": None,
    }
    for row in current_rows:
        for key in (
            "internet_connected",
            "uptime_seconds",
            "total_bytes_received",
            "total_bytes_sent",
        ):
            value = number_or_none(row.get(key))
            if value is not None:
                current[key] = value

    for row in dsl_current_rows:
        link_up = number_or_none(row.get("link_up"))
        downstream = number_or_none(row.get("downstream_current_kbps"))
        upstream = number_or_none(row.get("upstream_current_kbps"))

        if link_up is not None:
            current["dsl_link_up"] = link_up
        if downstream is not None:
            current["dsl_downstream_mbps"] = downstream / 1000.0
        if upstream is not None:
            current["dsl_upstream_mbps"] = upstream / 1000.0

    for row in fritz_system_rows:
        value = number_or_none(row.get("_value"))
        if value is not None:
            current["fritz_uptime_seconds"] = value

    wlans = []
    for row in wlan_rows:
        wlans.append({
            "frequency_band": row.get("frequency_band"),
            "associations": number_or_none(
                row.get("associations")
            ),
            "radio_up": number_or_none(row.get("radio_up")),
            "channel": number_or_none(row.get("channel")),
        })

    return {
        "source": "InfluxDB",
        "range": range,
        "window": window,
        "current": current,
        "wan_points": wan_points,
        "lan_points": lan_points,
        "wlans": wlans,
    }

def security_sensor_snapshot() -> dict[str, Any]:
    data = load_json(FILES["security_sensor"], {})
    if not isinstance(data, dict):
        return {}
    return data

def security_device_from_snapshot(mac: str) -> dict[str, Any] | None:
    wanted = normalize_mac(mac)
    snapshot = security_sensor_snapshot()
    devices = snapshot.get("devices", []) if isinstance(snapshot, dict) else []
    if not isinstance(devices, list):
        return None
    for item in devices:
        if isinstance(item, dict) and normalize_mac(item.get("mac")) == wanted:
            return item
    return None

@app.get("/api/v1/security/summary", dependencies=[Depends(require_api_key)])
def security_summary() -> dict[str, Any]:
    snapshot = security_sensor_snapshot()
    if not snapshot:
        return {
            "available": False,
            "status": "not_available",
            "message": "Security Sensor non ha ancora prodotto telemetria.",
        }
    return {"available": True, **snapshot}

@app.get("/api/v1/security/devices", dependencies=[Depends(require_api_key)])
def security_devices() -> dict[str, Any]:
    snapshot = security_sensor_snapshot()
    devices = snapshot.get("devices", []) if isinstance(snapshot, dict) else []
    return {
        "available": bool(snapshot),
        "generated_at": snapshot.get("generated_at") if isinstance(snapshot, dict) else None,
        "window_hours": snapshot.get("window_hours") if isinstance(snapshot, dict) else None,
        "devices": devices if isinstance(devices, list) else [],
    }

@app.get("/api/v1/security/devices/{mac}", dependencies=[Depends(require_api_key)])
def security_device(mac: str) -> dict[str, Any]:
    wanted = normalize_mac(mac)
    item = security_device_from_snapshot(wanted)
    if item is None:
        snapshot = security_sensor_snapshot()
        return {
            "available": bool(snapshot),
            "observed": False,
            "mac": wanted,
            "generated_at": snapshot.get("generated_at") if isinstance(snapshot, dict) else None,
            "window_hours": snapshot.get("window_hours") if isinstance(snapshot, dict) else None,
        }
    snapshot = security_sensor_snapshot()
    return {
        "available": True,
        "observed": True,
        "generated_at": snapshot.get("generated_at"),
        "window_hours": snapshot.get("window_hours"),
        "coverage": snapshot.get("coverage"),
        "device": item,
    }

@app.get("/api/v1/system-mode", dependencies=[Depends(require_api_key)])
def system_mode() -> dict[str, Any]:
    return load_json(FILES["mode"], {"mode": "normal", "changed_at": None})

def maintenance_request(
    path: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    if not MAINTENANCE_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="SENTINEL_MAINTENANCE_API_KEY non configurata",
        )

    payload = None
    headers = {
        "X-Maintenance-Key": MAINTENANCE_API_KEY,
        "Accept": "application/json",
    }
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        f"{MAINTENANCE_URL}{path}",
        data=payload,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        try:
            decoded = json.loads(details)
            message = decoded.get("detail", details)
        except Exception:
            message = details
        raise HTTPException(status_code=exc.code, detail=message) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Servizio maintenance non raggiungibile: {exc}",
        ) from exc

@app.get("/api/v1/backups", dependencies=[Depends(require_api_key)])
def maintenance_backups(limit: int = Query(default=20, ge=1, le=100)) -> Any:
    return maintenance_request(f"/api/v1/backups?limit={limit}")

@app.get("/api/v1/backups/status", dependencies=[Depends(require_api_key)])
def maintenance_backup_status() -> Any:
    return maintenance_request("/api/v1/backups/status")

@app.post(
    "/api/v1/backups",
    dependencies=[Depends(require_api_key)],
    status_code=202,
)
def maintenance_create_backup() -> Any:
    return maintenance_request("/api/v1/backups", method="POST")

@app.get(
    "/api/v1/backups/{backup_id}",
    dependencies=[Depends(require_api_key)],
)
def maintenance_backup_detail(backup_id: str) -> Any:
    safe_id = urllib.parse.quote(backup_id, safe="")
    return maintenance_request(f"/api/v1/backups/{safe_id}")

# --- V1 administrative security extension (no monitoring semantics) ---
@app.get(
    "/api/v1/admin/credentials",
    dependencies=[Depends(require_api_key), Depends(require_admin_key)],
)
def admin_credentials() -> Any:
    return maintenance_request("/api/v1/credentials")

@app.post(
    "/api/v1/admin/credentials/{credential_key}/reveal",
    dependencies=[Depends(require_api_key), Depends(require_admin_key)],
)
def admin_reveal_credential(credential_key: str) -> Any:
    safe_key = urllib.parse.quote(credential_key, safe="")
    return maintenance_request(f"/api/v1/credentials/{safe_key}/reveal", method="POST")

@app.put(
    "/api/v1/admin/credentials/{credential_key}",
    dependencies=[Depends(require_api_key), Depends(require_admin_key)],
)
def admin_update_credential(
    credential_key: str,
    payload: dict[str, Any] = Body(...),
) -> Any:
    safe_key = urllib.parse.quote(credential_key, safe="")
    return maintenance_request(
        f"/api/v1/credentials/{safe_key}",
        method="PUT",
        body=payload,
    )
