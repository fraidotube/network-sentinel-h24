# Incongruenze note della baseline recuperata

## Topologia fisica e indipendenza del core — validata runtime

Web Panel `0.23.0-alpha9`, API `7.1-alpha6` ed Event Monitor `2.0.0-alpha5` attivi; solo il Web è stato ricreato. Quattro health check HTTPS Alpha9, restart 0 e zero righe recenti ERROR/Traceback/CRITICAL. Readiness completa, topologia runtime 4 nodi/3 collegamenti; porte unmanaged dichiarative, associazione passiva porta 5 e SPAN separato invariati. Chrome headed/CDP, test Python 12/12 e Node 4/4 PASS. Nessun Android o core modificato.

Stati: router letto da Reachability; switch managed con 8 righe SNMP nella finestra dei 10 minuti; switch unmanaged grigio senza fonte diretta; host Sentinel da runtime locale, watchdog esterno separato; porta SPAN con oper_status SNMP `1`. L'API Security restituisce snapshot/EVE, ma non espone lo stato processo Suricata: marker sensore sconosciuto intenzionale. La configurazione SNMP verificata non è interpretata come disponibilità.

Nota test runner: il processo Node dentro sandbox completava l'handshake WebSocket ma CDP non restituiva `Page.enable`; lo stesso test fuori sandbox ha completato le interazioni. Il runner usa il metodo storico con fixture caricata direttamente. Nessuna sessione personale Chrome/Edge terminata.

Le note predeploy e precedenti release topologiche restano sotto come storico.

Alla release precedente: API 30/30, Web 9/9, Event Monitor recovery/security/E2E 9/7/1 e Node 4/4; i trasporti notifica reali non erano coperti dall'E2E sintetico. La limitazione CDP è risolta per il gate attuale eseguendo il processo headed fuori sandbox.

## Topologia fisica e indipendenza del core — snapshot predeploy (superato)

Snapshot predeploy iniziale: merged_devices e sentinel_host_status passavano dal caricamento topologico e potevano scrivere default; ora la lettura opzionale non scrive. Il modello distingue porte unmanaged dichiarative e target SPAN dal binding ordinario. La validazione headed completa era passata in una sessione precedente; una ripetizione recente si e' fermata al timeout CDP prima delle interazioni. Vedi ADR-13 e TEST_MATRIX T04/T05.

Questa nota descrive lo snapshot predeploy iniziale; lo stato runtime successivo e' documentato all'inizio di questo file.

## URLhaus Security Collector

Il feed legacy keyless `urlhaus.abuse.ch/downloads/hostfile.txt` non e' piu' utilizzabile: URLhaus richiede un Auth-Key nei download e documenta gli export sotto `urlhaus-api.abuse.ch/v2/files/exports/{AUTH_KEY}/...`. Security Collector `1.1.0-alpha2` e' stato distribuito sul solo container: download riuscito, 563 domini, feed `ok` non obsoleto e API compatibile HTTP 200. La chiave risiede nella configurazione privata NAS (permessi `0600`) e non e' scritta nei log o nello snapshot API. Errori di refresh mantengono dataset e timestamp dell'ultimo successo, con stato e obsolescenza espliciti. Riferimento: [documentazione URLhaus](https://urlhaus.abuse.ch/api/).

Il runtime ha mostrato 15.985 drop kernel su circa 47,29 milioni di pacchetti (circa 0,034%); nei due campioni disponibili i drop non sono aumentati. `alert_queue_overflow` era zero. I campioni CPU successivi non mostrano saturazione persistente; la causa dei drop non e' dimostrata. Nessun tuning Suricata e' stato modificato.

## Security pipeline â€” runtime Collector Alpha6 / Event Monitor Alpha4

Il 22 dicembre sono stati distribuiti Security Collector `1.1.0-alpha5`, Event Monitor `2.0.0-alpha4` e rotazione Suricata 8.0.6. Collector ed Event Monitor usano `/data` su ext4 locale; Event Store e outbox sono in WAL. Gli alert EVE live hanno identita' deterministica, deduplica in finestre di 5 minuti e checkpoint per file/offset. I batch di telemetria non-alert checkpointano ogni 128 righe; ogni alert checkpointa subito dopo l'outbox durable. Event Monitor salva tramite `EventStore.record(event_uuid=...)` e conferma la consegna dopo il commit.

