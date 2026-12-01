#!/usr/bin/env bash
# Activates the project's git hooks (for this repository only).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
chmod +x .githooks/pre-commit scripts/*.sh
git config core.hooksPath .githooks
echo "Hook activated: every commit first goes through scripts/scan-secrets.sh"
