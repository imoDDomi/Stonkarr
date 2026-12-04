# Third-Party Notices & Lizenz-Uebersicht

## Eigener Code
Dieser Repository-Code (`app/`, `deploy/`, `scripts/`, `tests/`, `docs/`) steht unter der **MIT-Lizenz** (siehe [LICENSE](LICENSE)).

## Laufzeit-Abhaengigkeiten (Python)
Die Anwendung nutzt ausschliesslich die **Python-Standardbibliothek** (keine externen PyPI-Pakete und keine externen Frontend-CDNs/Fonts).

- **Python 3.12 Standard Library**
  - Lizenz: Python Software Foundation License Version 2 (`PSF-2.0`)
  - Quelle: https://docs.python.org/3/license.html

## Container-Basisimage (`deploy/Dockerfile`)
Das OCI-Image basiert auf dem offiziellen Debian-basierten Python-Image:

- **`python:3.12-slim`** (Debian Bookworm)
  - Enthaelt das Debian-Basissystem sowie die im `Dockerfile` explizit installierten Systempakete:
    - **`tzdata`** (IANA Time Zone Database – Public Domain)
    - **`ca-certificates`** (Mozilla Root Certificates – MPL-2.0 / GPL-2.0-or-later, unveraendert als Systempaket ueber `apt-get` installiert)
  - Die vollstaendigen Debian-Urheberrechtshinweise liegen im Container wie ueblich unter `/usr/share/doc/*/copyright`.

## Externe Dienste & Datenanbieter (nicht im Code enthalten)
Die folgenden Plattformen und APIs werden nicht mit diesem Repository ausgeliefert, sondern optional vom Betreiber selbst ueber eigene Konten bzw. API-Schluessel konfiguriert:

- GitHub / GitHub Container Registry (GHCR)
- Unraid OS / Docker Engine
- Google Gemini API (`generativelanguage.googleapis.com`)
- Alpaca Market Data API (`data.alpaca.markets`)
- EODHD API (`eodhd.com`)
- Frankfurter FX API (`api.frankfurter.dev`), Europaeische Zentralbank (`ecb.europa.eu`), SEC EDGAR (`data.sec.gov`, `www.sec.gov`), EU TED (`api.ted.europa.eu`), Google News RSS (`news.google.com`), GDELT (`api.gdeltproject.org`), oeffentliche Medien-/IR-RSS-Feeds
- Optionale Push-Ziele: Telegram Bot API, ntfy, Discord Webhook oder benutzerdefinierter HTTPS-Webhook
