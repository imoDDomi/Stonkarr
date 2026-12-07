# AGENTS.md – Stonkarr

Quick reference for local development and coding agents working in this repository.

## Architecture Overview
- **Single container, pure Python Standard Library (Python 3.12 in container, compatible with Python 3.9+ locally):** 0 third-party Python packages, 0 external frontend CDNs, 0 inline `<script>` tags (strict CSP `script-src 'self'`).
- **Default language:** English (`en`) across repository documentation and UI, with live switchable German (`de`) persisted in SQLite (`ui_language`) and `localStorage`.
- **Mandatory authentication:** Admin login (`PBKDF2-HMAC-SHA256`, 310,000 iterations, per-IP brute-force rate limiting, CSRF protection, persistent SHA-256-hashed 90-day sessions) is always active outside isolated `DEMO_MODE=1`. There is no `REQUIRE_AUTH=0` bypass.
- **Code layout:** `app/` (backend + self-hosted static UI in `app/static/`), `deploy/` (`Dockerfile`, Unraid template, optional private-GHCR login script), `docker-compose.yml`, `scripts/dev` (unified CLI), `tests/` (unit & integration tests), `SECURITY.md`, `PRIVACY.md`.
- **Persistence:** Three separated volumes — `DATA_DIR` (`/data`, WAL-mode SQLite + online backups), `SECRETS_DIR` (`/secrets`, `secrets.json`, `auth.json`, hashed `sessions.json`, one-time `setup_key.txt`), and `IMPORT_DIR` (`/import`, Trade Republic CSV watch folder with immediate post-read deletion). Locally defaults to `.local/`.

## Standard Commands (Always Use `./scripts/dev`)
- `./scripts/dev setup` – Verifies Python 3.9+ and creates local `.local/` directories.
- `./scripts/dev check` – Full gate: bytecode compile, required files (`LICENSE`, `THIRD_PARTY_NOTICES.md`, `SECURITY.md`, `PRIVACY.md`, `docker-compose.yml`, `deploy/Dockerfile`, `deploy/unraid-template.xml`), stdlib-only AST audit, frontend DOM-ID & zero-inline-script verification, zero-CDN check, secret hygiene, and full test suite.
- `./scripts/dev test` – Runs all tests under `tests/`.
- `./scripts/dev demo` – Starts Stonkarr in isolated demo mode (`.local/demo`, 0 external API calls, no auth).
- `./scripts/dev start` – Starts Stonkarr locally with `.local/` and mandatory admin auth (`SETUP_SECRET` env var or `.local/setup_key.txt` fallback).
- `./scripts/dev image-test` – Builds `deploy/Dockerfile`, verifies mandatory auth (`401` before setup, setup via `SETUP_SECRET` env var with 90-day remember-me, security headers), demo run, online backup, clean `SIGTERM` shutdown, and restart persistence of BOTH database AND persisted 90-day session cookie across container recreation (without `SETUP_SECRET`).

## Non-Negotiable Rules
1. **Never commit secrets or private portfolio values:** `.local/`, `secrets.json`, `auth.json`, `sessions.json`, `setup_key.txt`, `*.pat`, `*.sqlite` remain strictly gitignored. Share counts, Euro amounts, buy-in prices, and IBANs must never enter external API calls, LLM prompts, Pushover alerts, or logs.
2. **Pure Python stdlib & strict CSP only:** Do not introduce external Python runtime dependencies, external frontend CDNs, or inline `<script>` tags in `app/` (enforced by `./scripts/dev check`).
3. **Security & reliability:** Keep admin auth mandatory outside `DEMO_MODE=1`; validate external URLs via `validate_public_url()` (SSRF guard); never weaken TLS verification; always delete watched CSV files in `/import` immediately in a `finally:` block.
4. **Release path:** `./scripts/dev check` must pass before merging/pushing `main`. Tag pushes (`v*`) build, smoke-test, push `:vX.Y.Z`, `:sha-...`, and `:stable` to GHCR, and create the GitHub Release via `.github/workflows/ci-publish.yml`.
