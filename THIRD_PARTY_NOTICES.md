# Third-Party Notices & Licensing

## Original Code
All original source code, icons, templates, and documentation in this repository (`app/`, `deploy/`, `scripts/`, `tests/`, `docs/`) are licensed under the **MIT License** (see [LICENSE](LICENSE)).

## Runtime Dependencies (Python)
Stonkarr uses exclusively the **Python Standard Library** (zero external PyPI packages and zero external frontend CDNs or remote web fonts).

- **Python 3.12 Standard Library**
  - License: Python Software Foundation License Version 2 (`PSF-2.0`)
  - Source: https://docs.python.org/3/license.html

## Container Base Image (`deploy/Dockerfile`)
The OCI container image is based on the official Debian-based Python slim image:

- **`python:3.12-slim`** (Debian Bookworm)
  - Includes the Debian base system plus two explicitly installed system packages:
    - **`tzdata`** (IANA Time Zone Database — Public Domain)
    - **`ca-certificates`** (Mozilla Root Certificates — MPL-2.0 / GPL-2.0-or-later, installed unmodified via `apt-get`)
  - Complete Debian copyright notices remain available inside the container at `/usr/share/doc/*/copyright`.

## External Services & Data Providers (Not Bundled)
The following services are not distributed with this repository; operators optionally configure them using their own accounts and API keys:

- GitHub / GitHub Container Registry (GHCR)
- Unraid OS / Docker Engine
- Google Gemini API (`generativelanguage.googleapis.com`)
- Alpaca Market Data API (`data.alpaca.markets`)
- EODHD API (`eodhd.com`)
- Frankfurter FX API (`api.frankfurter.dev`), European Central Bank (`ecb.europa.eu`), SEC EDGAR (`data.sec.gov`, `www.sec.gov`), EU TED (`api.ted.europa.eu`), Google News RSS (`news.google.com`), GDELT (`api.gdeltproject.org`), public media/IR RSS feeds
- Optional push delivery: Pushover API (`api.pushover.net`)
