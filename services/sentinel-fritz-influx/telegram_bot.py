import asyncio
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import firebase_admin
from firebase_admin import credentials, messaging
from fritzconnection import FritzConnection
from event_store import EventStore
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
AUTHORIZED_FILE = DATA_DIR / "authorized_hosts.json"
PENDING_INPUT_FILE = DATA_DIR / "pending_input.json"
STATE_DEVICES_FILE = DATA_DIR / "device_states.json"
REACHABILITY_FILE = DATA_DIR / "reachability.json"
STATE_NOTIFY_CONFIG_FILE = DATA_DIR / "state_notifications.json"
STATE_CACHE_FILE = DATA_DIR / "state_notification_cache.json"
SYSTEM_MODE_FILE = DATA_DIR / "system_mode.json"
EMERGENCY_SNAPSHOT_FILE = DATA_DIR / "emergency_snapshot.json"
WOL_DEVICES_FILE = DATA_DIR / "wol_devices.json"
FCM_TOKENS_FILE = DATA_DIR / "fcm_tokens.json"
EVENTS_DB_FILE = DATA_DIR / "sentinel_events.db"
SERVICE_MONITOR_STATE_FILE = DATA_DIR / "service_monitor_state.json"
RECOVERY_FLAG_FILE = DATA_DIR / "recovery_mode.json"
NOTIFICATION_SETTINGS_FILE = DATA_DIR / "notification_settings.json"
QUIET_MODE_FILE = DATA_DIR / "quiet_mode.json"
OUTAGE_GAP_SECONDS = int(os.getenv("OUTAGE_GAP_SECONDS", "180"))
EVENT_STORE = EventStore(EVENTS_DB_FILE)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED_CHAT_ID = int(os.getenv("TELEGRAM_CHAT_ID", "0"))
SENTINEL_API_URL = os.getenv("SENTINEL_API_URL", "http://sentinel-api:8088").rstrip("/")
SENTINEL_API_KEY = os.getenv("SENTINEL_API_KEY", "").strip()

FRITZ_ADDRESS = os.getenv("FRITZ_ADDRESS", "192.168.10.1").strip()
FRITZ_USER = os.getenv("FRITZ_USER", "").strip()
FRITZ_PASSWORD = os.getenv("FRITZ_PASSWORD", "").strip()

FIREBASE_CREDENTIALS = os.getenv(
    "GOOGLE_APPLICATION_CREDENTIALS",
    "/run/secrets/firebase-service-account.json",
).strip()



