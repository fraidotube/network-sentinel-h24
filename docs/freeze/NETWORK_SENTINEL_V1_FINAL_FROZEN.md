# NETWORK SENTINEL H24 - V1 FINAL FROZEN

Data freeze finale: 2026-08-09

## Stato
La V1 è dichiarata FINAL FROZEN dopo gate runtime reale, test credenziali end-to-end, verifica integrità backup e creazione snapshot server finale.

## Versioni
- App Android: 1.0.0+90 (Alpha90)
- Sentinel API: 6.27-alpha1
- Event Monitor: 1.18.0
- FRITZ Collector: 4.8.0
- Telegram Bot: 4.8.0
- Reachability: 1.0.1
- Kuma Bridge: 1.3.0
- Maintenance: 1.1.1
- Web Panel: 0.15.0-rc1

## Gate reali finali
- Compose: PASS.
- API health: PASS, 6.27-alpha1.
- Maintenance health: PASS, 1.1.1.
- Web Panel HTTPS health: PASS, 0.15.0-rc1.
- system-status finale: Internet UP, DNS UP, Monitoraggio 6/6 UP, Servizi 8/8 UP.
- Login Web password + TOTP: PASS reale.
- Credenziali mascherate/reveal step-up: PASS reale.
- Aggiornamento controllato credenziale con stesso valore, recreate servizi e verifica: PASS reale.
- Backup: dettaglio con SHA-256 e Integrità Verificata.
- Snapshot server finale creato: `/share/Container/network-sentinel-v1-freeze/V1-SERVER-FREEZE-20260809-132559.tar.gz` con relativo `.sha256`.
- `sentinel.env` reale escluso dallo snapshot; conservato solo il suo SHA-256.

## Invarianti architetturali
- Event Monitor è unica autorità per correlazione, severity, lifecycle e notifiche autonome.
- Reachability è autorità per la raggiungibilità dispositivi.
- Kuma è ausiliario per HTTP/HTTPS, TCP, RTSP e DNS applicativo; nessun Ping Kuma duplicato per i dispositivi.
- App e Web Panel non introducono logica di monitoraggio parallela.
- Dato mancante non equivale a guasto: usare Non verificabile.
- Topologia congelata: SwitchPrincipale porta 4 -> CeccaBox; non assegnare arbitrariamente una porta CeccaBox come endpoint.

## Confine V1
Le chiavi InfluxDB, Sentinel API, Maintenance API e Admin API restano gestite nel `sentinel.env` e non vengono ruotate dal Web Panel V1. Restore automatico completo, backup logico InfluxDB e rotazioni avanzate sono V2.

## Regola dopo freeze
La V1 non viene modificata salvo bug reale verificato o necessità di sicurezza. Nuove feature appartengono alla V2.
