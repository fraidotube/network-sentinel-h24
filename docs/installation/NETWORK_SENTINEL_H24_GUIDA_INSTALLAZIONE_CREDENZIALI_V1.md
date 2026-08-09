# Network Sentinel H24 - Guida completa di installazione, configurazione e credenziali - V1

Versione della guida: 1.0 finale - 9 agosto 2026. Questa guida descrive la V1 congelata e verificata. È scritta per accompagnare anche un amministratore che non abbia seguito lo sviluppo del progetto. Non contiene password, token, chiavi private o valori riservati reali.

La regola operativa più importante è semplice: non saltare i controlli di fine capitolo. Se una verifica non passa, non procedere al capitolo successivo finché la causa non è stata identificata.

## 0. Come usare questa guida

La procedura è pensata per un NAS QNAP con Docker/Container Station e percorsi persistenti sotto `/share/Container`. I nomi e gli indirizzi di esempio corrispondono alla V1 verificata e possono essere adattati a un’altra rete, ma ogni modifica deve essere riportata in modo coerente nel file `sentinel.env`, nel Compose e nell’app Android.

- Eseguire i comandi Docker con `sudo` sul NAS.
- Usare sempre il progetto Compose `sentinel-metrics`.
- Usare il Compose canonico `/share/Container/network-sentinel-config/docker-compose.env.yml`.
- Usare il file riservato `/share/Container/network-sentinel-config/config/sentinel.env`.
- Non mettere segreti reali nel Compose, nei README, nei backup destinati alla condivisione o nel repository.
- Non usare Uptime Kuma per il ping dei dispositivi: la raggiungibilità è autorità del motore Reachability.
- Un dato mancante non equivale a un guasto: Network Sentinel usa lo stato "Non verificabile" quando la sorgente non consente una conclusione.

## 1. Baseline V1 da installare

Le versioni che definiscono la V1 finale sono le seguenti. Se durante l’installazione una immagine o un endpoint dichiara una versione diversa, fermarsi e verificare il pacchetto utilizzato.

| Componente | Versione V1 |
|---|---|
| App Android | 1.0.0+90 / Alpha90 |
| Sentinel API | 6.27-alpha1 |
| Event Monitor | 1.18.0 |
| FRITZ Collector | 4.8.0 |
| Telegram Bot | 4.8.0 |
| Reachability | 1.0.1 |
| Kuma Bridge | 1.3.0 |
| Maintenance | 1.1.1 |
| Web Panel | 0.15.0-rc1 |


Il Web Panel è identificato come `0.15.0-rc1` perché questo è il build che ha superato i gate finali reali della V1. Non rinominare localmente le immagini per farle apparire più recenti: la versione dichiarata dall’applicazione deve corrispondere al contenuto realmente eseguito.

**Verifica prima di proseguire.** Conservare questa tabella e confrontarla con l’output Docker al termine dell’installazione.

**Se non funziona.** Se un tag Docker è corretto ma l’endpoint `/health` dichiara un’altra versione, considerare il gate fallito: il contenuto dell’immagine o la costante runtime non è coerente.

## 2. Architettura e responsabilità dei componenti

Network Sentinel non è un insieme di monitor indipendenti. La V1 ha autorità precise, ed è importante mantenerle per evitare stati duplicati o contraddittori.

| Servizio | Funzione | Accesso host |
|---|---|---|
| InfluxDB | Archivio metriche | 8086 |
| Telegraf | SNMP NAS/switch e scrittura metriche | nessuna porta host |
| Grafana | Dashboard metriche | 3002 |
| FRITZ Collector | WAN, DSL, LAN, WLAN e host FRITZ!Box | nessuna |
| Telegram Bot | Comandi e notifiche Telegram/FCM | nessuna |
| Heartbeat | Segnale esterno Healthchecks | nessuna |
| Reachability | Autorità raggiungibilità dispositivi | nessuna |
| Sentinel API | Backend app/Web e operazioni controllate | 8088 |
| Event Monitor | Correlazione, severity, lifecycle e notifiche autonome | nessuna |
| Maintenance | Backup e operazioni amministrative interne | solo rete Docker, 8092 esposta internamente |
| Uptime Kuma | HTTP/HTTPS, TCP, RTSP, DNS applicativo | 3001 |
| Kuma Bridge | Ponte controllato Kuma -> Sentinel | interno |
| Web Panel | Gestione amministrativa HTTPS | 8090 |

Event Monitor è l’unica autorità per correlazione, severity, lifecycle e notifiche autonome. Reachability è l’autorità per stabilire la raggiungibilità dei dispositivi. Kuma aggiunge controlli di servizio, non un secondo sistema di ping. App Android e Web Panel visualizzano e invocano le autorità già definite; non devono ricostruire una logica parallela.

**Verifica prima di proseguire.** Prima di installare, l’amministratore deve aver compreso quale componente è autorità di quale dato.

**Se non funziona.** Se si è tentati di aggiungere un ping Kuma perché un dispositivo è già presente in Sentinel, non farlo: è una duplicazione esplicitamente esclusa dalla V1.

## 3. Prerequisiti

- NAS QNAP operativo e accessibile in SSH con utenza amministrativa.
- Docker Engine e Docker Compose v2 (`docker compose`).
- Spazio persistente sotto `/share/Container`.
- FRITZ!Box raggiungibile dal NAS.
- InfluxDB, Grafana e Uptime Kuma utilizzabili nello stack previsto.
- Se si usa SNMP: credenziali SNMPv3 per QNAP e community configurata per lo switch D-Link della baseline.
- Account Telegram se si vogliono bot e notifiche.
- Progetto Firebase se si vogliono notifiche FCM nell’app Android.
- Healthchecks se si vuole il watchdog esterno.
- Per il Web Panel: browser moderno e possibilità di installare una CA locale attendibile sul PC amministrativo.

