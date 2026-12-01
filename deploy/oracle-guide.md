# Spostare Gregario su Oracle Cloud Always Free (Ubuntu ARM64)

Leggi prima la sezione "Dubbi da sciogliere". Gli script di questa cartella sono scritti per Linux ARM64
ma **non sono stati provati su Oracle** (sviluppo fatto su Mac): leggili prima di lanciarli.
In questa guida **[TU]** = lo fai tu a mano, **[SCRIPT]** = lo fa uno script del repo.

## 0. Dubbi da sciogliere prima
1. **Istanze inattive.** La documentazione Oracle dice che le istanze Always Free inattive *possono essere recuperate*:
   inattiva = per 7 giorni, CPU (95° percentile) sotto il 20%, rete sotto il 20% e, per le A1, memoria sotto il 20%.
   Un bot quasi sempre fermo rischia di rientrarci. La pagina non dice cosa succede all'istanza né se passare a
   "Pay As You Go" eviti il recupero (dice solo che le risorse Always Free restano gratis). Chiedi conferma a Oracle prima di fidarti.
2. **Termini di Anthropic.** Non è verificato che i termini ammettano una sessione non presidiata su un server, né l'uso dello stesso login
   su due macchine insieme. Leggi i termini ufficiali e la sezione "Uso responsabile e termini" del README prima di continuare:
   tieni le routine leggere e non condividere il tuo login con altri.
