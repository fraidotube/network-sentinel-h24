from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import struct
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pathlib import Path
from threading import Lock
from typing import Any

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import FastAPI, Form, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

SERVICE_NAME = "sentinel-web-panel"
VERSION = "0.23.0-alpha9"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("WEB_DATA_DIR", "/data")).resolve()
DB_PATH = DATA_DIR / "web_panel.db"
STATIC_DIR = BASE_DIR / "static"
FRY_DIR = STATIC_DIR / "fraido"

SENTINEL_API_URL = os.getenv("SENTINEL_API_URL", "http://sentinel-api:8088").rstrip("/")
SENTINEL_API_KEY = os.getenv("SENTINEL_API_KEY", "").strip()
ADMIN_USERNAME = os.getenv("WEB_ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD_HASH = os.getenv("WEB_ADMIN_PASSWORD_HASH", "").strip()
ADMIN_TOTP_SECRET = os.getenv("WEB_ADMIN_TOTP_SECRET", "").replace(" ", "").strip().upper()
REQUIRE_TOTP = os.getenv("WEB_REQUIRE_TOTP", "true").strip().lower() in {"1", "true", "yes", "on"}
SESSION_TTL_SECONDS = int(os.getenv("WEB_SESSION_TTL_SECONDS", "28800"))
COOKIE_SECURE = os.getenv("WEB_COOKIE_SECURE", "false").strip().lower() in {"1", "true", "yes", "on"}
API_TIMEOUT_SECONDS = float(os.getenv("WEB_API_TIMEOUT_SECONDS", "5"))
ADMIN_API_KEY = os.getenv("SENTINEL_ADMIN_API_KEY", "").strip()
REQUIRE_HTTPS_FOR_SECRETS = os.getenv("WEB_REQUIRE_HTTPS_FOR_SECRETS", "true").strip().lower() in {"1", "true", "yes", "on"}
SESSION_COOKIE_NAME = "sentinel_admin_session"
MAX_LOGIN_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300
LOGIN_LOCK_SECONDS = 600

ph = PasswordHasher()
login_guard_lock = Lock()
login_failures: dict[str, list[float]] = {}
login_locked_until: dict[str, float] = {}

templates = Environment(
    loader=FileSystemLoader(str(BASE_DIR / "templates")),
    autoescape=select_autoescape(["html", "xml"]),
)
app = FastAPI(title="Network Sentinel H24 Web Panel", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/credentials"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


@contextmanager
def db_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()




def local_timezone() -> ZoneInfo:
    name = os.getenv("TZ", "Europe/Rome").strip() or "Europe/Rome"
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("Europe/Rome")


LOCAL_TZ = local_timezone()


def format_datetime(value: Any, fallback: str = "—") -> str:
    """Formatta timestamp API/audit senza modificare il dato sorgente."""
    if value is None or value == "":
        return fallback
    try:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            number = float(value)
            if abs(number) > 10_000_000_000:
                number /= 1000.0
            dt = datetime.fromtimestamp(number, tz=timezone.utc)
        else:
            raw = str(value).strip()
            if not raw:
                return fallback
            normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
            dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=LOCAL_TZ)
        else:
            dt = dt.astimezone(LOCAL_TZ)
        return dt.strftime("%d/%m/%Y %H:%M:%S")
    except (ValueError, TypeError, OverflowError, OSError):
        return fallback


def utc_now_ts() -> int:
    return int(time.time())


def utc_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with db_connection() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY, username TEXT NOT NULL, csrf_token TEXT NOT NULL,
            created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, remote_addr TEXT, user_agent TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, username TEXT,
            action TEXT NOT NULL, outcome TEXT NOT NULL, remote_addr TEXT, details TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at)")
        db.execute("DELETE FROM sessions WHERE expires_at <= ?", (utc_now_ts(),))


def validate_configuration() -> None:
    problems = []
    if not SENTINEL_API_KEY:
        problems.append("SENTINEL_API_KEY mancante")
    if not ADMIN_USERNAME:
        problems.append("WEB_ADMIN_USERNAME mancante")
    if not ADMIN_PASSWORD_HASH:
        problems.append("WEB_ADMIN_PASSWORD_HASH mancante")
    else:
        try:
            ph.check_needs_rehash(ADMIN_PASSWORD_HASH)
        except InvalidHashError:
            problems.append("WEB_ADMIN_PASSWORD_HASH non e' un hash Argon2 valido")
    if REQUIRE_TOTP and not ADMIN_TOTP_SECRET:
        problems.append("WEB_ADMIN_TOTP_SECRET mancante mentre WEB_REQUIRE_TOTP=true")
    if not ADMIN_API_KEY:
        problems.append("SENTINEL_ADMIN_API_KEY mancante")
    if REQUIRE_HTTPS_FOR_SECRETS and not COOKIE_SECURE:
        problems.append("WEB_COOKIE_SECURE deve essere true quando la gestione credenziali richiede HTTPS")
    if SESSION_TTL_SECONDS < 300 or SESSION_TTL_SECONDS > 86400:
        problems.append("WEB_SESSION_TTL_SECONDS deve essere tra 300 e 86400")
    if problems:
        raise RuntimeError("Configurazione Web Panel non valida: " + "; ".join(problems))


@app.on_event("startup")
def startup() -> None:
    validate_configuration()
    init_db()


def remote_addr(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",", 1)[0].strip()
    return (forwarded or (request.client.host if request.client else "unknown"))[:128]


def audit(request: Request, action: str, outcome: str, username: str | None = None, details: str | None = None) -> None:
    with db_connection() as db:
        db.execute(
            "INSERT INTO admin_audit(created_at, username, action, outcome, remote_addr, details) VALUES (?, ?, ?, ?, ?, ?)",
            (utc_iso(), username, action, outcome, remote_addr(request), details),
        )


def login_allowed(ip: str) -> tuple[bool, int]:
    now = time.time()
    with login_guard_lock:
        locked = login_locked_until.get(ip, 0)
        if locked > now:
            return False, max(1, int(locked - now))
        login_failures[ip] = [t for t in login_failures.get(ip, []) if now - t <= LOGIN_WINDOW_SECONDS]
        return True, 0


def record_login_failure(ip: str) -> None:
    now = time.time()
    with login_guard_lock:
        recent = [t for t in login_failures.get(ip, []) if now - t <= LOGIN_WINDOW_SECONDS]
        recent.append(now)
        login_failures[ip] = recent
        if len(recent) >= MAX_LOGIN_FAILURES:
            login_locked_until[ip] = now + LOGIN_LOCK_SECONDS
            login_failures[ip] = []


def clear_login_failures(ip: str) -> None:
    with login_guard_lock:
        login_failures.pop(ip, None)
        login_locked_until.pop(ip, None)


def verify_password(password: str) -> bool:
    try:
        return ph.verify(ADMIN_PASSWORD_HASH, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def totp_code(secret: str, counter: int, digits: int = 6) -> str:
    try:
        key = base64.b32decode(secret, casefold=True)
    except Exception:
        return ""
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** digits)).zfill(digits)


def verify_totp(secret: str, supplied: str, window: int = 1) -> bool:
    value = "".join(ch for ch in supplied if ch.isdigit())
    if len(value) != 6:
        return False
    counter = int(time.time() // 30)
    return any((expected := totp_code(secret, counter + drift)) and hmac.compare_digest(expected, value) for drift in range(-window, window + 1))


def create_session(request: Request, username: str) -> str:
    session_id = secrets.token_urlsafe(48)
    csrf_token = secrets.token_urlsafe(32)
    now = utc_now_ts()
    with db_connection() as db:
        db.execute(
            "INSERT INTO sessions(session_id, username, csrf_token, created_at, expires_at, remote_addr, user_agent) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, username, csrf_token, now, now + SESSION_TTL_SECONDS, remote_addr(request), request.headers.get("user-agent", "")[:512]),
        )
    return session_id


def get_session(request: Request) -> dict[str, Any] | None:
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        return None
    now = utc_now_ts()
    with db_connection() as db:
        row = db.execute("SELECT session_id, username, csrf_token, created_at, expires_at FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        if row is None:
            return None
        if int(row["expires_at"]) <= now:
            db.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
            return None
        return dict(row)


def delete_session(session_id: str | None) -> None:
    if session_id:
        with db_connection() as db:
            db.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))


def valid_csrf(session: dict[str, Any], supplied: str) -> bool:
    expected = str(session.get("csrf_token") or "")
    return bool(expected and supplied and hmac.compare_digest(expected, supplied))


def render(template_name: str, **context: Any) -> HTMLResponse:
    return HTMLResponse(templates.get_template(template_name).render(**context))


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    response.headers["Cache-Control"] = "no-store"
    if COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": SERVICE_NAME, "version": VERSION, "mode": "management-controlled-write"}


@app.get("/favicon.ico")
def favicon():
    return HTMLResponse("", status_code=204)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_session(request):
        return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    return render("login.html", title="Accesso amministrativo", require_totp=REQUIRE_TOTP, error=None, locked_seconds=0)


@app.post("/login", response_class=HTMLResponse)
def login(request: Request, username: str = Form(...), password: str = Form(...), totp: str = Form(default="")):
    ip = remote_addr(request)
    allowed, remaining = login_allowed(ip)
    if not allowed:
        audit(request, "login", "blocked", username=username[:64], details="rate_limit")
        return render("login.html", title="Accesso amministrativo", require_totp=REQUIRE_TOTP, error="Troppi tentativi. Accesso temporaneamente bloccato.", locked_seconds=remaining)
    ok = hmac.compare_digest(username, ADMIN_USERNAME) and verify_password(password) and ((not REQUIRE_TOTP) or verify_totp(ADMIN_TOTP_SECRET, totp))
    if not ok:
        record_login_failure(ip)
        audit(request, "login", "failed", username=username[:64], details="invalid_credentials")
        return render("login.html", title="Accesso amministrativo", require_totp=REQUIRE_TOTP, error="Credenziali non valide.", locked_seconds=0)
    clear_login_failures(ip)
    session_id = create_session(request, ADMIN_USERNAME)
    audit(request, "login", "success", username=ADMIN_USERNAME)
    response = RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(SESSION_COOKIE_NAME, session_id, max_age=SESSION_TTL_SECONDS, httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/")
    return response


@app.post("/logout")
def logout(request: Request, csrf_token: str = Form(...)):
    session = get_session(request)
    if not session:
        return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    if not valid_csrf(session, csrf_token):
        audit(request, "logout", "rejected", username=session.get("username"), details="invalid_csrf")
        return HTMLResponse("Richiesta non valida.", status_code=403)
    audit(request, "logout", "success", username=session.get("username"))
    delete_session(request.cookies.get(SESSION_COOKIE_NAME))
    response = RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return response


async def sentinel_get(path: str, *, authenticated: bool = True) -> dict[str, Any]:
    headers = {"X-API-Key": SENTINEL_API_KEY} if authenticated else {}
    try:
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SECONDS) as client:
            response = await client.get(f"{SENTINEL_API_URL}{path}", headers=headers)
        if response.status_code != 200:
            return {"available": False, "http_status": response.status_code, "error": "upstream_http_error", "data": None}
        return {"available": True, "error": None, "data": response.json()}
    except (httpx.HTTPError, ValueError):
        return {"available": False, "error": "transport_error", "data": None}


