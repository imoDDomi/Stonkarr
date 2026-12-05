# Architecture Decisions (`docs/decisions.md`)

These architectural decisions are grounded in live provider testing (Runs #1–#6, Nov 30 – Dec 3, 2026) and the goal of zero-maintenance self-hosting on Unraid.

## ADR-01: Pure Python Standard Library & Zero External CDNs
- **Decision:** The entire application (`app/`) uses only the Python Standard Library (Python 3.12 in Docker, compatible with Python 3.9+ locally) and self-hosted HTML/CSS/JS/SVG assets without third-party CDNs.
- **Rationale:** Zero dependency churn, fast CI runs, minimal attack surface, and a tiny container image (`python:3.12-slim` + `tzdata` + `ca-certificates`).

## ADR-02: Google News RSS Primary + Clickbait/SEO Filtering over GDELT
- **Decision:** Per-stock news discovery queries `news.google.com/rss/search` (`when:5d`) with automated Clickbait and low-quality SEO filtering. GDELT DOC 2.0 acts only as a globally throttled fallback (>= 5.4 s spacing) when Google News yields fewer than 2 items.
- **Rationale:** Live testing showed strict 1-req/5s rate limits (`HTTP 429`), intermittent SSL handshake timeouts, and small-cap drowning in GDELT OR-batches, while Google News RSS reliably covered US and European equities with zero API keys.

## ADR-03: Gemini 3.8 Flash with Max 1 Retry on HTTP 503 + Automatic Fallback
- **Decision:** Primary model is `gemini-3.8-flash` (`thinkingLevel=HIGH`, `responseSchema` with OpenAPI uppercase types). On `HTTP 503 UNAVAILABLE`, Stonkarr retries at most **once** before transparently falling back to `gemini-3.5-flash-lite`.
- **Rationale:** Reduced worst-case latency from ~90 s to ~37 s during upstream 503 load waves while maintaining 100% run completion and zero schema validation errors.

## ADR-04: Frankfurter FX Primary + ECB XML Fallback
- **Decision:** Daily EUR/USD reference rates come from `api.frankfurter.dev` first, with `ecb.europa.eu` XML as fallback.
- **Rationale:** Saves 2 EODHD units/day and avoids intermittent TLS chain issues observed on `ecb.europa.eu`.

## ADR-05: 2-Field Stock Entry + Trade Republic CSV Watch Folder (`/import`)
- **Decision:** Manual entry requires only **Symbol + Name**; built-in mappings + SEC EDGAR + EODHD search auto-resolve exchange tickers (including mapping Trade Republic German secondary tickers like `SON1 -> SONY`, `MIGA -> MSTR` to Alpaca US/ADRs to consume 0 EODHD units). For portfolio syncing, Stonkarr uses Trade Republic's official CSV transaction export dropped into `/import` (instead of fragile unofficial scrapers like `pytr` that require PIN/2FA/AWS-WAF), discards all monetary/share/IBAN data immediately, auto-enriches all stocks, and deletes the CSV immediately in a `finally:` block.

## ADR-06: Balanced Evidence Quotas (PR Never Crowds Out Risk)
- **Decision:** Company IR/PR feeds (`company_ir`) are capped at max 2 evidence slots per stock; at least 2 slots remain reserved for independent external reporting. Macro feeds are round-robin balanced (max 2 per source) with consumer-fluff filtering.

## ADR-07: Single-Container Unraid Deployment & Pushover Action-First Alerts
- **Decision:** Single non-root container (`USER 99:100`, `HEALTHCHECK`, `STOPSIGNAL SIGTERM`, `/data` + `/secrets` + `/import`), persistent SHA-256-hashed 90-day sessions (`sessions.json`), Pushover-only notifications with Buy/Sell headlines (no Hold headlines) and clickable deep links (`/?run=<id>`), and English-default / German-switchable localization.