Collector Alpha6 e' stabile; Event Monitor effettivo e' `2.0.0-alpha4`. Si sono osservati 13 file EVE orari; nessuno era piu' vecchio di 30 giorni e pienamente checkpointato, `eve_pruned_total=0`: la retention EVE runtime non ha ancora un caso eleggibile. La retention Event Store e' configurata a 90 giorni, marker presente e zero record eleggibili. I 128 alert risultano persistiti e consegnati, tutti INFO/silent, canali vuoti e FCM/Telegram non richiesti; UUID outbox/Event Store coincidono 128/128, pending/overflow zero. Policy CRITICAL disabilitata, allowlist vuota.

L'unico warning unread osservato nel campionamento precedente era un `incident.batch_notification` ATTENZIONE, `notification_policy=silent`, istantaneo, prodotto da Event Monitor; non era Security. In un campionamento successivo il cursore owner era avanzato oltre quell'evento e non risultavano gruppi unread; il riepilogo corrente e' zero. Nessun record e' stato marcato letto o modificato dalle verifiche; chi ha avanzato il cursore non e' determinabile.

Limiti: 10.000 record pending, 20.000 righe totali, 100.000 identita' di replay; consegnati e seen restano 7 giorni. L'overflow usa uno slot durevole e sospende la lettura; checkpoint non avanza su errore storage. Suricata ruota ogni ora in una directory dedicata con mount RW limitato al sensore e Collector; solo file ruotati oltre 30 giorni e pienamente checkpointati sono candidati alla retention. Il file storico da circa 50,36 GB non viene importato, spostato o cancellato. La copertura snapshot resta parziale durante la finestra di warmup di 24 ore: l'initial scan legacy e' limitato a 64 MiB e non popola l'Event Store con storia pregressa. Event Store conserva Security INFO per 90 giorni solo se creati dopo l'attivazione; nessun record preesistente viene rimosso. I test verificano retention e replay; la prima eliminazione runtime oltre 30 giorni non e' ancora osservabile. Diagnostica `SURICATA ...` resta nella telemetria e non entra nel registro eventi. Allowlist CRITICAL vuota/disabilitata; nessuna notifica Security.

In runtime tre osservazioni Security sono state persistite come `INFO`, `silent`, `instant`, con canali vuoti e severita' Suricata presente nei dettagli; outbox senza pending/overflow e attention-summary senza Security non letti o attenzione. Un evento reale non Security `kuma:8 web.down` e' stato risolto da un RESTORED collegato circa 67 secondi dopo; il batch notifier ha registrato FCM `sent`. Il servizio e' ora UP; la causa del transitorio non e' dimostrata e non lo attribuiamo al codice Security. Il primo comando Compose senza il project name runtime corretto ha fallito prima di ricreare container; il deploy riuscito ha riusato il project esistente `sentinel-metrics`.

## Versione Sentinel API

La baseline pubblicata aveva tag/runtime `7.1-alpha1`, payload `/health` e `core-readiness` a `7.0-alpha3`, e `VERSION` a `7.0-alpha2`. Risolto: `services/sentinel-api/VERSION` e' la fonte unica e `7.1-alpha2` e' stata distribuita. OpenAPI, `/health` e `core-readiness` concordano; verifica e dettagli in [PRODUCTION_BASELINE.md](PRODUCTION_BASELINE.md). Nessuna regressione runtime osservata.

## Event Monitor: differenza rispetto a pre-orphan-fix del 7 novembre 2026

La copia `event_monitor.py.pre-orphan-fix-20261107-190642` sul NAS ha SHA-256 `e9841ad9ad8824a7959535329b4789cd553430e76b2a513741c182c60eedd0ea`, identico al backup locale V2 alpha3. Il file corrente nell'immagine, sul NAS e nel repository ha SHA-256 `079b36e9f6b00cf240dfff6cba337fadc72890ede342ccd068421da945ed9983`.