```bash
docker --version
docker compose version
```

**Verifica prima di proseguire.** Entrambi i comandi devono terminare senza errore.

**Se non funziona.** Se `docker compose` non esiste ma è disponibile solo `docker-compose`, la procedura non corrisponde alla baseline verificata: installare/abilitare Compose v2 prima di continuare.

## 4. Struttura delle directory sul NAS

La V1 usa directory applicative separate e un unico Compose canonico. Creare o verificare la seguente struttura; non spostare i file runtime senza aggiornare anche i bind mount del Compose.

```text
/share/Container/
|-- network-sentinel-config/
|   |-- config/
|   |   |-- sentinel.env
|   |   `-- sentinel.env.example
|   `-- docker-compose.env.yml
|-- sentinel-api/
|-- sentinel-event-monitor/
|-- sentinel-fritz-influx/
|   |-- data/
|   `-- firebase-service-account.json
|-- sentinel-kuma-bridge/
|-- sentinel-maintenance/
|-- sentinel-reachability/
|-- sentinel-telegraf/
|   `-- telegraf.conf
|-- sentinel-web-panel/
|   |-- data/
|   `-- static/fraido/
|-- sentinel-metrics/
|   |-- influxdb-data/
|   `-- influxdb-config/
|-- uptime-kuma/
|-- network-sentinel-backups/
`-- network-sentinel-v1-freeze/
```

Il contenuto `sentinel-web-panel/data` è persistente: contiene sessioni e materiale TLS locale. Gli asset `static/fraido` sono parte grafica approvata e non devono essere sovrascritti da pacchetti che non li includono esplicitamente.

**Verifica prima di proseguire.** Verificare con `ls -ld` che le directory esistano e che i dati persistenti non vengano cancellati durante gli aggiornamenti.

**Se non funziona.** Se il Web Panel genera errori SQLite o non riesce a creare file in `/data`, verificare proprietario e permessi della directory persistente; nella baseline il container esegue come utente `nobody` (uid/gid 65534).

## 5. Copia dei sorgenti e del Compose

Copiare i sorgenti della V1 nelle directory indicate. Il Compose canonico deve essere sempre quello sotto `network-sentinel-config`; evitare di avviare copie parallele del progetto con nomi Compose diversi.

```bash
cd /share/Container/network-sentinel-config
sudo docker compose \
  -p sentinel-metrics \
  --env-file config/sentinel.env \
  -f docker-compose.env.yml config
```

Questo comando verrà eseguito soltanto dopo aver creato `sentinel.env`; è riportato qui per chiarire fin dall’inizio quale sia la forma corretta di ogni comando Compose della guida.

## 6. InfluxDB: configurazione iniziale e token separati

InfluxDB 2 conserva le metriche. La V1 non usa un singolo token amministrativo per tutto: separa lettura e scrittura per funzione.

Al primo avvio creare l’organizzazione e il bucket usati dal sistema. Nella baseline verificata i valori sono `CeccaHome` e `network_sentinel`. Conservare l’eventuale token amministrativo/operator fuori dai container applicativi.

| Token | Permesso sul bucket | Consumatori V1 |
|---|---|---|
| `INFLUX_FRITZ_WRITE_TOKEN` | Write | FRITZ Collector e Reachability |
| `INFLUX_APP_READ_TOKEN` | Read | Sentinel API ed Event Monitor |
| `INFLUX_GRAFANA_READ_TOKEN` | Read | datasource Grafana |
| `INFLUX_TELEGRAF_WRITE_TOKEN` | Write | Telegraf |

Creare quattro autorizzazioni distinte con questi permessi. Non riutilizzare il token iniziale/operator. Copiare i valori nel gestore password e poi nel `sentinel.env`.

**Verifica prima di proseguire.** Dopo l’avvio, FRITZ Collector e Telegraf devono riuscire a scrivere, mentre API/Event Monitor/Grafana devono riuscire a leggere.

**Se non funziona.** Un `401` o `unauthorized` nei log indica per prima cosa token errato, token revocato o permesso non coerente. Non sostituire alla cieca tutti i token con quello amministrativo.

## 7. FRITZ!Box: utenza dedicata

Creare sul FRITZ!Box una utenza dedicata a Network Sentinel con i permessi necessari alle funzioni realmente utilizzate. Non usare l’account personale dell’amministratore se è possibile separare le responsabilità.

```text
FRITZ_ADDRESS=192.168.10.1
FRITZ_USER=sentinel
FRITZ_PASSWORD=...
```

Queste credenziali vengono usate dal FRITZ Collector, dal Telegram Bot e dalla Sentinel API. Le operazioni di accesso Internet e modalità emergenza dipendono da questa integrazione.

**Verifica prima di proseguire.** Prima di proseguire, la password deve essere conservata nel gestore password e pronta per `sentinel.env`.

**Se non funziona.** Se il collector non autentica, verificare prima utente, password, indirizzo del FRITZ!Box e permessi dell’utente; non modificare la logica del collector per aggirare un errore di credenziali.

## 8. Firebase Cloud Messaging - configurazione completa

Firebase serve esclusivamente alla parte mobile/FCM. La V1 usa due famiglie di file diverse: i file client dell’app Android e il service account riservato usato dal backend. Non sono intercambiabili.

### 8.1 Identificativo Android da registrare

La V1 Android usa il package/application ID `it.fraido.network_sentinel`. Quando si registra l’app Android nel progetto Firebase, usare esattamente questo identificativo. Una differenza anche minima produce una configurazione che non corrisponde all’app compilata.

### 8.2 File client Android

Scaricare dal progetto Firebase il file `google-services.json` relativo all’app Android registrata e collocarlo in:

```text
app/android/app/google-services.json
```

Il progetto Flutter contiene inoltre `app/lib/firebase_options.dart`. Nella sorgente V1 questo file è già parte dell’app. Se si ricrea completamente il progetto Firebase, anche questo file deve essere rigenerato in modo coerente con lo stesso progetto; non copiare valori da un altro progetto Firebase.

`google-services.json` e `firebase_options.dart` contengono identificativi/configurazione client. Non sostituiscono il service account backend e non contengono la chiave privata del service account.

### 8.3 Service account backend

Per consentire al backend di inviare notifiche FCM è necessario il JSON del service account. Questo è un file riservato perché contiene una chiave privata. Sul NAS la V1 lo monta da:

```text
/share/Container/sentinel-fritz-influx/firebase-service-account.json
```

Il `sentinel.env` deve contenere i due percorsi, non il contenuto della chiave:

```text
FIREBASE_SERVICE_ACCOUNT_HOST_PATH=/share/Container/sentinel-fritz-influx/firebase-service-account.json
GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/firebase-service-account.json
```

Il Compose monta il file in sola lettura dentro Telegram Bot ed Event Monitor. Non incollare il JSON nel Compose e non inserirlo nel repository.

### 8.4 Permessi e controllo del file

```bash
sudo chmod 600 /share/Container/sentinel-fritz-influx/firebase-service-account.json
sudo ls -l /share/Container/sentinel-fritz-influx/firebase-service-account.json
```

Il controllo deve dimostrare che il file esiste e non è leggibile indiscriminatamente da altri utenti. Non stampare il contenuto del JSON nel terminale condiviso o in una chat di assistenza.

### 8.5 Verifica applicativa

Dopo l’avvio dei container, controllare i log di Telegram Bot ed Event Monitor per errori di caricamento delle credenziali Google. Poi eseguire un evento/notifica di test già previsto dal sistema e verificare la ricezione sull’app.

**Verifica prima di proseguire.** L’app deve registrarsi al progetto corretto e il backend deve poter usare il service account senza errori di credenziali.

**Se non funziona.** Errori tipici: package ID diverso da `it.fraido.network_sentinel`; `google-services.json` messo nella cartella sbagliata; service account inesistente o non montato; permessi filesystem; file di un progetto Firebase diverso. Correggere la causa, non scambiare tra loro file client e service account.

## 9. Telegram

Creare il bot con BotFather e annotare il token. Recuperare il chat ID autorizzato. I due valori sono diversi: il token identifica il bot, il chat ID identifica la destinazione.

```text
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

