# Ambiente Flutter di sviluppo

Il progetto ufficiale di sviluppo e' `app/` nella root del repository Development. Aprire questa directory in Android Studio come progetto Flutter. Il progetto originale locale resta una fonte in sola lettura. Development contiene ora i sorgenti `2.0.0+94`; vedere [ANDROID_BASELINE.md](ANDROID_BASELINE.md) per provenienza e hash.

## Strumenti verificati il 20 dicembre 2026

| Strumento | Percorso | Versione o stato |
| --- | --- | --- |
| Flutter SDK | `%FLUTTER_ROOT%` | stable `3.44.8` |
| Dart SDK | `%FLUTTER_ROOT%\bin\cache\dart-sdk` | `3.12.2` |
| Android SDK | `%LOCALAPPDATA%\Android\Sdk` | SDK `36.0.0`; piattaforme 34, 35, 36, 37.0; build-tools 36.0.0 |
| Android Studio | `%ANDROID_STUDIO%` | build `AI-261.26222.65.2613.15948027` |
| ADB | `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe` | `1.0.41`, package `37.0.1-15733141` |
| JDK per Flutter/Gradle | `%ANDROID_STUDIO%\jbr` | OpenJDK `25.0.2` |
| Gradle | `app/android/gradlew.bat` | wrapper `9.1.0`, distribuzione gia' in cache |

La shell PowerShell trova Java `1.8.0_513` nel `PATH`. In Android Studio selezionare il JDK integrato (`jbr`) nelle impostazioni Gradle del progetto. Per Gradle diretto, impostare `$env:JAVA_HOME = "$env:ANDROID_STUDIO\jbr"` nella sola sessione PowerShell. Non modificare Java globale. Il progetto dichiara Android Gradle Plugin `9.0.1`, Kotlin `2.3.20`, Google Services `4.3.15`, target Java/Kotlin 17 e `minSdk` almeno 23. `gradlew.bat --version` con JBR ha confermato Gradle 9.1.0; una build Android non e' ancora stata eseguita.

`flutter doctor -v` del 20 dicembre 2026 conferma che tutte le licenze Android sono accettate. Rispetto alla rilevazione precedente, lo stato delle licenze e' cambiato senza interventi di questa sessione. Visual Studio assente riguarda le build Windows. Nessun SDK o strumento e' stato installato o aggiornato.

## Validazione della baseline

Sui file Android `+94` importati, prima della modifica al test: `flutter pub get --enforce-lockfile` riuscito, `pubspec.lock` invariato; `flutter analyze` ha riportato 32 segnalazioni, incluso l'errore `MyApp` nel test storico; `flutter test` non ha compilato quel test. Dopo la correzione del solo `app/test/widget_test.dart`, `flutter test` passa (un test), mentre `flutter analyze` riporta 31 warning o informazioni nel codice applicativo, senza errori. L'exit code di `flutter analyze` resta 1 per queste segnalazioni; non sono state modificate. Analisi e compilazione del test hanno verificato la sintassi Dart. La correzione del test e' separata dall'importazione di produzione nel [documento di baseline](ANDROID_BASELINE.md).

`flutter pub get` ha creato file generati ignorati da Git. `app/android/local.properties` contiene i riferimenti locali a SDK e Flutter ed e' escluso da Git. L'asset `assets/fraido/fry_sniffing.png` esiste ed e' coperto dalla dichiarazione `assets/fraido/`; dipendenze dichiarate e `pubspec.lock` sono coerenti. La configurazione Firebase gia' presente e' stata conservata; richiede revisione prima di pubblicare il repository. La configurazione release usa ancora la firma debug: non e' pronta per la distribuzione.

## Build debug verificata

`flutter clean`, `flutter pub get`, `flutter analyze`, `flutter test` e `flutter build apk --debug` sono stati eseguiti. `flutter analyze` conserva le 31 segnalazioni gia' note, senza errori; il test passa. La prima build e' fallita nelle cache incrementali Kotlin di tre plugin (`url_launcher_android`, `local_auth_android`, `shared_preferences_android`): sorgenti Pub su `C:` e output Gradle su `D:` hanno radici diverse. Una ripetizione con le opzioni Kotlin limitate alla sessione e' riuscita. Le stesse opzioni sono state poi aggiunte soltanto ad `app/android/gradle.properties`: `kotlin.incremental=false` e `kotlin.compiler.execution.strategy=in-process`. Una nuova build pulita senza `GRADLE_OPTS` e' riuscita. E' una modifica di build locale al progetto Development, separata dai tre sorgenti `+94` importati e dal test; il progetto originale e Java globale non sono stati modificati.

L'APK debug generato e' `app/build/app/outputs/flutter-apk/app-debug.apk` (artefatto ignorato da Git), SHA-256 `9f16d27476125a737372ac6583f9398f226f9dc7aeb413987b8d176357240b96`, 181758988 byte. `aapt` conferma package `it.fraido.network_sentinel`, `versionName=2.0.0`, `versionCode=94`, `minSdk=24`, `targetSdk=36`; `apksigner verify` passa. L'impronta SHA-256 pubblica del certificato e' `091217f21a24c31510aa2cec1eaf1263dc6408c4a1f22bcd5d3c44aa2f76ea99`, identica a quella dell'APK installato sul telefono al momento della verifica. La firma e' quindi compatibile con un aggiornamento della stessa app; nessuna installazione e' stata effettuata. Questa uguaglianza non prova che i byte dell'APK installato coincidano con quelli della build locale.

## Uso da Android Studio e terminale

Aprire la directory `app/` del repository Development in Android Studio. Nella directory `app/`, i comandi ordinari sono `flutter clean` quando serve rigenerare gli artefatti, `flutter pub get --enforce-lockfile`, `flutter analyze` e `flutter test`. `flutter build apk --debug` e' stato validato. Il comando `flutter run -d <device-id>` avvia una build debug sul dispositivo selezionato; nella sua console `r` esegue hot reload e `R` hot restart. Verificare sempre il dispositivo e l'effetto sull'app installata prima di eseguirlo. I test manuali e di integrazione seguono [ANDROID_DEVICE_TESTING.md](ANDROID_DEVICE_TESTING.md). Nessun `flutter run`, installazione APK o build release e' stato eseguito in questa fase.

Codex puo' usare gli stessi strumenti da terminale, limitare log e acquisizioni all'app, e coordinare in seguito le modifiche Android con Sentinel API, Web Panel e Telegram. Test manuali dell'utente restano necessari per comportamenti non osservabili in modo affidabile tramite strumenti. Una release richiede prima validazione funzionale e firma sicura fuori dal repository.
