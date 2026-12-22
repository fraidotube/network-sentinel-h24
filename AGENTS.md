# Network Sentinel H24 — istruzioni operative permanenti

Questo repository contiene la V1 congelata come base Git e la baseline V2 in consolidamento su `develop/v2`. Prima di lavorare leggere [contesto](docs/PROJECT_CONTEXT.md), [decisioni](docs/ARCHITECTURAL_DECISIONS.md), [requisiti](docs/FUNCTIONAL_REQUIREMENTS.md), [metodo SAFE](docs/SAFE_WORKFLOW.md), [matrice test](docs/TEST_MATRIX.md), [problemi noti](docs/KNOWN_ISSUES.md) e [roadmap](docs/ROADMAP.md). Le istruzioni dell'utente per la fase corrente definiscono il perimetro autorizzato; i documenti storici non autorizzano da soli deploy o modifiche.

## Preflight e fonti

- Verificare branch, HEAD, working tree, manifest, versioni e file interessati. Preservare modifiche preesistenti. Non usare reset, clean Git o force push per comodita'.
- Distinguere comportamento osservato ora, sorgente corrente, test storico, documento storico, ipotesi e requisito proposto. Un test V1 non dimostra lo stato V2. In caso di conflitto raccogliere evidenze e documentarlo; non scegliere arbitrariamente.
- La V1 e' congelata al tag `v1.0.0` e al commit `f702b73`; il freeze precedente e' `v1.0.0-freeze`. Non modificare tag o baseline. I backup e il progetto Flutter originale sono fonti in sola lettura.
- La baseline server e Android recuperata, i relativi hash e le lacune sono in [PRODUCTION_BASELINE](docs/PRODUCTION_BASELINE.md), [BASELINE_MANIFEST](docs/BASELINE_MANIFEST.sha256), [ANDROID_BASELINE](docs/ANDROID_BASELINE.md) e [BASELINE_GAPS](docs/BASELINE_GAPS.md). File di test e opzioni di build locali sono distinti dai sorgenti recuperati.

## Existing Implementation First (obbligatoria)

Prima di qualsiasi progettazione, correzione o implementazione, per ogni componente presente o futuro:

- Verificare baseline Git, documentazione, decisioni architetturali, sorgenti e test pertinenti; consultare cronologia Git e runtime quando necessario.
- Classificare le funzionalita' come complete, parziali, predisposte o mancanti, citando evidenze concrete e distinguendo fatti da ipotesi. Non presumere l'assenza senza verifica.
- Riutilizzare e completare quanto esiste prima di introdurre componenti. Vietate duplicazioni, riscritture ingiustificate e regressioni.
- Limitare l'analisi alle fonti pertinenti e riutilizzare evidenze gia' acquisite per contenere il consumo di token.

## Security Silent by Default (obbligatoria)

- Ogni osservazione Security resta `INFO` e silenziosa per default, indipendentemente dalla severita' originale Suricata. Non deve generare notifiche FCM/Telegram, badge, non letti o cambiamenti dello stato operativo.
- Conservare la severita' e i dettagli nativi Suricata per consultazione tecnica. Solo una futura policy esplicita, ad alta affidabilita' e verificata potra' promuovere minacce gravissime a `CRITICO` e richiedere notifiche aggregate.
- L'assenza di alert non prova un recovery; non creare incidenti persistenti o risoluzioni senza una decisione e una prova positiva specifiche.
- Limitare volume tramite deduplica/aggregazione persistente, mantenendo consegna idempotente, backlog e overflow osservabili; nessuno scarto silenzioso.

## Topology Independence (obbligatoria)

