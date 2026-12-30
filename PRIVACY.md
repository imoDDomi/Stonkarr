# Privacy & Data Handling Notice

Stonkarr is a **self-hosted, local-first** application. Neither the repository authors nor any central server operate Stonkarr for you, collect telemetry, or receive any of your data.

---

## 1. Cookies & Browser Storage (Why No Cookie Consent Banner Is Required)

Stonkarr uses **only strictly necessary technical storage** and zero tracking:

| Mechanism | Name | Purpose | Retention | Third-Party Access |
| --------- | ---- | ------- | --------- | ------------------ |
| HTTP Cookie (`HttpOnly`, `SameSite=Lax`, `Secure` on HTTPS) | `stonkarr_session` | Keeps your admin session authenticated and protects write endpoints against CSRF | Browser session (24 h) or 90 days if *"Stay signed in"* is checked | None |
| Browser `localStorage` | `stonkarr_theme` | Remembers Dark / Light UI mode locally | Until cleared by user | None |
| Browser `localStorage` | `stonkarr_lang` | Remembers EN / DE UI language locally | Until cleared by user | None |

- **Zero analytics, zero telemetry, zero advertising, zero third-party cookies.**
- **Zero external CDNs or remote web fonts:** All HTML, CSS, JavaScript, and icons are served directly from your own container.
- Because only strictly necessary storage for an explicitly requested authenticated service is used (e.g. **EU ePrivacy Directive Art. 5(3) / German TDDDG § 25 Abs. 2 Nr. 2 / GDPR Art. 6(1)(b)/(f)**), **no cookie consent banner is required**.

---

## 2. Data That Stays Strictly on Your Server

The following data **never leaves your self-hosted container**:
- Your admin username and PBKDF2-HMAC-SHA256 password hash (`/secrets/auth.json`, `0600`)
- Your SHA-256-hashed active sessions (`/secrets/sessions.json`, `0600`)
- The stored copy of your API keys and Pushover tokens (`/secrets/secrets.json`, `0600` on Unix). Requests authenticate directly to the configured provider using the relevant credential. The browser only receives masked status.
- Your local SQLite database (`/data/app.sqlite`) and automatic online backups (`/data/backups/`)
- Journal reference quotes, publication times, model names, outcomes and hypothetical percentage returns. These use public market prices and equal weighting. They contain no personal transaction prices or position sizes.
- **Private portfolio amounts:** Share counts, monetary values, buy-in prices, account numbers, and IBANs are **never stored** and **never transmitted** to any external API, AI model, or push notification.
- **Trade Republic CSV imports (`/import` or Web upload):** Parsed solely in memory to extract held/sold stock symbols and ISINs. All Euro amounts, share counts, prices, and account details are discarded immediately, and any CSV file placed in `/import` is **deleted immediately** after processing (even if parsing fails).

---

## 3. External APIs Configured by the Self-Hoster

Stonkarr includes **no built-in keys** and makes **zero external requests** in `DEMO_MODE=1`. When you configure your own API keys and run live briefings, your server directly contacts the third-party providers you enable:

| Provider | Configured By | Data Sent | Purpose |
| -------- | ------------- | --------- | ------- |
| **Google Gemini API** (`generativelanguage.googleapis.com`) | Optional API key | Public stock tickers, company names, public price metrics, public news snippets, structured prompt | Generate daily 5D/20D equity analysis |
| **NVIDIA NIM / OpenAI-compatible API** (`integrate.api.nvidia.com` or custom URL) | Optional API key | Same public stock/news evidence packet as above | Generate daily 5D/20D equity analysis |
| **Alpaca Market Data** (`data.alpaca.markets`) | Optional API key | Public US / US-ADR ticker symbols | Daily closing prices, latest eligible IEX trades and company news summaries |
| **EODHD** (`eodhd.com`) | Optional API key | Public ticker symbols (e.g. `.XETRA`) / ticker search | Daily closing prices, delayed quotes and ticker resolution |
| **Pushover** (`api.pushover.net`) | Optional App Token + User Key | Short action headline (e.g. Buy/Sell ticker symbols) & clickable link to your Web UI — **zero monetary amounts or share counts** | Deliver push notifications to your device |
| **Public Free Sources** (Frankfurter FX, ECB, SEC EDGAR, Google News RSS, GDELT, EU TED, BBC, CNBC, SEC press releases, PR Newswire and RSS/IR feeds) | Built-in / User RSS URLs | Public ticker symbols or company queries where needed, configured user agent | Fetch FX rates, filings, notices and public news |

The model receives the public instruments selected for analysis and a holding/watchlist flag. Providers can infer interests from these requests. To evaluate outstanding calls, the original public ticker may still be requested after removal from the stock list. Daily price series used for evaluation and simulated returns stay out of the model prompt.

### Operator Responsibility (Self-Hosting & Multi-User / Friends)
- Whoever runs the Stonkarr container is the **data controller** for their own instance.
- Free-tier AI APIs (such as Google Gemini Free Tier or NVIDIA NIM preview endpoints) may log or process prompts according to each provider's own Terms of Service and Privacy Policy. Stonkarr's built-in leak guard ensures private portfolio balances and secrets are never included in prompts, but you remain responsible for reviewing and complying with the terms of every external API you choose to enable.
- If you host a publicly accessible instance on the internet for others in the EU/Germany, ensure you fulfill any applicable local operator obligations (e.g. HTTPS transport encryption and, if offering a public telemedia service, any required operator contact notice / *Impressum* under your jurisdiction).

---

## 4. Financial Disclaimer

Stonkarr is an independent open-source software project for **personal information and research purposes only**. It does **not** constitute financial, investment, legal, or tax advice, nor a recommendation to buy or sell any security. All AI-generated assessments and forecasts may be incomplete or incorrect. You are solely responsible for your own investment decisions.
