# NETWORK SENTINEL H24 — GIT PRIVATE RELEASE MANIFEST

Release congelata: 2026-08-08

## Versioni autorevoli
- App Android: 1.0.0+90
- Sentinel API: 6.26-alpha1
- Event Monitor: 1.18.0
- FRITZ Collector: 4.8.0
- Telegram Bot: 4.8.0
- Reachability: 1.0.1
- Kuma Bridge: 1.3.0
- Maintenance: 1.0.0
- Telegraf: 1.36
- Uptime Kuma: 1
- InfluxDB: 2
- Grafana: latest

## APK release verificato
- file locale: build/app/outputs/flutter-apk/app-release.apk
- SHA256: E81051137696A8D051E34FE0063400CA6AE67C6A1BC444BDC95367AA5516DB8B
- size: 76154905 byte

## File da versionare nel Git privato
- sorgenti core congelati;
- sorgenti app Alpha90;
- Dockerfile;
- requirements;
- compose corrente REALE dal NAS;
- file `.env.example` NON segreti;
- configurazioni template;
- README/documentazione;
- baseline freeze;
- manifest freeze;
- handoff kit;
- eventuali script di backup/preflight già parte del progetto.

## NON versionare
- `sentinel.env`
- `.env`
- file con credenziali reali
- Firebase service account/private credentials
- API key/token/password
- WireGuard `.conf` reale
- WireGuard private key/PSK
- database runtime
- InfluxDB data
- Grafana data
- Uptime Kuma DB
- log
- backup runtime
- build Flutter
- `.dart_tool`
- cache IDE
- file temporanei

## Compose
Il file canonico da committare deve essere la copia REALE presente sul NAS:
`/share/Container/network-sentinel-config/docker-compose.env.yml`

Non usare copie vecchie provenienti da pacchetti precedenti.

## Assets
Per regola del progetto, questo kit NON contiene assets.
Se gli assets sono già tracciati nel repository privato, non vanno modificati.
Non aggiungere/rimuovere assets durante il freeze senza richiesta esplicita.