def sentinel_api(method, path, payload=None):
    if not SENTINEL_API_KEY:
        raise RuntimeError("SENTINEL_API_KEY mancante nel Telegram Bot")
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{SENTINEL_API_URL}{path}",
        data=data,
        method=method,
        headers={
            "X-API-Key": SENTINEL_API_KEY,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Sentinel API HTTP {exc.code}: {detail}") from exc


def api_devices():
    raw = sentinel_api("GET", "/api/v1/devices")
    if not isinstance(raw, list):
        return {}
    result = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        mac = normalize_mac(item.get("mac"))
        if mac:
            result[mac] = item
    return result


def load_json(path, default):
    try:
        if not path.exists():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    tmp.replace(path)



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
    raw = load_json(NOTIFICATION_SETTINGS_FILE, {})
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
    raw = load_json(QUIET_MODE_FILE, {})
    return bool(raw.get("enabled", False)) if isinstance(raw, dict) else False


def channel_enabled(channel, category):
    if quiet_mode_enabled():
        return False
    settings = notification_settings().get(channel, {})
    return bool(
        settings.get("enabled", True)
        and settings.get(category, True)
    )



def normalize_mac(value):
    return str(value or "").upper().replace("-", ":").strip()


def allowed(update):
    chat = update.effective_chat
    return bool(chat and chat.id == ALLOWED_CHAT_ID)


async def deny(update):
    if update.effective_message:
        await update.effective_message.reply_text("Accesso non autorizzato.")


def fritz():
    if not FRITZ_USER or not FRITZ_PASSWORD:
        raise RuntimeError("Credenziali FRITZ!Box mancanti nel container Telegram")
    return FritzConnection(
        address=FRITZ_ADDRESS,
        user=FRITZ_USER,
        password=FRITZ_PASSWORD,
        use_cache=True,
    )


def current_states():
    rows = load_json(STATE_DEVICES_FILE, [])
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        mac = normalize_mac(row.get("mac"))
        if mac:
            result[mac] = row
    return result


def authorized_dict():
    data = load_json(AUTHORIZED_FILE, {})
    if isinstance(data.get("authorized_hosts"), dict):
        result = {}
        for mac, details in data["authorized_hosts"].items():
            mac = normalize_mac(mac)
            if not mac:
                continue
            if not isinstance(details, dict):
                details = {}
            result[mac] = {
                "nickname": str(details.get("nickname", "")).strip(),
                "registered_at": details.get("registered_at"),
            }
        return result

    result = {}
    for mac in data.get("authorized_macs", []):
        result[normalize_mac(mac)] = {"nickname": "", "registered_at": None}
    return result


def mode_data():
    data = load_json(SYSTEM_MODE_FILE, {})
    return {
        "mode": data.get("mode", "normal"),
        "changed_at": data.get("changed_at"),
    }


def emergency_active():
    return mode_data()["mode"] == "emergency"


def display_name(mac, state=None):
    auth = authorized_dict().get(mac, {})
    nickname = str(auth.get("nickname", "")).strip()
    if nickname:
        return nickname
    if state:
        return str(state.get("hostname", "")).strip() or mac
    return mac


def wan_status(ip):
    result = fritz().call_action(
        "X_AVM-DE_HostFilter1",
        "GetWANAccessByIP",
        NewIPv4Address=ip,
    )
    disallow = bool(result.get("NewDisallow"))
    return {
        "blocked": disallow,
        "raw": result,
    }


def set_wan(ip, blocked):
    fc = fritz()
    fc.call_action(
        "X_AVM-DE_HostFilter1",
        "DisallowWANAccessByIP",
        NewIPv4Address=ip,
        NewDisallow=bool(blocked),
    )
    # Il FRITZ!Box può aggiornare lo stato in modo asincrono.
    last = None
    for _ in range(6):
        time.sleep(1)
        last = fc.call_action(
            "X_AVM-DE_HostFilter1",
            "GetWANAccessByIP",
            NewIPv4Address=ip,
        )
        if bool(last.get("NewDisallow")) == bool(blocked):
            return last
    return last or {}



def wol_devices():
    data = load_json(WOL_DEVICES_FILE, {"devices": {}})
    devices = data.get("devices", {}) if isinstance(data, dict) else {}
    result = {}
    for mac, details in devices.items():
        mac = normalize_mac(mac)
        if not mac:
            continue
        if not isinstance(details, dict):
            details = {}
        result[mac] = {
            "nickname": str(details.get("nickname", "")).strip(),
            "enabled": bool(details.get("enabled", True)),
            "broadcast": str(details.get("broadcast", "192.168.10.255")).strip(),
            "port": int(details.get("port", 9)),
        }
    return result


def request_fritzbox_wake(mac):
    """Chiede al FRITZ!Box di inviare il Wake-on-LAN al MAC indicato."""
    return fritz().call_action(
        "Hosts1",
        "X_AVM-DE_WakeOnLANByMACAddress",
        NewMACAddress=mac,
    )


def host_reachable(ip):
    """Verifica reale tramite ICMP, senza usare lo stato memorizzato dal FRITZ!Box."""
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


async def verify_wake(context, chat_id, mac, nickname, ip):
    # Verifica reale via ping: non dipende dallo stato, talvolta obsoleto, del FRITZ!Box.
    for _ in range(18):
        await __import__("asyncio").sleep(10)
        if host_reachable(ip):
            await context.bot.send_message(
                chat_id=chat_id,
                text=(
                    "NETWORK SENTINEL — DISPOSITIVO ONLINE\n\n"
                    f"Dispositivo: {nickname}\n"
                    f"IP: {ip}\n"
                    "Accensione verificata tramite ping."
                ),
            )
            return

    await context.bot.send_message(
        chat_id=chat_id,
        text=(
            "NETWORK SENTINEL — VERIFICA ACCENSIONE\n\n"
            f"Dispositivo: {nickname}\n"
            f"IP: {ip}\n"
            "Comando Wake-on-LAN inviato tramite FRITZ!Box, ma il dispositivo non ha risposto al ping entro tre minuti."
        ),
    )


def main_menu_keyboard():
    mode_label = (
        "MODALITÀ EMERGENZA: ATTIVA"
        if emergency_active()
        else "MODALITÀ SISTEMA"
    )
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("DISPOSITIVI REGISTRATI", callback_data="menu|registered")],
            [InlineKeyboardButton("DA REGISTRARE", callback_data="menu|pending")],
            [InlineKeyboardButton("DISPOSITIVI IGNORATI", callback_data="menu|ignored")],
            [InlineKeyboardButton("DISPOSITIVI ONLINE", callback_data="menu|online")],
            [InlineKeyboardButton("GESTIONE ACCESSO INTERNET", callback_data="menu|internet")],
            [InlineKeyboardButton(mode_label, callback_data="menu|mode")],
        ]
    )


