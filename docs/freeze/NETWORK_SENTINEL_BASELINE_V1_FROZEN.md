# NETWORK_SENTINEL_BASELINE.md

## Stato documento

**Progetto:** Network Sentinel H24  
**Stato:** CORE FROZEN + APP FEATURE FROZEN — BASELINE VERIFICATA  
**Data:** 2026-08-08  
**Scopo:** fonte canonica dello stato tecnico corrente del progetto prima del `CORE FROZEN`.

Questo documento deve essere aggiornato quando cambiano in modo rilevante:
- architettura;
- versioni;
- responsabilità dei componenti;
- policy operative;
- topologia;
- stato della matrice test;
- baseline stabile;
- roadmap;
- vincoli di sicurezza;
- procedure di backup/restore;
- modalità di accesso remoto;
- pannello amministrativo.

Non usare questo file come sostituto dei sorgenti. In caso di conflitto:
1. prevale il comportamento reale verificato;
2. poi i sorgenti correnti;
3. poi questo documento;
4. poi la memoria conversazionale.

---

# 1. Contratto Network Sentinel Safe

Per ogni macroblocco:

- partire dall’ultima baseline stabile;
- architettura globale invariata salvo modifica esplicitamente necessaria;
- nessuna logica parallela;
- nessuna duplicazione di monitoring, correlation, severity, lifecycle o notifiche;
- nessuna invenzione di endpoint, metriche, file, stati, versioni o risultati;
- nessun refactoring fuori perimetro;
- modificare solo ciò che serve;
- fornire file completi, evitando patch shell fragili;
- assets dell’app intoccabili salvo richiesta esplicita;
- mantenere configurazioni, dati persistenti, topologia e policy;
- ricreare soltanto i container interessati;
- verificare versioni, `/health`, sintassi/import e contenuto pacchetti;
- non includere segreti, runtime, database, `.env` reali o assets nei pacchetti;
- `missing data != failure`;
- uno stato non verificabile deve essere rappresentato come `Non verificabile`, non come guasto;
- topologia autorevole per dipendenze e correlazione;
- policy utente autorevole per l’impatto del dispositivo;
- UI deve usare il tema globale centralizzato;
- se una strada è fragile o architetturalmente sbagliata: dire **NO** e proporre la strada corretta;
- distinguere sempre:
  - verificato staticamente;
  - compilato;
  - avviato;
  - verificato runtime;
  - test reale eseguito dall’utente.

Priorità:
**correttezza > sicurezza > architettura > velocità > completezza**.

---

# 2. Architettura globale canonica

```text
Reachability ─┐
Kuma bridge ──┤
Ports SNMP ───┤
Metrics NAS ──┤
Topology ─────┤
              ↓
     Sentinel Event Monitor
  correlation · severity · lifecycle
              ↓
     centralized incident/event
        ├─ event registry/app
        ├─ Telegram
        └─ Android FCM
```

Principi:

- le sorgenti producono **stato tecnico**;
- **Event Monitor** è l’unica autorità autonoma per:
  - correlazione;
  - severity;
  - lifecycle;
  - notifiche;
- API espone/persiste;
- app visualizza e invia azioni;
- Telegram Bot mantiene comandi/interazioni, ma non decide autonomamente gli eventi di stato;
- Grafana è visualizzazione, non autorità di notifica;
- Uptime Kuma è motore ausiliario per controlli applicativi;
- Healthchecks è watchdog esterno indipendente.

---

# 3. Uptime Kuma

Uptime Kuma NON deve duplicare il Reachability dei dispositivi.

Consentiti:
- HTTP/HTTPS;
- TCP applicativo;
- RTSP;
- DNS solo quando realmente utile come controllo separato.

Non usare Kuma per:
- ping dispositivo generico;
- secondo sistema parallelo di gestione;
- decisioni autonome di severity/notifica.

Nell’app:
- niente “Ping Kuma”;
- i monitor Kuma compaiono come **Controlli servizio**.

---

# 4. Healthchecks esterno

Esiste già un watchdog esterno Healthchecks.io per CeccaNAS.

Ruolo:
- rilevare il caso in cui il NAS/Sentinel sia realmente irraggiungibile dall’esterno;
- inviare Telegram indipendentemente dal NAS locale.

