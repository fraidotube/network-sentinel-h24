# Matrice di test e stato delle prove

**PASS V1** indica un risultato riportato nei documenti freeze del 2026; **presenza V2** indica solo codice o artefatto trovato; **aperto** richiede nuova prova. La matrice e' un piano di regressione, non autorizza test fisici, scritture, installazioni o deploy. Le fonti sono in [PROJECT_CONTEXT](PROJECT_CONTEXT.md#fonti-consultate); i dettagli Android sono in [ANDROID_DEVICE_TESTING](ANDROID_DEVICE_TESTING.md).

| ID | Scenario e criterio | Evidenza acquisita | Stato V2 |
| --- | --- | --- | --- |
| B01 | Baseline: branch, V1 immutabile, provenienza e hash | Baseline pubblicata su `develop/v2` al commit `b451101`; manifest verificato | PASS |
| B02 | Riproducibilita' server: Dockerfile, Compose, Telegraf, Suricata e provisioning | Build context/Dockerfile/COPY verificati; Compose template validato dal parser QNAP con placeholder; root dati/config/repository parametrizzate | Installazione/build completa su host Linux isolato aperta; file Telegraf/Suricata e feed/rules specifici restano provisioning |
| B03 | Stato essenziali, watchdog e readiness coerenti con osservazioni | Gate verde riportato nel freeze V1 | Stato runtime V2 da riverificare |
| E01 | Servizio UP→DOWN→UP: un incidente logico e recovery coerente | Event Monitor V1 e test storici; codice V2 presente | Regressione V2 aperta |
| E02 | Restart con incidente aperto e startup gap: niente duplicati o recovery inventato | Diff novembre documentato in [KNOWN_ISSUES](KNOWN_ISSUES.md) | Fixture e test V2 aperti |
| E03 | Due incidenti aperti sullo stesso entity: non lasciare orfani, non chiudere altri record | Sintomo riportato nell'handoff esterno, non riverificato qui | Priorita' diagnostica; fixture necessaria |
| E04 | Perdita di osservazione: target a valle `Non verificabile`, no falsa cascata | PASS V1 con sorgente metriche fermata, nel freeze | Regressione V2 aperta |
| E05 | Guasto topologico a monte: root/child, parent, dedup notifiche e recovery | PASS V1 su porta e device nel freeze; Alpha69/71/73/75/76 documentano modello | Regressione V2 aperta |
| E06 | ACK/letto distinto da risoluzione e severita' | PASS V1 critical/ACK/recovery nel freeze | Regressione V2 aperta |
| E07 | Notifiche Telegram/FCM/center, categorie, Quiet/Emergency e dedup | PASS V1 Quiet Mode, notifiche e recovery; Alpha17/68 | Regole e consegna V2 aperte |
| D01 | Onboarding PENDING→IGNORED→PENDING e REGISTERED coerente su client, nessuna auto-topologia | Alpha3 descrive test richiesto e codice V2 espone azioni | Test end-to-end V2 aperto |
| D02 | Policy impatto e notifiche per-device indipendenti | Alpha60 e freeze V1 | Regressione V2 aperta |
| D03 | Reachability separata dai controlli Kuma; niente ping/notification duplicate | V1 finale e Kuma Bridge v1.3.0 storici | Monitor attivi V2 da verificare |
| T01 | Binding persistente, origine manual/legacy, client precedente e nessuna sostituzione di porta riservata | Test sintetici API 7/7: salvataggio/rilettura, legacy unknown, round-trip e porta sensor protetta | PASS; runtime topologico invariato |
| T02 | Sensore SPAN passivo senza binding di device | Test API rifiuta binding diretto su role sensor; configurazione reale del mirror invariata | PASS protezione codice; config runtime da verificare separatamente |
| S01 | Security summary API/App/Web coerente con collector e sensore | Runtime Alpha6/Alpha4: Collector riceve EVE, URLhaus autenticato `ok`/fresh, 128 alert persistiti e API Security HTTP 200 | PASS API/Collector/Event Store; installazione end-to-end su host nuovo aperta |
| S02 | Security silenziosa: restart/replay/rotazione/checkpoint/retention, deduplica, overflow, INFO senza notifiche/non letti/attenzione | Test locali Python 3.13: Collector 17/17, Event Monitor 15/15. Runtime: 13 file EVE ruotati, retention 30/90 giorni configurata e zero record/file eleggibili, UUID coda/Event Store 128/128 consegnati, tutti INFO/silent, canali vuoti, Telegram/FCM non richiesti; Event Monitor Alpha4, policy CRITICAL disabilitata. | PASS consegna/persistenza/silenzio; cancellazione a scadenza non ancora osservata |
| T03 | Auto-binding Wi-Fi/LAN solo con prova affidabile | Nessun AP associato disponibile da Reachability; FDB Telegraf non esposta dall API e mapping bridge-port non validato | Non implementato, deliberatamente |
| W02 | Web topologia SVG radiale, selezione/dettagli, zoom/pan/fit/fullscreen, nodi spostabili, drop e conferma | Web 5/5; Node 4/4; Chrome headed 159 su fixture sintetica (50 client assegnati, 2 non assegnati); linee LAN/Wi-Fi, drawer chiuso, assenza scrollbar mappa, gruppi, persistenza locale dopo reload, separazione drag/spostamento, conferma, storage error e porta sensor protetta; API GET HTTP 200 | PASS; runtime topologia identica pre/post, nessuna assegnazione reale; screenshot in TEMP locale |
| W03 | Browser reale: rendering, pan/zoom, drop e conferma | Chrome 159 grafico, profilo temporaneo/CDP; fixture sintetica; screenshot locale fuori Git | PASS fixture; UI runtime protetta non modificata |
| A06 | Compatibilità Android con campi provenance additivi | Android resta invariato; parser mappa JSON e payload topologia canonico preservato | PASS statico; nessun rebuild Android |
| M01 | Backup e preflight, checksum reale; restore solo in ambiente isolato | Gate backup PASS V1 finale; nessun restore totale V1 | Backup V2 e restore da verificare separatamente |
| W01 | Web HTTPS, login/TOTP, sessione/CSRF, step-up e permessi | Gate reali V1 finale; Web V2 recuperato | Regressione sicurezza V2 aperta |
| A01 | Flutter pub get, analyze, test e APK debug; package/versione/firma | `pub get` e un test PASS; analyze 31 avvisi senza errori ma exit 1; build debug PASS, firma compatibile | PASS tecnico; warning aperti |
| A02 | Avvio su telefono e connessione API V2 | Verifica automatizzata ADB/API: build debug +94 installata preservando i dati, avvio e comunicazione con API 7.1-alpha2 | PASS automatizzato nella sessione Android; 10/10 prove manuali confermate dall'utente, aggregate |
| A03 | Dashboard, dispositivi, eventi, topologia, servizi, sicurezza, impostazioni | Navigazione e rendering verificati tramite ADB/UI e coerenza dati API | PASS automatizzato; 10/10 prove manuali confermate dall'utente, senza dettaglio per singolo caso |
| A04 | WireGuard manuale, auto fuori LAN, background/resume, uscita e riapertura | Implementazione presente; stato tunnel letto; il dettaglio per scenario delle 10 prove manuali non e' disponibile | Conferma utente 10/10 complessiva; copertura specifica non attribuibile |
| A05 | Aggiornamento senza perdita dati | Firma debug compatibile; installazione +94 preservando dati e configurazioni | PASS automatizzato; 10/10 prove manuali confermate dall'utente |
| G01 | Pubblicazione: diff, secret scan, riferimenti, commit/push | Deploy runtime validato; manifest SHA-256 e `git diff --check` verificati; review mirata del delta e degli artefatti superata | PASS release corrente |

I casi con effetti reali vanno eseguiti solo su fixture/staging o con autorizzazione specifica e rollback. Un test di porta, VPN, notifica o restore puo' alterare il servizio; non usarlo come semplice controllo di lettura. Il difetto di lifecycle riportato nell'handoff richiede prima una fixture riproducibile, non una modifica diretta del database.