**Verifica prima di proseguire.** Dopo l’avvio il container `sentinel-telegram-bot` deve restare Up e i comandi/notifiche già previsti dalla V1 devono funzionare.

**Se non funziona.** Se il bot parte ma non invia messaggi, verificare separatamente token e chat ID. Non pubblicare mai il token in screenshot o repository.

## 10. Healthchecks

Il container `sentinel-heartbeat` invia periodicamente il ping al check esterno. La Sentinel API può inoltre usare API key e UUID del check se configurati.

```text
HEALTHCHECKS_PING_URL=...
HEALTHCHECKS_API_KEY=...
HEALTHCHECKS_CHECK_UUID=...
HEARTBEAT_INTERVAL=240
```

L’URL di ping e l’API key sono riservati. Se le funzioni API Healthchecks non vengono usate, i relativi campi possono restare secondo la configurazione prevista nell’installazione, ma il Compose V1 li espone alla Sentinel API e quindi il file di esempio li elenca esplicitamente.

**Verifica prima di proseguire.** Nei log di `sentinel-heartbeat` deve comparire il ping riuscito secondo l’intervallo configurato.

**Se non funziona.** Se il ping fallisce, verificare prima connettività DNS/Internet dal container e correttezza dell’URL; non disattivare il watchdog per nascondere l’errore.

## 11. Uptime Kuma: solo controlli di servizio

Uptime Kuma non è l’autorità di raggiungibilità dei dispositivi. Nella V1 deve essere usato soltanto per controlli applicativi che Reachability non svolge già: HTTP/HTTPS, TCP, RTSP e DNS quando serve un controllo applicativo separato.

```text
KUMA_URL_EXTERNAL=http://192.168.10.150:3001
KUMA_URL_INTERNAL=http://uptime-kuma:3001
KUMA_BRIDGE_URL=http://sentinel-kuma-bridge:8091
KUMA_USERNAME=administrator
KUMA_PASSWORD=...
KUMA_DATA_DIR=/kuma-data
```

Non creare monitor Ping Kuma per gli host già gestiti da Reachability. Nell’app e nel Web Panel i monitor Kuma devono apparire come controlli servizio aggiuntivi, non come un secondo stato del dispositivo.

**Verifica prima di proseguire.** Aprendo Kuma devono essere presenti i monitor applicativi previsti e nessun duplicato ping introdotto durante l’installazione.

**Se non funziona.** Se un servizio è Up in Reachability ma Down in Kuma, verificare che Kuma stia controllando davvero un servizio applicativo e non la semplice raggiungibilità IP.

## 12. Grafana

Configurare una datasource InfluxDB con Query language Flux, URL interno `http://influxdb:8086`, organizzazione e bucket coerenti e il token `INFLUX_GRAFANA_READ_TOKEN` di sola lettura. Il volume persistente V1 è `sentinel-metrics_grafana-data`.

**Verifica prima di proseguire.** La datasource deve superare il test e le dashboard devono mostrare metriche.

**Se non funziona.** Se Grafana è Up ma le dashboard sono vuote, verificare token, organizzazione, bucket e intervallo temporale prima di modificare i collector.

## 13. Telegraf e SNMP

