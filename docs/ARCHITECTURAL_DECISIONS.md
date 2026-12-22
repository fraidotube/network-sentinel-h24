# Decisioni architetturali riconciliate

## ADR-13 — Topology Independence

La topologia è un'estensione del core e non ne è un prerequisito. Discovery LAN/Wi-Fi, onboarding PENDING/REGISTERED/IGNORED, identità IP/MAC, autorizzazione, registrazione, Reachability, Event Monitor, lifecycle, notifiche Telegram/FCM, controlli Kuma, Wake-on-LAN, accesso Internet, Security e client API/Web/Android restano funzionanti con device non assegnati o topology storage/SNMP indisponibile. Discovery, onboarding, monitoring, associazione fisica e correlazione topologica restano percorsi separati. Un binding modificato, rimosso o rifiutato non cambia registrazione, policy, servizi, storico, notifiche o monitoring. Il backend topologia resta autorevole sui soli legami dichiarati; un errore di lettura non deve scrivere default o simulare recovery. Ogni rilascio topologico richiede test sintetici end-to-end LAN/Wi-Fi dalla discovery alla registrazione senza topologia e test di fallimento/rimozione che provino invarianti del core. Gate bloccante: qualsiasi regressione del core. Nessuna associazione, porta, reachability o telemetria può essere inferita dai nomi o dall'assenza di SNMP. Decisione vincolante dell'utente, 22 dicembre 2026.

Le operazioni topologiche sui dispositivi registrati usano l'endpoint API dedicato `topology-attachment`, separato dall'endpoint monitoring-profile che modifica le policy. Un errore di validazione non scrive; modifica o rimozione dell'attachment non cambia notifiche, controlli servizio o identita' del dispositivo.

Le decisioni seguenti provengono dal [contratto SAFE V1](freeze/NETWORK_SENTINEL_SAFE_CONTRACT_V1.md), dal [freeze finale](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md), dalle note Alpha consultate e dai sorgenti correnti. Sono invarianti da preservare; la presenza di codice V2 e' distinta da una nuova prova runtime. Le fonti esterne sono elencate in [PROJECT_CONTEXT](PROJECT_CONTEXT.md#fonti-consultate).

## ADR-01 — Una sola autorita' per gli incidenti

FRITZ Collector, Reachability, SNMP/Telegraf, Kuma Bridge e Security Collector producono osservazioni tecniche. Event Monitor decide correlazione, severita', lifecycle e notifiche autonome; Event Store conserva la storia, API espone e gestisce operazioni autorizzate. Android, Web Panel e Telegram non classificano nuovamente gli incidenti. Il codice V2 conserva `parent_event_id` e `correlated_child`; il comportamento completo non e' stato ritestato. Fonte: [freeze V1](freeze/NETWORK_SENTINEL_BASELINE_CORE_AND_APP_FREEZE.md), Alpha76, [baseline produzione](PRODUCTION_BASELINE.md).

## ADR-02 — Reachability e Kuma hanno scopi distinti

Reachability governa la raggiungibilita' dei dispositivi. Kuma controlla servizi HTTP/HTTPS, TCP, RTSP e DNS applicativo quando distinto; non deve creare ping duplicati o un inventario parallelo. I monitor Kuma associati a device possono ereditare una dipendenza strutturale; con binding presente e topologia assente non si inventa una correlazione per nome. La nota Alpha69 registra questo caso in test sintetici; il README Kuma Bridge v1.3.0 documenta la rimozione dei ping/notifiche native ridondanti. Verificare lo stato effettivo V2 prima di modificare monitor. Fonte: Alpha69, [guida V1](installation/NETWORK_SENTINEL_H24_GUIDA_INSTALLAZIONE_CREDENZIALI_V1.md), [freeze](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md).

## ADR-03 — Topologia canonica e percorso di osservazione

`network_topology.json` e' la sorgente canonica dei legami. Alpha71 consente piu' dispositivi dietro una sola porta managed solo mediante un nodo `unmanaged_switch`, passivo e privo di monitoraggio proprio. Alpha73 introduce `sentinel_host` come radice del percorso osservato e la porta principale; il watchdog esterno copre la perdita dell'host, che non puo' certificare da solo il proprio spegnimento. Alpha75 usa `nodes[].device_id` per un binding esplicito 1:1 fra nodo infrastrutturale e device registrato, evitando doppia dipendenza. Il codice API corrente contiene i tipi e le validazioni corrispondenti; nessuna topologia privata viene riportata qui. Fonte: Alpha71/73/75, [freeze V1](freeze/NETWORK_SENTINEL_BASELINE_CORE_AND_APP_FREEZE.md).