async def sentinel_admin_get(path: str) -> dict[str, Any]:
    headers = {"X-API-Key": SENTINEL_API_KEY, "X-Admin-Key": ADMIN_API_KEY}
    try:
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SECONDS) as client:
            response = await client.get(f"{SENTINEL_API_URL}{path}", headers=headers)
        try:
            data: Any = response.json()
        except ValueError:
            data = None
        if response.status_code != 200:
            detail = data.get("detail") if isinstance(data, dict) else None
            return {"available": False, "http_status": response.status_code, "error": str(detail or "upstream_http_error"), "data": data}
        return {"available": True, "http_status": response.status_code, "error": None, "data": data}
    except httpx.HTTPError:
        return {"available": False, "http_status": None, "error": "transport_error", "data": None}


async def wait_for_admin_api(timeout_seconds: float = 45.0, interval_seconds: float = 1.0) -> bool:
    deadline = time.monotonic() + max(1.0, timeout_seconds)
    while time.monotonic() < deadline:
        result = await sentinel_admin_get("/api/v1/admin/credentials")
        if result.get("available") is True:
            return True
        await asyncio.sleep(interval_seconds)
    return False


async def verify_credential_after_apply(credential_key: str, expected_value: str, timeout_seconds: float = 45.0) -> bool:
    deadline = time.monotonic() + max(1.0, timeout_seconds)
    while time.monotonic() < deadline:
        result = await sentinel_admin_write("POST", f"/api/v1/admin/credentials/{credential_key}/reveal")
        if result.get("ok") is True and isinstance(result.get("data"), dict):
            actual = str(result["data"].get("value") or "")
            return hmac.compare_digest(actual, expected_value)
        await asyncio.sleep(1.0)
    return False


async def sentinel_admin_write(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    verb = method.strip().upper()
    if verb not in {"POST", "PUT"}:
        return {"ok": False, "http_status": None, "error": "unsupported_method", "data": None}
    headers = {"X-API-Key": SENTINEL_API_KEY, "X-Admin-Key": ADMIN_API_KEY}
    try:
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SECONDS) as client:
            response = await client.request(verb, f"{SENTINEL_API_URL}{path}", headers=headers, json=payload or {})
        try:
            data: Any = response.json()
        except ValueError:
            data = None
        if not 200 <= response.status_code < 300:
            detail = data.get("detail") if isinstance(data, dict) else None
            return {"ok": False, "http_status": response.status_code, "error": str(detail or "upstream_http_error"), "data": data}
        return {"ok": True, "http_status": response.status_code, "error": None, "data": data}
    except httpx.HTTPError:
        return {"ok": False, "http_status": None, "error": "transport_error", "data": None}