Il file attivo è `/share/Container/sentinel-telegraf/telegraf.conf`. Le password SNMP non devono essere scritte nel file se la configurazione parametrizzata le legge dall’ambiente.

```text
TELEGRAF_SNMPV3_AUTH_PASSWORD=...
TELEGRAF_SNMPV3_PRIV_PASSWORD=...
TELEGRAF_DLINK_COMMUNITY=...
```

Nella baseline verificata il QNAP usa SNMPv3 authPriv e lo switch D-Link usa la community configurata. Telegraf scrive con il proprio token InfluxDB Write.

```bash
sudo docker compose \
  -p sentinel-metrics \
  --env-file /share/Container/network-sentinel-config/config/sentinel.env \
  -f /share/Container/network-sentinel-config/docker-compose.env.yml \
  run --rm --no-deps telegraf \
  telegraf --test --config /etc/telegraf/telegraf.conf
```

**Verifica prima di proseguire.** Il test deve produrre metriche senza errori di autenticazione SNMP.

**Se non funziona.** Se SNMPv3 fallisce, controllare username/protocolli/password nel file Telegraf e sul NAS; se lo switch fallisce, controllare community e ACL SNMP. Non abbassare la sicurezza SNMPv3 per far passare il test.

## 14. Generazione delle chiavi interne e delle credenziali Web

Le chiavi interne V1 restano nel `sentinel.env` e non vengono ruotate dal pannello Web. La loro creazione e modifica è amministrativa/manuale. Generare valori distinti: non riutilizzare la stessa chiave per API, Admin e Maintenance.

### 14.1 Chiavi casuali

```bash
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Eseguire il comando separatamente per `SENTINEL_API_KEY`, `SENTINEL_ADMIN_API_KEY` e `SENTINEL_MAINTENANCE_API_KEY`, copiando ogni risultato direttamente nel gestore password e poi nel `sentinel.env`. Non incollare questi valori in documentazione o chat.

### 14.2 Password amministratore Web - hash Argon2

Il Web Panel non salva la password in chiaro: nel file ENV viene memorizzato l’hash Argon2. Dopo aver costruito l’immagine Web Panel V1 è possibile generare un hash con:

```bash
sudo docker run --rm -it network-sentinel-web-panel:v0.15.0-rc1 python -c 'from argon2 import PasswordHasher; import getpass; p=getpass.getpass("Password Web: " ); print(PasswordHasher().hash(p))'
```

Copiare l’hash risultante nel `sentinel.env` racchiudendolo tra **apici singoli**, perché l’hash Argon2 contiene caratteri `$` che Docker Compose può interpretare come espansioni di variabili.

```text
WEB_ADMIN_PASSWORD_HASH='$argon2id$...'
```

### 14.3 Segreto TOTP

```bash
docker run --rm python:3.13-slim python -c "import os,base64; print(base64.b32encode(os.urandom(20)).decode().rstrip('='))"
```

Registrare il segreto nell’app di autenticazione usata dall’amministratore e inserirlo come `WEB_ADMIN_TOTP_SECRET`. Il Web Panel V1 richiede password + TOTP per il login e una nuova autenticazione password + TOTP per mostrare o aggiornare credenziali operative.

**Verifica prima di proseguire.** Prima di avviare il Web Panel devono esistere tre chiavi interne distinte, hash Argon2 valido e segreto TOTP registrato.

**Se non funziona.** Se il login fallisce dopo l’avvio, non rigenerare tutto insieme: verificare prima username, quoting dell’hash Argon2, sincronizzazione oraria e segreto TOTP.

## 15. Creazione del file sentinel.env

Copiare il file esempio, poi modificarne esclusivamente i valori necessari. Il file reale deve rimanere sul NAS e non deve essere pubblicato.

```bash
cd /share/Container/network-sentinel-config
sudo cp config/sentinel.env.example config/sentinel.env
sudo chmod 600 config/sentinel.env
sudo vi config/sentinel.env
```

Usare l’esempio completo riportato in Appendice A come controllo. Compilare tutti i placeholder necessari. Prestare particolare attenzione a `SENTINEL_MAINTENANCE_API_KEY`, `SENTINEL_ADMIN_API_KEY`, alle tre variabili Healthchecks e all’hash Argon2 tra apici singoli.

**Verifica prima di proseguire.** Il comando `sudo grep -n "INSERIRE_" config/sentinel.env` non deve mostrare placeholder rimasti per funzioni che si intendono usare.

**Se non funziona.** Non stampare l’intero file con `cat` in una sessione registrata o condivisa. Per verificare la presenza di una variabile usare comandi che mostrino solo il nome, non il valore.

## 16. Validazione Compose prima di creare container

```bash
sudo docker compose \
  -p sentinel-metrics \
  --env-file /share/Container/network-sentinel-config/config/sentinel.env \
  -f /share/Container/network-sentinel-config/docker-compose.env.yml \
  config >/dev/null \
  && echo "COMPOSE PREFLIGHT PASS"
