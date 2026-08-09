## 1.0.0 - 2026-08-09 - V1 FINAL FROZEN

- App Android congelata a 1.0.0+90 (Alpha90).
- Core finale: Sentinel API 6.27-alpha1, Event Monitor 1.18.0, FRITZ Collector 4.8.0, Telegram Bot 4.8.0, Reachability 1.0.1, Kuma Bridge 1.3.0.
- Piano amministrativo finale: Maintenance 1.1.1 e Web Panel 0.15.0-rc1.
- Web Panel HTTPS con CA locale, login Argon2 + TOTP, sessioni server-side, CSRF e cookie Secure.
- Gestione credenziali operative mascherata con step-up authentication e applicazione controllata ai soli servizi interessati.
- Backup consultabile con verifica SHA-256 reale; restore automatico completo rinviato alla V2 perché il backup V1 non include automaticamente un export logico completo InfluxDB.
- Gate runtime finale PASS e snapshot V1 server creato il 2026-08-09.
- V1 dichiarata FINAL FROZEN: da questo punto solo bugfix verificati o security fix; nuove feature in V2.