async def show_main_menu(chat_id, context):
    mode = mode_data()["mode"].upper()
    await context.bot.send_message(
        chat_id=chat_id,
        text=(
            "NETWORK SENTINEL — GESTIONE DISPOSITIVI\n\n"
            f"Modalità attuale: {mode}"
        ),
        reply_markup=main_menu_keyboard(),
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    await show_main_menu(update.effective_chat.id, context)


async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    await show_main_menu(update.effective_chat.id, context)


def device_button(mac, device):
    label = str(device.get("name") or device.get("hostname") or mac)
    return InlineKeyboardButton(label, callback_data=f"device|{mac}")


async def show_device_list(query, category):
    try:
        devices = api_devices()
    except Exception as exc:
        return await query.edit_message_text(f"Inventario non disponibile: {exc}")

    items = [d for d in devices.values() if d.get("is_sentinel_host") is not True]
    if category == "registered":
        items = [d for d in items if d.get("discovery_status") == "registered"]
        title = "DISPOSITIVI REGISTRATI"
    elif category == "pending":
        items = [d for d in items if d.get("discovery_status") == "pending"]
        title = "DA REGISTRARE"
    elif category == "ignored":
        items = [d for d in items if d.get("discovery_status") == "ignored"]
        title = "DISPOSITIVI IGNORATI"
    elif category == "online":
        items = [d for d in items if d.get("online") is True]
        title = "DISPOSITIVI ONLINE"
    else:
        title = "GESTIONE ACCESSO INTERNET"

    items.sort(key=lambda d: str(d.get("name") or d.get("hostname") or d.get("mac") or "").lower())
    rows = [[device_button(normalize_mac(d.get("mac")), d)] for d in items]
    rows.append([InlineKeyboardButton("INDIETRO", callback_data="menu|home")])
    await query.edit_message_text(
        f"NETWORK SENTINEL — {title}\n\nTotale: {len(items)}",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def show_device_card(query, mac):
    try:
        devices = api_devices()
    except Exception as exc:
        return await query.edit_message_text(f"Inventario non disponibile: {exc}")
    device = devices.get(mac)
    if device is None:
        return await query.edit_message_text(f"Dispositivo non disponibile: {mac}")

    state = current_states().get(mac, {})
    registered = device.get("registered") is True
    discovery_status = str(device.get("discovery_status") or ("registered" if registered else "pending"))
    nickname = str(device.get("nickname") or "")
    ip = str(device.get("ip") or "none")
    active = device.get("online") is True
    interface = device.get("interface") or "unknown"

    internet_text = "non verificabile"
    blocked = None
    if ip not in {"", "none", "unknown"}:
        try:
            blocked = wan_status(ip)["blocked"]
            internet_text = "bloccato" if blocked else "consentito"
        except Exception as exc:
            internet_text = f"errore verifica: {exc}"

    onboarding_label = {
        "registered": "registrato",
        "ignored": "ignorato",
        "pending": "da registrare",
    }.get(discovery_status, discovery_status)
    text = (
        "NETWORK SENTINEL — DISPOSITIVO\n\n"
        f"Nome: {device.get('name') or mac}\n"
        f"Nome FRITZ!Box: {device.get('hostname') or 'unknown'}\n"
        f"Nickname: {nickname or 'non assegnato'}\n"
        f"IP: {ip}\n"
        f"MAC: {mac}\n"
        f"Collegamento: {interface}\n"
        f"Stato: {'online' if active else 'offline'}\n"
        f"Onboarding: {onboarding_label}\n"
        f"Accesso Internet: {internet_text}"
    )

    rows = []
    if discovery_status == "registered":
        rows.append([InlineKeyboardButton("RINOMINA", callback_data=f"rename|{mac}")])
        rows.append([InlineKeyboardButton("RIMUOVI DAI REGISTRATI", callback_data=f"removeask|{mac}")])
    elif discovery_status == "ignored":
        rows.append([InlineKeyboardButton("RIPRISTINA COME DA REGISTRARE", callback_data=f"restorepending|{mac}")])
    else:
        rows.append([InlineKeyboardButton("REGISTRA", callback_data=f"register|{mac}")])
        rows.append([InlineKeyboardButton("REGISTRA E ASSEGNA NOME", callback_data=f"regname|{mac}")])
        rows.append([InlineKeyboardButton("IGNORA", callback_data=f"ignore|{mac}")])

    wol = wol_devices().get(mac)
    if wol and wol.get("enabled") and registered:
        rows.append([InlineKeyboardButton("ACCENDI DISPOSITIVO", callback_data=f"wakeask|{mac}")])

    if registered and ip not in {"", "none", "unknown"}:
        if blocked:
            rows.append([InlineKeyboardButton("RIPRISTINA ACCESSO INTERNET", callback_data=f"unblockask|{mac}")])
        else:
            rows.append([InlineKeyboardButton("BLOCCA ACCESSO INTERNET", callback_data=f"blockask|{mac}")])

    rows.append([InlineKeyboardButton("INDIETRO AL MENU", callback_data="menu|home")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows))


async def ask_internet_after_registration(message, mac):
    states = current_states()
    state = states.get(mac, {})
    ip = str(state.get("ip", "none"))
    if ip in {"", "none", "unknown"}:
        return await message.reply_text(
            "Dispositivo registrato. Accesso Internet non gestibile perché non è disponibile un IPv4."
        )

    blocked = wan_status(ip)["blocked"]
    rows = [
        [InlineKeyboardButton("CONSENTI ACCESSO INTERNET", callback_data=f"unblockask|{mac}")],
        [InlineKeyboardButton("BLOCCA ACCESSO INTERNET", callback_data=f"blockask|{mac}")],
        [InlineKeyboardButton("LASCIA INVARIATO", callback_data=f"device|{mac}")],
    ]
    await message.reply_text(
        "NETWORK SENTINEL — ACCESSO INTERNET\n\n"
        f"Dispositivo: {display_name(mac, state)}\n"
        f"Stato attuale: {'bloccato' if blocked else 'consentito'}",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not allowed(update):
        await query.answer("Non autorizzato", show_alert=True)
        return
    await query.answer()

    parts = query.data.split("|", 1)
    action = parts[0]
    value = parts[1] if len(parts) > 1 else ""

    if action == "menu":
        if value == "home":
            return await query.edit_message_text(
                "NETWORK SENTINEL — GESTIONE DISPOSITIVI\n\n"
                f"Modalità attuale: {mode_data()['mode'].upper()}",
                reply_markup=main_menu_keyboard(),
            )
        if value in {"registered", "pending", "ignored", "online", "internet"}:
            return await show_device_list(query, value)
        if value == "mode":
            mode = mode_data()["mode"]
            rows = []
            if mode == "normal":
                rows.append([InlineKeyboardButton("ATTIVA MODALITÀ EMERGENZA", callback_data="emodeask|on")])
            else:
                rows.append([InlineKeyboardButton("RIPRISTINA MODALITÀ NORMALE", callback_data="emodeask|off")])
            rows.append([InlineKeyboardButton("INDIETRO", callback_data="menu|home")])
            return await query.edit_message_text(
                "NETWORK SENTINEL — MODALITÀ SISTEMA\n\n"
                f"Stato: {mode.upper()}\n\n"
                "La modalità emergenza consente Internet a tutti i dispositivi con IPv4 "
                "e sospende le notifiche dei nuovi dispositivi.",
                reply_markup=InlineKeyboardMarkup(rows),
            )

    mac = normalize_mac(value)

    if action == "device":
        return await show_device_card(query, mac)

    if action == "ignore":
        try:
            sentinel_api("POST", f"/api/v1/devices/{mac}/ignore", {})
        except Exception as exc:
            return await query.message.reply_text(f"Operazione non completata: {exc}")
        await query.edit_message_reply_markup(reply_markup=None)
        return await query.message.reply_text(f"Dispositivo ignorato: {mac}")

    if action == "restorepending":
        try:
            sentinel_api("POST", f"/api/v1/devices/{mac}/restore-pending", {})
        except Exception as exc:
            return await query.message.reply_text(f"Ripristino non completato: {exc}")
        await query.edit_message_reply_markup(reply_markup=None)
        return await query.message.reply_text(f"Dispositivo ripristinato tra quelli da registrare: {mac}")

    if action == "register":
        state = current_states().get(mac, {})
        try:
            sentinel_api(
                "POST",
                f"/api/v1/devices/{mac}/register",
                {"nickname": str(state.get("hostname", "")).strip() or None, "category": "other", "service_controls": []},
            )
        except Exception as exc:
            return await query.message.reply_text(f"Registrazione non completata: {exc}")
        await query.edit_message_reply_markup(reply_markup=None)
        await query.message.reply_text(f"Dispositivo registrato: {display_name(mac, state)}")
        return await ask_internet_after_registration(query.message, mac)

    if action in {"regname", "rename"}:
        save_json(
            PENDING_INPUT_FILE,
            {
                "chat_id": ALLOWED_CHAT_ID,
                "action": action,
                "mac": mac,
            },
        )
        return await query.message.reply_text(
            f"Scrivi il nome da assegnare al dispositivo {mac}."
        )

    if action == "removeask":
        return await query.edit_message_text(
            "CONFERMA RIMOZIONE\n\n"
            f"Dispositivo: {display_name(mac, current_states().get(mac, {}))}\n"
            "Il dispositivo tornerà nello stato sconosciuto.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("CONFERMA RIMOZIONE", callback_data=f"remove|{mac}")],
                    [InlineKeyboardButton("ANNULLA", callback_data=f"device|{mac}")],
                ]
            ),
        )

    if action == "remove":
        try:
            sentinel_api(
                "POST",
                f"/api/v1/devices/{mac}/remove",
                {"remove_service_controls": False},
            )
        except Exception as exc:
            return await query.message.reply_text(f"Rimozione non completata: {exc}")
        return await query.edit_message_text(
            f"Dispositivo rimosso dai registrati: {mac}",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("TORNA AL MENU", callback_data="menu|home")]]
            ),
        )

    if action in {"blockask", "unblockask"}:
        wanted = action == "blockask"
        verb = "BLOCCO" if wanted else "RIPRISTINO"
        return await query.edit_message_text(
            f"CONFERMA {verb} ACCESSO INTERNET\n\n"
            f"Dispositivo: {display_name(mac, current_states().get(mac, {}))}",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("CONFERMA", callback_data=f"{'block' if wanted else 'unblock'}|{mac}")],
                    [InlineKeyboardButton("ANNULLA", callback_data=f"device|{mac}")],
                ]
            ),
        )

    if action in {"block", "unblock"}:
        state = current_states().get(mac, {})
        ip = str(state.get("ip", "none"))
        if ip in {"", "none", "unknown"}:
            return await query.edit_message_text("Operazione non disponibile: IPv4 assente.")
        blocked = action == "block"
        result = set_wan(ip, blocked)
        verified = bool(result.get("NewDisallow")) == blocked
        title = (
            "ACCESSO INTERNET BLOCCATO"
            if blocked
            else "ACCESSO INTERNET RIPRISTINATO"
        )
        return await query.edit_message_text(
            "NETWORK SENTINEL — OPERAZIONE COMPLETATA\n\n"
            f"{title}\n"
            f"Dispositivo: {display_name(mac, state)}\n"
            f"IP: {ip}\n"
            f"Verifica: {'completata' if verified else 'stato non ancora confermato'}",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("APRI DISPOSITIVO", callback_data=f"device|{mac}")]]
            ),
        )

    if action == "wakeask":
        wol = wol_devices().get(mac)
        if not wol or not wol.get("enabled"):
            return await query.edit_message_text(
                "Wake-on-LAN non configurato per questo dispositivo."
            )

        state = current_states().get(mac, {})
        return await query.edit_message_text(
            "CONFERMA ACCENSIONE DISPOSITIVO\n\n"
            f"Dispositivo: {display_name(mac, state)}\n"
            f"MAC: {mac}\n\n"
            "Il comando Wake-on-LAN verrà inviato tramite il FRITZ!Box.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("CONFERMA ACCENSIONE", callback_data=f"wake|{mac}")],
                    [InlineKeyboardButton("ANNULLA", callback_data=f"device|{mac}")],
                ]
            ),
        )

    if action == "wake":
        wol = wol_devices().get(mac)
        if not wol or not wol.get("enabled"):
            return await query.edit_message_text(
                "Wake-on-LAN non configurato per questo dispositivo."
            )

        state = current_states().get(mac, {})
        nickname = wol.get("nickname") or display_name(mac, state)

        ip = str(state.get("ip", "none"))
        if ip in {"", "none", "unknown"}:
            return await query.edit_message_text(
                "NETWORK SENTINEL — WAKE-ON-LAN NON DISPONIBILE\n\n"
                f"Dispositivo: {nickname}\n"
                "IPv4 non disponibile."
            )

        if host_reachable(ip):
            return await query.edit_message_text(
                "NETWORK SENTINEL — DISPOSITIVO GIÀ ONLINE\n\n"
                f"Dispositivo: {nickname}\n"
                f"IP: {ip}\n"
                "Verifica effettuata tramite ping.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("TORNA AL DISPOSITIVO", callback_data=f"device|{mac}")]]
                ),
            )

        try:
            result = request_fritzbox_wake(mac)
        except Exception as exc:
            return await query.edit_message_text(
                "NETWORK SENTINEL — ERRORE WAKE-ON-LAN\n\n"
                f"Dispositivo: {nickname}\n"
                f"Errore: {exc}"
            )

        await query.edit_message_text(
            "NETWORK SENTINEL — COMANDO DI ACCENSIONE INVIATO\n\n"
            f"Dispositivo: {nickname}\n"
            f"MAC: {mac}\n"
            "Il FRITZ!Box ha ricevuto la richiesta Wake-on-LAN.\n"
            "Verifica dell'accensione in corso.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("TORNA AL MENU", callback_data="menu|home")]]
            ),
        )
        context.application.create_task(
            verify_wake(context, ALLOWED_CHAT_ID, mac, nickname, ip)
        )
        return

    if action == "emodeask":
        target = value
        label = "ATTIVAZIONE" if target == "on" else "DISATTIVAZIONE"
        return await query.edit_message_text(
            f"CONFERMA {label} MODALITÀ EMERGENZA\n\n"
            "Questa operazione modifica l'accesso Internet di più dispositivi.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("CONFERMA", callback_data=f"emode|{target}")],
                    [InlineKeyboardButton("ANNULLA", callback_data="menu|mode")],
                ]
            ),
        )

    if action == "emode":
        if value == "on":
            states = current_states()
            snapshot = {}
            errors = []
            for dmac, state in states.items():
                ip = str(state.get("ip", "none"))
                if ip in {"", "none", "unknown"}:
                    continue
                try:
                    current = wan_status(ip)["blocked"]
                    snapshot[dmac] = {"ip": ip, "blocked": current}
                    if current:
                        set_wan(ip, False)
                except Exception as exc:
                    errors.append(f"{dmac}: {exc}")

            save_json(
                EMERGENCY_SNAPSHOT_FILE,
                {
                    "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "devices": snapshot,
                },
            )
            save_json(
                SYSTEM_MODE_FILE,
                {
                    "mode": "emergency",
                    "changed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                },
            )
            return await query.edit_message_text(
                "NETWORK SENTINEL — MODALITÀ EMERGENZA ATTIVA\n\n"
                f"Dispositivi verificati: {len(snapshot)}\n"
                f"Errori: {len(errors)}\n"
                "Controlli e raccolta dati restano attivi; le notifiche dei nuovi dispositivi sono sospese.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("TORNA AL MENU", callback_data="menu|home")]]
                ),
            )

        return await query.edit_message_text(
            "RIPRISTINO MODALITÀ NORMALE\n\n"
            "Scegli come gestire i blocchi precedenti.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("RIPRISTINA BLOCCHI PRECEDENTI", callback_data="emoderestore|snapshot")],
                    [InlineKeyboardButton("LASCIA TUTTO CONSENTITO", callback_data="emoderestore|open")],
                    [InlineKeyboardButton("ANNULLA", callback_data="menu|mode")],
                ]
            ),
        )

    if action == "emoderestore":
        errors = []
        restored = 0
        if value == "snapshot":
            snapshot = load_json(EMERGENCY_SNAPSHOT_FILE, {}).get("devices", {})
            for dmac, details in snapshot.items():
                try:
                    set_wan(details["ip"], bool(details.get("blocked")))
                    restored += 1
                except Exception as exc:
                    errors.append(f"{dmac}: {exc}")

        save_json(
            SYSTEM_MODE_FILE,
            {
                "mode": "normal",
                "changed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            },
        )
        return await query.edit_message_text(
            "NETWORK SENTINEL — MODALITÀ NORMALE RIPRISTINATA\n\n"
            f"Stati ripristinati: {restored}\n"
            f"Errori: {len(errors)}",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("TORNA AL MENU", callback_data="menu|home")]]
            ),
        )


