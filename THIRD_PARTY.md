# Licenze di terze parti

Gregario è sotto licenza **MIT** (vedi `LICENSE`). Usa i programmi qui sotto **senza includerli nel repository**:
vengono installati sulla tua macchina. Controllo fatto il 2026-12-01 (aggiornato per la Fase 2).

## Dipendenze del progetto (`package-lock.json`)

| Pacchetto | Versione | Licenza | Uso |
|---|---|---|---|
| `@playwright/mcp` | 0.0.86 | Apache-2.0 | server MCP del browser |
| `playwright` | 1.66.0-alpha-2026-11-18 | Apache-2.0 | dipendenza di `@playwright/mcp` |
| `playwright-core` | 1.66.0-alpha-2026-11-18 | Apache-2.0 | dipendenza di `@playwright/mcp` |

## Componenti installati a parte

| Componente | Licenza | Nota |
|---|---|---|
| Plugin Telegram per Claude Code (`telegram@claude-plugins-official`) | Apache-2.0 | le sue dipendenze `grammy` e `@modelcontextprotocol/sdk` sono MIT |
| Chromium di Playwright | BSD-3-Clause e licenze di sue componenti | scaricato in `.local/browsers/` |
| Claude Code | termini commerciali di Anthropic | programma ufficiale, non ridistribuito qui |
| gitleaks | MIT | scansione segreti |
| tmux | ISC | sessione in background |
| Bun | MIT (con componenti LGPL-2.0+, Apache-2.0, BSD, ecc.) | serve al plugin Telegram |
| faster-whisper 1.2.1, CTranslate2, onnxruntime | MIT | trascrizione dei vocali (`scripts/install-whisper.sh`), in `.local/venv-whisper/` |
| PyAV (`av`), tokenizers, huggingface-hub, numpy | BSD-3-Clause, Apache-2.0, BSD-3-Clause | dipendenze di faster-whisper. I pacchetti di PyAV contengono librerie FFmpeg con licenze proprie (LGPL/GPL secondo la compilazione): installate, non ridistribuite |
| Modello Whisper "small" (convertito per CTranslate2) | MIT secondo Whisper di OpenAI (scheda del modello non letta: da ricontrollare) | scaricato in `.local/models/` |
| Python 3 (solo libreria standard) | PSF License | `scripts/gregario.py` e i test: nessun pacchetto aggiuntivo |
| shellcheck (strumento di sviluppo, via `shellcheck-py`) | GPL-3.0-or-later | solo controllo degli script, installato in `.local/pylibs/`, **non** incluso nel repo |
| `actions/checkout` (GitHub Actions) | MIT | usata dalla CI, fissata per codice del commit |
| gitleaks nella CI | MIT | scaricato a ogni esecuzione in versione fissata, con controllo SHA256 |

## Compatibilità
- MIT, ISC, BSD e Apache-2.0 sono compatibili con una licenza MIT per l'uso come dipendenze.
- Se un giorno **ridistribuirai** questi componenti (per esempio un'immagine Docker con dentro Chromium o Bun),
  dovrai rispettare i loro avvisi di licenza (`NOTICE` di Apache-2.0, parti LGPL di Bun). Oggi non lo fai.
- Questo file è un controllo tecnico, non un parere legale.
