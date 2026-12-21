# Changelog

## V2 - 21/12/2026

### Security Collector 1.1.0-alpha2
- Correzione URLhaus con Auth-Key da `SECURITY_URLHAUS_AUTH_KEY`, conservazione dell'ultimo feed valido, timestamp del successo e stato di obsolescenza espliciti.
- Ricreato esclusivamente `sentinel-security-collector`; download autenticato riuscito, 563 domini, feed `ok` e non obsoleto.
- API `/api/v1/security/summary` HTTP 200; campi precedenti conservati e nuovi campi disponibili. Container stabile (`restart=0`), nessun errore di refresh e nessun altro servizio ricreato.

### Sentinel API 7.1-alpha2
- Centralizzata la versione applicativa in `services/sentinel-api/VERSION` e distribuita ricreando solo `sentinel-api`.
- OpenAPI, `/health` e `core-readiness` espongono `7.1-alpha2`; payload consumati da Android e Web Panel verificati compatibili.
- Container stabile (`restart=0`), tutti i servizi essenziali `up`, attenzione attiva assente; altri container invariati.

### Event Monitor 2.0.0-alpha3
- Deploy del solo Event Monitor completato e validato per quattro cicli consecutivi; API operativa, kuma:8 UP e nessun nuovo incidente di servizio o evento RESTORED attribuibile al monitor.
- Backup SQLite online verificato integro prima del deploy. #3085 e #3126 sono rimasti invariati.
- La durata `175848` secondi registrata da Alpha2 per #3085 resta storicamente non attendibile: la continuità DOWN non è dimostrata e il record non è stato alterato.

## V1 Frozen — 08/08/2026

### Core
- Core Network Sentinel congelato e verificato.
- API 6.26-alpha1.
- Event Monitor 1.18.0.
- Collector FRITZ 4.8.0.
- Reachability 1.0.1.
- Kuma Bridge 1.3.0.
- Maintenance 1.0.0.

### App
- Alpha90 / 1.0.0+90.
- WireGuard manuale.
- WireGuard automatico fuori LAN.
- Fast probe `/health`.
- Lifecycle VPN auto-managed.
- Header definitivo.
- Home cleanup.
- Build APK release completata e verificata.

### Freeze
- CORE FROZEN.
- APP FEATURE FROZEN.
- Prossimo sviluppo: Web Panel amministrativo.
