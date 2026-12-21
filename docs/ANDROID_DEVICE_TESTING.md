# Diagnostica Android tramite USB

## Validazione 2.0.0+94 (21 dicembre 2026)

- **Evidenza automatizzata:** build debug verificata e installata sul package previsto preservando i dati; avvio, comunicazione con Sentinel API 7.1-alpha2 e controlli ADB/UI delle schermate funzionali completati. Nessuna regressione bloccante osservata nei log/app durante la sessione.
- **Evidenza manuale:** l'utente ha confermato 10/10 prove manuali superate. Il conteggio e' una conferma dell'utente, non una ripetizione o certificazione indipendente; non sono disponibili esiti distinti per ciascun caso.
- Le due evidenze sono registrate separatamente in [TEST_MATRIX](TEST_MATRIX.md). Non estendere il risultato manuale a scenari non descritti singolarmente.

Rilevazione: 20 dicembre 2026. Nessuna installazione, disinstallazione, apertura forzata, arresto o cancellazione dei dati dell'app e' stata eseguita. Il seriale USB e i percorsi interni del telefono non sono registrati nel repository.

## Stato verificato

- `adb devices -l`: un dispositivo Samsung `SM-A175F` nello stato `device`, quindi autorizzato.
- `flutter devices`: riconosce lo stesso dispositivo come `android-arm64`, Android 17/API 37.
- Package ricavato dai sorgenti: `it.fraido.network_sentinel`; `pm path` conferma che e' installato.
- `dumpsys package` limitato a tale package: `versionName=2.0.0`, `versionCode=94`, `minSdk=24`, `targetSdk=36`.
- La versione installata coincide numericamente con il progetto originale e con Development `2.0.0+94`; supera il backup Alpha3 `2.0.0+93`. Non e' stata verificata l'identita' dei byte dell'APK installato. Il telefono e' stato scollegato dopo la rilevazione; non serve collegarlo per la validazione locale di questa fase.
- Sul dispositivo sono disponibili `screencap`, `uiautomator` e `input`; ADB `logcat` supporta `--pid` e `--uid` per limitare i log all'app. Sono state verificate le opzioni e la disponibilita' degli strumenti, senza acquisire screenshot, dump UI o contenuti dei log.

## Procedura prevista per test successivi

1. Confermare il package e scegliere il dispositivo con `flutter devices`; non usare seriali hardcoded nel codice o nella documentazione pubblica.
2. Avviare solo una build debug approvata dal repository ufficiale, preservando i dati dell'app installata secondo il piano di test concordato. Usare hot reload per modifiche UI compatibili e hot restart quando lo stato iniziale deve essere ricreato.
3. Acquisire screenshot soltanto quando l'app e' in primo piano e la vista non mostra dati personali; salvare in uno staging locale escluso da Git e revisionare prima di condividerli.
4. Filtrare i log con PID o UID del package e intervalli temporali brevi; rimuovere token, indirizzi o dati personali prima di riportare risultati. Un PID cambia a ogni riavvio.
5. Usare UI Automator e `adb input` solo in schermate dell'app e per azioni non distruttive. Evitare dump dell'intero dispositivo e l'interazione con altre applicazioni.
6. Eseguire `flutter test` prima dei test sul dispositivo: il test storico `MyApp` e' stato corretto e passa. Aggiungere test di integrazione mirati quando richiesti dalle funzionalita' e registrare regressioni per API, Web Panel e Telegram.

## Comandi mirati per una futura sessione autorizzata

Da `Development/app`: `flutter devices`, poi `flutter run -d <device-id>` solo dopo aver verificato l'effetto sull'app installata. In console Flutter `r` ricarica il codice e `R` riavvia l'app. Per i log, ricavare il PID del solo package con `adb shell pidof it.fraido.network_sentinel`, poi usare `adb logcat --pid=<pid>` per un intervallo breve; non salvare log grezzi in Git. Per screenshot, usare `adb exec-out screencap -p` verso un file locale escluso da Git dopo aver controllato la vista. `adb shell uiautomator dump` e `adb shell input` sono disponibili per verifiche mirate alla UI dell'app; il dump puo' contenere dati visibili e va revisionato prima di conservarlo. I test manuali richiedono il consenso dell'utente quando implicano notifiche, biometria, VPN o altre azioni non riproducibili in modo sicuro.

Questa procedura e' un piano operativo. In questa sessione e' stata compilata una build APK debug, ma non sono stati eseguiti `flutter run`, installazioni APK, interazioni UI, screenshot o esportazioni di log. Prima che il telefono fosse scollegato, ADB ha confermato il processo dell'app attivo e la disponibilita' di `logcat --pid`; e' stato riportato solo il conteggio di un campione di tre righe, senza registrarne il contenuto. L'APK installato e' stato copiato temporaneamente fuori da Git solo per leggere con `apksigner` l'impronta pubblica del certificato; la copia temporanea e' stata eliminata. La firma coincide con quella dell'APK debug locale, mentre il funzionamento delle schermate e della connessione API resta da verificare.

## Piano funzionale per la build 2.0.0+94

Questi controlli richiedono una sessione successiva con installazione debug approvata. ADB puo' automatizzare avvio, navigazione e lettura delle schermate dell'app, previa verifica che non mostrino dati personali; le operazioni che scrivono sul backend o cambiano impostazioni richiedono una decisione dell'utente. Registrare per ogni caso versione dell'APK, endpoint/API osservato, esito e log applicativo filtrato senza dati sensibili.

| Area | Controllo automatizzabile con ADB | Verifica con utente o limite |
| --- | --- | --- |
| Avvio | Avvio e schermata iniziale, errori del solo processo | Conferma di permessi, biometria o sblocco |
| Sentinel API | Stato di connessione mostrato dall'app e risposte di sola lettura | Verifica credenziali e configurazione di accesso senza esporle |
| Dashboard | Presenza sezioni, caricamento e stati di errore | Conferma del significato dei dati reali |
| Dispositivi | Elenco e dettaglio in sola lettura | Nessuna autorizzazione, modifica o rimozione dispositivi |
| Eventi e notifiche | Elenco eventi e preferenze visualizzate | Consegna push e notifiche reali richiedono osservazione utente; non cambiare preferenze |
| Topologia | Apertura e visualizzazione della mappa | Nessun salvataggio o modifica della topologia |
| Controlli servizio | Visualizzazione stato e controlli disponibili | Non attivare pulsanti che riavviano o cambiano servizi/NAS |
| Sicurezza | Apertura pagina, caricamento riepilogo, stati vuoti/errore, asset | Conferma dei dati Suricata/URLhaus senza alterare sensore o backend |
| Impostazioni | Lettura delle opzioni visualizzate | Nessuna modifica di URL, credenziali o impostazioni |
| WireGuard | Stato del tunnel visualizzato | Importazione profilo, connessione e disconnessione richiedono intervento dell'utente |
| Backend V2 | Compatibilita' delle schermate di sola lettura con API V2 in produzione | Test di scrittura o effetti su Web Panel/Telegram solo in una fase separata |

La validazione successiva del 21 dicembre ha coperto build/installazione debug, avvio, API e schermate Android; vedere il riepilogo sopra. La conferma 10/10 manuale resta attribuita all'utente e non sostituisce evidenze per singolo scenario. WireGuard e altre azioni con effetti sono state trattate separatamente secondo la matrice.
