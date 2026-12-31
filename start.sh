#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python -m investpilot serve "$@"; fi
exec python3 -m investpilot serve "$@"
