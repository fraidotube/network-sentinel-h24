import json
import os
import time
from datetime import datetime
from pathlib import Path

from fritzconnection import FritzConnection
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
PENDING_FILE = DATA_DIR / "pending_devices.json"
NOTIFIED_FILE = DATA_DIR / "telegram_notified.json"
PENDING_INPUT_FILE = DATA_DIR / "pending_input.json"
STATE_DEVICES_FILE = DATA_DIR / "device_states.json"
STATE_NOTIFY_CONFIG_FILE = DATA_DIR / "state_notifications.json"
STATE_CACHE_FILE = DATA_DIR / "state_notification_cache.json"
SYSTEM_MODE_FILE = DATA_DIR / "system_mode.json"
EMERGENCY_SNAPSHOT_FILE = DATA_DIR / "emergency_snapshot.json"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED_CHAT_ID = int(os.getenv("TELEGRAM_CHAT_ID", "0"))

FRITZ_ADDRESS = os.getenv("FRITZ_ADDRESS", "192.168.10.1").strip()
FRITZ_USER = os.getenv("FRITZ_USER", "").strip()
FRITZ_PASSWORD = os.getenv("FRITZ_PASSWORD", "").strip()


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


def pending_devices():
    rows = load_json(PENDING_FILE, [])
    return {
        normalize_mac(row.get("mac")): row
        for row in rows
        if isinstance(row, dict) and row.get("mac")
    }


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


def save_authorized(items):
    save_json(
        AUTHORIZED_FILE,
        {
            "authorized_hosts": items,
            "_comment": "Gestito da sentinel-telegram-bot v4",
        },
    )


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


def main_menu_keyboard():
    mode_label = (
        "MODALITÀ EMERGENZA: ATTIVA"
        if emergency_active()
        else "MODALITÀ SISTEMA"
    )
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("DISPOSITIVI REGISTRATI", callback_data="menu|registered")],
            [InlineKeyboardButton("DISPOSITIVI SCONOSCIUTI", callback_data="menu|unknown")],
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


def device_button(mac, state):
    return InlineKeyboardButton(
        display_name(mac, state),
        callback_data=f"device|{mac}",
    )


