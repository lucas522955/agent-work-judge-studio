#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  exec python3 -m awj_studio serve --app "$@"
else
  exec python -m awj_studio serve --app "$@"
fi