3. **Login che scade.** Il login non dura per sempre: quando scade, la routine ti manda un avviso ⚠️ e devi rifare `/login`.
   Per questo **non** si usa `claude setup-token` (un token a lunga durata nelle variabili d'ambiente): sarebbe riusare il tuo token di login nel codice.
4. **Risorse.** Claude Code chiede almeno 4 GB di RAM. La pagina Oracle letta indica per Ampere A1 un totale gratuito di 2 OCPU e 12 GB
   (ricontrolla i numeri attuali): usa una sola VM con 2 OCPU e 12 GB, oppure almeno 4 GB.

## 1. Account e macchina **[TU]**
- Crea tu l'account Oracle Cloud (io non lo creo). Attiva 2FA.
- Crea una VM `VM.Standard.A1.Flex` con immagine **Ubuntu** (22.04 o 24.04, aarch64), 2 OCPU, 12 GB, disco di 50 GB.
- Chiave SSH: generala sul tuo Mac (`ssh-keygen -t ed25519`) e incolla **solo la chiave pubblica** nel modulo. Non servono password.
- Rete: tieni aperta **solo la porta 22**, se puoi limitata al tuo IP. Il bot si collega verso l'esterno: non servono porte in ingresso.

## 2. Primo accesso e sistema **[TU, con sudo]**
```bash
ssh ubuntu@<IP-DELLA-VM>
sudo apt-get update && sudo apt-get upgrade -y
sudo timedatectl set-timezone Europe/Rome          # IMPORTANTE: Oracle parte in UTC, altrimenti le "8" non sono le 8 italiane
sudo apt-get install -y git curl unzip tmux python3 python3-venv xz-utils ca-certificates
```

## 3. Claude Code **[TU]**
Metodo ufficiale nativo, senza sudo (puoi verificare la firma come descritto nella documentazione di Claude Code):
```bash
curl -fsSL https://claude.ai/install.sh | bash
```
In alternativa il repository apt firmato (documentazione ufficiale: `code.claude.com/docs/en/setup`).
Poi il **login, che fai tu**: lancia `claude`; se il browser non si apre, copia l'indirizzo che ti mostra,
aprilo sul tuo computer e incolla il codice nel terminale. Controlla con `claude auth status --text`.
Le credenziali sono in `~/.claude/.credentials.json` (permessi 600): non copiarle altrove.

## 4. Il codice **[TU]**
Il repo è privato: usa una **deploy key** di sola lettura, non la tua password.
```bash
ssh-keygen -t ed25519 -f ~/.ssh/gregario_deploy -N ""
cat ~/.ssh/gregario_deploy.pub        # incolla questa riga su GitHub: repo > Settings > Deploy keys (SENZA "write access")
GIT_SSH_COMMAND="ssh -i ~/.ssh/gregario_deploy -o IdentitiesOnly=yes" git clone git@github.com:<TUO-UTENTE>/gregario.git
cd gregario
```

## 5. Preparazione **[SCRIPT]**
```bash
deploy/setup-oracle.sh
```
Installa Node.js e Bun nella tua home (con controllo SHA256), poi Playwright MCP e Chromium dentro la cartella.
Se mancano programmi, ti stampa il comando `sudo` da lanciare. Per Chromium stampa anche le librerie di sistema necessarie:
installale **[TU, con sudo]** con il comando che ti mostra (è `playwright install-deps`: leggi cosa installa).

## 6. Il token **[TU]**
Non incollarlo in chat e non passarlo da riga di comando (finirebbe nella cronologia della shell):
```bash
cp .env.example .env
nano .env && chmod 600 .env
```
Un solo bot per token: **ferma quello sul Mac** (`scripts/stop.sh` e `scripts/install-launchd.sh uninstall`) prima di avviare quello sul server.
Per non rifare il pairing puoi copiare `.local/telegram/access.json` dal Mac (contiene il tuo ID Telegram); altrimenti rifai il pairing.

## 7. Plugin e primo avvio **[TU]**
```bash
claude plugin install telegram@claude-plugins-official --scope project
scripts/bot.sh
```
La prima volta compaiono le finestre di fiducia della cartella e di consenso al server MCP `playwright`: **vanno approvate qui, nel terminale**
(Telegram non le inoltra). Se non hai copiato l'allowlist: pairing con `/telegram:access pair <codice>` e `/telegram:access policy allowlist`.
Esci con `/exit`, poi:
```bash
scripts/start.sh              # parte in tmux
tmux attach -t gregario       # per vederlo; Ctrl-b poi d per staccarti
```

## 8. Routine **[SCRIPT]**
```bash
deploy/install-cron.sh                        # routine delle 8 + controllo ogni 5 minuti delle routine create da Telegram
scripts/run-routine.sh morning --dry-run      # prova senza inviare
scripts/run-routine.sh morning                # invio vero
scripts/gregario.sh status                    # (o /stato da Telegram) deve dire "Scheduler: ultimo controllo ... fa" entro 5 minuti
```
Lo script avvisa se il server è in UTC. Se le "8" sono sbagliate, il fuso orario non è impostato (passo 2).

**Dati personali da portare dal Mac, se li vuoi** (sono fuori da git, li copi tu, per esempio con `scp`; è una tua scelta):
- `.local/routines/` (routine create da Telegram, comprese gli annunci di lavoro), `.local/memoria.md` (memoria), `.claude/skills/u-*/` (procedure insegnate);
- `.local/telegram/access.json` (allowlist), se non vuoi rifare il pairing.
- Il **profilo fluido dei permessi** (`.claude/settings.local.json`) **non** va copiato così com'è: contiene percorsi del Mac. Sul server crealo partendo da `.claude/settings.fluid.example.json` (e dopo il primo avvio approva il consenso MCP `playwright`). Le protezioni principali (strumenti avanzati di Playwright e connettori Gmail/Drive/Docs/Sheets/Slides/Calendar negati) sono già nel repository, quindi ci sono anche senza questo file.
Le routine create sul Mac partono dal server solo se il Mac **non** le esegue più: fermalo (`scripts/stop.sh`, `scripts/install-launchd.sh uninstall` e `uninstall tick`).

**Vocali sul server:** `mlx_whisper` è solo per Mac, quindi sul server si usa un motore portabile, `faster-whisper`: solo CPU, offline, senza chiavi né costi.
Lo installi con `scripts/install-whisper.sh` (circa 700 MB tra librerie e modello, tutto dentro la cartella; scarica il modello una volta sola).
- Ho verificato che per Ubuntu ARM64 (22.04 e 24.04) esistono già i pacchetti compilati, e l'ho provato su Mac. **Non l'ho provato su Oracle.**
- È meno preciso del modello grande usato sul Mac: sul vocale di prova il testo del modello `small` era simile solo al 58%. Per più precisione `scripts/install-whisper.sh medium` (più lento, più memoria); per più velocità `base`. Il modello si fissa nel `.env` con `WHISPER_MODEL`.
- Quanto sarà lento su 2 core ARM non lo so: su questo Mac sono 4,7 secondi per un audio di 6. Misuralo con un vocale vero.
- Senza il motore, il bot risponde che non riesce a capire il vocale e chiede di scrivere a testo.

**Controllo facoltativo dopo l'installazione:** `tests/run.sh` (servono `bash`, `perl` e `python3`; lo shellcheck è facoltativo).

## 9. Ripartenza dopo un riavvio (facoltativo)
**[TU, con sudo, una volta]** `sudo loginctl enable-linger "$USER"` — poi **[SCRIPT]** `deploy/install-systemd.sh`.
Fallo solo dopo il primo avvio a mano (passo 7), altrimenti il servizio resta fermo sulle finestre di fiducia.

## 10. Se il bot si blocca
Il bot chiede il permesso per ogni azione che non è pre-approvata. Se tu non rispondi, **aspetta** (non si rompe).
1. **Da Telegram:** per Bash la richiesta arriva anche in chat, con i pulsanti Allow e Deny (verificato il 2026-12-01). Il messaggio iniziale dice solo
   "Permission: Bash": per vedere il comando tocca **See more** prima di approvare. Per gli altri strumenti (per esempio il browser) non è
   ancora provato: fai un test da casa prima di contarci fuori. Se non arriva, usa il punto 2.
2. **Da SSH:** `ssh` nel server e `tmux attach -t gregario`, poi rispondi alla richiesta. Dal telefono funzionano app come Termius.
3. **Per le cose che rifai spesso:** pre-approva in `.claude/settings.json` solo strumenti precisi e di sola lettura (come è già per `reply`).
   Mai le azioni che cambiano qualcosa.
4. **Per i compiti pianificati:** trasformali in routine (`routines/<nome>.prompt.md` e `scripts/run-routine.sh`): con `claude -p` ciò che non è
   pre-approvato viene rifiutato e basta, non resta in attesa.
5. **Chromium non parte** (errore su sandbox o namespace): è un possibile sintomo su Ubuntu, non l'ho verificato. Controlla prima le librerie di sistema
   del passo 5 e i messaggi in `.local/logs/test-browser.log`. Non usare `--no-sandbox` come prima soluzione: toglie una protezione del browser.
6. **Il bot non risponde per niente:** `claude auth status --text` (login scaduto? rifai `/login`), `scripts/check-telegram.sh` (token),
   `tmux ls` (la sessione c'è?), e un solo bot per token (errore 409 = due copie attive).

## 11. Sicurezza del server
- Solo SSH con chiave, nessuna password. Nessuna porta in ingresso oltre la 22.
- Aggiornamenti: Ubuntu installa da solo quelli di sicurezza; ogni tanto fai `sudo apt-get update && sudo apt-get upgrade`.
- Il server tiene il token del bot e il login di Claude: proteggi l'accesso SSH come proteggi il telefono.
- Cancellare i dati: `scripts/wipe-data.sh` e la tabella nel README.
