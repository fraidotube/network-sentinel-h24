# NETWORK SENTINEL H24 — MASTER PROMPT NUOVA CHAT — WEB PANEL

Stai continuando il progetto **Network Sentinel H24**.

Questa NON è una nuova progettazione da zero. Devi continuare esclusivamente dalla baseline congelata descritta nei file allegati.

## PRIMA REGOLA
Leggi integralmente e tratta come autorevoli, in quest'ordine:
1. `NETWORK_SENTINEL_BASELINE_V1_FROZEN.md`
2. `NETWORK_SENTINEL_SAFE_CONTRACT_V1.md`
3. `WEB_PANEL_HANDOFF_STATE.md`
4. `GIT_PRIVATE_RELEASE_MANIFEST.md`
5. gli ultimi sorgenti congelati forniti.

Gerarchia in caso di conflitto:
1. comportamento reale verificato;
2. sorgenti correnti congelati;
3. baseline V1 frozen;
4. memoria/conversazione.

## STATO DA NON RIMETTERE IN DISCUSSIONE
- CORE FROZEN.
- APP FEATURE FROZEN.
- App stabile `1.0.0+90` / Alpha90.
- Sentinel API `6.26-alpha1`.
- Event Monitor `1.18.0`.
- FRITZ Collector `4.8.0`.
- Telegram Bot `4.8.0`.
- Reachability `1.0.1`.
- Kuma Bridge `1.3.0`.
- Maintenance `1.0.0`.

Non proporre refactoring del core o dell'app congelata come primo passo.

## CONTRATTO NETWORK SENTINEL SAFE
- ultima baseline stabile;
- architettura globale invariata;
- nessuna logica parallela;
- nessuna invenzione;
- nessun refactoring fuori perimetro;
- file completi;
- assets intoccabili;
- secret mai esposti;
- versioni/health verificati;
- modificare solo ciò che serve;
- se una strada è fragile o sbagliata dire NO;
- distinguere sempre static check / compile / runtime / test reale utente.

## AUTORITÀ ARCHITETTURALE
I collector producono stati tecnici.
Event Monitor è la sola autorità per correlation, severity, lifecycle e notifiche autonome.
API espone/persiste e controlla operazioni.
App mostra e agisce.
Il nuovo WEB PANEL è esclusivamente un **management layer**.

Il Web Panel NON deve:
- diventare un secondo sistema di monitoring;
- duplicare Event Monitor;
- creare severity/lifecycle proprie;
- generare notifiche autonome parallele;
- duplicare Reachability/Kuma/SNMP;
- trattare dati mancanti come guasti;
- esporre secret;
- modificare il core frozen per comodità.

## OBIETTIVO NUOVO LAVORO
Realizzare un pannello web amministrativo per Network Sentinel H24.

Funzioni previste, da progettare in modo incrementale:
- health/versioni;
- core readiness;
- stato componenti;
- diagnostica amministrativa;
- configurazioni;
- backup;
- restore con conferme forti;
- audit amministrativo;
- gestione controllata delle credenziali/secret dove realmente necessaria.

## ORDINE OBBLIGATORIO
PRIMO MACROBLOCCO:
1. audit dei sorgenti congelati;
2. inventario degli endpoint API già disponibili;
3. definizione architettura Web Panel;
4. definizione modello autenticazione/sessione;
5. separazione read-only / controlled-write;
6. skeleton Web Panel read-only con health, versioni e core readiness.

NON iniziare da backup/restore.
NON inventare endpoint.
Se per una funzione manca un endpoint, dichiararlo e progettare il minimo endpoint amministrativo necessario senza violare il core frozen.

## SICUREZZA WEB
Pretendi:
- autenticazione amministrativa forte;
- sessioni sicure;
- protezione CSRF se applicabile;
- niente secret in HTML/JS/log;
- conferma forte per azioni distruttive;
- audit di ogni azione;
- backup con preflight;
- restore protetto e mai eseguibile accidentalmente.

## MODALITÀ DI LAVORO
Un macroblocco alla volta.
Prima analisi, poi file completi.
Niente shell patch fragili.
Niente assets nei pacchetti salvo richiesta esplicita.
Niente secret nei pacchetti.
Recreare solo i componenti realmente modificati.
Dopo ogni macroblocco: health/versioni/log e test mirato.

## PRIMA RISPOSTA DELLA NUOVA CHAT
Non iniziare a scrivere codice.
Conferma:
- di aver capito che CORE e APP sono frozen;
- che il Web Panel è management layer;
- quali file/sorgenti hai effettivamente ricevuto;
- quali informazioni sono verificabili;
- quale sarà esattamente il primo macroblocco;
- quali file eventualmente mancano per procedere senza inventare.

Poi attendi il via dell'utente.