def request_is_https(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    forwarded = request.headers.get("x-forwarded-proto", "").split(",", 1)[0].strip().lower()
    return forwarded == "https"


def verify_step_up(password: str, totp: str) -> bool:
    return verify_password(password) and ((not REQUIRE_TOTP) or verify_totp(ADMIN_TOTP_SECRET, totp))


async def sentinel_write(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Server-side only; whitelist is enforced by explicit Web Panel routes."""
    verb = method.strip().upper()
    if verb not in {"POST", "PUT", "PATCH", "DELETE"}:
        return {"ok": False, "http_status": None, "error": "unsupported_method", "data": None}
    headers = {"X-API-Key": SENTINEL_API_KEY}
    try:
        async with httpx.AsyncClient(timeout=API_TIMEOUT_SECONDS) as client:
            response = await client.request(verb, f"{SENTINEL_API_URL}{path}", headers=headers, json=payload or {})
        try:
            data: Any = response.json()
        except ValueError:
            data = None
        if not 200 <= response.status_code < 300:
            detail = data.get("detail") if isinstance(data, dict) else None
            return {"ok": False, "http_status": response.status_code, "error": str(detail or "upstream_http_error"), "data": data}
        return {"ok": True, "http_status": response.status_code, "error": None, "data": data}
    except httpx.HTTPError:
        return {"ok": False, "http_status": None, "error": "transport_error", "data": None}


async def sentinel_controlled_write(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return await sentinel_write("POST", path, payload)


async def sentinel_controlled_put(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return await sentinel_write("PUT", path, payload)


async def sentinel_controlled_patch(path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return await sentinel_write("PATCH", path, payload)


def require_controlled_write(request: Request, csrf_token: str) -> dict[str, Any] | HTMLResponse:
    session = get_session(request)
    if not session:
        return HTMLResponse("Sessione non valida.", status_code=401)
    if not valid_csrf(session, csrf_token):
        audit(request, "controlled_write", "rejected", username=session.get("username"), details="invalid_csrf")
        return HTMLResponse("Richiesta non valida.", status_code=403)
    return session


def recent_admin_audit(limit: int = 30) -> list[dict[str, Any]]:
    with db_connection() as db:
        rows = db.execute(
            "SELECT created_at, username, action, outcome, remote_addr, details FROM admin_audit ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()
    return [dict(row) for row in rows]


def display_state(value: Any) -> dict[str, str]:
    raw = str(value or "unknown").strip().lower()
    aliases = {"online": "up", "offline": "down", "operational": "up", "ok": "up", "critico": "critical", "attenzione": "warning"}
    raw = aliases.get(raw, raw)
    labels = {"up": "Operativo", "warning": "Attenzione", "critical": "Critico", "down": "Non disponibile", "unknown": "Non verificabile", "power_saving": "Risparmio energetico", "unreachable": "Non raggiungibile", "pending": "In verifica"}
    css = raw if raw in {"up", "warning", "critical", "down", "power_saving", "pending"} else "unknown"
    return {"raw": raw, "label": labels.get(raw, "Non verificabile"), "css": css}


def bool_label(value: Any) -> str:
    if value is True:
        return "Sì"
    if value is False:
        return "No"
    return "Non verificabile"


def attention_level(attention: Any) -> str:
    if not isinstance(attention, dict):
        return "none"
    raw = str(attention.get("attention_level") or "").strip().lower()
    if raw in {"critical", "warning"}:
        return raw
    if attention.get("has_active_critical") is True:
        return "critical"
    if attention.get("has_active_warning") is True:
        return "warning"
    return "none"


def visual_mode(summary: Any, attention: Any) -> str:
    # Stessa precedenza Alpha90: emergency > critical > warning > quiet/night > normal.
    if isinstance(summary, dict) and str(summary.get("system_mode") or "").lower() == "emergency":
        return "emergency"
    level = attention_level(attention)
    if level == "critical":
        return "critical"
    if level == "warning":
        return "warning"
    quiet = summary.get("quiet_mode") if isinstance(summary, dict) else None
    if isinstance(quiet, dict) and quiet.get("enabled") is True:
        return "night"
    return "normal"


def mascot_asset(mode: str) -> str | None:
    name = {
        "normal": "fry_normal.png",
        "night": "fry_night.png",
        "warning": "fry_warning.png",
        "critical": "fry_critical.png",
        "emergency": "fry_emergency.png",
    }.get(mode, "fry_normal.png")
    return f"/static/fraido/{name}" if (FRY_DIR / name).is_file() else None


def base_context(session: dict[str, Any], active: str, mode: str = "normal", unread_count: int | None = None) -> dict[str, Any]:
    return {
        "title": "Network Sentinel H24",
        "username": session.get("username"),
        "csrf_token": session.get("csrf_token"),
        "panel_version": VERSION,
        "active": active,
        "visual_mode": mode,
        "mascot_asset": mascot_asset(mode),
        "unread_count": unread_count,
        "bool_label": bool_label,
        "display_state": display_state,
        "format_datetime": format_datetime,
        "format_bytes": format_bytes,
    }


def unread_total(attention: Any) -> int | None:
    if not isinstance(attention, dict):
        return None
    value = attention.get("total")
    return int(value) if isinstance(value, (int, float)) else 0


def require_page_session(request: Request) -> dict[str, Any] | RedirectResponse:
    session = get_session(request)
    return session if session else RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/", response_class=HTMLResponse)
async def admin_status(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    health_r, readiness_r, system_r, host_r, summary_r, attention_r = await _gather(
        ("/health", False), ("/api/v1/core-readiness", True), ("/api/v1/system-status", True),
        ("/api/v1/sentinel-host-status", True), ("/api/v1/summary", True), ("/api/v1/event-log/attention-summary", True),
    )
    health = health_r.get("data") if health_r.get("available") else None
    readiness = readiness_r.get("data") if readiness_r.get("available") else None
    system = system_r.get("data") if system_r.get("available") else None
    host = host_r.get("data") if host_r.get("available") else None
    summary = summary_r.get("data") if summary_r.get("available") else None
    attention = attention_r.get("data") if attention_r.get("available") else None
    mode = visual_mode(summary, attention)
    components = []
    if isinstance(system, dict):
        for key in ("internet", "dns", "monitoring", "services"):
            item = system.get(key)
            if isinstance(item, dict):
                components.append({"title": item.get("title") or key, "summary": item.get("summary") or "Dato non disponibile", "state": display_state(item.get("state"))})
    if not components:
        components = [{"title": t, "summary": "Dato non disponibile", "state": display_state("unknown")} for t in ("Internet", "DNS", "Monitoraggio", "Servizi")]
    versions = readiness.get("versions", {}) if isinstance(readiness, dict) else {}
    host_runtime = host.get("runtime", {}) if isinstance(host, dict) else {}
    watchdog = host.get("external_watchdog", {}) if isinstance(host, dict) else {}
    ctx = base_context(session, "admin", mode, unread_total(attention))
    ctx.update(health=health, readiness=readiness, readiness_available=readiness_r.get("available", False), readiness_state=display_state(readiness.get("operational_state") if isinstance(readiness, dict) else None), system_available=system_r.get("available", False), components=components, host=host, host_runtime_state=display_state(host_runtime.get("state") if isinstance(host_runtime, dict) else None), watchdog_state=display_state(watchdog.get("state") if isinstance(watchdog, dict) else None), versions=versions if isinstance(versions, dict) else {})
    return render("dashboard.html", **ctx)


@app.get("/overview", response_class=HTMLResponse)
async def overview(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    summary_r, attention_r, system_r = await _gather(("/api/v1/summary", True), ("/api/v1/event-log/attention-summary", True), ("/api/v1/system-status", True))
    summary = summary_r.get("data") if summary_r.get("available") and isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if attention_r.get("available") and isinstance(attention_r.get("data"), dict) else None
    system = system_r.get("data") if system_r.get("available") and isinstance(system_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    primary = None
    if isinstance(attention, dict):
        primary = attention.get("primary_active_critical") or attention.get("primary_active_warning")
    ctx = base_context(session, "overview", mode, unread_total(attention))
    ctx.update(summary=summary, summary_available=summary_r.get("available", False), attention=attention, attention_available=attention_r.get("available", False), primary_attention=primary if isinstance(primary, dict) else None, system=system, system_available=system_r.get("available", False), attention_level=attention_level(attention))
    return render("overview.html", **ctx)


@app.get("/devices", response_class=HTMLResponse)
async def devices_page(request: Request, onboarding: str = "all"):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    devices_r, summary_r, attention_r = await _gather(("/api/v1/devices", True), ("/api/v1/summary", True), ("/api/v1/event-log/attention-summary", True))
    rows = devices_r.get("data") if devices_r.get("available") and isinstance(devices_r.get("data"), list) else []
    rows = [d for d in rows if isinstance(d, dict) and d.get("is_sentinel_host") is not True]
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    allowed_onboarding = {"all", "pending", "registered", "ignored", "online", "offline"}
    selected_onboarding = onboarding if onboarding in allowed_onboarding else "all"
    normalized = []
    for d in rows:
        discovery_status = str(d.get("discovery_status") or ("registered" if d.get("registered") else "pending")).strip().lower()
        online = d.get("online") is True
        if selected_onboarding == "pending" and discovery_status != "pending":
            continue
        if selected_onboarding == "registered" and discovery_status != "registered":
            continue
        if selected_onboarding == "ignored" and discovery_status != "ignored":
            continue
        if selected_onboarding == "online" and not online:
            continue
        if selected_onboarding == "offline" and online:
            continue
        status_raw = str(d.get("final_status") or "PENDING").strip().lower()
        state = {"online": "up", "offline": "down", "unreachable": "down", "power_saving": "power_saving", "pending": "pending"}.get(status_raw, "unknown")
        normalized.append({**d, "web_state": display_state(state), "discovery_status": discovery_status})
    ctx = base_context(session, "devices", mode, unread_total(attention))
    ctx.update(devices=normalized, devices_available=devices_r.get("available", False), summary=summary, onboarding_filter=selected_onboarding)
    return render("devices.html", **ctx)


@app.get("/events", response_class=HTMLResponse)
async def events_page(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    events_r, summary_r, attention_r, event_summary_r = await _gather(("/api/v1/event-log?limit=100&reader_id=owner", True), ("/api/v1/summary", True), ("/api/v1/event-log/attention-summary", True), ("/api/v1/event-log/summary?hours=24", True))
    raw_events = events_r.get("data") if events_r.get("available") and isinstance(events_r.get("data"), list) else []
    visible = []
    for event in raw_events:
        if not isinstance(event, dict):
            continue
        ui = event.get("ui")
        if isinstance(ui, dict) and ui.get("visible") is False:
            continue
        severity = str(event.get("severity") or "").upper()
        css = "critical" if severity == "CRITICO" else "warning" if severity == "ATTENZIONE" else "up" if severity == "INFO" else "unknown"
        visible.append({**event, "web_state": {"css": css, "label": severity.title() if severity else "Non verificabile"}})
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    ctx = base_context(session, "events", mode, unread_total(attention))
    ctx.update(events=visible, events_available=events_r.get("available", False), attention=attention, event_summary=event_summary_r.get("data") if isinstance(event_summary_r.get("data"), dict) else None)
    return render("events.html", **ctx)


@app.get("/security", response_class=HTMLResponse)
async def security_page(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    security_r, summary_r, attention_r = await _gather(
        ("/api/v1/security/summary", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    security = security_r.get("data") if security_r.get("available") and isinstance(security_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    ctx = base_context(session, "security", mode, unread_total(attention))
    ctx.update(security=security, security_available=security_r.get("available", False) and isinstance(security, dict) and security.get("available") is not False)
    return render("security.html", **ctx)


@app.get("/monitoring", response_class=HTMLResponse)
async def monitoring_page(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    network_r, kuma_devices_r, kuma_general_r, summary_r, attention_r = await _gather(
        ("/api/v1/metrics/network?range=6h", True),
        ("/api/v1/kuma/status", True),
        ("/api/v1/kuma/general-services", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    network = network_r.get("data") if network_r.get("available") and isinstance(network_r.get("data"), dict) else None
    kuma_devices = kuma_devices_r.get("data") if kuma_devices_r.get("available") and isinstance(kuma_devices_r.get("data"), dict) else None
    kuma_general = kuma_general_r.get("data") if kuma_general_r.get("available") and isinstance(kuma_general_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    ctx = base_context(session, "monitoring", mode, unread_total(attention))
    ctx.update(
        network=network, network_available=network_r.get("available", False),
        kuma_devices=kuma_devices, kuma_devices_available=kuma_devices_r.get("available", False),
        kuma_general=kuma_general, kuma_general_available=kuma_general_r.get("available", False),
    )
    return render("monitoring.html", **ctx)


@app.get("/network", response_class=HTMLResponse)
async def network_page(request: Request, rollback: str = "", assignment: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    topology_r, metrics_r, summary_r, attention_r, readiness_r, history_r, devices_r, host_r, security_r = await _gather(
        ("/api/v1/network-topology", True),
        ("/api/v1/metrics/network?range=6h", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
        ("/api/v1/core-readiness", True),
        ("/api/v1/network-topology/history", True),
        ("/api/v1/devices", True),
        ("/api/v1/sentinel-host-status", True),
        ("/api/v1/security/summary", True),
    )
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else None
    metrics = metrics_r.get("data") if metrics_r.get("available") and isinstance(metrics_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    readiness = readiness_r.get("data") if isinstance(readiness_r.get("data"), dict) else None
    history = history_r.get("data") if history_r.get("available") and isinstance(history_r.get("data"), list) else []
    devices_raw = devices_r.get("data") if devices_r.get("available") and isinstance(devices_r.get("data"), list) else []
    host_status = host_r.get("data") if host_r.get("available") and isinstance(host_r.get("data"), dict) else None
    security_status = security_r.get("data") if security_r.get("available") and isinstance(security_r.get("data"), dict) else None
    devices = topology_device_views(devices_raw)
    unassigned_devices = [item for item in devices if item["attachment_type"] == "none" and not item.get("is_security_sensor_endpoint")]
    mode = visual_mode(summary, attention)
    nodes = topology.get("nodes", []) if isinstance(topology, dict) and isinstance(topology.get("nodes"), list) else []
    links = topology.get("links", []) if isinstance(topology, dict) and isinstance(topology.get("links"), list) else []
    port_assignments = topology.get("port_assignments", []) if isinstance(topology, dict) and isinstance(topology.get("port_assignments"), list) else []
    wireless = topology.get("wireless_assignments", []) if isinstance(topology, dict) and isinstance(topology.get("wireless_assignments"), list) else []
    passive = topology.get("passive_assignments", []) if isinstance(topology, dict) and isinstance(topology.get("passive_assignments"), list) else []
    ctx = base_context(session, "network", mode, unread_total(attention))
    ctx.update(
        topology=topology, topology_available=topology_r.get("available", False),
        nodes=nodes, links=links, port_assignments=port_assignments, wireless_assignments=wireless, passive_assignments=passive,
        metrics=metrics, metrics_available=metrics_r.get("available", False),
        readiness=readiness, history=history, history_available=history_r.get("available", False),
        devices=devices, devices_available=devices_r.get("available", False),
        unassigned_devices=unassigned_devices,
        topology_counts={
            "infrastructure": len(nodes),
            "clients": sum(1 for item in devices if not item.get("is_security_sensor_endpoint")),
            "links": len(links) + len(port_assignments) + len(wireless) + len(passive),
            "unassigned": len(unassigned_devices),
            "sensors": sum(1 for item in devices if item.get("is_security_sensor_endpoint")),
        },
        canvas_data=topology_canvas_payload(topology, devices, metrics, host_status, security_status),
        assignment_message={"saved": "Associazione manuale salvata.", "already_assigned": "Il dispositivo risulta già associato; nessun collegamento è stato sovrascritto.", "invalid": "Associazione non valida: controlla apparato e porta.", "failed": "L’API non ha confermato il salvataggio."}.get(assignment),
        assignment_ok=assignment == "saved",
        rollback_message={"success": "Versione topologia ripristinata.", "failed": "Ripristino non completato.", "confirmation_required": "Conferma di ripristino non valida."}.get(rollback),
        rollback_ok=rollback == "success",
    )
    return render("network.html", **ctx)


@app.post("/network/topology/assign")
async def network_topology_assign(
    request: Request,
    csrf_token: str = Form(...),
    device_mac: str = Form(...),
    attachment_type: str = Form(...),
    parent_node_id: str = Form(...),
    parent_port: str = Form(default=""),
    confirm_assignment: str = Form(default=""),
):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_assignment != "on":
        return RedirectResponse("/network?assignment=invalid", status_code=status.HTTP_303_SEE_OTHER)
    kind = attachment_type.strip().lower()
    node_id = parent_node_id.strip()
    if kind not in {"wired", "wifi", "passive", "infrastructure"}:
        return RedirectResponse("/network?assignment=invalid", status_code=status.HTTP_303_SEE_OTHER)

    device_r = await sentinel_get(f"/api/v1/devices/{device_mac}", authenticated=True)
    device = device_r.get("data") if device_r.get("available") and isinstance(device_r.get("data"), dict) else None
    if not isinstance(device, dict) or device.get("registered") is not True or device.get("is_sentinel_host") is True:
        return RedirectResponse("/network?assignment=invalid", status_code=status.HTTP_303_SEE_OTHER)
    if str(device.get("attachment_type") or "none") != "none":
        audit(request, "network_topology_assign", "rejected", username=session.get("username"), details="device_already_assigned")
        return RedirectResponse("/network?assignment=already_assigned", status_code=status.HTTP_303_SEE_OTHER)

    topology_r = await sentinel_get("/api/v1/network-topology", authenticated=True)
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else None
    nodes = topology.get("nodes", []) if isinstance(topology, dict) else []
    node = next((item for item in nodes if isinstance(item, dict) and str(item.get("id")) == node_id), None)
    allowed_types = {"wifi": {"router", "access_point"}, "passive": {"unmanaged_switch"}, "wired": {"router", "switch", "access_point"}, "infrastructure": {"router", "switch", "access_point"}}
    valid = node is not None and str(node.get("type") or "") in allowed_types[kind]
    port: int | None = None
    if kind == "wired":
        try:
            port = int(parent_port)
        except (TypeError, ValueError):
            valid = False
        if port is None or node is None or port < 1 or port > int(node.get("ports", 0) or 0):
            valid = False
        if valid and isinstance(topology, dict):
            assignment = next((item for item in topology.get("port_assignments", []) if str(item.get("node_id")) == node_id and int(item.get("port", 0) or 0) == port), {})
            occupied = bool(assignment.get("device_id") or assignment.get("downstream_node_id") or assignment.get("upstream_node_id"))
            if occupied or str(assignment.get("role") or "access") != "access":
                valid = False
    elif kind == "passive" and parent_port.strip():
        try:
            port = int(parent_port)
        except (TypeError, ValueError):
            valid = False
        if port is None or node is None or port < 1 or port > int(node.get("physical_ports", 0) or 0):
            valid = False
        if valid:
            conflict = next((item for item in topology.get("passive_assignments", []) if str(item.get("parent_node_id") or "") == node_id and int(item.get("parent_port", 0) or 0) == port and str(item.get("device_id") or "").upper() != device_mac.upper()), None)
            if conflict:
                valid = False
    if not valid:
        audit(request, "network_topology_assign", "rejected", username=session.get("username"), details="target_not_valid_or_available")
        return RedirectResponse("/network?assignment=invalid", status_code=status.HTTP_303_SEE_OTHER)

    payload = {
        "attachment_type": kind,
        "parent_node_id": node_id,
        "parent_port": port,
        "assignment_source": "manual",
    }
    result = await sentinel_controlled_put(f"/api/v1/devices/{device_mac}/topology-attachment", payload)
    verified = result.get("ok") is True and isinstance(result.get("data"), dict) and result["data"].get("status") == "updated"
    readback = await sentinel_get(f"/api/v1/devices/{device_mac}", authenticated=True) if verified else {"available": False}
    observed = readback.get("data") if readback.get("available") and isinstance(readback.get("data"), dict) else None
    verified = bool(verified and observed and observed.get("attachment_type") == kind and str(observed.get("parent_node_id") or "") == node_id and observed.get("parent_port") == port)
    audit(request, "network_topology_assign", "success" if verified else "failed", username=session.get("username"), details=f"attachment={kind};verified={verified}")
    return RedirectResponse("/network?assignment=" + ("saved" if verified else "failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.get("/network/nodes/{node_id}/configure", response_class=HTMLResponse)
async def network_node_config_page(request: Request, node_id: str, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    topology_r, summary_r, attention_r = await _gather(
        ("/api/v1/network-topology", True), ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else {}
    node = next((item for item in topology.get("nodes", []) if str(item.get("id")) == node_id), None)
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    messages = {"saved": "Configurazione apparato salvata e riletta dall'API.", "failed": "Modifica non confermata dall'API.", "invalid": "Configurazione non valida o incompatibile con gli attachment presenti.", "confirmation_required": "Conferma richiesta."}
    ctx = base_context(session, "network", visual_mode(summary, attention), unread_total(attention))
    ctx.update(node=node, topology_available=topology_r.get("available", False), result_message=messages.get(result), result_ok=result == "saved")
    return render("topology_node_config.html", **ctx)


@app.post("/network/nodes/{node_id}/configure")
async def network_node_config_save(
    request: Request, node_id: str, csrf_token: str = Form(...),
    confirm_change: str = Form(default=""), name: str = Form(default=""),
    model: str = Form(default=""), vendor: str = Form(default=""),
    location: str = Form(default=""), physical_ports: int = Form(default=0),
):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_change != "on":
        return RedirectResponse(f"/network/nodes/{node_id}/configure?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    topology_r = await sentinel_get("/api/v1/network-topology", authenticated=True)
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else {}
    node = next((item for item in topology.get("nodes", []) if str(item.get("id")) == node_id), None)
    if not isinstance(node, dict):
        return RedirectResponse(f"/network/nodes/{node_id}/configure?result=failed", status_code=status.HTTP_303_SEE_OTHER)
    payload: dict[str, Any] = {"name": name.strip(), "model": model.strip(), "vendor": vendor.strip(), "location": location.strip()}
    if str(node.get("type")) == "unmanaged_switch":
        form_data = await request.form()
        labels = {str(number): str(form_data.get(f"physical_port_label_{number}") or "").strip() for number in range(1, max(0, min(physical_ports, 256)) + 1)}
        payload.update({"physical_ports": physical_ports, "physical_port_labels": {key: value for key, value in labels.items() if value}})
    result = await sentinel_controlled_patch(f"/api/v1/network-topology/nodes/{node_id}", payload)
    verified = result.get("ok") is True and isinstance(result.get("data"), dict) and result["data"].get("name") == payload["name"]
    if verified:
        reread = await sentinel_get("/api/v1/network-topology", authenticated=True)
        saved = reread.get("data") if reread.get("available") and isinstance(reread.get("data"), dict) else {}
        persisted = next((item for item in saved.get("nodes", []) if str(item.get("id")) == node_id), {})
        verified = persisted.get("name") == payload["name"] and ("physical_ports" not in payload or persisted.get("physical_ports") == payload["physical_ports"])
    audit(request, "network_node_config_change", "success" if verified else "failed", username=session.get("username"), details=f"node={node_id};verified={verified}")
    return RedirectResponse(f"/network/nodes/{node_id}/configure?result={'saved' if verified else 'invalid' if result.get('http_status') == 400 else 'failed'}", status_code=status.HTTP_303_SEE_OTHER)


def topology_device_views(devices_raw: Any) -> list[dict[str, Any]]:
    if not isinstance(devices_raw, list):
        return []
    valid_attachments = {"wired", "wifi", "passive", "infrastructure", "none"}
    valid_sources = {"automatic", "manual", "suggested", "unknown"}
    views = []
    for item in devices_raw:
        if not isinstance(item, dict) or item.get("registered") is not True or item.get("is_sentinel_host") is True:
            continue
        mac = str(item.get("mac") or "").strip()
        if not mac:
            continue
        status_raw = str(item.get("final_status") or "pending").lower()
        status_value = {"online": "up", "offline": "down", "unreachable": "down", "power_saving": "power_saving", "pending": "pending"}.get(status_raw, "unknown")
        attachment = str(item.get("attachment_type") or "none").lower()
        source = str(item.get("assignment_source") or "unknown").lower()
        views.append({
            "mac": mac,
            "name": str(item.get("nickname") or item.get("name") or mac),
            "final_status": status_value,
            "attachment_type": attachment if attachment in valid_attachments else "none",
            "parent_node_id": str(item.get("parent_node_id") or ""),
            "parent_node_name": str(item.get("parent_node_name") or ""),
            "parent_port": item.get("parent_port"),
            "category": str(item.get("category") or "other"),
            "type": {"camera": "camera", "network": "device", "server": "nas", "computer": "pc", "mobile": "smartphone", "multimedia": "device", "iot": "device", "other": "device"}.get(str(item.get("category") or "other"), "device"),
            "is_security_sensor_endpoint": item.get("is_security_sensor_endpoint") is True,
            "assignment_source": source if source in valid_sources else "unknown",
        })
    return views


def topology_canvas_payload(topology: Any, devices: list[dict[str, Any]], metrics: Any, host_status: Any = None, security_status: Any = None) -> dict[str, Any]:
    raw = topology if isinstance(topology, dict) else {}
    node_fields = ("id", "name", "type", "model", "location", "enabled", "monitor", "monitoring_mode", "snmp_status", "ports", "physical_ports", "physical_port_labels", "binding_source")
    link_fields = ("id", "from_node", "from_port", "to_node", "to_port", "enabled")
    port_fields = ("node_id", "port", "label", "role", "device_id", "downstream_node_id", "upstream_node_id", "assignment_source", "sensor_target_device_id", "sensor_host_node_id")
    assignment_fields = ("device_id", "parent_node_id", "assignment_source")
    clean_nodes = []
    infrastructure_states = {
        str(item.get("parent_node_id") or ""): item.get("final_status")
        for item in devices if item.get("attachment_type") == "infrastructure"
    }
    raw_ports = metrics.get("ports", []) if isinstance(metrics, dict) else []
    host = host_status if isinstance(host_status, dict) else {}
    host_runtime = host.get("runtime") if isinstance(host.get("runtime"), dict) else {}
    watchdog = host.get("external_watchdog") if isinstance(host.get("external_watchdog"), dict) else {}
    host_local_status = str(host_runtime.get("state") or "unknown").lower()
    host_updated_at = host.get("updated_at")
    if host_local_status in {"up", "down"} and host_updated_at:
        try:
            observed = datetime.fromisoformat(str(host_updated_at))
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds() > 180:
                host_local_status = "unknown"
        except (TypeError, ValueError):
            host_local_status = "unknown"
    else:
        host_local_status = "unknown"
    security = security_status if isinstance(security_status, dict) else {}
    security_sensor = security.get("sensor") if isinstance(security.get("sensor"), dict) else {}
    for item in raw.get("nodes", []):
        if not isinstance(item, dict):
            continue
        node = {key: item.get(key) for key in node_fields if key in item}
        node["device_binding_configured"] = bool(item.get("device_id"))
        node["device_status"] = infrastructure_states.get(str(item.get("id")))
        if str(item.get("type") or "") == "sentinel_host":
            node["host_local_status"] = host_local_status
            node["host_external_status"] = str(watchdog.get("raw_status") or watchdog.get("state") or "unknown").lower()
            node["host_external_source"] = str(watchdog.get("source") or "watchdog esterno")
        recent_snmp = str(item.get("type") or "") == "switch" and any(
            isinstance(port, dict) and str(port.get("node_id")) == str(item.get("id")) and port.get("oper_status") in (1, 2)
            for port in raw_ports
        )
        node["snmp_observed"] = recent_snmp
        node["telemetry_status"] = (
            "Stato SNMP osservato negli ultimi 10 minuti" if recent_snmp
            else "Nessuno stato SNMP osservato negli ultimi 10 minuti" if str(item.get("type") or "") == "switch"
            else "Dati porte presenti" if any(isinstance(port, dict) and str(port.get("node_id")) == str(item.get("id")) for port in raw_ports)
            else "Nessun dato porte osservato"
        )
        clean_nodes.append(node)
    clean = {
        "nodes": clean_nodes,
        "links": [{key: item.get(key) for key in link_fields if key in item} for item in raw.get("links", []) if isinstance(item, dict)],
        "port_assignments": [{key: item.get(key) for key in port_fields if key in item} for item in raw.get("port_assignments", []) if isinstance(item, dict)],
        "wireless_assignments": [{key: item.get(key) for key in assignment_fields if key in item} for item in raw.get("wireless_assignments", []) if isinstance(item, dict)],
        "passive_assignments": [{key: item.get(key) for key in (*assignment_fields, "parent_port") if key in item} for item in raw.get("passive_assignments", []) if isinstance(item, dict)],
    }
    clean_ports = []
    if isinstance(raw_ports, list):
        metric_fields = ("node_id", "port_number", "name", "oper_status", "is_up")
        clean_ports = [{key: item.get(key) for key in metric_fields if key in item} for item in raw_ports if isinstance(item, dict)]
    sensor_summary = {
        "snapshot_available": security.get("available") is True,
        "generated_at": security.get("generated_at"),
        "eve_present": security_sensor.get("eve_present") is True,
        "last_stats_available": isinstance(security_sensor.get("stats"), dict) and bool(security_sensor.get("stats")),
    }
    return {"topology": clean, "devices": devices, "ports": clean_ports, "host_status_available": bool(host_status), "security_sensor": sensor_summary}


@app.get("/network/ports/{node_id}/{port_number}/configure", response_class=HTMLResponse)
async def network_port_config_page(request: Request, node_id: str, port_number: int, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    topology_r, devices_r, summary_r, attention_r = await _gather(
        ("/api/v1/network-topology", True),
        ("/api/v1/devices", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else None
    devices_raw = devices_r.get("data") if devices_r.get("available") and isinstance(devices_r.get("data"), list) else []
    devices = [
        item for item in devices_raw
        if isinstance(item, dict)
        and item.get("registered") is True
        and item.get("is_sentinel_host") is not True
    ]
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    node = None
    assignment = None
    if isinstance(topology, dict):
        node = next((n for n in topology.get("nodes", []) if isinstance(n, dict) and str(n.get("id")) == node_id), None)
        assignment = next((a for a in topology.get("port_assignments", []) if isinstance(a, dict) and str(a.get("node_id")) == node_id and int(a.get("port", 0) or 0) == port_number), None)
    messages = {
        "saved": "Configurazione porta aggiornata.",
        "failed": "Modifica non completata: la Sentinel API non ha confermato l'aggiornamento.",
        "confirmation_required": "Conferma richiesta.",
    }
    ctx = base_context(session, "network", mode, unread_total(attention))
    nodes = topology.get("nodes", []) if isinstance(topology, dict) and isinstance(topology.get("nodes"), list) else []
    sentinel_host_id = next((str(item.get("id")) for item in nodes if str(item.get("type")) == "sentinel_host"), "")
    ctx.update(node=node, node_id=node_id, assignment=assignment or {}, port_number=port_number, topology_available=topology_r.get("available", False), devices=devices, nodes=nodes, sentinel_host_id=sentinel_host_id, result_message=messages.get(result), result_ok=result == "saved")
    return render("port_config.html", **ctx)


@app.post("/network/ports/{node_id}/{port_number}/configure")
async def network_port_config_save(
    request: Request,
    node_id: str,
    port_number: int,
    csrf_token: str = Form(...),
    confirm_change: str = Form(default=""),
    label: str = Form(default=""),
    role: str = Form(default="access"),
    enabled: str = Form(default=""),
    monitor_link: str = Form(default=""),
    alert_errors: str = Form(default=""),
    alert_discards: str = Form(default=""),
    error_threshold: int = Form(default=1),
    discard_threshold: int = Form(default=1),
    expected_up: str = Form(default=""),
    relation_type: str = Form(default="preserve"),
    relation_value: str = Form(default=""),
    sensor_target_device_id: str = Form(default=""),
    sensor_host_node_id: str = Form(default=""),
    passive_device_ids: list[str] = Form(default=[]),
):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_change != "on":
        audit(request, "network_port_change", "rejected", username=session.get("username"), details=f"node={node_id};port={port_number};confirmation_missing")
        return RedirectResponse(f"/network/ports/{node_id}/{port_number}/configure?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    topology_r = await sentinel_get("/api/v1/network-topology", authenticated=True)
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else None
    if not isinstance(topology, dict):
        audit(request, "network_port_change", "failed", username=session.get("username"), details=f"node={node_id};port={port_number};topology_unavailable")
        return RedirectResponse(f"/network/ports/{node_id}/{port_number}/configure?result=failed", status_code=status.HTTP_303_SEE_OTHER)
    current = next((a for a in topology.get("port_assignments", []) if isinstance(a, dict) and str(a.get("node_id")) == node_id and int(a.get("port", 0) or 0) == port_number), {})
    payload = {
        "label": label.strip()[:120],
        "device_id": current.get("device_id"),
        "enabled": enabled == "on",
        "role": role if role in {"access", "uplink", "downlink", "free", "ignored", "sensor"} else str(current.get("role") or "access"),
        "monitor_link": monitor_link == "on",
        "alert_errors": alert_errors == "on",
        "alert_discards": alert_discards == "on",
        "error_threshold": max(1, min(int(error_threshold), 1000000)),
        "discard_threshold": max(1, min(int(discard_threshold), 1000000)),
        "expected_up": expected_up == "on",
        "downstream_node_id": current.get("downstream_node_id"),
        "upstream_node_id": current.get("upstream_node_id"),
        "sensor_target_device_id": sensor_target_device_id.strip() or None if role == "sensor" else None,
        "sensor_host_node_id": sensor_host_node_id.strip() or None if role == "sensor" and sensor_target_device_id.strip() else None,
    }
    relation_type = relation_type.strip().lower()
    relation_value = relation_value.strip()
    if payload["role"] == "sensor":
        # Destinazione SPAN/mirror: nessuna relazione device/nodo e soltanto
        # controllo del link fisico. I frame duplicati non diventano device.
        payload.update({
            "enabled": True,
            "monitor_link": True,
            "expected_up": True,
            "alert_errors": False,
            "alert_discards": False,
            "device_id": None,
            "downstream_node_id": None,
            "upstream_node_id": None,
            "passive_device_ids": [],
            "sensor_target_device_id": sensor_target_device_id.strip() or None,
            "sensor_host_node_id": sensor_host_node_id.strip() or None if sensor_target_device_id.strip() else None,
        })
        relation_type = "none"
    if relation_type == "none":
        payload["device_id"] = None
        payload["downstream_node_id"] = None
        payload["upstream_node_id"] = None
        payload["passive_device_ids"] = []
    elif relation_type == "device":
        payload["device_id"] = relation_value or None
        payload["downstream_node_id"] = None
        payload["upstream_node_id"] = None
        payload["passive_device_ids"] = []
    elif relation_type == "downstream":
        payload["device_id"] = None
        payload["downstream_node_id"] = relation_value or None
        payload["upstream_node_id"] = None
        payload["passive_device_ids"] = [item.strip() for item in passive_device_ids if item.strip()]
    elif relation_type == "upstream":
        payload["device_id"] = None
        payload["downstream_node_id"] = None
        payload["upstream_node_id"] = relation_value or None
        payload["passive_device_ids"] = []
    result = await sentinel_controlled_patch(f"/api/v1/network-topology/nodes/{node_id}/ports/{port_number}", payload)
    verified = result.get("ok") is True and isinstance(result.get("data"), dict) and result["data"].get("role") == payload["role"] and result["data"].get("sensor_target_device_id") == payload.get("sensor_target_device_id")
    if verified:
        reread = await sentinel_get("/api/v1/network-topology", authenticated=True)
        saved = reread.get("data") if reread.get("available") and isinstance(reread.get("data"), dict) else {}
        persisted = next((item for item in saved.get("port_assignments", []) if str(item.get("node_id")) == node_id and int(item.get("port", 0) or 0) == port_number), {})
        verified = persisted.get("role") == payload["role"] and persisted.get("sensor_target_device_id") == payload.get("sensor_target_device_id")
    audit(request, "network_port_change", "success" if verified else "failed", username=session.get("username"), details=f"node={node_id};port={port_number};verified={verified}")
    return RedirectResponse(f"/network/ports/{node_id}/{port_number}/configure?result={'saved' if verified else 'failed'}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/network/topology/rollback/{version}")
async def network_topology_rollback(request: Request, version: int, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    expected = f"RIPRISTINA {version}"
    if confirm_action.strip().upper() != expected:
        audit(request, "network_topology_rollback", "rejected", username=session.get("username"), details=f"version={version};confirmation_missing")
        return RedirectResponse("/network?rollback=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write(f"/api/v1/network-topology/rollback/{version}", {})
    verified = result.get("ok") is True and isinstance(result.get("data"), dict)
    audit(request, "network_topology_rollback", "success" if verified else "failed", username=session.get("username"), details=f"version={version};verified={verified}")
    return RedirectResponse("/network?rollback=" + ("success" if verified else "failed"), status_code=status.HTTP_303_SEE_OTHER)


def normalize_range(value: str) -> str:
    return value if value in {"6h", "24h", "7d"} else "6h"


def safe_number(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def traffic_chart(points: Any, width: int = 920, height: int = 260) -> dict[str, Any]:
    """Prepara solo coordinate di presentazione da punti già calcolati dalla API.

    Non effettua monitoring, aggregazione o interpretazione di stato.
    """
    rows = []
    if isinstance(points, list):
        for item in points:
            if not isinstance(item, dict):
                continue
            rx = safe_number(item.get("rx_bps"))
            tx = safe_number(item.get("tx_bps"))
            if rx is None and tx is None:
                continue
            rows.append({"time": item.get("time"), "rx": rx, "tx": tx})
    if not rows:
        return {"available": False, "rx_path": "", "tx_path": "", "max_bps": None, "points": 0}
    max_bps = max(max((r["rx"] or 0.0) for r in rows), max((r["tx"] or 0.0) for r in rows), 1.0)
    left, right, top, bottom = 54.0, 18.0, 18.0, 34.0
    plot_w, plot_h = width-left-right, height-top-bottom
    def path_for(key: str) -> str:
        parts=[]
        n=max(1, len(rows)-1)
        for i,row in enumerate(rows):
            val=row[key]
            if val is None:
                continue
            x=left+(i/n)*plot_w
            y=top+plot_h-(max(0.0,val)/max_bps)*plot_h
            parts.append(("M" if not parts else "L")+f"{x:.1f},{y:.1f}")
        return " ".join(parts)
    return {"available": True, "rx_path": path_for("rx"), "tx_path": path_for("tx"), "max_bps": max_bps, "points": len(rows), "width": width, "height": height}


def format_bps(value: Any) -> str:
    n=safe_number(value)
    if n is None:
        return "Non verificabile"
    units=((1_000_000_000,"Gbit/s"),(1_000_000,"Mbit/s"),(1_000,"kbit/s"))
    for div,label in units:
        if abs(n)>=div:
            return f"{n/div:.2f} {label}"
    return f"{n:.0f} bit/s"


@app.get("/devices/{mac}", response_class=HTMLResponse)
async def device_detail_page(request: Request, mac: str, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    device_r, reach_r, categories_r, notifications_r, topology_r, summary_r, attention_r, security_r = await _gather(
        (f"/api/v1/devices/{mac}", True),
        (f"/api/v1/devices/{mac}/reachability", True),
        ("/api/v1/device-categories", True),
        (f"/api/v1/devices/{mac}/notifications", True),
        ("/api/v1/network-topology", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
        (f"/api/v1/security/devices/{mac}", True),
    )
    device = device_r.get("data") if device_r.get("available") and isinstance(device_r.get("data"), dict) else None
    reach = reach_r.get("data") if reach_r.get("available") and isinstance(reach_r.get("data"), dict) else None
    categories = categories_r.get("data") if categories_r.get("available") and isinstance(categories_r.get("data"), dict) else {}
    notification_policy = notifications_r.get("data") if notifications_r.get("available") and isinstance(notifications_r.get("data"), dict) else None
    topology = topology_r.get("data") if topology_r.get("available") and isinstance(topology_r.get("data"), dict) else {}
    services_r = {"available": False, "data": None}
    removal_r = {"available": False, "data": None}
    if isinstance(device, dict):
        ip = str(device.get("ip") or "").strip()
        if ip:
            services_r = await sentinel_get(f"/api/v1/kuma/device-services?ip={ip}", authenticated=True)
        if device.get("registered"):
            removal_r = await sentinel_get(f"/api/v1/devices/{mac}/removal-preview", authenticated=True)
    services = services_r.get("data") if services_r.get("available") and isinstance(services_r.get("data"), dict) else None
    removal_preview = removal_r.get("data") if removal_r.get("available") and isinstance(removal_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    security_device = security_r.get("data") if security_r.get("available") and isinstance(security_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    current_controls: set[str] = set()
    if isinstance(services, dict):
        for item in services.get("services", []) if isinstance(services.get("services"), list) else []:
            if isinstance(item, dict):
                service_type = str(item.get("type") or "").strip().lower()
                if service_type in {"web", "rtsp"}:
                    current_controls.add(service_type)
    if isinstance(device, dict):
        status_raw = str(device.get("final_status") or "pending").lower()
        state = {"online":"up","offline":"down","unreachable":"down","power_saving":"power_saving","pending":"pending"}.get(status_raw,"unknown")
        device = {**device, "web_state": display_state(state)}
    messages = {
        "wake_ok": "Comando Wake-on-LAN accettato dalla Sentinel API.",
        "internet_ok": "Accesso Internet aggiornato e verificato dalla Sentinel API.",
        "policy_ok": "Policy notifiche/impatto aggiornata.",
        "category_ok": "Categoria dispositivo aggiornata.",
        "services_ok": "Controlli servizio aggiornati tramite Sentinel API/Kuma Bridge.",
        "rename_ok": "Nome dispositivo aggiornato.",
        "register_ok": "Dispositivo registrato.",
        "ignore_ok": "Dispositivo ignorato. La discovery non generera' nuovi avvisi finche' non viene ripristinato.",
        "restore_pending_ok": "Dispositivo ripristinato tra quelli da registrare.",
        "topology_ok": "Posizione topologica aggiornata.",
        "remove_ok": "Dispositivo rimosso dal registro Sentinel.",
        "write_failed": "Operazione non completata: la Sentinel API non ha confermato la modifica.",
        "confirmation_required": "Conferma richiesta per questa operazione.",
    }
    ctx = base_context(session, "devices", mode, unread_total(attention))
    ctx.update(
        device=device, device_available=device_r.get("available",False),
        reachability=reach, reachability_available=reach_r.get("available",False),
        services=services, services_available=services_r.get("available",False),
        categories=categories, categories_available=categories_r.get("available",False),
        notification_policy=notification_policy, notifications_available=notifications_r.get("available",False),
        topology=topology, topology_available=topology_r.get("available",False),
        current_controls=current_controls, removal_preview=removal_preview,
        removal_preview_available=removal_r.get("available", False),
        security_device=security_device,
        security_available=security_r.get("available", False) and isinstance(security_device, dict) and security_device.get("available") is not False,
        result_message=messages.get(result),
        result_ok=result in {"wake_ok","internet_ok","policy_ok","category_ok","services_ok","rename_ok","register_ok","ignore_ok","restore_pending_ok","topology_ok","remove_ok"},
    )
    return render("device_detail.html", **ctx)


@app.get("/events/{event_id}", response_class=HTMLResponse)
async def event_detail_page(request: Request, event_id: int):
    session=require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    event_r, context_r, summary_r, attention_r = await _gather(
        (f"/api/v1/event-log/{event_id}?reader_id=owner", True),
        (f"/api/v1/event-log/{event_id}/incident-context?reader_id=owner", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    event=event_r.get("data") if event_r.get("available") and isinstance(event_r.get("data"),dict) else None
    context=context_r.get("data") if context_r.get("available") and isinstance(context_r.get("data"),dict) else None
    summary=summary_r.get("data") if isinstance(summary_r.get("data"),dict) else None
    attention=attention_r.get("data") if isinstance(attention_r.get("data"),dict) else None
    mode=visual_mode(summary,attention)
    if isinstance(event,dict):
        severity=str(event.get("severity") or "").upper()
        css="critical" if severity=="CRITICO" else "warning" if severity=="ATTENZIONE" else "up" if severity=="INFO" else "unknown"
        event={**event,"web_state":{"css":css,"label":severity.title() if severity else "Non verificabile"}}
    ctx=base_context(session,"events",mode, unread_total(attention))
    ctx.update(event=event,event_available=event_r.get("available",False),incident_context=structured_incident_context(context),context_available=context_r.get("available",False))
    return render("event_detail.html", **ctx)


@app.get("/network/ports/{node_id}/{port_number}", response_class=HTMLResponse)
async def port_detail_page(request: Request, node_id: str, port_number: int, range: str = "6h"):
    session=require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    selected=normalize_range(range)
    port_r, summary_r, attention_r = await _gather(
        (f"/api/v1/metrics/network/ports/{node_id}/{port_number}?range={selected}", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    port=port_r.get("data") if port_r.get("available") and isinstance(port_r.get("data"),dict) else None
    summary=summary_r.get("data") if isinstance(summary_r.get("data"),dict) else None
    attention=attention_r.get("data") if isinstance(attention_r.get("data"),dict) else None
    mode=visual_mode(summary,attention)
    chart=traffic_chart(port.get("points") if isinstance(port,dict) else None)
    ctx=base_context(session,"network",mode, unread_total(attention))
    ctx.update(port=port,port_available=port_r.get("available",False),selected_range=selected,chart=chart,format_bps=format_bps)
    return render("port_detail.html", **ctx)


def format_bytes(value: Any) -> str:
    n = safe_number(value)
    if n is None:
        return "Non verificabile"
    units = ((1024**4, "TiB"), (1024**3, "GiB"), (1024**2, "MiB"), (1024, "KiB"))
    for div, label in units:
        if abs(n) >= div:
            return f"{n/div:.2f} {label}"
    return f"{n:.0f} B"


def format_duration(value: Any) -> str:
    n = safe_number(value)
    if n is None:
        return "Non verificabile"
    seconds = max(0, int(n))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, _ = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days}g")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def line_chart(points: Any, series: tuple[tuple[str, str], ...], width: int = 920, height: int = 260) -> dict[str, Any]:
    rows = []
    if isinstance(points, list):
        for item in points:
            if not isinstance(item, dict):
                continue
            parsed = {"time": item.get("time")}
            has_value = False
            for key, _label in series:
                value = safe_number(item.get(key))
                parsed[key] = value
                if value is not None:
                    has_value = True
            if has_value:
                rows.append(parsed)
    if not rows:
        return {"available": False, "paths": {}, "max_value": None, "points": 0, "width": width, "height": height, "series": series}
    max_value = max([1.0] + [max(0.0, row.get(key) or 0.0) for row in rows for key, _ in series])
    left, right, top, bottom = 54.0, 18.0, 18.0, 34.0
    plot_w, plot_h = width-left-right, height-top-bottom
    paths = {}
    for key, _label in series:
        parts=[]
        n=max(1, len(rows)-1)
        for i,row in enumerate(rows):
            val=row.get(key)
            if val is None:
                continue
            x=left+(i/n)*plot_w
            y=top+plot_h-(max(0.0,val)/max_value)*plot_h
            parts.append(("M" if not parts else "L")+f"{x:.1f},{y:.1f}")
        paths[key]=" ".join(parts)
    return {"available": True, "paths": paths, "max_value": max_value, "points": len(rows), "width": width, "height": height, "series": series}


def incident_event_view(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    ui = item.get("ui") if isinstance(item.get("ui"), dict) else {}
    return {
        "id": item.get("id"),
        "title": ui.get("title") or item.get("entity_name") or item.get("event_type") or "Evento",
        "event_type": item.get("event_type"),
        "severity": item.get("severity"),
        "lifecycle_status": item.get("lifecycle_status"),
        "entity_name": item.get("entity_name") or item.get("entity_id"),
        "occurred_at": item.get("occurred_at") or item.get("created_at"),
        "ended_at": item.get("ended_at") or item.get("resolved_at"),
        "parent_event_id": item.get("parent_event_id"),
        "notification_policy": item.get("notification_policy"),
        "acknowledged": item.get("acknowledged"),
    }


def structured_incident_context(context: Any) -> dict[str, Any] | None:
    if not isinstance(context, dict):
        return None
    consequences = context.get("consequences") if isinstance(context.get("consequences"), list) else []
    related = context.get("related_events") if isinstance(context.get("related_events"), list) else []
    selected = context.get("selected_event") if isinstance(context.get("selected_event"), dict) else context.get("event")
    return {
        "selected_event_id": context.get("selected_event_id"),
        "root_event_id": context.get("root_event_id"),
        "is_root_event": context.get("is_root_event"),
        "selected_event": incident_event_view(selected),
        "consequences": [v for item in consequences if (v := incident_event_view(item)) is not None],
        "related_events": [v for item in related if (v := incident_event_view(item)) is not None],
    }


@app.get("/host", response_class=HTMLResponse)
async def host_page(request: Request, range: str = "6h"):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    selected = normalize_range(range)
    host_r, metrics_r, summary_r, attention_r = await _gather(
        ("/api/v1/sentinel-host-status", True),
        (f"/api/v1/metrics/qnap?range={selected}", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    host = host_r.get("data") if host_r.get("available") and isinstance(host_r.get("data"), dict) else None
    metrics = metrics_r.get("data") if metrics_r.get("available") and isinstance(metrics_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    points = metrics.get("points") if isinstance(metrics, dict) else None
    utilization_chart = line_chart(points, (("cpu_percent", "CPU %"), ("memory_percent", "RAM %")))
    temperature_chart = line_chart(points, (("cpu_temperature_c", "CPU °C"), ("system_temperature_c", "Sistema °C")))
    ctx = base_context(session, "host", mode, unread_total(attention))
    ctx.update(host=host, host_available=host_r.get("available", False), metrics=metrics, metrics_available=metrics_r.get("available", False), selected_range=selected, utilization_chart=utilization_chart, temperature_chart=temperature_chart)
    return render("host.html", **ctx)


@app.get("/fritz", response_class=HTMLResponse)
async def fritz_page(request: Request, range: str = "6h"):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    selected = normalize_range(range)
    fritz_r, summary_r, attention_r = await _gather(
        (f"/api/v1/metrics/fritz-network?range={selected}", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    fritz = fritz_r.get("data") if fritz_r.get("available") and isinstance(fritz_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    wan_chart = line_chart(fritz.get("wan_points") if isinstance(fritz, dict) else None, (("download_bps", "Download"), ("upload_bps", "Upload")))
    ctx = base_context(session, "fritz", mode, unread_total(attention))
    ctx.update(fritz=fritz, fritz_available=fritz_r.get("available", False), selected_range=selected, wan_chart=wan_chart, format_bps=format_bps, format_bytes=format_bytes, format_duration=format_duration)
    return render("fritz.html", **ctx)


@app.get("/diagnostics", response_class=HTMLResponse)
async def diagnostics_page(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    health_r, readiness_r, system_r, host_r, kuma_r, push_r, actions_r, summary_r, attention_r = await _gather(
        ("/health", False),
        ("/api/v1/core-readiness", True),
        ("/api/v1/system-status", True),
        ("/api/v1/sentinel-host-status", True),
        ("/api/v1/kuma/status", True),
        ("/api/v1/push/status", True),
        ("/api/v1/actions?limit=30", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    def data_dict(result: dict[str, Any]) -> dict[str, Any] | None:
        return result.get("data") if result.get("available") and isinstance(result.get("data"), dict) else None
    summary = data_dict(summary_r)
    attention = data_dict(attention_r)
    mode = visual_mode(summary, attention)
    system = data_dict(system_r)
    actions_data = data_dict(actions_r)
    actions = actions_data.get("actions", []) if isinstance(actions_data, dict) and isinstance(actions_data.get("actions"), list) else []
    components = []
    if isinstance(system, dict):
        for key in ("internet", "dns", "monitoring", "services"):
            group = system.get(key)
            if isinstance(group, dict):
                components.append({"key": key, "title": group.get("title") or key, "summary": group.get("summary"), "state": display_state(group.get("state")), "components": group.get("components", []) if isinstance(group.get("components"), list) else []})
    ctx = base_context(session, "diagnostics", mode, unread_total(attention))
    ctx.update(health=data_dict(health_r), health_available=health_r.get("available", False), readiness=data_dict(readiness_r), readiness_available=readiness_r.get("available", False), system=system, system_available=system_r.get("available", False), host=data_dict(host_r), host_available=host_r.get("available", False), kuma=data_dict(kuma_r), kuma_available=kuma_r.get("available", False), push=data_dict(push_r), push_available=push_r.get("available", False), actions=actions, actions_available=actions_r.get("available", False), components=components, admin_audit=recent_admin_audit(30))
    return render("diagnostics.html", **ctx)


@app.get("/credentials", response_class=HTMLResponse)
async def credentials_page(request: Request, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    summary_r, attention_r = await _gather(("/api/v1/summary", True), ("/api/v1/event-log/attention-summary", True))
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    credentials_r = await sentinel_admin_get("/api/v1/admin/credentials") if (not REQUIRE_HTTPS_FOR_SECRETS or request_is_https(request)) else {"available": False, "data": None, "error": "https_required"}
    data = credentials_r.get("data") if credentials_r.get("available") and isinstance(credentials_r.get("data"), dict) else None
    items = data.get("items", []) if isinstance(data, dict) and isinstance(data.get("items"), list) else []
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        if isinstance(item, dict):
            groups.setdefault(str(item.get("group") or "Altro"), []).append(item)
    messages = {
        "updated": "Credenziale aggiornata e applicata ai servizi interessati.",
        "saved": "Credenziale salvata.",
        "reauth_failed": "Password o codice TOTP non validi.",
        "write_failed": "Aggiornamento non completato.",
        "https_required": "La gestione delle credenziali è disponibile solo tramite HTTPS.",
    }
    mode = visual_mode(summary, attention)
    ctx = base_context(session, "credentials", mode, unread_total(attention))
    ctx.update(groups=groups, credentials_available=credentials_r.get("available", False), credentials_error=credentials_r.get("error"), result_message=messages.get(result), result_ok=result in {"updated", "saved"}, require_totp=REQUIRE_TOTP, https_ok=request_is_https(request))
    return render("credentials.html", **ctx)


@app.post("/credentials/{credential_key}/reveal", response_class=HTMLResponse)
async def credential_reveal(request: Request, credential_key: str, csrf_token: str = Form(...), password: str = Form(...), totp: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if REQUIRE_HTTPS_FOR_SECRETS and not request_is_https(request):
        return HTMLResponse("HTTPS richiesto.", status_code=403)
    if not verify_step_up(password, totp):
        audit(request, "credential_reveal", "rejected", username=session.get("username"), details=f"key={credential_key};reauth_failed")
        return HTMLResponse("Riautenticazione non valida.", status_code=403)
    result = await sentinel_admin_write("POST", f"/api/v1/admin/credentials/{credential_key}/reveal")
    if not result.get("ok") or not isinstance(result.get("data"), dict):
        audit(request, "credential_reveal", "failed", username=session.get("username"), details=f"key={credential_key}")
        return HTMLResponse("Credenziale non disponibile.", status_code=502)
    value = str(result["data"].get("value") or "")
    audit(request, "credential_reveal", "success", username=session.get("username"), details=f"key={credential_key}")
    # Pagina dedicata, no-cache: il valore non viene mai inserito nell'audit o nei log applicativi.
    response = render("credential_reveal.html", title="Credenziale", username=session.get("username"), csrf_token=session.get("csrf_token"), panel_version=VERSION, visual_mode="normal", active="credentials", unread_count=0, credential_key=credential_key, credential_value=value)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    return response


@app.post("/credentials/{credential_key}")
async def credential_update(request: Request, credential_key: str, csrf_token: str = Form(...), value: str = Form(...), password: str = Form(...), totp: str = Form(default=""), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if REQUIRE_HTTPS_FOR_SECRETS and not request_is_https(request):
        return HTMLResponse("HTTPS richiesto.", status_code=403)
    if confirm_action.strip() != "SALVA":
        return RedirectResponse("/credentials?result=write_failed", status_code=status.HTTP_303_SEE_OTHER)
    if not verify_step_up(password, totp):
        audit(request, "credential_update", "rejected", username=session.get("username"), details=f"key={credential_key};reauth_failed")
        return RedirectResponse("/credentials?result=reauth_failed", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_admin_write("PUT", f"/api/v1/admin/credentials/{credential_key}", {"value": value, "apply": True})
    ok = (
        result.get("ok") is True
        and isinstance(result.get("data"), dict)
        and result["data"].get("saved") is True
        and result["data"].get("applied") is True
    )

    # Alcune credenziali richiedono il recreate della Sentinel API stessa. In quel caso
    # la connessione HTTP può interrompersi dopo che Maintenance ha già salvato e applicato
    # correttamente il valore. Non mostriamo un falso errore: attendiamo il ritorno dell'API
    # e verifichiamo il valore applicato tramite il canale admin già autenticato.
    recovered_after_restart = False
    if not ok and result.get("error") == "transport_error":
        if await wait_for_admin_api():
            recovered_after_restart = await verify_credential_after_apply(credential_key, value)
            ok = recovered_after_restart

    audit(
        request,
        "credential_update",
        "success" if ok else "failed",
        username=session.get("username"),
        details=f"key={credential_key};applied={ok};recovered_after_restart={recovered_after_restart}",
    )
    return RedirectResponse("/credentials?result=" + ("updated" if ok else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.get("/configuration", response_class=HTMLResponse)
async def configuration_page(request: Request, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    quiet_r, notifications_r, system_mode_r, summary_r, attention_r = await _gather(
        ("/api/v1/quiet-mode", True),
        ("/api/v1/notification-settings", True),
        ("/api/v1/system-mode", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary", True),
    )
    quiet = quiet_r.get("data") if quiet_r.get("available") and isinstance(quiet_r.get("data"), dict) else None
    notifications = notifications_r.get("data") if notifications_r.get("available") and isinstance(notifications_r.get("data"), dict) else None
    system_mode = system_mode_r.get("data") if system_mode_r.get("available") and isinstance(system_mode_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    messages = {
        "quiet_updated": "Modalità notturna aggiornata e confermata dalla Sentinel API.",
        "notifications_updated": "Impostazioni notifiche aggiornate e confermate dalla Sentinel API.",
        "emergency_enabled": "Modalità emergenza attivata.",
        "normal_restored": "Modalità normale ripristinata.",
        "write_failed": "Operazione non completata: la Sentinel API non ha confermato la modifica.",
    }
    ctx = base_context(session, "configuration", mode, unread_total(attention))
    ctx.update(quiet=quiet, quiet_available=quiet_r.get("available", False), notifications=notifications, notifications_available=notifications_r.get("available", False), system_mode=system_mode, system_mode_available=system_mode_r.get("available", False), result_message=messages.get(result), result_ok=result in {"quiet_updated", "notifications_updated", "emergency_enabled", "normal_restored"})
    return render("configuration.html", **ctx)


@app.post("/configuration/quiet")
async def configuration_quiet(request: Request, csrf_token: str = Form(...), enabled: str = Form(...)):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    wanted = enabled.strip().lower() == "true"
    result = await sentinel_controlled_write("/api/v1/quiet-mode", {"enabled": wanted})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("enabled") is wanted
    audit(request, "quiet_mode_set", "success" if verified else "failed", username=session.get("username"), details=f"enabled={wanted};verified={verified}")
    return RedirectResponse("/configuration?result=" + ("quiet_updated" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/configuration/notifications")
async def configuration_notifications(
    request: Request, csrf_token: str = Form(...), confirm_save: str = Form(default=""),
    telegram_enabled: str | None = Form(default=None), telegram_devices: str | None = Form(default=None), telegram_services: str | None = Form(default=None), telegram_critical: str | None = Form(default=None), telegram_recovery: str | None = Form(default=None), telegram_info: str | None = Form(default=None),
    fcm_enabled: str | None = Form(default=None), fcm_devices: str | None = Form(default=None), fcm_services: str | None = Form(default=None), fcm_critical: str | None = Form(default=None), fcm_recovery: str | None = Form(default=None), fcm_info: str | None = Form(default=None),
):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_save != "yes":
        audit(request, "notification_settings_set", "rejected", username=session.get("username"), details="confirmation_missing")
        return HTMLResponse("Conferma richiesta.", status_code=400)
    checked = lambda value: value == "on"
    payload = {
        "telegram": {"enabled": checked(telegram_enabled), "devices": checked(telegram_devices), "services": checked(telegram_services), "critical": checked(telegram_critical), "recovery": checked(telegram_recovery), "info": checked(telegram_info)},
        "fcm": {"enabled": checked(fcm_enabled), "devices": checked(fcm_devices), "services": checked(fcm_services), "critical": checked(fcm_critical), "recovery": checked(fcm_recovery), "info": checked(fcm_info)},
    }
    result = await sentinel_controlled_write("/api/v1/notification-settings", payload)
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and all(
        isinstance(data.get(channel), dict) and all(data[channel].get(key) is value for key, value in settings.items())
        for channel, settings in payload.items()
    )
    audit(request, "notification_settings_set", "success" if verified else "failed", username=session.get("username"), details=f"global_channels;verified={verified}")
    return RedirectResponse("/configuration?result=" + ("notifications_updated" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/wake")
async def device_wake(request: Request, mac: str, csrf_token: str = Form(...)):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/wake", {})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") in {"wake_requested", "already_online"}
    audit(request, "device_wake", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};status={data.get('status')};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("wake_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/internet")
async def device_internet(request: Request, mac: str, csrf_token: str = Form(...), blocked: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    wanted = blocked.strip().lower() == "true"
    required = "BLOCCA" if wanted else "CONSENTI"
    if confirm_action.strip().upper() != required:
        audit(request, "device_internet", "rejected", username=session.get("username"), details=f"mac={mac};blocked={wanted};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/internet", {"blocked": wanted})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("blocked") is wanted and data.get("verified") is True
    audit(request, "device_internet", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};blocked={wanted};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("internet_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/policy")
async def device_policy(request: Request, mac: str, csrf_token: str = Form(...), notifications_enabled: str | None = Form(default=None), impact: str = Form(...), confirm_save: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_save != "yes":
        audit(request, "device_policy", "rejected", username=session.get("username"), details=f"mac={mac};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    wanted_impact = impact.strip().lower()
    if wanted_impact not in {"none", "info", "warning", "critical"}:
        return HTMLResponse("Impatto non valido.", status_code=400)
    enabled = notifications_enabled == "on"
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/notifications", {"enabled": enabled, "impact": wanted_impact})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("enabled") is enabled and data.get("impact") == wanted_impact
    audit(request, "device_policy", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};enabled={enabled};impact={wanted_impact};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("policy_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/category")
async def device_category(request: Request, mac: str, csrf_token: str = Form(...), category: str = Form(...), confirm_save: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_save != "yes":
        audit(request, "device_category", "rejected", username=session.get("username"), details=f"mac={mac};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_put(f"/api/v1/devices/{mac}/category", {"category": category.strip()})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("category") == category.strip()
    audit(request, "device_category", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};category={category.strip()};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("category_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/service-controls")
async def device_service_controls(request: Request, mac: str, csrf_token: str = Form(...), web: str | None = Form(default=None), rtsp: str | None = Form(default=None), confirm_save: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_save != "yes":
        audit(request, "device_service_controls", "rejected", username=session.get("username"), details=f"mac={mac};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    controls = [name for name, value in (("web", web), ("rtsp", rtsp)) if value == "on"]
    result = await sentinel_controlled_put(f"/api/v1/devices/{mac}/service-controls", {"controls": controls})
    verified = result.get("ok") is True
    audit(request, "device_service_controls", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};controls={','.join(controls)};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("services_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)



@app.post("/configuration/emergency")
async def configuration_emergency(request: Request, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "EMERGENZA":
        audit(request, "emergency_mode_enable", "rejected", username=session.get("username"), details="confirmation_missing")
        return RedirectResponse("/configuration?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write("/api/v1/system-mode/emergency", {})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("mode") == "emergency" and data.get("status") in {"emergency_enabled", "already_emergency"}
    audit(request, "emergency_mode_enable", "success" if verified else "failed", username=session.get("username"), details=f"verified={verified};errors={len(data.get('errors') or [])}")
    return RedirectResponse("/configuration?result=" + ("emergency_enabled" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/configuration/normal")
async def configuration_normal(request: Request, csrf_token: str = Form(...), restore_previous: str | None = Form(default=None), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "NORMALE":
        audit(request, "normal_mode_restore", "rejected", username=session.get("username"), details="confirmation_missing")
        return RedirectResponse("/configuration?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    wanted_restore = restore_previous == "on"
    result = await sentinel_controlled_write("/api/v1/system-mode/normal", {"restore_previous": wanted_restore})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("mode") == "normal" and data.get("status") == "normal_enabled"
    audit(request, "normal_mode_restore", "success" if verified else "failed", username=session.get("username"), details=f"restore_previous={wanted_restore};states_restored={data.get('states_restored')};verified={verified}")
    return RedirectResponse("/configuration?result=" + ("normal_restored" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/rename")
async def device_rename(request: Request, mac: str, csrf_token: str = Form(...), nickname: str = Form(...), confirm_save: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    wanted = nickname.strip()
    if confirm_save != "yes" or not wanted or len(wanted) > 64:
        audit(request, "device_rename", "rejected", username=session.get("username"), details=f"mac={mac};invalid_or_unconfirmed")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/rename", {"nickname": wanted})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "renamed" and data.get("nickname") == wanted
    audit(request, "device_rename", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};nickname={wanted};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("rename_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/register")
async def device_register(request: Request, mac: str, csrf_token: str = Form(...), nickname: str = Form(default=""), category: str = Form(default="other"), web: str | None = Form(default=None), rtsp: str | None = Form(default=None), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "REGISTRA":
        audit(request, "device_register", "rejected", username=session.get("username"), details=f"mac={mac};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    controls = [name for name, value in (("web", web), ("rtsp", rtsp)) if value == "on"]
    payload = {"nickname": nickname.strip() or None, "category": category.strip() or "other", "service_controls": controls}
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/register", payload)
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "registered"
    audit(request, "device_register", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};controls={','.join(controls)};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("register_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)



@app.post("/devices/{mac}/ignore")
async def device_ignore(request: Request, mac: str, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "IGNORA":
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/ignore", {})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "ignored"
    audit(request, "device_ignore", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("ignore_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/restore-pending")
async def device_restore_pending(request: Request, mac: str, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "RIPRISTINA":
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/restore-pending", {})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "pending"
    audit(request, "device_restore_pending", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("restore_pending_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/topology")
async def device_topology(request: Request, mac: str, csrf_token: str = Form(...), attachment_type: str = Form(default="none"), parent_node_id: str = Form(default=""), parent_port: str = Form(default=""), confirm_save: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_save != "yes":
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    try:
        port = int(parent_port) if parent_port.strip() else None
    except ValueError:
        port = None
    payload = {
        "attachment_type": attachment_type.strip() or "none",
        "parent_node_id": parent_node_id.strip() or None,
        "parent_port": port,
        "assignment_source": "manual",
    }
    result = await sentinel_controlled_put(f"/api/v1/devices/{mac}/topology-attachment", payload)
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "updated"
    readback = await sentinel_get(f"/api/v1/devices/{mac}", authenticated=True) if verified else {"available": False}
    observed = readback.get("data") if readback.get("available") and isinstance(readback.get("data"), dict) else None
    expected_kind = attachment_type.strip() or "none"
    expected_node = parent_node_id.strip() or None
    verified = bool(
        verified
        and observed
        and observed.get("attachment_type") == expected_kind
        and str(observed.get("parent_node_id") or "") == str(expected_node or "")
        and observed.get("parent_port") == port
    )
    audit(request, "device_topology", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};attachment={attachment_type};verified={verified}")
    return RedirectResponse(f"/devices/{mac}?result=" + ("topology_ok" if verified else "write_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/devices/{mac}/remove")
async def device_remove(request: Request, mac: str, csrf_token: str = Form(...), remove_service_controls: str | None = Form(default=None), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "RIMUOVI":
        audit(request, "device_remove", "rejected", username=session.get("username"), details=f"mac={mac};confirmation_missing")
        return RedirectResponse(f"/devices/{mac}?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    remove_controls = remove_service_controls == "on"
    result = await sentinel_controlled_write(f"/api/v1/devices/{mac}/remove", {"remove_service_controls": remove_controls})
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    verified = result.get("ok") is True and data.get("status") == "removed"
    audit(request, "device_remove", "success" if verified else "failed", username=session.get("username"), details=f"mac={mac};remove_service_controls={remove_controls};verified={verified}")
    if verified:
        return RedirectResponse("/devices?result=remove_ok", status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse(f"/devices/{mac}?result=write_failed", status_code=status.HTTP_303_SEE_OTHER)



@app.get("/kuma-admin", response_class=HTMLResponse)
async def kuma_admin_page(request: Request, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    status_r, general_r, preview_r, summary_r, attention_r = await _gather(
        ("/api/v1/kuma/status", True),
        ("/api/v1/kuma/general-services", True),
        ("/api/v1/kuma/finalize-preview", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    kuma_status = status_r.get("data") if status_r.get("available") and isinstance(status_r.get("data"), dict) else None
    general = general_r.get("data") if general_r.get("available") and isinstance(general_r.get("data"), dict) else None
    preview = preview_r.get("data") if preview_r.get("available") and isinstance(preview_r.get("data"), dict) else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    monitors = []
    if isinstance(kuma_status, dict) and isinstance(kuma_status.get("monitors"), list):
        monitors = [m for m in kuma_status.get("monitors", []) if isinstance(m, dict)]
    services = general.get("services", []) if isinstance(general, dict) and isinstance(general.get("services"), list) else []
    messages = {
        "monitor_saved": "Controllo servizio aggiornato.",
        "finalized": "Integrazione Kuma finalizzata.",
        "failed": "Operazione non completata.",
        "confirmation_required": "Conferma richiesta.",
    }
    ctx = base_context(session, "kuma_admin", mode, unread_total(attention))
    ctx.update(kuma_status=kuma_status, status_available=status_r.get("available", False), general=general, general_available=general_r.get("available", False), preview=preview, preview_available=preview_r.get("available", False), monitors=monitors, services=services, result_message=messages.get(result), result_ok=result in {"monitor_saved","finalized"})
    return render("kuma_admin.html", **ctx)


@app.post("/kuma-admin/monitors/{monitor_id}")
async def kuma_admin_monitor_update(
    request: Request,
    monitor_id: int,
    csrf_token: str = Form(...),
    confirm_change: str = Form(default=""),
    active: str = Form(default=""),
    alerts_enabled: str = Form(default=""),
):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_change != "on":
        audit(request, "kuma_monitor_change", "rejected", username=session.get("username"), details=f"monitor_id={monitor_id};confirmation_missing")
        return RedirectResponse("/kuma-admin?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    payload = {"active": active == "on", "alerts_enabled": alerts_enabled == "on"}
    result = await sentinel_controlled_put(f"/api/v1/kuma/monitors/{monitor_id}", payload)
    verified = result.get("ok") is True and isinstance(result.get("data"), dict)
    audit(request, "kuma_monitor_change", "success" if verified else "failed", username=session.get("username"), details=f"monitor_id={monitor_id};active={payload['active']};alerts={payload['alerts_enabled']};verified={verified}")
    return RedirectResponse("/kuma-admin?result=" + ("monitor_saved" if verified else "failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.post("/kuma-admin/finalize")
async def kuma_admin_finalize(request: Request, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "FINALIZZA KUMA":
        audit(request, "kuma_finalize", "rejected", username=session.get("username"), details="confirmation_missing")
        return RedirectResponse("/kuma-admin?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_put("/api/v1/kuma/finalize", {})
    verified = result.get("ok") is True and isinstance(result.get("data"), dict)
    audit(request, "kuma_finalize", "success" if verified else "failed", username=session.get("username"), details=f"verified={verified}")
    return RedirectResponse("/kuma-admin?result=" + ("finalized" if verified else "failed"), status_code=status.HTTP_303_SEE_OTHER)

@app.get("/maintenance", response_class=HTMLResponse)
async def maintenance_page(request: Request, result: str = ""):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    backups_r, status_r, summary_r, attention_r = await _gather(
        ("/api/v1/backups?limit=30", True),
        ("/api/v1/backups/status", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    backups_data = backups_r.get("data") if backups_r.get("available") else None
    backup_status = status_r.get("data") if status_r.get("available") and isinstance(status_r.get("data"), dict) else None
    if isinstance(backups_data, list):
        backups = backups_data
    elif isinstance(backups_data, dict):
        if isinstance(backups_data.get("items"), list):
            backups = backups_data.get("items", [])
        elif isinstance(backups_data.get("backups"), list):
            backups = backups_data.get("backups", [])
        else:
            backups = []
    else:
        backups = []
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    messages = {"backup_requested": "Backup avviato.", "backup_failed": "Backup non avviato: il servizio maintenance non ha confermato la richiesta.", "confirmation_required": "Conferma richiesta."}
    ctx = base_context(session, "maintenance", mode, unread_total(attention))
    ctx.update(backups=backups, backups_available=backups_r.get("available", False), backup_status=backup_status, backup_status_available=status_r.get("available", False), result_message=messages.get(result), result_ok=result == "backup_requested", format_bytes=format_bytes)
    return render("maintenance.html", **ctx)


@app.post("/maintenance/backups")
async def maintenance_create_backup(request: Request, csrf_token: str = Form(...), confirm_action: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_action.strip().upper() != "BACKUP":
        audit(request, "backup_create", "rejected", username=session.get("username"), details="confirmation_missing")
        return RedirectResponse("/maintenance?result=confirmation_required", status_code=status.HTTP_303_SEE_OTHER)
    result = await sentinel_controlled_write("/api/v1/backups", {})
    data = result.get("data")
    verified = result.get("ok") is True and isinstance(data, (dict, list))
    audit(request, "backup_create", "success" if verified else "failed", username=session.get("username"), details=f"verified={verified}")
    return RedirectResponse("/maintenance?result=" + ("backup_requested" if verified else "backup_failed"), status_code=status.HTTP_303_SEE_OTHER)


@app.get("/maintenance/backups/{backup_id}", response_class=HTMLResponse)
async def maintenance_backup_detail(request: Request, backup_id: str):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return session
    detail_r, summary_r, attention_r = await _gather(
        (f"/api/v1/backups/{backup_id}", True),
        ("/api/v1/summary", True),
        ("/api/v1/event-log/attention-summary?reader_id=owner", True),
    )
    detail = detail_r.get("data") if detail_r.get("available") else None
    summary = summary_r.get("data") if isinstance(summary_r.get("data"), dict) else None
    attention = attention_r.get("data") if isinstance(attention_r.get("data"), dict) else None
    mode = visual_mode(summary, attention)
    ctx = base_context(session, "maintenance", mode, unread_total(attention))
    ctx.update(backup=detail, backup_available=detail_r.get("available", False), backup_id=backup_id, format_bytes=format_bytes)
    return render("backup_detail.html", **ctx)


@app.get("/ui/event-attention")
async def ui_event_attention(request: Request):
    session = require_page_session(request)
    if isinstance(session, RedirectResponse):
        return JSONResponse({"available": False, "error": "unauthorized"}, status_code=401)
    result = await sentinel_get("/api/v1/event-log/attention-summary?reader_id=owner", authenticated=True)
    if not result.get("available") or not isinstance(result.get("data"), dict):
        return JSONResponse({"available": False, "unread": None}, status_code=200)
    data = result["data"]
    total = data.get("total")
    return JSONResponse({
        "available": True,
        "unread": int(total) if isinstance(total, (int, float)) else 0,
        "attention_level": data.get("attention_level"),
        "critical_unacknowledged": data.get("active_critical_unacknowledged_total"),
    })


@app.post("/events/{event_id}/read")
async def event_mark_read(request: Request, event_id: int, csrf_token: str = Form(...)):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    result = await sentinel_controlled_write(f"/api/v1/event-log/{event_id}/read", {"reader_id": "owner"})
    audit(request, "event_mark_read", "success" if result.get("ok") else "failed", username=session.get("username"), details=f"event_id={event_id}")
    if request.headers.get("X-Requested-With") == "sentinel-web-panel":
        return JSONResponse({"ok": bool(result.get("ok")), "event_id": event_id}, status_code=200 if result.get("ok") else 502)
    return RedirectResponse(f"/events/{event_id}", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/events/read-all")
async def events_mark_all_read(request: Request, csrf_token: str = Form(...)):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    result = await sentinel_controlled_write("/api/v1/event-log/read-all", {"reader_id": "owner"})
    audit(request, "events_mark_all_read", "success" if result.get("ok") else "failed", username=session.get("username"), details="reader_id=owner")
    return RedirectResponse("/events", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/events/{event_id}/acknowledge")
async def event_acknowledge(request: Request, event_id: int, csrf_token: str = Form(...), confirm_ack: str = Form(default="")):
    session = require_controlled_write(request, csrf_token)
    if isinstance(session, HTMLResponse):
        return session
    if confirm_ack != "ACK":
        audit(request, "event_acknowledge", "rejected", username=session.get("username"), details=f"event_id={event_id};confirmation_missing")
        return HTMLResponse("Conferma ACK non valida.", status_code=400)
    result = await sentinel_controlled_write(f"/api/v1/event-log/{event_id}/acknowledge", {"reader_id": "owner"})
    audit(request, "event_acknowledge", "success" if result.get("ok") else "failed", username=session.get("username"), details=f"event_id={event_id}")
    return RedirectResponse(f"/events/{event_id}", status_code=status.HTTP_303_SEE_OTHER)


async def _gather(*requests: tuple[str, bool]) -> list[dict[str, Any]]:
    # Sequential by design in alpha2: small fixed set, no parallel monitoring logic and no background poller.
    return [await sentinel_get(path, authenticated=auth) for path, auth in requests]
