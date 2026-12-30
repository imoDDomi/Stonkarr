# Unraid Setup & Operations Guide

This guide walks you through running **Stonkarr** on Unraid using the public prebuilt image **`ghcr.io/imoddomi/stonkarr:stable`** — no GitHub account, fork, or access token required.

- **Single Non-Root Container:** Runs as Unraid-native `UID 99:100` (`nobody:users`) with built-in `HEALTHCHECK` and clean `SIGTERM` shutdown.
- **Mandatory Security:** Admin login is always enforced, unlocked via your own **`SETUP_SECRET`** container variable (generated locally, no terminal lookup needed — with automatic `/secrets/setup_key.txt` fallback if left blank), with persistent 90-day *"Stay signed in"* sessions that survive container restarts and updates.
- **Persistent Data & Auto-Backups:** All state lives on your Unraid cache under `/mnt/cache/appdata/stonkarr/` with automatic WAL-safe SQLite online backups before schema migrations and once daily.
- **Automatic Updates:** Works seamlessly with Unraid *CA Auto Update Applications*.

---

## Step 1: Create Host Directories (Unraid Terminal)

Open the Unraid Terminal and create the three separated directories owned by `99:100` (`nobody:users`):

```bash
mkdir -p /mnt/cache/appdata/stonkarr/data /mnt/cache/appdata/stonkarr/secrets /mnt/cache/appdata/stonkarr/import
chown -R 99:100 /mnt/cache/appdata/stonkarr
chmod 700 /mnt/cache/appdata/stonkarr/{data,secrets,import}
```

> **Important:** Keep `/data` on a local cache/pool drive (such as `/mnt/cache/appdata/...`) rather than an SMB/NFS share, because SQLite runs in WAL mode.

---

## Step 2: Create the Unraid Container

### Option A: Using the Unraid Template (Fastest)

