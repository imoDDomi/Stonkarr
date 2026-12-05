# AGENTS.md – Stonkarr

Quick reference for local development and coding agents working in this repository.

## Architecture Overview
- **Single container, pure Python Standard Library (Python 3.12 in container, compatible with Python 3.9+ locally):** 0 third-party Python packages, 0 external frontend CDNs.
- **Default language:** English (`en`) across repository documentation and UI, with live switchable German (`de`) persisted in SQLite (`ui_language`) and `localStorage`.
- **Code layout:** `app/` (backend + self-hosted static UI in `app/static/`), `deploy/` (`Dockerfile`, Unraid template, GHCR login script), `scripts/dev` (unified CLI), `tests/` (unit & integration tests).
- **Persistence:** Three separated volumes — `DATA_DIR` (`/data`, WAL-mode SQLite + online backups), `SECRETS_DIR` (`/secrets`, `secrets.json`, `auth.json`, hashed `sessions.json`, one-time `setup_key.txt`), and `IMPORT_DIR` (`/import`, Trade Republic CSV watch folder with immediate post-read deletion). Locally defaults to `.local/`.

## Standard Commands (Always Use `./scripts/dev`)
- `./scripts/dev setup` – Verifies Python 3.9+ and creates local `.local/` directories.
- `./scripts/dev check` – Full gate: bytecode compile, required files, stdlib-only AST audit, frontend DOM-ID verification, zero-CDN check, secret hygiene, and full test suite.
- `./scripts/dev test` – Runs all tests under `tests/`.
- `./scripts/dev demo` – Starts Stonkarr in isolated demo mode (`.local/demo`, 0 external API calls, no auth).
- `./scripts/dev start` – Starts Stonkarr locally with `.local/`.
- `./scripts/dev image-test` – Builds `deploy/Dockerfile`, verifies `/health/live`, `/health/ready`, demo run, online backup, clean `SIGTERM` shutdown, and restart persistence across container recreation.

## Non-Negotiable Rules
1. **Never commit secrets or private portfolio values:** `.local/`, `secrets.json`, `auth.json`, `sessions.json`, `setup_key.txt`, `*.pat`, `*.sqlite` remain strictly gitignored. Share counts, Euro amounts, buy-in prices, and IBANs must never enter external API calls, LLM prompts, Pushover alerts, or logs.
2. **Pure Python stdlib only:** Do not introduce external Python runtime dependencies or external frontend CDNs in `app/` (enforced by `./scripts/dev check`).
3. **Security & reliability:** Validate external URLs via `validate_public_url()` (SSRF guard); never weaken TLS verification; keep Gemini 3.8 Flash capped at 1 retry on HTTP 503 before falling back to `gemini-3.5-flash-lite`; always delete watched CSV files in `/import` immediately in a `finally:` block.
4. **Release path:** `./scripts/dev check` must pass before merging/pushing `main`. Tag pushes (`v*`) build, smoke-test, push `:vX.Y.Z`, `:sha-...`, and `:stable` to GHCR, and create the GitHub Release via `.github/workflows/ci-publish.yml`.
