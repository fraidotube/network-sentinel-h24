# Network Sentinel H24 - Aggiornamento Git finale V1

Questa cartella contiene esclusivamente file senza segreti reali. Non contiene `sentinel.env`, service account Firebase, database runtime, backup o chiavi private TLS.

## Presupposto
Il repository locale è quello già congelato al precedente commit/tag V1 preliminare. Prima di copiare qualsiasi file deve essere pulito.

```powershell
git status --short
git branch --show-current
git rev-parse --short HEAD
```

Se `git status --short` non è vuoto, fermarsi e capire le modifiche prima di continuare.

## Copia dei file
Copiare il contenuto di questa cartella nella root del repository mantenendo la struttura. I file sotto `services/sentinel-web-panel` sono sorgenti applicativi; NON copiare dal NAS la directory runtime `sentinel-web-panel/data` e NON aggiungere chiavi/certificati privati.

Gli asset grafici esistenti non devono essere sostituiti. Se il repository conserva già asset Fry/Pepe approvati, lasciarli invariati.

## Controllo segreti prima dello staging
Eseguire una ricerca mirata dei file che non devono entrare nel repository:

```powershell
git status --short
Get-ChildItem -Recurse -Force -File | Where-Object {
  $_.Name -eq 'sentinel.env' -or
  $_.Name -eq 'firebase-service-account.json' -or
  $_.Extension -in '.pem','.key','.p12','.pfx','.sqlite','.db'
} | Select-Object FullName
```

La ricerca può trovare file locali già ignorati: nessuno di essi deve essere aggiunto a Git.

## Staging controllato

```powershell
git add services/sentinel-api
git add services/sentinel-maintenance
git add services/sentinel-web-panel
git add config/docker-compose.env.yml
git add config/sentinel.env.example
git add docs/freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md
git add docs/installation/NETWORK_SENTINEL_H24_GUIDA_INSTALLAZIONE_CREDENZIALI_V1.md
git add docs/roadmap/V2_BACKLOG.md
```

Integrare manualmente il contenuto di `CHANGELOG_V1_FINAL_BLOCK.md` nel `CHANGELOG.md` esistente, poi:

```powershell
git add CHANGELOG.md
git diff --cached --stat
git diff --cached -- config/sentinel.env.example docs/freeze/NETWORK_SENTINEL_V1_FINAL_FROZEN.md
```

## Gate segreti nello staging
Non usare una singola regex enorme come prova definitiva. Verificare prima i nomi file staged:

```powershell
git diff --cached --name-only
```

Non devono comparire: `sentinel.env`, `firebase-service-account.json`, backup, database, file `.key/.pem`, profili WireGuard reali.

Verificare poi che gli esempi contengano placeholder e non valori reali:

```powershell
git show :config/sentinel.env.example | Select-String 'INSERIRE_|WEB_ADMIN_PASSWORD_HASH'
```

## Commit finale V1

```powershell
git commit -m "release: Network Sentinel H24 V1 final frozen"
git status --short
git log -1 --oneline
```

`git status --short` deve essere vuoto.

## Tag finale
Il precedente tag `v1.0.0-freeze` resta come riferimento storico del freeze core/app precedente. Il tag finale della V1 completa, inclusi Web Panel e piano amministrativo, viene creato come:

```powershell
git tag -a v1.0.0 -m "Network Sentinel H24 V1 FINAL FROZEN"
git show --no-patch --decorate v1.0.0
```

## Push
Solo dopo avere verificato commit e tag:

```powershell
git push origin main
git push origin v1.0.0
```

Se esiste ancora un branch release separato che deve rappresentare la V1, aggiornarlo esplicitamente soltanto dopo aver verificato la policy del repository; non forzare (`--force`) branch o tag esistenti.
