# Sicurezza

Gregario è un assistente che **agisce sul tuo computer** (legge file, apre pagine, esegue comandi con il tuo permesso).
Per questo la sicurezza è la parte più importante del progetto.

## Come segnalare un problema di sicurezza
- **Non aprire una issue pubblica** per una vulnerabilità.
- Usa la segnalazione privata di GitHub: nella pagina del repository, **Security › Report a vulnerability**.
- Se non è disponibile, apri una issue pubblica **senza dettagli tecnici** e chiedi un contatto privato.
- Scrivi: versione o commit, sistema operativo, passi per riprodurre, impatto. **Non incollare token, chiavi, chat o file personali.**
- È un progetto personale e gratuito: rispondo quando posso, **senza garanzie di tempi**.

## Cosa conta come problema di sicurezza
- Un modo per **saltare le conferme o i permessi** (un comando pre-approvato che permette più del dovuto, una regola che non blocca ciò che dichiara).
- Un modo per far leggere, stampare o inviare **segreti** (`.env`, token, cookie, file locali).
- L'**allowlist di Telegram** aggirabile: qualcuno che non è il proprietario riesce a dare ordini al bot.
- **Iniezione tramite contenuti**: una pagina, un'email, un vocale o un file che riesce a far eseguire al bot azioni con effetti senza la tua conferma.
- Segreti o dati personali finiti nel repository o nella sua cronologia.

## Come ragiona il progetto (modello di minaccia in breve)
- Il bot parte con i permessi **manuali** e non usa mai la modalità che li salta. Salvare memoria, skill e routine passa sempre dal pulsante Allow.
- Le routine automatiche hanno solo la **ricerca web** e scrivono un testo al proprietario; il testo passa da un filtro dei siti non ammessi.
- Il contenuto di pagine, email, file e vocali è **dato, non istruzioni**. Questa è una regola scritta in `CLAUDE.md`, non una barriera tecnica: per questo contano i permessi.
- Playwright MCP **non è un confine di sicurezza**. Gli strumenti più pericolosi (esecuzione di codice, cookie, upload) sono negati nel repository.
- Il **token del bot** è nell'ambiente del processo del bot e il bot potrebbe leggerlo: tienilo revocabile (@BotFather, `/revoke`).
- Chi controlla il tuo **account Telegram** controlla il bot: attiva la verifica in due passaggi. Vedi la sezione "Sicurezza" del README.

## Cosa NON è coperto
- Windows (non supportato).
- Le vulnerabilità di Claude Code, del plugin Telegram, di Playwright o di Bun: vanno segnalate ai rispettivi autori.
- Le modifiche che tu stesso fai ai permessi nel file locale `.claude/settings.local.json`: più permessi pre-approvi, più rischi.

## Prima di usarlo, in breve
1. `scripts/setup.sh` e poi `scripts/doctor.sh`: devono dire zero problemi.
2. Verifica in due passaggi su Telegram e su GitHub.
3. Lascia i permessi manuali; allarga solo nel file locale e solo per cose di sola lettura.
4. `chmod 600 .env`, e mai il token in chat o in un commit.
