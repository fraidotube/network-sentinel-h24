# Contesto e provenienza delle conoscenze

Riconciliazione del 22 dicembre 2026. Network Sentinel H24 osserva rete, servizi e sicurezza, registra incidenti e offre interfacce Android, Web e Telegram. La V1 e' una release congelata; la baseline V2 Security e riproducibilita' e' pubblicata su `develop/v2` al commit `3ff1f42`. Questo documento distingue le prove storiche dallo stato verificato durante il consolidamento.

## Sequenza verificabile

| Tappa | Evidenza | Portata |
| --- | --- | --- |
| 8 agosto 2026: core/app feature freeze | [baseline freeze](freeze/NETWORK_SENTINEL_BASELINE_CORE_AND_APP_FREEZE.md), [manifest app](freeze/APP_FEATURE_FREEZE_MANIFEST.md), copia identica in `Final/network-sentinel-app-feature-freeze-20260808-safe-no-assets/` | Core API 6.26-alpha1, Maintenance 1.0.0, Android 1.0.0+90. La matrice V1 riporta test reali di causalita', Quiet Mode, dati non verificabili e WireGuard. |
| 9 agosto 2026: V1 finale | [freeze finale](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md), [blocco changelog](../CHANGELOG_V1_FINAL_BLOCK.md), guida V1 finale | Riapertura controllata del piano amministrativo: API 6.27-alpha1, Maintenance 1.1.1, Web Panel 0.15.0-rc1. Gate finale e backup dichiarati verificati nella documentazione storica. Tag `v1.0.0`, commit `f702b73`. |
| 9 agosto 2026: V2 Alpha3 | `Backup/network-sentinel-v2-alpha3-device-onboarding/.../README_ALPHA3.md` | Onboarding PENDING/REGISTERED/IGNORED su API, Web, Android e Telegram; Event Monitor non modificato nel pacchetto. Lo snapshot Alpha3 non rappresenta la produzione di dicembre. |
| 20-22 dicembre 2026: baseline V2 | [baseline produzione](PRODUCTION_BASELINE.md), [manifest](BASELINE_MANIFEST.sha256), [baseline Android](ANDROID_BASELINE.md) | 59 file server recuperati, 48 confrontati con immagini attive; Android `2.0.0+94`; pubblicati Security Collector Alpha6, Event Monitor Alpha4 e documentazione/template. |

La documentazione freeze registra **test storici V1**: per esempio porta a monte e conseguenze correlate, critical con ACK distinto da recovery, Quiet Mode senza fermare il monitoring, perdita metriche come `Non verificabile`, e WireGuard manuale/automatico. Queste prove non equivalgono a test runtime V2. La build Android V2 e' stata verificata, ma le schermate, la connessione API e il lifecycle sul telefono non sono ancora stati testati dopo l'importazione.

## Stato V2 e limiti della prova

La rilevazione di produzione e gli ID immagine sono in [PRODUCTION_BASELINE](PRODUCTION_BASELINE.md). Sono stati osservati API, Event Monitor, Web Panel, Security Collector/Sensor, Telegram, FRITZ, Reachability, Kuma Bridge, Maintenance e componenti metriche. La discrepanza storica delle versioni API e' stata allineata e distribuita come `7.1-alpha2`; vedere [KNOWN_ISSUES](KNOWN_ISSUES.md). I file Compose/Telegraf/Suricata operativi non sono completamente riproducibili dal repository; vedere [BASELINE_GAPS](BASELINE_GAPS.md).

Nel codice corrente si trovano endpoint `core-readiness`, `incident-context` e `security/summary`, stati onboarding, nodi topologici `sentinel_host`/`unmanaged_switch`, `parent_event_id`/`correlated_child`, pagina Sicurezza e WireGuard Android. La presenza dei percorsi nel codice non dimostra i risultati dei flussi end-to-end V2. Per Maintenance il codice locale espone backup e gestione controllata delle credenziali, mentre un restore completo non risulta fra le route ispezionate; non e' stato eseguito alcun test di restore.

Un handoff del 20 dicembre riporta un incidente Kuma aperto non riconciliato e readiness/topologia incompleta. Si tratta di **diagnostica riportata**, non riverificata in questa fase sul NAS. Identificativi, tempi, target e dettagli di topologia restano nel pacchetto esterno `Codex-Handoff/docs/KNOWN_ISSUES_HANDOFF.md`, fuori dalla documentazione pubblicabile. Non dedurre la causa del difetto dai soli record riportati.

## Conflitti e superamenti

