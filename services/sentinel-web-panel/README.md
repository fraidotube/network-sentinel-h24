# Network Sentinel H24 — Web Panel v0.11.1-alpha1

Questa e' una nota storica della release v0.11.1. Il runtime V2 rilevato a dicembre usa Web Panel v0.19.0-alpha1; sorgenti e limiti della baseline corrente sono documentati in [PRODUCTION_BASELINE](../../docs/PRODUCTION_BASELINE.md). Non usare il titolo di questa nota come versione del codice corrente.

Release incrementale sul core frozen.

Novità principali:
- editor strutturale delle relazioni porta tramite endpoint PATCH già esistente;
- amministrazione controlli servizio Kuma (stato/alert) tramite Sentinel API;
- preview/finalizzazione integrazione Kuma con conferma forte;
- elenco backup corretto;
- prima pulizia dei testi UI, senza alterare logiche core.

Il Web Panel resta un management layer: non esegue monitoring, correlation, severity o notifiche autonome.


## v0.11.1-alpha1
Consolidamento UI/UX: login ripristinato, testi utente semplificati, schermata backup resa leggibile. Nessuna modifica agli endpoint o alla logica core.
