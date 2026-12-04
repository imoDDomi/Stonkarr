#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8080}"

echo "Starte Stonkarr..."
echo "Weboberflaeche: http://${HOST}:${PORT}"
echo "Beenden mit Strg+C"
echo ""

# Oeffnet optional den Browser unter macOS nach kurzem Startpuffer (deaktivierbar via NO_BROWSER=1)
if [ "${NO_BROWSER:-0}" != "1" ] && command -v open >/dev/null 2>&1; then
  (sleep 1 && open "http://${HOST}:${PORT}") >/dev/null 2>&1 &
fi

exec ./scripts/dev start
