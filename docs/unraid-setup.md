# Unraid Setup & Zero-Maintenance Operations

This guide sets up **Stonkarr** on Unraid so day-to-day maintenance is close to zero:
- **Updates:** Every push to `main` (or `v*` release tag) runs tests + container smoke tests in GitHub Actions and publishes `ghcr.io/<your-name>/stonkarr:stable`. Unraid *CA Auto Update Applications* pulls verified updates overnight.
- **Data & Backups:** All state lives on your Unraid cache under `/mnt/cache/appdata/stonkarr/` (or `/mnt/user/appdata/stonkarr/`), with automatic WAL-safe SQLite backups before every schema migration and once daily.
- **Trade Republic CSV Auto-Import:** Drop an official Trade Republic transaction CSV into `/import` — Stonkarr updates held/sold stocks, auto-enriches metadata, discards all Euro/share amounts and IBANs, and deletes the CSV immediately.
- **Phone Alerts:** Concise **Pushover** notifications highlight immediate Buy/Sell actions with a clickable deep link (`/?run=<id>`) straight to the report.

---

## Step 1: Push Repository to GitHub

1. Create a GitHub repository named `stonkarr` (**private** or **public**, without initializing README/License).
2. Push from your workstation (replace `YOUR-GITHUB-USER`):

```bash
git init -b main
git add .
git status   # Verify .local/ is NOT listed!
git commit -m "Release v1.2.0: Stonkarr"
git tag -a v1.2.0 -m "Stonkarr v1.2.0"
git remote add origin https://github.com/YOUR-GITHUB-USER/stonkarr.git
git push --follow-tags
```

3. Check the GitHub **Actions** tab: **CI & Publish to GHCR** runs all tests + the container smoke test and publishes:
   - `ghcr.io/<your-github-user>/stonkarr:stable`
   - `ghcr.io/<your-github-user>/stonkarr:v1.2.0`
   - `ghcr.io/<your-github-user>/stonkarr:sha-<commit>`

> **Note:** GitHub usernames in GHCR image paths must be **lowercase**. If your repo is public and you also set the GHCR package visibility to *Public*, you can skip Step 2.

---

## Step 2: Private GHCR Authentication on Unraid (Survives Reboots)

*Skip this step if your GHCR package is public.*

1. On GitHub: **Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token (classic)**.
2. Select **only** the **`read:packages`** scope (listed underneath `write:packages`) → copy the token.
3. In the **Unraid Terminal**, create the host directories with Unraid UID `99:100` (`nobody:users`) and store the read-only PAT as `root:root` (`0600`):

```bash
mkdir -p /mnt/cache/appdata/stonkarr/data /mnt/cache/appdata/stonkarr/secrets /mnt/cache/appdata/stonkarr/import
chown -R 99:100 /mnt/cache/appdata/stonkarr
printf '%s' 'YOUR_READ_PACKAGES_PAT' > /mnt/cache/appdata/stonkarr/secrets/ghcr.pat
chmod 600 /mnt/cache/appdata/stonkarr/secrets/ghcr.pat
tr -d '\r\n' < /mnt/cache/appdata/stonkarr/secrets/ghcr.pat | docker login ghcr.io --username YOUR-GITHUB-USER --password-stdin
```

4. **Persist across Unraid reboots:** Unraid stores `/root/.docker/config.json` in RAM.
   - Install the **User Scripts** plugin.
   - Create a script `stonkarr-ghcr-login` using [deploy/unraid-ghcr-login.sh](../deploy/unraid-ghcr-login.sh), set your GitHub username and `PAT_FILE`, and schedule it **At Startup of Array**.

---

## Step 3: Create the Unraid Container

If you skipped Step 2, first create the directories in the Unraid Terminal:
```bash
mkdir -p /mnt/cache/appdata/stonkarr/data /mnt/cache/appdata/stonkarr/secrets /mnt/cache/appdata/stonkarr/import
chown -R 99:100 /mnt/cache/appdata/stonkarr
```

### Option A: Unraid Template
1. Copy [deploy/unraid-template.xml](../deploy/unraid-template.xml) to `/boot/config/plugins/dockerMan/templates-user/my-stonkarr.xml`.
2. Open **Docker → Add Container**, select `stonkarr`, replace `YOUR-GITHUB-USER` in **Repository** with your lowercase GitHub username, verify paths, and click **Apply**.

### Option B: Manual Container Setup (**Docker → Add Container**)
- **Name:** `stonkarr`
- **Repository:** `ghcr.io/<your-github-user>/stonkarr:stable`
- **Extra Parameters:** `--restart=unless-stopped --memory=1g --cpus=2`
- **WebUI:** `http://[IP]:[PORT:8080]`
- **Icon URL** *(toggle **Advanced View** top right)*: `http://127.0.0.1:8088/icon.png` *(or `http://<UNRAID-IP>:8088/icon.png` — served directly by Stonkarr without auth, so it works even with a private GitHub repository; adjust `8088` if you change the Host Port)*
- **Port:** Container `8080` → Host `8088` (`TCP`)
- **Path 1:** Container `/data` → Host `/mnt/cache/appdata/stonkarr/data` (`RW`) *(keep on local cache/pool, never SMB/NFS)*
- **Path 2:** Container `/secrets` → Host `/mnt/cache/appdata/stonkarr/secrets` (`RW`)
- **Path 3:** Container `/import` → Host `/mnt/cache/appdata/stonkarr/import` (`RW`)
- **Variable 1:** `TZ` = `Europe/Berlin`
- **Variable 2:** `REQUIRE_AUTH` = `1`
- **Variable 3 (optional):** `EXTERNAL_BASE_URL` = e.g. `http://192.168.178.50:8088` (can also be configured in the Web UI)

---

## Step 4: First Sign-In, API Keys & Language

1. Read the one-time setup key in the Unraid Terminal:
   ```bash
   cat /mnt/cache/appdata/stonkarr/secrets/setup_key.txt
   ```
2. Open `http://<UNRAID-IP>:8088`, enter the setup key, choose your admin password, and keep **Stay signed in (90 days)** checked (persists across container restarts and updates).
3. Switch between **English** (default) and **German** or **Dark / Light** mode at any time in the top-right header bar.
4. Open **Settings & Push**:
   - Save your free API keys (**Gemini**, **Alpaca Key ID + Secret**, **EODHD**) and **Pushover App Token + User Key**.
   - Enable Pushover alerts and click **Send Pushover test** to verify the clickable run link.
5. Open **Today** and run **Start Live Run** once to verify end-to-end operation.

---

## Step 5: Automatic Overnight Updates

1. Install **CA Auto Update Applications** from Unraid Community Applications.
2. Open **Settings → Auto Update Applications → Docker Auto Update Settings**:
   - Enable daily updates (e.g. `03:30`) and toggle **`stonkarr`** ON.

---

## Step 6: 60-Second Rollback

1. **Image rollback:** In Unraid → **Docker → `stonkarr` → Edit** → change `:stable` to the previous release or commit tag (e.g. `:v1.1.0` or `:sha-<12-chars>`) → **Apply**.
2. **Database restore (only if needed):** Stop the container, copy the desired backup from `/mnt/cache/appdata/stonkarr/data/backups/app-*.sqlite` to `/mnt/cache/appdata/stonkarr/data/app.sqlite` (remove any `app.sqlite-wal` / `app.sqlite-shm` files, run `chown 99:100 ...`), and start the container again.