Il diff introduce `latest_open_monitoring_event_id()`: apre in sola lettura il database eventi, cerca l'ultimo record `system.monitoring_interruption` con `correlation_key = home_system_availability` e `lifecycle_status = open`, e restituisce il relativo ID. Nel percorso di startup gap, `incident_event_id` usa quell'ID se presente; in sua assenza chiama `DB.record(...)` come prima. La funzione restituisce `None` in caso di errore di lettura. Non sono emerse altre modifiche nel diff di questi due file. Non sono stati eseguiti test funzionali sul database di produzione.

## Riproducibilita' del deploy

Il template Compose V2 rappresenta tag e servizi rilevati, ma il file Compose operativo e la configurazione effettiva di Telegraf e Suricata non sono stati importati. Vedere [BASELINE_GAPS.md](BASELINE_GAPS.md). `grafana/grafana:latest`, `louislam/uptime-kuma:1` e `influxdb:2` sono tag mobili: gli ID immagine nel documento di baseline identificano la rilevazione di questa sessione.

L'immagine FRITZ Collector contiene una copia non eseguita di `/app/telegram_bot.py` con SHA-256 `e7abc8d9fe3da3e26399d4c861e5f5bdbe81d6b4dffa7fee6786d6efefbca7cb`, identica alla V1 locale. Il container Telegram Bot dedicato esegue invece la revisione V2 con SHA-256 `7463cf41f0b13259787ebfd506c0b11ff24f0564d144dd5a1d7c1fd8c34f32af`, uguale al file NAS importato. Il Dockerfile comune include entrambi i moduli: ricostruire una delle due immagini dal contesto corrente cambierebbe anche il file non eseguito. Nessuna immagine e' stata ricostruita in questa sessione.

Nel Telegram Bot V2 non compaiono piu' quattro nomi di funzione presenti nella V1 (`pending_devices`, `save_authorized`, `send_new_device`, `unknown_notifier`); compaiono `sentinel_api` e `api_devices`, con chiamate all'API per le operazioni sui dispositivi. Il file importato e' identico a quello eseguito in produzione. L'equivalenza funzionale di tutti i percorsi V1 non e' stata provata con test end-to-end; nessuna ulteriore rimozione o modifica applicativa e' stata effettuata nel consolidamento.

## Validazione Android in Development

Development contiene ora i sorgenti `2.0.0+94` del progetto originale. La correzione separata del test storico che usava `MyApp` permette a `flutter test` di passare (un test). `flutter analyze` non riporta errori, ma termina ancora con 31 warning o informazioni nel codice applicativo; non sono stati corretti in questa fase. La prima build debug e' fallita per il conflitto delle cache incrementali Kotlin fra i dischi `C:` e `D:`. Con due opzioni limitate ad `app/android/gradle.properties`, una nuova build pulita e' riuscita. La versione installata sul telefono e' numericamente `+94` e usa lo stesso certificato della build locale, ma la corrispondenza dei byte dell'APK e il funzionamento con il backend restano da verificare. Vedere [ANDROID_BASELINE.md](ANDROID_BASELINE.md) e [ANDROID_DEVELOPMENT.md](ANDROID_DEVELOPMENT.md).

## Diagnostica ricevuta dall'handoff: incidente Kuma non riconciliato

Le evidenze iniziali dell'handoff sono state poi confermate su API e SQLite. Durante il rollback Alpha2 ha risolto #3085 creando #3126 con durata `175848` secondi; la continuita' DOWN non e' dimostrata e quel valore non e' attendibile. Il deploy Alpha3 del 21 dicembre ha preservato entrambi i record e non ha prodotto ulteriori RESTORED o notifiche duplicate. I dettagli runtime correnti sono in [PRODUCTION_BASELINE.md](PRODUCTION_BASELINE.md).

## Riconciliazione incidenti Kuma - Event Monitor Alpha3

