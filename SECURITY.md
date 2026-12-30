# Security Policy

## Supported Versions

Security fixes are released on the current major version line (`v2.x`) and published automatically as `ghcr.io/imoddomi/stonkarr:stable`.

| Version | Supported |
| ------- | --------- |
| `2.x`   | Yes       |
| `< 2.0` | No (upgrade to `2.x` for mandatory authentication and security hardening) |

---

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately via GitHub **Security Advisories**:
1. Open the repository on GitHub → **Security** tab → **Advisories** → **Report a vulnerability**.
2. Provide a clear description, affected version, reproduction steps, and potential impact.

We aim to acknowledge reports promptly and release fixes without disclosing details before a patch is available.

---

## Built-In Security Architecture

Stonkarr is designed as a single-container, zero-dependency (Python Standard Library only) self-hosted application with defense-in-depth defaults:

- **Mandatory Admin Authentication:** Login is always enforced outside isolated `DEMO_MODE=1`. There is no environment variable to disable authentication.
- **First-Run Setup Secret (`SETUP_SECRET` or one-time `setup_key.txt`):** Initial admin creation requires either a user-supplied high-entropy `SETUP_SECRET` environment variable (min. 16 characters, checked against placeholders and low entropy, redacted from logs) or — if `SETUP_SECRET` is omitted — an automatically generated 144-bit one-time token written with `0600` permissions to `/secrets/setup_key.txt` and deleted immediately after setup. Once `/secrets/auth.json` exists, `/api/v1/auth/setup` is permanently closed.
- **Password & Session Security:**
  - Passwords are hashed with **PBKDF2-HMAC-SHA256** (310,000 iterations, random 16-byte salt) and compared in constant time (`hmac.compare_digest`).
  - Input length limits prevent password-hashing DoS attacks.
  - Session tokens are 256-bit random values stored strictly as **SHA-256 hashes** on disk (`/secrets/sessions.json`, `0600`) for 90-day *"Stay signed in"* persistence across restarts.
  - Session cookies are `HttpOnly`, `SameSite=Lax`, and automatically set `Secure` when served behind an HTTPS reverse proxy (`X-Forwarded-Proto: https`).
- **Brute-Force Rate Limiting:** Failed login and setup attempts are rate-limited per client IP (5 failed attempts per 5-minute window → `HTTP 429 Too Many Requests` with `Retry-After`).
- **CSRF Protection:** All state-changing API endpoints (`POST`, `PUT`, `DELETE`, including authenticated logout) require a per-session `X-CSRF-Token` header verified in constant time.
- **Strict HTTP Security Headers:** Every response sets `Content-Security-Policy` (`script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, and `Strict-Transport-Security` (HSTS) on HTTPS requests.
- **SSRF & TLS Protection:** User-supplied URLs (custom RSS feeds, IR feeds, OpenAI-compatible API base URLs) are validated against private, loopback, link-local, multicast, and reserved IP ranges (including DNS resolution and HTTP redirects). TLS certificate verification is never weakened.
- **Secret Isolation & Redaction:** API keys live exclusively in `/secrets/secrets.json` (`0600`), never in SQLite, never returned in plaintext to the browser, and are automatically scrubbed from error logs.
- **Non-Root Container:** The Docker image runs as unprivileged `UID 99:100` (`nobody:users`), compatible with `cap_drop: [ALL]` and `no-new-privileges:true`.
- **Zero External Frontend Assets:** All HTML, CSS, JavaScript, and icons are self-hosted (zero external CDNs or remote fonts).

---

## Private network access

The HTTP server checks the TCP peer before serving the login page, assets, health checks or API. It accepts loopback, private IPv4 ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), IPv6 unique local addresses (`fc00::/7`) and shared addresses (`100.64.0.0/10`, used by Tailscale and some carriers). Forwarded headers cannot grant access. Admin login remains mandatory outside the isolated demo.

An address alone cannot prove VPN membership. Proxies and address translation can make public clients appear local. Limit the published port to the actual LAN and VPN subnets at the network boundary, including IPv6. Keep WAN port forwarding, public tunnels and public proxy routes to Stonkarr disabled. See [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) and [Docker firewall behavior](https://docs.docker.com/engine/network/packet-filtering-firewalls/).

## Self-Hosting Hardening Checklist

1. **Keep Stonkarr on your private LAN or VPN (recommended):** Access via local network, Tailscale, or WireGuard whenever possible.
2. **Prefer internal HTTPS.** A private HTTPS reverse proxy can encrypt the LAN connection. Have it overwrite `X-Forwarded-Proto` with `https` so Stonkarr enables `Secure` cookies and HSTS.
3. **Choose a strong, unique admin password:** At least 12–16 random characters (stored in your password manager).
4. **Restrict `/secrets` host permissions:** Keep `/secrets` on local disk owned by `99:100` and never expose `/data` or `/secrets` via public file shares.
5. **Keep backups safe:** Automatic SQLite backups in `/data/backups/` contain your stock lists and analysis reports (no API keys or passwords).
6. **Limit exposure.** Compose binds to loopback unless `STONKARR_BIND_IP` is set. Use a private interface for LAN access. Configure a trusted proxy to replace forwarded headers and block direct public traffic to the backend. Set the canonical Web UI URL for scheduled alerts.
7. **Protect keys.** Generate setup secrets locally. Keep credentials out of feed URLs and model IDs. Use only a trusted HTTPS inference endpoint and the key issued for that endpoint. Changing this setting changes the destination of your key and analysis data. On Windows, restrict the parent directory ACL to your user. Unix file modes apply on Linux.

## Repository maintenance

Protect `main` against force pushes and deletion while allowing regular maintainer pushes. Protect version tags against updates and deletion. Keep secret scanning, push protection and private reporting enabled. Review changes in external pull requests before approving workflow runs. The CI jobs that test pull requests have read access. Only the push job publishes packages and only the tag release job requests repository write access. Update pinned action revisions from the upstream repositories and review the allowed actions before adding a new one.
