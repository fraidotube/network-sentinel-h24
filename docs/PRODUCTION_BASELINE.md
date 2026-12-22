# Baseline V2 dei sorgenti di produzione

## Stato runtime dopo la semantica stati topologici Alpha9 — 22 dicembre 2026

Web Panel `0.23.0-alpha9` ricreato da solo da Compose QNAP v2.29.1; quattro health check HTTPS consecutivi HTTP 200/versione Alpha9, container running/restart 0 e zero righe recenti ERROR/Traceback/CRITICAL. API `7.1-alpha6`, Event Monitor `2.0.0-alpha5`, Collector, Sensor e Reachability restano running/restart 0. Le API core-readiness, system-status, network-topology, network metrics, sentinel-host-status, security summary e attention-summary sono disponibili; `configuration_ready=true`, `topology.complete=true`, 4 nodi e 3 collegamenti. Nessuna associazione o configurazione fisica è stata cambiata.

Fonti di stato runtime: router da Reachability; switch managed da oper_status SNMP della finestra API degli ultimi 10 minuti; switch unmanaged senza telemetria diretta rimane unknown; host Sentinel da runtime locale, con watchdog esterno separato; porta SPAN dall'oper_status SNMP. Snapshot Security ed EVE sono presenti, ma l'API non espone lo stato processo Suricata, quindi la UI non lo dichiara operativo. Configurazione SNMP `verified` non equivale a polling disponibile.

Test del candidato: Web Python 12/12, Node 4/4, sintassi Python e runner CDP validi; Chrome 159 headed/CDP PASS su fixture sintetica da 50 client, con gruppi mixed/unknown, stati host/SNMP/SPAN e dettagli. Backup Alpha7 predeploy di Compose e immagine rollback verificati nel NAS, con hash; nessun backup DB necessario perché nessun dato/schema è stato modificato. Manifest aggiornato in [TOPOLOGY_RELEASE_MANIFEST](TOPOLOGY_RELEASE_MANIFEST.sha256). Il runner Chrome usa profilo `--user-data-dir` temporaneo e apre direttamente la fixture; eseguirlo fuori sandbox per il blocco di risposta CDP osservato nel sandbox.

## Snapshot Alpha6 precedente — superato

Web Panel `0.23.0-alpha6` è stato ricostruito e ricreato da solo. Quattro controlli consecutivi `/health` hanno restituito `200` e la versione Alpha6; l'asset topologia servito contiene il filtro Wi-Fi e l'aggregazione stati. Il container è running con restart count zero e nessuna riga recente ERROR/Traceback/CRITICAL. API `7.1-alpha6` ed Event Monitor `2.0.0-alpha5` non sono stati ricreati.

Readback API: topologia 4 nodi/3 collegamenti, cinque porte fisiche unmanaged dichiarate, associazione passiva porta 5 e endpoint SPAN configurato; `core-readiness`, `system-status` e `network-topology` HTTP 200, `configuration_ready=true`, `topology.complete=true`. Nessuna associazione o configurazione fisica è stata cambiata nel deploy UI.

Chrome 159 headed/CDP con profilo temporaneo isolato e fixture: filtro offline, contatori 50→47→25→50, sparizione/ritorno del gruppo e link, preferenza dopo reload, responsive 390px, drawer vuoto, zoom/pan/fit/fullscreen, posizioni, associazione/errore, porte sensor e screenshot PASS. Il runner avviato nel sandbox non riceveva risposte CDP a `Page.enable`; fuori sandbox il gate è passato. La fixture conta i client escludendo l'endpoint sensore.

Rollback Alpha5 pronto con backup locale NAS di Compose/build context e immagine precedente; hash sorgente predeploy verificati. Manifest finale in [TOPOLOGY_RELEASE_MANIFEST](TOPOLOGY_RELEASE_MANIFEST.sha256).

### Snapshot precedente al perfezionamento UI (superato)

