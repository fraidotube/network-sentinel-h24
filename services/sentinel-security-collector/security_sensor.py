from __future__ import annotations

import ipaddress
import json
import os
import time
import urllib.request
import urllib.parse
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

EVE_PATH = Path(os.getenv("SURICATA_EVE_PATH", "/suricata/eve.json"))
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
SNAPSHOT_PATH = DATA_DIR / "security_sensor_snapshot.json"
HOME_NET = ipaddress.ip_network(os.getenv("SECURITY_HOME_NET", "192.0.2.0/24"), strict=False)
WINDOW_HOURS = max(1, int(os.getenv("SECURITY_WINDOW_HOURS", "24")))
SNAPSHOT_INTERVAL = max(2, int(os.getenv("SECURITY_SNAPSHOT_INTERVAL", "5")))
INITIAL_SCAN_BYTES = max(1_048_576, int(os.getenv("SECURITY_INITIAL_SCAN_BYTES", str(64 * 1024 * 1024))))
MAX_RECORDS = max(1000, int(os.getenv("SECURITY_MAX_RECORDS", "50000")))
VERSION = "1.1.0-alpha2"
URLHAUS_ENABLED = os.getenv("SECURITY_URLHAUS_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
URLHAUS_URL_TEMPLATE = os.getenv(
    "SECURITY_URLHAUS_URL",
    "https://urlhaus-api.abuse.ch/v2/files/exports/{auth_key}/hostfile.txt",
).strip()
URLHAUS_AUTH_KEY = os.getenv("SECURITY_URLHAUS_AUTH_KEY", "").strip()
URLHAUS_REFRESH_SECONDS = max(3600, int(os.getenv("SECURITY_URLHAUS_REFRESH_SECONDS", "21600")))
URLHAUS_TIMEOUT_SECONDS = max(5, int(os.getenv("SECURITY_URLHAUS_TIMEOUT_SECONDS", "20")))
URLHAUS_STALE_SECONDS = max(3600, int(os.getenv("SECURITY_URLHAUS_STALE_SECONDS", "86400")))
URLHAUS_CACHE = DATA_DIR / "security_urlhaus_hostfile.txt"

urlhaus_domains: set[str] = set()
urlhaus_ips: set[str] = set()
urlhaus_last_update: str | None = None
urlhaus_last_error: str | None = None
urlhaus_status = "not_checked"
urlhaus_last_refresh_monotonic = 0.0

records: deque[dict[str, Any]] = deque(maxlen=MAX_RECORDS)
parser_errors = 0
raw_events_total = 0
truncated_by_capacity = False
initial_scan_partial = False
last_event_at: str | None = None
last_stats: dict[str, Any] = {}




def normalize_domain(value: Any) -> str:
    text = str(value or "").strip().lower().rstrip(".")
    if not text:
        return ""
    if "://" in text:
        try:
            text = (urllib.parse.urlparse(text).hostname or "").lower().rstrip(".")
        except Exception:
            return ""
    return text


def parse_urlhaus_hostfile(text: str) -> tuple[set[str], set[str]]:
    domains: set[str] = set()
    ips: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        indicator = normalize_domain(parts[1])
        if not indicator:
            continue
        try:
            ipaddress.ip_address(indicator)
            ips.add(indicator)
        except Exception:
            domains.add(indicator)
    return domains, ips


def load_urlhaus_cache() -> bool:
    global urlhaus_domains, urlhaus_ips, urlhaus_last_update, urlhaus_last_error
    if not URLHAUS_CACHE.is_file():
        return False
    try:
        text = URLHAUS_CACHE.read_text(encoding="utf-8", errors="ignore")
        domains, ips = parse_urlhaus_hostfile(text)
        if not domains and not ips:
            return False
        urlhaus_domains, urlhaus_ips = domains, ips
        urlhaus_last_update = datetime.fromtimestamp(URLHAUS_CACHE.stat().st_mtime, timezone.utc).astimezone().isoformat(timespec="seconds")
        return True
    except Exception as exc:
        urlhaus_last_error = f"cache_error:{type(exc).__name__}"
        return False


def urlhaus_is_stale(now: datetime | None = None) -> bool:
    if not urlhaus_last_update:
        return True
    updated = parse_ts(urlhaus_last_update)
    if updated is None:
        return True
    current = now or now_utc()
    return (current - updated.astimezone(timezone.utc)).total_seconds() > URLHAUS_STALE_SECONDS


def urlhaus_public_source() -> str:
    template = URLHAUS_URL_TEMPLATE
    if "{auth_key}" in template:
        return template
    # Do not echo malformed custom values: they may contain an embedded credential.
    return "invalid_urlhaus_template"


def _urlhaus_safe_error(exc: Exception) -> tuple[str, str]:
    # Never include exception text: urllib errors can contain the full URL, including Auth-Key.
    if isinstance(exc, urllib.error.HTTPError):
        return "http_error", f"HTTP {exc.code}"
    if isinstance(exc, urllib.error.URLError):
        reason = exc.reason
        return "network_error", f"network_error:{type(reason).__name__}"
    return "refresh_error", f"refresh_error:{type(exc).__name__}"


def refresh_urlhaus(force: bool = False) -> None:
    global urlhaus_domains, urlhaus_ips, urlhaus_last_update, urlhaus_last_error, urlhaus_status, urlhaus_last_refresh_monotonic
    if not URLHAUS_ENABLED:
        urlhaus_status = "disabled"
        urlhaus_last_error = "disabled"
        return
    now_mono = time.monotonic()
    if not force and urlhaus_last_refresh_monotonic and now_mono - urlhaus_last_refresh_monotonic < URLHAUS_REFRESH_SECONDS:
        return
    urlhaus_last_refresh_monotonic = now_mono
    if not URLHAUS_AUTH_KEY:
        urlhaus_status = "auth_key_missing"
        urlhaus_last_error = "auth_key_missing"
        if not urlhaus_domains and not urlhaus_ips:
            load_urlhaus_cache()
        print("URLhaus refresh skipped: Auth-Key not configured", flush=True)
        return
    if "{auth_key}" not in URLHAUS_URL_TEMPLATE:
        urlhaus_status = "configuration_error"
        urlhaus_last_error = "url_template_missing_auth_key_placeholder"
        print("URLhaus refresh skipped: invalid endpoint template", flush=True)
        return
    try:
        request_url = URLHAUS_URL_TEMPLATE.replace(
            "{auth_key}", urllib.parse.quote(URLHAUS_AUTH_KEY, safe="")
        )
        req = urllib.request.Request(request_url, headers={"User-Agent": "Network-Sentinel-H24/2 M2"})
        with urllib.request.urlopen(req, timeout=URLHAUS_TIMEOUT_SECONDS) as r:
            raw = r.read(8 * 1024 * 1024)
        text = raw.decode("utf-8", errors="ignore")
        domains, ips = parse_urlhaus_hostfile(text)
        if not domains and not ips:
            raise RuntimeError("feed vuoto/non valido")
        URLHAUS_CACHE.parent.mkdir(parents=True, exist_ok=True)
        tmp_cache = URLHAUS_CACHE.with_suffix(URLHAUS_CACHE.suffix + ".tmp")
        tmp_cache.write_text(text, encoding="utf-8")
        os.replace(tmp_cache, URLHAUS_CACHE)
        urlhaus_domains, urlhaus_ips = domains, ips
        urlhaus_last_update = now_utc().astimezone().isoformat(timespec="seconds")
        urlhaus_status = "ok"
        urlhaus_last_error = None
        print(f"URLhaus: {len(domains)} domini, {len(ips)} IP caricati", flush=True)
    except Exception as exc:
        urlhaus_status, urlhaus_last_error = _urlhaus_safe_error(exc)
        if not urlhaus_domains and not urlhaus_ips:
            load_urlhaus_cache()
        print(f"URLhaus refresh warning: {urlhaus_status}: {urlhaus_last_error}", flush=True)


def domain_matches_urlhaus(name: str) -> str | None:
    d = normalize_domain(name)
    if not d:
        return None
    try:
        ipaddress.ip_address(d)
        return d if d in urlhaus_ips else None
    except Exception:
        pass
    candidate = d
    while candidate:
        if candidate in urlhaus_domains:
            return candidate
        if "." not in candidate:
            break
        candidate = candidate.split(".", 1)[1]
    return None


def row_urlhaus_indicator(row: dict[str, Any]) -> tuple[str | None, str | None]:
    for field in ("dns_name", "sni", "hostname", "url"):
        value = row.get(field)
        if not value:
            continue
        matched = domain_matches_urlhaus(str(value))
        if matched:
            return matched, field
    remote = str(row.get("remote_ip") or "")
    if remote and remote in urlhaus_ips:
        return remote, "remote_ip"
    return None, None

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone().isoformat(timespec="seconds") if dt else None


def normalize_mac(value: Any) -> str:
    raw = str(value or "").strip().upper().replace("-", ":")
    parts = raw.split(":")
    if len(parts) != 6 or any(len(p) != 2 for p in parts):
        return ""
    return ":".join(parts)


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def is_home(value: Any) -> bool:
    try:
        return ipaddress.ip_address(str(value)) in HOME_NET
    except Exception:
        return False


def is_external_pair(src: str, dst: str) -> bool:
    return is_home(src) ^ is_home(dst)


def local_remote(src: str, dst: str) -> tuple[str | None, str | None, str | None]:
    src_home, dst_home = is_home(src), is_home(dst)
    if src_home and not dst_home:
        return src, dst, "outbound"
    if dst_home and not src_home:
        return dst, src, "inbound"
    if src_home and dst_home:
        return src, dst, "local"
    return None, None, None


def device_index() -> dict[str, dict[str, Any]]:
    auth_raw = load_json(DATA_DIR / "authorized_hosts.json", {})
    auth = auth_raw.get("hosts", auth_raw) if isinstance(auth_raw, dict) else {}
    states_raw = load_json(DATA_DIR / "device_states.json", {})
    states = states_raw.get("devices", states_raw) if isinstance(states_raw, dict) else {}
    pending_raw = load_json(DATA_DIR / "pending_devices.json", [])
    decisions_raw = load_json(DATA_DIR / "device_discovery_decisions.json", {"devices": {}})
    decisions = decisions_raw.get("devices", {}) if isinstance(decisions_raw, dict) else {}

    macs: set[str] = set()
    for source in (auth, states):
        if isinstance(source, dict):
            macs.update(normalize_mac(k) for k in source.keys())
    if isinstance(pending_raw, list):
        macs.update(normalize_mac(r.get("mac")) for r in pending_raw if isinstance(r, dict))
    macs.discard("")

    pending_map = {
        normalize_mac(r.get("mac")): r
        for r in pending_raw
        if isinstance(r, dict) and normalize_mac(r.get("mac"))
    } if isinstance(pending_raw, list) else {}

    result: dict[str, dict[str, Any]] = {}
    for mac in macs:
        state = {}
        if isinstance(pending_map.get(mac), dict):
            state.update(pending_map[mac])
        if isinstance(states, dict) and isinstance(states.get(mac), dict):
            state.update(states[mac])
        auth_item = auth.get(mac, {}) if isinstance(auth, dict) and isinstance(auth.get(mac), dict) else {}
        ip = str(state.get("ip") or "").strip()
        if not ip:
            continue
        decision = decisions.get(mac, {}) if isinstance(decisions, dict) and isinstance(decisions.get(mac), dict) else {}
        registered = mac in auth if isinstance(auth, dict) else False
        status = "registered" if registered else "ignored" if str(decision.get("decision") or "").lower() == "ignored" else "pending"
        result[ip] = {
            "mac": mac,
            "name": str(auth_item.get("nickname") or state.get("hostname") or state.get("name") or mac).strip(),
            "ip": ip,
            "registered": registered,
            "discovery_status": status,
        }
    return result


def get_dns_name(event: dict[str, Any]) -> str | None:
    dns = event.get("dns")
    if not isinstance(dns, dict):
        return None
    for key in ("rrname", "query", "name"):
        value = dns.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().rstrip(".")
    queries = dns.get("queries")
    if isinstance(queries, list):
        for item in queries:
            if isinstance(item, dict):
                value = item.get("rrname") or item.get("name")
                if isinstance(value, str) and value.strip():
                    return value.strip().rstrip(".")
    return None


def nested_number(obj: Any, candidates: tuple[str, ...]) -> int | float | None:
    found: list[tuple[str, int | float]] = []
    def walk(value: Any, path: str = "") -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                p = f"{path}.{key}" if path else str(key)
                if isinstance(child, (int, float)):
                    found.append((p.lower(), child))
                else:
                    walk(child, p)
    walk(obj)
    for candidate in candidates:
        c = candidate.lower()
        for path, value in found:
            if path.endswith(c):
                return value
    return None


def normalize_event(event: dict[str, Any]) -> dict[str, Any] | None:
    global last_stats
    etype = str(event.get("event_type") or "").lower()
    ts = parse_ts(event.get("timestamp")) or now_utc()
    src = str(event.get("src_ip") or "")
    dst = str(event.get("dest_ip") or "")

    if etype == "stats":
        stats = event.get("stats") if isinstance(event.get("stats"), dict) else {}
        last_stats = {
            "timestamp": iso(ts),
            "kernel_packets": nested_number(stats, ("capture.kernel_packets", "kernel_packets")),
            "kernel_drops": nested_number(stats, ("capture.kernel_drops", "kernel_drops")),
            "decoder_packets": nested_number(stats, ("decoder.pkts", "decoder.packets", "pkts")),
            "alerts": nested_number(stats, ("detect.alert", "alerts")),
        }
        return None

    local_ip, remote_ip, direction = local_remote(src, dst)
    if not local_ip:
        return None

    # Keep DNS requests from a LAN client to the local resolver/router as they
    # are valuable destination metadata. Other local-to-local traffic is outside
    # the scope of this uplink-oriented sensor view.
    if direction == "local" and etype != "dns":
        return None

    base: dict[str, Any] = {
        "timestamp": iso(ts),
        "epoch": ts.timestamp(),
        "event_type": etype,
        "local_ip": local_ip,
        "remote_ip": remote_ip,
        "direction": direction,
        "src_ip": src,
        "src_port": event.get("src_port"),
        "dest_ip": dst,
        "dest_port": event.get("dest_port"),
        "proto": event.get("proto"),
        "app_proto": event.get("app_proto"),
        "flow_id": event.get("flow_id"),
    }

    if etype == "alert":
        alert = event.get("alert") if isinstance(event.get("alert"), dict) else {}
        base.update({
            "signature": alert.get("signature"),
            "signature_id": alert.get("signature_id"),
            "category": alert.get("category"),
            "suricata_severity": alert.get("severity"),
            "action": alert.get("action"),
        })
        return base

    if etype == "dns":
        base["dns_name"] = get_dns_name(event)
        dns = event.get("dns") if isinstance(event.get("dns"), dict) else {}
        base["dns_type"] = dns.get("rrtype") or dns.get("type")
        return base

    if etype == "tls":
        tls = event.get("tls") if isinstance(event.get("tls"), dict) else {}
        base.update({
            "sni": tls.get("sni"),
            "tls_version": tls.get("version"),
            "subject": tls.get("subject"),
            "issuer": tls.get("issuerdn") or tls.get("issuer"),
            "ja3": tls.get("ja3", {}).get("hash") if isinstance(tls.get("ja3"), dict) else tls.get("ja3"),
        })
        return base

    if etype == "http":
        http = event.get("http") if isinstance(event.get("http"), dict) else {}
        base.update({
            "hostname": http.get("hostname"),
            "url": http.get("url"),
            "http_host": http.get("hostname"),
            "http_method": http.get("http_method"),
            "status": http.get("status"),
        })
        return base

    if etype == "flow":
        flow = event.get("flow") if isinstance(event.get("flow"), dict) else {}
        to_server = int(flow.get("bytes_toserver") or 0)
        to_client = int(flow.get("bytes_toclient") or 0)
        if direction == "outbound":
            bytes_out, bytes_in = to_server, to_client
        elif direction == "inbound":
            bytes_out, bytes_in = to_client, to_server
        else:
            bytes_out = bytes_in = 0
        base.update({
            "bytes_out": bytes_out,
            "bytes_in": bytes_in,
            "pkts_toserver": int(flow.get("pkts_toserver") or 0),
            "pkts_toclient": int(flow.get("pkts_toclient") or 0),
            "state": flow.get("state"),
            "reason": flow.get("reason"),
        })
        return base

    return None


def append_event(event: dict[str, Any]) -> None:
    global parser_errors, raw_events_total, last_event_at, truncated_by_capacity
    raw_events_total += 1
    last_event_at = str(event.get("timestamp") or last_event_at or "") or None
    try:
        row = normalize_event(event)
    except Exception:
        parser_errors += 1
        return
    if row is not None:
        if len(records) == records.maxlen:
            truncated_by_capacity = True
        records.append(row)


def prune() -> None:
    cutoff = (now_utc() - timedelta(hours=WINDOW_HOURS)).timestamp()
    while records and float(records[0].get("epoch") or 0) < cutoff:
        records.popleft()


def build_snapshot() -> dict[str, Any]:
    prune()
    devices_by_ip = device_index()
    per_ip: dict[str, dict[str, Any]] = {}
    top: dict[str, dict[str, Any]] = {}
    recent_alerts: list[dict[str, Any]] = []
    recent_dns: list[dict[str, Any]] = []
    recent_threat_intel: list[dict[str, Any]] = []
    event_counts: Counter[str] = Counter()
    engine_diagnostics = 0
    security_alerts = 0
    threat_intel_events = 0
    threat_intel_unique: set[tuple[str, str]] = set()
    bytes_in = bytes_out = 0

    def device_bucket(ip: str) -> dict[str, Any]:
        if ip not in per_ip:
            identity = devices_by_ip.get(ip, {"mac": None, "name": ip, "ip": ip, "registered": False, "discovery_status": "unknown"})
            per_ip[ip] = {
                **identity,
                "alerts": 0,
                "raw_alerts": 0,
                "engine_diagnostics": 0,
                "threat_intel_hits": 0,
                "threat_intel_unique": set(),
                "dns_queries": 0,
                "tls_sessions": 0,
                "http_transactions": 0,
                "flows": 0,
                "bytes_out": 0,
                "bytes_in": 0,
                "unique_destinations": set(),
                "last_seen": None,
                "recent_alerts": [],
                "recent_dns": [],
                "recent_tls": [],
                "recent_threat_intel": [],
                "top_destinations": {},
            }
        return per_ip[ip]

    for row in records:
        etype = str(row.get("event_type") or "")
        event_counts[etype] += 1
        local_ip = str(row.get("local_ip") or "")
        if not local_ip:
            continue
        bucket = device_bucket(local_ip)
        bucket["last_seen"] = row.get("timestamp") or bucket["last_seen"]
        remote = str(row.get("remote_ip") or "")

        if etype == "alert":
            bucket["raw_alerts"] += 1
            signature = str(row.get("signature") or "")
            if signature.startswith("SURICATA "):
                bucket["engine_diagnostics"] += 1
                engine_diagnostics += 1
            else:
                bucket["alerts"] += 1
                security_alerts += 1
                alert = {k: row.get(k) for k in ("timestamp", "remote_ip", "src_ip", "src_port", "dest_ip", "dest_port", "app_proto", "signature", "signature_id", "category", "suricata_severity", "action")}
                bucket["recent_alerts"].append(alert)
                recent_alerts.append({**alert, "device_ip": local_ip})
        elif etype == "dns":
            bucket["dns_queries"] += 1
            item = {k: row.get(k) for k in ("timestamp", "remote_ip", "dns_name", "dns_type")}
            bucket["recent_dns"].append(item)
            recent_dns.append({**item, "device_ip": local_ip})
        elif etype == "tls":
            bucket["tls_sessions"] += 1
            bucket["recent_tls"].append({k: row.get(k) for k in ("timestamp", "remote_ip", "dest_port", "sni", "tls_version", "subject", "issuer", "ja3")})
        elif etype == "http":
            bucket["http_transactions"] += 1
        elif etype == "flow":
            bucket["flows"] += 1
            bo = int(row.get("bytes_out") or 0)
            bi = int(row.get("bytes_in") or 0)
            bucket["bytes_out"] += bo
            bucket["bytes_in"] += bi
            bytes_out += bo
            bytes_in += bi
            if remote and row.get("direction") != "local":
                bucket["unique_destinations"].add(remote)
                d = bucket["top_destinations"].setdefault(remote, {"ip": remote, "flows": 0, "bytes_out": 0, "bytes_in": 0, "last_seen": None, "ports": set()})
                d["flows"] += 1
                d["bytes_out"] += bo
                d["bytes_in"] += bi
                d["last_seen"] = row.get("timestamp")
                port = row.get("dest_port") if row.get("direction") == "outbound" else row.get("src_port")
                if port is not None:
                    d["ports"].add(int(port))

                g = top.setdefault(remote, {"ip": remote, "flows": 0, "bytes_out": 0, "bytes_in": 0, "last_seen": None, "devices": set(), "ports": set()})
                g["flows"] += 1
                g["bytes_out"] += bo
                g["bytes_in"] += bi
                g["last_seen"] = row.get("timestamp")
                g["devices"].add(local_ip)
                g["ports"].update(d["ports"])

        indicator, indicator_source = row_urlhaus_indicator(row)
        if indicator:
            threat_intel_events += 1
            threat_intel_unique.add(("urlhaus", indicator))
            bucket["threat_intel_hits"] += 1
            bucket["threat_intel_unique"].add(("urlhaus", indicator))
            hit = {
                "timestamp": row.get("timestamp"),
                "provider": "URLhaus",
                "indicator": indicator,
                "indicator_source": indicator_source,
                "remote_ip": row.get("remote_ip"),
                "event_type": etype,
                "dns_name": row.get("dns_name"),
                "sni": row.get("sni"),
                "hostname": row.get("hostname") or row.get("http_host"),
            }
            bucket["recent_threat_intel"].append(hit)
            recent_threat_intel.append({**hit, "device_ip": local_ip})

    def finalize_device(bucket: dict[str, Any]) -> dict[str, Any]:
        dests = sorted(bucket.pop("top_destinations").values(), key=lambda x: (x["bytes_out"] + x["bytes_in"], x["flows"]), reverse=True)[:20]
        for item in dests:
            item["ports"] = sorted(item["ports"])[:12]
        bucket["unique_destinations"] = len(bucket["unique_destinations"])
        bucket["threat_intel_unique"] = len(bucket["threat_intel_unique"])
        bucket["recent_alerts"] = list(reversed(bucket["recent_alerts"][-25:]))
        bucket["recent_dns"] = list(reversed(bucket["recent_dns"][-25:]))
        bucket["recent_tls"] = list(reversed(bucket["recent_tls"][-25:]))
        bucket["recent_threat_intel"] = list(reversed(bucket["recent_threat_intel"][-25:]))
        bucket["top_destinations"] = dests
        return bucket

    devices = [finalize_device(v) for v in per_ip.values()]
    devices.sort(key=lambda x: (x.get("alerts", 0), x.get("bytes_out", 0) + x.get("bytes_in", 0)), reverse=True)

    top_rows = sorted(top.values(), key=lambda x: (x["bytes_out"] + x["bytes_in"], x["flows"]), reverse=True)[:30]
    for item in top_rows:
        item["devices"] = sorted(item["devices"])
        item["ports"] = sorted(item["ports"])[:12]

    recent_alerts = list(reversed(recent_alerts[-100:]))
    for item in recent_alerts:
        identity = devices_by_ip.get(str(item.get("device_ip") or ""), {})
        item["device_mac"] = identity.get("mac")
        item["device_name"] = identity.get("name") or item.get("device_ip")

    recent_dns = list(reversed(recent_dns[-100:]))
    for item in recent_dns:
        identity = devices_by_ip.get(str(item.get("device_ip") or ""), {})
        item["device_mac"] = identity.get("mac")
        item["device_name"] = identity.get("name") or item.get("device_ip")

    recent_threat_intel = list(reversed(recent_threat_intel[-100:]))
    for item in recent_threat_intel:
        identity = devices_by_ip.get(str(item.get("device_ip") or ""), {})
        item["device_mac"] = identity.get("mac")
        item["device_name"] = identity.get("name") or item.get("device_ip")

    oldest = parse_ts(records[0].get("timestamp")) if records else None
    latest = parse_ts(records[-1].get("timestamp")) if records else None
    return {
        "version": VERSION,
        "generated_at": iso(now_utc()),
        "window_hours": WINDOW_HOURS,
        "coverage": {
            "oldest_event_at": iso(oldest),
            "latest_event_at": iso(latest),
            "partial": bool(initial_scan_partial or truncated_by_capacity),
            "max_records": MAX_RECORDS,
            "records_in_memory": len(records),
        },
        "sensor": {
            "eve_path": str(EVE_PATH),
            "eve_present": EVE_PATH.is_file(),
            "last_event_at": last_event_at,
            "raw_events_total_since_collector_start": raw_events_total,
            "parser_errors": parser_errors,
            "stats": last_stats,
        },
        "threat_intelligence": {
            "urlhaus": {
                "enabled": URLHAUS_ENABLED,
                "available": bool(urlhaus_domains or urlhaus_ips),
                "source": urlhaus_public_source(),
                "last_update": urlhaus_last_update,
                "last_successful_update": urlhaus_last_update,
                "last_error": urlhaus_last_error,
                "status": urlhaus_status,
                "stale": urlhaus_is_stale(),
                "domain_indicators": len(urlhaus_domains),
                "ip_indicators": len(urlhaus_ips),
            }
        },
        "summary": {
            "alerts": security_alerts,
            "raw_alerts": event_counts.get("alert", 0),
            "engine_diagnostics": engine_diagnostics,
            "threat_intel_hits": threat_intel_events,
            "threat_intel_unique": len(threat_intel_unique),
            "dns_queries": event_counts.get("dns", 0),
            "tls_sessions": event_counts.get("tls", 0),
            "http_transactions": event_counts.get("http", 0),
            "flows": event_counts.get("flow", 0),
            "bytes_out": bytes_out,
            "bytes_in": bytes_in,
            "unique_destinations": len(top),
            "devices_observed": len(devices),
        },
        "top_destinations": top_rows,
        "recent_alerts": recent_alerts,
        "recent_dns": recent_dns,
        "recent_threat_intel": recent_threat_intel,
        "devices": devices,
    }


def initial_scan() -> int:
    global initial_scan_partial
    if not EVE_PATH.is_file():
        return 0
    size = EVE_PATH.stat().st_size
    start = max(0, size - INITIAL_SCAN_BYTES)
    initial_scan_partial = start > 0
    count = 0
    with EVE_PATH.open("rb") as fh:
        if start:
            fh.seek(start)
            fh.readline()
        for raw in fh:
            try:
                event = json.loads(raw.decode("utf-8", errors="replace"))
                if isinstance(event, dict):
                    ts = parse_ts(event.get("timestamp"))
                    if ts and ts >= now_utc() - timedelta(hours=WINDOW_HOURS):
                        append_event(event)
                        count += 1
            except Exception:
                continue
    return count


def run() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Sentinel Security Collector {VERSION} avviato; EVE={EVE_PATH}; HOME_NET={HOME_NET}", flush=True)
    load_urlhaus_cache()
    refresh_urlhaus(force=True)
    scanned = initial_scan()
    print(f"Initial EVE scan: {scanned} eventi nella finestra", flush=True)
    atomic_write_json(SNAPSHOT_PATH, build_snapshot())

    fh = None
    inode = None
    pos = 0
    last_snapshot = 0.0
    while True:
        try:
            refresh_urlhaus()
            if not EVE_PATH.is_file():
                if time.monotonic() - last_snapshot >= SNAPSHOT_INTERVAL:
                    atomic_write_json(SNAPSHOT_PATH, build_snapshot())
                    last_snapshot = time.monotonic()
                time.sleep(1)
                continue
            stat = EVE_PATH.stat()
            if fh is None or inode != stat.st_ino or stat.st_size < pos:
                if fh is not None:
                    fh.close()
                fh = EVE_PATH.open("r", encoding="utf-8", errors="replace")
                inode = stat.st_ino
                fh.seek(0, os.SEEK_END)
                pos = fh.tell()
            line = fh.readline()
            if line:
                pos = fh.tell()
                try:
                    event = json.loads(line)
                    if isinstance(event, dict):
                        append_event(event)
                except Exception:
                    globals()["parser_errors"] += 1
                continue
            if time.monotonic() - last_snapshot >= SNAPSHOT_INTERVAL:
                atomic_write_json(SNAPSHOT_PATH, build_snapshot())
                last_snapshot = time.monotonic()
            time.sleep(0.25)
        except Exception as exc:
            print(f"collector loop error: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    run()