```

**Verifica prima di proseguire.** Deve comparire `COMPOSE PREFLIGHT PASS`.

**Se non funziona.** Warning di variabili mancanti o errori YAML devono essere risolti prima di avviare qualsiasi container. Non usare `up -d` finché questo gate non passa.

## 17. Build delle immagini applicative V1

Le immagini ufficiali esterne vengono scaricate da Docker. I componenti Network Sentinel con sorgente locale vanno costruiti con i tag V1 esatti.

```bash
sudo docker build -t sentinel-fritz-influx:v4.8.0 /share/Container/sentinel-fritz-influx
sudo docker build -t network-sentinel-telegram-bot:v4.8.0 /share/Container/sentinel-fritz-influx
sudo docker build -t network-sentinel-reachability:v1.0.1 /share/Container/sentinel-reachability
sudo docker build -t network-sentinel-api:v6.27-alpha1 /share/Container/sentinel-api
sudo docker build -t network-sentinel-event-monitor:v1.18.0 /share/Container/sentinel-event-monitor
sudo docker build -t network-sentinel-maintenance:v1.1.1 /share/Container/sentinel-maintenance
sudo docker build -t network-sentinel-kuma-bridge:v1.3.0 /share/Container/sentinel-kuma-bridge
sudo docker build -t network-sentinel-web-panel:v0.15.0-rc1 /share/Container/sentinel-web-panel
```

**Verifica prima di proseguire.** Ogni build deve terminare con successo e il tag deve corrispondere alla tabella del capitolo 1.

**Se non funziona.** Se una build usa cache non desiderata dopo una modifica verificata del sorgente, indagare prima di aggiungere `--no-cache`: il problema può essere un contesto di build sbagliato.

## 18. Avvio dello stack

```bash
sudo docker compose \
  -p sentinel-metrics \
  --env-file /share/Container/network-sentinel-config/config/sentinel.env \
  -f /share/Container/network-sentinel-config/docker-compose.env.yml \
  up -d
```

```bash
sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
```

Attendere l’avvio dei servizi. Alcuni componenti dipendono da altri e possono impiegare qualche secondo prima di aprire la porta o produrre il primo stato valido.

**Verifica prima di proseguire.** Tutti i container previsti devono risultare Up; Uptime Kuma deve risultare healthy quando il suo healthcheck è pronto.

**Se non funziona.** Un container in restart loop va diagnosticato con `sudo docker logs --tail 150 NOME_CONTAINER`. Non ricreare tutto lo stack per un singolo errore prima di aver letto i log.

## 19. Gate runtime iniziale

```bash
curl -sS http://127.0.0.1:8088/health
sudo docker exec sentinel-maintenance python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8092/health").read().decode())'
curl -sk https://127.0.0.1:8090/health
```

Le versioni dichiarate devono essere rispettivamente API `6.27-alpha1`, Maintenance `1.1.1`, Web Panel `0.15.0-rc1`. Il tag Docker da solo non basta: il valore runtime deve coincidere.

```bash
curl -sS \
  -H "X-API-Key: $(sudo grep '^SENTINEL_API_KEY=' /share/Container/network-sentinel-config/config/sentinel.env | cut -d= -f2-)" \
  http://127.0.0.1:8088/api/v1/system-status