Sentinel API 7.1-alpha6, Web Panel 0.23.0-alpha3 ed Event Monitor 2.0.0-alpha5 sono le versioni runtime verificate. Sono stati ricreati soltanto API e Web; tutti risultano running con restart count zero. Health, core-readiness, system-status, network-topology e attention-summary restituiscono HTTP 200; configuration_ready=true.

La topologia contiene configurazioni esplicite: cinque porte fisiche unmanaged, zero porte SNMP, un client manualmente associato alla porta 5 e una relazione SPAN dedicata distinta dal binding ordinario. Il readback ha confermato registrazione, policy, servizi e stato dispositivo invariati. Nessun auto-binding o dato link inventato; nessuna modifica fisica, Android o ad altri container.

Backup predeploy di Compose, sorgenti, snapshot topologico, stato monitor e SQLite online backup (quick_check=ok); hash verificati e tag rollback disponibili. Test locali API 30/30, versione 2/2, Web 9/9, Event Monitor recovery/security/E2E 9/7/1, Node 4/4. L'E2E sintetico simula i trasporti Telegram/FCM. Il precedente gate headed grafico era passato; l'ultima ripetizione si e' fermata prima delle interazioni per timeout CDP Page.enable.

## Stato dopo la revisione topologica — snapshot predeploy (superato)

La produzione resta alle versioni verificate prima di questa revisione: Sentinel API `7.1-alpha3`, Web Panel `0.22.0-alpha1`, Event Monitor `2.0.0-alpha4`. Nel worktree è presente un candidato locale API `7.1-alpha4`, Web `0.23.0-alpha1`, Event Monitor `2.0.0-alpha5`; nessun tag descrive ancora immagini deployate. Le prove locali incluse Edge headed con fixture da 50 client e Fullscreen/fallback passano. Una prova integrata percorre inventario, registrazione, Event Monitor ed Event Store senza topologia, con trasporto Telegram/FCM simulato. Nessuna topologia o configurazione NAS è stata modificata. Il preflight/backup/deploy runtime resta da eseguire.

Rilevazione: 20 dicembre 2026. Branch di lavoro: `develop/v2`. Base V1 congelata: commit `f702b734e9f662f84e2b37026de09a5412e60527`, tag `v1.0.0`.

## Ambito e provenienza

I 59 file `services/*` elencati in [BASELINE_MANIFEST.sha256](BASELINE_MANIFEST.sha256) provengono dalle directory applicative `/share/Container/sentinel-*` del NAS di produzione. Ogni file e' stato trasferito individualmente in uno staging temporaneo esterno a Git; lo SHA-256 locale ha coinciso con quello sul NAS misurato prima e dopo il trasferimento. Tutti i 48 file della allow-list incorporati nelle immagini applicative sono stati confrontati con l'immagine che li esegue e sono risultati identici. Gli altri 11 file sono otto Dockerfile e tre `VERSION`, non copiati nelle immagini.

Nel repository, 35 dei 59 file hanno richiesto copia e 24 erano gia' identici. Nessun file preesistente e' stato eliminato. Il manifest conserva gli hash esatti e il percorso relativo di ogni sorgente; per i file `services/*`, il percorso NAS si ottiene sostituendo il prefisso `services/` con `/share/Container/`.

La prima ricostruzione Android dal backup locale Alpha3 conteneva `2.0.0+93`. In seguito `app/lib/main.dart`, `app/pubspec.yaml` e il nuovo `app/assets/fraido/fry_sniffing.png` sono stati importati dal progetto Flutter originale `2.0.0+94`, con SHA-256 verificati prima e dopo. Le configurazioni Firebase equivalenti sono state conservate. Il telefono ha dichiarato `versionName=2.0.0`, `versionCode=94`; l'identita' binaria dell'APK installato rispetto ai sorgenti non e' stata verificata. La correzione locale del solo test storico e' distinta dai sorgenti importati. Vedere [ANDROID_BASELINE.md](ANDROID_BASELINE.md).

## Immagini osservate in esecuzione

