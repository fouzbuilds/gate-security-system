#!/bin/bash
# Starts a throw-away server on a temp data folder, runs a browser script against it, then stops the server.
# Usage: tests/ui/run_ui.sh <script.mjs> [seed]
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$(dirname "$HERE")")"
PY="${PY:-$ROOT/.venv/bin/python}"; [ -x "$PY" ] || PY=python3
BT="${BT:-/tmp/bt}"      # folder where:  npm i puppeteer-core @sparticuz/chromium
export UGV_DATA_DIR=/tmp/uitest UGV_SKIP_AI=1 UGV_SKIP_MAINTENANCE=1 UGV_PORT=8123 UGV_HOST=127.0.0.1
rm -rf /tmp/uitest; mkdir -p /tmp/uitest
if [ "$2" = "seed" ]; then "$PY" "$ROOT/tests/seed_ui_data.py"; fi
"$PY" "$ROOT/backend/main.py" > /tmp/ui_server.log 2>&1 &
SP=$!
trap 'kill $SP 2>/dev/null' EXIT
for i in $(seq 1 40); do curl -sf localhost:8123/api/health >/dev/null && break; sleep 0.5; done
cp "$HERE/$1" "$BT/" && cd "$BT" && node "$1"
