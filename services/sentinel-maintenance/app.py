import hashlib
import os
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query

API_KEY = os.getenv("SENTINEL_MAINTENANCE_API_KEY", "").strip()
BACKUP_ROOT = Path(
    os.getenv("SENTINEL_BACKUP_ROOT", "/share/Container/network-sentinel-backups")
)
BACKUP_SCRIPT = Path(
    os.getenv(
        "SENTINEL_BACKUP_SCRIPT",
        "/opt/network-sentinel/sentinel-backup.sh",
    )
)
MAX_LIST_ITEMS = 100

app = FastAPI(
    title="Network Sentinel Maintenance",
    version="1.0.0",
    description="Servizio interno per creazione e consultazione backup",
)

_state_lock = threading.Lock()
_state: dict[str, Any] = {
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "exit_code": None,
    "message": "Nessuna operazione in corso",
    "latest_backup": None,
}


def require_key(x_maintenance_key: str | None = Header(default=None)) -> None:
    if not API_KEY:
        raise HTTPException(
            status_code=503,
            detail="SENTINEL_MAINTENANCE_API_KEY non configurata",
        )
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
    stat = path.stat()
    checksum_path = Path(f"{path}.sha256")
    stored_checksum = None
    checksum_valid = None

    if checksum_path.is_file():
        first_line = checksum_path.read_text(
            encoding="utf-8", errors="replace"
        ).strip().splitlines()
        if first_line:
            stored_checksum = first_line[0].split()[0]

    if verify_checksum and stored_checksum:
        checksum_valid = sha256_file(path) == stored_checksum

    return {
        "id": path.name.removesuffix(".tar.gz"),
        "filename": path.name,
        "created_at": iso_utc(stat.st_mtime),
        "size_bytes": stat.st_size,
        "checksum_file_present": checksum_path.is_file(),
        "sha256": stored_checksum,
        "checksum_valid": checksum_valid,
    }


def list_backups(limit: int, verify_checksum: bool = False) -> list[dict[str, Any]]:
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True)
    paths = sorted(
        BACKUP_ROOT.glob("network-sentinel-*.tar.gz"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )
    return [backup_info(path, verify_checksum) for path in paths[:limit]]


def set_state(**values: Any) -> None:
    with _state_lock:
        _state.update(values)


def get_state() -> dict[str, Any]:
    with _state_lock:
        return dict(_state)


def run_backup() -> None:
    started = datetime.now(timezone.utc).isoformat()
    set_state(
        status="running",
        started_at=started,
        finished_at=None,
        exit_code=None,
        message="Backup in corso",
        latest_backup=None,
    )

    before = {path.name for path in BACKUP_ROOT.glob("network-sentinel-*.tar.gz")}
    try:
        completed = subprocess.run(
            [str(BACKUP_SCRIPT), "--execute"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=1800,
            check=False,
            env={
                **os.environ,
                "CONFIG_ROOT": "/share/Container/network-sentinel-config",
                "BACKUP_ROOT": str(BACKUP_ROOT),
            },
        )
        output = completed.stdout.strip()
        after_paths = sorted(
            (
                path
                for path in BACKUP_ROOT.glob("network-sentinel-*.tar.gz")
                if path.name not in before
            ),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        latest = backup_info(after_paths[0], verify_checksum=True) if after_paths else None

        if completed.returncode == 0 and latest is not None:
            set_state(
                status="completed",
                finished_at=datetime.now(timezone.utc).isoformat(),
                exit_code=0,
                message="Backup completato",
                latest_backup=latest,
                log_tail=output.splitlines()[-30:],
            )
        else:
            set_state(
                status="failed",
                finished_at=datetime.now(timezone.utc).isoformat(),
                exit_code=completed.returncode,
                message="Backup non completato",
                latest_backup=latest,
                log_tail=output.splitlines()[-30:],
            )
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        set_state(
            status="failed",
            finished_at=datetime.now(timezone.utc).isoformat(),
            exit_code=124,
            message="Timeout del backup",
            log_tail=output.splitlines()[-30:],
        )
    except Exception as exc:  # noqa: BLE001
        set_state(
            status="failed",
            finished_at=datetime.now(timezone.utc).isoformat(),
            exit_code=1,
            message=f"Errore interno: {exc}",
            log_tail=[],
        )


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "sentinel-maintenance",
        "version": "1.0.0",
        "backup_root": str(BACKUP_ROOT),
        "backup_script_present": BACKUP_SCRIPT.is_file(),
        "docker_socket_present": Path("/var/run/docker.sock").exists(),
    }


@app.get("/api/v1/backups", dependencies=[Depends(require_key)])
def backups(
    limit: int = Query(default=20, ge=1, le=MAX_LIST_ITEMS),
) -> dict[str, Any]:
    items = list_backups(limit=limit, verify_checksum=False)
    return {"total": len(items), "items": items}


@app.get("/api/v1/backups/status", dependencies=[Depends(require_key)])
def backup_status() -> dict[str, Any]:
    return get_state()


@app.post("/api/v1/backups", dependencies=[Depends(require_key)], status_code=202)
def create_backup() -> dict[str, Any]:
    with _state_lock:
        if _state["status"] == "running":
            raise HTTPException(status_code=409, detail="Backup già in corso")
        _state.update(
            {
                "status": "starting",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
                "exit_code": None,
                "message": "Avvio backup",
                "latest_backup": None,
                "log_tail": [],
            }
        )

    thread = threading.Thread(target=run_backup, daemon=True)
    thread.start()
    return get_state()


@app.get(
    "/api/v1/backups/{backup_id}",
    dependencies=[Depends(require_key)],
)
def backup_detail(backup_id: str) -> dict[str, Any]:
    if not backup_id.startswith("network-sentinel-"):
        raise HTTPException(status_code=400, detail="ID backup non valido")
    path = BACKUP_ROOT / f"{backup_id}.tar.gz"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Backup non trovato")
    return backup_info(path, verify_checksum=True)
