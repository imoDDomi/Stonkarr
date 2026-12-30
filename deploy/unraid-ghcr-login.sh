#!/bin/bash
# Unraid User Scripts Vorlage – Zeitplan: "At Startup of Array"
# Nur noetig, wenn dein GHCR-Image PRIVAT ist! (Bei einem oeffentlichen Repo/Package ist kein Login noetig.)
# Haelt den privaten GHCR-Login nach jedem NAS-Neustart aktiv (da /root/.docker/config.json im RAM liegt).
#
# Einmalig im Unraid-Terminal vorbereiten:
#   install -d -m 700 /mnt/cache/appdata/stonkarr-registry
#   read -rs -p "GHCR token (read:packages): " GHCR_TOKEN
#   (umask 077 && printf '%s' "$GHCR_TOKEN" > /mnt/cache/appdata/stonkarr-registry/ghcr.pat)
#   unset GHCR_TOKEN

set -euo pipefail

GITHUB_USER="DEIN-GITHUB-NAME"
PAT_FILE="/mnt/cache/appdata/stonkarr-registry/ghcr.pat"

if [ ! -f "$PAT_FILE" ]; then
  echo "[stonkarr] PAT-Datei fehlt: $PAT_FILE" >&2
  exit 1
fi

# Warten, bis der Docker-Daemon nach dem Array-Start bereit ist
for _ in $(seq 1 20); do
  if docker info >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

tr -d '\r\n' < "$PAT_FILE" | docker login ghcr.io --username "$GITHUB_USER" --password-stdin
echo "[stonkarr] GHCR-Login erfolgreich wiederhergestellt."
