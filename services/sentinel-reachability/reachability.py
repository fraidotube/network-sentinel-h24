\
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
STATE_FILE = DATA_DIR / "device_states.json"
AUTHORIZED_FILE = DATA_DIR / "authorized_hosts.json"
CONFLICTS_FILE = DATA_DIR / "ip_conflicts.json"
OUTPUT_FILE = DATA_DIR / "reachability.json"

INTERVAL = max(10, int(os.getenv("PING_INTERVAL", "30")))
ATTEMPTS = max(1, int(os.getenv("PING_ATTEMPTS", "2")))
TIMEOUT = max(1, int(os.getenv("PING_TIMEOUT", "1")))
WORKERS = max(1, int(os.getenv("PING_WORKERS", "8")))

INFLUX_URL = os.getenv("INFLUX_URL", "http://influxdb:8086")
INFLUX_ORG = os.getenv("INFLUX_ORG", "CeccaHome")
INFLUX_BUCKET = os.getenv("INFLUX_BUCKET", "network_sentinel")
INFLUX_TOKEN = os.getenv("INFLUX_TOKEN", "")


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def normalize_mac(value):
    return str(value or "").upper().replace("-", ":").strip()


def authorized_names():
    data = load_json(AUTHORIZED_FILE, {})
    hosts = data.get("authorized_hosts", {}) if isinstance(data, dict) else {}
    result = {}
    if isinstance(hosts, dict):
        for mac, details in hosts.items():
            if not isinstance(details, dict):
                details = {}
            result[normalize_mac(mac)] = str(details.get("nickname", "")).strip()
    return result



def conflict_macs():
    data = load_json(CONFLICTS_FILE, {"conflicts": {}})
    result = set()
    if not isinstance(data, dict):
        return result

    conflicts = data.get("conflicts", {})
    if not isinstance(conflicts, dict):
        return result

    for item in conflicts.values():
        if not isinstance(item, dict):
            continue
        mac = normalize_mac(item.get("mac"))
        if mac:
            result.add(mac)
    return result


def filtered_device_rows(rows, authorized):
    """
    Applica lo stesso filtro usato dall'API:
    - esclude MAC sintetici FA:CE:;
    - esclude conflitti IP già registrati;
    - esclude record non registrati che condividono l'IP di un dispositivo
      registrato con MAC differente.
    """
    conflicts = conflict_macs()

    registered_ip_owner = {}
    states_by_mac = {}

    for row in rows:
        if not isinstance(row, dict):
            continue
        mac = normalize_mac(row.get("mac"))
        if not mac:
            continue
        states_by_mac[mac] = row

    for mac in authorized:
        state = states_by_mac.get(mac, {})
        ip = str(state.get("ip") or "").strip()
        if ip and ip not in {"none", "unknown"}:
            registered_ip_owner[ip] = mac

    filtered = []
    for mac, row in states_by_mac.items():
        ip = str(row.get("ip") or "").strip()
        duplicate_registered_ip = (
            mac not in authorized
            and ip in registered_ip_owner
            and registered_ip_owner[ip] != mac
        )

        if mac.startswith("FA:CE:"):
            continue
        if mac in conflicts:
            continue
        if duplicate_registered_ip:
            continue

        filtered.append(row)

    return filtered

def ping_once(ip):
    started = time.monotonic()
    result = subprocess.run(
        ["ping", "-c", "1", "-W", str(TIMEOUT), ip],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=TIMEOUT + 2,
        check=False,
    )
    elapsed = (time.monotonic() - started) * 1000.0
    if result.returncode != 0:
        return False, None
    match = re.search(r"time[=<]([0-9.]+)\s*ms", result.stdout)
    return True, float(match.group(1)) if match else round(elapsed, 2)


def ping_host(ip):
    latencies = []
    for attempt in range(ATTEMPTS):
        try:
            ok, latency = ping_once(ip)
        except Exception:
            ok, latency = False, None
        if ok:
            if latency is not None:
                latencies.append(latency)
            return True, min(latencies) if latencies else latency
        if attempt + 1 < ATTEMPTS:
            time.sleep(0.25)
    return False, None


def classify(ping_reachable, fritz_active, interface, has_ip):
    if not has_ip:
        return "UNREACHABLE", False
    if ping_reachable:
        return "ONLINE", not fritz_active
    if fritz_active:
        text = str(interface or "").lower()
        if "802.11" in text or "wi-fi" in text or "wifi" in text or "wlan" in text:
            return "POWER_SAVING", True
        return "DISCORDANT", True
    return "OFFLINE", False


def inspect(row, names):
    mac = normalize_mac(row.get("mac"))
    ip = str(row.get("ip") or "").strip()
    has_ip = bool(ip and ip not in {"none", "unknown"})
    reachable, latency = ping_host(ip) if has_ip else (False, None)
    fritz_active = bool(row.get("active"))
    final_status, discordant = classify(reachable, fritz_active, row.get("interface"), has_ip)
    hostname = str(row.get("hostname") or "").strip()
    nickname = names.get(mac, "")
    return {
        "mac": mac,
        "name": nickname or hostname or mac,
        "hostname": hostname or None,
        "ip": ip or None,
        "interface": row.get("interface"),
        "ping_reachable": reachable,
        "latency_ms": latency,
        "fritz_active": fritz_active,
        "final_status": final_status,
        "discordant": discordant,
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    influx = InfluxDBClient(url=INFLUX_URL, token=INFLUX_TOKEN, org=INFLUX_ORG)
    writer = influx.write_api(write_options=SYNCHRONOUS)
    print("Sentinel Reachability v1.0.1 avviato")
    print(f"Intervallo {INTERVAL}s, tentativi {ATTEMPTS}, timeout {TIMEOUT}s")

    while True:
        cycle_start = time.monotonic()
        rows = load_json(STATE_FILE, [])
        if not isinstance(rows, list):
            rows = []
        names = authorized_names()
        rows = filtered_device_rows(rows, names)
        results = []
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = [
                pool.submit(inspect, row, names)
                for row in rows
                if isinstance(row, dict) and row.get("mac")
            ]
            for future in as_completed(futures):
                try:
                    results.append(future.result())
                except Exception as exc:
                    print(f"Errore verifica dispositivo: {exc}")

        results.sort(key=lambda item: str(item.get("name", "")).lower())
        payload = {
            "version": "1.0.1",
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "devices": {item["mac"]: item for item in results},
        }
        save_json(OUTPUT_FILE, payload)

        now = datetime.now(timezone.utc)
        points = []
        for item in results:
            point = (
                Point("sentinel_reachability")
                .tag("mac", item["mac"])
                .tag("name", item["name"])
                .tag("ip", item["ip"] or "none")
                .tag("interface", str(item.get("interface") or "unknown"))
                .tag("final_status", item["final_status"])
                .field("ping_reachable", 1 if item["ping_reachable"] else 0)
                .field("fritz_active", 1 if item["fritz_active"] else 0)
                .field("discordant", 1 if item["discordant"] else 0)
                .field("latency_ms", float(item["latency_ms"] or 0.0))
                .time(now, WritePrecision.S)
            )
            points.append(point)
        if points:
            writer.write(bucket=INFLUX_BUCKET, org=INFLUX_ORG, record=points)

        counts = {}
        for item in results:
            counts[item["final_status"]] = counts.get(item["final_status"], 0) + 1
        print(f"Verificati {len(results)} dispositivi: {counts}")
        elapsed = time.monotonic() - cycle_start
        time.sleep(max(1, INTERVAL - elapsed))


if __name__ == "__main__":
    main()