Un dato mancante o un antenato non osservabile non prova che tutti i target a valle siano guasti. Non inferire attachment da MAC, nome, vicinanza temporale o stato offline. Link fisico, attachment e stato del device sono concetti diversi. La completezza della topologia V2 richiede prova attuale, non i gate verdi storici.

## ADR-04 — Lifecycle e presentazione eventi

Distinguere incidenti aperti, risolti e registrazioni istantanee. ACK/letto non chiude l'incidente e non riduce da solo la severita'. Recovery deve riferirsi all'incidente corretto e preservare storia, timestamp e parent. Alpha76 espone `incident-context` senza dedurre cause nell'app. Alpha83 evita un falso lifecycle per eventi `notification_policy=silent`; Alpha84 usa `event.ui.visible` come decisione autorevole della visibilita'. Sono comportamenti storici da preservare e ritestare in V2. Fonte: Alpha76/83/84, [manifest freeze app](freeze/APP_FEATURE_FREEZE_MANIFEST.md), [problemi noti](KNOWN_ISSUES.md).

## ADR-05 — Onboarding e sensore passivo

V2 Alpha3 definisce `PENDING`, `REGISTERED`, `IGNORED` con azioni coerenti in API, Android, Web e Telegram. Gli ignorati restano nell'inventario ma non entrano automaticamente in topologia o nei conteggi operativi; Event Monitor resta autorita' di `device.discovered`. Il pacchetto Alpha3 e il codice V2 mostrano gli stati e le azioni; il flusso reale completo non e' stato ritestato in questa riconciliazione. La NIC passiva di mirroring non va registrata come normale dispositivo. Il codice API corrente normalizza `role=sensor` con `monitor_link=true`, `expected_up=true`, `device_id=null` e alert sui contatori disattivati; resta da verificare la configurazione operativa effettiva della porta. Fonte: Alpha3, `Codex-Handoff/docs/ARCHITECTURAL_DECISIONS.md`, [baseline produzione](PRODUCTION_BASELINE.md), `services/sentinel-api/app.py`.

## ADR-06 — Sicurezza e gestione

Web Panel e' il piano di management. Nella V1 finale furono introdotti HTTPS, login con password e TOTP, sessione/CSRF, credenziali mascherate e step-up; il piano amministrativo coinvolge API e Maintenance con chiavi separate e nomi di variabile consentiti esplicitamente. Questi sono gate storici, non prova delle sessioni/policy V2 odierne. Security Sensor/Collector alimentano osservazioni e l'API espone `security/summary`; non diventano una nuova autorita' di correlazione. Il watchdog esterno resta indipendente dall'allarmistica interna. Fonte: [freeze finale](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md), `Backup/.../CONTROLLED_REOPEN_V1_ADMIN.md`, [baseline produzione](PRODUCTION_BASELINE.md).

## ADR-07 — Baseline, riproducibilita' e release

V1 resta immutabile; V2 vive su branch dedicato. Manifest dei sorgenti recuperati, test locale e opzioni di build sono distinti. Un tag immagine o un numero di versione non prova identita' dei byte. Template Compose pubblicabili non sostituiscono configurazioni operative; il vecchio handoff Git privato non si applica automaticamente a un repository pubblico. Il restore completo e la rotazione transazionale erano esplicitamente fuori dalla V1: lo stato V2 va accertato nel codice e con test isolati. Fonte: [freeze finale](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md), [backlog V2](roadmap/V2_BACKLOG.md), [lacune](BASELINE_GAPS.md).

## ADR-08 — Security Silent by Default

Le osservazioni Security sono registrazioni tecniche `INFO`, silenziose per default, indipendentemente dalla severita' originale Suricata. Devono conservare i dettagli nativi e non alterare notifiche FCM/Telegram, badge, conteggi non letti o stato operativo. Eventi ripetuti sono deduplicati/aggregati con consegna persistente e idempotente; backlog e overflow devono essere osservabili, mai scartati silenziosamente. L'assenza di alert non costituisce recovery e questa fase non apre incidenti persistenti. Solo una futura policy esplicita ad alta affidabilita' potra' promuovere minacce gravissime a `CRITICO` e produrre notifiche aggregate. Fonte: decisione approvata dall'utente nella fase Security V2.

La selezione delle policy critiche e' per allowlist esplicita di `signature_id`, disabilitata per default; non si deducono firme compromesse dai livelli Suricata. Nessuna notifica Security e' attivata da questa implementazione. Il registro conserva gli INFO per 90 giorni soltanto dalla data di attivazione della policy, senza cancellare righe precedenti; Sentinel Maintenance non disponeva di un hook di retention Event Store, quindi il pruning resta nell'autorita' Event Store/Event Monitor.

