#!/bin/bash
set -eu
cd "$(dirname "$0")"
[ "$(uname -s)" = Darwin ] || { echo 'Requires macOS'; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,10), "Install Python 3.10 or newer"'
python3 -m venv .venv
.venv/bin/python -m pip install 'playwright>=1.50,<2'
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest
.venv/bin/python -c 'from watch import notify; notify("Test notification. First scan starts shortly.")'
.venv/bin/python schedule.py daily
