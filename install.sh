#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(uname -s)" == Darwin && "$EUID" != 0 ]] || { echo "Run as your signed-in macOS user without sudo." >&2; exit 1; }

if [[ ! -x .venv/bin/python ]]; then
    if command -v python3.14 >/dev/null; then
        python3.14 -m venv .venv
    else
        python3 -m venv .venv
    fi
fi
.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Install Python 3.10 or newer and recreate .venv")'
.venv/bin/python -m pip install 'playwright>=1.50,<2'
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest discover -v
.venv/bin/python schedule.py daily