Principi:
- chiave Healthchecks read-only solo server-side;
- mai nel codice Flutter;
- stato mostrato nell’app quando API è raggiungibile;
- `external_authoritative = true`;
- non modifica lo stato globale interno di Sentinel;
- non entra nell’Event Monitor;
- se Healthchecks non è raggiungibile dall’API: `Non verificabile`.

---

# 5. Topologia canonica

La topologia Sentinel rappresenta il **percorso di osservazione**, non la gerarchia generica della LAN.

```text
CeccaNAS [Sentinel Host / observation root]
  ↓ primary Sentinel port 5
SwitchPrincipale
  ├ port2 → Telecamera Ingresso
  ├ port3 → Telecamera Scale
  ├ port4 → CeccaBox [router]
  │          └ Wi‑Fi devices
  ├ port6 → SwitchSala [unmanaged passive]
  │          └ CeccaHomePC
  └ port7 → Fritz!Box Camera Ospiti / dispositivo downstream
```

Nodi principali:
- CeccaNAS → `sentinel_host`;
- SwitchPrincipale → switch SNMP;
- CeccaBox → router;
- SwitchSala → `unmanaged_switch`.

La topologia risulta attualmente:
- completa;
- 1 Sentinel Host;
- host collegato;
- 0 dispositivi non assegnati;
- 0 link incompleti.

---

# 6. Policy dispositivi

Notifiche e impatto sono indipendenti.

Impatto:
- `none` → Nessun impatto;
- `info` → Solo informazione;
- `warning`;
- `critical`.

Regole:
- `none`: può notificare, ma non influenza Home/attenzione;
- `info`: evento INFO visibile, nessuna attenzione globale;
- `warning`: attenzione globale amber;
- `critical`: attenzione globale magenta;
- la policy utente è autorevole.

Dipendenze:
- wired → porta/nodo strutturale;
- Wi‑Fi → router/AP selezionato;
- passive → unmanaged switch + upstream;
- servizi Kuma → ereditano la dipendenza del dispositivo associato.

---

# 7. Version matrix corrente

| Componente | Versione corrente | Stato |
|---|---:|---|
| App Android | `1.0.0+84` | stabile corrente |
| Sentinel API | `6.26-alpha1` | attiva |
| Sentinel Event Monitor | `1.18.0` | attivo |
| FRITZ Collector | `4.8.0` | attivo |
| Telegram Bot | `4.8.0` | attivo |
| Reachability | `1.0.1` | attivo |
| Kuma bridge | `1.3.0` | attivo |
| Maintenance | `1.0.0` | attivo |
| Telegraf | `1.36` | attivo |
| Uptime Kuma | `1` | attivo/healthy |
| InfluxDB | `2` | attivo |
| Grafana | `latest` | attivo |

API `/health` verificata:
```text
service = sentinel-api
version = 6.26-alpha1
mode = controlled-write
```

FRITZ Collector espone versione autorevole runtime tramite:
```text
/data/collector_status.json
producer.service = fritz_collector
producer.version = 4.8.0
```

---

# 8. Core Readiness

Endpoint:
```text
GET /api/v1/core-readiness
```

Scopo:
riepilogo amministrativo read-only, non motore di monitoring.

A sistema sano, verificato:
- `configuration_ready = true`
- `freeze_candidate = true`
- `operational_state = up`
- topologia completa
- Event Monitor autorevole
- Telegram configurato
- Android FCM configurato
- 1 device Android registrato
- Internet `up`
- DNS `up`
- Monitoring `up`
- Services `up`
- Watchdog `up`
- Critical `0`
- Warning `0`

Principi esposti:
- `notification_authority = event_monitor`
- `missing_data_is_failure = false`
- `external_watchdog_affects_internal_alarm_state = false`

Bugfix API v6.26:
- `operational_state` ora deve riflettere anche `active_attention`;
- un critical attivo mantiene stato `critical` anche se ACK;
- warning attivo → `warning`.

Conferma runtime del caso sano: eseguita.
Conferma runtime del ramo warning/critical dopo v6.26: ancora da completare nella matrice.

---

# 9. Eventi e lifecycle

Event Monitor è l’autorità.

Lifecycle:
- Attivo;
- Riconosciuto;
- Risolto.

