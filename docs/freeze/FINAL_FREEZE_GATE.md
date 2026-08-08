# FINAL FREEZE GATE

Prima di dichiarare CORE FROZEN:

1. InfluxDB deve essere nuovamente avviato dopo l'ultimo test.
2. App Home deve essere verde.
3. `GET /health` API = 6.26-alpha1.
4. `/core-readiness`:
   - configuration_ready=true
   - freeze_candidate=true
   - operational_state=up
   - topology.complete=true
   - critical=0
   - warning=0
   - watchdog.state=up
5. Eseguire `freeze-export-nas.sh` sul NAS.
6. Conservare:
   - archivio NAS CORE-FREEZE-*.tar.gz;
   - questo source snapshot;
   - NETWORK_SENTINEL_BASELINE aggiornato;
   - manifest.
7. Solo dopo questi punti: dichiarare CORE FROZEN.
