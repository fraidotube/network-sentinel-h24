# Installazione V2 da repository

Questa procedura descrive il template pubblicabile `config/docker-compose.v2.example.yml`. Non e' una copia del Compose operativo NAS e non contiene configurazioni o dati di produzione. La configurazione renderizzata puo' contenere secret: non salvarla nel repository, nei log o in artefatti pubblici.

## Prerequisiti

- Host Linux con Docker Engine e plugin Docker Compose v2; Git e accesso ai build context del repository.
- Tre percorsi POSIX assoluti, distinti e persistenti: `SENTINEL_REPO_ROOT` (checkout), `SENTINEL_HOST_ROOT` (dati runtime) e `SENTINEL_CONFIG_ROOT` (configurazione privata). Il template li usa per i mount; Maintenance riceve gli stessi percorsi e i backup non dipendono da `/share/Container`.
- Per Security Sensor: host Linux, interfaccia di cattura dedicata alimentata da SPAN, rete host e capability previste nel Compose. Creare la directory EVE dedicata prima dell'avvio; verificare UID/GID delle immagini prima di assegnare permessi mirati. Il file EVE storico non e' un input di bootstrap.
- Provisioning separato per Firebase service account, certificati TLS se TLS e' abilitato, credenziali API/FRITZ/Kuma/Telegram/SNMP/URLhaus e token InfluxDB. Nessun valore reale appartiene al repository.

## Configurazione locale

1. Clonare il branch desiderato e impostare `SENTINEL_REPO_ROOT` sul percorso assoluto del checkout. Non eseguire il Compose da una copia spostata fuori da `config/`: i build context sono relativi al file Compose.
2. Creare `SENTINEL_CONFIG_ROOT/config/history` con accesso ristretto e copiare `config/sentinel-v2.env.example` in `SENTINEL_CONFIG_ROOT/config/sentinel.env`. Usare questo esempio V2; `config/sentinel.env.example` e `config/sentinel-root.env.example` sono artefatti storici V1 e non vanno usati per una nuova installazione. Impostare almeno i tre percorsi, `DATA_DIR=/data`, hostname, host SNMP e switch, interfaccia SPAN e valori richiesti dai servizi. Sostituire `WEB_TLS_HOSTS=localhost` con i nomi/IP effettivamente usati dai client. Proteggere il file con permessi equivalenti a `0600`.
3. Creare le directory dati richieste e copiare `config/telegraf/telegraf.conf.env` in `SENTINEL_HOST_ROOT/sentinel-telegraf/telegraf.conf`; Telegraf espande le variabili fornite dal Compose. Preparare file di regole Suricata e configurazione completa partendo dal volume/config dell'immagine, applicando il frammento EVE in `config/suricata/eve-rotation.example.yml`. La directory `sentinel-security-eve` deve essere dedicata ai nuovi file ruotati e scrivibile solo dal sensore e dal Collector secondo gli UID/GID delle immagini. Non puntare il nuovo ambiente ai dati di un'altra installazione.
4. Verificare l'interpolazione senza avviare servizi:

   ```sh
   docker compose -p sentinel-metrics \
     --env-file "$SENTINEL_CONFIG_ROOT/config/sentinel.env" \
     -f "$SENTINEL_REPO_ROOT/config/docker-compose.v2.example.yml" config --quiet
   ```

5. Dopo aver verificato file, permessi, credenziali, rete di cattura e backup, costruire e avviare deliberatamente:

   ```sh
   docker compose -p sentinel-metrics \
     --env-file "$SENTINEL_CONFIG_ROOT/config/sentinel.env" \
     -f "$SENTINEL_REPO_ROOT/config/docker-compose.v2.example.yml" build
   docker compose -p sentinel-metrics \
     --env-file "$SENTINEL_CONFIG_ROOT/config/sentinel.env" \
     -f "$SENTINEL_REPO_ROOT/config/docker-compose.v2.example.yml" up -d
   ```

   `sentinel-maintenance` monta il socket Docker per operazioni amministrative e richiede protezione e accesso coerenti con tale privilegio. I suoi percorsi di dati/config/repository sono passati esplicitamente; i backup seguono `SENTINEL_HOST_ROOT`.

## Limiti verificati

- Docker CLI/Compose non e' installato nell'ambiente Development Windows corrente. Il parser Compose QNAP ha validato il template con soli placeholder senza avviare servizi; build context, Dockerfile, COPY e dipendenze sono stati verificati staticamente. Non e' stata eseguita una build isolata completa.
- Il Compose NAS effettivo non e' pubblicato. Il template mantiene alcuni tag mobili (`grafana:latest`, `uptime-kuma:1`, `influxdb:2`), quindi non garantisce byte-identical rebuild.
- `config/telegraf/telegraf.conf.env` e' un template, non la configurazione SNMP completa osservata. Suricata richiede il file di configurazione completo e regole che non sono nel repository; `config/suricata/eve-rotation.example.yml` documenta solo il blocco di rotazione EVE.
- Il template Telegraf parametrizza hostname e indirizzi SNMP; OID e credenziali locali restano da verificare/configurare per gli apparati della nuova installazione. Il tag Maintenance `1.1.2` e' aggiornato nel sorgente/template, ma il runtime corrente resta `1.1.1` e non e' stato ricreato.
- L'app Android `2.0.0+94` conserva un endpoint API predefinito storico: configurare il nuovo host nelle Impostazioni dell'app. Il repository V1 congelato conserva esempi con indirizzi LAN; questa procedura non usa quei file e non li modifica.
- Il backup Maintenance non e' un archivio completo di Suricata: non include EVE storico, regole o volumi config/state del sensore. Una strategia separata va verificata prima di una reinstallazione con requisiti di restore Security.
- Firebase, TLS, token/secret, dati InfluxDB, stato Kuma, regole Suricata e dati runtime restano provisioning esterno. Il backup Maintenance conserva configurazioni e service account in archivi privati; non pubblicarli.
- La build Compose completa e l'avvio end-to-end su un host pulito restano da verificare. Il deploy/runtime corrente non sostituisce quel test.