async def text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)

    pending = load_json(PENDING_INPUT_FILE, {})
    if not pending or pending.get("chat_id") != ALLOWED_CHAT_ID:
        return

    nickname = update.message.text.strip()
    if not nickname:
        return

    mac = normalize_mac(pending.get("mac"))
    action = pending.get("action")
    try:
        if action == "regname":
            sentinel_api(
                "POST",
                f"/api/v1/devices/{mac}/register",
                {"nickname": nickname, "category": "other", "service_controls": []},
            )
        else:
            sentinel_api("POST", f"/api/v1/devices/{mac}/rename", {"nickname": nickname})
    except Exception as exc:
        return await update.message.reply_text(f"Operazione non completata: {exc}")

    save_json(PENDING_INPUT_FILE, {})
    await update.message.reply_text(f"Nome assegnato: {nickname}\nMAC: {mac}")
    if action == "regname":
        await ask_internet_after_registration(update.message, mac)




def format_human_datetime(value):
    if not value:
        return ""

    try:
        parsed = datetime.fromisoformat(str(value))
        return parsed.astimezone().strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return str(value)


def recovery_flag():
    data = load_json(RECOVERY_FLAG_FILE, {})
    return data if isinstance(data, dict) else {}


def write_recovery_flag(details):
    payload = {
        "active": True,
        "source": "sentinel_notifier",
        "updated_at": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        **details,
    }
    save_json(RECOVERY_FLAG_FILE, payload)
    return payload


