# Network Sentinel H24

Sistema locale di monitoraggio e controllo della rete domestica basato su QNAP Container Station, InfluxDB, Telegraf, Grafana, FRITZ!Box TR-064 e Telegram.

## Versione corrente

**v4.0 — Device Control**

Funzioni principali:

- raccolta dati FRITZ!Box verso InfluxDB;
- inventario dei dispositivi reali con filtro dei record sintetici o non validi;
- registrazione, nickname e rimozione dei dispositivi;
- menu Telegram a pulsanti;
- elenco dispositivi registrati, sconosciuti e online;
- blocco e ripristino dell'accesso Internet tramite FRITZ!Box TR-064;
- conferma e verifica delle operazioni;
- modalità emergenza persistente;
- salvataggio e ripristino dello stato dei blocchi;
- notifiche di cambio stato per dispositivi selezionati.

## Architettura

Servizi principali:

- `sentinel-influxdb`
- `sentinel-telegraf`
- `sentinel-grafana`
- `sentinel-fritz-influx`
- `sentinel-telegram-bot`

Uptime Kuma è gestito separatamente.

## Installazione

1. Copiare i file nella cartella usata come build context del progetto.
2. Compilare nel `docker-compose.yml` i placeholder relativi a:
   - password FRITZ!Box;
   - token InfluxDB;
   - token Telegram;
   - chat ID Telegram.
3. Ricreare l'applicazione Compose.
4. Verificare nei log:
   - `Sentinel FRITZ!Box → InfluxDB v4.0 avviato`
   - `Sentinel Telegram Bot v4.0 avviato`
5. Inviare `/menu` al bot.

## Sicurezza

Non inserire nel repository:

- password;
- token;
- chat ID reali;
- file JSON presenti nella directory persistente `/data`;
- inventario reale dei dispositivi.

Gli esempi in `examples/` contengono esclusivamente dati fittizi.

## Controllo accesso Internet

Il bot usa il servizio TR-064 `X_AVM-DE_HostFilter1` e le azioni:

- `GetWANAccessByIP`
- `DisallowWANAccessByIP`

Il controllo riguarda l'accesso WAN del dispositivo identificato tramite IPv4.

## Modalità emergenza

La modalità emergenza:

- consente Internet ai dispositivi con IPv4 valido;
- sospende le notifiche relative ai nuovi dispositivi;
- mantiene attivi monitoraggio, raccolta dati e dashboard;
- conserva una fotografia degli stati precedenti;
- permette di ripristinare i blocchi oppure lasciare tutto consentito.

## Roadmap

- monitoraggio esterno del NAS tramite heartbeat;
- Wake-on-LAN e accensione dispositivi dal bot Telegram;
- interfaccia unica web/mobile;
- ampliamento metriche FRITZ!Box;
- analisi di rete avanzata.

## Autore

Fraido
