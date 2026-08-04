import json
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fritzconnection import FritzConnection
from fritzconnection.lib.fritzhosts import FritzHosts
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

running = True
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
AUTHORIZED_FILE = DATA_DIR / "authorized_hosts.json"
SEEN_FILE = DATA_DIR / "seen_hosts.json"
PENDING_FILE = DATA_DIR / "pending_devices.json"
STATE_DEVICES_FILE = DATA_DIR / "device_states.json"


def stop_handler(signum, frame):
    global running
    running = False


def required_env(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Variabile mancante: {name}")
    return value


def clean_tag(value, fallback="unknown"):
    if value is None:
        return fallback
    value = str(value).strip()
    return value if value else fallback


def host_value(host, short_key, tr064_key):
    return host.get(short_key) if short_key in host else host.get(tr064_key)


def normalize_mac(value):
    mac = clean_tag(value, "unknown").upper().replace("-", ":")
    parts = mac.split(":")
    if len(parts) != 6 or any(len(part) != 2 for part in parts):
        return "unknown"
    try:
        [int(part, 16) for part in parts]
    except ValueError:
        return "unknown"
    return mac


def is_real_device(host):
    """Scarta record sintetici o MAC non utilizzabili come host reali."""
    mac = host["mac"]
    hostname = host["hostname"].strip().lower()
    ip = host["ip"].strip().lower()

    if mac == "unknown":
        return False

    # Record sintetici creati dal FRITZ!Box per rappresentare segmenti/switch.
    if mac.startswith("FA:CE:"):
        return False

    # Un normale host Ethernet/Wi-Fi deve avere un MAC unicast.
    # Primo ottetto dispari = indirizzo multicast/group, non MAC host valido.
    first_octet = int(mac.split(":")[0], 16)
    if first_octet & 0x01:
        return False

    # Ulteriore protezione per il nodo generico "Switch" privo di IP.
    if hostname == "switch" and ip in {"none", "unknown", ""}:
        return False

    return True


def load_json(path, default):
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ATTENZIONE: impossibile leggere {path}: {exc}", file=sys.stderr)
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def load_authorized_hosts():
    data = load_json(AUTHORIZED_FILE, {})
    result = {}

    # Formato v3: {"authorized_hosts": {"AA:BB:...": {"nickname": "..."}}}
    if isinstance(data, dict) and isinstance(data.get("authorized_hosts"), dict):
        for mac, details in data["authorized_hosts"].items():
            mac = str(mac).upper().strip()
            if not mac:
                continue
            nickname = ""
            if isinstance(details, dict):
                nickname = str(details.get("nickname", "")).strip()
            result[mac] = {"nickname": nickname}
        return result

    # Compatibilità v2: {"authorized_macs": ["AA:BB:..."]}
    if isinstance(data, dict) and isinstance(data.get("authorized_macs"), list):
        for mac in data["authorized_macs"]:
            mac = str(mac).upper().strip()
            if mac:
                result[mac] = {"nickname": ""}
    return result


def collect_fritz(fc):
    info = fc.call_action("DeviceInfo1", "GetInfo")
    raw_hosts = FritzHosts(fc=fc).get_hosts_info()
    normalized = []
    filtered_count = 0

    for host in raw_hosts:
        normalized_host = {
            "active": bool(host_value(host, "status", "NewActive")),
            "ip": clean_tag(host_value(host, "ip", "NewIPAddress"), "none"),
            "mac": normalize_mac(host_value(host, "mac", "NewMACAddress")),
            "hostname": clean_tag(host_value(host, "name", "NewHostName"), "unknown"),
            "interface": clean_tag(host_value(host, "interface_type", "NewInterfaceType"), "unknown"),
        }

        if not is_real_device(normalized_host):
            filtered_count += 1
            continue

        normalized.append(normalized_host)

    system = {
        "manufacturer": clean_tag(info.get("NewManufacturerName"), "AVM"),
        "model": clean_tag(info.get("NewModelName")),
        "software_version": clean_tag(info.get("NewSoftwareVersion")),
        "serial_number": clean_tag(info.get("NewSerialNumber")),
        "uptime_seconds": int(info.get("NewUpTime", 0)),
        "known_hosts": len(normalized),
        "active_hosts": sum(1 for host in normalized if host["active"]),
        "filtered_hosts": filtered_count,
    }
    return system, normalized


def build_points(system, hosts, authorized_hosts, seen_macs):
    now = datetime.now(timezone.utc)
    unknown_active = sum(
        1 for h in hosts
        if h["active"] and h["mac"] not in authorized_hosts and h["mac"] != "unknown"
    )

    points = [
        Point("fritz_system")
        .tag("manufacturer", system["manufacturer"])
        .tag("model", system["model"])
        .tag("software_version", system["software_version"])
        .tag("serial_number", system["serial_number"])
        .field("uptime_seconds", system["uptime_seconds"])
        .field("known_hosts", system["known_hosts"])
        .field("active_hosts", system["active_hosts"])
        .field("unknown_active_hosts", unknown_active)
        .time(now, WritePrecision.S)
    ]

    new_events = []
    current_macs = set()
    pending_devices = []

    for host in hosts:
        mac = host["mac"]
        if mac != "unknown":
            current_macs.add(mac)

        authorized = mac in authorized_hosts
        nickname = authorized_hosts.get(mac, {}).get("nickname", "")
        display_name = nickname or host["hostname"]

        points.append(
            Point("fritz_hosts")
            .tag("mac", mac)
            .tag("hostname", host["hostname"])
            .tag("nickname", nickname or "none")
            .tag("display_name", display_name)
            .tag("ip", host["ip"])
            .tag("interface", host["interface"])
            .tag("authorization", "authorized" if authorized else "unknown")
            .field("active", 1 if host["active"] else 0)
            .field("authorized", 1 if authorized else 0)
            .time(now, WritePrecision.S)
        )

        if host["active"] and not authorized and mac != "unknown":
            pending_devices.append({
                "mac": mac,
                "hostname": host["hostname"],
                "ip": host["ip"],
                "interface": host["interface"],
                "last_seen": datetime.now().astimezone().isoformat(timespec="seconds"),
            })

        if host["active"] and mac not in seen_macs and mac != "unknown":
            new_events.append(host)
            points.append(
                Point("fritz_events")
                .tag("event", "new_device")
                .tag("mac", mac)
                .tag("hostname", host["hostname"])
                .tag("ip", host["ip"])
                .tag("interface", host["interface"])
                .tag("authorization", "authorized" if authorized else "unknown")
                .field("value", 1)
                .time(now, WritePrecision.S)
            )

    return points, new_events, current_macs, unknown_active, pending_devices


def main():
    fritz_address = required_env("FRITZ_ADDRESS")
    fritz_user = required_env("FRITZ_USER")
    fritz_password = required_env("FRITZ_PASSWORD")
    influx_url = required_env("INFLUX_URL")
    influx_org = required_env("INFLUX_ORG")
    influx_bucket = required_env("INFLUX_BUCKET")
    influx_token = required_env("INFLUX_TOKEN")
    interval = int(os.getenv("POLL_INTERVAL", "60"))
    baseline_mode = os.getenv("BASELINE_MODE", "true").lower() == "true"

    signal.signal(signal.SIGTERM, stop_handler)
    signal.signal(signal.SIGINT, stop_handler)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    fc = FritzConnection(address=fritz_address, user=fritz_user, password=fritz_password, use_cache=True)
    seen_macs = set(load_json(SEEN_FILE, []))

    print("Sentinel FRITZ!Box → InfluxDB v4.0 avviato")
    print(f"Baseline mode: {baseline_mode}")

    with InfluxDBClient(url=influx_url, token=influx_token, org=influx_org, timeout=15000) as influx:
        write_api = influx.write_api(write_options=SYNCHRONOUS)

        while running:
            started = time.monotonic()
            try:
                authorized_hosts = load_authorized_hosts()
                system, hosts = collect_fritz(fc)

                if baseline_mode and not seen_macs:
                    seen_macs = {h["mac"] for h in hosts if h["mac"] != "unknown"}
                    save_json(SEEN_FILE, sorted(seen_macs))
                    print(f"Baseline iniziale creata con {len(seen_macs)} MAC.")

                points, events, current_macs, unknown_active, pending_devices = build_points(
                    system, hosts, authorized_hosts, seen_macs
                )

                write_api.write(bucket=influx_bucket, org=influx_org, record=points)
                save_json(PENDING_FILE, pending_devices)

                # Stato corrente dei dispositivi reali, condiviso con il bot Telegram.
                save_json(
                    STATE_DEVICES_FILE,
                    [
                        {
                            "mac": host["mac"],
                            "hostname": host["hostname"],
                            "ip": host["ip"],
                            "interface": host["interface"],
                            "active": bool(host["active"]),
                            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                        }
                        for host in hosts
                    ],
                )

                for host in events:
                    print(f"NUOVO DISPOSITIVO: {host['hostname']} | {host['ip']} | {host['mac']}")

                seen_macs.update(current_macs)
                save_json(SEEN_FILE, sorted(seen_macs))

                ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
                print(
                    f"[{ts}] Scrittura riuscita: "
                    f"{system['active_hosts']}/{system['known_hosts']} host reali attivi, "
                    f"{unknown_active} non autorizzati, "
                    f"{system['filtered_hosts']} record sintetici/non validi esclusi"
                )
            except Exception as exc:
                ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
                print(f"[{ts}] ERRORE: {type(exc).__name__}: {exc}", file=sys.stderr)

            wait = max(1, interval - (time.monotonic() - started))
            end = time.monotonic() + wait
            while running and time.monotonic() < end:
                time.sleep(min(1, end - time.monotonic()))


if __name__ == "__main__":
    main()