def detect_general_recovery():
    existing = recovery_flag()
    if existing.get("active") is True:
        return existing

    monitor_state = load_json(SERVICE_MONITOR_STATE_FILE, {})
    if not isinstance(monitor_state, dict):
        return {}

    last_cycle_at = monitor_state.get("last_cycle_at")
    if not last_cycle_at:
        return {}

    try:
        previous = datetime.fromisoformat(str(last_cycle_at))
        current = datetime.now().astimezone()
        gap_seconds = int((current - previous).total_seconds())
    except Exception:
        return {}

    if gap_seconds < OUTAGE_GAP_SECONDS:
        return {}

    return write_recovery_flag(
        {
            "reason": "monitoring_gap",
            "last_cycle_at": str(last_cycle_at),
            "detected_at": current.isoformat(timespec="seconds"),
            "estimated_gap_seconds": gap_seconds,
        }
    )



def firebase_ready():
    if firebase_admin._apps:
        return True

    credentials_path = Path(FIREBASE_CREDENTIALS)
    if not credentials_path.exists():
        print(
            "Firebase non inizializzato: file credenziali assente "
            f"({credentials_path})"
        )
        return False

    try:
        firebase_admin.initialize_app(
            credentials.Certificate(str(credentials_path))
        )
        print("Firebase Admin SDK inizializzato")
        return True
    except Exception as exc:
        print(f"Firebase Admin SDK non inizializzato: {exc}")
        return False


