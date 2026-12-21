# Baseline Android V2: origine e importazione

Rilevazione: 20 dicembre 2026. Il percorso assoluto del progetto Flutter originale e l'identificativo USB del telefono restano fuori dal repository pubblico.

## Quale copia e' piu' aggiornata

| Copia | Versione dichiarata | Evidenza |
| --- | --- | --- |
| V1 congelata `f702b73` | `1.0.0+90` | `app/pubspec.yaml` nel commit |
| Backup V2 Alpha3 | `2.0.0+93` | `pubspec.yaml` e hash dei sorgenti |
| Development prima dell'importazione autorizzata | `2.0.0+93` | `app/pubspec.yaml`; `main.dart` e `pubspec.yaml` identici al backup V2 Alpha3 |
| Development dopo l'importazione autorizzata | `2.0.0+94` | i tre file importati coincidono per SHA-256 con il progetto originale |
| Progetto Flutter originale | `2.0.0+94` | `pubspec.yaml`, `main.dart` e nuovo asset; file modificati dopo il backup Alpha3 |
| App sul telefono USB | `versionName=2.0.0`, `versionCode=94` | `dumpsys package` limitato al package dell'app |

**Conclusione verificabile:** il progetto originale e' la copia sorgente piu' aggiornata fra quelle esaminate. La corrispondenza di versione con il telefono non prova che l'APK installato sia stato compilato da quei byte. Il progetto originale non contiene una directory `.git`; la sottodirectory omonima al progetto dichiara `1.0.0+1` ed e' una copia piu' vecchia. L'APK Alpha90 presente nella root originale non rappresenta il sorgente `+94`.

## Importazione autorizzata

Sono stati importati esclusivamente `app/lib/main.dart`, `app/pubspec.yaml` e `app/assets/fraido/fry_sniffing.png` dal progetto originale. I rispettivi SHA-256 sono quelli nella tabella seguente e coincidono con gli hash calcolati prima e dopo la copia. `app/pubspec.yaml` continua a dichiarare `2.0.0+94`. La `.gitignore` piu' protettiva e le configurazioni Firebase equivalenti di Development sono state conservate. [BASELINE_MANIFEST.sha256](BASELINE_MANIFEST.sha256) ora registra i tre file Android `+94` come baseline corrente; [ANDROID_SOURCE_CANDIDATE.sha256](ANDROID_SOURCE_CANDIDATE.sha256) conserva l'inventario piu' ampio dei candidati originali.

**Risultati della baseline prima di cambiare il test:** `flutter pub get --enforce-lockfile` riuscito, con `pubspec.lock` invariato; `flutter analyze` ha riportato 32 segnalazioni, incluso un errore in `test/widget_test.dart:16` per `MyApp` inesistente; `flutter test` si e' fermato sullo stesso errore di compilazione. Questi risultati appartengono ai sorgenti importati `+94` con il test storico ancora invariato. [ANDROID_TEST_MANIFEST.sha256](ANDROID_TEST_MANIFEST.sha256) registra separatamente il test modificato in seguito.

I timestamp locali sono coerenti con questa successione: `main.dart` del backup Alpha3 e' del 9 agosto 2026 alle 16:49:44; `pubspec.yaml` e il nuovo asset dell'originale sono delle 18:22:52, e `main.dart` originale delle 18:29:28 dello stesso giorno. I timestamp integrano gli hash e la versione, ma da soli non dimostrano la provenienza di una build.

Gli archivi ZIP nella root originale sono stati controllati leggendo solo `pubspec.yaml` al loro interno: dichiarano, in ordine storico, `1.0.0+56`, `1.0.0+59`, `1.0.0+84`, `1.0.0+90` e `2.0.0+93`. Nessuno supera il progetto aperto `+94`. Un archivio RAR della stessa root non e' stato ispezionato; il suo timestamp e' precedente al `main.dart` `+94`.

## Confronto dei file

[ANDROID_SOURCE_CANDIDATE.sha256](ANDROID_SOURCE_CANDIDATE.sha256) registra 74 file non sensibili del progetto originale con destinazioni proposte `app/*`. Rispetto alla V1, 70 producono lo stesso oggetto Git, tre differiscono (`lib/main.dart`, `pubspec.yaml`, `android/.gitignore`) e uno e' nuovo (`assets/fraido/fry_sniffing.png`). **Prima dell'importazione**, 60 dei 73 percorsi comuni con Development erano identici anche come byte. Dei 13 percorsi con hash grezzo diverso, solo tre differivano dopo la normalizzazione Git: `lib/main.dart`, `pubspec.yaml`, `android/.gitignore`. Gli altri dieci differivano per fine riga o BOM. L'asset `fry_sniffing.png` mancava da Development; e' un'illustrazione dell'interfaccia, senza dati personali visibili. Ora i tre file importati sono identici ai candidati originali.

| File originale | SHA-256 | Stato in Development prima dell'importazione |
| --- | --- | --- |
| `lib/main.dart` | `873b6455703016fb1878b2e16ede849fb6d19078c571b406515bbf66f30b4e81` | versione Alpha3 `+93`, hash `2b043c2736029a54b514be344289b2a7cf492ba348fffdec6dc200fcdc38eae6` |
| `pubspec.yaml` | `891ad8bd80913d35b7dc35f7a4bb0946b57364c9d682e6d55642131bce588efe` | `+93`, hash `d9437723d910a9ed8c3f3ec3e37dcdf3e8c67265df695c6e6143c5f7c5c38769` |
| `assets/fraido/fry_sniffing.png` | `8f7418ec73f49a0327c0d24dc2de13703564f3215c91561d8cac94f69ee8281c` | assente |

