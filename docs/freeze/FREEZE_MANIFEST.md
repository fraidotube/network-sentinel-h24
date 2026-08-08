# NETWORK SENTINEL — FREEZE MANIFEST

Data: 2026-08-08
Stato: CORE FREEZE CANDIDATE

## Version matrix
- App Android: 1.0.0+84
- Sentinel API: 6.26-alpha1
- Event Monitor: 1.18.0
- FRITZ Collector: 4.8.0
- Telegram Bot: 4.8.0
- Reachability: 1.0.1
- Kuma Bridge: 1.3.0
- Maintenance API: 1.0.0
- Telegraf: 1.36
- InfluxDB: 2
- Uptime Kuma: 1
- Grafana: latest

## Origine dei sorgenti inclusi
- App Alpha84: archivio Alpha84 generato e testato dall'utente.
- API v6.26: ultimo bugfix API generato e installato/testato.
- Event Monitor v1.18.0: file completi da Alpha82; invariato dopo Alpha82.
- FRITZ Collector v4.8.0: file corrente dal macroblocco versione autorevole.
- Telegram Bot v4.8.0: sorgente da Container_stamani; componente invariato.
- Reachability v1.0.1: sorgente da Container_stamani; componente invariato.
- Kuma Bridge v1.3.0: sorgente da Container_stamani; componente invariato.
- Maintenance: sorgenti da Container_stamani; runtime corrente espone v1.0.0.
- Telegraf config: copia di riferimento da Container_stamani.

## IMPORTANTE: Compose corrente
Il file `docker-compose.env.yml` NON è incluso in questo archivio come fonte canonica,
perché la copia disponibile localmente precede gli ultimi cambi tag API/Collector.
La fonte autorevole è esclusivamente:
`/share/Container/network-sentinel-config/docker-compose.env.yml`
sul NAS.

Usare `freeze-export-nas.sh` incluso per acquisire la copia reale corrente.

## Esclusioni intenzionali
NON inclusi:
- assets Flutter;
- sentinel.env reale;
- .env reali;
- API key/token/password;
- Firebase service account;
- Healthchecks key;
- database/event store runtime;
- network_topology.json e altri state file runtime;
- InfluxDB data;
- Kuma database;
- Grafana data;
- backup persistenti.

Questi dati restano sotto le procedure di backup runtime già esistenti.

## Regola
Non sostituire una sorgente corrente sul NAS con un file di questo pacchetto
senza prima verificare versione e checksum. Questo archivio è un handoff/source snapshot,
non uno script di deploy.