| Container | Tag osservato | ID immagine Docker |
| --- | --- | --- |
| sentinel-api | `network-sentinel-api:v7.1-alpha1` | `sha256:d73a120942877e866f0775c97adbb0d0a113570f720894d78fb8d573ddd7fe96` |
| sentinel-web-panel | `network-sentinel-web-panel:v0.19.0-alpha1` | `sha256:3f3774dff5f51f10dfe44dc1ccde085ada14a6dd99726fe396a9fd5c2fff31ce` |
| sentinel-security-collector | `network-sentinel-security-collector:v1.1.0-alpha2` | `sha256:17b12cfbe211f5b333ac14ee3829191a1032604810bc51c8882621a3e39a24dd` |
| sentinel-security-sensor | `jasonish/suricata:8.0.6` | `sha256:263ecdb249036141c6e0dcf980fb8403b8aada24bb8525084ae9d87372f143ba` |
| sentinel-telegram-bot | `network-sentinel-telegram-bot:v5.1.0-alpha1` | `sha256:5c2be21778c41856f7b42cb46cbc88fa7eab46825facdf79ae1ff381cdd3c76b` |
| sentinel-event-monitor | `network-sentinel-event-monitor:v2.0.0-alpha3` | `sha256:48078b0afcb04216b76cf68c1837ce4cc56d3b4c82b813f8a951ecf27c923e6c` |
| sentinel-fritz-influx | `sentinel-fritz-influx:v4.8.0` | `sha256:018f95cf37facfb960e9bfd7072c869daa1d712be677cab5d36d0ea4e3149e88` |
| sentinel-maintenance | `network-sentinel-maintenance:v1.1.1` | `sha256:cc3b5aab0410f3792719188552c1cef9cc13461dd343bda3fe8465f43c3b00ab` |
| sentinel-reachability | `network-sentinel-reachability:v1.0.1` | `sha256:ce4db5f8a8f0640fcee7149e0cdc8e813c0b2b9c05966a765fd80e51ea392419` |
| sentinel-kuma-bridge | `network-sentinel-kuma-bridge:v1.3.0` | `sha256:587cd28fa38db52418dff74c5a9c80598ea3c0d26892a9bfcaabcf9b2e0dd474` |
| sentinel-telegraf | `telegraf:1.36` | `sha256:182718f79b28d38721759f0da0bb2afffa6a52f6176e4b4f1a30581e910b8d80` |
| sentinel-heartbeat | `alpine:3.22` | `sha256:b66e0ce64844f5c6435b0c4bfd965558199ab0f53270846861c979cb1ac29365` |
| sentinel-grafana | `grafana/grafana:latest` | `sha256:7ddecc39af95ea6fdf105c8995bb9adfbeb39865311db132399abce9dda59abf` |
| sentinel-uptime-kuma | `louislam/uptime-kuma:1` | `sha256:f48d816cb7460cd3b7bb15ed393968b0ae0da4c690443b778b6a5db6b09f527e` |
| sentinel-influxdb | `influxdb:2` | `sha256:cc03bd8164f0515b80d096355e8c0eb6ade1e3dd488b681cd0dc9d85aaf643d4` |


## Aggiornamento Event Monitor (21/12/2026)

Alpha3 e' stata distribuita ricostruendo e ricreando il solo container Event Monitor. Il container e' rimasto stabile per quattro cicli consecutivi (`restart=0`); log e API espongono `2.0.0-alpha3`, kuma:8 e' UP, attention-summary e stato operativo API sono `up` e senza attenzione attiva.

Il backup SQLite pre-deploy, creato tramite online backup, ha superato `integrity_check`. #3085 e #3126 sono rimasti invariati durante il deploy. La durata `175848` secondi registrata prima da Alpha2 per #3085 non dimostra continuita' DOWN e resta non attendibile; gli eventi non sono stati alterati.

Gli hash dei tre file Alpha3 del servizio nel manifest corrispondono ai file verificati nel build context e nell'immagine distribuita.

## Deploy Sentinel API 7.1-alpha2 (21/12/2026)

