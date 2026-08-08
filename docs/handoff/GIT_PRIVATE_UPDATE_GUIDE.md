# GIT PRIVATE — PROCEDURA SAFE PER AGGIORNAMENTO V1 FROZEN

Obiettivo: aggiornare il repository privato con la release stabile senza secret.

## 1. Prima del commit
Verificare che il working tree contenga le versioni congelate.

Controllare:
- app `1.0.0+90`
- API `6.26-alpha1`
- Event Monitor `1.18.0`
- Collector `4.8.0`
- Reachability `1.0.1`
- Kuma Bridge `1.3.0`

Usare il Compose reale dal NAS.

## 2. Secret
Prima di `git add`, verificare esplicitamente che non siano presenti:
- `sentinel.env`
- `.env`
- file WireGuard `.conf`
- Firebase credential/private JSON
- API key/token/password
- backup/runtime database.

Non affidarsi soltanto al `.gitignore`: controllare anche `git status`.

## 3. Documentazione freeze da aggiungere
Aggiungere almeno:
- NETWORK_SENTINEL_BASELINE_V1_FROZEN.md
- NETWORK_SENTINEL_SAFE_CONTRACT_V1.md
- GIT_PRIVATE_RELEASE_MANIFEST.md
- WEB_PANEL_HANDOFF_PROMPT.md
- WEB_PANEL_HANDOFF_STATE.md

## 4. Controllo staging
Eseguire:
`git status`
`git diff --cached --stat`
`git diff --cached`

Leggere lo staging prima del commit.

## 5. Commit consigliato
Messaggio:
`freeze: core and app v1 baseline - Alpha90`

## 6. Tag consigliato
Dopo verifica commit:
`git tag -a v1.0.0-freeze -m "Network Sentinel H24 core and app frozen baseline"`

Poi push del branch e del tag secondo il normale workflow del repository privato.

## Nota
Questo documento non esegue automaticamente alcun push.
Il push va fatto solo dopo controllo manuale dello staging.