```

Controllare Internet, DNS, Monitoraggio e Servizi. Subito dopo un recreate un componente può risultare temporaneamente Down finché Event Monitor non riallinea lo stato: attendere un ciclo e ricontrollare; se resta Down, diagnosticare la sorgente invece di ignorare il warning.

## 20. Web Panel HTTPS e certificato locale

La pagina amministrativa che può mostrare credenziali non deve essere usata in HTTP. La V1 genera una CA locale e un certificato server persistente sotto `sentinel-web-panel/data/tls`.

```text
https://192.168.10.150:8090
```

Al primo avvio il browser può non conoscere la CA. Il certificato pubblico da importare è:

```text
/share/Container/sentinel-web-panel/data/tls/network-sentinel-ca.crt
```

Su Windows aprire la gestione certificati del computer/utente destinato all’amministrazione, importare **solo** il certificato CA pubblico nelle Autorità di certificazione radice attendibili e riavviare il browser. La chiave privata della CA non deve essere copiata sul PC né condivisa.

Il certificato V1 è generato per i nomi/IP configurati in `WEB_TLS_HOSTS`, nella baseline `192.168.10.150,CeccaNAS`. Se si accede con un nome diverso, il browser può segnalare mismatch anche se la CA è attendibile.

**Verifica prima di proseguire.** La pagina deve aprirsi in HTTPS e il browser deve riconoscere il certificato dopo l’import della CA.

**Se non funziona.** Se compare ancora un errore, verificare: CA importata nel trust store corretto; URL usato incluso nel SAN del certificato; orologio del PC/NAS; certificato realmente generato dal Web Panel corrente.

## 21. Accesso Web e gestione delle credenziali operative

Il login V1 richiede username, password amministratore e codice TOTP. Le sessioni sono server-side; i cookie sono HttpOnly, SameSite=Strict e Secure. Le scritture sono protette da CSRF.

La pagina Credenziali mostra le credenziali operative mascherate. Per rivelare un valore o aggiornarlo è richiesta nuovamente password + TOTP. Le chiavi infrastrutturali interne vengono mostrate soltanto come configurate/mascherate e restano gestite manualmente nel `sentinel.env` nella V1.

La modifica di una credenziale operativa passa da Web Panel -> Sentinel API -> Maintenance. Maintenance esegue preflight Compose, sostituzione atomica del file ENV, recreate dei soli servizi interessati e verifica running. In caso di errore applicativo previsto dalla transazione, ripristina il file ENV precedente e tenta il ritorno alla configurazione precedente.

**Verifica prima di proseguire.** Eseguire almeno un test controllato rimettendo lo stesso valore di una credenziale già valida: il pannello deve terminare con "Credenziale aggiornata e applicata ai servizi interessati" e lo stato globale deve tornare Up.

**Se non funziona.** Durante il recreate l’API può essere temporaneamente indisponibile; la V1 Web `0.15.0-rc1` attende il ritorno e verifica il valore applicato. Se compare un errore definitivo, leggere log Web/API/Maintenance e non ripetere a raffica la stessa scrittura.

## 22. Installazione dell’app Android da APK

Per un utente che non deve compilare il progetto, distribuire l’APK della V1 `1.0.0+90 / Alpha90` tramite un canale controllato. Android può richiedere l’autorizzazione temporanea all’installazione da sorgenti esterne per l’app usata per aprire l’APK.

Dopo l’installazione aprire Network Sentinel e configurare l’URL della Sentinel API e la chiave `SENTINEL_API_KEY` secondo la modalità prevista dall’app. Non inserire nel telefono token InfluxDB, password FRITZ!Box, chiavi Maintenance/Admin o service account Firebase: l’app non ne ha bisogno.

**Verifica prima di proseguire.** L’app deve aprirsi, raggiungere l’API, caricare Panoramica/Dispositivi/Eventi e mostrare lo stato coerente con il Web Panel.

**Se non funziona.** Se l’app funziona in LAN ma non fuori LAN, non modificare la Sentinel API: verificare prima WireGuard e la raggiungibilità dell’IP/porta attraverso il tunnel.

## 23. Compilazione autonoma dell’app Android

Questa sezione serve a chi vuole ricostruire l’APK dalla sorgente V1 invece di usare quello distribuito. La sorgente verificata dichiara `version: 1.0.0+90` e application ID `it.fraido.network_sentinel`.

```text
app/pubspec.yaml -> version: 1.0.0+90
app/android/app/build.gradle.kts -> applicationId = "it.fraido.network_sentinel"
```

Prerequisiti: Flutter SDK compatibile con il progetto, Android SDK/Android Studio e i file Firebase client corretti. Dalla directory `app`:

```bash
flutter pub get
flutter analyze
flutter build apk --release
```

Il progetto contiene asset grafici approvati. Non sostituire gli asset Fry/Pepe o il file `google-services.json` durante un rebuild se l’obiettivo è riprodurre la V1 congelata.

**Verifica prima di proseguire.** Prima di distribuire l’APK, verificare versione, package ID e avvio su dispositivo reale.

**Se non funziona.** Errori di dipendenze vanno risolti senza aggiornamenti indiscriminati: un `pub upgrade` generale può cambiare la baseline. Se la sorgente congelata non compila nell’ambiente nuovo, documentare la differenza dell’ambiente prima di alterare i package.

## 24. Accesso remoto e WireGuard nell’app

La V1 dell’app ha già verificato la gestione WireGuard manuale e automatica fuori LAN. Il profilo WireGuard contiene materiale sensibile e non è incluso in questa guida. Importare/configurare il profilo reale secondo l’infrastruttura VPN dell’installazione.

Il comportamento verificato comprende auto-connect fuori LAN, retry API, gestione lifecycle/background-resume e disconnessione coerente all’uscita esplicita. Se questi comportamenti non si riproducono, verificare prima che il profilo VPN e i permessi Android siano corretti.

**Verifica prima di proseguire.** Testare separatamente: LAN Wi-Fi, rete mobile con WireGuard e ritorno alla LAN.

**Se non funziona.** Non esporre direttamente la porta 8088 su Internet per sostituire WireGuard: non è l’architettura V1 verificata.

## 25. Semantica dispositivi e controlli servizio

Ai fini del monitoraggio V1, Reachability resta l’autorità del dispositivo. Il dato interno `POWER_SAVING` può esistere nel motore, ma la Panoramica Web non espone il contatore "Risparmio energetico" perché non è utile come indicazione operativa autonoma. La semantica interna non è stata riscritta nella V1.

Kuma deve continuare a mostrare soltanto controlli servizio. Non aggiungere "Ping Kuma" ai dispositivi.

## 26. Backup V1

Il Web Panel permette di creare e consultare i backup tramite Sentinel API e Maintenance. La creazione di un backup può fermare e riavviare temporaneamente alcuni container per ottenere copie consistenti; Event Monitor può quindi produrre eventi reali di down/ripristino durante questa finestra.

Il backup verificato comprende configurazioni, dati applicativi condivisi, Uptime Kuma, volume Grafana, configurazione persistente InfluxDB, metadati Docker e checksum. Non contiene automaticamente un export logico completo del database InfluxDB.

Dopo la creazione aprire il dettaglio nel Web Panel e verificare `Integrità: Verificata`. Questo calcola/verifica lo SHA-256 dell’archivio, non si limita a constatare che il file `.sha256` esiste.

**Verifica prima di proseguire.** Un backup V1 valido deve risultare presente e con integrità verificata.

**Se non funziona.** Se durante il backup compaiono warning di servizi down, prima controllare il log del backup: gli arresti intenzionali sono tracciati. Non attribuire automaticamente a un guasto ciò che è parte della procedura di consistenza.

## 27. Ripristino: limite deliberato della V1

La V1 **non** offre un pulsante di restore completo automatico. Il backup corrente dichiara esplicitamente che l’export logico InfluxDB non viene eseguito automaticamente; presentare un restore totale come completo sarebbe quindi scorretto.

Il ripristino resta una procedura amministrativa/manuale da eseguire conoscendo il contenuto dell’archivio e la parte InfluxDB disponibile. L’automazione completa del restore e il backup logico InfluxDB sono delegati alla V2.

## 28. Modifica manuale delle chiavi interne

Nella V1 le seguenti chiavi non si ruotano dal Web Panel: token InfluxDB, `SENTINEL_API_KEY`, `SENTINEL_MAINTENANCE_API_KEY`, `SENTINEL_ADMIN_API_KEY`. Restano visibili come stato/valore mascherato e vengono amministrate nel `sentinel.env`.

Prima di modificare una chiave condivisa, identificare tutti i consumatori. Una chiave server modificata senza aggiornare il client corrispondente può interrompere l’app o i servizi. La rotazione transazionale avanzata è V2.

## 29. Aggiornare o ricreare un singolo servizio

```bash
sudo docker compose \
  -p sentinel-metrics \
  --env-file /share/Container/network-sentinel-config/config/sentinel.env \
  -f /share/Container/network-sentinel-config/docker-compose.env.yml \
  up -d --no-deps --force-recreate NOME_SERVIZIO
