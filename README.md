<p align="center">
  <img src="app/static/icon.svg" alt="Stonkarr" width="96" height="96" />
</p>

<h1 align="center">Stonkarr</h1>

<p align="center">
  <strong>Self-hosted daily equity intelligence &amp; briefing assistant for Docker &amp; Unraid</strong><br/>
  Pure Python Standard Library · Zero external CDNs · Google Gemini &amp; NVIDIA NIM · Dark/Light UI · English &amp; German
</p>

---

## Overview

**Stonkarr** runs as a single lightweight, non-root Docker container on any Linux server, NAS, or Unraid box (or locally with Python 3.9+). Once per trading day, it collects real market closing prices, FX rates, SEC filings, and filtered news across your stocks, evaluates **5-trading-day** and **20-trading-day** horizons using your own **Google Gemini** or **NVIDIA NIM** API key, archives immutable calls in a **Forecast Journal**, and sends concise **Pushover** alerts with a clickable deep link straight to each briefing.

> **Not financial advice:** Stonkarr is an independent personal research and information tool only. See [Disclaimer](#disclaimer) and [PRIVACY.md](PRIVACY.md).

---

## Key Features

- **Flexible Multi-Provider AI (Google Gemini & NVIDIA NIM):**
  - Choose **Google Gemini** or **NVIDIA NIM** (or any OpenAI-compatible inference URL) independently as primary and fallback providers.
  - **Dynamic model discovery** lists compatible candidates from the provider's catalog. Check availability with **Test Gemini**, **Test NVIDIA** and **Test Fallback**.
  - **Parallel batching & reload-persistent live status:** Large portfolios are automatically split into parallel batches on NVIDIA NIM, runs execute asynchronously with a configurable timeout (default 20 min, 1–60 min), and a global live-run status banner survives page reloads across all tabs.
- **2-Field Stock Management & Trade Republic CSV Watch Folder (`/import`):**
  - Add stocks manually with just **Symbol + Name** — exchange tickers, US-ADR mappings (saving EODHD quota), SEC CIK, and news queries resolve automatically.
  - Or drop your official Trade Republic transaction CSV into `/import` (or upload in the UI): Stonkarr imports held positions, disables sold positions, auto-enriches metadata, **discards all Euro amounts, share counts, buy-in prices, and IBANs**, and **deletes the CSV file immediately**.
- **Forecast Journal** stores a quote, action and two forecasts for each stock in each briefing. Filter by stock or model and open any briefing to compare the original call, actual move and simulated return.
- **Action-First Pushover Alerts:** Buy/Sell signals appear right in the lock-screen headline with high priority and a clickable link (`/?run=<id>`) straight to the report. Pure *Hold* positions never create noisy headlines.
- **Modern Dark/Light UI & Bilingual (EN / DE):** Obsidian glassmorphism design, responsive smartphone layout, live English/German switch, and consistent 24h `HH:MM DD-MM-YYYY` timestamps.
- **Hardened & Privacy-First by Default:**
  - **Mandatory admin login** (PBKDF2-HMAC-SHA256, 310,000 iterations) unlocked via your own **`SETUP_SECRET`** environment variable (e.g. from any secret/password generator — or automatic `/secrets/setup_key.txt` fallback), with **90-day persistent *"Stay signed in"*** sessions stored as SHA-256 hashes on disk.
  - Per-IP brute-force rate limiting (`HTTP 429`), CSRF protection on all writes, strict `Content-Security-Policy` (`script-src 'self'`), SSRF protection, isolated `/data` + `/secrets` (`0600`) + `/import` volumes, automatic WAL-safe SQLite backups, zero analytics, and zero external CDNs.

---

## Quick Start

### Option 1: Docker Compose (Recommended for Linux / NAS / Home Server)

No repository clone or local build required — pull the prebuilt image directly from GHCR:

```bash
# 1. Create a folder and download docker-compose.yml
mkdir stonkarr && cd stonkarr
curl -fsSLO https://raw.githubusercontent.com/imoDDomi/stonkarr/main/docker-compose.yml

# 2. Create persistent folders owned by the container's non-root UID:GID (99:100)
mkdir -p data secrets import
sudo chown -R 99:100 data secrets import

# 3. Generate a first-run secret locally in this new directory
(umask 077 && echo "SETUP_SECRET=$(openssl rand -hex 24)" > .env)

# 4. Start Stonkarr
docker compose up -d
```

Compose publishes **`http://127.0.0.1:8088`** on the host by default. For LAN and VPN access, add `STONKARR_BIND_IP=192.168.1.50` to your local `.env` using the Docker host's actual private IPv4 address, then run `docker compose up -d`. Route VPN clients to that address. Use the same private URL on all devices and in **Settings & Push** for scheduled links.

Restrict TCP 8088 to trusted LAN and VPN clients at the firewall. Keep the port closed to the internet over IPv4 and IPv6. The [server also checks the connecting address](SECURITY.md#private-network-access). A proxy or network address translation can hide the original address.

On the first visit, complete these steps.
1. Enter your **`SETUP_SECRET`** (if you left `SETUP_SECRET` blank, Stonkarr automatically generates a one-time fallback key in `secrets/setup_key.txt`) and create your admin username & password.
2. Keep **Stay signed in (90 days)** checked — your session survives container restarts and updates.
3. Open **Settings & Push** and add your free API keys (see [API Keys](#api-keys-bring-your-own-keys)).
   *(Once your admin account is created, `SETUP_SECRET` is no longer needed and may optionally be removed from your environment.)*

To update later:
```bash
docker compose pull && docker compose up -d
```

---

### Option 2: Unraid

Use the [Unraid template](deploy/unraid-template.xml) with bridge networking and port 8088. It needs no Compose variables. See the [LAN and VPN setup](docs/unraid-setup.md#access-from-your-lan-and-vpn) and [image update instructions](docs/unraid-setup.md#step-4-updating-an-existing-installation). Unraid keeps your local container configuration when updating the image.

---

### Option 3: Local Python (Development & Isolated Demo Mode)

Requires **Python 3.9+** and zero `pip` installs:

```bash
git clone https://github.com/imoDDomi/stonkarr.git
cd stonkarr

# Run isolated Demo Mode (0 external API calls, no login, no API keys needed)
./scripts/dev demo

# Run full check suite (compile, stdlib-only AST check, DOM/CSP check, secret scan, tests)
./scripts/dev check

# Run locally with persistent .local/ folder (mandatory admin login via .local/setup_key.txt)
./scripts/dev start
```

---

## API Keys (Bring Your Own Keys)

Stonkarr ships with **zero embedded keys**. Configure your own free-tier keys inside the Web UI under **Settings & Push** (stored strictly in `/secrets/secrets.json` with `0600` permissions):

| Provider | Required? | Purpose | Where to get a free key |
| -------- | --------- | ------- | ----------------------- |
| **Google Gemini** *or* **NVIDIA NIM** | **At least one required** for live runs | Daily 5D/20D AI analysis & fallback | [Google AI Studio](https://aistudio.google.com/) / [NVIDIA Build](https://build.nvidia.com/) |
| **Alpaca Market Data** | Recommended (US / US-ADRs) | Free daily closing prices for US stocks & ADRs | [alpaca.markets](https://alpaca.markets/) |
| **EODHD** | Recommended (EU / DE / global) | Daily closing prices for Xetra/EU/global stocks (20 free calls/day) | [eodhd.com](https://eodhd.com/) |
| **Pushover** | Optional | Instant lock-screen Buy/Sell alerts with deep links | [pushover.net](https://pushover.net/) |

Free sources include Frankfurter FX / ECB, SEC EDGAR, Google News RSS, GDELT and public RSS/IR feeds. BBC Business, CNBC Business, SEC press releases and PR Newswire are added once on upgrade. Disable unwanted feeds in Settings. With Alpaca keys the app also requests ticker-specific news summaries. It prioritizes the last 24 hours, groups duplicates, caps corporate releases and distinguishes publication dates from discovery dates. Configure 3–12 items per stock. Existing limits are preserved.

## Choosing an analysis model

New installations start with [Gemini Helium](https://aistudio.google.com/docs/whats-new-gemini-helium) and Gemini Hydrogen as fallback. Both support structured responses. Existing model choices are preserved. In **Settings & Push**, save a Gemini API key, refresh the model list and test both selections. A catalog entry alone does not establish quota. Live tests use the API and can incur charges.

An eligible Google AI Pro subscriber can [claim monthly Google Cloud credits in AI Studio](https://aistudio.google.com/docs/google-ai-plans) for a paid Gemini API key. Billing and prepaid balance requirements apply. [OpenAI API billing](https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform) is separate from ChatGPT Plus. Never enter consumer account passwords or session cookies as API keys.

## Reading the journal

Each successful live briefing is one independent observation. The stored report contains the model's original market data. After inference, Stonkarr also requests the latest [Alpaca IEX trade](https://docs.alpaca.markets/us/reference/stocklatesttrades-1) or [delayed EODHD quote](https://eodhd.com/financial-apis/live-ohlcv-stocks-api) within the configured budget. A newer session's quote under 24 hours old is recorded with its provider timestamp. Otherwise the latest available daily close and date are shown. EODHD snapshots use up to one more unit per instrument per run. A missing reference stays unscored.

* **Target date.** Stonkarr counts distinct daily bars after the briefing date (UTC) and uses the fifth and twentieth closes, even when catching up later. It keeps the original ticker and provider if you edit or remove a stock. Missing history leaves a forecast pending. If the provider adjusts historical bars, the journal retains the original quote and shows the adjusted basis used for the return. Alpaca uses split adjustment and EODHD uses its adjusted close.
* **Accuracy.** Positive calls require a gain and negative calls require a loss. A flat return misses both. Neutral and unclear calls have no directional score. Demo runs and previously evaluated legacy rows are excluded from live statistics.
* **100% simulation.** Buy, add and hold an existing position receive the full percentage move. Sell moves that share to cash earning 0%. Watching, waiting and unratable stocks have no allocation. For a briefing, the simulation divides a hypothetical budget equally among eligible signals and compares it with holding the same basket. Each horizon waits for all its eligible results. The journal averages complete briefings, including repeat calls. This is a gross, local-currency comparison without fees, spreads, taxes or FX conversion. Overlapping observations cannot be compounded into a portfolio return. Quotes may differ from actual fills.
* **Review.** Open a briefing from its alert or the journal to inspect prices, sources and outcomes. An article is evidence for a stock's call. A briefing with several articles about that stock still counts as a single call per horizon. Unpriced research ideas are excluded. Compare models on similar stocks and dates, paying attention to sample size. Automatic checks run during live analyses and in the enabled schedule window. Use **Evaluate due forecasts now** for a manual refresh.

---

## Security & Privacy

- **Mandatory Authentication:** Login is always active in production and local runs (there is no `REQUIRE_AUTH=0` bypass). Sessions persist safely across restarts when *"Stay signed in (90 days)"* is selected.
- **No Cookie Banner Needed:** Stonkarr uses only one strictly necessary `HttpOnly` session cookie (`stonkarr_session`) and local `localStorage` theme/language preferences — zero tracking, zero analytics, zero third-party CDNs.
- **Network Exposure:** Run Stonkarr on your trusted LAN or VPN (Tailscale/WireGuard). If you expose it over the internet, always place an HTTPS reverse proxy (Caddy, Traefik, Nginx Proxy Manager) forwarding `X-Forwarded-Proto: https` in front of it so `Secure` cookies and `HSTS` activate automatically.
- Full details: **[SECURITY.md](SECURITY.md)** and **[PRIVACY.md](PRIVACY.md)**.

---

## Project Structure

```text
app/                      Pure Python stdlib backend + self-hosted static UI (app/static/)
deploy/                   Non-root Dockerfile (UID 99:100), Unraid template & optional private-GHCR helper
docker-compose.yml        Ready-to-run Docker Compose setup pulling ghcr.io/imoddomi/stonkarr:stable
scripts/dev               Unified dev CLI (setup, start, demo, test, check, image-test)
tests/                    Unit & end-to-end integration tests
.github/workflows/        CI, mandatory-auth container smoke test, GHCR publish & GitHub Releases
docs/                     Unraid setup guide & architecture decisions
```

---

## Disclaimer

- **Not financial advice:** Stonkarr is a personal information and research tool only. It does not provide financial advice, investment services, or recommendations to buy or sell any security. Use at your own risk.
- **Third-party API terms:** Operators supply their own API keys and remain solely responsible for complying with each provider's terms of service and applicable local laws.
- **Independent project:** Stonkarr is an independent open-source project and is not affiliated with *Servarr* (Sonarr/Radarr), Trade Republic Bank GmbH, Google, or NVIDIA.

## License

Original code: **MIT License** ([LICENSE](LICENSE)). Runtime, base-image, and external-provider notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