def load_fcm_tokens():
    data = load_json(FCM_TOKENS_FILE, {"tokens": {}})
    tokens = data.get("tokens", {}) if isinstance(data, dict) else {}
    if not isinstance(tokens, dict):
        return {}

    return {
        token: details
        for token, details in tokens.items()
        if token
        and isinstance(details, dict)
        and details.get("enabled", True)
    }


def remove_fcm_tokens(tokens_to_remove):
    if not tokens_to_remove:
        return

    data = load_json(FCM_TOKENS_FILE, {"tokens": {}})
    tokens = data.get("tokens", {}) if isinstance(data, dict) else {}
    if not isinstance(tokens, dict):
        return

    changed = False
    for token in tokens_to_remove:
        if token in tokens:
            tokens.pop(token, None)
            changed = True

    if changed:
        save_json(FCM_TOKENS_FILE, {"tokens": tokens})


def send_push_notification(title, body, event_data):
    if not firebase_ready():
        return {
            "sent": 0,
            "failed": 0,
            "removed": 0,
        }

    tokens = load_fcm_tokens()
    if not tokens:
        print("Push non inviato: nessun telefono FCM registrato")
        return {
            "sent": 0,
            "failed": 0,
            "removed": 0,
        }

    sent = 0
    failed = 0
    invalid_tokens = []

    for token in tokens:
        try:
            messaging.send(
                messaging.Message(
                    token=token,
                    notification=messaging.Notification(
                        title=title,
                        body=body,
                    ),
                    data={
                        key: str(value)
                        for key, value in event_data.items()
                        if value is not None
                    },
                    android=messaging.AndroidConfig(
                        priority="high",
                        notification=messaging.AndroidNotification(
                            channel_id="network_sentinel_alerts",
                            sound="default",
                            default_sound=True,
                            visibility="public",
                        ),
                    ),
                )
            )
            sent += 1
        except Exception as exc:
            failed += 1
            class_name = exc.__class__.__name__
            message = str(exc)
            print(
                "Errore invio FCM "
                f"({class_name}): {message}"
            )

            if (
                class_name in {
                    "UnregisteredError",
                    "SenderIdMismatchError",
                }
                or "registration-token-not-registered" in message
                or "Requested entity was not found" in message
            ):
                invalid_tokens.append(token)

    remove_fcm_tokens(invalid_tokens)

    print(
        "Push FCM completato: "
        f"inviati={sent}, errori={failed}, "
        f"token_rimossi={len(invalid_tokens)}"
    )

    return {
        "sent": sent,
        "failed": failed,
        "removed": len(invalid_tokens),
    }



