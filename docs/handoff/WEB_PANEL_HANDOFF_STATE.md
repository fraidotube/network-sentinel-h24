# NETWORK SENTINEL H24 — HANDOFF STATE PER WEB PANEL

Data handoff: 2026-08-08

## Stato progetto
- CORE FROZEN.
- APP FEATURE FROZEN.
- App stabile: 1.0.0+90.
- Release APK buildata realmente e checksum registrato.
- WireGuard access layer completato e verificato.
- Prossimo sviluppo: pannello web amministrativo.

## Architettura congelata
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

## Autorità
- Event Monitor: unica autorità per correlation/severity/lifecycle/notifiche autonome.
- API: espone/persiste e controlla operazioni autorizzate.
- App: display/actions/access layer.
- Web panel: management layer, NON nuova autorità operativa.

## Obiettivo Web Panel
Costruire una console amministrativa separata per:
- health e versioni;
- stato servizi/componenti;
- configurazioni amministrabili;
- backup;
- restore con conferme forti;
- audit;
- eventuale rotazione credenziali/secret mediante procedure controllate;
- diagnostica amministrativa.

## Non deve
- duplicare Home/app;
- diventare secondo Event Monitor;
- introdurre notifiche autonome;
- duplicare Reachability/Kuma/SNMP;
- inventare stati;
- trattare missing data come failure;
- esporre secret in chiaro;
- richiedere modifiche al core frozen se non strettamente necessarie e motivate.

## Sicurezza
- autenticazione amministrativa forte;
- sessioni sicure;
- CSRF protection se applicabile;
- secret mai inviati al client salvo stretta necessità;
- operazioni distruttive con conferma forte;
- audit di ogni operazione amministrativa;
- restore non deve poter essere eseguito accidentalmente;
- backup deve avere preflight/verifica.

## Primo macroblocco consigliato
Non implementare subito backup/restore.
Prima:
1. definire architettura web panel;
2. inventario endpoint API già disponibili;
3. identificare quali funzioni richiedono nuovi endpoint amministrativi;
4. separare read-only da controlled-write;
5. definire autenticazione/sessione;
6. creare skeleton read-only con health/versioni/core readiness.

Solo dopo testare le azioni amministrative.