Eseguito rebuild e recreate del solo `sentinel-api` usando il project name Compose effettivo `sentinel-metrics`. L'immagine runtime e' `network-sentinel-api:v7.1-alpha2`, ID `sha256:acf408ed084a665e7ed0cd26599d071857ca70dbd954a4344ea161463a638c3e`. OpenAPI, `/health` e `core-readiness.versions.api` restituiscono tutti `7.1-alpha2`; le forme dei payload di `system-status`, `attention-summary` e `network-topology` sono rimaste compatibili con le risposte pre-deploy.

Verificati servizi tutti `up`, attention-summary senza attenzione attiva, topologia con 4 nodi, 3 collegamenti, 12 assegnazioni di porta e 7 Wi-Fi. Readiness e' `up`; restano 8 dispositivi non assegnati, incompletezza configurativa gia' presente prima del deploy. Dopo circa un minuto il container era `running`, `restart=0`, senza errori recenti. Gli ID di tutti gli altri container sono invariati. Backup di sorgenti, Compose e immagine Alpha1 conservato localmente sul NAS per rollback.

## Differenze rispetto alla V1

La V1 locale e' la base del branch, non una rappresentazione dell'attuale runtime. Fra i 62 file del manifest, confrontati come oggetti Git con `f702b73`, 43 sono identici, 12 sono cambiati e sette non esistevano. API, Web Panel, Event Monitor, Telegram Bot e Android hanno sorgenti cambiati. Il Security Collector e il template Web `security.html` mancavano. FRITZ Collector, Maintenance, Reachability e Kuma Bridge conservano file gia' identici alla produzione. Dei 34 file applicativi confrontabili nel backup locale V2 alpha3, 28 sono identici e sei differiscono: API `app.py`, Event Monitor `event_monitor.py`, Web Panel `app.py`, `VERSION`, `device_detail.html` e `_shell_top.html`.

## Configurazione e limiti

Per la pubblicazione, il fallback `SECURITY_HOME_NET` nel sorgente Security Sensor e' stato sostituito con la rete riservata alla documentazione `192.0.2.0/24`; in produzione la variabile era impostata esplicitamente nell'ambiente del container. Il comportamento runtime non e' stato modificato. Il manifest aggiornato riflette l'hash del sorgente sanitizzato, non quello raccolto originariamente dal NAS.

`config/docker-compose.v2.example.yml` e `config/sentinel-v2.env.example` sono template pubblicabili ricostruiti dalla Compose V1 locale e dalla struttura osservata nel runtime/Compose NAS. Non sono copie della configurazione operativa. `config/telegraf/telegraf.conf.env` rimane il template Telegraf disponibile; la configurazione Telegraf attiva ha hash diverso. Il sensore Suricata usa configurazione e stato in volumi e regole sul NAS, che non sono stati importati. I file di dati, database, log, credenziali, chiavi e certificati non fanno parte di questa baseline Git.

Prima dell'importazione e' stata eseguita una ricerca mirata di chiavi private, assegnazioni letterali di credenziali, indirizzi email e indirizzi IP nei sorgenti trasferiti. Non sono emersi chiavi private, credenziali letterali o email; alcuni file contengono valori LAN predefiniti e riferimenti alla topologia domestica, gia' presenti in parte nella V1. La scansione non equivale a una garanzia assoluta: vedere [BASELINE_GAPS.md](BASELINE_GAPS.md) prima di pubblicare il branch.

## Validazione locale e letture del runtime

