# NETWORK SENTINEL H24 — APP FEATURE FREEZE MANIFEST

Data: 2026-08-08
Stato: APP FEATURE FREEZE CANDIDATE — RUNTIME MATRIX COMPLETATA

## Versione app congelata candidata
- Android app: 1.0.0+90 (Alpha90)

## Core associato
- CORE FROZEN
- Sentinel API: 6.26-alpha1
- Event Monitor: 1.18.0
- FRITZ Collector: 4.8.0
- Telegram Bot: 4.8.0
- Reachability: 1.0.1
- Kuma Bridge: 1.3.0
- Maintenance: 1.0.0

## Matrice WireGuard verificata realmente sul telefono
- Alpha85-r3: import profilo .conf, consenso VPN Android, connect/disconnect manuale, routing reale verso API fuori LAN: PASS
- Alpha86: timeout API fuori LAN -> auto-connect WireGuard -> retry -> Home operativa: PASS
- Alpha87: background/resume PASS; rilevata race sul disconnect in uscita
- Alpha88: fix race uscita; tunnel auto-managed chiuso definitivamente su Back; riapertura app -> auto-connect nuovamente operativo: PASS
- Alpha89: header definitivo con titolo centrato + indicatore VPN: PASS visivo
- Alpha90:
  - fast probe `/health` con timeout 2 s: PASS reale
  - fuori LAN 4G: VPN parte dopo ~2 s e app torna operativa: PASS
  - badge/icona VPN: PASS
  - Quiet Mode/Emergency Mode da header: PASS
  - indicatori compatti in Home: PASS
  - Home cleanup senza card duplicate: PASS

## Semantica finale access layer
- LAN disponibile: nessuna VPN automatica
- Fuori LAN:
  - probe rapido `/health`
  - errore di trasporto
  - auto-connect WireGuard
  - un solo retry
- background: tunnel resta attivo
- Back dalla Panoramica:
  - tunnel auto-managed -> disconnect prima dell'uscita
  - tunnel manuale -> resta attivo
- riapertura app: auto-connect viene riabilitato
- nessun loop
- nessuna auto-disconnessione su transitori background

## Sicurezza
- nessun profilo WireGuard incluso
- nessuna private key
- nessun PSK
- nessun asset
- nessun secret backend
- nessun sentinel.env reale
- nessuna API key

## Regola dopo freeze
L'app non va più modificata salvo:
- bug reali e riproducibili
- fix di sicurezza
- compatibilità Android/Flutter realmente necessaria

Nuove funzioni amministrative devono preferibilmente vivere nel pannello web,
senza riaprire il core o duplicare autorità già congelate.