1. For a first installation, download [deploy/unraid-template.xml](../deploy/unraid-template.xml) onto your Unraid flash drive. [Already installed? Update the existing container](#step-4-updating-an-existing-installation) to preserve your settings.
   ```bash
   template=/boot/config/plugins/dockerMan/templates-user/my-stonkarr.xml
   if [ ! -e "$template" ]; then
     curl -fsSL https://raw.githubusercontent.com/imoDDomi/stonkarr/main/deploy/unraid-template.xml -o "$template"
   fi
   ```
2. In Unraid, open **Docker → Add Container**, select **`stonkarr`** from the **Template** dropdown, verify your host paths and port (`8088`), and click **Apply**.

### Option B: Manual Container Setup (**Docker → Add Container**)

Toggle **Advanced View** (top right) and enter:

| Field | Value |
| ----- | ----- |
| **Name** | `stonkarr` |
| **Repository** | `ghcr.io/imoddomi/stonkarr:stable` |
| **Extra Parameters** | `--restart=unless-stopped --memory=1g --cpus=2 --security-opt=no-new-privileges:true --cap-drop=ALL --read-only --pids-limit=256` |
| **WebUI** | `http://[IP]:[PORT:8080]` |
| **Icon URL** | `https://raw.githubusercontent.com/imoDDomi/stonkarr/main/app/static/icon.png` *(or locally `http://127.0.0.1:8088/icon.png`)* |
| **Port** | Container `8080` → Host `8088` (`TCP`) |
| **Path 1** | Container `/data` → Host `/mnt/cache/appdata/stonkarr/data` (`RW`) |
| **Path 2** | Container `/secrets` → Host `/mnt/cache/appdata/stonkarr/secrets` (`RW`) |
| **Path 3** | Container `/import` → Host `/mnt/cache/appdata/stonkarr/import` (`RW`) |
| **Variable 1** | `TZ` = `Europe/Berlin` *(or your local IANA timezone)* |
| **Variable 2** | `SETUP_SECRET` = *(paste a random secret, min. 16 chars — from a local password manager or `openssl rand -hex 24`; leave blank to auto-generate `/secrets/setup_key.txt`)* |
| **Variable 3 (optional)** | `EXTERNAL_BASE_URL` = e.g. `http://192.168.178.50:8088` *(for clickable Pushover links — also configurable in the Web UI)* |

Click **Apply** to pull and start Stonkarr.

### Access from your LAN and VPN

1. Keep **Network Type → Bridge** and map host TCP port `8088` to container port `8080`. The Unraid template publishes the port directly. `STONKARR_BIND_IP` applies only to Docker Compose.
2. Reserve a stable LAN address for Unraid. Use that address in the browser, for example `http://192.168.1.50:8088`. Use the same URL in **Settings & Push** for scheduled notifications. The URL controls the link destination only.
3. Allow your VPN clients to reach that LAN address on TCP 8088. For [Unraid WireGuard](https://docs.unraid.net/unraid-os/system-administration/secure-your-server/wireguard/), **Remote access to server** is sufficient for bridge containers on the server. Choose **Remote access to LAN** only if you also need other LAN devices.
4. Allow the web port only from your trusted LAN and VPN networks. Block WAN access over IPv4 and IPv6. Keep TCP 8088 out of router port forwarding, public reverse proxies and public tunnels. The [server's address check](../SECURITY.md#private-network-access) is an extra safeguard.
5. Test the same private address on home Wi-Fi and then on mobile data with the VPN connected. Both should show Stonkarr. Disconnect the VPN while still on mobile data and reload. The private address should be unreachable. Also check the router's inbound rules for public addresses.

---

## Step 3: First Sign-In & Configuration

1. Open **`http://<UNRAID-IP>:8088`** in your browser.
2. Enter your **`SETUP_SECRET`** from Step 2, choose your admin username and a strong password (8+ characters), and keep **Stay signed in (90 days)** checked.
   - *(Fallback if you left `SETUP_SECRET` blank: read the auto-generated key via `cat /mnt/cache/appdata/stonkarr/secrets/setup_key.txt` in the Unraid Terminal — it is deleted automatically after setup.)*
   - Once your admin account is created, setup is permanently locked (you may leave or remove `SETUP_SECRET`), and your hashed session in `/secrets/sessions.json` survives container restarts and updates.
   - **Forgot admin password later?** Stop Stonkarr, delete `/mnt/cache/appdata/stonkarr/secrets/auth.json`, and restart to re-run initial setup with `SETUP_SECRET` (your reports and stocks in `/data` remain untouched).
4. Switch between **English** (default) and **German** or **Dark / Light** mode at any time in the top-right header bar.
5. Open **Settings & Push**:
   - Enter your own free API keys (**Google Gemini** and/or **NVIDIA NIM**, plus **Alpaca**, **EODHD**, and optional **Pushover**).
   - Click **Refresh models** to load all models currently reachable with your API key, pick your primary/fallback models, and verify them with **Test Gemini** / **Test NVIDIA**.
   - Click **Save settings** and optionally **Send Pushover test**.
6. Open **Portfolio & Stocks** to add your stocks (only **Symbol + Name** needed) or drop a Trade Republic transaction CSV into `/mnt/cache/appdata/stonkarr/import` (private monetary/share amounts are discarded and the CSV is deleted immediately).
7. Open **Today** and click **Start Live Run** to verify everything end-to-end.

---

## Step 4: Updating an Existing Installation

The template points to `ghcr.io/imoddomi/stonkarr:stable`. After the tests and image smoke test pass, a push to `main` publishes an updated image. Unraid stores [your local XML template](https://docs.unraid.net/unraid-os/using-unraid-to/run-docker-containers/community-applications/) separately. Image updates reuse your existing ports, paths and settings. Avoid overwriting `my-stonkarr.xml` with the copy from GitHub.

- **Manual update.** Open **Docker → Check for Updates**, then update `stonkarr`. Check the build identifier under **System & Backups → Container & Version** or at `/health/live`.
- **Template changes.** Compare your configuration with the [repository template](../deploy/unraid-template.xml). For installations created with v2.0.0, you can append `--read-only --pids-limit=256` once under **Docker → stonkarr → Edit → Advanced View → Extra Parameters**. Keep the existing arguments and all three volumes writable. Click **Apply**. The forecast journal and LAN/VPN address checks are included in the image.

For automatic overnight image updates:

1. Install **CA Auto Update Applications** from Unraid Community Applications.
2. Open **Settings → Auto Update Applications → Docker Auto Update Settings**:
   - Enable daily updates (e.g. `03:30`) and toggle **`stonkarr`** ON.

---

## Step 5: 60-Second Rollback

1. **Image rollback:** In Unraid → **Docker → `stonkarr` → Edit** → change `:stable` to a specific version tag (e.g. `ghcr.io/imoddomi/stonkarr:v2.0.0`) → **Apply**.
2. **Database restore (only if needed):** Stop the container, copy the desired backup from `/mnt/cache/appdata/stonkarr/data/backups/app-*.sqlite` to `/mnt/cache/appdata/stonkarr/data/app.sqlite` (remove any `app.sqlite-wal` / `app.sqlite-shm` files, run `chown 99:100 /mnt/cache/appdata/stonkarr/data/app.sqlite`), and start the container again.

---

## Appendix: Running Your Own Private Fork (Optional)

If you fork Stonkarr into a **private** GitHub repository and publish a private GHCR package, Unraid needs a `read:packages` Personal Access Token (classic) stored outside RAM:

1. Keep the PAT outside all container mounts. Store it as `0600` in `/mnt/cache/appdata/stonkarr-registry/ghcr.pat` and run:
   ```bash
   tr -d '\r\n' < /mnt/cache/appdata/stonkarr-registry/ghcr.pat | docker login ghcr.io --username YOUR-GITHUB-USER --password-stdin
   ```
2. Install the **User Scripts** plugin, create a script using [deploy/unraid-ghcr-login.sh](../deploy/unraid-ghcr-login.sh) scheduled **At Startup of Array** (since Unraid stores `/root/.docker/config.json` in RAM), and point **Repository** to `ghcr.io/<your-lowercase-github-user>/stonkarr:stable`.
