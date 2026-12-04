# Unraid-Einrichtung & Wartungsfreier Betrieb (Einmalig ca. 10 Minuten)

Diese Anleitung richtet **Stonkarr** so ein, dass du dich im Alltag um **nichts** kuemmern musst:
- **Updates:** Jeder Push/Merge auf `main` baut und testet automatisch ein neues Docker-Image auf GitHub (`ghcr.io/<dein-name>/stonkarr:stable`). Unraid zieht das getestete Update nachts automatisch.
- **Daten & Backups:** Alle Daten liegen auf dem Unraid-Cache unter `/mnt/user/appdata/stonkarr/` und sichern sich vor jedem Datenbank-Update sowie einmal taeglich automatisch selbst.
- **Tagesbericht aufs Handy:** Einmal pro Boersentag um 07:30 Uhr (anpassbar) laeuft die Analyse automatisch und schickt dir eine kurze Zusammenfassung per **Telegram** oder **ntfy**.

---

## Schritt 1: GitHub-Repository `stonkarr` anlegen & Code pushen

1. Erstelle auf GitHub ein Repository mit dem Namen `stonkarr` (**oeffentlich** oder **privat** – ohne README/License anzuhaken, da die Dateien lokal schon fertig liegen).
2. Fuehre auf deinem Mac im Projektordner einmalig aus (ersetze `DEIN-GITHUB-NAME`):

```bash
git init -b main
git add .
git status   # Kontrolliere, dass .local/ NICHT auftaucht!
git commit -m "Initial release: Stonkarr v1.0.0"
git remote add origin https://github.com/DEIN-GITHUB-NAME/stonkarr.git
git push -u origin main
```

3. Oeffne auf GitHub den Tab **Actions**: Der Workflow **CI & Publish to GHCR** startet automatisch, fuehrt alle Tests + Container-Smoke-Test aus und veroeffentlicht nach ca. 1–2 Minuten dein Image:
   - `ghcr.io/<dein-github-name>/stonkarr:stable`
   - `ghcr.io/<dein-github-name>/stonkarr:sha-<commit>`

> **Hinweis:** Dein GitHub-Benutzername im Image-Pfad muss **kleingeschrieben** sein. Falls das Repo **oeffentlich** ist, pruefe nach dem ersten Push einmal unter *GitHub -> Dein Profil -> Packages -> stonkarr -> Package settings*, dass die Package-Sichtbarkeit ebenfalls auf **Public** steht – dann entfaellt Schritt 2 komplett!

---

## Schritt 2: Nur bei PRIVATEM GHCR-Image – Read-Only-Token fuer Unraid

*Wenn dein Repo & GHCR-Package **oeffentlich** sind, kannst du diesen Schritt ueberspringen und nur die beiden Ordner unter `/mnt/user/appdata/stonkarr/` anlegen.*

Bei einem **privaten** Image braucht Unraid einmalig einen Classic Personal Access Token (PAT) mit minimalen Rechten:

1. Auf GitHub: **Settings -> Developer settings -> Personal access tokens -> Tokens (classic) -> Generate new token (classic)**.
2. Name z. B. `unraid-stonkarr-pull`, Laufzeit nach Wunsch (z. B. `No expiration` oder 1 Jahr mit Kalender-Erinnerung).
3. Hake **ausschliesslich** `read:packages` an -> Token kopieren.
4. Oeffne das **Unraid-Terminal** (oben rechts das `>_`-Symbol) und lege die Verzeichnisse sowie den Token an (UID `99:100` = Unraid `nobody:users`):

```bash
mkdir -p /mnt/user/appdata/stonkarr/data /mnt/user/appdata/stonkarr/secrets
chown -R 99:100 /mnt/user/appdata/stonkarr
printf '%s' 'DEIN_KOPIERTER_CLASSIC_PAT' > /mnt/user/appdata/stonkarr/secrets/ghcr.pat
chmod 600 /mnt/user/appdata/stonkarr/secrets/ghcr.pat
```

