<p align="center">
  <img src="app/static/icon.svg" alt="Stonkarr" width="96" height="96" />
</p>

<h1 align="center">Stonkarr</h1>

<p align="center">
  <strong>Self-hosted, zero-maintenance daily equity intelligence &amp; briefing assistant for Unraid</strong><br/>
  Pure Python Standard Library · Zero external CDNs · Dark/Light Glassmorphism UI · English &amp; German
</p>

---

## Overview

**Stonkarr** runs as a single lightweight Docker container on Unraid (or locally on macOS/Linux). Once per trading day, it collects real market prices and news across your portfolio stocks, evaluates **5-trading-day** and **20-trading-day** horizons with **Google Gemini** (`gemini-3.8-flash` with automatic fallback to `gemini-3.5-flash-lite`), archives immutable directional calls in a **Forecast Journal**, and delivers concise **Pushover** alerts with a clickable deep link straight to each report.

## Key Features
- **Zero-Maintenance CI/CD & Unraid Auto-Updates:** Push to `main` (or push a `v*` tag) → GitHub Actions runs tests, builds the container, runs a restart-persistence smoke test, publishes `:stable` / `:vX.Y.Z` / `:sha-...` to GHCR, and creates a GitHub Release. Unraid *CA Auto Update Applications* applies updates overnight.
- **2-Field Stock Management & Trade Republic CSV Watch Folder (`/import`):** Add stocks manually with just **Symbol + Name** (exchange tickers, US-ADR mapping, SEC CIK, and news queries auto-resolve), or drop your official Trade Republic transaction CSV into `/import` — Stonkarr imports held positions, disables sold positions, auto-enriches all metadata, discards all Euro/share amounts and IBANs, and **immediately deletes the CSV file**.
- **Action-First Pushover Alerts:** Buy/Sell alerts appear immediately in the lock-screen headline with high priority and a clickable link (`/?run=<id>`) straight to that briefing. Pure *Hold* positions never create noisy headlines.
- **Modern Dark/Light UI + Smartphone Support:** Obsidian glassmorphism design with signal-green accents, persistent Dark/Light toggle, live **English / German** language switch (saved per user), and consistent 24h `HH:MM DD-MM-YYYY` timestamps everywhere.
- **Secure & Privacy-First:** PBKDF2-HMAC-SHA256 admin login with persistent 90-day *Stay signed in* (`sessions.json` hashed on disk), CSRF protection, isolated `/data`, `/secrets` (`0600`), and `/import` volumes, SSRF protection, and automatic WAL-safe SQLite online backups before schema migrations and daily.

---

## Quick Start (Local Development)

```bash
# 1. Run all checks & unit/integration tests (Python 3.9+)
./scripts/dev check

# 2. Start local Web UI (uses .local/ for DB & secrets)
./start.sh
# or without auto-opening a browser:
./scripts/dev start

# 3. Run isolated Demo Mode (0 external API calls, no API keys needed)
./scripts/dev demo
```

---

## Unraid Deployment (Zero-Maintenance)

See the complete step-by-step guide in **[docs/unraid-setup.md](docs/unraid-setup.md)**:
- [deploy/Dockerfile](deploy/Dockerfile) – Non-root Unraid container (`UID 99:100`), `HEALTHCHECK`, `STOPSIGNAL SIGTERM`
- [deploy/unraid-template.xml](deploy/unraid-template.xml) – Unraid Docker template (`/data`, `/secrets`, `/import`)
- [deploy/unraid-ghcr-login.sh](deploy/unraid-ghcr-login.sh) – Unraid *User Scripts* helper to keep private GHCR login across reboots

---

## Project Structure

```text
app/                      Production application (backend + static Web UI in app/static/)
deploy/                   Dockerfile (UID 99:100), Unraid template & GHCR startup script
scripts/dev               Unified dev CLI (setup, start, demo, test, check, image-test)
tests/                    Unit & end-to-end integration tests
.github/workflows/        CI, smoke-test, GHCR publish & automated GitHub Release workflow
docs/                     Unraid setup guide, architecture decisions & historical validation logs
```

---

## Disclaimer
- **Not financial advice:** Stonkarr is a personal information and research tool only. It does not provide financial advice, investment services, or buy/sell recommendations. Use at your own risk.
- **Bring your own API keys:** Stonkarr ships with zero embedded keys. Operators supply their own accounts/keys (Google Gemini, Alpaca, EODHD, Pushover) and remain responsible for complying with each provider's terms of service.
- **Independent project:** Stonkarr is an independent hobby/open-source project and is not affiliated with *Servarr* (Sonarr/Radarr) or Trade Republic Bank GmbH.

## License
Original code: **MIT** ([LICENSE](LICENSE)). Runtime & base-image notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