ACK:
- `acknowledged != resolved`;
- un critical riconosciuto resta critical finché la sorgente reale non recupera;
- l’ACK resta nello storico anche dopo recovery.

Eventi tecnici/audit:
- `notification_policy = silent`;
- non sono incidenti;
- non devono mostrare falso lifecycle;
- `ui.visible` è la decisione autorevole della visibilità.

App Alpha84:
- con “Mostra eventi tecnici” OFF:
  - audit INFO riusciti nascosti;
  - correlated child nascosti come eventi autonomi;
  - errori reali/attenzioni restano visibili;
- con ON:
  - tutti i record disponibili vengono mostrati.

---

# 10. Correlazione causale

Per incidenti strutturali:

```text
causa primaria
    ↓
percorso di osservazione
    ↓
conseguenze correlate
    ↓
lifecycle
```

Le conseguenze devono avere:
- `parent_event_id`;
- `notification_policy = correlated_child`;
- niente notifica autonoma;
- niente attenzione autonoma.

---

# 11. Modalità notturna / Quiet Mode

Quiet Mode:
- monitoraggio continua;
- Event Monitor continua;
- eventi continuano a essere registrati;
- Telegram silenziato;
- Android FCM silenziato;
- nessuna disattivazione del monitoring.

Test finale Quiet Mode: ancora da completare.

---

# 12. Modalità emergenza

UI:
- card dedicata coerente con Modalità notturna;
- icona sempre presente;
- attivazione con conferma;
- disattivazione con scelta di ripristino stato precedente.

Architettura:
- nessuna logica parallela;
- usa endpoint e policy esistenti.

Bugfix API v6.25:
- evita scritture FRITZ!Box ridondanti durante restore;
- legge lo stato corrente;
- scrive solo quando stato corrente != snapshot;
- verifica il risultato di `set_wan_access`;
- `states_restored` aumenta solo per modifiche verificate.

Test reale Emergency ON/OFF:
**PASS**
- restore finale `completed`;
- `errors = []`.

---

# 13. Informazioni sistema

La pagina mostra:
- versione app;
- versione API;
- versione Event Monitor;
- versione FRITZ Collector;
- stato piattaforma;
- topologia;
- watchdog;
- prontezza core.

Non inventare versioni non esposte da sorgenti autorevoli.

---

# 14. Host Sentinel

CeccaNAS è:
- radice di osservazione;
- `sentinel_host`;
- non trattato come normale device Reachability;
- il suo “self reachability” interno viene ignorato.

Pagina Host Sentinel:
- observation path;
- platform services;
- hardware;
- watchdog esterno;
- nessun grafico NAS duplicato;
- Grafana resta per approfondimento.

---

# 15. Grafici porte

Pipeline:
```text
Switch SNMP → Telegraf → InfluxDB → API → Flutter
```

Unità:
- bit/s;
- kbit/s;
- Mbit/s;
- Gbit/s.

Port graphs considerati maturi.
Focus principale: switch ports.
NAS deep telemetry resta su Grafana.

---

# 16. Matrice finale core — stato corrente

## PASS

### 16.1 Baseline tecnica pre-freeze
PASS:
- container attivi;
- API health;
- core readiness;
- Event Monitor;
- FRITZ Collector;
- topologia;
- pipeline notifiche;
- watchdog;
- servizi essenziali.

### 16.2 Porta 2 / Telecamera Ingresso — DOWN
PASS.

Verificato:
- causa primaria:
  `SwitchPrincipale — Telecamera ingresso`;
- severity warning;
- Home amber;
- percorso:
  `CeccaNAS → Porta principale Sentinel 5 → SwitchPrincipale → Porta 2`;
- 3 conseguenze:
  - dispositivo Telecamera Ingresso;
  - Web;
  - RTSP;
- tutte correlated child;
- una sola attenzione globale;
- una sola notifica Android;
- una sola notifica Telegram.

### 16.3 Porta 2 / Telecamera Ingresso — RECOVERY
PASS.

Verificato:
- porta UP;
- Web UP;
- RTSP UP;
- device ONLINE;
- conseguenze risolte;
- evento principale risolto;
- durata circa 4m39s;
- Home verde;
- una sola notifica recovery per canale.

### 16.4 CeccaPad — Critical
PASS.

