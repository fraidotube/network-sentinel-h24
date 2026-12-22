from __future__ import annotations
import csv, io, json, os, sqlite3, subprocess, time, urllib.request, urllib.parse
from datetime import datetime
from pathlib import Path
from event_store import EventStore

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
DB = EventStore(DATA_DIR / "sentinel_events.db")
STATE_FILE = DATA_DIR / "service_monitor_state.json"
RECOVERY_FLAG_FILE = DATA_DIR / "recovery_mode.json"
NOTIFICATION_SETTINGS_FILE = DATA_DIR / "notification_settings.json"
QUIET_MODE_FILE = DATA_DIR / "quiet_mode.json"
TOPOLOGY_FILE = DATA_DIR / "network_topology.json"
KUMA_STATUS_FILE = DATA_DIR / "kuma_status.json"
KUMA_POLICIES_FILE = DATA_DIR / "kuma_service_policies.json"
KUMA_BINDINGS_FILE = DATA_DIR / "kuma_device_bindings.json"
MONITORING_STATUS_FILE = DATA_DIR / "monitoring_status.json"
EVENT_MONITOR_VERSION = "2.0.0-alpha5"
REACHABILITY_FILE = DATA_DIR / "reachability.json"
AUTHORIZED_FILE = DATA_DIR / "authorized_hosts.json"
STATE_NOTIFICATIONS_FILE = DATA_DIR / "state_notifications.json"
PENDING_DEVICES_FILE = DATA_DIR / "pending_devices.json"
DISCOVERY_DECISIONS_FILE = DATA_DIR / "device_discovery_decisions.json"
SYSTEM_MODE_FILE = DATA_DIR / "system_mode.json"
SECURITY_OUTBOX_FILE = DATA_DIR / "security_alert_outbox.sqlite3"

INTERVAL = int(os.getenv("MONITOR_INTERVAL", "30"))
CONFIRM_FAILURES = int(os.getenv("CONFIRM_FAILURES", "2"))
CONFIRM_RECOVERIES = int(os.getenv("CONFIRM_RECOVERIES", "2"))
STALE_REACHABILITY = int(os.getenv("STALE_REACHABILITY_SECONDS", "120"))
OUTAGE_GAP_SECONDS = int(os.getenv("OUTAGE_GAP_SECONDS", "180"))
RECOVERY_STABILIZATION_SECONDS = int(os.getenv("RECOVERY_STABILIZATION_SECONDS", "120"))
RECOVERY_REQUIRED_HEALTHY_CYCLES = int(os.getenv("RECOVERY_REQUIRED_HEALTHY_CYCLES", "2"))
SECURITY_INFO_RETENTION_DAYS = max(1, int(os.getenv("SECURITY_INFO_RETENTION_DAYS", "90")))
SECURITY_CRITICAL_POLICY_ENABLED = os.getenv("SECURITY_CRITICAL_POLICY_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
SECURITY_CRITICAL_SIGNATURE_IDS = {
    value.strip() for value in os.getenv("SECURITY_CRITICAL_SIGNATURE_IDS", "").split(",") if value.strip()
}
DEVICE_CONFIRM_FAILURES = int(os.getenv("DEVICE_CONFIRM_FAILURES", "5"))
DEVICE_CONFIRM_RECOVERIES = int(os.getenv("DEVICE_CONFIRM_RECOVERIES", "2"))

# Controlli hardware NAS migrati da Grafana Alerting.
# Le soglie predefinite coincidono con le regole Grafana attualmente operative.
NAS_ALERT_CONFIRM_SECONDS = int(os.getenv("NAS_ALERT_CONFIRM_SECONDS", "300"))
NAS_CPU_TEMP_MAX_C = float(os.getenv("NAS_CPU_TEMP_MAX_C", "60"))
NAS_CPU_USAGE_MAX_PERCENT = float(os.getenv("NAS_CPU_USAGE_MAX_PERCENT", "85"))
NAS_MEMORY_USAGE_MAX_PERCENT = float(os.getenv("NAS_MEMORY_USAGE_MAX_PERCENT", "90"))
NAS_VOLUME_USAGE_MAX_PERCENT = float(os.getenv("NAS_VOLUME_USAGE_MAX_PERCENT", "90"))
NAS_DISK_TEMP_MAX_C = float(os.getenv("NAS_DISK_TEMP_MAX_C", "55"))
NAS_METRIC_MAX_AGE_SECONDS = int(os.getenv("NAS_METRIC_MAX_AGE_SECONDS", "300"))

NAS_HARDWARE_KEYS = {
    "nas_cpu_temperature",
    "nas_cpu_usage",
    "nas_memory_usage",
    "nas_volume_usage",
    "nas_disk_temperature",
}
CHECK_DETAILS = {}

INFLUX_URL = os.getenv("INFLUX_URL", "http://influxdb:8086").rstrip("/")
INFLUX_ORG = os.getenv("INFLUX_ORG", "CeccaHome")
INFLUX_BUCKET = os.getenv("INFLUX_BUCKET", "network_sentinel")
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN", "")
API_URL = os.getenv("API_URL", "http://sentinel-api:8088/health")
GRAFANA_URL = os.getenv("GRAFANA_HEALTH_URL", "http://grafana:3000/api/health")
FRITZ_IP = os.getenv("FRITZ_ADDRESS", "192.168.10.1")
SWITCH_IP = os.getenv("SWITCH_ADDRESS", "192.168.10.250")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
FCM_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")

def now():
    return datetime.now().astimezone()

def load_state():
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def save_state(data):
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)

def normalize_text(value):
    return " ".join(
        "".join(ch.lower() if ch.isalnum() else " " for ch in str(value or "")).split()
    )


def normalize_mac(value):
    return str(value or "").upper().replace("-", ":").strip()