async def show_device_list(query, category):
    states = current_states()
    auth = authorized_dict()

    if category == "registered":
        macs = sorted(auth, key=lambda m: display_name(m, states.get(m)).lower())
        title = "DISPOSITIVI REGISTRATI"
    elif category == "unknown":
        macs = sorted(
            [m for m in states if m not in auth],
            key=lambda m: display_name(m, states.get(m)).lower(),
        )
        title = "DISPOSITIVI SCONOSCIUTI"
    elif category == "online":
        macs = sorted(
            [m for m, s in states.items() if bool(s.get("active"))],
            key=lambda m: display_name(m, states.get(m)).lower(),
        )
        title = "DISPOSITIVI ONLINE"
    else:
        macs = sorted(states, key=lambda m: display_name(m, states.get(m)).lower())
        title = "GESTIONE ACCESSO INTERNET"

    rows = [[device_button(mac, states.get(mac, {}))] for mac in macs]
    rows.append([InlineKeyboardButton("INDIETRO", callback_data="menu|home")])

    await query.edit_message_text(
        f"NETWORK SENTINEL — {title}\n\nTotale: {len(macs)}",
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def show_device_card(query, mac):
    states = current_states()
    auth = authorized_dict()
    state = states.get(mac, {})
    registered = mac in auth
    nickname = auth.get(mac, {}).get("nickname", "")
    ip = str(state.get("ip", "none"))
    active = bool(state.get("active"))
    interface = state.get("interface", "unknown")

    internet_text = "non verificabile"
    blocked = None
    if ip not in {"", "none", "unknown"}:
        try:
            blocked = wan_status(ip)["blocked"]
            internet_text = "bloccato" if blocked else "consentito"
        except Exception as exc:
            internet_text = f"errore verifica: {exc}"

    text = (
        "NETWORK SENTINEL — DISPOSITIVO\n\n"
        f"Nome: {display_name(mac, state)}\n"
        f"Nome FRITZ!Box: {state.get('hostname', 'unknown')}\n"
        f"Nickname: {nickname or 'non assegnato'}\n"
        f"IP: {ip}\n"
        f"MAC: {mac}\n"
        f"Collegamento: {interface}\n"
        f"Stato: {'online' if active else 'offline'}\n"
        f"Registrazione: {'registrato' if registered else 'sconosciuto'}\n"
        f"Accesso Internet: {internet_text}"
    )

    rows = []
    if registered:
        rows.append([InlineKeyboardButton("RINOMINA", callback_data=f"rename|{mac}")])
        rows.append([InlineKeyboardButton("RIMUOVI DAI REGISTRATI", callback_data=f"removeask|{mac}")])
    else:
        rows.append([InlineKeyboardButton("REGISTRA", callback_data=f"register|{mac}")])
        rows.append([InlineKeyboardButton("REGISTRA E ASSEGNA NOME", callback_data=f"regname|{mac}")])

    if ip not in {"", "none", "unknown"}:
        if blocked:
            rows.append([InlineKeyboardButton("RIPRISTINA ACCESSO INTERNET", callback_data=f"unblockask|{mac}")])
        else:
            rows.append([InlineKeyboardButton("BLOCCA ACCESSO INTERNET", callback_data=f"blockask|{mac}")])

    rows.append([InlineKeyboardButton("INDIETRO AL MENU", callback_data="menu|home")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows))


async def send_new_device(chat_id, context, dev):
    if emergency_active():
        return

    mac = normalize_mac(dev["mac"])
    text = (
        "NETWORK SENTINEL — NUOVO DISPOSITIVO\n\n"
        f"Nome rilevato: {dev.get('hostname', 'unknown')}\n"
        f"IP: {dev.get('ip', 'none')}\n"
        f"MAC: {mac}\n"
        f"Collegamento: {dev.get('interface', 'unknown')}"
    )
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("REGISTRA DISPOSITIVO", callback_data=f"register|{mac}")],
            [InlineKeyboardButton("REGISTRA E ASSEGNA NOME", callback_data=f"regname|{mac}")],
            [InlineKeyboardButton("LASCIA SCONOSCIUTO", callback_data=f"ignore|{mac}")],
        ]
    )
    await context.bot.send_message(chat_id=chat_id, text=text, reply_markup=keyboard)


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
        if value in {"registered", "unknown", "online", "internet"}:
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
        await query.edit_message_reply_markup(reply_markup=None)
        return await query.message.reply_text(f"Dispositivo lasciato sconosciuto: {mac}")

    if action == "register":
        items = authorized_dict()
        state = current_states().get(mac, {})
        items[mac] = {
            "nickname": str(state.get("hostname", "")).strip(),
            "registered_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        save_authorized(items)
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
        items = authorized_dict()
        items.pop(mac, None)
        save_authorized(items)
        # Rende nuovamente notificabile il MAC.
        notified = set(load_json(NOTIFIED_FILE, []))
        if mac in notified:
            notified.remove(mac)
            save_json(NOTIFIED_FILE, sorted(notified))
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
    items = authorized_dict()
    existing = items.get(mac, {})

    items[mac] = {
        "nickname": nickname,
        "registered_at": existing.get("registered_at")
        or datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    save_authorized(items)
    save_json(PENDING_INPUT_FILE, {})

    await update.message.reply_text(
        f"Nome assegnato: {nickname}\nMAC: {mac}"
    )
    if action == "regname":
        await ask_internet_after_registration(update.message, mac)


def load_state_notification_config():
    data = load_json(STATE_NOTIFY_CONFIG_FILE, {"devices": {}})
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
        }
    return result


async def state_change_notifier(context: ContextTypes.DEFAULT_TYPE):
    configured = load_state_notification_config()
    if not configured:
        return

    states = current_states()
    cache = load_json(STATE_CACHE_FILE, {})
    if not isinstance(cache, dict):
        cache = {}

    changed = False
    for mac, settings in configured.items():
        if not settings["enabled"]:
            continue
        device = states.get(mac)
        if device is None:
            continue

        current_active = bool(device.get("active"))
        previous = cache.get(mac)
        if previous is None:
            cache[mac] = current_active
            changed = True
            continue

        if bool(previous) == current_active:
            continue

        nickname = settings["nickname"] or display_name(mac, device)
        state_word = "online" if current_active else "offline"
        action_word = "acceso" if current_active else "spento"
        await context.bot.send_message(
            chat_id=ALLOWED_CHAT_ID,
            text=(
                "NETWORK SENTINEL — CAMBIO STATO\n\n"
                f"{nickname} è stato {action_word} ed è ora {state_word}.\n\n"
                f"IP: {device.get('ip', 'none')}\n"
                f"MAC: {mac}"
            ),
        )
        cache[mac] = current_active
        changed = True

    if changed:
        save_json(STATE_CACHE_FILE, cache)


async def unknown_notifier(context: ContextTypes.DEFAULT_TYPE):
    if emergency_active():
        return

    devices = load_json(PENDING_FILE, [])
    notified = set(load_json(NOTIFIED_FILE, []))
    auth = set(authorized_dict())
    changed = False

    for dev in devices:
        mac = normalize_mac(dev.get("mac"))
        if not mac or mac in auth or mac in notified:
            continue
        await send_new_device(ALLOWED_CHAT_ID, context, dev)
        notified.add(mac)
        changed = True

    if changed:
        save_json(NOTIFIED_FILE, sorted(notified))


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
    app.job_queue.run_repeating(unknown_notifier, interval=15, first=5)
    app.job_queue.run_repeating(state_change_notifier, interval=15, first=8)

    print("Sentinel Telegram Bot v4.0 avviato")
    app.run_polling(drop_pending_updates=False)


if __name__ == "__main__":
    main()
