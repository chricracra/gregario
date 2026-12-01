# Contribuire a Gregario

Grazie dell'interesse! Gregario è un progetto personale reso pubblico perché altri lo possano copiare e adattare con i propri account.
Puoi scrivere issue e pull request in **italiano o in inglese**.

## Principi (non negoziabili)
1. **Privacy.** Niente dati personali nel repository: né tuoi né di altri (nomi, email, ID Telegram, città, percorsi del tuo computer, chat).
   Gli esempi usano segnaposto. Lancia `scripts/prepublish-check.sh` prima di aprire una pull request.
2. **Permessi prudenti.** Nel repository si pre-approva soltanto `reply` di Telegram. Un permesso in più nel repository (`.claude/settings.json`)
   non verrà accettato: va nel file locale dell'utente, con l'esempio in `.claude/settings.fluid.example.json`.
3. **Mai saltare le conferme.** Niente modalità che salta i permessi, niente chiavi API, niente uso dei token di login nel codice.
4. **Rispetto dei siti.** Niente automazioni su siti che le vietano (elenco in `config/blocked-domains.txt`), niente aggiramento di captcha o blocchi.
5. **Cambi a file sensibili spiegati.** Se tocchi `.claude/settings.json`, `CLAUDE.md`, `scripts/bot.sh`, `scripts/run-routine.sh` o i subagenti,
   spiega nella descrizione perché non indebolisce nessuna protezione.

## Come si lavora
```bash
git clone <il-tuo-fork> gregario && cd gregario
scripts/setup.sh --dry-run        # vedi cosa farebbe
scripts/install-hooks.sh          # scansione dei segreti a ogni commit (serve gitleaks)
tests/run.sh                      # sintassi, shellcheck e test: devono passare
```
- Solo libreria standard di Python (3.9+) e Bash; niente dipendenze nuove senza una buona ragione, e vanno aggiunte a `THIRD_PARTY.md` con la licenza.
- Gli script passano `shellcheck` senza avvisi. Se ne silenzi uno, scrivi perché nel commento.
- Ogni cambiamento di comportamento ha un **test** (si usano cartelle temporanee e programmi finti: niente rete, niente Telegram, niente messaggi veri).
- Commit piccoli e chiari. Nessun segreto, mai: il commit viene bloccato se gitleaks ne trova.
- Deve funzionare su **macOS e Linux** (anche Ubuntu ARM64). Se non puoi provare una delle due, dillo nella pull request.

## Prima di aprire la pull request
- [ ] `tests/run.sh` passa
- [ ] `scripts/prepublish-check.sh --skip-tests` non trova problemi
- [ ] nessun dato personale, nessun percorso del tuo computer
- [ ] documentazione aggiornata (README, guida Oracle) se cambia il comportamento
- [ ] spiegato come l'hai provato e cosa **non** hai potuto provare
