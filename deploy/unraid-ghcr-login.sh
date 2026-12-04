#!/bin/bash
# Unraid User Scripts Vorlage – Zeitplan: "At Startup of Array"
# Nur noetig, wenn dein GHCR-Image PRIVAT ist! (Bei einem oeffentlichen Repo/Package ist kein Login noetig.)
# Haelt den privaten GHCR-Login nach jedem NAS-Neustart aktiv (da /root/.docker/config.json im RAM liegt).
#
# Einmalig im Unraid-Terminal vorbereiten:
#   mkdir -p /mnt/user/appdata/stonkarr/secrets
#   printf '%s' 'DEIN_GITHUB_CLASSIC_PAT_MIT_READ_PACKAGES' > /mnt/user/appdata/stonkarr/secrets/ghcr.pat
#   chmod 600 /mnt/user/appdata/stonkarr/secrets/ghcr.pat

set -euo pipefail

GITHUB_USER="DEIN-GITHUB-NAME"
PAT_FILE="/mnt/user/appdata/stonkarr/secrets/ghcr.pat"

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
