# NETWORK SENTINEL SAFE CONTRACT — V1 FROZEN

1. Usare sempre l'ultima baseline stabile verificata.
2. CORE e APP sono congelati: niente nuove funzioni salvo riapertura esplicita.
3. Nessuna logica parallela per monitoring, severity, correlation, lifecycle o notifiche.
4. Event Monitor resta l'unica autorità per correlation/severity/lifecycle/notifiche autonome.
5. Source collector = stato tecnico; API = esposizione/persistenza; app = visualizzazione/azioni.
6. Missing data != failure. Stato non verificabile non deve essere trasformato in guasto.
7. Topologia autorevole per dipendenze e correlazione.
8. Uptime Kuma solo per controlli applicativi/servizio aggiuntivi; niente ping duplicato dispositivi.
9. Healthchecks esterno resta indipendente e non influenza lo stato interno.
10. File completi, niente patch fragili.
11. Assets intoccabili salvo richiesta esplicita.
12. Nessun secret in repository, pacchetti, log o chat:
    - sentinel.env reale
    - API key
    - token
    - password
    - Firebase private credentials
    - Healthchecks key
    - WireGuard private key/PSK
13. Versioni, health e contenuto pacchetti devono essere verificati prima di dichiarare un rilascio.
14. Distinguere sempre:
    - verificato staticamente
    - compilato
    - verificato runtime
    - verificato realmente dall'utente.
15. Se una strada è fragile o architetturalmente sbagliata, dire NO e proporre quella sicura.
16. Priorità: correttezza > sicurezza > architettura > velocità > completezza.
