# Changelog

## Interactive Network Topology - semantica stati Alpha9 validata 22/12/2026

- Web Panel `0.23.0-alpha9`: legenda coerente con gli stati runtime; evidenza SNMP e runtime locale distinguibili, stato misto amber e stato sconosciuto grigio. Nessuno stato viene dedotto da telemetria assente o obsoleta.
- Test Web Python 12/12, Node 4/4 e Chrome headed/CDP su fixture sintetica da 50 client PASS. Deploy SAFE del solo Web Panel; health HTTPS 200/Alpha9, container running/restart 0.
- Readiness e topologia invariate; nessuna associazione reale, configurazione fisica o altro container modificato.

## Interactive Network Topology — semantica stati Alpha8 validata 22/12/2026

- Web Panel `0.23.0-alpha8` distingue Reachability, evidenza SNMP recente, runtime locale Sentinel, heartbeat esterno, stati misti e stati sconosciuti. Lo switch unmanaged resta non verificabile senza telemetria diretta.
- I gruppi mostrano online/offline e gli altri stati; SPAN mostra separatamente l'oper stato della porta e il riepilogo Collector. Lo stato runtime Suricata resta non verificabile perché l'API esistente non lo espone; la Reachability dell'endpoint NIC non viene usata.
- Test: Web Python 12/12, Node 4/4; Chrome 159 headed/CDP PASS su fixture sintetica da 50 client, inclusi stati gruppi, host, SNMP, SPAN e dettagli. Nessuna associazione reale modificata.
- Deploy SAFE del solo Web Panel: quattro health check HTTPS 200/Alpha8, restart 0, log senza ERROR/CRITICAL/Traceback; API e topologia invariati, readiness completa. Backup privato Compose/immagine Alpha7 e rollback verificato.
- CDP: runner storico, Chrome headed con `--user-data-dir` temporaneo e URL fixture diretto. Nel sandbox il WebSocket si connette ma i comandi CDP non ricevono risposta; avviare il test fuori sandbox e non collegarsi al profilo personale.

## Interactive Network Topology UI — deploy Alpha6 validato 22/12/2026

- Web Panel `0.23.0-alpha6`: altezza mappa dinamica; hint assoluto escluso dalla griglia per non riservare una riga vuota. Drawer compatto/assente se vuoto; filtro persistente per soli Wi-Fi offline, contatori e gruppi riflettono i client visibili, ma il pallino gruppo aggrega tutti i client reali.
- Stati apparati separano Reachability, configurazione SNMP e presenza di telemetria; valori sconosciuti restano grigi. Nessun impatto su inventario, binding o readiness.
- Chrome 159 headed/CDP con profilo isolato, fixture 50 client e 2 non assegnati: filtro 50→47, gruppo interamente offline nascosto insieme al link, preferenza mantenuta al reload, client ripristinati alla successiva lettura dati, responsive 390px, drawer vuoto, stati, layout, associazione, errore storage e screenshot PASS. Python Web 10/10 e Node 4/4.
- Deploy SAFE limitato a `sentinel-web-panel`; quattro health check Alpha6, API essenziali HTTP 200, topologia 4 nodi/3 collegamenti e readiness completa; associazione unmanaged porta 5 e target SPAN presenti. Gli altri container non sono stati ricreati.
- Il timeout CDP in sandbox è stato isolato: handshake WebSocket completato ma nessuna risposta CDP a `Page.enable`; fuori sandbox lo stesso gate passa. Ripristinato il runner storico che carica direttamente la fixture. La fixture conta i client escludendo l'endpoint sensore.

## Topology Independence e modello fisico — deploy validato 22/12/2026

- ADR-13 e AGENTS.md rendono vincolante l'indipendenza del core da binding, SNMP e storage topologico.
- Sentinel API 7.1-alpha6 introduce l'endpoint dedicato agli attachment; Web Panel 0.23.0-alpha3 lo usa senza modificare le policy notifiche. Event Monitor 2.0.0-alpha5 resta invariato in questo deploy.
- Test locali: API 30/30, contratto versione 2/2, Web 9/9, Event Monitor recovery/security/E2E 9/7/1 e Node 4/4. Trasporti Telegram/FCM reali non esercitati dal test sintetico.
- Deploy SAFE limitato ad API e Web, entrambi HTTP 200 e restart 0; readiness runtime vera. Backup SQLite online con quick_check ok.
- Configurazione esplicita: cinque porte unmanaged dichiarate, zero porte SNMP, client manuale su porta 5; endpoint SPAN separato dal binding ordinario. Nessun dato di link o binding inferito.
- Il gate headed precedente su fixture era passato; l'ultima ripetizione si e' fermata prima delle interazioni per timeout CDP Page.enable.