Il diff di `main.dart` fra `+93` e `+94` contiene 356 righe aggiunte e tre rimosse. Aggiunge la voce di navigazione **Sicurezza** e una pagina che richiede `/api/v1/security/summary`, mostra telemetria del sensore, segnalazioni Suricata, indicatori URLhaus e l'asset `fry_sniffing.png`. L'endpoint e' presente nella Sentinel API V2 recuperata. Nessuna classe del `+93` scompare; sono aggiunte le classi della pagina Sicurezza e `_DeviceOperationalIndicator`. `pubspec.yaml` cambia il solo numero di versione; `pubspec.lock` e le dipendenze dichiarate sono equivalenti dopo normalizzazione. La parita' funzionale dell'interfaccia non e' stata testata sul telefono.

## Android, asset e Firebase

Il package ID e namespace in entrambi i progetti sono `it.fraido.network_sentinel`. I file Gradle, il wrapper 9.1.0, i manifest principali, le risorse Android, i sorgenti Kotlin e il test storico avevano contenuto Git equivalente prima degli interventi locali di validazione, salvo `android/.gitignore`. La `.gitignore` di Development protegge piu' file locali e di build: e' stata conservata. La validazione successiva ha modificato soltanto `android/gradle.properties` per la cache Kotlin e il test storico, come documentato sotto. La classe Java `GeneratedPluginRegistrant`, il file IDE `.iml` e due copie `main.dart.pre-*` presenti nell'originale sono artefatti generati o copie storiche e non sono candidati all'importazione.

Le dipendenze Flutter dichiarate includono Firebase Core/Messaging, autenticazione locale, storage sicuro, preferenze, HTTP e URL launcher. Il modulo Android usa Google Services, `com.wireguard.android:tunnel:1.0.20260102` e desugaring Java (`desugar_jdk_libs:2.0.3`). Il manifest richiede Internet, notifiche e permessi biometrici. Questi file nativi sono equivalenti fra originale e Development dopo normalizzazione; non sono necessarie sostituzioni per l'importazione `+94` proposta.

`firebase_options.dart` e `firebase.json` sono identici fra originale e Development. I due `google-services.json` hanno byte diversi ma JSON canonico equivalente: stesso progetto Firebase e stesso package client, verificati senza riportare identificatori o chiavi. `android/local.properties` e' un file di percorsi locali escluso da Git; in Development contiene i riferimenti a SDK e Flutter. Nessun file di firma (`.jks`, `.keystore`, `.p12`, `.p8`, `.pem`, `.key` o `key.properties`) e' stato trovato nell'albero Android esaminato. La configurazione release attuale usa la firma debug: non e' una pipeline release definitiva.

Il manifest pubblico esclude configurazioni Firebase, `local.properties`, artefatti generati e materiale di firma. Una scansione mirata di 18 file testuali del progetto originale non ha rilevato pattern di chiavi private, token o email nei sorgenti candidati. I file Firebase gia' presenti in Git richiedono comunque una revisione separata prima di una pubblicazione.

Un controllo con `dart format --output=none` sul `main.dart` originale era stato respinto dalla revisione automatica dell'autorizzazione per il rischio di riscriverlo. Anche un controllo separato con quel comando sul `main.dart` Development e' stato respinto per lo stesso rischio. Non sono stati eseguiti o aggirati. `flutter analyze` e la compilazione di `flutter test` sulla copia Development `+94` hanno analizzato e compilato i sorgenti Dart senza errori di sintassi.

## Separazione del test storico

Il test `widget_test.dart` originale nel repository era il template Flutter del contatore e chiamava `MyApp`, assente dall'applicazione reale. La correzione locale usa `NetworkSentinelApp`, l'entry point pubblico effettivo, e verifica la schermata "Configurazione necessaria" con preferenze vuote e il canale WireGuard simulato. Questa e' una **modifica locale del solo test**, distinta dai tre file importati e senza cambiamenti al comportamento applicativo. Dopo la correzione, `flutter test` passa (un test); `flutter analyze` passa da 32 a 31 segnalazioni e non riporta errori. Rimangono warning e informazioni non bloccanti nel codice applicativo. Nessuna installazione sul telefono o build release fa parte di questa fase.

## Validazione della build debug

La build `2.0.0+94` e' riuscita dopo aver aggiunto ad `app/android/gradle.properties` due opzioni Kotlin limitate a questo progetto per il conflitto di cache fra i dischi `C:` e `D:`. La prima build senza tali opzioni era fallita nella cache incrementale di tre plugin; la build pulita finale senza opzioni temporanee e' riuscita. Questo intervento sul sistema di build e' distinto dai file recuperati dal progetto originale e dal test corretto. L'APK finale ha SHA-256 `9f16d27476125a737372ac6583f9398f226f9dc7aeb413987b8d176357240b96`. `aapt` conferma package `it.fraido.network_sentinel`, `versionName=2.0.0`, `versionCode=94`; `apksigner` verifica la firma. L'impronta SHA-256 pubblica del certificato coincide con quella dell'APK installato: `091217f21a24c31510aa2cec1eaf1263dc6408c4a1f22bcd5d3c44aa2f76ea99`. Nessun APK e' stato installato. L'identita' dei byte dell'APK sul telefono con la build locale non e' stata verificata.