- 62 hash nel manifest verificati contro i file locali; 48 file incorporati nelle immagini confrontati con SHA-256 runtime.
- Parsing AST Python riuscito per i 13 moduli importati, tramite gli interpreti delle immagini, senza generare bytecode.
- Nove riferimenti a build context nel template Compose risolvono a directory con Dockerfile; 25 sorgenti `COPY` esistono; tutte le 64 variabili interpolate sono presenti nell'esempio `.env`.
- `docker compose -f - config --quiet --no-interpolate` sul template V2 e' riuscito tramite stdin, senza avviare servizi. La risoluzione di valori reali non e' stata testata.
- Il template Telegraf locale e' stato analizzato con il parser TOML (`tomllib`) tramite stdin; non e' stato eseguito un test di raccolta SNMP o scrittura InfluxDB.
- Dopo l'importazione Android `+94`, `flutter pub get`, `flutter test` e una build APK debug pulita sono riusciti. `flutter analyze` non riporta errori, ma termina con 31 warning o informazioni nel codice applicativo. La firma dell'APK debug coincide con quella dell'app installata. Il test locale e la configurazione Kotlin del progetto sono modifiche separate dai sorgenti recuperati; vedere [ANDROID_DEVELOPMENT.md](ANDROID_DEVELOPMENT.md).
- Scansione mirata di 66 file candidati a Git: nessun hit per chiavi private, pattern comuni di token, credenziali negli URL o indirizzi email. Quattro file di sorgente contengono il nome NAS e uno un'etichetta di ubicazione.

## Security Collector: URLhaus e packet drop (21/12/2026)

Il runtime osservato aveva il feed URLhaus abilitato ma non aggiornato dal 21 ottobre; il Collector classificava il refresh come errore HTTP. Il sorgente recuperato usava l'endpoint keyless legacy. Il 21 dicembre e' stato ricreato esclusivamente `sentinel-security-collector` alla versione `1.1.0-alpha2`; il download autenticato e' riuscito, con 563 domini, status `ok`, aggiornamento alle 23:25:42+01:00 e `stale=false`. La chiave risiede solo nella configurazione privata persistente del NAS con permessi `0600`; non e' stata copiata nel repository o nei log.

La correzione mantiene cache e timestamp dell'ultimo successo in caso di errore e aggiunge stato/obsolescenza mantenendo i campi API precedenti. API summary HTTP 200; container `restart=0`, nessun errore di refresh. Suricata ha riportato 15.985 drop kernel su circa 47,29 milioni di pacchetti (0,034%); nei due campioni disponibili i drop sono rimasti invariati e l'alert queue overflow era zero. I campioni successivi non mostrano saturazione CPU persistente. Cio' non attribuisce una causa ai drop; non e' stato cambiato alcun tuning.

## Deploy Security pipeline (22/12/2026)

Runtime risultante: Security Collector `1.1.0-alpha5` (immagine `sha256:b79222b77e6052be2b85b5f010dc06dab39dfcdb3fa93f99b65f16370b49735d`), Event Monitor `2.0.0-alpha4` (`sha256:9601f30e0f31d1e6b3dfdd6ee7a830f689217f7efeb7a99fb15f75e4d54577b1`) e Suricata `8.0.6`. Gli hash sorgente Collector `21db99e48ecca59af8092d4970aca969dc88f42cf6b4acdff9d62065de6cb56c`, Event Monitor `420168c31a5232f717be20a265ff412aaa6170ceafea7a41c65f9dd974467915` ed Event Store `e9ea328517d4e5d4f9fb3770a59cbd02084f7cd5b5390c47b96ac09bbd7b75c1` sono stati verificati nel build context e nei container.

Suricata scrive nuove generazioni EVE orarie in una directory dedicata con permessi mirati; Collector legge e puo' rimuovere soltanto file ruotati e pienamente checkpointati oltre 30 giorni. Il vecchio EVE da circa 50,36 GB e' rimasto nel percorso storico, non importato o modificato. La rotazione oraria e' stata osservata dal cambio generazione; i checkpoint hanno seguito entrambe le generazioni. La retention reale oltre 30 giorni non e' ancora osservabile.

Backup pre-deploy in sola area NAS privata: SQLite online backup `quick_check=ok`, Compose e sorgenti runtime. In Alpha5, outbox con 3 record consegnati, zero pending/overflow; Event Store `quick_check=ok` e 3 Security `INFO/silent/instant`, canali vuoti e dettagli/severita' Suricata presenti. API Security, attention-summary e system-status hanno restituito HTTP 200; servizi `up`, readiness configurativa resta `false` per lacune preesistenti. Critical policy disabilitata e allowlist vuota. Nessun altro container e' stato ricreato durante Alpha5.

