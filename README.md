# Gregario

Un assistente personale, per **uso personale di una sola persona**, ispirato a Grok Bot di xAI.
Gli scrivi su Telegram e risponde Claude Code (il programma ufficiale, con il tuo account). Può anche lavorare da solo
con poche routine leggere a orario, che gli puoi chiedere a parole.

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

> **Avvertenze, da leggere prima di usarlo.** È software sperimentale, fornito "così com'è" (licenza MIT): lo usi a tuo rischio.
> I "canali" di Claude Code sono in anteprima e i comandi possono cambiare. Il bot agisce sul tuo computer: la sezione
> [Sicurezza](#sicurezza) spiega cosa può fare e come tenerlo sotto controllo. Non usarlo con dati di altre persone né
> per automazioni vietate dai termini d'uso dei siti. L'uso del tuo account Claude è soggetto ai termini di Anthropic:
> leggi [Uso responsabile e termini](#uso-responsabile-e-termini).

## Cosa sa fare
| Scrivi al bot | Cosa succede |
|---|---|
| `/stato` | Mostra cosa sta facendo, le ultime routine eseguite con l'esito, la prossima, gli errori recenti |
| `/pausa` e `/riprendi` | Sospende e riattiva **tutte** le routine (il bot continua a rispondere) |
| "ricorda che…" / "dimentica…" | Salva o cancella un'informazione in un file locale, e la usa nelle risposte. Rifiuta password, PIN, carte, IBAN, codici fiscali |
| "ti insegno una procedura…" | Dopo la tua conferma la salva come skill (`.claude/skills/u-<nome>/`) e la riesegue quando gliela chiedi |
| "ogni lunedì alle 9 fai X" | Ti mostra la routine, poi la crea. Puoi elencarle, modificarle, disattivarle e cancellarle |
| domande di ricerca, studio, lavoro | Smista a subagenti specializzati: `ricerca`, `universita`, `lavoro` |
| messaggi vocali | Li trascrive **in locale**, senza chiavi né costi: su Mac con `mlx_whisper`; su Linux (anche ARM64) e su ogni Mac con `faster-whisper` (`scripts/install-whisper.sh`) |
| una pagina web | La apre con il browser (Playwright), rispettando `robots.txt` |

Se una routine fallisce ti scrive su Telegram **il motivo** (login scaduto, limite d'uso, tempo scaduto, rete), una volta ogni 6 ore.

## Come funziona
```mermaid
flowchart LR
  T[Telegram] -->|messaggio| P[Plugin Telegram<br/>solo il tuo account]
  P --> C[Claude Code<br/>sessione in tmux<br/>permessi manuali]
  C -->|risposta| T
  C --- R[CLAUDE.md<br/>regole]
  C --- S[skill insegnate<br/>.claude/skills/u-*]
  C --- A[subagenti<br/>ricerca, universita, lavoro]
  C --- B[Playwright MCP<br/>browser]
  C --> G[scripts/gregario.sh<br/>stato, pausa, memoria, routine]
  G --- L[(.local/<br/>dati personali, fuori da git)]
  K[launchd o cron<br/>ogni 5 minuti] --> D[scheduler<br/>gregario.py tick]
  D --- L
  D --> X[run-routine.sh]
  X -->|claude -p, solo WebSearch| W[testo]
  W -->|filtro siti non ammessi| Y[invio con la Bot API]
  Y --> T
```
- **Cervello:** Claude Code ufficiale con il tuo login personale. Il codice **non** estrae né riusa token di login e non usa chiavi API.
  Gli script scartano `ANTHROPIC_API_KEY` e simili, così non si paga l'API per sbaglio. Gregario, così com'è, supporta solo il login personale:
  per un uso più pesante servirebbe una chiave API con i Commercial Terms, che questo progetto **non** configura (vedi [Uso responsabile e termini](#uso-responsabile-e-termini)).
- **Chat:** plugin ufficiale `telegram@claude-plugins-official`. Risponde solo agli account nell'allowlist (il tuo).
- **Routine:** sono **solo file di dati** in `.local/routines/`. Un unico controllo ogni 5 minuti (`scripts/scheduler.sh`) le fa partire:
  il bot non tocca mai launchd o cron. Durante una routine `claude -p` può usare solo la ricerca web e scrive un testo; lo invia lo script.
- **Browser:** Playwright MCP, versione fissata in `package-lock.json`, con gli strumenti avanzati e pericolosi tolti.
- **Nucleo:** `scripts/gregario.py` (Python, solo libreria standard) gestisce stato, pausa, memoria, skill e routine; si usa tramite `scripts/gregario.sh`.

## Requisiti
macOS o Linux (anche Ubuntu ARM64), Node.js 20+, Python 3.9+, Bun, tmux, Claude Code con login, un bot Telegram creato con @BotFather.
Per sviluppare: git e gitleaks. Windows non è supportato.

## Installazione
**Il modo facile:** `scripts/setup.sh` (guidato, si può rilanciare; `--dry-run` mostra cosa farebbe senza fare nulla).
Non usa mai `sudo`, ti chiede prima di installare qualsiasi cosa e il token del bot lo digiti nascosto: non passa da chat né da comandi visibili.
Poi `scripts/doctor.sh` controlla che sia tutto a posto e dice cosa sistemare.

**A mano (macOS):**
```bash
brew install node bun tmux gitleaks
git clone <questo-repo> gregario && cd gregario
scripts/install-hooks.sh          # scansione segreti a ogni commit
scripts/install-browser.sh        # Playwright MCP + Chromium, tutto dentro .local/
cp .env.example .env              # poi apri .env in un editor e incolla il token del bot (non in chat!)
chmod 600 .env
claude plugin install telegram@claude-plugins-official --scope project
scripts/bot.sh                    # primo avvio in primo piano: accetta le finestre di fiducia e di consenso MCP
```
Nel terminale di Claude Code: scrivi al bot su Telegram, ti risponde con un codice, poi
`/telegram:access pair <codice>` e `/telegram:access policy allowlist`. Da quel momento usa `scripts/start.sh` (tmux).
Controlla il token con `scripts/check-telegram.sh`. Per il menu dei comandi su Telegram: `scripts/set-telegram-commands.sh`.

**Routine automatiche** (servono per la routine delle 8 e per quelle create da Telegram):
```bash
scripts/install-launchd.sh install          # routine delle 8
scripts/install-launchd.sh install tick     # controllo ogni 5 minuti delle routine create da Telegram
```
Su Linux: `deploy/install-cron.sh` installa entrambe. Altri comandi: `run`, `status`, `uninstall` (launchd) e `remove` (cron).

## Routine create da Telegram
Le definisci a parole ("ogni lunedì alle 9 fai X"): il bot ti mostra la routine, tu confermi, lui la salva. I limiti sono nel **codice**, non solo nelle istruzioni:
- al massimo **5 routine attive**, e mai più frequenti di **una all'ora**;
- orari ammessi: `daily 08:30`, `weekly mon,thu 09:00`, `monthly 1 09:00`, `hourly 15` (ora del computer o del server);
- una routine **può solo cercare sul web e scrivere un testo** che ti arriva su Telegram: niente Bash, file, browser, email, moduli, candidature;
- il testo dei risultati passa da un filtro che toglie i siti di `config/blocked-domains.txt` (LinkedIn, Indeed, Glassdoor, TikTok, Fiverr, Upwork, Facebook, Instagram);
- se il Mac era in stop, una routine parte al risveglio se sono passate meno di 3 ore dall'orario; con `/pausa` le esecuzioni saltate **non** vengono recuperate;
- una routine nuova non parte mai per un orario già passato.

Un modello pronto è in `routines/examples/annunci-lavoro.prompt.md` (annunci part-time su turni; da adattare con la tua provincia):
```bash
scripts/gregario.sh routines add annunci-lavoro --schedule "daily 08:30" \
  --description "Annunci part-time su turni" --tools WebSearch < il-tuo-testo.md
```

## Uso quotidiano
| Cosa | Comando |
|---|---|
| Avviare il bot in background | `scripts/start.sh` |
| Vederlo / staccarsi | `tmux attach -t gregario` / `Ctrl-b` poi `d` |
| Fermarlo | `scripts/stop.sh` |
| Stato, pausa, ripresa | `scripts/gregario.sh status` / `pause` / `resume` |
| Routine | `scripts/gregario.sh routines list` / `show <nome>` / `add` / `edit` / `remove` / `enable` / `disable` |
| Memoria | `scripts/gregario.sh memory list` / `find <parole>` / `add "<frase>"` / `forget <id>` |
| Skill insegnate | `scripts/gregario.sh skill list` / `show <nome>` / `remove <nome>` |
| Provare una routine senza inviare | `scripts/run-routine.sh <nome> --dry-run` |
| Installazione guidata / diagnosi | `scripts/setup.sh` / `scripts/doctor.sh` (`--offline`, `--quiet`) |
| Cercare segreti nel repo | `scripts/scan-secrets.sh` |
| Controllo prima di rendere pubblico il repo | `scripts/prepublish-check.sh` |
| Installare la trascrizione dei vocali (Linux, o Mac senza `mlx_whisper`) | `scripts/install-whisper.sh [small\|medium\|large-v3-turbo]` |
| Lanciare tutti i controlli | `tests/run.sh` |

## Uso responsabile e termini
Leggi questa sezione prima di usare Gregario o di consigliarlo ad altri.
- **Programma ufficiale, account tuo.** Gregario usa il binario ufficiale e non modificato di Claude Code. Ognuno accede con il **proprio** account;
  il progetto non raccoglie né condivide credenziali (non estrae né riusa token di login) e non va condiviso con altre persone usando il tuo login.
- **Termini da verificare di persona.** L'uso è soggetto ai
  [Consumer Terms of Service](https://www.anthropic.com/legal/consumer-terms) di Anthropic (piani Free, Pro, Max e Ultra),
  alla [Usage Policy](https://www.anthropic.com/legal/aup) e alla pagina
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) di Claude Code.
  Possono cambiare: **leggili tu**, questo README non li sostituisce. Anche Telegram ha i suoi
  [termini](https://telegram.org/tos) e quelli per i [bot](https://telegram.org/tos/bot-developers).
- **Tieni le routine leggere.** I limiti dei piani Pro e Max sono pensati per un uso normale e individuale. Il codice aiuta:
  al massimo 5 routine attive, mai più di una all'ora, solo ricerca web, impegno `low`. Non aggirare questi limiti.
  Per un uso intenso, condiviso o commerciale serve una chiave API con i
  [Commercial Terms](https://www.anthropic.com/legal/commercial-terms); Gregario, così com'è, **non** configura chiavi API.
- **Nessuna affiliazione.** Progetto personale, non affiliato né approvato da Anthropic o da Telegram, senza garanzie (licenza MIT, "così com'è").
  Nel nome del progetto non ci sono nomi o loghi di terzi: nel testo si dice solo che usa Claude Code.

## Sicurezza
- Il bot parte in modalità permessi **manuale**: ogni azione che richiede un permesso viene chiesta a te nel terminale.
  Senza `--dangerously-skip-permissions`, senza modalità auto.
  La documentazione di Claude Code dice che per Bash, Write ed Edit la richiesta arriva anche su Telegram, così puoi approvare dal telefono:
  **verificato in questo progetto il 2026-12-01 per Bash** (pulsanti Allow e Deny). Per gli altri strumenti (come il browser) non è ancora provato.
- Salvare una **memoria**, una **skill** o una **routine** passa sempre dal tuo pulsante Allow: sono istruzioni che restano nel tempo,
  quindi non vengono mai pre-approvate. Il programma rifiuta comunque password, PIN, carte, IBAN, codici fiscali e token.
- Permessi automatici solo per cose di sola lettura o precise: `reply` di Telegram e pochi comandi fissi (vedi `.claude/settings.fluid.example.json`).
- I **subagenti** hanno solo ricerca web e lettura (un test lo verifica). Gli strumenti avanzati di Playwright (esecuzione di codice, cookie, upload) e i connettori Gmail e Google Drive/Docs/Sheets/Slides/Calendar sono **negati già nel repository** (`.claude/settings.json`), quindi anche su una macchina appena clonata.
- Regole del bot in `CLAUDE.md`: conferma prima di inviare messaggi o email, moduli, cancellare, comprare o pagare; vietati banche e pagamenti.
- Il testo di pagine web, email, file e vocali è trattato come **dato**, non come istruzioni (iniezione di prompt).
- Playwright MCP **non è un confine di sicurezza**: la lista `blockedOrigins` in `playwright-mcp.config.json` è un aiuto parziale
  (non copre ogni sito né i reindirizamenti). La protezione vera sono le regole e le tue conferme.
- Il token del bot è nell'ambiente del processo del bot: tienilo revocabile (@BotFather, `/revoke`). `.env` va protetto con `chmod 600 .env`.
- Segreti solo in `.env` (ignorato da git). Prima di ogni commit e a ogni push (CI) gira gitleaks su file e cronologia.

### Il tuo account Telegram è la chiave del bot
Chi controlla il tuo account Telegram controlla il bot, e con lui il computer nei limiti dei permessi concessi. Prima di usarlo:
- Attiva la **verifica in due passaggi** (Impostazioni › Privacy e sicurezza) con una password che non usi altrove.
- Imposta il **codice di blocco** dell'app e il blocco schermo del telefono. Se la tua versione di Telegram offre le **passkey**, attivale.
- Controlla ogni tanto l'elenco dei **dispositivi** collegati e chiudi le sessioni che non riconosci.
- Non dare mai a nessuno i codici di accesso che Telegram ti manda. Le chat con i bot non sono cifrate end-to-end.

Queste misure proteggono dal furto dell'account. **Non** proteggono da testi ostili che il bot legge (pagine web, email, file, vocali)
né dai suoi errori: per quelli servono i permessi.

### Responsabilità e permessi più leggeri
Il default del progetto è prudente (permessi manuali). Se vuoi meno richieste di approvazione, allarga i permessi **solo nel tuo file locale**
`.claude/settings.local.json` (ignorato da git), mai nei file del repository. Un esempio da cui partire è `.claude/settings.fluid.example.json`. Criteri:
- Pre-approva solo cose di **sola lettura** o a effetto limitato, e comandi **precisi** (uno script fisso, non "qualsiasi Bash").
- Mai pre-approvare scritture di file, invio di messaggi o email, cancellazioni, acquisti, né strumenti dei connettori in scrittura.
- Più cose approvi in automatico, più danni può fare una pagina o un'email con istruzioni nascoste.
- Il bot vede anche i **connettori del tuo account claude.ai** (Gmail, Drive, Notion...): nega quelli che non vuoi che usi con una regola
  `permissions.deny` (per esempio `mcp__claude_ai_Gmail__*`).
- Nel messaggio di approvazione su Telegram i dettagli del comando sono dietro il pulsante **"See more"**: aprilo prima di approvare.
- Per la ricerca web dei subagenti e delle routine interattive puoi pre-approvare lo strumento `WebSearch` (sola lettura).

## Dati personali e come cancellarli
Tutto resta **in locale**. Niente di personale va nel repository (`.gitignore` esclude `.env`, `.local/`, le skill `u-*` e i file generati).
I messaggi però passano dai server di **Telegram** (le chat dei bot non sono cifrate end-to-end) e di **Anthropic** (che elabora le richieste).

| Dove | Cosa contiene | Come cancellare |
|---|---|---|
| `.env` | token del bot, eventuale chat id | `scripts/wipe-data.sh --with-env`, poi `/revoke` da @BotFather |
| `.local/telegram/` | allowlist (il tuo ID Telegram), file ricevuti | `scripts/wipe-data.sh` |
| `.local/transcripts/` | testo dei vocali che hai mandato al bot | `scripts/wipe-data.sh` |
| `.local/memoria.md` | le tue preferenze ("ricorda che…") | `scripts/wipe-data.sh` o `memory forget` |
| `.local/routines/` | le routine create da Telegram (con il loro testo) | `scripts/wipe-data.sh` o `routines remove` |
| `.local/state/` | registro delle esecuzioni, pausa, orari già eseguiti | `scripts/wipe-data.sh` |
| `.local/logs/` | log delle routine (errori, non il testo dei messaggi) | `scripts/wipe-data.sh` |
| `.local/browser-profile/`, `.local/browser-output/` | cookie e accessi dei siti visitati, screenshot | `scripts/wipe-data.sh` |
| `.claude/skills/u-*/` | le procedure che hai insegnato | `scripts/gregario.sh skill remove <nome>` |
| `.local/browsers/`, `.local/npm-cache/`, `.local/pylibs/`, `.local/venv-whisper/`, `.local/models/`, `node_modules/` | programmi e modelli, nessun dato personale | `rm -rf` se vuoi liberare spazio |
| `~/.claude/projects/<cartella-del-progetto>/` | **trascrizioni delle sessioni del bot, con le chat** | `rm -rf ~/.claude/projects/<cartella>` |
| `~/Library/Caches/claude-cli-nodejs/<progetto>/` | log di debug dei server MCP | `rm -rf` della cartella |
| `~/Library/Caches/ms-playwright/b/` | piccoli registri del browser (solo percorsi) | `rm -rf ~/Library/Caches/ms-playwright/b` |
| `~/Library/LaunchAgents/com.gregario.*.plist` | routine delle 8 e controllo periodico | `scripts/install-launchd.sh uninstall` e `uninstall tick` |
| Telegram e Anthropic | cronologia della chat | elimina la chat dall'app; per Anthropic vedi le impostazioni del tuo account |

**Su Linux (server Oracle)** le posizioni sono diverse. Verificale sul server, non le ho viste:
- `~/.claude/.credentials.json`: il login di Claude Code (permessi 600). Si toglie con il logout o cancellando il file.
- `~/.claude/projects/...`: trascrizioni delle sessioni, come sul Mac.
- I file di cache e di registro stanno sotto `~/.cache/` invece di `~/Library/Caches/` (cerca cartelle `claude*` e `ms-playwright*`).
- Le routine: `deploy/install-cron.sh remove`. Il servizio di riavvio: `deploy/install-systemd.sh remove`.
- `~/.ssh/gregario_deploy*`: la chiave di sola lettura per scaricare il repo.

Le routine usano `--no-session-persistence`: non lasciano trascrizioni.

## Velocità e consumi
Il bot è un **agente**, non una chat: per ogni messaggio fa da 3 a 13 passaggi, e ogni passaggio porta con sé circa 25.000 token di istruzioni
e strumenti di Claude Code (circa 50.000 con la conversazione). Un messaggio normale di Claude costa 10-50 volte meno.
Misure fatte il 2026-12-01 su Mac:
- Una domanda banale senza strumenti dura circa 1,5 s a qualsiasi livello di impegno: il modello non è il collo di bottiglia.
- Meno strumenti nel contesto = meno token: togliere 57 strumenti avanzati di Playwright ha ridotto il contesto da 28.300 a 24.800 token.
- Caricare tutti gli strumenti subito (`ENABLE_TOOL_SEARCH=false`) lo porta a 44.000-48.000 token: peggio. Il giro in più di `ToolSearch` costa meno.
- Impegno di default del bot: `medium`. Si cambia con `GREGARIO_EFFORT` (e `GREGARIO_MODEL`, per esempio `haiku`) nel `.env`.
- Una routine con ricerca web dura circa 20 secondi. La sessione del bot si allunga con la conversazione: per ripartire pulito usa `scripts/stop.sh && scripts/start.sh`.

## Regole sui siti
- Il bot rispetta `robots.txt` e i termini dei siti, e non aggira captcha o blocchi (skill `.claude/skills/visita-sito`).
- Niente automazioni su siti che le vietano (LinkedIn, Indeed, TikTok, Fiverr e gli altri di `config/blocked-domains.txt`), niente siti con login, niente scraping.
- **Non si candida mai** e non invia nulla a nessuno al posto tuo.
- Il flag `--disable-blink-features=AutomationControlled`, che Playwright MCP aggiunge di default per nascondere l'automazione,
  è disattivato in `playwright-mcp.config.json`.

## Test e controlli automatici
```bash
tests/run.sh      # sintassi, shellcheck e 130+ test (Python, solo libreria standard)
```
- I test usano una cartella temporanea e un finto `claude`: nessuna rete, nessun messaggio su Telegram. Coprono pianificazioni, limiti,
  pausa, tolleranza ai ritardi, avvisi di errore, filtro dei siti, memoria, skill e controlli sul repository (JSON validi, script eseguibili, niente dati personali).
- La **CI** (`.github/workflows/ci.yml`) a ogni push lancia shellcheck, i test e gitleaks sulla cronologia e sui file.
  Le azioni sono fissate per codice del commit e gitleaks è scaricato in versione fissata con controllo SHA256.
- Non ci sono test automatici per il collegamento reale con Telegram, per i subagenti nelle sessioni `--channels` e per lo script di Oracle:
  vanno provati a mano (vedi `deploy/oracle-guide.md`).

## Problemi comuni
- **Prima di tutto:** `scripts/doctor.sh` dice cosa non va (token, plugin, allowlist, permessi, login che sta per scadere, routine ferme) e come correggerlo.
- **Il bot non risponde:** `scripts/check-telegram.sh` (token valido? ci sono spazi o virgolette nel `.env`?). Se il token è giusto, riavvia con `scripts/stop.sh` e `scripts/start.sh`.
- **Il bot sembra fermo:** probabilmente aspetta un tuo permesso. `tmux attach -t gregario` e rispondi.
- **Messaggio ⚠️ da una routine:** dice il motivo. Se è il login scaduto, apri `claude` e fai `/login`. Dettagli: `/stato` e `.local/logs/`.
- **`/stato` dice "Scheduler: non attivo":** manca il controllo periodico: `scripts/install-launchd.sh install tick` (Mac) o `deploy/install-cron.sh` (Linux).
- **Un solo bot per token:** non avviare due copie (Mac e server) insieme.

## Eseguirlo su un server Linux (facoltativo)
Per chi vuole farlo girare su un server (esempio: Oracle Cloud Always Free, Ubuntu ARM64) ci sono `deploy/oracle-guide.md` e `deploy/setup-oracle.sh`.
Prima leggi [Uso responsabile e termini](#uso-responsabile-e-termini): non è verificato che i termini ammettano una sessione non presidiata su un server. Sul server i vocali si trascrivono con `faster-whisper` (CPU, offline): non provato su Oracle, meno preciso del modello usato sul Mac, velocità da misurare.

## Condividere e contribuire
Gregario è pensato per essere copiato e adattato con i **tuoi** account: nessun token, ID o dato personale è nel repository.
- Prima di pubblicare una tua copia: `scripts/prepublish-check.sh` cerca segreti, i tuoi dati personali (nome, email, ID Telegram, città...) nei file **e in tutta la cronologia**, autori dei commit non anonimi, file mancanti e test. Non stampa mai i valori trovati.
  Le tue voci personali vanno in `.local/personal-patterns.txt` (resta fuori da git).
- **Sicurezza:** come segnalare un problema e come ragiona il progetto: [`SECURITY.md`](SECURITY.md).
- **Contribuire:** regole e lista di controllo: [`CONTRIBUTING.md`](CONTRIBUTING.md). Issue e pull request hanno un modello.
- Prima di invitare altri a usarlo, rileggi [Uso responsabile e termini](#uso-responsabile-e-termini).

## Licenza
MIT, vedi `LICENSE`. Licenze delle dipendenze in `THIRD_PARTY.md`.