La lettura EVE usa una directory dedicata ai nuovi file ruotati, separata dai log storici e dagli altri output Suricata. Il Collector dispone di scrittura solo sulla directory EVE dedicata per applicare la retention dei file completamente checkpointati; il file storico `eve.json` resta nel mount di log esistente e non viene modificato o importato. Suricata mantiene output orario con timestamp; il checkpoint del Collector e' per file e offset.

All'avvio, il Collector ricostruisce la copertura visibile dello snapshot dalla coda (max 64 MiB) del file ruotato piu' recente in memoria, con persistenza alert esplicitamente disabilitata. La scansione snapshot non consegna alert; il flusso persistente resta quello ordinario EVE/checkpoint/outbox.

## ADR-09 — Root portabili per l'installazione V2

Il template separa `SENTINEL_REPO_ROOT` (sorgenti/build context), `SENTINEL_HOST_ROOT` (dati persistenti) e `SENTINEL_CONFIG_ROOT` (secret e configurazioni private). Maintenance riceve i tre path esplicitamente e i suoi script di backup li riusano; configurazione reale e archivi restano fuori da Git. I path sono POSIX e devono essere preparati con permessi mirati. Il template non sostituisce configurazione completa Telegraf/Suricata, regole o provisioning esterno; vedere [V2_INSTALLATION](V2_INSTALLATION.md).

## ADR-10 - Topologia interattiva e provenienza dei binding

`network_topology.json`, gestito dalla Sentinel API, resta l'unica fonte autorevole. Il Web Panel visualizza quel grafo, la telemetria SNMP gia' esposta dall'API e i dispositivi registrati; una modifica manuale passa dagli endpoint di binding esistenti, con sessione/CSRF, conferma esplicita, controllo del target e audit. Un target occupato o una porta non `access` non viene sovrascritta.

I binding portano `assignment_source`: `manual`, `automatic`, `suggested` o `unknown`. Le associazioni storiche prive del campo si presentano come `unknown`; i round-trip dei client precedenti preservano la provenienza dei binding invariati. L'interfaccia attribuisce `manual` soltanto dopo conferma esplicita. Non c'e' discovery automatica in questa release: Reachability fornisce un campo interfaccia ma non l'AP associato; Telegraf raccoglie righe FDB, ma l'API non le espone e la relazione bridge-port/porta fisica e la semantica aging non sono validate. Questi dati non autorizzano auto-binding. Nessun suggerimento viene generato.

La provenienza e' metadato di configurazione, non prova del link fisico o dello stato online. L'assenza del dato resta sconosciuta. Android resta invariato e continua a consumare la stessa topologia API.

## ADR-11 - Presentazione grafica topologia Web V2

Il grafo Web riusa la topologia canonica API: layout, coordinate dei nodi e gruppi di client sono presentazione locale del browser, memorizzata in `localStorage` e separata da binding e link persistenti. Il layout automatico radiale non cambia dati backend; lo spostamento individuale non invia richieste di modifica. Le associazioni continuano a richiedere drag-and-drop, conferma e validazione API. Il raggruppamento riduce l'ingombro ma mantiene il dettaglio dei singoli client selezionabile. Nessun auto-binding e' stato introdotto.


## ADR-12 - Espansione dei gruppi client sulla mappa

I gruppi LAN/Wi-Fi si espandono in nodi individuali radiali nel canvas. Raggruppa client ripristina il nodo aggregato; piu' gruppi possono restare aperti. Coordinate ed espansione restano locali al browser, separate dai binding API. Associa apre un unico modulo condiviso sotto la griglia dei non assegnati; conferma, validazione e protezione porte restano invariate.

## ADR-14 — Fonti e semantica degli stati topologici

Reachability resta la fonte di raggiungibilita' dei dispositivi solo quando fornisce uno stato esplicito. Un managed switch puo' mostrare `SNMP osservato` se l'API di metriche restituisce un oper_status acquisito nella finestra dei 10 minuti; configurazione SNMP `verified` da sola non indica disponibilita'. Dato assente o fuori finestra resta sconosciuto, non down. Lo switch unmanaged non eredita lo stato dei client. Sentinel Host usa il runtime locale restituito da `sentinel-host-status`; il watchdog esterno e' mostrato separatamente e non autocertifica il runtime interno. Per SPAN, l'oper_status SNMP della porta descrive il link configurato, mentre lo stato del processo Suricata resta sconosciuto finche' un'API esistente non lo espone; snapshot/EVE sono telemetria e non prova di processo attivo. I gruppi distinguono `mixed` da `unknown` e riportano conteggi per stato. Nessuno di questi campi modifica topologia canonica, readiness, discovery o lifecycle.