def load_state_notification_config():
    """
    Tutti i dispositivi registrati hanno le notifiche abilitate di default.
    Il file state_notifications.json conserva soltanto le eccezioni scelte
    dall'utente e resta compatibile con la configurazione precedente.
    """
    authorized = authorized_dict()
    raw = load_json(STATE_NOTIFY_CONFIG_FILE, {"devices": {}})
    explicit = raw.get("devices", {}) if isinstance(raw, dict) else {}
    if not isinstance(explicit, dict):
        explicit = {}

    result = {}
    for mac, details in authorized.items():
        mac = normalize_mac(mac)
        if not mac:
            continue

        if not isinstance(details, dict):
            details = {}

        override = explicit.get(mac, {})
        if not isinstance(override, dict):
            override = {}

        result[mac] = {
            "nickname": str(
                details.get("nickname")
                or override.get("nickname")
                or ""
            ).strip(),
            "enabled": bool(override.get("enabled", True)),
        }

    return result


def current_reachability_states():
    data = load_json(REACHABILITY_FILE, {"devices": {}})
    devices = data.get("devices", {}) if isinstance(data, dict) else {}
    result = {}

    if not isinstance(devices, dict):
        return result

    for mac, details in devices.items():
        mac = normalize_mac(mac)
        if not mac or not isinstance(details, dict):
            continue
        result[mac] = details

    return result


