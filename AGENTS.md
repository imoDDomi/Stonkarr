# AGENTS.md – Stonkarr

Kurzanleitung fuer lokale Entwicklung und KI-Agenten in diesem Repository.

## Architektur auf einen Blick
- **Einzelcontainer, reine Python-Standardbibliothek (Python 3.9+ / Container: Python 3.12):** 0 Drittanbieter-Python-Pakete, 0 externe Frontend-CDNs.
- **Code:** `app/` (Backend + statische Web-UI unter `app/static/`), `deploy/` (`Dockerfile`, Unraid-Template, GHCR-Startup-Skript), `scripts/dev` (einheitlicher Einstieg), `tests/` (Unit- & Integrationstests).
- **Persistenz:** Zwei getrennte Verzeichnisse – `DATA_DIR` (SQLite im WAL-Modus + Online-Backups) und `SECRETS_DIR` (`secrets.json` mit `chmod 600`, `auth.json`, Einmal-`setup_key.txt`). Lokal standardmaessig unter `.local/`.

## Standard-Kommandos (immer ueber `./scripts/dev`)
- `./scripts/dev setup` – Prueft Python 3.9+ und legt lokale Ordner unter `.local/` an.
- `./scripts/dev check` – Vollpruefung: Bytecode-Compile, Pflichtdateien, Stdlib-Only-AST-Pruefung, Frontend-DOM-ID-Abgleich, Geheimnis-Hygiene und komplette Testsuite.
- `./scripts/dev test` – Fuehrt alle Tests unter `tests/` aus.
- `./scripts/dev demo` – Startet die App im isolierten Demo-Modus (`.local/demo`, 0 externe API-Aufrufe, ohne Login).
- `./scripts/dev start` – Startet die App lokal mit `.local/` (Live-faehig).
- `./scripts/dev image-test` – Baut `deploy/Dockerfile`, prueft `/health/live`, `/health/ready`, Demo-Lauf, Online-Backup, sauberen `SIGTERM`-Stopp und Persistenz nach Container-Neustart.

## Verbindliche Regeln
1. **Keine Geheimnisse oder privaten Depotwerte im Repository:** `.local/`, `secrets.json`, `auth.json`, `setup_key.txt`, `*.pat`, `*.sqlite` bleiben strikt ignoriert. Private Stueckzahlen oder Euro-Betraege duerfen niemals in API-Anfragen, LLM-Prompts oder Push-Nachrichten gelangen.
2. **Keine ungenehmigten Fremdpakete:** `app/` bleibt bei der Python-Standardbibliothek (Pruefung via `./scripts/dev check`).
3. **Sicherheit & Zuverlaessigkeit:** Externe URLs immer ueber `validate_public_url()` (SSRF-Schutz) pruefen; SSL-Zertifikatspruefung niemals deaktivieren; Gemini 3.8 Flash maximal 1 Retry bei HTTP 503 vor Fallback auf `gemini-3.5-flash-lite`.
4. **Release-Pfad:** Vor jedem Merge auf `main` muss `./scripts/dev check` gruen sein. Push auf `main` baut, testet und veroeffentlicht das identische Image ueber `.github/workflows/ci-publish.yml` nach GHCR (`:sha-...` und `:stable`).
