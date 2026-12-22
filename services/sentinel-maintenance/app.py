import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query

VERSION = "1.1.2"
API_KEY = os.getenv("SENTINEL_MAINTENANCE_API_KEY", "").strip()
HOST_ROOT = Path(os.getenv("SENTINEL_HOST_ROOT", "/share/Container"))
BACKUP_ROOT = Path(os.getenv("SENTINEL_BACKUP_ROOT", str(HOST_ROOT / "network-sentinel-backups")))
BACKUP_SCRIPT = Path(os.getenv("SENTINEL_BACKUP_SCRIPT", "/opt/network-sentinel/sentinel-backup.sh"))
CONFIG_ROOT = Path(os.getenv("SENTINEL_CONFIG_ROOT", str(HOST_ROOT / "network-sentinel-config")))
ENV_FILE = Path(os.getenv("SENTINEL_ENV_FILE", str(CONFIG_ROOT / "config/sentinel.env")))
COMPOSE_FILE = Path(os.getenv("SENTINEL_COMPOSE_FILE", str(CONFIG_ROOT / "docker-compose.env.yml")))
ENV_HISTORY_DIR = Path(os.getenv("SENTINEL_ENV_HISTORY_DIR", str(CONFIG_ROOT / "config/history")))
MAX_LIST_ITEMS = 100

