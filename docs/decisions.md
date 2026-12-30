# Architecture Decisions (`docs/decisions.md`)

Key architectural decisions behind Stonkarr's self-hosted, zero-maintenance design.

## ADR-01: Pure Python Standard Library & Zero External CDNs
- **Decision:** The entire application (`app/`) uses only the Python Standard Library (Python 3.12 in Docker, compatible with Python 3.9+ locally) and self-hosted HTML/CSS/JS/SVG assets without third-party CDNs or remote fonts.
- **Rationale:** Zero dependency churn, fast CI runs, minimal attack surface, strict `Content-Security-Policy` (`script-src 'self'`), and a small container image (`python:3.12-slim` + `tzdata` + `ca-certificates`).

## ADR-02: Google News RSS Primary + Clickbait/SEO Filtering over GDELT
- **Decision:** Per-stock news discovery queries `news.google.com/rss/search` (`when:5d`) with automated Clickbait and low-quality SEO filtering. GDELT DOC 2.0 acts only as a globally throttled fallback (>= 5.4 s spacing) when fewer than two external stories are dated within 24 hours.
- **Rationale:** Live testing showed strict rate limits (`HTTP 429`), intermittent SSL handshake timeouts, and small-cap drowning in GDELT OR-batches, while Google News RSS reliably covers US and European equities with zero API keys.

## ADR-03: Flexible Multi-Provider AI (Google Gemini & NVIDIA NIM), Parallel Batching & Dynamic Model Discovery
- **Decision:** Users can freely combine **Google Gemini** and **NVIDIA NIM** (or a public HTTPS OpenAI-compatible inference URL) as primary and fallback providers. Model catalogs are fetched dynamically from the provider APIs (`GET /api/v1/llm/models`), with separate provider ping tests. On Gemini, transient `HTTP 503` retries at most once before falling back. On NVIDIA NIM, large portfolios (> 4 stocks) are automatically split into parallel batches of 3 stocks via `ThreadPoolExecutor` over SSE streaming, and manual live runs execute asynchronously (`202 Accepted` + `/api/v1/runs/status` polling) with a user-configurable timeout (default 20 min, 1–60 min).
- **Rationale:** Eliminates hardcoded model obsolescence, prevents single-stream browser/proxy timeouts on large reasoning models (e.g. 550B MoE models), and gives reload-persistent progress visibility across all tabs.

## ADR-04: Frankfurter FX Primary + ECB XML Fallback
- **Decision:** Daily EUR/USD reference rates come from `api.frankfurter.dev` first, with `ecb.europa.eu` XML as fallback.
- **Rationale:** Saves 2 EODHD units/day and avoids intermittent TLS chain issues observed on `ecb.europa.eu`.

## ADR-05: 2-Field Stock Entry + Trade Republic CSV Watch Folder (`/import`)
- **Decision:** Manual entry requires only **Symbol + Name**; built-in mappings + SEC EDGAR + EODHD search auto-resolve exchange tickers (including mapping European secondary tickers like `SON1 -> SONY`, `MIGA -> MSTR` to Alpaca US/ADRs to consume 0 EODHD units). For portfolio syncing, Stonkarr imports Trade Republic's official CSV transaction export dropped into `/import`, discards all monetary/share/IBAN data immediately, auto-enriches all stocks, and deletes the CSV immediately in a `finally:` block.

## ADR-06: Balanced Evidence Quotas (PR Never Crowds Out Risk)
- **Decision:** Company IR/PR feeds (`company_ir`) are capped at max 2 evidence slots per stock; at least 2 slots remain reserved for independent external reporting. Macro feeds are round-robin balanced (max 2 per source) with consumer-fluff filtering.

## ADR-07: Mandatory Authentication, Security Hardening & Single-Container Deployment
- **Decision:** Admin authentication (PBKDF2-HMAC-SHA256, 310,000 iterations) is strictly mandatory in all non-demo runs (the `REQUIRE_AUTH` opt-out variable was removed in `v2.0.0`). First-run setup is unlocked via a user-configured `SETUP_SECRET` container environment variable (min. 16 random chars, e.g. generated locally — with automatic fallback to a one-time `0600` `/secrets/setup_key.txt` file if omitted); *"Stay signed in"* persists SHA-256-hashed 90-day sessions in `/secrets/sessions.json`. Auth endpoints enforce per-IP sliding-window brute-force rate limiting (`HTTP 429`), all write routes enforce per-session CSRF tokens, and every response carries strict security headers (`CSP`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `HSTS` over HTTPS). Only strictly necessary auth cookies and local UI preferences are used (zero tracking, no cookie consent banner required).