```

Usare questa forma quando la modifica riguarda un solo servizio e non richiede di ricreare l’intero core. Il progetto Compose deve essere sempre `sentinel-metrics`; ometterlo può creare una rete/progetto parallelo indesiderato.

**Verifica prima di proseguire.** Dopo ogni recreate controllare immagine, uptime, `/health` quando esiste e stato globale.

**Se non funziona.** Se un comando Compose crea una rete con un nome diverso da `sentinel-metrics_default`, fermarsi e verificare il parametro `-p sentinel-metrics` prima di proseguire.

## 30. Diagnostica essenziale

```bash
sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
sudo docker logs --tail 150 NOME_CONTAINER
```

Per lo stato globale usare `/api/v1/system-status` con `X-API-Key`. Per il FRITZ Collector controllare anche che continui a produrre scritture riuscite. Per Event Monitor ricordare che un evento di ripristino può comparire dopo il successivo ciclo di osservazione, non nello stesso millisecondo del restart.

Non riavviare un componente come prima azione diagnostica: prima raccogliere container status, log e stato autorevole. Un restart può cancellare la prova temporale del problema.

## 31. Sicurezza dei file e delle credenziali

Non pubblicare o allegare a pacchetti di distribuzione: `sentinel.env` reale, service account Firebase, chiavi private TLS, token InfluxDB, bot token Telegram, password FRITZ/Kuma/SNMP, URL/chiavi Healthchecks, profili WireGuard con chiave privata, database runtime e backup completi.

Possono essere distribuiti: `sentinel.env.example` senza valori reali, Compose parametrizzato, sorgenti senza segreti, documentazione e certificato pubblico della CA locale quando serve installarlo sui client amministrativi.

```bash
sudo chmod 600 /share/Container/network-sentinel-config/config/sentinel.env
sudo chmod 600 /share/Container/sentinel-fritz-influx/firebase-service-account.json
```

## 32. Gate finale V1

Prima di dichiarare l’installazione completa, verificare tutti i punti seguenti senza saltarne nessuno.

- Compose `config` PASS.
- Container previsti Up con immagini V1 corrette.
- API `/health` = `6.27-alpha1`.
- Maintenance `/health` = `1.1.1`.
- Web HTTPS `/health` = `0.15.0-rc1`.
- `/api/v1/system-status`: Internet, DNS, Monitoraggio e Servizi coerenti con lo stato reale; nella baseline finale erano tutti Up.
- HTTPS attendibile sul PC amministrativo, login password + TOTP riuscito.
- Pagina Credenziali: valori mascherati, reveal e update con step-up auth.
- App Android 1.0.0+90: LAN e accesso remoto WireGuard verificati.
- Backup creato e dettaglio con `Integrità: Verificata`.
- Nessun segreto reale nei file destinati alla condivisione/repository.

La V1 finale verificata ha prodotto anche uno snapshot server con checksum, senza includere il `sentinel.env` reale ma registrandone soltanto lo SHA-256.

## 33. Matrice delle credenziali V1

| Credenziale | Dove nasce | Dove si conserva/configura | Consumatori principali | Gestibile da Web V1 |
|---|---|---|---|---|
| FRITZ utente/password | FRITZ!Box | `sentinel.env` | Collector, Bot, API | Sì, operativa |
| Influx FRITZ Write | InfluxDB | `sentinel.env` | Collector, Reachability | No |
| Influx APP Read | InfluxDB | `sentinel.env` | API, Event Monitor | No |
| Influx Grafana Read | InfluxDB | `sentinel.env` / datasource | Grafana | No |
| Influx Telegraf Write | InfluxDB | `sentinel.env` | Telegraf | No |
| Sentinel API key | generata amministratore | `sentinel.env` + app | API, Web, app | No |
| Admin API key | generata amministratore | `sentinel.env` | Web/API amministrativa | No |
| Maintenance API key | generata amministratore | `sentinel.env` | API/Maintenance | No |
| Telegram bot token | BotFather | `sentinel.env` | Bot, Event Monitor | Sì |
| Telegram chat ID | Telegram | `sentinel.env` | Bot, Event Monitor | Sì |
| Firebase service account | Firebase | file JSON sul NAS | Bot, Event Monitor | No |
| Firebase client config | Firebase | sorgente app | app Android | No |
| Kuma utente/password | Uptime Kuma | `sentinel.env` | Kuma Bridge | Sì |
| Healthchecks | Healthchecks | `sentinel.env` | Heartbeat/API | Sì dove previsto |
| SNMPv3 password | NAS | `sentinel.env` | Telegraf | Sì, operativa |
| D-Link community | switch | `sentinel.env` | Telegraf | Sì, operativa |
| Web password | amministratore | solo hash Argon2 nel `sentinel.env` | Web Panel | modifica manuale V1 |
| Web TOTP secret | generato amministratore | `sentinel.env` + authenticator | Web Panel | modifica manuale V1 |

## Appendice A - sentinel.env.example V1 completo

```text
# Network Sentinel H24 - V1 - modello senza segreti
# Copiare come sentinel.env e sostituire tutti i placeholder.
# Non pubblicare mai il sentinel.env reale.

# --- Generale ---
TZ=Europe/Rome

# --- FRITZ!Box ---
FRITZ_ADDRESS=192.168.10.1
FRITZ_USER=sentinel
FRITZ_PASSWORD=INSERIRE_FRITZ_PASSWORD