5. **Wichtig fuer Unraid-Neustarts:** Unraid speichert `/root/.docker/config.json` im RAM (nach einem Server-Neustart waere der private GHCR-Login weg).
   - Installiere (falls noch nicht vorhanden) das Community-Plugin **User Scripts**.
   - Lege ein neues Skript `stonkarr-ghcr-login` an, kopiere den Inhalt aus [deploy/unraid-ghcr-login.sh](../deploy/unraid-ghcr-login.sh) hinein und ersetze `DEIN-GITHUB-NAME` durch deinen GitHub-Benutzernamen.
   - Stelle den Zeitplan auf **At Startup of Array** und klicke einmal auf **Run Script** (es muss `Login Succeeded` erscheinen).

---

## Schritt 3: Container in Unraid anlegen

Falls du Schritt 2 uebersprungen hast (oeffentliches Image), lege einmalig die Verzeichnisse mit Unraid-UID `99:100` an:

```bash
mkdir -p /mnt/user/appdata/stonkarr/data /mnt/user/appdata/stonkarr/secrets
chown -R 99:100 /mnt/user/appdata/stonkarr
```

### Variante A (Schnell via Template-Datei)
1. Kopiere [deploy/unraid-template.xml](../deploy/unraid-template.xml) nach Unraid:
   `/boot/config/plugins/dockerMan/templates-user/my-stonkarr.xml`
2. Oeffne in Unraid **Docker -> Add Container**, waehle oben im Dropdown das Template `stonkarr` aus.
3. Ersetze im Feld **Repository** `DEIN-GITHUB-NAME` durch deinen kleingeschriebenen GitHub-Benutzernamen (`ghcr.io/<name>/stonkarr:stable`).
4. Pruefe die Pfade:
   - `/data` -> `/mnt/user/appdata/stonkarr/data` (bitte sicherstellen, dass `appdata` auf dem lokalen Cache/Pool liegt, **nicht** auf SMB/NFS!)
   - `/secrets` -> `/mnt/user/appdata/stonkarr/secrets`
   - Port `8088` -> Container `8080`
5. Klicke auf **Apply**.

### Variante B (Manuell in Unraid -> Docker -> Add Container)
- **Name:** `stonkarr`
- **Repository:** `ghcr.io/<dein-github-name>/stonkarr:stable`
- **Extra Parameters:** `--restart=unless-stopped --memory=1g --cpus=2`
- **WebUI:** `http://[IP]:[PORT:8080]`
- **Port:** Container `8080` -> Host `8088` (TCP)
- **Path 1:** Container `/data` -> Host `/mnt/user/appdata/stonkarr/data` (RW)
- **Path 2:** Container `/secrets` -> Host `/mnt/user/appdata/stonkarr/secrets` (RW)
- **Variable 1:** `TZ` = `Europe/Berlin`
- **Variable 2:** `REQUIRE_AUTH` = `1`
- **Variable 3 (optional):** `EXTERNAL_BASE_URL` = z. B. `http://unraid.local:8088` oder deine VPN-URL

> **Optional – bestehendes Depot vom Mac mitnehmen:** Wenn du deine schon getesteten Aktien vom Mac uebernehmen willst, kannst du vor dem ersten Container-Start deine lokale Datei `.local/spike.sqlite` nach `/mnt/user/appdata/stonkarr/data/spike.sqlite` kopieren (`chown 99:100 ...`). Beim allerersten Start importiert Stonkarr deine Aktienliste automatisch in die neue Produktionsdatenbank!

---

## Schritt 4: Erster Login & API-Keys eintragen

1. Beim allerersten Start mit `REQUIRE_AUTH=1` legt der Container automatisch einen Einmal-Setup-Schluessel an. Lies ihn im Unraid-Terminal aus:
   ```bash
   cat /mnt/user/appdata/stonkarr/secrets/setup_key.txt
   ```