Durante il rollout si e' osservato un DOWN non Security di `kuma:8 web`, seguito da RESTORED collegato circa 67 secondi dopo; il batch notifier ha registrato FCM `sent`. Il servizio e' ora UP e non risultano incidenti aperti Security orfani. La causa del transitorio non e' dimostrata. Il primo `compose up` con project name implicito non ha ricreato container; il comando corretto ha riusato il project runtime `sentinel-metrics`.

### Aggiornamento Security Collector Alpha6

Il 22 dicembre il solo Security Collector e' stato ricostruito e ricreato alla versione `1.1.0-alpha6`, immagine `sha256:44bfdee2dad0ed15377affaa15507cf14886c0519c8a0f6463f0875413434a07`; SHA-256 del sorgente distribuito `391bc8fe20e2f21dde225cfd5ff4f90872a7478c6ffe41f42adc7a7725bc84bc`. Il backup predeploy privato contiene sorgente e Compose precedenti, stato monitor e backup SQLite tramite online backup (`quick_check=ok`); il DB operativo non e' stato ripristinato o modificato manualmente.

`initial_scan()` legge ora il tail fino a 64 MiB del file EVE ruotato piu' recente e popola lo snapshot con persistenza disabilitata. Quattro cicli hanno prodotto version `1.1.0-alpha6`, `parser_errors=0`, URLhaus `ok`/non stale, outbox senza pending/overflow e snapshot aggiornato con alert; il test mirato conferma nessun import storico nell'Event Store. API Security, attention-summary e system-status hanno restituito HTTP 200; system-status conteggiava 22 stati `up`, zero down/degraded/unknown. Event Store: 128 Security `INFO/silent`, `channels=[]`, Telegram/FCM `not_requested`; nessuna violazione silent, zero warning/critical attivi. Gli altri container sono rimasti attivi senza recreate. L'attention-summary riportava unread totale 1/livello warning ma zero condizioni warning/critical attive; origine non attribuita alla Security.

Verifica successiva in sola lettura: 13 file EVE ruotati e l'ultimo generato da meno di un'ora. Nessun file oltre i 30 giorni pienamente checkpointato; `eve_pruned_total=0`, quindi la retention EVE runtime non e' ancora stata esercitata. Event Monitor runtime Alpha4; `SECURITY_INFO_RETENTION_DAYS=90`, marker presente e zero record Security eleggibili a scadenza. Outbox 128 record, 128 consegnati, pending 0/overflow 0; i 128 UUID corrispondono esattamente agli eventi `security.alert` Event Store. `quick_check=ok`; tutti i record sono INFO/silent, canali vuoti e FCM/Telegram `not_requested`.

Il warning unread visto nel campione precedente era un `incident.batch_notification` ATTENZIONE, policy `silent`, istantaneo, di Event Monitor e non Security. Il cursore owner e' poi avanzato oltre quel record; campione successivo e riepilogo API hanno total/unread e condizioni attive a zero. Le letture diagnostiche non hanno modificato lo stato; l'attore che ha avanzato il cursore non e' determinabile.

Per una nuova installazione, il Compose e' stato reso parametrico per root repository/dati/config e i template Telegraf per hostname e agent SNMP. La guida [V2_INSTALLATION.md](V2_INSTALLATION.md) esplicita provisioning e limiti. Maintenance `1.1.2` e' soltanto nel sorgente/template: il runtime resta `1.1.1`, non ricreato. Il Docker CLI non e' disponibile sul host Development Windows; il parser Compose QNAP ha validato il template con placeholder, senza avviare servizi. Nessuna build completa su host pulito e' stata eseguita.

## Topologia interattiva Web - deploy verificato

Il 22 dicembre 2026 sono stati ricreati esclusivamente `sentinel-api` (`7.1-alpha3`, immagine `sha256:c30cf62e5b8e801b97b48f92e8a120a43b784c0554eba4a2b5eea142e8495eee`) e `sentinel-web-panel` (`0.20.0-alpha1`, immagine `sha256:17ae607364384a627d92e92fccfd17d265ec899c3ba14a132bd7ebb7618fd348`) nel progetto Compose runtime `sentinel-metrics`, senza dipendenze recreate. Backup privato predeploy: Compose e sorgenti precedenti, snapshot topologico e backup SQLite Web ottenuto con SQLite online backup (`quick_check=ok`); non e' stato necessario un rollback.

