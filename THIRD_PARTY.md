# Third-party licenses

Gregario is under the **MIT** license (see `LICENSE`). It uses the programs below **without including them in the repository**:
they are installed on your machine. Check done on 2026-12-01; the voice models were re-checked on 2026-12-02.

## Project dependencies (`package-lock.json`)

| Package | Version | License | Use |
|---|---|---|---|
| `@playwright/mcp` | 0.0.86 | Apache-2.0 | browser MCP server |
| `playwright` | 1.66.0-alpha-2026-11-18 | Apache-2.0 | dependency of `@playwright/mcp` |
| `playwright-core` | 1.66.0-alpha-2026-11-18 | Apache-2.0 | dependency of `@playwright/mcp` |

## Components installed separately

| Component | License | Note |
|---|---|---|
| Telegram plugin for Claude Code (`telegram@claude-plugins-official`) | Apache-2.0 | its dependencies `grammy` and `@modelcontextprotocol/sdk` are MIT |
| Playwright's Chromium | BSD-3-Clause and the licenses of its components | downloaded into `.local/browsers/` |
| Claude Code | Anthropic's terms (Consumer or Commercial, depending on your plan: see the README) | official program, not redistributed here |
| gitleaks | MIT | secret scanning |
| tmux | ISC | background session |
| Bun | MIT (with LGPL-2.0+, Apache-2.0, BSD, etc. components) | needed by the Telegram plugin |
| faster-whisper 1.2.1, CTranslate2, onnxruntime | MIT | voice transcription (`scripts/install-whisper.sh`), in `.local/venv-whisper/` |
| PyAV (`av`), tokenizers, huggingface-hub, numpy | BSD-3-Clause, Apache-2.0, BSD-3-Clause | dependencies of faster-whisper. PyAV's packages contain FFmpeg libraries with their own licenses (LGPL/GPL depending on the build): installed, not redistributed |
| `mlx-whisper` 0.4.3 (Mac voice transcription, installed by you with pip) | MIT | not part of this repository |
| Whisper "small" model, converted for CTranslate2 (`Systran/faster-whisper-small`) | MIT, as declared on its Hugging Face page (read on 2026-12-02) | downloaded into `.local/models/`; the original `openai/whisper-small` page declares Apache-2.0 and the `openai/whisper` repository MIT: both are permissive |
| Whisper "large-v3-turbo" model, converted for MLX (`mlx-community/whisper-large-v3-turbo`, default on the Mac) | **no license declared** on the conversion's Hugging Face page (checked on 2026-12-02); the original `openai/whisper-large-v3-turbo` declares MIT | downloaded by `mlx_whisper` into the Hugging Face cache of your Mac, never by this repository and never redistributed. If you prefer a model with a declared license, set `MLX_WHISPER_MODEL` in `.env` |
| Python 3 (standard library only) | PSF License | `scripts/gregario.py` and the tests: no additional packages |
| shellcheck (development tool, via `shellcheck-py`) | GPL-3.0-or-later | script checking only, installed in `.local/pylibs/`, **not** included in the repo |
| `actions/checkout` (GitHub Actions) | MIT | used by the CI, pinned by commit hash |
| gitleaks in the CI | MIT | downloaded on every run in a pinned version, with a SHA256 check |

## Compatibility
- MIT, ISC, BSD and Apache-2.0 are compatible with an MIT license for use as dependencies.
- If one day you **redistribute** these components (for example a Docker image with Chromium or Bun inside),
  you will have to respect their license notices (Apache-2.0 `NOTICE`, LGPL parts of Bun). Today you do not.
- This file is a technical check, not legal advice.