- La topologia è un'estensione del sistema, mai un prerequisito per discovery LAN/Wi-Fi, onboarding PENDING/REGISTERED/IGNORED, identità IP/MAC, autorizzazione, registrazione, Reachability, Event Monitor, lifecycle, notifiche Telegram/FCM, controlli Kuma, Wake-on-LAN, accesso Internet, Security Collector/Sensor, API, Android o Web.
- Un device nuovo o senza binding continua a essere identificato, notificato, registrato e monitorato secondo le policy esistenti. Errori topologici, storage indisponibile o SNMP assente non possono bloccare o alterare il core.
- Mantenere separati discovery, onboarding, monitoring, associazione fisica e correlazione topologica. Una modifica, rimozione o errore di binding non modifica registrazione, policy, servizi, storico, notifiche o monitoring del device.
- Ogni cambiamento topologico deve includere regressioni end-to-end sintetiche LAN e Wi-Fi dal rilevamento alla registrazione senza topologia, oltre a prove di modifica, rimozione, rifiuto e storage indisponibile. Qualsiasi regressione del core blocca il deploy.
- Non inferire attacchi, porte o link per compensare dati mancanti. SNMP indisponibile significa telemetria non disponibile, non assenza di collegamento fisico.

## Invarianti architetturali

- Event Monitor resta l'autorita' centrale per correlazione, severita', lifecycle e notifiche autonome. Event Store persiste; API espone e gestisce operazioni autorizzate; App, Web Panel e Telegram sono interfacce della stessa logica. Non aggiungere un motore parallelo.
- Reachability governa la raggiungibilita' dei dispositivi. Kuma e' ausiliario per controlli applicativi HTTP/HTTPS, TCP, RTSP e DNS distinto. Non aggiungere ping Kuma ridondanti o un secondo inventario dispositivi.
- Topologia e binding espliciti sono la fonte delle dipendenze strutturali. Non inferire cause o attachment da nomi, stato offline o semplice coincidenza temporale. Dato mancante non equivale a guasto; separare perdita di osservazione e guasto del target. Riconoscimento evento e risoluzione sono distinti.
- Il Web Panel e' un livello di gestione, non una seconda autorita' di monitoring. Security Collector e sensore forniscono osservazioni, non sostituiscono Event Monitor. Il watchdog esterno resta indipendente dall'allarmistica interna.
- Per ogni modifica valutare impatto su API, Event Monitor, persistenza, topologia, Reachability, Kuma, sicurezza, Web, Android, Telegram e notifiche; preservare contratti esistenti salvo decisione esplicita.

## Metodo e autorizzazioni

- Applicare la modifica minima su sorgenti completi correnti, senza refactoring opportunistico, funzioni inventate o micro-fix non documentati. Definire file, rollback e test pertinenti prima di un intervento con effetti.
- Eseguire autonomamente il lavoro locale nel perimetro autorizzato. Deploy, restart, migrazioni/database, operazioni distruttive, installazione app, commit e push seguono l'autorizzazione della fase. Accesso tecnico a NAS/SSH/sudo non implica permesso di modifica. Non aggirare rifiuti del sandbox.
- Prima di qualunque operazione in produzione: preflight, backup coerente, piano rollback, verifica delle dipendenze e test mirati. Non riavviare servizi come primo passo diagnostico. Per SQLite live usare un metodo di backup coerente con WAL, non una semplice copia.
- Android ufficiale: `app/` del repository. Usare il JDK di Android Studio per Gradle nel solo progetto/sessione. La build debug `2.0.0+94` e' validata; test dispositivo e release restano separati. ADB soltanto sul package Sentinel; niente altre app, dati personali, disinstallazione o clear data senza istruzione esplicita.
- Il repository e' segnalato pubblico: non includere secret, env reali, chiavi, profili WireGuard, database, log, dump, topologia privata, identificativi personali o percorsi locali sensibili. Scansione mirata, revisione manuale del diff e controllo dei file candidati a Git prima di pubblicare. Una regex non prova assenza assoluta.
- Riportare test con exit code e limiti, file modificati, diff, rischi, lacune e stato Git. Non dichiarare una funzione validata perche' compila. Aggiornare documentazione e manifest quando cambiano fatti verificati.

Fonti storiche consultate e loro limiti sono elencati in [PROJECT_CONTEXT](docs/PROJECT_CONTEXT.md#fonti-consultate). Il [contratto SAFE V1](docs/freeze/NETWORK_SENTINEL_SAFE_CONTRACT_V1.md) e la [V1 finale](docs/freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md) restano riferimenti storici; non sostituiscono il codice o il runtime V2.