## Topology Independence e modello fisico — snapshot predeploy (superato)

- Formalizzata in AGENTS.md e ADR-13 l'indipendenza del core da binding, SNMP e storage topologico.
- Sentinel API candidata `7.1-alpha4`: lettura topologia senza inizializzazione nel percorso inventario/readiness, porte unmanaged dichiarative, porta fisica opzionale per segmenti passivi e destinazione SPAN distinta dall'attachment device; errori/rifiuti non mutano il binding chiamante.
- Web Panel candidato `0.23.0-alpha1`: editor apparati unmanaged, selezione destinazioni/porte compatibili, porte occupate non selezionabili, readback dopo salvataggi, icone basate su categoria reale e endpoint SPAN visibile senza comparire tra i non assegnati.
- Event Monitor candidato `2.0.0-alpha5`: un errore topologia non riconcilia come recovery un drift storico.
- Test locali: API 22/22, contratto versione 2/2, Web 7/7, Node 4/4, Event Monitor recovery 9/9, Security 7/7 e integrazione Topology Independence 1/1. Edge headed su profilo temporaneo ha verificato 50 client, layout, etichette, gruppi, selezione, spostamento/persistenza, associazione sintetica, Fullscreen/fallback e gestione errori. Il test integrato simula l'invio Telegram/FCM e non prova i trasporti runtime. Nessun deploy, backup runtime o modifica delle associazioni reali eseguiti.

## V2 - 21/12/2026

## Security pipeline - 22/12/2026

### Security Collector 1.1.0-alpha6
- Corretto l'initial scan dello snapshot: legge fino a 64 MiB della coda del file EVE ruotato piu' recente e popola solo lo snapshot in memoria (`persist_alert=false`); questa scansione non persiste alert nell'Event Store.
- Test mirato aggiunto; Collector 17/17 test e Event Monitor 15/15 test superati.
- Deploy del solo Collector: immagine `sha256:44bfdee2dad0ed15377affaa15507cf14886c0519c8a0f6463f0875413434a07`; stabile per quattro cicli, restart 0. Security API HTTP 200, URLhaus `ok`/fresh, outbox senza pending/overflow.
- 128 osservazioni Event Store verificate `INFO/silent`, canali vuoti e FCM/Telegram non richiesti; UUID outbox/Event Store in corrispondenza 128/128, zero warning/critical Security attivi. Nessun altro container ricreato.

## Web Panel 0.21.0-alpha1 - 22/12/2026

- Raffinata la topologia grafica con layout radiale, icone compatte per tipologia, nodi spostabili, zoom/pan, fit e fullscreen.
- Posizioni e gruppi espansi sono salvati solo nel browser, separati dai binding autorevoli API. Client raggruppati e drawer non assegnati richiudibile riducono l'ingombro; dettaglio su selezione.
- Mantenuti drag/drop con conferma, guard delle porte non-access, linee LAN/Wi-Fi e funzionalita' precedenti. Nessun auto-binding e nessuna modifica Android.
- Web test 5/5, Node 4/4 e Chrome headed con fixture sintetica da 50 client passati. Deploy del solo Web Panel; API e topologia invariati, quattro health check HTTP 200 e restart count zero.

### Template di installazione V2
- Root repository, dati e configurazione privata separati e configurabili; rimossa la dipendenza `/share/Container` dal template Maintenance. I backup usano `SENTINEL_HOST_ROOT` e i contesti Compose restano relativi al checkout.
- Telegraf usa hostname e agent SNMP da variabili d'ambiente; valori locali non inseriti nel template. Aggiunta [guida installazione V2](docs/V2_INSTALLATION.md).
- Maintenance sorgente/template `1.1.2`; runtime resta `1.1.1` e non e' stato ricreato. Compose template validato dal parser QNAP con placeholder; nessun servizio avviato.

### Security Collector 1.1.0-alpha5 / Event Monitor 2.0.0-alpha4
- Consegna persistente EVE → outbox SQLite → Event Store, deduplica aggregata e checkpoint per file; checkpoint batch per telemetria non-alert e immediato per ogni alert persistito.
- Suricata ruota EVE ogni ora in una directory dedicata; la retention rimuove soltanto file ruotati e completamente checkpointati dopo 30 giorni. Il file storico `eve.json` resta intatto.
- Retention Event Store di 90 giorni soltanto per nuovi Security INFO; policy CRITICAL disabilitata e allowlist vuota. Nessuna notifica Security.
- Runtime: URLhaus `ok`/fresh, Event Store `quick_check=ok`, outbox senza pending/overflow, API Security/attention/system-status HTTP 200 e servizi `up`.
- Il container Monitor e gli altri servizi non sono stati ricreati nell'aggiornamento Alpha5; Collector e Monitor stabili con restart count zero.