# Allowlist amministrativa: nessun nome arbitrario può essere letto o scritto.
# Le chiavi infrastrutturali ad alto impatto restano visibili solo come stato configurato.
CREDENTIALS: dict[str, dict[str, Any]] = {
    "FRITZ_USER": {"label": "FRITZ!Box - utente", "group": "FRITZ!Box", "editable": True, "revealable": True, "services": ["fritz-influx", "telegram-bot", "sentinel-api"]},
    "FRITZ_PASSWORD": {"label": "FRITZ!Box - password", "group": "FRITZ!Box", "editable": True, "revealable": True, "services": ["fritz-influx", "telegram-bot", "sentinel-api"]},
    "TELEGRAM_BOT_TOKEN": {"label": "Telegram - bot token", "group": "Telegram", "editable": True, "revealable": True, "services": ["telegram-bot", "sentinel-event-monitor"]},
    "TELEGRAM_CHAT_ID": {"label": "Telegram - chat ID", "group": "Telegram", "editable": True, "revealable": True, "services": ["telegram-bot", "sentinel-event-monitor"]},
    "KUMA_USERNAME": {"label": "Uptime Kuma - utente", "group": "Uptime Kuma", "editable": True, "revealable": True, "services": ["sentinel-kuma-bridge"]},
    "KUMA_PASSWORD": {"label": "Uptime Kuma - password", "group": "Uptime Kuma", "editable": True, "revealable": True, "services": ["sentinel-kuma-bridge"]},
    "HEALTHCHECKS_PING_URL": {"label": "Healthchecks - ping URL", "group": "Healthchecks", "editable": True, "revealable": True, "services": ["heartbeat"]},
    "HEALTHCHECKS_API_KEY": {"label": "Healthchecks - API key", "group": "Healthchecks", "editable": True, "revealable": True, "services": ["sentinel-api"]},
    "HEALTHCHECKS_CHECK_UUID": {"label": "Healthchecks - check UUID", "group": "Healthchecks", "editable": True, "revealable": True, "services": ["sentinel-api"]},
    "TELEGRAF_SNMPV3_AUTH_PASSWORD": {"label": "SNMPv3 - auth password", "group": "SNMP", "editable": True, "revealable": True, "services": ["telegraf"]},
    "TELEGRAF_SNMPV3_PRIV_PASSWORD": {"label": "SNMPv3 - privacy password", "group": "SNMP", "editable": True, "revealable": True, "services": ["telegraf"]},
    "TELEGRAF_DLINK_COMMUNITY": {"label": "D-Link - community SNMP", "group": "SNMP", "editable": True, "revealable": True, "services": ["telegraf"]},
    "INFLUX_FRITZ_WRITE_TOKEN": {"label": "InfluxDB - write FRITZ", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "INFLUX_APP_READ_TOKEN": {"label": "InfluxDB - read applicazioni", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "INFLUX_GRAFANA_READ_TOKEN": {"label": "InfluxDB - read Grafana", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "INFLUX_TELEGRAF_WRITE_TOKEN": {"label": "InfluxDB - write Telegraf", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "SENTINEL_API_KEY": {"label": "Sentinel API key", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "SENTINEL_MAINTENANCE_API_KEY": {"label": "Maintenance API key", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
    "SENTINEL_ADMIN_API_KEY": {"label": "Admin API key", "group": "Chiavi interne", "editable": False, "revealable": False, "services": []},
}

app = FastAPI(title="Network Sentinel Maintenance", version=VERSION, description="Servizio interno per backup e operazioni amministrative controllate")
_state_lock = threading.Lock()
_state: dict[str, Any] = {"status": "idle", "started_at": None, "finished_at": None, "exit_code": None, "message": "Nessuna operazione in corso", "latest_backup": None}


def require_key(x_maintenance_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="SENTINEL_MAINTENANCE_API_KEY non configurata")
    if x_maintenance_key != API_KEY:
        raise HTTPException(status_code=401, detail="Chiave maintenance non valida")


def iso_utc(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def backup_info(path: Path, verify_checksum: bool = False) -> dict[str, Any]:
    stat = path.stat(); checksum_path = Path(f"{path}.sha256"); stored_checksum = None; checksum_valid = None
    if checksum_path.is_file():
        first_line = checksum_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        if first_line: stored_checksum = first_line[0].split()[0]
    if verify_checksum and stored_checksum: checksum_valid = sha256_file(path) == stored_checksum
    return {"id": path.name.removesuffix(".tar.gz"), "filename": path.name, "created_at": iso_utc(stat.st_mtime), "size_bytes": stat.st_size, "checksum_file_present": checksum_path.is_file(), "sha256": stored_checksum, "checksum_valid": checksum_valid}


def list_backups(limit: int, verify_checksum: bool = False) -> list[dict[str, Any]]:
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    paths = sorted(BACKUP_ROOT.glob("network-sentinel-*.tar.gz"), key=lambda item: item.stat().st_mtime, reverse=True)
    return [backup_info(path, verify_checksum) for path in paths[:limit]]


def set_state(**values: Any) -> None:
    with _state_lock: _state.update(values)


def get_state() -> dict[str, Any]:
    with _state_lock: return dict(_state)


def run_backup() -> None:
    set_state(status="running", started_at=datetime.now(timezone.utc).isoformat(), finished_at=None, exit_code=None, message="Backup in corso", latest_backup=None)
    before = {path.name for path in BACKUP_ROOT.glob("network-sentinel-*.tar.gz")}
    try:
        completed = subprocess.run([str(BACKUP_SCRIPT), "--execute"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=1800, check=False, env={**os.environ, "CONFIG_ROOT": str(CONFIG_ROOT), "BACKUP_ROOT": str(BACKUP_ROOT)})
        output = completed.stdout.strip()
        after_paths = sorted((p for p in BACKUP_ROOT.glob("network-sentinel-*.tar.gz") if p.name not in before), key=lambda item: item.stat().st_mtime, reverse=True)
        latest = backup_info(after_paths[0], verify_checksum=True) if after_paths else None
        ok = completed.returncode == 0 and latest is not None
        set_state(status="completed" if ok else "failed", finished_at=datetime.now(timezone.utc).isoformat(), exit_code=0 if ok else completed.returncode, message="Backup completato" if ok else "Backup non completato", latest_backup=latest, log_tail=output.splitlines()[-30:])
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        set_state(status="failed", finished_at=datetime.now(timezone.utc).isoformat(), exit_code=124, message="Timeout del backup", log_tail=output.splitlines()[-30:])
    except Exception as exc:
        set_state(status="failed", finished_at=datetime.now(timezone.utc).isoformat(), exit_code=1, message=f"Errore interno: {exc}", log_tail=[])


def parse_env(path: Path = ENV_FILE) -> dict[str, str]:
    if not path.is_file():
        raise HTTPException(status_code=503, detail="File di configurazione credenziali non disponibile")
    result: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="strict").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        key, value = line.split("=", 1); key = key.strip(); value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}: value = value[1:-1]
        result[key] = value
    return result


def is_configured(value: str | None) -> bool:
    if value is None or value == "": return False
    upper = value.upper()
    return not (upper.startswith("INSERIRE_") or upper.startswith("CHANGE_ME") or upper == "PLACEHOLDER")


def masked(value: str | None) -> str:
    if not is_configured(value): return ""
    assert value is not None
    if len(value) <= 4: return "••••"
    return f"{value[:2]}••••••{value[-2:]}"


def credential_meta(key: str, values: dict[str, str]) -> dict[str, Any]:
    spec = CREDENTIALS[key]; value = values.get(key)
    return {"key": key, "label": spec["label"], "group": spec["group"], "configured": is_configured(value), "masked": masked(value), "editable": bool(spec["editable"]), "revealable": bool(spec["revealable"]), "restart_services": list(spec["services"])}


def safe_env_literal(value: str) -> str:
    if "\x00" in value or "\n" in value or "\r" in value:
        raise HTTPException(status_code=400, detail="Il valore non può contenere ritorni a capo")
    if "'" in value:
        raise HTTPException(status_code=400, detail="Il valore contiene un carattere non supportato dalla scrittura sicura V1")
    if len(value) > 8192:
        raise HTTPException(status_code=400, detail="Valore troppo lungo")
    return f"'{value}'"


def replace_env_value(text: str, key: str, value: str) -> str:
    new_line = f"{key}={safe_env_literal(value)}"
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=.*$")
    if pattern.search(text): return pattern.sub(new_line, text, count=1)
    suffix = "" if text.endswith("\n") else "\n"
    return text + suffix + new_line + "\n"


def validate_compose_with_env(temp_env: Path) -> None:
    completed = subprocess.run(["docker", "compose", "-p", "sentinel-metrics", "--env-file", str(temp_env), "-f", str(COMPOSE_FILE), "config"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=60, check=False)
    if completed.returncode != 0:
        raise HTTPException(status_code=400, detail="La nuova configurazione non supera il preflight Compose")


def atomic_update_env(key: str, value: str) -> Path:
    original = ENV_FILE.read_text(encoding="utf-8", errors="strict")
    updated = replace_env_value(original, key, value)
    ENV_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(ENV_HISTORY_DIR, 0o700)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    backup = ENV_HISTORY_DIR / f"sentinel.env.{stamp}.bak"
    backup.write_text(original, encoding="utf-8"); os.chmod(backup, 0o600)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(ENV_FILE.parent), prefix="sentinel.env.", suffix=".tmp", delete=False) as handle:
        handle.write(updated); tmp = Path(handle.name)
    os.chmod(tmp, 0o600)
    try:
        validate_compose_with_env(tmp)
        os.replace(tmp, ENV_FILE); os.chmod(ENV_FILE, 0o600)
    finally:
        if tmp.exists(): tmp.unlink(missing_ok=True)
    return backup


def recreate_services(services: list[str]) -> dict[str, Any]:
    if not services:
        return {"applied": True, "services": {}}
    cmd = ["docker", "compose", "-p", "sentinel-metrics", "--env-file", str(ENV_FILE), "-f", str(COMPOSE_FILE), "up", "-d", "--no-deps", "--force-recreate", *services]
    completed = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300, check=False)
    if completed.returncode != 0:
        raise RuntimeError("recreate_failed")
    states: dict[str, bool] = {}
    for service in services:
        probe = subprocess.run(["docker", "compose", "-p", "sentinel-metrics", "--env-file", str(ENV_FILE), "-f", str(COMPOSE_FILE), "ps", "--status", "running", "-q", service], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=30, check=False)
        states[service] = bool(probe.stdout.strip())
    if not all(states.values()):
        raise RuntimeError("service_not_running")
    return {"applied": True, "services": states}


def rollback_env(backup: Path, services: list[str]) -> bool:
    try:
        original = backup.read_text(encoding="utf-8", errors="strict")
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(ENV_FILE.parent), prefix="sentinel.env.rollback.", suffix=".tmp", delete=False) as handle:
            handle.write(original)
            tmp = Path(handle.name)
        os.chmod(tmp, 0o600)
        try:
            validate_compose_with_env(tmp)
            os.replace(tmp, ENV_FILE)
            os.chmod(ENV_FILE, 0o600)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        recreate_services(services)
        return True
    except Exception:
        return False


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "sentinel-maintenance", "version": VERSION, "backup_root": str(BACKUP_ROOT), "backup_script_present": BACKUP_SCRIPT.is_file(), "docker_socket_present": Path("/var/run/docker.sock").exists(), "credentials_file_present": ENV_FILE.is_file()}

@app.get("/api/v1/backups", dependencies=[Depends(require_key)])
def backups(limit: int = Query(default=20, ge=1, le=MAX_LIST_ITEMS)) -> dict[str, Any]: return {"total": len(items := list_backups(limit=limit, verify_checksum=False)), "items": items}

@app.get("/api/v1/backups/status", dependencies=[Depends(require_key)])
def backup_status() -> dict[str, Any]: return get_state()

@app.post("/api/v1/backups", dependencies=[Depends(require_key)], status_code=202)
def create_backup() -> dict[str, Any]:
    with _state_lock:
        if _state["status"] == "running": raise HTTPException(status_code=409, detail="Backup già in corso")
        _state.update({"status": "starting", "started_at": datetime.now(timezone.utc).isoformat(), "finished_at": None, "exit_code": None, "message": "Avvio backup", "latest_backup": None, "log_tail": []})
    threading.Thread(target=run_backup, daemon=True).start(); return get_state()

@app.get("/api/v1/backups/{backup_id}", dependencies=[Depends(require_key)])
def backup_detail(backup_id: str) -> dict[str, Any]:
    if not backup_id.startswith("network-sentinel-"): raise HTTPException(status_code=400, detail="ID backup non valido")
    path = BACKUP_ROOT / f"{backup_id}.tar.gz"
    if not path.is_file(): raise HTTPException(status_code=404, detail="Backup non trovato")
    return backup_info(path, verify_checksum=True)

@app.get("/api/v1/credentials", dependencies=[Depends(require_key)])
def credentials() -> dict[str, Any]:
    values = parse_env(); items = [credential_meta(key, values) for key in CREDENTIALS]
    return {"total": len(items), "items": items}

@app.post("/api/v1/credentials/{key}/reveal", dependencies=[Depends(require_key)])
def reveal_credential(key: str) -> dict[str, Any]:
    spec = CREDENTIALS.get(key)
    if not spec: raise HTTPException(status_code=404, detail="Credenziale non gestita")
    if not spec["revealable"]: raise HTTPException(status_code=403, detail="Questa chiave interna non è rivelabile dal pannello")
    values = parse_env(); value = values.get(key, "")
    if not is_configured(value): raise HTTPException(status_code=404, detail="Credenziale non configurata")
    return {"key": key, "value": value}

@app.put("/api/v1/credentials/{key}", dependencies=[Depends(require_key)])
def update_credential(key: str, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    spec = CREDENTIALS.get(key)
    if not spec: raise HTTPException(status_code=404, detail="Credenziale non gestita")
    if not spec["editable"]: raise HTTPException(status_code=403, detail="Questa chiave interna non è modificabile dal pannello")
    value = payload.get("value")
    if not isinstance(value, str) or not value: raise HTTPException(status_code=400, detail="Valore mancante")
    apply_now = payload.get("apply", True) is True
    services = list(spec["services"])
    backup = atomic_update_env(key, value)
    if apply_now:
        try:
            result = recreate_services(services)
        except Exception:
            rollback_ok = rollback_env(backup, services)
            raise HTTPException(
                status_code=500,
                detail="Aggiornamento non applicato; configurazione precedente ripristinata" if rollback_ok else "Aggiornamento non applicato e rollback automatico non completato",
            )
    else:
        result = {"applied": False, "services": {}}
    values = parse_env()
    return {"credential": credential_meta(key, values), "saved": True, "applied": result.get("applied"), "services": result.get("services"), "rollback_file": backup.name}