Health API/Web, core-readiness, system-status, attention-summary e network-topology hanno restituito HTTP 200. Stato componenti internet/DNS/monitoraggio/servizi `up`; readiness resta `configuration_ready=false` e `topology.complete=false` per le assegnazioni mancanti gia' note; attenzione attiva zero. La topologia e' rimasta 4 nodi, 3 link, 12 binding porta, 7 Wi-Fi e 2 passivi; confronto del JSON topologico pre/post deploy identico. Entrambi i container risultano running, restart count zero e zero righe recenti di startup critico.

Gate grafico: Chrome `159.0.8154.113`, finestra normale con profilo temporaneo e CDP; fixture sintetica isolata, senza contatti al backend reale. Rendering di nodi/link, zoom, pan, dettaglio, drag/drop, conferma, errore storage, persistenza dopo reload e rifiuto sensor/porta occupata passati. Screenshot resta in `%TEMP%` locale e non e' destinato a Git. Nessun binding automatico Wi-Fi/LAN e nessuna modifica Android.

### Aggiornamento Web Panel 0.21.0-alpha1

Il solo Web Panel e' stato ricostruito e ricreato con immagine finale `sha256:b168e139fb4918b688dcb2d8a648bfaaf151580cbb310952fdb2b0be103fdcd0`. Quattro health check consecutivi hanno restituito HTTP 200/versione `0.21.0-alpha1`; il container e' running con restart count zero e nessuna riga recente `Traceback`/`ERROR`/`CRITICAL`. Readiness, system-status, attention-summary e network-topology API sono rimasti HTTP 200; SHA-256 del payload topologico pre/post uguale. API e gli altri container non sono stati ricreati. Static `topology.js` runtime corrisponde all'hash locale.

La UI usa mappa radiale con icone tipizzate, LAN blu continua, Wi-Fi turchese tratteggiato, griglia puntinata, posizioni locali indipendenti dai binding, layout automatico, fit, fullscreen, nodi spostabili, gruppi client e drawer non assegnati richiudibile. Chrome headed 159 su fixture sintetica da 50 client ha verificato interazioni e screenshot; screenshot conservato solo in TEMP locale. Il backup predeploy privato contiene sorgenti/Compose precedenti, riferimento immagine rollback e SQLite ottenuto con online backup (`quick_check=ok`). Nessuna assegnazione reale e' stata cambiata.


### Web Panel 0.22.0-alpha1 â€” perfezionamento gruppi client

Aggiornata la UI Web: gruppi LAN/Wi-Fi espandibili in client individuali radiali, selezionabili e spostabili; piu' gruppi simultanei e raggruppamento reversibile. Il drawer dei non assegnati usa card compatte e un solo modulo associazione a tutta larghezza. Posizioni/espansione sono locali e non alterano la topologia canonica. Chrome headed con fixture isolata fino a 50 client ha verificato espansione, spostamento, persistenza, raggruppamento, conferma associazione, errore storage e protezione porta sensor. Deploy runtime verificato nella sezione seguente.
### Deploy Web Panel 0.22.0-alpha1

Immagine runtime sha256:bd9ae8138b928503671fd78cfe9bdebdd0ab0640331daef5fd8f5cd4a8e9e912. Quattro health check consecutivi hanno restituito HTTP 200/versione 0.22.0-alpha1; container running, restart count 0, nessun ERROR, Traceback o CRITICAL nei log recenti. Core-readiness, system-status, attention-summary e network-topology sono HTTP 200. Hash del payload topologico pre/post invariato (53665632fa396677813275ec7c4ca700eb8bdc079c3e066af92e295741dab5ad); asset topology.js runtime HTTP 200 e hash uguale al sorgente locale. API non ricreata; nessun binding reale modificato.