def authorized_names():
    try:
        raw = json.loads(AUTHORIZED_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    hosts = raw.get("authorized_hosts", {}) if isinstance(raw, dict) else {}
    if not isinstance(hosts, dict):
        return {}
    result = {}
    for mac, details in hosts.items():
        details = details if isinstance(details, dict) else {}
        result[normalize_mac(mac)] = str(details.get("nickname") or "").strip()
    return result


def reachability_devices():
    try:
        raw = json.loads(REACHABILITY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}
    devices = raw.get("devices", {}) if isinstance(raw, dict) else {}
    return devices if isinstance(devices, dict) else {}



def pending_devices():
    raw = load_json_file(PENDING_DEVICES_FILE, [])
    result = {}
    if isinstance(raw, list):
        for row in raw:
            if not isinstance(row, dict):
                continue
            mac = normalize_mac(row.get("mac"))
            if mac:
                result[mac] = row
    return result


def ignored_discoveries():
    raw = load_json_file(DISCOVERY_DECISIONS_FILE, {"devices": {}})
    devices = raw.get("devices", {}) if isinstance(raw, dict) else {}
    if not isinstance(devices, dict):
        return set()
    return {
        normalize_mac(mac)
        for mac, details in devices.items()
        if normalize_mac(mac) and isinstance(details, dict)
        and str(details.get("decision", "")).lower() == "ignored"
    }


def emergency_active():
    raw = load_json_file(SYSTEM_MODE_FILE, {})
    return isinstance(raw, dict) and str(raw.get("mode", "normal")).lower() == "emergency"


def topology_free_port_observations():
    topology = load_topology()
    nodes, _ = topology_runtime()
    switch_id = next((node_id for node_id, node in nodes.items() if node.get("snmp_profile") == "dlink_dgs1100_08pv2_a1"), None)
    if not switch_id:
        return {}
    states = dlink_port_states()
    result = {}
    for assignment in topology.get("port_assignments", []):
        if str(assignment.get("node_id")) != switch_id:
            continue
        if bool(assignment.get("expected_up", False)):
            continue
        if str(assignment.get("role", "access")) in {"ignored", "sensor"}:
            continue
        # Una porta e' considerata realmente libera solo se la topologia non
        # contiene alcuna relazione esplicita. L'assegnazione manuale di un
        # dispositivo/nodo da parte dell'utente risolve quindi il drift senza
        # dedurre o riscrivere automaticamente la topologia.
        if normalize_mac(assignment.get("device_id")):
            continue
        if assignment.get("downstream_node_id") or assignment.get("upstream_node_id"):
            continue
        port = int(assignment.get("port", 0) or 0)
        if port <= 0 or port not in states:
            continue
        node = nodes.get(switch_id, {})
        label = str(assignment.get("label") or f"Porta {port}")
        result[f"{switch_id}:{port}"] = {
            "active": bool(states[port]),
            "node_id": switch_id,
            "node_name": str(node.get("name") or switch_id),
            "port": port,
            "label": label,
        }
    return result


def device_policies():
    raw = load_json_file(STATE_NOTIFICATIONS_FILE, {"devices": {}})
    devices = raw.get("devices", {}) if isinstance(raw, dict) else {}
    result = {}
    if not isinstance(devices, dict):
        return result
    for raw_mac, details in devices.items():
        mac = normalize_mac(raw_mac)
        if not mac:
            continue
        details = details if isinstance(details, dict) else {}
        impact = str(details.get("impact", "none")).strip().lower()
        if impact not in {"none", "info", "warning", "critical"}:
            impact = "none"
        result[mac] = {"enabled": bool(details.get("enabled", True)), "impact": impact}
    return result


def impact_severity(impact):
    return {"critical": "CRITICO", "warning": "ATTENZIONE"}.get(impact, "INFO")


def _down_port(state, node_id, port):
    key = f"port:{node_id}:{port}"
    service_state = state.get("services", {}).get(key, {})
    return (key, meta_for(key)[3]) if service_state.get("stable") is False else None


def active_upstream_down_port(state, start_node_id):
    topology = load_topology()
    current = str(start_node_id or "")
    visited = set()
    while current and current not in visited:
        visited.add(current)

        # Il primo apparato managed può usare una propria porta fisica come
        # porta principale verso la radice Sentinel. Se quella porta è
        # osservata DOWN, è una causa strutturale a monte per tutto il ramo.
        upstream_assignment = next(
            (
                a for a in topology.get("port_assignments", [])
                if str(a.get("node_id") or "") == current
                and str(a.get("upstream_node_id") or "")
                and a.get("enabled", True)
            ),
            None,
        )
        if upstream_assignment:
            found = _down_port(
                state,
                upstream_assignment.get("node_id"),
                upstream_assignment.get("port"),
            )
            if found:
                return found

        downstream_assignment = next((a for a in topology.get("port_assignments", []) if str(a.get("downstream_node_id") or "") == current and a.get("enabled", True)), None)
        if downstream_assignment:
            found = _down_port(state, downstream_assignment.get("node_id"), downstream_assignment.get("port"))
            if found:
                return found
            current = str(downstream_assignment.get("node_id") or "")
            continue
        link = next((l for l in topology.get("links", []) if l.get("enabled", True) and str(l.get("to_node") or "") == current), None)
        if not link:
            break
        if link.get("from_port") is not None:
            found = _down_port(state, link.get("from_node"), link.get("from_port"))
            if found:
                return found
        current = str(link.get("from_node") or "")
    return None


def structural_down_port_for_device(state, mac):
    wanted = normalize_mac(mac)
    if not wanted:
        return None
    topology = load_topology()
    infrastructure_node = next(
        (
            node for node in topology.get("nodes", [])
            if str(node.get("type") or "") in {"router", "switch", "access_point"}
            and normalize_mac(node.get("device_id")) == wanted
        ),
        None,
    )
    if infrastructure_node:
        upstream = active_upstream_down_port(state, infrastructure_node.get("id"))
        if upstream:
            return upstream
    direct = next((a for a in topology.get("port_assignments", []) if normalize_mac(a.get("device_id")) == wanted), None)
    if direct:
        found = _down_port(state, direct.get("node_id"), direct.get("port"))
        if found:
            return found
        upstream = active_upstream_down_port(state, direct.get("node_id"))
        if upstream:
            return upstream
    wireless = next((a for a in topology.get("wireless_assignments", []) if normalize_mac(a.get("device_id")) == wanted), None)
    if wireless:
        upstream = active_upstream_down_port(state, wireless.get("parent_node_id"))
        if upstream:
            return upstream
    passive = next((a for a in topology.get("passive_assignments", []) if normalize_mac(a.get("device_id")) == wanted), None)
    if passive:
        # Uno switch unmanaged/segmento passivo non ha stato proprio:
        # si eredita esclusivamente l'eventuale guasto verificato a monte.
        upstream = active_upstream_down_port(state, passive.get("parent_node_id"))
        if upstream:
            return upstream
    return None


def active_down_port_for_device(state, mac, device_name):
    structural = structural_down_port_for_device(state, mac)
    if structural:
        return structural
    return active_down_port_for_name(state, device_name)


def active_down_port_for_name(state, device_name):
    wanted = normalize_text(device_name)
    if not wanted:
        return None
    topology = load_topology()
    for assignment in topology.get("port_assignments", []):
        if not isinstance(assignment, dict):
            continue
        if not assignment.get("enabled", True) or not assignment.get("monitor_link", False):
            continue
        key = f"port:{assignment.get('node_id')}:{assignment.get('port')}"
        service_state = state.get("services", {}).get(key, {})
        if service_state.get("stable") is not False:
            continue
        label = str(assignment.get("label") or "").strip()
        normalized_label = normalize_text(label)
        if normalized_label and (normalized_label in wanted or wanted in normalized_label):
            return key, label
    return None


def is_correlated_service_label(state, label):
    wanted = normalize_text(label)
    if not wanted:
        return False
    topology = load_topology()
    for assignment in topology.get("port_assignments", []):
        if not isinstance(assignment, dict):
            continue
        key = f"port:{assignment.get('node_id')}:{assignment.get('port')}"
        service_state = state.get("services", {}).get(key, {})
        if service_state.get("stable") is not False:
            continue
        port_label = normalize_text(assignment.get("label"))
        if port_label and port_label in wanted:
            return True
    return False


def ping(ip):
    try:
        return subprocess.run(["ping","-c","1","-W","1",ip], stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=3, check=False).returncode == 0
    except Exception:
        return False

def http_ok(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return 200 <= r.status < 400
    except Exception:
        return False

def influx_rows(flux):
    req = urllib.request.Request(
        f"{INFLUX_URL}/api/v2/query?org={INFLUX_ORG}",
        data=flux.encode(), method="POST",
        headers={"Authorization":f"Token {INFLUX_TOKEN}",
                 "Content-Type":"application/vnd.flux","Accept":"application/csv"})
    with urllib.request.urlopen(req, timeout=10) as r:
        body = r.read().decode()
    return list(csv.DictReader(line for line in io.StringIO(body)
        if line.strip() and not line.startswith("#")))

def influx_last(measurement, field):
    flux = (
        f'from(bucket: "{INFLUX_BUCKET}")\n'
        f'  |> range(start: -10m)\n'
        f'  |> filter(fn: (r) => r._measurement == "{measurement}" and r._field == "{field}")\n'
        f'  |> last()'
    )
    try:
        rows = [r for r in influx_rows(flux) if r.get("_value") not in (None,"","_value")]
        return rows[-1] if rows else None
    except Exception:
        return None

def parse_influx_time(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except Exception:
        return None


def influx_number(measurement, field, max_age_seconds=NAS_METRIC_MAX_AGE_SECONDS):
    row = influx_last(measurement, field)
    if not row:
        return None

    measured_at = parse_influx_time(row.get("_time"))
    if measured_at is None:
        return None
    age = (now() - measured_at.astimezone()).total_seconds()
    if age < 0 or age > max_age_seconds:
        return None

    try:
        return float(row.get("_value"))
    except (TypeError, ValueError):
        return None


def nas_hardware_checks(influx_available):
    keys = {
        "nas_cpu_temperature": None,
        "nas_cpu_usage": None,
        "nas_memory_usage": None,
        "nas_volume_usage": None,
        "nas_disk_temperature": None,
    }
    if not influx_available:
        return keys

    cpu_temp = influx_number("qnap_system", "cpu_temperature_c")
    cpu_usage = influx_number("qnap_system", "cpu_usage_percent")
    memory_total = influx_number("qnap_system", "memory_total")
    memory_available = influx_number("qnap_system", "memory_available")
    volume_capacity = influx_number("qnap_system", "volume1_capacity_kib")
    volume_free = influx_number("qnap_system", "volume1_free_kib")

    disk_temperatures = {}
    for disk in range(1, 5):
        value = influx_number("qnap_system", f"disk{disk}_temperature")
        if value is not None:
            disk_temperatures[str(disk)] = value

    if cpu_temp is not None:
        keys["nas_cpu_temperature"] = cpu_temp <= NAS_CPU_TEMP_MAX_C
        CHECK_DETAILS["nas_cpu_temperature"] = {
            "value": round(cpu_temp, 2),
            "unit": "°C",
            "threshold": NAS_CPU_TEMP_MAX_C,
            "comparison": "maximum",
        }

    if cpu_usage is not None:
        keys["nas_cpu_usage"] = cpu_usage <= NAS_CPU_USAGE_MAX_PERCENT
        CHECK_DETAILS["nas_cpu_usage"] = {
            "value": round(cpu_usage, 2),
            "unit": "%",
            "threshold": NAS_CPU_USAGE_MAX_PERCENT,
            "comparison": "maximum",
        }

    if memory_total and memory_total > 0 and memory_available is not None:
        memory_usage = 100.0 * (memory_total - memory_available) / memory_total
        keys["nas_memory_usage"] = memory_usage <= NAS_MEMORY_USAGE_MAX_PERCENT
        CHECK_DETAILS["nas_memory_usage"] = {
            "value": round(memory_usage, 2),
            "unit": "%",
            "threshold": NAS_MEMORY_USAGE_MAX_PERCENT,
            "comparison": "maximum",
        }

    if volume_capacity and volume_capacity > 0 and volume_free is not None:
        volume_usage = 100.0 * (volume_capacity - volume_free) / volume_capacity
        keys["nas_volume_usage"] = volume_usage <= NAS_VOLUME_USAGE_MAX_PERCENT
        CHECK_DETAILS["nas_volume_usage"] = {
            "value": round(volume_usage, 2),
            "unit": "%",
            "threshold": NAS_VOLUME_USAGE_MAX_PERCENT,
            "comparison": "maximum",
        }

    # Il controllo aggregato e' verificabile soltanto se sono presenti tutti
    # i quattro dischi configurati. Un dato mancante non diventa un guasto.
    if len(disk_temperatures) == 4:
        hottest_disk, hottest_temp = max(
            disk_temperatures.items(), key=lambda item: item[1]
        )
        keys["nas_disk_temperature"] = hottest_temp <= NAS_DISK_TEMP_MAX_C
        CHECK_DETAILS["nas_disk_temperature"] = {
            "value": round(hottest_temp, 2),
            "unit": "°C",
            "threshold": NAS_DISK_TEMP_MAX_C,
            "comparison": "maximum",
            "disk": int(hottest_disk),
            "all_disks": {
                disk: round(value, 2)
                for disk, value in disk_temperatures.items()
            },
        }

    return keys


def bool_metric(measurement, field):
    row = influx_last(measurement, field)
    if not row:
        return None
    return str(row["_value"]).lower() in ("1","true","up","connected")

def dlink_port_states():
    flux = (
        f'from(bucket: "{INFLUX_BUCKET}")\n'
        f'  |> range(start: -10m)\n'
        f'  |> filter(fn: (r) => '
        f'r._measurement == "dlink_interfaces" '
        f'and r._field == "if_oper_status")\n'
        f'  |> group(columns: ["if_description"])\n'
        f'  |> last()\n'
        f'  |> keep(columns: ["if_description", "_value"])\n'
        f'  |> group()\n'
        f'  |> sort(columns: ["if_description"])'
    )
    result = {}
    try:
        rows = influx_rows(flux)
        for row in rows:
            port_id = str(row.get("if_description", "")).strip()
            value = row.get("_value")
            if (
                not port_id
                or port_id == "if_description"
                or value in (None, "", "_value")
            ):
                continue

            try:
                number = int(port_id.lower().replace("port", ""))
                result[number] = int(float(value)) == 1
            except Exception:
                continue
    except Exception as exc:
        print(f"Errore lettura stato porte D-Link: {exc}")
        return {}

    return result


def freshness(path, max_age):
    try:
        return time.time() - path.stat().st_mtime <= max_age
    except Exception:
        return False

def host_uptime():
    try:
        return float(Path("/host/proc/uptime").read_text().split()[0])
    except Exception:
        return None

def load_topology():
    try:
        data = json.loads(TOPOLOGY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def topology_is_available():
    try:
        data = json.loads(TOPOLOGY_FILE.read_text(encoding="utf-8"))
        return isinstance(data, dict) and isinstance(data.get("nodes"), list)
    except Exception:
        return False


def stale_topology_drift_keys(state, drift_now, topology_available):
    """Only a readable topology can prove a declared drift condition vanished."""
    if not topology_available:
        return []
    return [
        key for key, item in state.get("topology_drift", {}).items()
        if key not in drift_now and isinstance(item, dict) and item.get("open_event_id")
    ]


def topology_runtime():
    topology = load_topology()
    nodes = {
        str(node.get("id")): node
        for node in topology.get("nodes", [])
        if node.get("enabled", True)
    }
    parents = {}
    for link in topology.get("links", []):
        if not link.get("enabled", True):
            continue
        source = str(link.get("from_node", ""))
        target = str(link.get("to_node", ""))
        if source in nodes and target in nodes:
            parents[target] = source
    return nodes, parents


def sentinel_host_device_id():
    topology = load_topology()
    for node in topology.get("nodes", []):
        if str(node.get("type") or "") == "sentinel_host":
            return normalize_mac(node.get("device_id"))
    return ""


def infrastructure_node_for_device(mac):
    wanted = normalize_mac(mac)
    if not wanted:
        return ""
    topology = load_topology()
    for node in topology.get("nodes", []):
        if str(node.get("type") or "") in {"router", "switch", "access_point"} and normalize_mac(node.get("device_id")) == wanted:
            return str(node.get("id") or "")
    return ""


def device_parent_node_id(mac):
    wanted = normalize_mac(mac)
    topology = load_topology()
    infrastructure_node_id = ""
    for node in topology.get("nodes", []):
        if str(node.get("type") or "") in {"router", "switch", "access_point"} and normalize_mac(node.get("device_id")) == wanted:
            infrastructure_node_id = str(node.get("id") or "")
            break
    if infrastructure_node_id:
        for link in topology.get("links", []):
            if link.get("enabled", True) and str(link.get("to_node") or "") == infrastructure_node_id:
                return str(link.get("from_node") or "")
        return ""
    for assignment in topology.get("port_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            return str(assignment.get("node_id") or "")
    for assignment in topology.get("wireless_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            return str(assignment.get("parent_node_id") or "")
    for assignment in topology.get("passive_assignments", []):
        if normalize_mac(assignment.get("device_id")) == wanted:
            return str(assignment.get("parent_node_id") or "")
    return ""


def observation_path_verifiable(snapshot, mac):
    """True se il percorso strutturale dal device alla radice è osservabile.

    Un antenato esplicitamente DOWN o già Non verificabile rende il device
    non verificabile. Un nodo passivo/non monitorato non introduce da solo
    uno stato: si risale semplicemente al suo padre.
    """
    start = device_parent_node_id(mac)
    if not start:
        return True

    _, parents = topology_runtime()
    current = start
    visited = set()
    while current and current not in visited:
        visited.add(current)
        key = f"topology:{current}"
        if key in snapshot and snapshot.get(key) is not True:
            return False
        current = parents.get(current)
    return True


def load_json_file(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data
    except Exception:
        return default


def kuma_policy_map():
    data = load_json_file(KUMA_POLICIES_FILE, {})
    return data if isinstance(data, dict) else {}


def kuma_runtime_checks():
    data = load_json_file(KUMA_STATUS_FILE, {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    policies = kuma_policy_map()
    result = {}

    for monitor in monitors:
        monitor_type = str(monitor.get("type", "")).strip().lower()
        if monitor_type == "ping":
            continue
        if monitor.get("active", False) is not True:
            continue

        policy = policies.get(str(monitor.get("id")), {})
        if policy.get("alerts_enabled", True) is not True:
            continue

        status = str(monitor.get("status", "unknown")).lower()
        if status not in {"up", "down"}:
            continue

        monitor_id = int(monitor.get("id"))
        result[f"kuma:{monitor_id}"] = status == "up"

    return result


def kuma_monitor_by_id(monitor_id):
    data = load_json_file(KUMA_STATUS_FILE, {})
    monitors = data.get("monitors", []) if isinstance(data, dict) else []
    return next(
        (
            item for item in monitors
            if int(item.get("id", -1)) == int(monitor_id)
        ),
        {},
    )


def kuma_device_binding_for_monitor(monitor_id):
    data = load_json_file(KUMA_BINDINGS_FILE, {})
    if not isinstance(data, dict):
        return None
    try:
        wanted_id = int(monitor_id)
    except Exception:
        return None
    for raw_mac, binding in data.items():
        if not isinstance(binding, dict):
            continue
        for monitor in binding.get("monitors", []):
            if not isinstance(monitor, dict):
                continue
            try:
                current_id = int(monitor.get("id", -1))
            except Exception:
                continue
            if current_id == wanted_id:
                mac = normalize_mac(raw_mac)
                return {
                    "device_id": mac,
                    "binding": binding,
                    "monitor": monitor,
                }
    return None


def active_down_port_for_kuma_monitor(state, monitor_id):
    binding = kuma_device_binding_for_monitor(monitor_id)
    if not binding:
        return None
    return structural_down_port_for_device(state, binding.get("device_id"))


def kuma_key_for_label(state, label):
    for key in state.get("services", {}):
        if key.startswith("kuma:") and meta_for(key)[3] == label:
            return key
    return None


def correlated_parent_for_kuma_label(state, label):
    key = kuma_key_for_label(state, label)
    if not key:
        return None, None, None
    monitor_id = int(key.split(":", 1)[1])
    binding = kuma_device_binding_for_monitor(monitor_id)
    if binding:
        parent = active_down_port_for_kuma_monitor(state, monitor_id)
        return key, parent, "structural" if parent else None
    # Compatibilita' solo per monitor non ancora associati a un dispositivo.
    # Se esiste un binding, non si ricade mai sull'euristica del nome.
    fallback = active_down_port_for_name(state, label)
    return key, fallback, "legacy_label" if fallback else None


def parent_port_event_id(state, parent_port):
    if not parent_port:
        return None
    return state.get("services", {}).get(parent_port[0], {}).get("open_event_id")


def checks():
    influx = http_ok(f"{INFLUX_URL}/health")
    result = {
      "internet": bool_metric("fritz_wan","internet_connected") if influx else None,
      "dsl": bool_metric("fritz_dsl","link_up") if influx else None,
      "fritz": ping(FRITZ_IP),
      "api": http_ok(API_URL),
      "reachability": freshness(DATA_DIR/"reachability.json", STALE_REACHABILITY),
      "collector": influx_last("fritz_system","uptime_seconds") is not None if influx else None,
      "influxdb": influx,
      "grafana": http_ok(GRAFANA_URL),
    }
    CHECK_DETAILS.clear()
    result.update(nas_hardware_checks(influx))

    nodes, parents = topology_runtime()
    raw_nodes = {}
    for node_id, node in nodes.items():
        if not node.get("monitor", True):
            continue

        mode = str(node.get("monitoring_mode", "ping"))
        if mode == "disabled":
            continue

        ip = str(node.get("ip", "")).strip()

        # Lo stato generale del nodo resta basato sulla raggiungibilità.
        # Le metriche SNMP di dettaglio continuano a essere raccolte
        # da Telegraf secondo il profilo configurato sul NAS.
        raw_nodes[node_id] = ping(ip) if ip else None

    # Un apparato a valle non genera un allarme autonomo se un antenato è giù.
    # Rimane nello snapshot come None e viene rivalutato quando il monte torna.
    for node_id, current in raw_nodes.items():
        ancestor = parents.get(node_id)
        suppressed = False
        visited = set()
        while ancestor and ancestor not in visited:
            visited.add(ancestor)
            if raw_nodes.get(ancestor) is False:
                suppressed = True
                break
            ancestor = parents.get(ancestor)
        result[f"topology:{node_id}"] = None if suppressed else current

    topology = load_topology()
    dlink_states = dlink_port_states() if influx else {}
    switch_id = next(
        (
            node_id for node_id, node in nodes.items()
            if node.get("snmp_profile")
            == "dlink_dgs1100_08pv2_a1"
        ),
        None,
    )

    if switch_id and raw_nodes.get(switch_id) is not False:
        for assignment in topology.get("port_assignments", []):
            if str(assignment.get("node_id")) != switch_id:
                continue
            if not assignment.get("enabled", True):
                continue
            if not assignment.get("monitor_link", False):
                continue
            if not assignment.get("expected_up", False):
                continue
            if str(assignment.get("role", "access")) in {
                "free",
                "ignored",
            }:
                continue

            port = int(assignment.get("port", 0) or 0)
            if port > 0:
                port_state = dlink_states.get(port)
                if port_state is None:
                    print(
                        "Stato SNMP non disponibile per "
                        f"{switch_id} porta {port}"
                    )
                result[f"port:{switch_id}:{port}"] = port_state

    kuma_checks = kuma_runtime_checks()
    for key in list(kuma_checks):
        try:
            monitor_id = int(key.split(":", 1)[1])
        except Exception:
            continue
        binding = kuma_device_binding_for_monitor(monitor_id)
        if binding and not observation_path_verifiable(
            result,
            binding.get("device_id"),
        ):
            # La sorgente applicativa può risultare irraggiungibile perché il
            # percorso da Sentinel è interrotto: non trasformiamo dati mancanti
            # in un guasto autonomo del servizio.
            kuma_checks[key] = None
    result.update(kuma_checks)
    return result




def save_monitoring_status(snapshot):
    labels = {
        "internet": "Internet",
        "dsl": "DSL",
        "fritz": "FRITZ!Box",
        "api": "Sentinel API",
        "reachability": "Reachability",
        "collector": "Collector FRITZ!Box",
        "influxdb": "InfluxDB",
        "grafana": "Grafana",
        "nas_cpu_temperature": "CeccaNAS — Temperatura CPU",
        "nas_cpu_usage": "CeccaNAS — Utilizzo CPU",
        "nas_memory_usage": "CeccaNAS — Utilizzo RAM",
        "nas_volume_usage": "CeccaNAS — Spazio volume",
        "nas_disk_temperature": "CeccaNAS — Temperatura dischi",
    }

    influx_available = snapshot.get("influxdb") is True
    services = {}
    for key, value in snapshot.items():
        if value is True:
            state = "up"
            reason = None
        elif value is False:
            state = "down"
            reason = None
        else:
            state = "unknown"
            reason = (
                "dependency_influxdb_unavailable"
                if not influx_available and key in {"internet", "dsl", "collector"}
                else "not_verifiable"
            )

        if value is None and key in NAS_HARDWARE_KEYS:
            reason = (
                "dependency_influxdb_unavailable"
                if not influx_available
                else "metric_not_fresh_or_incomplete"
            )

        services[key] = {
            "label": labels.get(key, key),
            "state": state,
            "reason": reason,
            "details": CHECK_DETAILS.get(key, {}),
        }

    fcm_token_count = 0
    try:
        tokens_raw = json.loads((DATA_DIR / "fcm_tokens.json").read_text(encoding="utf-8"))
        tokens_map = tokens_raw.get("tokens", {}) if isinstance(tokens_raw, dict) else {}
        if isinstance(tokens_map, dict):
            fcm_token_count = sum(
                1 for _, data in tokens_map.items()
                if not isinstance(data, dict) or data.get("enabled", True) is not False
            )
    except Exception:
        fcm_token_count = 0

    payload = {
        "updated_at": now().isoformat(timespec="seconds"),
        "producer": {
            "service": "sentinel-event-monitor",
            "version": EVENT_MONITOR_VERSION,
        },
        "notification_pipeline": {
            "authority": "event_monitor",
            "telegram": {
                "configured": bool(TELEGRAM_TOKEN and TELEGRAM_CHAT_ID),
            },
            "android": {
                "credentials_configured": bool(FCM_CREDENTIALS and Path(FCM_CREDENTIALS).exists()),
                "registered_devices": fcm_token_count,
            },
        },
        "dependencies": {
            "influxdb_available": influx_available,
        },
        "services": services,
    }
    tmp = MONITORING_STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(MONITORING_STATUS_FILE)

META = {
 "internet": ("network.internet", "CRITICO", "home_connectivity", "Connessione Internet"),
 "dsl": ("network.dsl", "CRITICO", "home_connectivity", "Collegamento DSL"),
 "fritz": ("service.fritzbox", "CRITICO", "home_network_core", "FRITZ!Box"),
 "api": ("service.api", "ATTENZIONE", "sentinel_services", "Sentinel API"),
 "reachability": ("service.reachability", "ATTENZIONE", "sentinel_services", "Reachability"),
 "collector": ("service.collector", "ATTENZIONE", "sentinel_services", "Collector FRITZ!Box"),
 "influxdb": ("service.influxdb", "CRITICO", "sentinel_services", "InfluxDB"),
 "grafana": ("service.grafana", "ATTENZIONE", "sentinel_services", "Grafana"),
 "nas_cpu_temperature": ("hardware.nas.cpu_temperature", "ATTENZIONE", "ceccanas_hardware", "CeccaNAS — Temperatura CPU elevata"),
 "nas_cpu_usage": ("hardware.nas.cpu_usage", "ATTENZIONE", "ceccanas_hardware", "CeccaNAS — Utilizzo CPU elevato"),
 "nas_memory_usage": ("hardware.nas.memory_usage", "ATTENZIONE", "ceccanas_hardware", "CeccaNAS — Utilizzo RAM elevato"),
 "nas_volume_usage": ("hardware.nas.volume_usage", "ATTENZIONE", "ceccanas_hardware", "CeccaNAS — Spazio volume quasi esaurito"),
 "nas_disk_temperature": ("hardware.nas.disk_temperature", "ATTENZIONE", "ceccanas_hardware", "CeccaNAS — Temperatura disco elevata"),
}


def meta_for(key):
    if key in META:
        return META[key]
    if key.startswith("kuma:"):
        monitor_id = int(key.split(":", 1)[1])
        monitor = kuma_monitor_by_id(monitor_id)
        name = monitor.get("name") or f"Servizio Kuma {monitor_id}"
        monitor_type = str(monitor.get("type", "servizio")).lower()
        target = str(monitor.get("target", "")).strip()

        type_label = {
            "web": "Web",
            "rtsp": "RTSP",
            "tcp": "TCP",
            "dns": "DNS",
        }.get(monitor_type, monitor_type.upper())

        correlation = (
            f"kuma_target:{target}"
            if target
            else f"kuma_service:{monitor_id}"
        )
        return (
            f"service.kuma.{monitor_type}",
            "ATTENZIONE",
            correlation,
            f"{name} — {type_label}",
        )

    if key.startswith("port:"):
        _, node_id, port_text = key.split(":", 2)
        port = int(port_text)
        topology = load_topology()
        node = next(
            (
                item for item in topology.get("nodes", [])
                if str(item.get("id")) == node_id
            ),
            {},
        )
        assignment = next(
            (
                item for item in topology.get("port_assignments", [])
                if str(item.get("node_id")) == node_id
                and int(item.get("port", 0)) == port
            ),
            {},
        )
        node_name = node.get("name") or node_id
        port_name = assignment.get("label") or f"Porta {port}"
        return (
            "network.switch_port",
            "ATTENZIONE",
            f"topology:{node_id}",
            f"{node_name} — {port_name}",
        )
    if key.startswith("topology:"):
        node_id = key.split(":", 1)[1]
        nodes, _ = topology_runtime()
        node = nodes.get(node_id, {})
        label = node.get("name") or node_id
        node_type = node.get("type", "apparato")
        severity = "CRITICO" if node_type == "router" else "ATTENZIONE"
        return (
            f"network.{node_type}",
            severity,
            f"topology:{node_id}",
            label,
        )
    return ("service.unknown", "ATTENZIONE", "unknown", key)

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


def notification_settings():
    try:
        raw = json.loads(
            NOTIFICATION_SETTINGS_FILE.read_text(encoding="utf-8")
        )
    except Exception:
        raw = {}

    result = {}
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


def quiet_mode_enabled():
    try:
        raw = json.loads(QUIET_MODE_FILE.read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    return bool(raw.get("enabled", False)) if isinstance(raw, dict) else False


def channel_enabled(channel, category):
    if quiet_mode_enabled():
        return False
    settings = notification_settings().get(channel, {})
    return bool(
        settings.get("enabled", True)
        and settings.get(category, True)
    )


def telegram(text, reply_markup=None):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return "not_configured", None
    try:
        payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
        data = urllib.parse.urlencode(payload).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data=data, timeout=10).read()
        return "sent", None
    except Exception as e:
        return "failed", str(e)


def notify(title, body, category="services", reply_markup=None):
    telegram_allowed = channel_enabled("telegram", category)
    fcm_allowed = channel_enabled("fcm", category)

    if telegram_allowed:
        t_status, t_error = telegram(f"{title}\n\n{body}", reply_markup=reply_markup)
    else:
        t_status, t_error = "disabled", None

    f_status, f_error = "disabled", None
    if not fcm_allowed:
        return t_status, t_error, f_status, f_error

    f_status = "not_configured"
    try:
        if FCM_CREDENTIALS and Path(FCM_CREDENTIALS).exists():
            import firebase_admin
            from firebase_admin import credentials, messaging
            if not firebase_admin._apps:
                firebase_admin.initialize_app(credentials.Certificate(FCM_CREDENTIALS))
            tokens_data = json.loads((DATA_DIR/"fcm_tokens.json").read_text())
            tokens = [t for t,d in tokens_data.get("tokens",{}).items()
                      if isinstance(d,dict) and d.get("enabled",True)]
            sent = 0
            for token in tokens:
                messaging.send(messaging.Message(
                    token=token,
                    notification=messaging.Notification(title=title, body=body),
                    data={"event":"service_state_batch","category":category}))
                sent += 1
            f_status = "sent" if sent else "no_recipients"
    except Exception as e:
        f_status, f_error = "failed", str(e)
    return t_status,t_error,f_status,f_error



def load_recovery_flag():
    try:
        data = json.loads(
            RECOVERY_FLAG_FILE.read_text(encoding="utf-8")
        )
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_recovery_flag(data):
    tmp = RECOVERY_FLAG_FILE.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(RECOVERY_FLAG_FILE)


def activate_recovery_flag(details):
    payload = {
        "active": True,
        "source": "sentinel_event_monitor",
        "updated_at": now().isoformat(timespec="seconds"),
        **details,
    }
    save_recovery_flag(payload)
    return payload


def clear_recovery_flag(report_event_id=None):
    payload = {
        "active": False,
        "source": "sentinel_event_monitor",
        "cleared_at": now().isoformat(timespec="seconds"),
        "report_event_id": report_event_id,
    }
    save_recovery_flag(payload)



def format_human_datetime(value):
    if not value:
        return "non disponibile"

    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone().strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return str(value)



def format_duration(seconds):
    if seconds is None or seconds < 0:
        return "non determinabile"

    seconds = int(seconds)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)

    parts = []
    if days:
        parts.append(f"{days}g")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if not parts:
        parts.append(f"{seconds}s")
    return " ".join(parts)


def build_recovery_report(
    *,
    interruption_started_at,
    recovery_detected_at,
    estimated_duration_seconds,
    snapshot,
    host_uptime_seconds,
):
    healthy = []
    unhealthy = []
    labels = {
        "internet": "Internet",
        "dsl": "DSL",
        "fritz": "FRITZ!Box",
        "api": "Sentinel API",
        "reachability": "Reachability",
        "collector": "Collector FRITZ!Box",
        "influxdb": "InfluxDB",
        "grafana": "Grafana",
        "switch": "SwitchPrincipale",
    }

    for key, value in snapshot.items():
        label = labels.get(key, key)
        if value is True:
            healthy.append(label)
        elif value is False:
            unhealthy.append(label)

    lines = [
        "Il monitoraggio domestico è tornato operativo.",
        "",
        f"Ultimo ciclo noto: {format_human_datetime(interruption_started_at)}",
        f"Ripristino rilevato: {format_human_datetime(recovery_detected_at)}",
        f"Durata stimata dell'interruzione: "
        f"{format_duration(estimated_duration_seconds)}",
        "",
        "Classificazione prudente:",
        "interruzione generale del monitoraggio domestico.",
    ]

    if host_uptime_seconds is not None:
        lines.extend([
            "",
            f"Uptime corrente del NAS: "
            f"{format_duration(host_uptime_seconds)}",
        ])

    if healthy:
        lines.extend([
            "",
            "Servizi operativi:",
            *[f"• {item}" for item in healthy],
        ])

    if unhealthy:
        lines.extend([
            "",
            "Servizi ancora non operativi:",
            *[f"• {item}" for item in unhealthy],
        ])
    else:
        lines.extend([
            "",
            "Tutti i servizi monitorati risultano operativi.",
        ])

    return "\n".join(lines)


def detect_startup_gap(state):
    last_cycle_at = state.get("last_cycle_at")
    if not last_cycle_at:
        return None

    try:
        previous = datetime.fromisoformat(last_cycle_at)
        current = now()
        gap = int((current - previous).total_seconds())
    except Exception:
        return None

    if gap < OUTAGE_GAP_SECONDS:
        return None

    return {
        "last_cycle_at": last_cycle_at,
        "recovery_detected_at": current.isoformat(timespec="seconds"),
        "estimated_duration_seconds": gap,
    }



def latest_open_monitoring_event_id():
    """Ritorna l'ultimo incidente di monitoring gia' aperto.

    Evita che restart/gap consecutivi generino piu'
    system.monitoring_interruption contemporaneamente aperti.
    """
    con = None
    try:
        import sqlite3
        con = sqlite3.connect("/data/sentinel_events.db")
        row = con.execute(
            """
            SELECT id
            FROM events
            WHERE event_type = 'system.monitoring_interruption'
              AND correlation_key = 'home_system_availability'
              AND lifecycle_status = 'open'
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
        return int(row[0]) if row else None
    except Exception:
        return None
    finally:
        if con is not None:
            con.close()


def restore_open_service_incidents(key, event_base, label, correlation_key, snapshot, ended_at, continuous_event_id):
    """Resolve persistent incidents; publish recovery only for continuous observation."""
    incidents = DB.resolve_open_events(
        "service", key, f"{event_base}.down", ended_at, continuous_event_id
    )
    if not incidents or continuous_event_id is None:
        return None

    latest = incidents[-1]
    continuous = next(
        (item for item in incidents if item["id"] == continuous_event_id), None
    )
    if continuous is None:
        return None
    return DB.record(
        event_type=f"{event_base}.restored",
        severity="RIPRISTINO",
        source="event_monitor",
        entity_type="service",
        entity_id=key,
        entity_name=label,
        previous_state="DOWN",
        new_state="UP",
        lifecycle_status="instant",
        ended_at=ended_at,
        duration_seconds=continuous.get("duration_seconds"),
        parent_event_id=latest["id"],
        correlation_key=correlation_key,
        notification_policy=latest.get("notification_policy") or "correlation_candidate",
        details={
            "snapshot": snapshot,
            "reconciled_open_incident_ids": [item["id"] for item in incidents],
        },
    )


def reconcile_persisted_service_state(db, key, event_base, item, last_cycle_at=None, observed_at=None):
    incidents = db.open_events("service", key, f"{event_base}.down")
    if not incidents:
        return {"incidents": [], "continuous_event_id": None}
    latest = incidents[-1]
    continuous_event_id = None
    same_persisted_incident = (
        item.get("open_event_id") == latest["id"]
        and item.get("started_at") == latest.get("started_at")
    )
    if same_persisted_incident and "continuous_open_event_id" in item:
        # Preserve the first continuity decision. Reconstructed state must not
        # become proof of continuous DOWN on a later UP observation.
        continuous_event_id = (
            latest["id"]
            if item.get("continuous_open_event_id") == latest["id"]
            else None
        )
    elif (
        item.get("stable") is False
        and same_persisted_incident
        and last_cycle_at
        and observed_at
    ):
        try:
            gap = (datetime.fromisoformat(observed_at) - datetime.fromisoformat(last_cycle_at)).total_seconds()
            if 0 <= gap <= max(INTERVAL * 2, 60):
                continuous_event_id = latest["id"]
        except (TypeError, ValueError):
            pass
    if not same_persisted_incident:
        item["stable"] = False
        item["candidate"] = False
        item["count"] = 0
        item["candidate_since"] = None
    item["open_event_id"] = latest["id"]
    item["started_at"] = latest.get("started_at")
    item["suppressed_by_port"] = latest.get("notification_policy") == "correlated_child"
    item["continuous_open_event_id"] = continuous_event_id
    return {"incidents": incidents, "continuous_event_id": continuous_event_id}


def consume_security_outbox(db=DB, path=SECURITY_OUTBOX_FILE, limit=100):
    """Persist pending Security observations before acknowledging the shared outbox row."""
    if not path.is_file():
        return 0
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=5000")
    try:
        pending = connection.execute(
            "SELECT event_uuid, first_seen, last_seen, repeat_count, revision, details_json "
            "FROM security_alerts WHERE delivered_at IS NULL ORDER BY first_seen, event_uuid LIMIT ?",
            (max(1, min(int(limit), 1000)),),
        ).fetchall()
        persisted = 0
        for item in pending:
            details = json.loads(item["details_json"] or "{}")
            observed = details.get("event") if isinstance(details.get("event"), dict) else {}
            device = details.get("device") if isinstance(details.get("device"), dict) else {}
            mac = str(device.get("mac") or "").strip()
            local_ip = str(observed.get("local_ip") or "").strip()
            entity_type = "device" if mac else ("network_endpoint" if local_ip else None)
            entity_id = mac or local_ip or None
            entity_name = str(device.get("name") or local_ip or "Security observation")
            details["aggregation"] = {
                "first_seen": item["first_seen"],
                "last_seen": item["last_seen"],
                "repeat_count": int(item["repeat_count"]),
                "window_seconds": int(details.get("aggregation_window_seconds") or 300),
            }
            signature_id = str(observed.get("signature_id") or "")
            promoted = SECURITY_CRITICAL_POLICY_ENABLED and signature_id in SECURITY_CRITICAL_SIGNATURE_IDS
            details["sentinel_policy"] = {
                "critical_policy_enabled": SECURITY_CRITICAL_POLICY_ENABLED,
                "promoted_by_signature_id": promoted,
            }
            db.record(
                event_uuid=item["event_uuid"],
                occurred_at=item["first_seen"],
                event_type="security.alert",
                severity="CRITICO" if promoted else "INFO",
                source="security_collector",
                entity_type=entity_type,
                entity_id=entity_id,
                entity_name=entity_name,
                lifecycle_status="instant",
                notification_policy="silent",
                channels_requested=[],
                details=details,
            )
            with connection:
                cursor = connection.execute(
                    "UPDATE security_alerts SET delivered_at=strftime('%s','now') "
                    "WHERE event_uuid=? AND revision=? AND delivered_at IS NULL",
                    (item["event_uuid"], item["revision"]),
                )
            if cursor.rowcount:
                persisted += 1
        return persisted
    finally:
        connection.close()


def process_discovery_poll(state, pending_recovery=None):
    """Apply one discovery snapshot without coupling it to topology availability."""
    pending = pending_devices()
    auth = set(authorized_names())
    ignored = ignored_discoveries()
    current_discovery = set(pending) - auth - ignored
    discoveries = state.setdefault("discoveries", {})
    for mac in sorted(current_discovery):
        dev = pending.get(mac, {})
        item = discoveries.setdefault(mac, {"open_event_id": None, "started_at": None, "notified": False})
        if item.get("open_event_id"):
            continue
        ts = now().isoformat(timespec="seconds")
        name = str(dev.get("hostname") or dev.get("name") or mac).strip() or mac
        details = {
            "ip": str(dev.get("ip") or "none"),
            "hostname": str(dev.get("hostname") or ""),
            "interface": dev.get("interface"),
        }
        event_id = DB.record(
            event_type="device.discovered",
            severity="INFO",
            source="event_monitor",
            entity_type="device",
            entity_id=mac,
            entity_name=name,
            previous_state=None,
            new_state="PENDING",
            lifecycle_status="open",
            started_at=ts,
            correlation_key=f"device_discovery:{mac}",
            notification_policy="centralized",
            channels_requested=["telegram", "fcm"],
            details=details,
        )
        item["open_event_id"], item["started_at"] = event_id, ts
        if pending_recovery is None and not emergency_active():
            keyboard = {
                "inline_keyboard": [
                    [{"text": "REGISTRA DISPOSITIVO", "callback_data": f"register|{mac}"}],
                    [{"text": "REGISTRA E ASSEGNA NOME", "callback_data": f"regname|{mac}"}],
                    [{"text": "LASCIA SCONOSCIUTO", "callback_data": f"ignore|{mac}"}],
                ]
            }
            t_status, t_error, f_status, f_error = notify(
                "Network Sentinel — NUOVO DISPOSITIVO",
                f"Dispositivo: {name}\nIP: {details['ip']}\nMAC: {mac}",
                "devices",
                reply_markup=keyboard,
            )
            DB.update_notification_result(
                event_id, ["telegram", "fcm"],
                t_status, t_error, f_status, f_error,
            )
            item["notified"] = True

    for mac, item in list(discoveries.items()):
        if mac in current_discovery or not isinstance(item, dict):
            continue
        if item.get("open_event_id"):
            ended_at = now().isoformat(timespec="seconds")
            duration = None
            if item.get("started_at"):
                try:
                    duration = int((now() - datetime.fromisoformat(item["started_at"])).total_seconds())
                except Exception:
                    pass
            DB.resolve(item["open_event_id"], ended_at, duration)
        item["open_event_id"], item["started_at"] = None, None
        item["notified"] = False
    return current_discovery


def main():
    state = load_state()
    state.setdefault("services", {})
    state.setdefault("devices", {})
    state.setdefault("discoveries", {})
    state.setdefault("topology_drift", {})
    state.setdefault("last_host_uptime", None)

    startup_gap = detect_startup_gap(state)
    shared_recovery = load_recovery_flag()
    pending_recovery = None

    if startup_gap:
        existing_monitoring_event_id = latest_open_monitoring_event_id()

        activate_recovery_flag(
            {
                "reason": "monitoring_gap",
                "last_cycle_at": startup_gap["last_cycle_at"],
                "detected_at": startup_gap["recovery_detected_at"],
                "estimated_gap_seconds":
                    startup_gap["estimated_duration_seconds"],
            }
        )
        pending_recovery = {
            **startup_gap,
            "started_monotonic": time.monotonic(),
            "healthy_cycles": 0,
            "incident_event_id": existing_monitoring_event_id or DB.record(
                event_type="system.monitoring_interruption",
                severity="CRITICO",
                source="event_monitor",
                entity_type="system",
                entity_id="home_monitoring",
                entity_name="Monitoraggio domestico",
                previous_state="AVAILABLE",
                new_state="UNAVAILABLE",
                lifecycle_status="open",
                started_at=startup_gap["last_cycle_at"],
                correlation_key="home_system_availability",
                notification_policy="recovery_report",
                details={
                    "detected_on_startup": True,
                    "estimated_duration_seconds":
                        startup_gap["estimated_duration_seconds"],
                },
            ),
        }

    print(
        f"Sentinel Event Monitor v{EVENT_MONITOR_VERSION} avviato - "
        "radice Sentinel + percorso di osservazione strutturale"
    )

    last_security_retention = 0.0
    while True:
        cycle_started_at = now()
        snapshot = checks()
        save_monitoring_status(snapshot)
        try:
            consume_security_outbox()
        except Exception as exc:
            print(f"Security outbox delivery deferred: {type(exc).__name__}", flush=True)
        if time.monotonic() - last_security_retention >= 86400:
            try:
                pruned = DB.prune_security_info(SECURITY_INFO_RETENTION_DAYS)
                if pruned:
                    print(f"Security INFO retention: {pruned} eventi scaduti rimossi.", flush=True)
                last_security_retention = time.monotonic()
            except Exception as exc:
                print(f"Security INFO retention deferred: {type(exc).__name__}", flush=True)
        changed = []
        topology_nodes, topology_parents = topology_runtime()

        up = host_uptime()
        old_up = state.get("last_host_uptime")
        if up is not None and old_up is not None and up + 60 < old_up:
            DB.record(
                event_type="system.nas_restarted",
                severity="CRITICO",
                source="event_monitor",
                entity_type="system",
                entity_id="ceccanas",
                entity_name="CeccaNAS",
                previous_state="RUNNING",
                new_state="RESTARTED",
                correlation_key="home_system_availability",
                notification_policy="correlation_candidate",
                details={
                    "previous_uptime_seconds": old_up,
                    "current_uptime_seconds": up,
                },
            )
            changed.append(("CeccaNAS", "RIAVVIATO", "CRITICO", None))

        for key, current in snapshot.items():
            if current is None:
                continue

            if key not in state["services"]:
                # Per i nuovi controlli NAS, uno stato gia' oltre soglia al
                # primo avvio deve essere confermato per cinque minuti e poi
                # notificato, non assunto come stato stabile iniziale.
                initial_stable = (
                    True
                    if key in NAS_HARDWARE_KEYS and current is False
                    else current
                )
                state["services"][key] = {
                    "stable": initial_stable,
                    "candidate": initial_stable,
                    "count": 0,
                    "candidate_since": None,
                    "open_event_id": None,
                    "started_at": None,
                }
            item = state["services"][key]
            item.setdefault("candidate_since", None)
            item.setdefault("suppressed_by_port", False)

            event_base, severity, corr, label = meta_for(key)
            # Persistent incidents are authoritative across monitor restarts.
            reconcile_persisted_service_state(
                DB,
                key,
                event_base,
                item,
                state.get("last_cycle_at"),
                cycle_started_at.isoformat(timespec="seconds"),
            )

            if item["stable"] == current:
                item["candidate"], item["count"] = current, 0
                item["candidate_since"] = None
                continue

            if item["candidate"] != current:
                item["candidate"], item["count"] = current, 1
                item["candidate_since"] = now().isoformat(timespec="seconds")
            else:
                item["count"] += 1

            if key in NAS_HARDWARE_KEYS and current is False:
                try:
                    candidate_age = (
                        now() - datetime.fromisoformat(item["candidate_since"])
                    ).total_seconds()
                except Exception:
                    candidate_age = 0
                if candidate_age < NAS_ALERT_CONFIRM_SECONDS:
                    continue
            else:
                needed = (
                    CONFIRM_RECOVERIES
                    if current
                    else CONFIRM_FAILURES
                )
                if item["count"] < needed:
                    continue

            item["stable"], item["count"] = current, 0
            item["candidate_since"] = None
            ts = now().isoformat(timespec="seconds")

            if not current:
                parent_port = None
                dependency = None
                if key.startswith("kuma:"):
                    monitor_id = int(key.split(":", 1)[1])
                    dependency = kuma_device_binding_for_monitor(monitor_id)
                    parent_port = active_down_port_for_kuma_monitor(state, monitor_id)
                notification_policy = (
                    "correlated_child" if parent_port else "correlation_candidate"
                )
                parent_id = parent_port_event_id(state, parent_port)
                details = {
                    "snapshot": snapshot,
                    "check": CHECK_DETAILS.get(key, {}),
                }
                if dependency:
                    details["dependency"] = {
                        "device_id": dependency.get("device_id"),
                        "source": "kuma_device_bindings",
                    }
                if parent_port:
                    details["correlated_parent"] = {
                        "service_key": parent_port[0],
                        "label": parent_port[1],
                    }
                eid = DB.record(
                    event_type=f"{event_base}.down",
                    severity=severity,
                    source="event_monitor",
                    entity_type="service",
                    entity_id=key,
                    entity_name=label,
                    previous_state="UP",
                    new_state="DOWN",
                    lifecycle_status="open",
                    started_at=ts,
                    parent_event_id=parent_id,
                    correlation_key=corr,
                    notification_policy=notification_policy,
                    details=details,
                )
                item["open_event_id"], item["started_at"] = eid, ts
                item["suppressed_by_port"] = bool(parent_port)
                changed.append((label, "DOWN", severity, eid))
            else:
                # Un ripristino pubblico deve esistere solo se era stato
                # aperto e mostrato il corrispondente allarme. Questo evita
                # ripristini orfani per stati derivati soppressi (es. collector
                # durante indisponibilita di InfluxDB).
                restore_id = restore_open_service_incidents(
                    key,
                    event_base,
                    label,
                    corr,
                    snapshot,
                    ts,
                    item.get("continuous_open_event_id"),
                )
                if restore_id is None:
                    item["open_event_id"], item["started_at"] = None, None
                    continue

                was_suppressed = bool(item.get("suppressed_by_port"))
                eid = restore_id
                item["open_event_id"], item["started_at"] = None, None
                item["suppressed_by_port"] = False
                if not was_suppressed:
                    changed.append(
                        (label, "RIPRISTINATO", "RIPRISTINO", eid)
                    )


        # V1.0.1 - Topology drift: una porta fisica dichiarata libera non viene
        # ignorata. Se SNMP la vede UP, Event Monitor apre un evento autonomo.
        drift_changes = []
        topology_available = topology_is_available()
        drift_now = topology_free_port_observations() if snapshot.get("influxdb") is True and topology_available else {}
        for key, observation in drift_now.items():
            item = state["topology_drift"].setdefault(key, {"open_event_id": None, "started_at": None})
            active = bool(observation.get("active"))
            ts = now().isoformat(timespec="seconds")
            entity_id = f"port:{observation['node_id']}:{observation['port']}"
            entity_name = f"{observation['node_name']} — {observation['label']}"
            if active and not item.get("open_event_id"):
                eid = DB.record(
                    event_type="topology.unexpected_port_link",
                    severity="ATTENZIONE",
                    source="event_monitor",
                    entity_type="network",
                    entity_id=entity_id,
                    entity_name=entity_name,
                    previous_state="DOWN",
                    new_state="UP",
                    lifecycle_status="open",
                    started_at=ts,
                    correlation_key=f"topology_drift:{key}",
                    notification_policy="centralized",
                    channels_requested=["telegram", "fcm"],
                    details={
                        "node_id": observation["node_id"],
                        "port": observation["port"],
                        "configured_label": observation["label"],
                        "expected_up": False,
                        "observed_up": True,
                    },
                )
                item["open_event_id"], item["started_at"] = eid, ts
                drift_changes.append((entity_name, "INATTESO", "ATTENZIONE", eid))
            elif not active and item.get("open_event_id"):
                duration = None
                if item.get("started_at"):
                    try:
                        duration = int((now() - datetime.fromisoformat(item["started_at"])).total_seconds())
                    except Exception:
                        pass
                parent_id = item.get("open_event_id")
                DB.resolve(parent_id, ts, duration)
                restored_eid = DB.record(
                    event_type="topology.unexpected_port_link.restored",
                    severity="RIPRISTINO",
                    source="event_monitor",
                    entity_type="network",
                    entity_id=entity_id,
                    entity_name=entity_name,
                    previous_state="UP",
                    new_state="DOWN",
                    lifecycle_status="instant",
                    ended_at=ts,
                    duration_seconds=duration,
                    parent_event_id=parent_id,
                    correlation_key=f"topology_drift:{key}",
                    notification_policy="centralized",
                    channels_requested=["telegram", "fcm"],
                    details={"node_id": observation["node_id"], "port": observation["port"]},
                )
                item["open_event_id"], item["started_at"] = None, None
                drift_changes.append((entity_name, "RISOLTO", "RIPRISTINO", restored_eid))

        # V2 Alpha2 - Se una discrepanza scompare perché la configurazione
        # topologica è stata corretta (per esempio una porta libera viene
        # riclassificata come sensor), la chiusura non può dipendere da un
        # cambio fisico DOWN. L'evento precedente va risolto perché la sua
        # condizione autorevole non esiste più.
        stale_drift_keys = stale_topology_drift_keys(state, drift_now, topology_available)
        current_topology = load_topology()
        current_nodes, _ = topology_runtime()
        for key in stale_drift_keys:
            item = state["topology_drift"].get(key, {})
            try:
                node_id, raw_port = key.rsplit(":", 1)
                port_number = int(raw_port)
            except Exception:
                node_id, port_number = key, 0
            assignment = next((
                row for row in current_topology.get("port_assignments", [])
                if str(row.get("node_id")) == node_id
                and int(row.get("port", 0) or 0) == port_number
            ), {})
            node = current_nodes.get(node_id, {})
            label = str(assignment.get("label") or f"Porta {port_number}")
            entity_id = f"port:{node_id}:{port_number}"
            entity_name = f"{str(node.get('name') or node_id)} — {label}"
            ts = now().isoformat(timespec="seconds")
            duration = None
            if item.get("started_at"):
                try:
                    duration = int((now() - datetime.fromisoformat(item["started_at"])).total_seconds())
                except Exception:
                    pass
            parent_id = item.get("open_event_id")
            DB.resolve(parent_id, ts, duration)
            restored_eid = DB.record(
                event_type="topology.unexpected_port_link.restored",
                severity="RIPRISTINO",
                source="event_monitor",
                entity_type="network",
                entity_id=entity_id,
                entity_name=entity_name,
                previous_state="UNEXPECTED",
                new_state="CONFIGURED",
                lifecycle_status="instant",
                ended_at=ts,
                duration_seconds=duration,
                parent_event_id=parent_id,
                correlation_key=f"topology_drift:{key}",
                notification_policy="centralized",
                channels_requested=["telegram", "fcm"],
                details={
                    "node_id": node_id,
                    "port": port_number,
                    "resolution_reason": "topology_configuration_changed",
                    "current_role": str(assignment.get("role") or "access"),
                    "current_label": label,
                    "expected_up": bool(assignment.get("expected_up", False)),
                },
            )
            item["open_event_id"], item["started_at"] = None, None
            drift_changes.append((entity_name, "RISOLTO_CONFIG", "RIPRISTINO", restored_eid))

        if drift_changes and pending_recovery is None:
            anomalies = [x for x in drift_changes if x[1] == "INATTESO"]
            title = "Network Sentinel — TOPOLOGIA" if anomalies else "Network Sentinel — RIPRISTINO"
            body = "\n".join(
                f"• {label}: " + (
                    "porta configurata libera ma fisicamente attiva. Verificare il collegamento e aggiornare la topologia."
                    if status == "INATTESO" else
                    "discrepanza topologica risolta dalla configurazione della porta."
                    if status == "RISOLTO_CONFIG" else
                    "discrepanza topologica risolta."
                )
                for label, status, _, _ in drift_changes
            )
            t_status, t_error, f_status, f_error = notify(
                title, body, "services" if anomalies else "recovery"
            )
            for _, _, _, event_id in drift_changes:
                if event_id:
                    DB.update_notification_result(
                        event_id, ["telegram", "fcm"],
                        t_status, t_error, f_status, f_error,
                    )

        # Discovery/onboarding remains independent of topology enrichment.
        process_discovery_poll(state, pending_recovery)

        device_changes = []
        names = authorized_names()
        policies = device_policies()
        sentinel_host_mac = sentinel_host_device_id()
        for raw_mac, device in reachability_devices().items():
            if not isinstance(device, dict):
                continue
            mac = normalize_mac(raw_mac)
            if not mac:
                continue
            # Il NAS che ospita Sentinel è la radice di osservazione, non un
            # dispositivo ordinario che possa autocertificare la propria
            # raggiungibilità. La sua indisponibilità completa resta compito
            # del watchdog esterno.
            if sentinel_host_mac and mac == sentinel_host_mac:
                continue
            if not observation_path_verifiable(snapshot, mac):
                existing = state["devices"].get(mac)
                if isinstance(existing, dict):
                    existing["candidate"] = existing.get("stable")
                    existing["count"] = 0
                continue
            current_online = bool(device.get("ping_reachable"))
            name = (
                names.get(mac)
                or str(device.get("name") or device.get("hostname") or "").strip()
                or mac
            )
            policy = policies.get(mac, {"enabled": True, "impact": "none"})
            impact = str(policy.get("impact", "none"))
            item = state["devices"].setdefault(
                mac,
                {
                    "stable": current_online,
                    "candidate": current_online,
                    "count": 0,
                    "open_event_id": None,
                    "started_at": None,
                    "notification_sent": False,
                    "suppressed_by_port": False,
                    "impact": impact,
                },
            )
            had_impact = "impact" in item
            previous_impact = str(item.get("impact", "none"))
            if item.get("stable") is False and item.get("open_event_id") and (not had_impact or previous_impact != impact):
                parent_port = active_down_port_for_device(state, mac, name)
                event_policy = (
                    "correlated_child" if parent_port else
                    "state_no_impact" if impact == "none" else
                    "centralized"
                )
                DB.update_open_event_policy(
                    item.get("open_event_id"),
                    impact_severity(impact),
                    event_policy,
                    {
                        "ip": str(device.get("ip") or "none"),
                        "checked_at": device.get("checked_at"),
                        "impact": impact,
                        "notifications_enabled": bool(policy.get("enabled", True)),
                        "parent_port": parent_port[0] if parent_port else None,
                        "policy_changed_while_offline": True,
                    },
                )
                DB.update_open_event_correlation(
                    item.get("open_event_id"),
                    event_policy,
                    parent_port_event_id(state, parent_port) if parent_port else None,
                )
                item["suppressed_by_port"] = bool(parent_port)
            item["impact"] = impact
            if item.get("stable") == current_online:
                item["candidate"], item["count"] = current_online, 0
                continue
            if item.get("candidate") != current_online:
                item["candidate"], item["count"] = current_online, 1
            else:
                item["count"] = int(item.get("count", 0)) + 1
            needed = DEVICE_CONFIRM_RECOVERIES if current_online else DEVICE_CONFIRM_FAILURES
            if item["count"] < needed:
                continue
            item["stable"], item["count"] = current_online, 0
            ts = now().isoformat(timespec="seconds")
            if not current_online:
                severity = impact_severity(impact)
                parent_port = active_down_port_for_device(state, mac, name)
                event_policy = (
                    "correlated_child" if parent_port else
                    "state_no_impact" if impact == "none" else
                    "centralized"
                )
                parent_id = parent_port_event_id(state, parent_port) if parent_port else None
                eid = DB.record(
                    event_type="device.state_changed",
                    severity=severity,
                    source="event_monitor",
                    entity_type="device",
                    entity_id=mac,
                    entity_name=name,
                    previous_state="ONLINE",
                    new_state="OFFLINE",
                    lifecycle_status="open",
                    started_at=ts,
                    parent_event_id=parent_id,
                    correlation_key=f"device:{mac}",
                    notification_policy=event_policy,
                    details={
                        "impact": impact,
                        "notifications_enabled": bool(policy.get("enabled", True)),
                        "ip": str(device.get("ip") or "none"),
                        "checked_at": device.get("checked_at"),
                        "parent_port": parent_port[0] if parent_port else None,
                    },
                )
                item["open_event_id"], item["started_at"] = eid, ts
                item["suppressed_by_port"] = bool(parent_port)
                item["notification_sent"] = False
                if not parent_port and bool(policy.get("enabled", True)):
                    device_changes.append((name, "OFFLINE", mac, eid, impact))
                    item["notification_sent"] = True
            else:
                duration = None
                if item.get("started_at"):
                    try:
                        duration = int((now() - datetime.fromisoformat(item["started_at"])).total_seconds())
                    except Exception:
                        pass
                if item.get("open_event_id"):
                    DB.resolve(item["open_event_id"], ts, duration)
                    DB.record(
                        event_type="device.state_restored",
                        severity="RIPRISTINO",
                        source="event_monitor",
                        entity_type="device",
                        entity_id=mac,
                        entity_name=name,
                        previous_state="OFFLINE",
                        new_state="ONLINE",
                        lifecycle_status="instant",
                        ended_at=ts,
                        duration_seconds=duration,
                        parent_event_id=item.get("open_event_id"),
                        correlation_key=f"device:{mac}",
                        notification_policy=(
                            "correlated_child" if item.get("suppressed_by_port") else
                            "state_no_impact" if impact == "none" else
                            "centralized"
                        ),
                        details={"ip": str(device.get("ip") or "none"), "impact": impact},
                    )
                    if item.get("notification_sent") and not item.get("suppressed_by_port") and bool(policy.get("enabled", True)):
                        device_changes.append((name, "ONLINE", mac, item.get("open_event_id"), impact))
                item["open_event_id"], item["started_at"] = None, None
                item["notification_sent"] = False
                item["suppressed_by_port"] = False

        if changed and pending_recovery is None:
            # Il monitor centrale è l'unica autorità per le notifiche
            # operative. Porte e servizi Kuma vengono notificati qui; le
            # conseguenze riconducibili a una porta già DOWN restano registrate
            # ma non generano un secondo messaggio.
            public_labels = {meta[3] for meta in META.values()}
            public_changes = []
            for item in changed:
                label, status, severity, event_id = item
                is_infrastructure = label in public_labels
                is_port = any(
                    label == meta_for(key)[3]
                    for key in state.get("services", {})
                    if key.startswith("port:")
                )
                is_kuma = any(
                    label == meta_for(key)[3]
                    for key in state.get("services", {})
                    if key.startswith("kuma:")
                )
                if is_kuma:
                    kuma_key, parent_port, correlation_mode = correlated_parent_for_kuma_label(state, label)
                    if parent_port:
                        service_item = state.get("services", {}).get(kuma_key, {})
                        service_item["suppressed_by_port"] = True
                        if event_id:
                            DB.update_open_event_correlation(
                                event_id,
                                "correlated_child",
                                parent_port_event_id(state, parent_port),
                            )
                        continue
                if is_infrastructure or is_port or is_kuma:
                    public_changes.append(item)

            if public_changes:
                down = [item for item in public_changes if item[1] == "DOWN"]
                title = (
                    "Network Sentinel — ANOMALIA"
                    if down
                    else "Network Sentinel — RIPRISTINO"
                )
                body = "\n".join(
                    f"• {label}: {status}"
                    for label, status, _, _ in public_changes
                )

                notification_category = (
                    "critical"
                    if down and any(
                        severity == "CRITICO"
                        for _, _, severity, _ in public_changes
                    )
                    else "services"
                    if down
                    else "recovery"
                )
                t, te, f, fe = notify(
                    title,
                    body,
                    notification_category,
                )
                batch_severity = (
                    "CRITICO"
                    if down and any(
                        severity == "CRITICO"
                        for _, _, severity, _ in down
                    )
                    else "ATTENZIONE"
                    if down
                    else "RIPRISTINO"
                )
                DB.record(
                    event_type="incident.batch_notification",
                    severity=batch_severity,
                    source="event_monitor",
                    entity_type="system",
                    entity_id="network-sentinel",
                    entity_name="Network Sentinel",
                    new_state="ANOMALY" if down else "RESTORED",
                    correlation_key="monitor_batch",
                    notification_policy="silent",
                    channels_requested=["telegram", "fcm"],
                    telegram_status=t,
                    telegram_error=te,
                    fcm_status=f,
                    fcm_error=fe,
                    details={
                        "changes": [
                            {"service": label, "state": status}
                            for label, status, _, _ in public_changes
                        ],
                        "suppressed_changes": [
                            {"service": label, "state": status}
                            for label, status, _, _ in changed
                            if label not in public_labels
                        ],
                        "snapshot": snapshot,
                    },
                )

        if device_changes and pending_recovery is None:
            down_devices = [item for item in device_changes if item[1] == "OFFLINE"]
            if down_devices:
                impacts = {item[4] for item in down_devices}
                title = (
                    "Network Sentinel — CRITICO" if "critical" in impacts else
                    "Network Sentinel — ATTENZIONE" if "warning" in impacts else
                    "Network Sentinel — STATO DISPOSITIVO"
                )
                category = "devices"
            else:
                title = "Network Sentinel — RIPRISTINO"
                category = "recovery"
            body = "\n".join(
                f"• {name}: {'non raggiungibile' if status == 'OFFLINE' else 'raggiungibile'}"
                for name, status, _, _, _ in device_changes
            )
            notify(title, body, category)

        if pending_recovery is not None:
            healthy_now = all(
                value is True
                for value in snapshot.values()
                if value is not None
            )

            if healthy_now:
                pending_recovery["healthy_cycles"] += 1
            else:
                pending_recovery["healthy_cycles"] = 0

            stable_long_enough = (
                time.monotonic()
                - pending_recovery["started_monotonic"]
                >= RECOVERY_STABILIZATION_SECONDS
            )
            healthy_enough = (
                pending_recovery["healthy_cycles"]
                >= RECOVERY_REQUIRED_HEALTHY_CYCLES
            )

            if stable_long_enough and healthy_enough:
                recovery_at = now().isoformat(timespec="seconds")
                report = build_recovery_report(
                    interruption_started_at=
                        pending_recovery["last_cycle_at"],
                    recovery_detected_at=recovery_at,
                    estimated_duration_seconds=
                        pending_recovery[
                            "estimated_duration_seconds"
                        ],
                    snapshot=snapshot,
                    host_uptime_seconds=up,
                )

                t, te, f, fe = notify(
                    "Network Sentinel — SISTEMA RIPRISTINATO",
                    report,
                    "recovery",
                )

                duration = pending_recovery[
                    "estimated_duration_seconds"
                ]
                incident_id = pending_recovery[
                    "incident_event_id"
                ]

                DB.resolve(
                    incident_id,
                    recovery_at,
                    duration,
                )

                report_event_id = DB.record(
                    event_type="system.monitoring_restored",
                    severity="RIPRISTINO",
                    source="event_monitor",
                    entity_type="system",
                    entity_id="home_monitoring",
                    entity_name="Monitoraggio domestico",
                    previous_state="UNAVAILABLE",
                    new_state="AVAILABLE",
                    lifecycle_status="instant",
                    ended_at=recovery_at,
                    duration_seconds=duration,
                    parent_event_id=incident_id,
                    correlation_key="home_system_availability",
                    notification_policy="recovery_report",
                    channels_requested=["telegram", "fcm"],
                    telegram_status=t,
                    telegram_error=te,
                    fcm_status=f,
                    fcm_error=fe,
                    details={
                        "snapshot": snapshot,
                        "report": report,
                        "host_uptime_seconds": up,
                        "estimated_duration_seconds": duration,
                    },
                )
                clear_recovery_flag(report_event_id)
                pending_recovery = None

        state["last_host_uptime"] = up
        state["last_cycle_at"] = cycle_started_at.isoformat(
            timespec="seconds"
        )
        save_state(state)
        time.sleep(INTERVAL)

if __name__ == "__main__":
    main()
