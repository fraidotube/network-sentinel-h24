# Network Sentinel H24 — Backlog V2

Fuori dal perimetro V1 per scelta deliberata:

- restore automatico transazionale completo, subordinato a un backup InfluxDB completo/verificabile;
- rotazione transazionale token InfluxDB con creazione nuova autorizzazione, migrazione consumer, test e revoca successiva;
- rotazione coordinata Sentinel API key con strategia di migrazione per App Android;
- rotazione Web delle chiavi Maintenance/Admin interne;
- eventuale semplificazione semantica `POWER_SAVING` nel punto autorevole Reachability (non tramite reinterpretazioni UI);
- ulteriori funzioni amministrative che richiedano riapertura controllata del core.
