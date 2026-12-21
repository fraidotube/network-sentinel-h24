# Network Sentinel H24

Network Sentinel H24 è il sistema di monitoraggio e gestione della rete sviluppato nel progetto omonimo.

## Stato del repository

La V1 finale e' congelata al tag `v1.0.0` e al commit `f702b73`. Il branch `develop/v2` contiene la baseline V2 recuperata dalla produzione e la baseline Android `2.0.0+94`; le modifiche locali non sono ancora una release. Leggere [AGENTS.md](AGENTS.md) e il [contesto del progetto](docs/PROJECT_CONTEXT.md) prima di intervenire. Versioni runtime, provenienza e limiti della riproducibilita' sono in [PRODUCTION_BASELINE](docs/PRODUCTION_BASELINE.md) e [BASELINE_GAPS](docs/BASELINE_GAPS.md).

## Freeze storico dell'8 agosto 2026

Data freeze: 08/08/2026

### Core
- Sentinel API: 6.26-alpha1
- Event Monitor: 1.18.0
- FRITZ Collector: 4.8.0
- Telegram Bot: 4.8.0
- Reachability: 1.0.1
- Kuma Bridge: 1.3.0
- Maintenance: 1.0.0

### App
- Android: 1.0.0+90
- WireGuard manuale e automatico verificati
- Fast access probe verificato
- Core e feature set app congelati

## Struttura repository

- `app/` — sorgenti Flutter/Android
- `services/` — servizi backend/core congelati
- `config/` — Compose e configurazioni template
- `docs/freeze/` — baseline e documenti di freeze
- `docs/handoff/` — documentazione per il passaggio al Web Panel

## Regola architetturale

Event Monitor resta l'unica autorità per correlation, severity, lifecycle e notifiche autonome.

Il Web Panel, implementato dopo questo freeze, resta un management layer. La V1 finale del 9 agosto include API 6.27-alpha1, Maintenance 1.1.1 e Web Panel 0.15.0-rc1; vedere [freeze finale](docs/freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md). La produzione V2 osservata a dicembre ha versioni successive, documentate separatamente.

## Sicurezza

Il repository non deve contenere:
- sentinel.env reale
- API key/token/password
- profili WireGuard reali
- private key/PSK
- Firebase private credentials
- database/runtime data