# --- InfluxDB ---
INFLUX_INTERNAL_URL=http://influxdb:8086
INFLUX_ORG=CeccaHome
INFLUX_BUCKET=network_sentinel
INFLUX_FRITZ_WRITE_TOKEN=INSERIRE_INFLUX_FRITZ_WRITE_TOKEN
INFLUX_APP_READ_TOKEN=INSERIRE_INFLUX_APP_READ_TOKEN
INFLUX_GRAFANA_READ_TOKEN=INSERIRE_INFLUX_GRAFANA_READ_TOKEN
INFLUX_TELEGRAF_WRITE_TOKEN=INSERIRE_INFLUX_TELEGRAF_WRITE_TOKEN

# --- Network Sentinel API ---
SENTINEL_API_KEY=INSERIRE_SENTINEL_API_KEY
SENTINEL_ADMIN_API_KEY=INSERIRE_SENTINEL_ADMIN_API_KEY
SENTINEL_MAINTENANCE_API_KEY=INSERIRE_SENTINEL_MAINTENANCE_API_KEY

# --- Telegram ---
TELEGRAM_BOT_TOKEN=INSERIRE_TELEGRAM_BOT_TOKEN
TELEGRAM_CHAT_ID=INSERIRE_TELEGRAM_CHAT_ID

# --- Healthchecks ---
HEALTHCHECKS_PING_URL=INSERIRE_HEALTHCHECKS_PING_URL
HEALTHCHECKS_API_KEY=INSERIRE_HEALTHCHECKS_API_KEY_SE_USATA
HEALTHCHECKS_CHECK_UUID=INSERIRE_HEALTHCHECKS_CHECK_UUID_SE_USATO

# --- Grafana ---
GRAFANA_URL=http://192.168.10.150:3002
GRAFANA_HEALTH_URL=http://grafana:3000/api/health

# --- Uptime Kuma ---
KUMA_URL_EXTERNAL=http://192.168.10.150:3001
KUMA_URL_INTERNAL=http://uptime-kuma:3001
KUMA_BRIDGE_URL=http://sentinel-kuma-bridge:8091
KUMA_USERNAME=administrator
KUMA_PASSWORD=INSERIRE_KUMA_PASSWORD
KUMA_DATA_DIR=/kuma-data

# --- Firebase ---
FIREBASE_SERVICE_ACCOUNT_HOST_PATH=/share/Container/sentinel-fritz-influx/firebase-service-account.json
GOOGLE_APPLICATION_CREDENTIALS=/run/secrets/firebase-service-account.json

# --- Rete e servizi ---
SWITCH_ADDRESS=192.168.10.250
API_HEALTH_URL=http://sentinel-api:8088/health

# --- Telegraf SNMP ---
TELEGRAF_SNMPV3_AUTH_PASSWORD=INSERIRE_TELEGRAF_SNMPV3_AUTH_PASSWORD
TELEGRAF_SNMPV3_PRIV_PASSWORD=INSERIRE_TELEGRAF_SNMPV3_PRIV_PASSWORD
TELEGRAF_DLINK_COMMUNITY=INSERIRE_TELEGRAF_DLINK_COMMUNITY

# --- Parametri operativi V1 ---
POLL_INTERVAL=60
KUMA_POLL_INTERVAL=30
BASELINE_MODE=false
DATA_DIR=/data
OUTAGE_GAP_SECONDS=180
HEARTBEAT_INTERVAL=240
PING_INTERVAL=30
PING_ATTEMPTS=2
PING_TIMEOUT=1
PING_WORKERS=8
MONITOR_INTERVAL=30
CONFIRM_FAILURES=2
CONFIRM_RECOVERIES=2
STALE_REACHABILITY_SECONDS=120
RECOVERY_STABILIZATION_SECONDS=120
RECOVERY_REQUIRED_HEALTHY_CYCLES=2

# --- Web Panel amministrativo V1 ---
WEB_ADMIN_USERNAME=admin
# IMPORTANTE: l'hash Argon2 contiene caratteri $. Nel sentinel.env reale racchiuderlo tra apici singoli.
WEB_ADMIN_PASSWORD_HASH='INSERIRE_HASH_ARGON2'
WEB_REQUIRE_TOTP=true
WEB_ADMIN_TOTP_SECRET=INSERIRE_TOTP_SECRET
WEB_SESSION_TTL_SECONDS=28800
WEB_COOKIE_SECURE=true
WEB_API_TIMEOUT_SECONDS=5
WEB_REQUIRE_HTTPS_FOR_SECRETS=true
WEB_TLS_ENABLED=true
WEB_TLS_HOSTS=192.168.10.150,CeccaNAS
```

## Appendice B - Comandi operativi di riferimento

```bash
# Preflight
sudo docker compose -p sentinel-metrics --env-file /share/Container/network-sentinel-config/config/sentinel.env -f /share/Container/network-sentinel-config/docker-compose.env.yml config >/dev/null && echo PASS

# Stato container
sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'

# Health principali
curl -sS http://127.0.0.1:8088/health
sudo docker exec sentinel-maintenance python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8092/health").read().decode())'
curl -sk https://127.0.0.1:8090/health

# Ricrea un solo servizio
sudo docker compose -p sentinel-metrics --env-file /share/Container/network-sentinel-config/config/sentinel.env -f /share/Container/network-sentinel-config/docker-compose.env.yml up -d --no-deps --force-recreate NOME_SERVIZIO
```

## Appendice C - Funzioni deliberate per V2

- Restore automatico completo.
- Export/backup logico completo InfluxDB integrato nel flusso standard.
- Rotazione transazionale dei token InfluxDB.
- Rotazione coordinata `SENTINEL_API_KEY` con migrazione dell’app.
- Rotazione Web delle chiavi Maintenance/Admin.
- Eventuale revisione autorevole della semantica interna `POWER_SAVING`.

Queste esclusioni non sono difetti della V1: sono confini deliberati della baseline congelata.