async def state_change_notifier(context: ContextTypes.DEFAULT_TYPE):
    configured = load_state_notification_config()
    if not configured:
        return

    states = current_reachability_states()
    recovery = detect_general_recovery()
    recovery_active = recovery.get("active") is True
    cache = load_json(STATE_CACHE_FILE, {})
    if not isinstance(cache, dict):
        cache = {}

    changed = False

    for mac, settings in configured.items():
        device = states.get(mac)
        if device is None:
            continue

        current_online = bool(device.get("ping_reachable"))
        previous = cache.get(mac)

        if previous is None:
            cache[mac] = current_online
            changed = True
            continue

        if bool(previous) == current_online:
            continue

        cache[mac] = current_online
        changed = True

        nickname = (
            settings["nickname"]
            or str(device.get("name") or "").strip()
            or mac
        )
        ip = str(device.get("ip") or "none")
        checked_at = str(device.get("checked_at") or "")
        previous_state = "ONLINE" if bool(previous) else "OFFLINE"
        state_word = "ONLINE" if current_online else "OFFLINE"
        action_word = (
            "è tornato raggiungibile"
            if current_online
            else "non è più raggiungibile"
        )
        icon = "✅" if current_online else "🔴"

        channels_requested = []
        telegram_status = "not_requested"
        telegram_error = None
        fcm_status = "not_requested"
        fcm_error = None

        telegram_allowed = channel_enabled("telegram", "devices")
        fcm_allowed = channel_enabled("fcm", "devices")

        if settings["enabled"] and not recovery_active:
            if telegram_allowed:
                channels_requested.append("telegram")
            if fcm_allowed:
                channels_requested.append("fcm")

            telegram_text = (
                f"NETWORK SENTINEL — {icon} {state_word}\n\n"
                f"{nickname} {action_word} tramite ping.\n\n"
                f"IP: {ip}\n"
                f"MAC: {mac}"
            )
            if checked_at:
                telegram_text += (
                    f"\nVerifica: "
                    f"{format_human_datetime(checked_at)}"
                )

            push_title = f"Network Sentinel — {state_word}"
            push_body = (
                f"{nickname} è online"
                if current_online
                else f"{nickname} è offline"
            )

            if telegram_allowed:
                try:
                    await context.bot.send_message(
                        chat_id=ALLOWED_CHAT_ID,
                        text=telegram_text,
                    )
                    telegram_status = "sent"
                except Exception as exc:
                    telegram_status = "failed"
                    telegram_error = str(exc)
                    print(f"Errore invio Telegram cambio stato: {exc}")
            else:
                telegram_status = "disabled"

            if fcm_allowed:
                try:
                    push_result = await asyncio.to_thread(
                    send_push_notification,
                    push_title,
                    push_body,
                    {
                        "event": "device_state_changed",
                        "mac": mac,
                        "ip": ip,
                        "name": nickname,
                        "online": str(current_online).lower(),
                        "final_status": state_word,
                        "checked_at": checked_at,
                    },
                    )
                    if push_result.get("sent", 0) > 0:
                        fcm_status = "sent"
                    elif push_result.get("failed", 0) > 0:
                        fcm_status = "failed"
                        fcm_error = (
                            f"{push_result.get('failed', 0)} invii falliti"
                        )
                    else:
                        fcm_status = "no_recipients"
                except Exception as exc:
                    fcm_status = "failed"
                    fcm_error = str(exc)
                    print(f"Errore invio push cambio stato: {exc}")
            else:
                fcm_status = "disabled"

        if settings["enabled"] and recovery_active:
            telegram_status = "suppressed_recovery"
            fcm_status = "suppressed_recovery"

        EVENT_STORE.record(
            event_type="device.state_changed",
            severity="INFO",
            source="reachability",
            occurred_at=checked_at or None,
            entity_type="device",
            entity_id=mac,
            entity_name=nickname,
            previous_state=previous_state,
            new_state=state_word,
            lifecycle_status="instant",
            correlation_key=f"device:{mac}",
            notification_policy=(
                "suppressed_by_recovery"
                if recovery_active
                else "simple"
            ),
            channels_requested=channels_requested,
            telegram_status=telegram_status,
            telegram_error=telegram_error,
            fcm_status=fcm_status,
            fcm_error=fcm_error,
            details={
                "ip": ip,
                "ping_reachable": current_online,
                "notifications_enabled": settings["enabled"],
                "suppressed_by_recovery": recovery_active,
                "recovery": recovery if recovery_active else {},
                "checked_at": checked_at,
                "checked_at_human": format_human_datetime(checked_at),
            },
        )

    if changed:
        save_json(STATE_CACHE_FILE, cache)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN mancante")
    if not ALLOWED_CHAT_ID:
        raise RuntimeError("TELEGRAM_CHAT_ID mancante")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not SYSTEM_MODE_FILE.exists():
        save_json(SYSTEM_MODE_FILE, {"mode": "normal", "changed_at": None})

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_input))
    # V2 Alpha3: Event Monitor e' l'unica autorita' per apertura/chiusura
    # e notifiche autonome di device.discovered. Il bot espone soltanto
    # azioni interattive via Sentinel API; non polla il pending per notificare.

    EVENT_STORE.record(
        event_type="service.started",
        severity="INFO",
        source="sentinel_notifier",
        entity_type="service",
        entity_id="sentinel-telegram-bot",
        entity_name="Sentinel Notifier",
        new_state="RUNNING",
        lifecycle_status="instant",
        notification_policy="silent",
        details={"version": "5.1.0-alpha1"},
    )
    print(
        "Sentinel Notifier v5.1.0-alpha1 avviato - "
        "comandi Telegram + FCM interattivo; notifiche operative centralizzate"
    )
    app.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
