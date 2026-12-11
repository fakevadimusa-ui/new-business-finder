#!/bin/bash
# One-time setup. Run from this folder:  ./setup.sh
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m playwright install chromium
echo "Setup done. Now open Claude Code in this folder and say: find new businesses in <your city, state>"
