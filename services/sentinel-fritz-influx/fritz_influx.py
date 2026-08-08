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
COLLECTOR_VERSION = "4.8.0"
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
AUTHORIZED_FILE = DATA_DIR / "authorized_hosts.json"
SEEN_FILE = DATA_DIR / "seen_hosts.json"
PENDING_FILE = DATA_DIR / "pending_devices.json"
STATE_DEVICES_FILE = DATA_DIR / "device_states.json"
IP_CONFLICTS_FILE = DATA_DIR / "ip_conflicts.json"
COLLECTOR_STATUS_FILE = DATA_DIR / "collector_status.json"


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



def write_collector_identity():
    save_json(
        COLLECTOR_STATUS_FILE,
        {
            "producer": {
                "service": "fritz_collector",
                "version": COLLECTOR_VERSION,
            },
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
    )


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



def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def collect_wan_dsl(fc):
    """
    Raccoglie metriche WAN/DSL senza interferire con la raccolta host.
    Ogni servizio viene interrogato separatamente: un errore parziale non
    blocca le altre metriche né il ciclo principale.
    """
    result = {
        "wan_common": {},
        "wan_status": {},
        "wan_info": {},
        "dsl_info": {},
        "dsl_stats": {},
        "dsl_link": {},
        "errors": [],
    }

    calls = [
        ("wan_common", "WANCommonIFC1", "GetCommonLinkProperties"),
        ("wan_addon", "WANCommonIFC1", "GetAddonInfos"),
        ("wan_status", "WANPPPConnection1", "GetStatusInfo"),
        ("wan_info", "WANPPPConnection1", "GetInfo"),
        ("dsl_info", "WANDSLInterfaceConfig1", "GetInfo"),
        ("dsl_stats", "WANDSLInterfaceConfig1", "GetStatisticsTotal"),
        ("dsl_link", "WANDSLLinkC1", "GetDSLLinkInfo"),
    ]

    raw = {}
    for key, service, action in calls:
        try:
            raw[key] = fc.call_action(service, action)
        except Exception as exc:
            result["errors"].append(
                f"{service}.{action}: {type(exc).__name__}: {exc}"
            )
            raw[key] = {}

    common = raw.get("wan_common", {})
    addon = raw.get("wan_addon", {})
    status = raw.get("wan_status", {})
    info = raw.get("wan_info", {})
    dsl_info = raw.get("dsl_info", {})
    dsl_stats = raw.get("dsl_stats", {})
    dsl_link = raw.get("dsl_link", {})

    result["wan_common"] = {
        "access_type": clean_tag(
            addon.get("NewX_AVM_DE_WANAccessType")
            or common.get("NewWANAccessType")
        ),
        "physical_link_status": clean_tag(
            common.get("NewPhysicalLinkStatus")
        ),
        "layer1_upstream_max_bps": safe_int(
            addon.get("NewX_AVM_DE_Layer1UpstreamMaxBitRate64")
            or common.get("NewLayer1UpstreamMaxBitRate")
        ),
        "layer1_downstream_max_bps": safe_int(
            addon.get("NewX_AVM_DE_Layer1DownstreamMaxBitRate64")
            or common.get("NewLayer1DownstreamMaxBitRate")
        ),
        "tx_bytes_per_second": safe_int(addon.get("NewByteSendRate")),
        "rx_bytes_per_second": safe_int(addon.get("NewByteReceiveRate")),
        "tx_packets_per_second": safe_int(addon.get("NewPacketSendRate")),
        "rx_packets_per_second": safe_int(addon.get("NewPacketReceiveRate")),
        "total_bytes_sent": safe_int(
            addon.get("NewX_AVM_DE_TotalBytesSent64")
            or addon.get("NewTotalBytesSent")
        ),
        "total_bytes_received": safe_int(
            addon.get("NewX_AVM_DE_TotalBytesReceived64")
            or addon.get("NewTotalBytesReceived")
        ),
        "dns_server_1": clean_tag(addon.get("NewDNSServer1")),
        "dns_server_2": clean_tag(addon.get("NewDNSServer2")),
    }

    result["wan_status"] = {
        "connection_status": clean_tag(
            status.get("NewConnectionStatus")
            or info.get("NewConnectionStatus")
        ),
        "last_connection_error": clean_tag(
            status.get("NewLastConnectionError")
            or info.get("NewLastConnectionError")
        ),
        "uptime_seconds": safe_int(
            status.get("NewUptime") or info.get("NewUptime")
        ),
        "external_ip": clean_tag(info.get("NewExternalIPAddress"), "none"),
        "connection_type": clean_tag(info.get("NewConnectionType")),
        "transport_type": clean_tag(info.get("NewTransportType")),
        "nat_enabled": bool(info.get("NewNATEnabled", False)),
        "pppoe_ac_name": clean_tag(info.get("NewPPPoEACName"), "none"),
        "upstream_max_bps": safe_int(info.get("NewUpstreamMaxBitRate")),
        "downstream_max_bps": safe_int(info.get("NewDownstreamMaxBitRate")),
    }

    result["dsl_info"] = {
        "status": clean_tag(dsl_info.get("NewStatus")),
        "data_path": clean_tag(dsl_info.get("NewDataPath")),
        # Il FRITZ!Box restituisce questi valori in kbit/s.
        "upstream_current_kbps": safe_int(dsl_info.get("NewUpstreamCurrRate")),
        "downstream_current_kbps": safe_int(
            dsl_info.get("NewDownstreamCurrRate")
        ),
        "upstream_max_kbps": safe_int(dsl_info.get("NewUpstreamMaxRate")),
        "downstream_max_kbps": safe_int(dsl_info.get("NewDownstreamMaxRate")),
        # Valori AVM in decimi di dB.
        "upstream_noise_margin_db": safe_int(
            dsl_info.get("NewUpstreamNoiseMargin")
        ) / 10.0,
        "downstream_noise_margin_db": safe_int(
            dsl_info.get("NewDownstreamNoiseMargin")
        ) / 10.0,
        "upstream_attenuation_db": safe_int(
            dsl_info.get("NewUpstreamAttenuation")
        ) / 10.0,
        "downstream_attenuation_db": safe_int(
            dsl_info.get("NewDownstreamAttenuation")
        ) / 10.0,
    }

    result["dsl_stats"] = {
        "receive_blocks": safe_int(dsl_stats.get("NewReceiveBlocks")),
        "transmit_blocks": safe_int(dsl_stats.get("NewTransmitBlocks")),
        "link_retrain": safe_int(dsl_stats.get("NewLinkRetrain")),
        "init_errors": safe_int(dsl_stats.get("NewInitErrors")),
        "init_timeouts": safe_int(dsl_stats.get("NewInitTimeouts")),
        "loss_of_framing": safe_int(dsl_stats.get("NewLossOfFraming")),
        "errored_seconds": safe_int(dsl_stats.get("NewErroredSecs")),
        "severely_errored_seconds": safe_int(
            dsl_stats.get("NewSeverelyErroredSecs")
        ),
        "fec_errors": safe_int(dsl_stats.get("NewFECErrors")),
        "remote_fec_errors": safe_int(dsl_stats.get("NewATUCFECErrors")),
        "hec_errors": safe_int(dsl_stats.get("NewHECErrors")),
        "remote_hec_errors": safe_int(dsl_stats.get("NewATUCHECErrors")),
        "crc_errors": safe_int(dsl_stats.get("NewCRCErrors")),
        "remote_crc_errors": safe_int(dsl_stats.get("NewATUCCRCErrors")),
    }

    result["dsl_link"] = {
        "link_type": clean_tag(dsl_link.get("NewLinkType")),
        "link_status": clean_tag(dsl_link.get("NewLinkStatus")),
    }

    return result


def build_wan_dsl_points(metrics):
    now = datetime.now(timezone.utc)
    points = []

    wan = metrics["wan_common"]
    status = metrics["wan_status"]
    dsl = metrics["dsl_info"]
    stats = metrics["dsl_stats"]
    link = metrics["dsl_link"]

    points.append(
        Point("fritz_wan")
        .tag("access_type", wan["access_type"])
        .tag("physical_link_status", wan["physical_link_status"])
        .tag("connection_status", status["connection_status"])
        .tag("last_connection_error", status["last_connection_error"])
        .tag("connection_type", status["connection_type"])
        .tag("transport_type", status["transport_type"])
        .tag("external_ip", status["external_ip"])
        .tag("pppoe_ac_name", status["pppoe_ac_name"])
        .field("link_up", 1 if wan["physical_link_status"].lower() == "up" else 0)
        .field(
            "internet_connected",
            1 if status["connection_status"].lower() == "connected" else 0,
        )
        .field("uptime_seconds", status["uptime_seconds"])
        .field("tx_bytes_per_second", wan["tx_bytes_per_second"])
        .field("rx_bytes_per_second", wan["rx_bytes_per_second"])
        .field("tx_bits_per_second", wan["tx_bytes_per_second"] * 8)
        .field("rx_bits_per_second", wan["rx_bytes_per_second"] * 8)
        .field("tx_packets_per_second", wan["tx_packets_per_second"])
        .field("rx_packets_per_second", wan["rx_packets_per_second"])
        .field("total_bytes_sent", wan["total_bytes_sent"])
        .field("total_bytes_received", wan["total_bytes_received"])
        .field("layer1_upstream_max_bps", wan["layer1_upstream_max_bps"])
        .field("layer1_downstream_max_bps", wan["layer1_downstream_max_bps"])
        .field("ppp_upstream_max_bps", status["upstream_max_bps"])
        .field("ppp_downstream_max_bps", status["downstream_max_bps"])
        .field("nat_enabled", 1 if status["nat_enabled"] else 0)
        .time(now, WritePrecision.S)
    )

    points.append(
        Point("fritz_dsl")
        .tag("status", dsl["status"])
        .tag("data_path", dsl["data_path"])
        .tag("link_type", link["link_type"])
        .tag("link_status", link["link_status"])
        .field("link_up", 1 if link["link_status"].lower() == "up" else 0)
        .field("upstream_current_kbps", dsl["upstream_current_kbps"])
        .field("downstream_current_kbps", dsl["downstream_current_kbps"])
        .field("upstream_max_kbps", dsl["upstream_max_kbps"])
        .field("downstream_max_kbps", dsl["downstream_max_kbps"])
        .field("upstream_noise_margin_db", dsl["upstream_noise_margin_db"])
        .field("downstream_noise_margin_db", dsl["downstream_noise_margin_db"])
        .field("upstream_attenuation_db", dsl["upstream_attenuation_db"])
        .field("downstream_attenuation_db", dsl["downstream_attenuation_db"])
        .time(now, WritePrecision.S)
    )

    points.append(
        Point("fritz_dsl_stats")
        .field("receive_blocks", stats["receive_blocks"])
        .field("transmit_blocks", stats["transmit_blocks"])
        .field("link_retrain", stats["link_retrain"])
        .field("init_errors", stats["init_errors"])
        .field("init_timeouts", stats["init_timeouts"])
        .field("loss_of_framing", stats["loss_of_framing"])
        .field("errored_seconds", stats["errored_seconds"])
        .field("severely_errored_seconds", stats["severely_errored_seconds"])
        .field("fec_errors", stats["fec_errors"])
        .field("remote_fec_errors", stats["remote_fec_errors"])
        .field("hec_errors", stats["hec_errors"])
        .field("remote_hec_errors", stats["remote_hec_errors"])
        .field("crc_errors", stats["crc_errors"])
        .field("remote_crc_errors", stats["remote_crc_errors"])
        .time(now, WritePrecision.S)
    )

    return points


def collect_lan_wlan(fc):
    """
    Raccoglie:
    - contatori cumulativi LAN Ethernet;
    - stato e associazioni delle tre WLAN.

    Le statistiche pacchetti WLAN esposte dal FRITZ!Box risultano a zero:
    vengono quindi archiviate come dato diagnostico, senza usarle come
    traffico Wi-Fi reale.
    """
    result = {
        "lan": {},
        "wlans": [],
        "errors": [],
    }

    try:
        lan_info = fc.call_action("LANEthernetInterfaceConfig1", "GetInfo")
        lan_stats = fc.call_action(
            "LANEthernetInterfaceConfig1",
            "GetStatistics",
        )
        result["lan"] = {
            "enabled": bool(lan_info.get("NewEnable", False)),
            "status": clean_tag(lan_info.get("NewStatus")),
            "mac": clean_tag(lan_info.get("NewMACAddress"), "none"),
            "max_bit_rate": clean_tag(lan_info.get("NewMaxBitRate")),
            "duplex_mode": clean_tag(lan_info.get("NewDuplexMode")),
            "bytes_sent": safe_int(lan_stats.get("NewBytesSent")),
            "bytes_received": safe_int(lan_stats.get("NewBytesReceived")),
            "packets_sent": safe_int(lan_stats.get("NewPacketsSent")),
            "packets_received": safe_int(
                lan_stats.get("NewPacketsReceived")
            ),
        }
    except Exception as exc:
        result["errors"].append(
            "LANEthernetInterfaceConfig1: "
            f"{type(exc).__name__}: {exc}"
        )

    for index in (1, 2, 3):
        service = f"WLANConfiguration{index}"
        try:
            info = fc.call_action(service, "GetInfo")
            packet_stats = fc.call_action(
                service,
                "GetPacketStatistics",
            )
            associations = fc.call_action(
                service,
                "GetTotalAssociations",
            )

            band_raw = clean_tag(
                info.get("NewX_AVM-DE_FrequencyBand"),
                "unknown",
            )
            band = {
                "2400": "2.4 GHz",
                "5000": "5 GHz",
            }.get(band_raw, band_raw)

            result["wlans"].append({
                "index": index,
                "service": service,
                "enabled": bool(info.get("NewEnable", False)),
                "status": clean_tag(info.get("NewStatus")),
                "ssid": clean_tag(info.get("NewSSID")),
                "channel": safe_int(info.get("NewChannel")),
                "standard": clean_tag(info.get("NewStandard")),
                "bssid": clean_tag(info.get("NewBSSID"), "none"),
                "frequency_band": band,
                "associations": safe_int(
                    associations.get("NewTotalAssociations")
                ),
                "packets_sent": safe_int(
                    packet_stats.get("NewTotalPacketsSent")
                ),
                "packets_received": safe_int(
                    packet_stats.get("NewTotalPacketsReceived")
                ),
            })
        except Exception as exc:
            result["errors"].append(
                f"{service}: {type(exc).__name__}: {exc}"
            )

    return result


def build_lan_wlan_points(metrics):
    now = datetime.now(timezone.utc)
    points = []

    lan = metrics.get("lan", {})
    if lan:
        points.append(
            Point("fritz_lan")
            .tag("status", lan["status"])
            .tag("mac", lan["mac"])
            .tag("max_bit_rate", lan["max_bit_rate"])
            .tag("duplex_mode", lan["duplex_mode"])
            .field("enabled", 1 if lan["enabled"] else 0)
            .field("link_up", 1 if lan["status"].lower() == "up" else 0)
            .field("bytes_sent", lan["bytes_sent"])
            .field("bytes_received", lan["bytes_received"])
            .field("packets_sent", lan["packets_sent"])
            .field("packets_received", lan["packets_received"])
            .time(now, WritePrecision.S)
        )

    for wlan in metrics.get("wlans", []):
        points.append(
            Point("fritz_wlan")
            .tag("service", wlan["service"])
            .tag("ssid", wlan["ssid"])
            .tag("frequency_band", wlan["frequency_band"])
            .tag("standard", wlan["standard"])
            .tag("bssid", wlan["bssid"])
            .tag("status", wlan["status"])
            .field("enabled", 1 if wlan["enabled"] else 0)
            .field(
                "radio_up",
                1 if wlan["status"].lower() == "up" else 0,
            )
            .field("channel", wlan["channel"])
            .field("associations", wlan["associations"])
            .field("packets_sent", wlan["packets_sent"])
            .field("packets_received", wlan["packets_received"])
            .time(now, WritePrecision.S)
        )

    return points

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


def build_points(system, hosts, authorized_hosts, seen_macs, previous_states):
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
    conflicts = []

    # IPv4 già associati a dispositivi registrati: dati correnti più ultimo stato persistente.
    authorized_ips = {}
    for host in hosts:
        if host["mac"] in authorized_hosts and host["ip"] not in {"", "none", "unknown"}:
            authorized_ips[host["ip"]] = host["mac"]

    for previous in previous_states if isinstance(previous_states, list) else []:
        if not isinstance(previous, dict):
            continue
        previous_mac = normalize_mac(previous.get("mac"))
        previous_ip = clean_tag(previous.get("ip"), "none")
        if previous_mac in authorized_hosts and previous_ip not in {"", "none", "unknown"}:
            authorized_ips.setdefault(previous_ip, previous_mac)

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

        conflict_with = None
        if (
            host["active"]
            and not authorized
            and host["ip"] in authorized_ips
            and authorized_ips[host["ip"]] != mac
        ):
            conflict_with = authorized_ips[host["ip"]]
            conflicts.append({
                "mac": mac,
                "hostname": host["hostname"],
                "ip": host["ip"],
                "interface": host["interface"],
                "associated_authorized_mac": conflict_with,
                "last_seen": datetime.now().astimezone().isoformat(timespec="seconds"),
            })

            points.append(
                Point("fritz_ip_conflicts")
                .tag("mac", mac)
                .tag("ip", host["ip"])
                .tag("associated_authorized_mac", conflict_with)
                .tag("hostname", host["hostname"])
                .field("active", 1)
                .time(now, WritePrecision.S)
            )

        if host["active"] and not authorized and mac != "unknown" and not conflict_with:
            pending_devices.append({
                "mac": mac,
                "hostname": host["hostname"],
                "ip": host["ip"],
                "interface": host["interface"],
                "last_seen": datetime.now().astimezone().isoformat(timespec="seconds"),
            })

        if host["active"] and mac not in seen_macs and mac != "unknown" and not conflict_with:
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

    return points, new_events, current_macs, unknown_active, pending_devices, conflicts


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
    write_collector_identity()

    fc = FritzConnection(address=fritz_address, user=fritz_user, password=fritz_password, use_cache=True)
    seen_macs = set(load_json(SEEN_FILE, []))

    print(f"Sentinel FRITZ!Box → InfluxDB v{COLLECTOR_VERSION} avviato")
    print(f"Baseline mode: {baseline_mode}")

    with InfluxDBClient(url=influx_url, token=influx_token, org=influx_org, timeout=15000) as influx:
        write_api = influx.write_api(write_options=SYNCHRONOUS)

        while running:
            started = time.monotonic()
            try:
                authorized_hosts = load_authorized_hosts()
                system, hosts = collect_fritz(fc)

                wan_dsl_metrics = collect_wan_dsl(fc)
                wan_dsl_points = build_wan_dsl_points(wan_dsl_metrics)

                lan_wlan_metrics = collect_lan_wlan(fc)
                lan_wlan_points = build_lan_wlan_points(
                    lan_wlan_metrics
                )

                if baseline_mode and not seen_macs:
                    seen_macs = {h["mac"] for h in hosts if h["mac"] != "unknown"}
                    save_json(SEEN_FILE, sorted(seen_macs))
                    print(f"Baseline iniziale creata con {len(seen_macs)} MAC.")

                previous_states = load_json(STATE_DEVICES_FILE, [])
                points, events, current_macs, unknown_active, pending_devices, conflicts = build_points(
                    system, hosts, authorized_hosts, seen_macs, previous_states
                )

                points.extend(wan_dsl_points)
                points.extend(lan_wlan_points)
                write_api.write(
                    bucket=influx_bucket,
                    org=influx_org,
                    record=points,
                )
                save_json(PENDING_FILE, pending_devices)

                # Mantiene una cronologia persistente dei MAC secondari/conflitti IP.
                history = load_json(IP_CONFLICTS_FILE, {"conflicts": {}})
                if not isinstance(history, dict) or not isinstance(history.get("conflicts"), dict):
                    history = {"conflicts": {}}

                for conflict in conflicts:
                    key = f"{conflict['mac']}|{conflict['ip']}"
                    old = history["conflicts"].get(key, {})
                    history["conflicts"][key] = {
                        **conflict,
                        "first_seen": old.get("first_seen", conflict["last_seen"]),
                        "count": int(old.get("count", 0)) + 1,
                    }

                save_json(IP_CONFLICTS_FILE, history)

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
                write_collector_identity()

                ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
                print(
                    f"[{ts}] Scrittura riuscita: "
                    f"{system['active_hosts']}/{system['known_hosts']} host reali attivi, "
                    f"{unknown_active} non autorizzati, "
                    f"{system['filtered_hosts']} record sintetici/non validi esclusi, "
f"{len(conflicts)} conflitti IP tracciati, "
                    f"WAN {wan_dsl_metrics['wan_status']['connection_status']}, "
                    f"DSL {wan_dsl_metrics['dsl_link']['link_status']}, "
                    f"LAN {lan_wlan_metrics.get('lan', {}).get('status', 'unknown')}, "
                    f"WLAN associate "
                    f"{sum(w.get('associations', 0) for w in lan_wlan_metrics.get('wlans', []))}"
                )

                for warning in wan_dsl_metrics["errors"]:
                    print(
                        f"ATTENZIONE WAN/DSL: {warning}",
                        file=sys.stderr,
                    )

                for warning in lan_wlan_metrics["errors"]:
                    print(
                        f"ATTENZIONE LAN/WLAN: {warning}",
                        file=sys.stderr,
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
