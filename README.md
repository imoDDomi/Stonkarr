# Stonkarr

Self-hosted, wartungsarmer **Tages-Aktienassistent** (Einzelcontainer fuer Unraid, 100 % Python-Standardbibliothek, keine externen CDNs). Analysiert einmal pro Boersentag deine Depot-Aktien auf **5 Handelstage** und **20 Handelstage**, bewertet Nachrichten + Marktdaten mit **Gemini** (`gemini-3.8-flash` mit automatischem Fallback auf `gemini-3.5-flash-lite`), fuehrt ein unveraenderliches **Prognosejournal** und schickt dir eine handlungsorientierte Kurzfassung mit Direktlink zum Lauf per **Pushover** aufs Handy.

---

## Highlights
- **Zero-Maintenance-Workflow:** Push/Merge auf `main` -> GitHub Actions fuehrt Tests & Container-Smoke-Test aus -> veroeffentlicht das getestete Image als `:sha-<commit>` & `:stable` auf GHCR -> Unraid aktualisiert nachts automatisch (*CA Auto Update Applications*).
- **2-Feld-Aktienpflege & Trade-Republic CSV Watch-Ordner:** Beim manuellen Anlegen genuegen **Symbol + Name** – alternativ wirfst du einfach deinen offiziellen Trade-Republic Transaktionsexport in den gemappten `/import`-Ordner (Stonkarr aktualisiert automatisch alle gehaltenen/verkauften Aktien, verwirft alle Euro-Betraege/Stueckzahlen/IBANs und loescht die CSV sofort wieder).
- **Modernes Dark-/Light-UI (Smartphone-ready):** Glassmorphism-Oberflaeche mit Signal-Gruen, umschaltbarem Dark/Light-Mode, durchgehendem 24h-Format (`HH:MM DD-MM-YYYY`) und klickbaren Pushover-Direktlinks auf den jeweiligen Lauf.
- **Nachvollziehbar & ehrlich:** Evidenz-Score 1–10 (ohne Kalibrierung gedeckelt auf 8), Pflicht-Quellen-IDs (keine Halluzinationen), ausgewogene Quoten (Unternehmens-PR verdraengt keine Risiken), ungedeckelte Risikowarnungen, maximal 1 Chancen-Prioritaet pro Tag.
- **Sicher & datensparsam:** Admin-Login mit Einmal-Setup-Key + CSRF-Schutz im Container, getrennte `/data`- und `/secrets`-Volumes, SSRF-Schutz, automatische WAL-sichere Online-Backups vor jeder Migration und einmal taeglich, niemals private Depotwerte in APIs oder Push-Nachrichten.

---

## Schnellstart lokal (macOS / Linux)

```bash
# 1. Pruefen & alle Tests ausfuehren
./scripts/dev check

# 2. Lokale Web-UI starten (nutzt .local/ fuer Datenbank & Keys, oeffnet Browser auf macOS)
./start.sh
# oder direkt ohne Browser-Auto-Open:
./scripts/dev start

# 3. Isolierter Demo-Modus (0 externe API-Aufrufe, keine Keys noetig)
./scripts/dev demo
```

> Bestehende Aktien aus einer frueheren `.local/spike.sqlite` werden beim ersten Start automatisch in die neue Datenbank uebernommen.

---

## Betrieb auf Unraid (Einmalige Einrichtung)

Die vollstaendige Schritt-fuer-Schritt-Anleitung (GitHub-Repo pushen, optionales PAT/User-Script fuer private GHCR-Images, Template-Import, *CA Auto Update Applications*, Pushover & 60-Sekunden-Rollback) findest du in:

- **[docs/unraid-setup.md](docs/unraid-setup.md)**
- **[deploy/Dockerfile](deploy/Dockerfile)**
- **[deploy/unraid-template.xml](deploy/unraid-template.xml)**
- **[deploy/unraid-ghcr-login.sh](deploy/unraid-ghcr-login.sh)** *(nur bei privatem GHCR-Image noetig)*

---

## Projektstruktur

```text
app/                      Produktions-Anwendung (Backend + statische Web-UI unter app/static/)
deploy/                   Dockerfile (Unraid UID 99:100), Unraid-Template & GHCR-Startup-Skript
scripts/dev               Einheitliche Kommandos (setup, start, demo, test, check, image-test)
tests/                    Unit- & Integrationstests
.github/workflows/        CI & GHCR-Publish Workflow (Test -> Build -> Smoke-Test -> :stable)
docs/                     Unraid-Anleitung, Architekturentscheidungen & P0/P0.5-Testprotokolle
```

---

## Wichtige Hinweise (Disclaimer)
- **Keine Anlageberatung:** Stonkarr ist ein reines privates Informations- und Analyse-Werkzeug und stellt keine Anlageberatung, Finanzdienstleistung oder Kauf-/Verkaufsempfehlung dar. Alle Entscheidungen erfolgen auf eigenes Risiko.
- **Eigene API-Keys & Anbieter-AGB:** Stonkarr liefert keine API-Schluessel mit. Jeder Betreiber nutzt eigene API-Schluessel (z. B. Google Gemini, Alpaca, EODHD) und ist selbst fuer die Einhaltung der jeweiligen Nutzungsbedingungen verantwortlich.
- **Unabhaengiges Projekt:** Stonkarr ist ein eigenstaendiges Open-Source-Hobbyprojekt und steht in keiner Verbindung zum *Servarr*-Projekt (Sonarr/Radarr/etc.) oder zu Trade Republic.

## Lizenz
Eigener Code: **MIT** ([LICENSE](LICENSE)). Hinweise zu Python-Standardbibliothek & Basisimage: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