- [README principale](../README.md) e [CHANGELOG](../CHANGELOG.md) descrivevano il freeze preliminare dell'8 agosto come stato corrente. La V1 finale del 9 agosto e la V2 di dicembre sono tappe successive; non confrontare le versioni senza data.
- [Handoff Web](handoff/WEB_PANEL_HANDOFF_STATE.md) parlava del Web Panel come prossimo sviluppo, mentre la V1 finale include gia' Web Panel 0.15.0-rc1 e la V2 osservata usa 0.19.0-alpha1. Il principio `management layer` resta valido; il piano di implementazione iniziale e' storico.
- [Manifest Git privato V1](handoff/GIT_PRIVATE_RELEASE_MANIFEST.md) presupponeva un repository privato e chiedeva il Compose reale. Il repository attuale e' segnalato pubblico: il Compose operativo non e' stato importato e il template sanificato non prova installabilita' completa.
- Le note Alpha69/71/73/75/76 documentano soprattutto verifiche offline e test consigliati. La matrice freeze successiva riporta alcuni test reali V1. La V2 richiede una nuova validazione, senza inventare esiti.
- La nota Alpha90 iniziale elenca test sul telefono ancora da eseguire; il successivo [manifest app freeze](freeze/APP_FEATURE_FREEZE_MANIFEST.md) registra che quei test sono stati completati. La sequenza temporale spiega la differenza; non e' una prova di regressione V2.

## Fonti consultate

Fonti nel repository, leggibili anche dopo il commit: [contratto SAFE V1](freeze/NETWORK_SENTINEL_SAFE_CONTRACT_V1.md), [baseline freeze](freeze/NETWORK_SENTINEL_BASELINE_CORE_AND_APP_FREEZE.md), [freeze finale](freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md), [handoff Web](handoff/WEB_PANEL_HANDOFF_STATE.md), [backlog V2](roadmap/V2_BACKLOG.md), [guida installazione V1](installation/NETWORK_SENTINEL_H24_GUIDA_INSTALLAZIONE_CREDENZIALI_V1.md), [changelog V1](../CHANGELOG_V1_FINAL_BLOCK.md), [baseline produzione](PRODUCTION_BASELINE.md), [baseline Android](ANDROID_BASELINE.md), oltre ai sorgenti correnti API, Event Monitor, Android, Web, Kuma Bridge e Maintenance. La guida in `Final/Network-Sentinel-H24-Guida-Installazione-Credenziali-V1-Finale.md` e' identica per SHA-256 alla copia nel repository; il manifest app in `Final/` e' identico alla copia in `docs/freeze/`.

Fonti esterne al repository, consultate senza modificarle:

- `Codex-Handoff/AGENTS.md`, `README_HANDOFF.md` e tutti i sette documenti sotto `Codex-Handoff/docs/`.
- `Backup/network-sentinel-alpha69-structural-kuma-dependencies-safe-no-assets/LEGGIMI-ALPHA69.txt`, e le note analoghe Alpha71, Alpha73, Alpha75, Alpha76, Alpha82 e Alpha90 nei rispettivi pacchetti.
- Note Alpha60 (policy dispositivi), Alpha68 (audit notifiche), Alpha83–84 (lifecycle/visibilita' eventi), Alpha85-r3–Alpha89 (WireGuard), e `Backup/network-sentinel-v2-alpha3-device-onboarding/.../README_ALPHA3.md`.
- `Backup/network-sentinel-android-alpha17-notification-center/README.txt`, note storiche Notifier/Event Monitor Notification Center, `Backup/network-sentinel-reachability-v1.0.1-filtered/README.txt`, `Backup/network-sentinel-kuma-bridge-v1.3.0-finalize-and-reconcile/README.txt`, `Backup/network-sentinel-maintenance-v1/.../README.md`.
- README Web Panel v0.11.1 e v0.12.0, pacchetto V1 Admin Security v0.13.0 e `CONTROLLED_REOPEN_V1_ADMIN.md`; guida e manifest freeze nella directory `Final/`.

Le note `Backup/` e `Final/` sono evidenze storiche esterne al repository; i nomi dei pacchetti non sono test runtime correnti. I riferimenti a tali pacchetti sono testuali per evitare link Git non risolvibili. Dati di accesso e dettagli dell'ambiente locale restano fuori da questi documenti.

## Lacune informative residue

- L'handoff non contiene l'esportazione integrale delle conversazioni. Le note Alpha spesso riportano controlli statici e test consigliati, non output runtime. Per V2 Alpha3 il README descrive un gate onboarding da eseguire, non ne certifica l'esito nel dicembre 2026.
- Non e' disponibile una specifica storica completa dei filtri/alert Security. Il flusso EVE → Collector/outbox → Event Store e' stato osservato in runtime: 128 UUID corrispondenti e persistenti, tutti `INFO/silent`, coda drenata; l'installazione completa su host nuovo e i criteri CRITICAL restano non validati e disabilitati.
- Lo stato attuale dell'incidente Kuma, della readiness, della topologia e delle notifiche non e' stato riverificato sul NAS durante questa fase documentale.
- L'APK installato e la build locale hanno stessa versione numerica e stesso certificato, ma non e' stata verificata l'identita' dei byte ne' l'interfaccia V2 sul telefono.
- Il codice API gia' presente nel repository contiene default topologici con nomi e indirizzi della rete locale. Non sono stati modificati per il divieto di interventi ai sorgenti; richiedono review di privacy prima di un push pubblico.