### Security Collector 1.1.0-alpha2
- Correzione URLhaus con Auth-Key da `SECURITY_URLHAUS_AUTH_KEY`, conservazione dell'ultimo feed valido, timestamp del successo e stato di obsolescenza espliciti.
- Ricreato esclusivamente `sentinel-security-collector`; download autenticato riuscito, 563 domini, feed `ok` e non obsoleto.
- API `/api/v1/security/summary` HTTP 200; campi precedenti conservati e nuovi campi disponibili. Container stabile (`restart=0`), nessun errore di refresh e nessun altro servizio ricreato.

### Sentinel API 7.1-alpha2
- Centralizzata la versione applicativa in `services/sentinel-api/VERSION` e distribuita ricreando solo `sentinel-api`.
- OpenAPI, `/health` e `core-readiness` espongono `7.1-alpha2`; payload consumati da Android e Web Panel verificati compatibili.
- Container stabile (`restart=0`), tutti i servizi essenziali `up`, attenzione attiva assente; altri container invariati.

### Event Monitor 2.0.0-alpha3
- Deploy del solo Event Monitor completato e validato per quattro cicli consecutivi; API operativa, kuma:8 UP e nessun nuovo incidente di servizio o evento RESTORED attribuibile al monitor.
- Backup SQLite online verificato integro prima del deploy. #3085 e #3126 sono rimasti invariati.
- La durata `175848` secondi registrata da Alpha2 per #3085 resta storicamente non attendibile: la continuità DOWN non è dimostrata e il record non è stato alterato.

## V1 Frozen — 08/08/2026

### Core
- Core Network Sentinel congelato e verificato.
- API 6.26-alpha1.
- Event Monitor 1.18.0.
- Collector FRITZ 4.8.0.
- Reachability 1.0.1.
- Kuma Bridge 1.3.0.
- Maintenance 1.0.0.

### App
- Alpha90 / 1.0.0+90.
- WireGuard manuale.
- WireGuard automatico fuori LAN.
- Fast probe `/health`.
- Lifecycle VPN auto-managed.
- Header definitivo.
- Home cleanup.
- Build APK release completata e verificata.

### Freeze
- CORE FROZEN.
- APP FEATURE FROZEN.
- Prossimo sviluppo: Web Panel amministrativo.

## Interactive Network Topology - deploy V2

- API `7.1-alpha3`: aggiunta provenance persistente dei binding; dati preesistenti `unknown`, round-trip client precedenti preservati; association manuale confermata. Porte SPAN/sensor e ruoli non-access protetti.
- Web Panel `0.20.0-alpha1`: mappa SVG con selezione, dettagli, zoom/pan, stato porte SNMP, dispositivi registrati non assegnati e drag/drop con conferma; API canonica invariata come autorita'.
- Test: API 9/9 (7 regressioni topologiche), Web 5/5, test DOM Node e Chrome grafico con fixture isolata (zoom, pan, selezione, drag/drop, conferma, storage error, reload, porte riservate) superati.
- Runtime: API `7.1-alpha3`, Web Panel `0.20.0-alpha1`; health e API GET 200, componenti operativi `up`, attenzione attiva 0, topologia pre/post identica. Backup e rollback disponibili; nessun altro container ricreato.
- Immagini: API `sha256:c30cf62e5b8e801b97b48f92e8a120a43b784c0554eba4a2b5eea142e8495eee`; Web `sha256:17ae607364384a627d92e92fccfd17d265ec899c3ba14a132bd7ebb7618fd348`.
- Hash dei sorgenti e documentazione del delta: [TOPOLOGY_RELEASE_MANIFEST](docs/TOPOLOGY_RELEASE_MANIFEST.sha256).
- Nessun auto-binding Wi-Fi/LAN: FDB non e' esposta dall'API e non e' validata la mappatura; il dato Reachability non identifica l'AP.

## Web Panel 0.22.0-alpha1 — 22/12/2026
- I gruppi LAN/Wi-Fi si espandono sulla mappa in client individuali radiali, selezionabili e spostabili; l'azione singola "Raggruppa client" ripristina il nodo aggregato.
- Espansione contemporanea e posizioni dei singoli client persistono solo nel browser, senza scritture alle associazioni canoniche.
- I dispositivi non assegnati restano in una griglia compatta; "Associa" apre il modulo condiviso a tutta larghezza con campi affiancati e annullamento/salvataggio.
- Mantenute conferma, drag & drop e protezione porte. Chrome headed con fixture isolata fino a 50 client: PASS; deploy del solo Web Panel verificato con quattro health check HTTP 200, restart 0 e topologia canonica invariata.
