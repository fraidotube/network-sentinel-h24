# Roadmap riconciliata

Ordine di lavoro proposto sulla base delle [fonti](PROJECT_CONTEXT.md#fonti-consultate), delle [lacune](BASELINE_GAPS.md) e dei [problemi noti](KNOWN_ISSUES.md). Questo documento non autorizza deploy, modifiche al database, installazione app, commit o nuove funzionalita'. Ogni fase richiede scope, evidenza e autorizzazione appropriata.

## P0 — Chiudere la baseline e la prova locale

1. Completare la revisione dei file candidati al repository pubblico, compresi sorgenti V1 gia' tracciati, configurazioni Firebase e riferimenti infrastrutturali. Verificare manifest e diff; commit/push soltanto nella fase autorizzata.
2. Eseguire i test Android V2 sul dispositivo in una fase separata: prima piano di aggiornamento che preservi dati e firma, poi avvio, connessione API, schermate e WireGuard secondo [matrice](TEST_MATRIX.md). La build debug e la compatibilita' del certificato sono gia' verificate; il funzionamento UI non lo e'.
3. Raccogliere in sola lettura stato V2 attuale di readiness, topologia, servizi e incidenti, evitando di pubblicare identificativi privati. Il gate V1 verde non vale come gate V2.

## P1 — Diagnosi dei difetti riportati

1. Riprodurre in fixture il caso di incidente Kuma rimasto aperto riportato dall'handoff; tracciare Event Store, Event Monitor e recovery senza attribuire una causa presunta. Correggere il codice solo dopo test di regressione. Una eventuale riconciliazione DB di produzione e' intervento distinto e autorizzato.
2. Risolvere separatamente le tre versioni discordanti di Sentinel API, dopo inventario dei consumer e test degli endpoint; non cambiare versioni per far apparire coerente una baseline.
3. Verificare con evidenza reale la copertura topologica e i gate readiness; non aggiungere attachment fittizi o forzare lo stato verde. Verificare mapping della porta sensore passiva.

## P2 — Riproducibilita' e regressioni

1. Verificare Compose, Telegraf, Suricata, build e provisioning in ambiente isolato. Separare template pubblicabili da configurazione operativa e valutare pin delle immagini terze parti mobili.
2. Rieseguire la matrice di parita' API/App/Web/Telegram: onboarding, lifecycle, notifiche, controlli Kuma, sicurezza e management. Per azioni con effetti reali usare fixture, staging o autorizzazione mirata.
3. Verificare backup/restore su ambiente isolato, integrita' dati e rollback. Valutare warning Flutter, test aggiuntivi e firma release come lavori separati.

## Backlog storico da riesaminare

Il [backlog V2 originario](roadmap/V2_BACKLOG.md) e la [guida V1](installation/NETWORK_SENTINEL_H24_GUIDA_INSTALLAZIONE_CREDENZIALI_V1.md) elencano restore completo, backup logico InfluxDB, rotazione transazionale dei token/chiavi e revisione autorevole di `POWER_SAVING`. Sono confini della V1, non prova che tali funzioni manchino ancora o siano approvate per la prossima implementazione. Verificare lo stato V2 nel codice, le dipendenze e la priorita' con l'utente prima di pianificare interventi.
