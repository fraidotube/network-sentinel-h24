# Changelog

## v4.0.0 — 2026-08-04

- aggiunto menu Telegram a pulsanti;
- aggiunte liste dei dispositivi registrati, sconosciuti e online;
- aggiunta scheda dettagliata per singolo dispositivo;
- aggiunte registrazione, nickname, rinomina e rimozione;
- aggiunto blocco e ripristino Internet via TR-064;
- aggiunta verifica dello stato WAN dopo ogni operazione;
- aggiunta modalità emergenza persistente;
- aggiunto salvataggio dello stato precedente dei blocchi;
- aggiunta scelta tra ripristino dei blocchi e ritorno normale con rete aperta;
- mantenute le notifiche di cambio stato dei dispositivi configurati;
- mantenuti i filtri per record sintetici e MAC non validi.

## v3.4.0

- aggiunte notifiche persistenti online/offline per dispositivi selezionati;
- introdotti `device_states.json` e cache persistente delle notifiche.

## v3.3.0

- esclusi MAC sintetici `FA:CE:*`;
- esclusi indirizzi multicast/group e record non validi;
- esclusi host generici `Switch` privi di IPv4.

## v3.2.0

- corretta l'inizializzazione della Telegram JobQueue;
- aggiunta dipendenza APScheduler tramite extra `job-queue`.

## v3.0.0

- aggiunta whitelist strutturata con nickname;
- aggiunti pulsanti Telegram per autorizzazione e gestione iniziale;
- aggiunti comandi di elenco e revoca.