2. Oeffne `http://<UNRAID-IP>:8088` im Browser, trage den Setup-Schluessel + deinen Benutzernamen + ein starkes Passwort (mind. 8 Zeichen) ein -> der Setup-Schluessel wird danach automatisch geloescht.
3. Gehe in den Tab **Einstellungen & Push**:
   - Trage deine kostenlosen API-Keys ein (**Gemini**, **Alpaca Key ID + Secret**, **EODHD**).
   - Aktiviere deine gewuenschte Handy-Benachrichtigung (siehe Schritt 6).
   - Pruefe im Tab **Depot & Aktien**, ob alle Aktien aktiv sind (fuer neue Aktien reichen **Symbol + Name**).
   - Starte im Tab **Heute** einmal manuell **Live-Lauf jetzt starten** zur Kontrolle.

---

## Schritt 5: Vollautomatische Updates in Unraid (Zero-Maintenance)

1. Installiere (falls noch nicht vorhanden) das Plugin **CA Auto Update Applications** aus den Unraid Community Applications.
2. Oeffne **Settings -> Auto Update Applications -> Docker Auto Update Settings**:
   - **Auto Update Enabled:** Yes
   - **Update Frequency:** Daily (z. B. `03:30` Uhr – weit weg von deinem 07:30-Uhr-Lauf)
   - Aktiviere den Schalter fuer den Container **`stonkarr`**.
3. **Fertig!** Kuenftig reicht ein Push/Merge auf `main`: GitHub testet den Code und den fertigen Container, schiebt ihn auf `:stable`, und Unraid aktualisiert sich nachts automatisch.

---

## Schritt 6: Handy-Benachrichtigung einrichten (Telegram oder ntfy)

### Option A: Telegram (empfohlen, kostenlos, sofort einsatzbereit)
1. Oeffne Telegram, suche `@BotFather` und sende `/newbot`. Vergib einen Namen (z. B. `Mein Stonkarr Bot`) -> du erhaeltst den **Bot-Token**.
2. Sende deinem neuen Bot eine beliebige Nachricht (z. B. `Hallo`).
3. Oeffne im Browser `https://api.telegram.org/bot<DEIN_BOT_TOKEN>/getUpdates` und lies deine numerische `chat.id` ab.
4. Trage **Bot-Token** und **Chat-ID** im Tab **Einstellungen & Push** ein, hake **Telegram aktivieren** an -> Speichern -> **Test-Push senden**.

### Option B: ntfy (ohne Konto moeglich oder selbst gehostet auf Unraid)
1. Installiere die kostenlose **ntfy**-App (iOS/Android) und abonniere ein schwer erratbares Topic, z. B. `stonkarr-domi-9f4k2x` auf `https://ntfy.sh` (oder deine eigene lokale ntfy-Instanz auf Unraid – dafuer den Haken *"Lokale/private Ziele fuer ntfy/Webhook erlauben"* setzen).
2. Trage im Tab **Einstellungen & Push** als **ntfy-URL** `https://ntfy.sh` (oder deine lokale URL) und als **ntfy-Topic** `stonkarr-domi-9f4k2x` ein, hake **ntfy aktivieren** an -> Speichern -> **Test-Push senden**.

---

## Schritt 7: Rollback im Notfall (in 60 Sekunden)

Falls ein Update unerwartet Probleme macht:
1. **Image zurueckdrehen:** In Unraid -> **Docker -> stonkarr -> Edit** -> ersetze `:stable` im Feld **Repository** durch den vorherigen Commit-Tag `:sha-<12-zeichen>` (sichtbar in GitHub unter *Packages* oder *Actions*) -> **Apply**.
2. **Datenbank zurueckspielen (nur noetig bei Schema-Fehler):**
   - Container stoppen.
   - Im Ordner `/mnt/user/appdata/stonkarr/data/backups/` liegt vor jeder Migration und von jedem Tag eine konsistente SQLite-Sicherung (`app-pre-migrate-*.sqlite`, `app-daily-*.sqlite`, `app-manual-*.sqlite`).
   - Gewuenschtes Backup nach `/mnt/user/appdata/stonkarr/data/app.sqlite` kopieren (eventuelle `app.sqlite-wal`/`app.sqlite-shm`-Dateien vorher entfernen, `chown 99:100 ...`) und Container wieder starten.