Verificato:
- policy Critical;
- notifiche ON;
- Wi‑Fi → CeccaBox;
- OFFLINE → evento CRITICO;
- Home magenta;
- Android + Telegram;
- `critical = 1`;
- `critical_unacknowledged = 1`.

### 16.5 CeccaPad — ACK
PASS.

Verificato:
- `acknowledged = true`;
- timestamp ACK mantenuto;
- Home resta magenta;
- evento resta attivo;
- `critical_unacknowledged = 0`;
- ACK latency circa 3m12s;
- ACK non equivale a recovery.

### 16.6 CeccaPad — Critical recovery
PASS.

Verificato:
- OFFLINE → ONLINE;
- lifecycle `resolved`;
- ACK mantenuto nello storico;
- durata circa 7m7s;
- Home verde;
- critical `0`;
- recovery Android + Telegram.

### 16.7 CeccaPad — Solo informazione DOWN
PASS.

Verificato:
- `severity = INFO`;
- `impact = info`;
- evento visibile;
- notifiche abilitate;
- Home resta verde;
- `operational_state = up`;
- warning `0`;
- critical `0`.

---

# 17. Matrice finale core — completamento

Dopo la baseline pre-freeze sono stati completati e verificati anche:

### 17.1 CeccaPad — Solo informazione RECOVERY
PASS.
- OFFLINE → ONLINE;
- lifecycle risolto;
- Home rimasta verde;
- nessun warning/critical globale.

### 17.2 Quiet Mode
PASS completo.
- monitoring attivo;
- eventi DOWN/UP registrati;
- Telegram silenziato;
- Android FCM silenziato;
- recovery registrato anche con Quiet Mode attivo;
- nessun arresto del monitoring.

### 17.3 Unmanaged / passive topology
PASS completo.
CeccaHomePC dietro SwitchSala:
`CeccaNAS → Porta Sentinel 5 → SwitchPrincipale → Porta 6 → SwitchSala → Segmento unmanaged → CeccaHomePC`.
- nessun falso evento `SwitchSala down`;
- evento device corretto;
- recovery corretto.

### 17.4 Missing data != failure / Non verificabile
PASS completo tramite arresto controllato InfluxDB.
- InfluxDB stesso correttamente CRITICO/DOWN;
- metriche dipendenti → null / Non verificabile;
- porte SNMP → stato non disponibile, NON false DOWN;
- NAS metrics → non verificabili;
- Kuma / Reachability / topologia indipendenti continuano;
- nessuna cascata falsa;
- recovery completo dopo riavvio InfluxDB.

### 17.5 Restart controllati
PASS:
- Reachability;
- FRITZ Collector;
- Event Monitor;
- Sentinel API.
Tutti tornati operativi con versioni attese e senza eventi fantasma.

### 17.6 core-readiness v6.26 — critical runtime
PASS.
Con criticità InfluxDB attiva:
- `operational_state = critical`;
- `active_attention.critical = 1`;
- `critical_unacknowledged = 1`;
- `monitoring = critical`.
Il bugfix v6.26 è quindi verificato runtime.

---

# 18. Stato pre-freeze finale

La matrice funzionale del core è COMPLETATA.

Restano soltanto attività di confezionamento:
1. confermare il sistema tornato sano dopo l'ultimo test InfluxDB;
2. creare snapshot reale sul NAS con Compose corrente;
3. aggiornare questo documento a `CORE FROZEN`;
4. conservare manifest e source snapshot;
5. nessuna nuova funzione nel core.

---

# 19. Cosa NON toccare

Salvo bug reale:

- Event Monitor architecture;
- centralized notification authority;
- device policy model;
- topology model;
- Sentinel Host model;
- Healthchecks independence;
- port graph pipeline;
- ACK lifecycle;
- incident causality;
- app global theming;
- event `ui.visible` authority;
- Kuma structural correlation;
- Emergency restore logic appena corretta;
- FRITZ Collector authoritative version reporting.

---

# 20. WireGuard — pianificato DOPO core freeze

WireGuard NON fa parte del core di monitoring.

Ruolo:
**access layer dell’app Android**.

Obiettivo:
```text
apertura app
→ prova API NAS locale
→ se raggiungibile: LAN normale
→ se non raggiungibile e WireGuard configurato:
     attiva tunnel
     attende VPN
     riprova API
```

