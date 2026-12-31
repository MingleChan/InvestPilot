#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python -B -m investpilot.bootstrap install "$@"; fi
if ! command -v python3 >/dev/null 2>&1; then
    echo "Install Python >=3.11.5 with venv (3.12 recommended)." >&2; exit 1
fi
exec python3 -B -m investpilot.bootstrap install "$@"
