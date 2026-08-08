# Network Sentinel H24

Network Sentinel H24 è il sistema di monitoraggio e gestione della rete sviluppato nel progetto omonimo.

## Baseline congelata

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

Il pannello web futuro sarà esclusivamente un management layer.

## Sicurezza

Il repository non deve contenere:
- sentinel.env reale
- API key/token/password
- profili WireGuard reali
- private key/PSK
- Firebase private credentials
- database/runtime data