Principi:
- niente monitoring parallelo;
- niente Event Monitor coinvolto;
- API non deve “sapere” se richiesta arriva da LAN o VPN;
- notifiche FCM/Telegram restano indipendenti dalla VPN;
- VPN on-demand per uso app;
- comando manuale Connect/Disconnect;
- Android `VpnService` / integrazione WireGuard da verificare tecnicamente al momento dell’implementazione;
- configurazione privata mai nel repository;
- chiave privata mai nell’API;
- storage Android protetto.

Sequenza prevista:
```text
CORE FROZEN
→ WireGuard access layer
→ test remoto LAN/4G/5G
→ app feature freeze
```

---

# 21. Pannello web amministrativo — pianificato

Dopo WireGuard.

Ruolo:
- amministrazione;
- backup/restore;
- rotazione password;
- API key;
- secrets;
- configurazione avanzata;
- stato servizi;
- audit.

L’app Android resta principalmente:
- monitoraggio;
- eventi;
- operazioni quotidiane;
- emergenza;
- WOL;
- accesso Internet;
- accesso remoto WireGuard.

---

# 22. Backup / restore

Backup attuale:
- operational;
- restore SSH-only.

Obiettivo futuro pannello web:
- restore amministrativo;
- conferme forti;
- audit;
- nessuna esposizione indiscriminata dei secret.

Prima del CORE FROZEN:
- snapshot sorgenti;
- Compose corrente;
- manifest versioni;
- documentazione;
- verifica assenza secret.

---

# 23. File / percorsi principali

Compose:
```text
/share/Container/network-sentinel-config/docker-compose.env.yml
```

ENV:
```text
/share/Container/network-sentinel-config/config/sentinel.env
```

Docker project:
```text
sentinel-metrics
```

API app source:
```text
/share/Container/sentinel-api/app.py
```

FRITZ Collector source:
```text
/share/Container/sentinel-fritz-influx/fritz_influx.py
```

Gli assets locali Flutter sono canonici:
**NON includerli nei pacchetti generati salvo richiesta esplicita.**

---

# 24. Sicurezza / secrets

Non inserire in:
- prompt;
- README;
- baseline;
- ZIP;
- repository;
- codice Flutter;

i seguenti dati reali:
- SENTINEL_API_KEY;
- maintenance key;
- Telegram token;
- Firebase credentials;
- Healthchecks API key;
- WireGuard private key;
- password;
- `.env` reali.

Le chiavi devono restare nei canali/configurazioni previste.

---

# 25. Strategia di freeze

`CORE FROZEN` significa:

- il motore centrale viene considerato completo;
- niente nuove funzioni nel core;
- niente refactoring gratuito;
- consentiti solo bugfix verificati.

Il freeze comprende:
- monitoring;
- Reachability;
- Kuma;
- SNMP;
- topology;
- Event Monitor;
- severity;
- correlation;
- lifecycle;
- notifications;
- Host Sentinel;
- Healthchecks;
- API core.

WireGuard viene dopo come access layer.

---

# 26. Strategia di handoff nuova chat

Prima di aprire una nuova chat:

1. aggiornare questo file;
2. completare la matrice;
3. creare snapshot sorgenti;
4. generare prompt master handoff;
5. generare manifest file;
6. creare ZIP source-only;
7. nessun asset;
8. nessun secret;
9. indicare esplicitamente:
   - verificato;
   - da verificare;
   - non toccare;
   - prossimo passo.

Prompt operativo già definito:
**“NETWORK SENTINEL H24 — PREPARAZIONE HANDOFF NUOVA CHAT”**

Se in futuro WireGuard, pannello web o nuove componenti rendono quel prompt incompleto, deve essere aggiornato prima dell’handoff.

---

# 27. Regola finale

Questo file è la baseline canonica del progetto, ma non autorizza deduzioni.

Se una informazione non è verificata:
**NON inventarla.**

Se un componente non espone un dato autorevole:
**Non verificabile.**

Se una modifica rischia di creare logica parallela:
**NO.**

Se il codice stabile non deve essere toccato:
**non toccarlo.**

# 28. Dichiarazione CORE FROZEN

**Data:** 2026-08-08  
**Stato:** VERIFICATO