Il primo deploy Alpha3 ha fallito perche' la riconciliazione ripristinava il contatore a zero a ogni ciclo, impedendo a `CONFIRM_RECOVERIES=2` di completarsi. La correzione inizializza il contatore una sola volta e conserva la classificazione iniziale della continuita'. Alpha3 e' stata poi validata su quattro cicli reali, senza nuovi incidenti di servizio, RESTORED o notifiche duplicate; il container e' rimasto stabile.

#3085 e #3126 sono preservati. La durata `175848` secondi di #3085 fu calcolata da Alpha2 durante il rollback senza continuita' DOWN dimostrata: e' storicamente non attendibile. Non e' stata corretta nei record; Alpha3 non ha aggiunto una seconda risoluzione.

## Readiness e topologia V2 da riverificare

L'handoff riporta readiness e completezza topologica non raggiunte in dicembre. Il freeze V1 documenta invece un gate verde nell'agosto 2026: sono stati e versioni diverse, non una contraddizione da risolvere forzando dati. Le misure dettagliate e la topologia privata non sono ripubblicate. Verificare in sola lettura lo stato attuale e le cause dei gate, inclusi attachment e sensore passivo, prima di proporre modifiche.

## Documenti storici e stato corrente

README, changelog e alcuni README di servizio descrivono tappe V1 o Web Panel anteriori alla baseline V2. La [cronologia](PROJECT_CONTEXT.md) distingue freeze preliminare, V1 finale e produzione V2. Non usare una versione storica di README come prova del runtime corrente. Il vecchio handoff Git assumeva un repository privato; la pubblicazione attuale richiede una nuova review di privacy e sicurezza. Le policy V1 di backup e restore, e le funzioni del backlog V2, vanno confermate nel codice prima di essere dichiarate presenti o assenti nella V2.

La documentazione V1 gia' tracciata contiene nomi di apparati e, nella guida installazione, indirizzi LAN esemplificativi. La V1 congelata non e' stata modificata. Prima di un push pubblico occorre decidere come gestire questa esposizione storica, considerando anche la cronologia Git; la scansione dei nuovi documenti non risolve il contenuto gia' presente nella V1. Anche i default topologici nel sorgente API richiedono review separata.

## Topologia interattiva Web - esito release

Il 22 dicembre 2026 sono attivi Sentinel API `7.1-alpha3` e Web Panel `0.21.0-alpha1`. Il Web e' stato ricostruito e ricreato da solo; API `sha256:c30cf62e5b8e801b97b48f92e8a120a43b784c0554eba4a2b5eea142e8495eee` e topologia canonica non sono cambiate. La readiness resta incompleta per le lacune configurative gia' note. Nessuna assegnazione reale e' stata modificata.

Il codice conserva la topologia in Sentinel API, marca i binding legacy `unknown`, salva `manual` dopo conferma e rifiuta porte non `access` o occupate. Web 5/5, Node 4/4 e Chrome headed con fixture isolata da 50 client sono passati. Quattro health check Web hanno restituito HTTP 200/versione `0.21.0-alpha1`; API health/readiness/system-status/attention-summary/network-topology e asset JS HTTP 200. Hash topologia pre/post identico; Web e API running con restart zero, nessun errore recente nei log. FDB non e' esposta dall'API e il dato Reachability non identifica l'AP: nessun auto-binding.


## Topologia Web 0.22.0-alpha1

UI deployata e verificata: quattro health check HTTP 200, API essenziali HTTP 200, restart 0 e topologia canonica invariata. Nessun binding reale modificato.

## Topologia fisica e indipendenza del core — snapshot predeploy (superato)

Il candidato locale API `7.1-alpha4`, Web `0.23.0-alpha1` ed Event Monitor `2.0.0-alpha5` non è distribuito. Le suite sintetiche API, Web, Node ed Event Monitor passano; Edge headed ha verificato il canvas con 50 client e Fullscreen/fallback. Il test integrato percorre inventario, registrazione, Event Monitor ed Event Store senza topologia e verifica due richieste notifica simulate senza duplicati; non prova il trasporto Telegram/FCM runtime. Nessun binding reale o servizio è stato modificato. Resta il preflight, backup e deploy SAFE con verifica runtime.