Gate finale verificato:
- `configuration_ready = true`
- `freeze_candidate = true`
- `operational_state = up`
- topologia completa
- Internet `up`
- DNS `up`
- Monitoring `up`
- Services `up`
- Watchdog `up`
- Critical `0`
- Warning `0`
- Critical unacknowledged `0`
- API `/health` = `6.26-alpha1`
- snapshot NAS creato:
  `/share/Container/network-sentinel-config/freeze-snapshots/CORE-FREEZE-20260808-093156`
- archivio NAS creato:
  `/share/Container/network-sentinel-config/freeze-snapshots/CORE-FREEZE-20260808-093156.tar.gz`

Da questo punto il core Network Sentinel è congelato.

Sono consentiti sul core:
- bugfix reali e verificati;
- correzioni di sicurezza;
- aggiornamenti strettamente necessari alla compatibilità.

Non sono consentiti senza riapertura esplicita del core:
- nuove logiche di monitoring;
- nuove autorità di severity/correlation/lifecycle;
- nuovi sistemi autonomi di notifica;
- refactoring architetturali;
- duplicazioni di funzioni già centralizzate.

WireGuard viene trattato come **access layer dell’app**, esterno al core congelato.
Il pannello web amministrativo viene trattato come **management layer**, senza sostituire le autorità già definite nel core.

# 29. APP FEATURE FREEZE — WireGuard e UX finale

**Data:** 2026-08-08  
**Versione app:** `1.0.0+90`  
**Stato:** MATRICE APP COMPLETATA

## 29.1 WireGuard access layer
Verificato realmente su dispositivo:
- import configurazione `.conf`;
- consenso VPN Android;
- connect/disconnect manuale;
- routing reale verso Sentinel fuori LAN;
- auto-connect fuori LAN;
- retry API;
- background/resume;
- ownership manuale vs auto-managed;
- disconnect del tunnel auto-managed su uscita esplicita;
- nessuna riaccensione dopo il fix race;
- riapertura app con auto-connect nuovamente funzionante.

## 29.2 Fast access probe
Alpha90:
- endpoint `/health`;
- timeout 2 s;
- solo API LAN baseline;
- nessuna interpretazione dello stato applicativo;
- fallback WireGuard solo su errore di trasporto;
- test reale 4G: PASS.

## 29.3 Header e Home
- titolo `Network Sentinel` centrato;
- azioni rapide su seconda riga;
- indicatore VPN in header;
- rimosse le grandi card duplicate Quiet/Emergency;
- indicatori compatti mostrati solo quando una modalità è attiva;
- test visivo e funzionale: PASS.

## 29.4 Regola post-freeze
L'app 1.0.0+90 è la baseline candidata al feature freeze.
Dopo il freeze sono ammessi solo bugfix reali, sicurezza e compatibilità necessaria.
Il prossimo sviluppo previsto è il pannello web amministrativo, esterno alle autorità del core congelato.



# 30. Dichiarazione APP FEATURE FROZEN

**Data:** 2026-08-08  
**Versione app:** `1.0.0+90`  
**Stato:** VERIFICATO

Build release reale completata:
- comando: `flutter build apk --release`
- output: `build\app\outputs\flutter-apk\app-release.apk`
- dimensione: `76154905` byte
- timestamp: `08/08/2026 13:02:25`
- SHA256 APK: `E81051137696A8D051E34FE0063400CA6AE67C6A1BC444BDC95367AA5516DB8B`

Da questo punto:
- CORE = FROZEN
- APP FEATURE SET = FROZEN
- nuove funzioni non devono essere aggiunte al core o all'app salvo riapertura esplicita della baseline;
- sono ammessi bugfix reali, sicurezza e compatibilità strettamente necessaria;
- il prossimo macroprogetto è il pannello web amministrativo, separato dalle autorità del core.

Il pannello web non deve:
- diventare una seconda autorità di monitoring;
- duplicare correlation/severity/lifecycle;
- generare notifiche autonome parallele;
- sostituire Event Monitor;
- esporre secret in chiaro;
- modificare il core congelato per comodità se può usare endpoint/strumenti già esistenti.

Il pannello web può:
- offrire funzioni amministrative;
- gestire backup/restore con conferme forti;
- mostrare health/versioni/configurazioni;
- supportare rotazione controllata di credenziali;
- fornire audit amministrativo;
- usare il layer di accesso già definito senza alterare il monitoring.
