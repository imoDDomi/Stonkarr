/* Frontend for Stonkarr (100% local, EN/DE i18n, Dark/Light mode, CSRF-protected, 0 external CDNs) */

const I18N = {
  en: {
    "brand.eyebrow": "Self-Hosted Equity Briefing",
    "auth.username": "Username",
    "auth.password": "Password",
    "auth.password_ph": "At least 8 characters",
    "auth.setup_key": "One-time setup key (from",
    "auth.setup_key_ph": "Key from local file",
    "auth.setup_key_env": "Setup Secret",
    "auth.setup_key_env_ph": "Your configured SETUP_SECRET",
    "auth.remember": "Stay signed in (90 days, survives container restarts)",
    "auth.setup_title": "First-Run Setup – Create Admin",
    "auth.setup_sub": "Enter one-time setup key from {file} and choose an admin password.",
    "auth.setup_sub_env": "Enter the SETUP_SECRET from your container variable and choose an admin password.",
    "auth.setup_btn": "Create admin & sign in",
    "auth.login_title": "Stonkarr – Sign In",
    "auth.login_sub": "Private access for your self-hosted Stonkarr instance.",
    "auth.login_btn": "Sign in",
    "auth.logout": "Sign out",
    "auth.required": "Please sign in.",
    "auth.failed": "Sign-in failed.",
    "tab.today": "Today",
    "tab.journal": "Forecast Journal",
    "tab.stocks": "Portfolio & Stocks",
    "tab.settings": "Settings & Push",
    "tab.ops": "System & Backups",
    "hdr.next_run": "Next trading-day briefing: {dt} ({tz})",
    "hdr.paused": "Automatic schedule paused (demo mode or disabled)",
    "hdr.ai": "AI today",
    "hdr.stocks": "Stocks",
    "today.eyebrow": "Daily Analysis",
    "today.title": "Daily Briefing",
    "today.subtitle": "Reopening this page never triggers new AI API calls.",
    "today.btn_demo": "Demo Run",
    "today.btn_live": "Start Live Run",
    "today.archive": "Archive",
    "today.history": "Report History",
    "today.no_runs": "No reports stored yet.",
    "today.empty_title": "No daily briefing yet",
    "today.empty_desc": "Start a Live Run above (after adding a Gemini or NVIDIA NIM API key in Settings & Push) or test immediately with a Demo Run.",
    "today.positions_title": "Positions & Watchlist (5 & 20 Trading Days)",
    "today.ideas_title": "New Ideas Outside Your List (max. 3)",
    "today.feedback_title": "Personal Note / Review for this Report",
    "today.transparency": "Transparency:",
    "today.transparency_sub": "Raw evidence packet, source status & prompt preview",
    "today.passed_evidence": "Passed Evidence",
    "today.prompt_preview": "Prompt Preview (truncated, 0 private portfolio values)",
    "fb.verdict": "Verdict",
    "fb.helpful": "Helpful",
    "fb.partial": "Partially helpful",
    "fb.unusable": "Not useful",
    "fb.rating": "Rating (1–5)",
    "fb.sources": "Sources relevant",
    "fb.horizons": "5D & 20D clearly separated",
    "fb.magnitude": "Magnitude realistic",
    "fb.nohallu": "No hallucinations",
    "fb.notes": "Notes",
    "fb.save": "Save review",
    "fb.saved": "Saved: {dt}",
    "rep.report": "Report",
    "rep.model": "Model",
    "rep.evidence": "Evidence",
    "rep.stocks_unit": "stocks",
    "rep.evidence_unit": "items",
    "rep.risk_title": "Risk / Sell Warnings",
    "rep.no_risk": "No evidenced thesis breaks detected.",
    "rep.opp_title": "Daily Priority (max. 1)",
    "rep.no_opp": "No sufficiently evidenced action today. Abstaining is a valid outcome.",
    "rep.val_title": "Validation Notices",
    "rep.holding": "Portfolio",
    "rep.watchlist": "Watchlist",
    "rep.score_label": "Evidence",
    "rep.price_missing": "Price data missing",
    "rep.no_facts": "No new specific facts.",
    "rep.magnitude": "Magnitude vs. size",
    "rep.h5_title": "5 Trading Days",
    "rep.h20_title": "20 Trading Days",
    "rep.catalyst": "Catalyst",
    "rep.driver": "Driver",
    "rep.priced_in": "Priced in?",
    "rep.context": "Context",
    "rep.counter": "Strongest counterargument",
    "rep.invalidation": "Thesis invalid if",
    "rep.scenarios": "Scenarios",
    "rep.rule_note": "Rule notice",
    "rep.no_cited": "No evidence IDs cited.",
    "rep.no_stocks": "No stock evaluations included.",
    "rep.no_ideas": "No qualified new ideas outside your list today.",
    "rep.risk": "Risk",
    "rep.dups": "Duplicates collapsed",
    "rep.failed_sources": "Failed sources",
    "rep.failed_label": "Failed",
    "rep.th_ref": "Symbol",
    "rep.th_src": "Source",
    "rep.th_title": "Title",
    "journal.eyebrow": "Track Record",
    "journal.title": "Immutable Forecast Journal",
    "journal.subtitle": "Compare each briefing’s reference price with the fifth and twentieth closes after its UTC date. Only positive and negative forecasts count towards accuracy.",
    "journal.quote": "Reference at publication",
    "journal.eod": "Last available close",
    "journal.delayed": "delayed",
    "journal.all": "All stocks",
    "journal.models": "All models",
    "journal.more": "Show older forecasts",
    "journal.briefing": "Briefing and model",
    "journal.no_price": "No reference price",
    "journal.no_series": "No matching series",
    "journal.cash": "Cash",
    "journal.strategy": "100% simulation",
    "journal.hold": "Buy and hold",
    "journal.adjusted": "Adjusted basis",
    "journal.legacy": "Legacy · excluded",
    "journal.method": "Each briefing weights eligible stocks equally. Buy, add and hold use full exposure. Selling moves the position to cash at 0% interest. Watch and wait are excluded. Results average complete briefings in local currencies, before fees, spreads and taxes. Quotes can be delayed. When unavailable, the last close is used.",
    "journal.sample": "{done} of {total} evaluated · {directions} directional calls · {runs} complete briefings",
    "settings.evidence_count": "Maximum news items per stock (3–12)",
    "settings.model_tip": "Try Gemini Helium with Hydrogen as fallback. A listed model may require billing. Test both with your own API key. ChatGPT Plus does not include API access.",
    "settings.models_failed": "catalog unavailable",
    "journal.btn_eval": "Evaluate due forecasts now",
    "journal.table_title": "Archived Forecasts",
    "journal.h5_title": "5-Trading-Day Track Record (Live)",
    "journal.h20_title": "20-Trading-Day Track Record (Live)",
    "journal.archived": "Archived",
    "journal.evaluated": "Evaluated",
    "journal.hit_rate": "Directional hit rate",
    "journal.avg_ret": "Avg. return",
    "journal.pending": "pending",
    "journal.empty": "No forecasts archived yet.",
    "journal.hit": "Hit",
    "journal.miss": "Miss",
    "journal.on_date": "on",
    "journal.th_date": "Time (24h)",
    "journal.th_stock": "Stock",
    "journal.th_horizon": "Horizon",
    "journal.th_dir": "Direction",
    "journal.th_score": "Score",
    "journal.th_ref": "Ref. Price",
    "journal.th_out": "Outcome",
    "import.eyebrow": "Automatic CSV Import",
    "import.title": "Trade Republic Watch Folder",
    "import.desc1": "Drop your official Trade Republic transaction CSV into",
    "import.desc2": "Stonkarr imports held stocks, disables sold positions, auto-enriches all metadata, discards all Euro/share amounts and immediately deletes the CSV file.",
    "import.btn_scan": "Scan folder now",
    "import.btn_upload": "Upload CSV directly",
    "import.active": "Watcher active (10 s)",
    "import.paused": "Watcher paused",
    "import.last": "Last import",
    "import.none": "No CSV import performed yet.",
    "stocks.eyebrow": "Positions",
    "stocks.title": "Your Stocks (Symbol & Name are enough – rest auto-resolved)",
    "stocks.subtitle": "No share counts or monetary amounts required. Exchange tickers, SEC CIK and news queries are resolved automatically.",
    "stocks.btn_enrich": "Auto-enrich all",
    "stocks.budget_eyebrow": "API Quota",
    "stocks.budget_title": "Free-Tier Quota Forecast",
    "stocks.budget_active": "active stocks",
    "stocks.budget_via_alpaca": "free via Alpaca",
    "stocks.budget_via_eodhd": "via EODHD",
    "stocks.budget_fx": "EUR/USD via Frankfurter/ECB saves 2 units/day.",
    "stocks.budget_need": "Estimated EODHD usage incl. 3 new ideas",
    "stocks.budget_units": "units/day",
    "stocks.add_title": "+ Add stock (only Symbol & Name needed)",
    "stocks.edit_title": "Edit: {sym} – {name}",
    "stocks.btn_save_new": "Save stock (auto-resolve rest)",
    "stocks.btn_save_edit": "Save changes",
    "stocks.f_symbol": "Symbol *",
    "stocks.f_name": "Company name *",
    "stocks.f_holding": "Current portfolio holding (otherwise watchlist candidate)",
    "stocks.advanced": "Advanced fields (optional – auto-resolved)",
    "stocks.f_market": "Market",
    "stocks.f_market_auto": "Auto-detect",
    "stocks.f_alpaca": "Alpaca symbol (US / US-ADR)",
    "stocks.f_eodhd": "EODHD symbol",
    "stocks.f_query": "News search query",
    "stocks.f_sector": "Sector / Theme",
    "stocks.f_ir": "IR RSS feed URL",
    "stocks.f_earnings": "Next earnings date",
    "stocks.f_mcap": "Market cap",
    "stocks.f_rev": "Annual revenue",
    "stocks.f_summary": "Core business",
    "stocks.th_active": "Active",
    "stocks.th_stock": "Stock",
    "stocks.th_mapping": "Market & News Mapping",
    "stocks.th_action": "Action",
    "stocks.btn_edit": "Edit",
    "stocks.btn_delete": "Delete",
    "sources.title": "General RSS & Industry Sources",
    "sources.name_ph": "Source name (e.g. Reuters)",
    "sources.btn_add": "+ RSS Source",
    "sources.th_source": "Source",
    "secrets.eyebrow": "Secrets (0600)",
    "secrets.title": "API Keys & Pushover",
    "secrets.subtitle": "Leave blank to keep stored values. Never exposed in plaintext to browser or Git.",
    "secrets.btn_save": "Save keys",
    "secrets.saved": "saved",
    "secrets.not_set": "not configured",
    "settings.eyebrow": "Configuration (24h Time)",
    "settings.title": "Schedule, AI Model, Pushover & Import",
    "settings.sched_enabled": "Enable automatic daily trading-day briefing",
    "settings.preset": "Trading window",
    "settings.preset_eu": "Europe (Xetra, 17:15)",
    "settings.preset_us": "USA (NYSE, 15:45 NY)",
    "settings.preset_custom": "Custom time",
    "settings.tz": "Timezone",
    "settings.time": "Time (24h HH:MM)",
    "settings.ai_eyebrow": "AI Models & Fallback (Gemini & NVIDIA NIM)",
    "settings.btn_refresh_models": "Refresh models",
    "settings.primary_provider": "Primary AI provider",
    "settings.model": "Primary model",
    "settings.fallback_provider": "Fallback provider",
    "settings.fallback_none": "None (disabled)",
    "settings.fallback": "Fallback model (on error/timeout)",
    "settings.model_custom": "Custom model ID…",
    "settings.model_not_in_api": "saved · not listed by API",
    "settings.model_saved": "saved",
    "settings.models_loading": "Loading reachable models from API…",
    "settings.models_live": "Live API",
    "settings.models_no_key": "no key",
    "settings.llm_timeout": "AI timeout (min)",
    "settings.eodhd_cap": "EODHD cap/day",
    "settings.nvidia_base_url": "NVIDIA / OpenAI-compatible API URL",
    "settings.btn_test_gemini": "Test Gemini",
    "settings.btn_test_nvidia": "Test NVIDIA",
    "settings.btn_test_fallback": "Test Fallback",
    "settings.push_enabled": "Send Pushover alert after automatic daily run",
    "settings.notify_mode": "Delivery mode",
    "settings.mode_all": "After every run (Buy/Sell highlighted, no Hold headline)",
    "settings.mode_action": "Only when immediate action is needed (Buy or Sell)",
    "settings.po_device": "Pushover device (optional)",
    "settings.po_device_ph": "empty = all devices",
    "settings.po_prio": "Default priority",
    "settings.prio_low": "Quiet (-1)",
    "settings.prio_normal": "Normal (0)",
    "settings.prio_high": "High (1)",
    "settings.po_high_action": "Automatically use high priority (1) on Buy/Sell alerts",
    "settings.base_url": "Web UI URL for links in scheduled alerts",
    "settings.tr_enabled": "Automatically watch Trade Republic folder",
    "settings.tr_disable_sold": "Disable completely sold positions",
    "settings.tr_include_funds": "Also import ETFs / Funds (FUND)",
    "settings.btn_save": "Save settings",
    "settings.btn_test_push": "Send Pushover test",
    "outbox.title": "Delivery Log (Outbox)",
    "outbox.th_time": "Time (24h)",
    "outbox.th_channel": "Channel",
    "outbox.th_status": "Status",
    "outbox.th_msg": "Message / Error",
    "outbox.empty": "No notifications sent yet.",
    "ops.sys_eyebrow": "System",
    "ops.container_title": "Container & Version",
    "ops.env": "Environment",
    "ops.auth_active": "Auth enabled",
    "ops.yes": "Yes",
    "ops.no_local": "Demo",
    "ops.auto_eyebrow": "Automation",
    "ops.sched_title": "Scheduler & Auto-Backup",
    "ops.bg_sched": "Background scheduler",
    "ops.running": "Running",
    "ops.stopped": "Stopped",
    "ops.next_run": "Next run",
    "ops.last_backup": "Last auto-backup",
    "ops.next_tick": "on next tick",
    "ops.health_eyebrow": "Health Check",
    "ops.health_title": "Check Provider Health",
    "ops.health_desc": "Checks live connectivity to FX, Google News RSS, SEC EDGAR, RSS/IR, Alpaca, EODHD, Gemini and NVIDIA NIM.",
    "ops.btn_check": "Check all providers",
    "ops.btn_test_single": "Test",
    "ops.no_checks": "No provider checks run yet.",
    "ops.th_provider": "Provider",
    "ops.th_latency": "Latency",
    "ops.th_summary": "Summary",
    "ops.backups_eyebrow": "Persistence",
    "ops.backups_title": "Automatic SQLite Online Backups",
    "ops.backups_desc": "A WAL-safe backup is automatically created before every schema migration and once daily (rotation: 14 files).",
    "ops.btn_backup": "Create backup now",
    "ops.no_backups": "No backups available yet.",
    "ops.th_file": "File",
    "ops.th_size": "Size",
    "ops.th_created": "Created (24h)",
    "common.cancel": "Cancel",
    "badge.ok": "OK",
    "badge.sent": "Sent",
    "badge.warn": "Warning",
    "badge.error": "Error",
    "badge.skipped": "Open",
    "badge.positiv": "Positive",
    "badge.negativ": "Negative",
    "badge.neutral": "Neutral",
    "badge.unklar": "Unclear",
    "act.sell": "Check Sell",
    "act.add": "Check Add",
    "act.buy": "Check Buy",
    "act.hold": "Hold",
    "act.watch": "Watch",
    "act.wait": "Wait",
    "act.unratable": "Not ratable",
    "toast.demo_start": "Starting Demo Run…",
    "toast.live_start": "Collecting live sources & running AI analysis…",
    "toast.run_done": "Daily briefing completed.",
    "toast.run_done_pushed": "Daily briefing completed · Pushover sent.",
    "toast.run_done_push_err": "Daily briefing completed, but Pushover failed: {err}",
    "toast.fb_saved": "Review saved.",
    "toast.eval_done": "{n} due forecast(s) evaluated.",
    "toast.enriched": "{n} stocks auto-enriched.",
    "toast.stock_updated": "Stock updated.",
    "toast.stock_added": "Stock saved & auto-enriched.",
    "toast.stock_deleted": "Stock removed.",
    "toast.source_added": "RSS source saved.",
    "toast.secrets_saved": "Keys securely saved to /secrets/secrets.json.",
    "toast.settings_saved": "Settings saved.",
    "toast.time_invalid": "Please enter time in 24h HH:MM format (e.g. 17:15 or 07:30).",
    "toast.push_sent": "Pushover alert sent",
    "toast.no_csv_found": "No CSV file found in watch folder.",
    "toast.csv_ok": "CSV imported successfully.",
    "toast.checking_providers": "Checking all providers…",
    "toast.checking_single": "Testing {provider}…",
    "toast.providers_done": "Provider check completed.",
    "toast.llm_testing": "Testing {provider} ({model})…",
    "toast.llm_ok": "{provider} OK ({model}) in {ms} ms.",
    "toast.llm_err": "{provider} error ({model}): {err}",
    "toast.models_refreshed": "Available AI models refreshed.",
    "run.banner_live": "Live briefing in progress…",
    "run.banner_sched": "Scheduled daily briefing in progress…",
    "run.banner_demo": "Demo run in progress…",
    "toast.backup_done": "Backup created: {file}",
    "toast.run_not_found": "Run #{id} not found – showing latest report.",
    "toast.lang_saved": "Language switched to English.",
    "legal.auth_note": "Uses only a strictly necessary HttpOnly session cookie (no tracking, no analytics, no third-party CDNs). Not financial advice.",
    "legal.disclaimer_short": "Stonkarr is a personal research tool — not financial or investment advice. Use at your own risk.",
    "legal.privacy_summary": "Privacy, Cookies & Legal Notice (MIT License)",
    "legal.cookies_detail": "Strictly necessary storage only: Stonkarr sets one HttpOnly authentication cookie (stonkarr_session) and stores theme/language in browser localStorage. No tracking cookies, no analytics, no ads, and no third-party CDNs or remote fonts.",
    "legal.data_detail": "Local-first privacy: API keys (/secrets/secrets.json), hashed sessions, and SQLite reports stay on your server. Share counts, monetary values, buy-in prices, and IBANs are never sent to external APIs or AI models, and imported Trade Republic CSVs are deleted immediately after parsing.",
    "legal.providers_detail": "External providers: When you run live briefings, only public stock tickers, company names, and public news/price summaries are sent to the APIs you configure (e.g. Google Gemini, NVIDIA NIM, Alpaca, EODHD, Pushover). Licensed under the MIT License; see LICENSE, PRIVACY.md and SECURITY.md in the repository.",
  },
  de: {
    "brand.eyebrow": "Self-Hosted Aktienbriefing",
    "auth.username": "Benutzername",
    "auth.password": "Passwort",
    "auth.password_ph": "Mindestens 8 Zeichen",
    "auth.setup_key": "Einmal-Einrichtungsschluessel (aus",
    "auth.setup_key_ph": "Schluessel aus lokaler Datei",
    "auth.setup_key_env": "Setup-Secret",
    "auth.setup_key_env_ph": "Dein hinterlegtes SETUP_SECRET",
    "auth.remember": "Angemeldet bleiben (90 Tage, auch nach Container-Neustart)",
    "auth.setup_title": "Ersteinrichtung – Admin anlegen",
    "auth.setup_sub": "Einmal-Schluessel aus {file} eingeben und Admin-Passwort waehlen.",
    "auth.setup_sub_env": "Gib dein SETUP_SECRET aus der Container-Variable ein und waehle ein Admin-Passwort.",
    "auth.setup_btn": "Admin anlegen & anmelden",
    "auth.login_title": "Stonkarr – Anmeldung",
    "auth.login_sub": "Privater Zugang fuer deine selbst gehostete Stonkarr-Instanz.",
    "auth.login_btn": "Anmelden",
    "auth.logout": "Abmelden",
    "auth.required": "Bitte anmelden.",
    "auth.failed": "Anmeldung fehlgeschlagen.",
    "tab.today": "Heute",
    "tab.journal": "Prognosejournal",
    "tab.stocks": "Depot & Aktien",
    "tab.settings": "Einstellungen & Push",
    "tab.ops": "Betrieb & Backups",
    "hdr.next_run": "Naechster Boersentags-Lauf: {dt} ({tz})",
    "hdr.paused": "Automatischer Zeitplan pausiert (Demo-Modus oder deaktiviert)",
    "hdr.ai": "KI heute",
    "hdr.stocks": "Aktien",
    "today.eyebrow": "Tagesanalyse",
    "today.title": "Tagesbericht",
    "today.subtitle": "Wiederholtes Oeffnen dieser Seite verbraucht keine neuen KI-Aufrufe.",
    "today.btn_demo": "Demo-Lauf",
    "today.btn_live": "Live-Lauf jetzt starten",
    "today.archive": "Archiv",
    "today.history": "Berichtshistorie",
    "today.no_runs": "Noch keine Berichte gespeichert.",
    "today.empty_title": "Noch kein Tagesbericht vorhanden",
    "today.empty_desc": "Starte oben einen Live-Lauf (nachdem ein Gemini- oder NVIDIA-NIM-Key unter Einstellungen & Push hinterlegt ist) oder teste sofort den Demo-Lauf.",
    "today.positions_title": "Positionen & Watchlist (5 & 20 Handelstage)",
    "today.ideas_title": "Neue Ideen ausserhalb deiner Liste (max. 3)",
    "today.feedback_title": "Eigene Notiz / Bewertung zu diesem Bericht",
    "today.transparency": "Transparenz:",
    "today.transparency_sub": "Roh-Belegpaket, Quellenstatus & Prompt-Vorschau",
    "today.passed_evidence": "Uebergebene Belege",
    "today.prompt_preview": "Prompt-Vorschau (gekuerzt, 0 private Depotdaten)",
    "fb.verdict": "Urteil",
    "fb.helpful": "Hilfreich",
    "fb.partial": "Teilweise",
    "fb.unusable": "Unbrauchbar",
    "fb.rating": "Note (1–5)",
    "fb.sources": "Quellen relevant",
    "fb.horizons": "5T & 20T sauber getrennt",
    "fb.magnitude": "Groessenordnung realistisch",
    "fb.nohallu": "Keine Halluzinationen",
    "fb.notes": "Notiz",
    "fb.save": "Bewertung speichern",
    "fb.saved": "Gespeichert: {dt}",
    "rep.report": "Bericht",
    "rep.model": "Modell",
    "rep.evidence": "Belege",
    "rep.stocks_unit": "Aktien",
    "rep.evidence_unit": "Belege",
    "rep.risk_title": "Risiko- / Verkaufswarnungen",
    "rep.no_risk": "Keine belegten These-Brueche erkannt.",
    "rep.opp_title": "Tagesprioritaet (max. 1)",
    "rep.no_opp": "Heute keine ausreichend belegte Handlung. Enthaltung ist ein gueltiges Ergebnis.",
    "rep.val_title": "Validierungshinweise",
    "rep.holding": "Depot",
    "rep.watchlist": "Watchlist",
    "rep.score_label": "Belegstaerke",
    "rep.price_missing": "Kursbasis fehlt",
    "rep.no_facts": "Keine neuen spezifischen Fakten.",
    "rep.magnitude": "Groessenordnung",
    "rep.h5_title": "5 Handelstage",
    "rep.h20_title": "20 Handelstage",
    "rep.catalyst": "Katalysator",
    "rep.driver": "Treiber",
    "rep.priced_in": "Eingepreist?",
    "rep.context": "Einordnung",
    "rep.counter": "Gegenargument",
    "rep.invalidation": "These hinfaellig wenn",
    "rep.scenarios": "Szenarien",
    "rep.rule_note": "Regelhinweis",
    "rep.no_cited": "Keine Beleg-IDs zitiert.",
    "rep.no_stocks": "Keine Aktienbewertungen enthalten.",
    "rep.no_ideas": "Keine qualifizierten neuen Ideen ausserhalb deiner Liste im heutigen Suchraum.",
    "rep.risk": "Risiko",
    "rep.dups": "Duplikate entfernt",
    "rep.failed_sources": "Ausgefallene Quellen",
    "rep.failed_label": "Ausgefallen",
    "rep.th_ref": "Bezug",
    "rep.th_src": "Quelle",
    "rep.th_title": "Titel",
    "journal.eyebrow": "Bilanz",
    "journal.title": "Prognosejournal",
    "journal.subtitle": "Vergleich des Referenzkurses mit dem 5. und 20. Schlusskurs nach dem Berichtstag (UTC). Nur positive und negative Prognosen zählen für die Trefferquote.",
    "journal.quote": "Referenz bei Veröffentlichung",
    "journal.eod": "Letzter Schlusskurs",
    "journal.delayed": "verzögert",
    "journal.all": "Alle Aktien",
    "journal.models": "Alle Modelle",
    "journal.more": "Ältere Prognosen zeigen",
    "journal.briefing": "Bericht und Modell",
    "journal.no_price": "Kein Referenzkurs",
    "journal.no_series": "Kursreihe fehlt",
    "journal.cash": "Bargeld",
    "journal.strategy": "100 %-Simulation",
    "journal.hold": "Kaufen und halten",
    "journal.adjusted": "Bereinigte Basis",
    "journal.legacy": "Altbestand · ausgenommen",
    "journal.method": "Jede berücksichtigte Aktie zählt gleich viel. Bei Kauf, Aufstocken und Halten ist der Anteil voll investiert, bei Verkauf bleibt er als unverzinstes Bargeld liegen. Beobachten und Abwarten sind ausgenommen. Der Durchschnitt umfasst vollständige Berichte in der jeweiligen Kurswährung vor Gebühren, Spreads und Steuern. Kurse können verzögert sein. Fehlt ein aktueller Kurs, gilt der letzte Schlusskurs.",
    "journal.sample": "{done} von {total} ausgewertet · {directions} Richtungsprognosen · {runs} vollständige Berichte",
    "settings.evidence_count": "Maximale Meldungen pro Aktie (3–12)",
    "settings.model_tip": "Empfehlung für den Start ist Gemini Helium mit Hydrogen als Ersatz. Gelistete Modelle können kostenpflichtig sein. Teste beide mit deinem eigenen API-Schlüssel. ChatGPT Plus enthält keinen API-Zugang.",
    "settings.models_failed": "Katalog nicht verfügbar",
    "journal.btn_eval": "Faellige Prognosen jetzt auswerten",
    "journal.table_title": "Archivierte Prognosen",
    "journal.h5_title": "5-Handelstage-Bilanz (Live)",
    "journal.h20_title": "20-Handelstage-Bilanz (Live)",
    "journal.archived": "Archiviert",
    "journal.evaluated": "Ausgewertet",
    "journal.hit_rate": "Richtungs-Trefferquote",
    "journal.avg_ret": "Ø Rendite",
    "journal.pending": "ausstehend",
    "journal.empty": "Noch keine Prognosen archiviert.",
    "journal.hit": "Treffer",
    "journal.miss": "Fehl",
    "journal.on_date": "am",
    "journal.th_date": "Zeit (24h)",
    "journal.th_stock": "Aktie",
    "journal.th_horizon": "Horizont",
    "journal.th_dir": "Richtung",
    "journal.th_score": "Score",
    "journal.th_ref": "Referenzkurs",
    "journal.th_out": "Ergebnis",
    "import.eyebrow": "Automatischer CSV-Import",
    "import.title": "Trade Republic Watch-Ordner",
    "import.desc1": "Lege deinen offiziellen Trade-Republic Transaktionsexport in",
    "import.desc2": "Stonkarr importiert gehaltene Aktien, deaktiviert verkaufte Titel, ergaenzt alle Stammdaten automatisch, verwirft alle Euro-/Stueckwerte und loescht die CSV sofort wieder.",
    "import.btn_scan": "Ordner jetzt pruefen",
    "import.btn_upload": "CSV direkt hochladen",
    "import.active": "Watcher aktiv (10 s)",
    "import.paused": "Watcher pausiert",
    "import.last": "Letzter Import",
    "import.none": "Noch kein CSV-Import durchgefuehrt.",
    "stocks.eyebrow": "Positionen",
    "stocks.title": "Deine Aktien (Symbol & Name reichen – Rest wird automatisch ermittelt)",
    "stocks.subtitle": "Keine Stueckzahlen oder Geldbetraege noetig. Boersen-IDs, SEC-CIK und News-Suche laufen automatisch.",
    "stocks.btn_enrich": "Alle automatisch ergaenzen",
    "stocks.budget_eyebrow": "API-Kontingent",
    "stocks.budget_title": "Gratis-Kontingent-Vorschau",
    "stocks.budget_active": "aktive Aktien",
    "stocks.budget_via_alpaca": "gratis via Alpaca",
    "stocks.budget_via_eodhd": "via EODHD",
    "stocks.budget_fx": "EUR/USD ueber Frankfurter/EZB spart 2 Einheiten/Tag.",
    "stocks.budget_need": "EODHD-Bedarf inkl. 3 neue Ideen",
    "stocks.budget_units": "Einheiten/Tag",
    "stocks.add_title": "+ Neue Aktie hinzufuegen (nur Symbol & Name noetig)",
    "stocks.edit_title": "Bearbeite: {sym} – {name}",
    "stocks.btn_save_new": "Aktie speichern (Rest automatisch)",
    "stocks.btn_save_edit": "Aenderungen speichern",
    "stocks.f_symbol": "Symbol *",
    "stocks.f_name": "Unternehmensname *",
    "stocks.f_holding": "Bestehende Depot-Position (sonst Watchlist-Kandidat)",
    "stocks.advanced": "Erweiterte Felder (optional – werden automatisch ermittelt)",
    "stocks.f_market": "Markt",
    "stocks.f_market_auto": "Automatisch erkennen",
    "stocks.f_alpaca": "Alpaca-Symbol (US / US-ADR)",
    "stocks.f_eodhd": "EODHD-Symbol",
    "stocks.f_query": "News-Suchbegriff",
    "stocks.f_sector": "Sektor / Thema",
    "stocks.f_ir": "IR-RSS-Feed URL",
    "stocks.f_earnings": "Naechste Quartalszahlen",
    "stocks.f_mcap": "Marktkapitalisierung",
    "stocks.f_rev": "Jahresumsatz",
    "stocks.f_summary": "Kerngeschaeft",
    "stocks.th_active": "Aktiv",
    "stocks.th_stock": "Aktie",
    "stocks.th_mapping": "Kurs- & News-Zuordnung",
    "stocks.th_action": "Aktion",
    "stocks.btn_edit": "Bearbeiten",
    "stocks.btn_delete": "Loeschen",
    "sources.title": "Allgemeine RSS- & Branchenquellen",
    "sources.name_ph": "Quellenname (z. B. ESuT)",
    "sources.btn_add": "+ RSS-Quelle",
    "sources.th_source": "Quelle",
    "secrets.eyebrow": "Geheimnisse (0600)",
    "secrets.title": "API-Schluessel & Pushover",
    "secrets.subtitle": "Leer lassen behaelt den gespeicherten Wert. Nie im Klartext im Browser oder Git.",
    "secrets.btn_save": "Schluessel speichern",
    "secrets.saved": "gespeichert",
    "secrets.not_set": "nicht hinterlegt",
    "settings.eyebrow": "Konfiguration (24h-Zeit)",
    "settings.title": "Zeitplan, KI-Modell, Pushover & Import",
    "settings.sched_enabled": "Automatischen taeglichen Boersentags-Lauf aktivieren",
    "settings.preset": "Handelsfenster",
    "settings.preset_eu": "Europa (Xetra, 17:15)",
    "settings.preset_us": "USA (NYSE, 15:45 NY)",
    "settings.preset_custom": "Eigene Zeit",
    "settings.tz": "Zeitzone",
    "settings.time": "Uhrzeit (24h HH:MM)",
    "settings.ai_eyebrow": "KI-Modelle & Fallback (Gemini & NVIDIA NIM)",
    "settings.btn_refresh_models": "Modelle aktualisieren",
    "settings.primary_provider": "Primaer-KI-Anbieter",
    "settings.model": "Primaer-Modell",
    "settings.fallback_provider": "Fallback-Anbieter",
    "settings.fallback_none": "Keiner (deaktiviert)",
    "settings.fallback": "Fallback-Modell (bei Fehler/Timeout)",
    "settings.model_custom": "Eigene Modell-ID eingeben…",
    "settings.model_not_in_api": "gespeichert · nicht in API-Liste",
    "settings.model_saved": "gespeichert",
    "settings.models_loading": "Lade erreichbare Modelle von der API…",
    "settings.models_live": "Live-API",
    "settings.models_no_key": "kein Key",
    "settings.llm_timeout": "KI-Timeout (Min.)",
    "settings.eodhd_cap": "EODHD Limit/Tag",
    "settings.nvidia_base_url": "NVIDIA / OpenAI-kompatible API-URL",
    "settings.btn_test_gemini": "Gemini testen",
    "settings.btn_test_nvidia": "NVIDIA testen",
    "settings.btn_test_fallback": "Fallback testen",
    "settings.push_enabled": "Pushover nach automatischem Tageslauf aktivieren",
    "settings.notify_mode": "Zustellmodus",
    "settings.mode_all": "Nach jedem Lauf (Kaufen/Verkaufen hervorgehoben, ohne Halten-Headline)",
    "settings.mode_action": "Nur bei sofortigem Handlungsbedarf (Kaufen oder Verkaufen)",
    "settings.po_device": "Pushover Geraet (optional)",
    "settings.po_device_ph": "leer = alle Geraete",
    "settings.po_prio": "Standard-Prioritaet",
    "settings.prio_low": "Leise (-1)",
    "settings.prio_normal": "Normal (0)",
    "settings.prio_high": "Hoch (1)",
    "settings.po_high_action": "Bei Kaufen/Verkaufen automatisch hohe Prioritaet (1) verwenden",
    "settings.base_url": "Webadresse für Links in geplanten Benachrichtigungen",
    "settings.tr_enabled": "Trade-Republic Watch-Ordner automatisch ueberwachen",
    "settings.tr_disable_sold": "Komplett verkaufte Titel deaktivieren",
    "settings.tr_include_funds": "Auch ETFs / Fonds (FUND) importieren",
    "settings.btn_save": "Einstellungen speichern",
    "settings.btn_test_push": "Pushover-Test senden",
    "outbox.title": "Zustellprotokoll (Outbox)",
    "outbox.th_time": "Zeit (24h)",
    "outbox.th_channel": "Kanal",
    "outbox.th_status": "Status",
    "outbox.th_msg": "Nachricht / Fehler",
    "outbox.empty": "Noch keine Benachrichtigungen versendet.",
    "ops.sys_eyebrow": "System",
    "ops.container_title": "Container & Version",
    "ops.env": "Umgebung",
    "ops.auth_active": "Auth aktiv",
    "ops.yes": "Ja",
    "ops.no_local": "Demo",
    "ops.auto_eyebrow": "Automatik",
    "ops.sched_title": "Scheduler & Auto-Backup",
    "ops.bg_sched": "Hintergrund-Scheduler",
    "ops.running": "Laeuft",
    "ops.stopped": "Aus",
    "ops.next_run": "Naechster Lauf",
    "ops.last_backup": "Letztes Auto-Backup",
    "ops.next_tick": "beim naechsten Tick",
    "ops.health_eyebrow": "Health Check",
    "ops.health_title": "Anbieter-Gesundheit pruefen",
    "ops.health_desc": "Prueft Live-Verbindung zu FX, Google News RSS, SEC EDGAR, RSS/IR, Alpaca, EODHD, Gemini und NVIDIA NIM.",
    "ops.btn_check": "Alle Anbieter pruefen",
    "ops.btn_test_single": "Testen",
    "ops.no_checks": "Noch kein Anbieter-Check ausgefuehrt.",
    "ops.th_provider": "Anbieter",
    "ops.th_latency": "Latenz",
    "ops.th_summary": "Zusammenfassung",
    "ops.backups_eyebrow": "Persistenz",
    "ops.backups_title": "Automatische SQLite Online-Backups",
    "ops.backups_desc": "Vor jedem Schema-Update und einmal taeglich wird automatisch ein WAL-sicheres Backup erstellt (Rotation: 14 Dateien).",
    "ops.btn_backup": "Backup jetzt erstellen",
    "ops.no_backups": "Noch keine Backups vorhanden.",
    "ops.th_file": "Datei",
    "ops.th_size": "Groesse",
    "ops.th_created": "Erstellt (24h)",
    "common.cancel": "Abbrechen",
    "badge.ok": "OK",
    "badge.sent": "Gesendet",
    "badge.warn": "Warnung",
    "badge.error": "Fehler",
    "badge.skipped": "Offen",
    "badge.positiv": "Positiv",
    "badge.negativ": "Negativ",
    "badge.neutral": "Neutral",
    "badge.unklar": "Unklar",
    "act.sell": "Verkauf pruefen",
    "act.add": "Aufstockung pruefen",
    "act.buy": "Kauf pruefen",
    "act.hold": "Halten",
    "act.watch": "Beobachten",
    "act.wait": "Abwarten",
    "act.unratable": "Nicht bewertbar",
    "toast.demo_start": "Starte Demo-Lauf…",
    "toast.live_start": "Sammle echte Quellen & starte KI-Analyse…",
    "toast.run_done": "Tagesbericht fertig.",
    "toast.run_done_pushed": "Tagesbericht fertig · Pushover gesendet.",
    "toast.run_done_push_err": "Tagesbericht fertig, aber Pushover-Fehler: {err}",
    "toast.fb_saved": "Bewertung gespeichert.",
    "toast.eval_done": "{n} faellige Prognose(n) ausgewertet.",
    "toast.enriched": "{n} Aktien automatisch ergaenzt.",
    "toast.stock_updated": "Aktie aktualisiert.",
    "toast.stock_added": "Aktie gespeichert & automatisch ergaenzt.",
    "toast.stock_deleted": "Aktie entfernt.",
    "toast.source_added": "RSS-Quelle gespeichert.",
    "toast.secrets_saved": "Schluessel sicher in /secrets/secrets.json gespeichert.",
    "toast.settings_saved": "Einstellungen gespeichert.",
    "toast.time_invalid": "Bitte Uhrzeit im 24h-Format HH:MM eingeben (z. B. 17:15 oder 07:30).",
    "toast.push_sent": "Pushover gesendet",
    "toast.no_csv_found": "Keine CSV-Datei im Watch-Ordner gefunden.",
    "toast.csv_ok": "CSV erfolgreich importiert.",
    "toast.checking_providers": "Pruefe alle Anbieter…",
    "toast.checking_single": "Teste {provider}…",
    "toast.providers_done": "Anbieter-Check abgeschlossen.",
    "toast.llm_testing": "Teste {provider} ({model})…",
    "toast.llm_ok": "{provider} OK ({model}) in {ms} ms.",
    "toast.llm_err": "{provider}-Fehler ({model}): {err}",
    "toast.models_refreshed": "Verfuegbare KI-Modelle aktualisiert.",
    "run.banner_live": "Live-Lauf aktiv…",
    "run.banner_sched": "Automatischer Tageslauf aktiv…",
    "run.banner_demo": "Demo-Lauf aktiv…",
    "toast.backup_done": "Backup erstellt: {file}",
    "toast.run_not_found": "Lauf #{id} nicht gefunden – zeige neuesten Bericht.",
    "toast.lang_saved": "Sprache auf Deutsch umgestellt und gespeichert.",
    "legal.auth_note": "Verwendet nur ein technisch notwendiges HttpOnly-Session-Cookie (kein Tracking, keine Analyse, keine externen CDNs). Keine Anlageberatung.",
    "legal.disclaimer_short": "Stonkarr ist ein privates Informations- und Recherchewerkzeug – keine Finanz- oder Anlageberatung. Nutzung auf eigenes Risiko.",
    "legal.privacy_summary": "Datenschutz, Cookies & rechtlicher Hinweis (MIT-Lizenz)",
    "legal.cookies_detail": "Nur technisch notwendiger Speicher: Stonkarr setzt ein einziges HttpOnly-Anmeldecookie (stonkarr_session) und speichert Theme/Sprache lokal im Browser (localStorage). Kein Tracking, keine Analyse-Tools, keine Werbung und keine externen CDNs oder Schriftarten.",
    "legal.data_detail": "Lokaler Datenschutz: API-Schluessel (/secrets/secrets.json), gehashte Sessions und SQLite-Berichte bleiben auf deinem Server. Stueckzahlen, Geldbetraege, Kaufkurse und IBANs verlassen niemals deinen Server; importierte Trade-Republic-CSVs werden sofort nach dem Einlesen geloescht.",
    "legal.providers_detail": "Externe Anbieter: Bei Live-Laeufen werden ausschliesslich oeffentliche Aktiensymbole, Unternehmensnamen sowie oeffentliche Kurs- und Nachrichtenzusammenfassungen an die von dir konfigurierten APIs gesendet (z. B. Google Gemini, NVIDIA NIM, Alpaca, EODHD, Pushover). Lizenziert unter MIT-Lizenz; Details siehe LICENSE, PRIVACY.md und SECURITY.md im Repository.",
  },
};

function getInitialLang() {
  try {
    const saved = localStorage.getItem("stonkarr_lang");
    if (saved === "de" || saved === "en") return saved;
  } catch {}
  return "en";
}

const state = {
  lang: getInitialLang(),
  csrfToken: "",
  auth: null,
  data: null,
  selectedRunId: null,
  journal: null,
  journalRequest: 0,
  currentRun: null,
  llmModels: {
    gemini: { ok: false, live: false, models: [], error: "" },
    nvidia: { ok: false, live: false, models: [], error: "" },
  },
  llmModelsLoaded: false,
  activeRun: null,
  runPollTimer: null,
  runTickTimer: null,
};

function t(key, vars = {}) {
  const dict = I18N[state.lang] || I18N.en;
  let str = dict[key] !== undefined ? dict[key] : (I18N.en[key] !== undefined ? I18N.en[key] : key);
  for (const [k, v] of Object.entries(vars)) {
    str = str.replaceAll(`{${k}}`, String(v));
  }
  return str;
}

function applyStaticI18n() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    el.placeholder = t(el.dataset.i18nPlaceholder);
  });
  const langLabel = state.lang === "en" ? "EN → DE" : "DE → EN";
  ["btn-lang-toggle", "btn-auth-lang"].forEach((id) => {
    const btn = document.getElementById(id);
    if (btn) btn.textContent = langLabel;
  });
  if (!document.getElementById("st-edit-id").value) {
    document.getElementById("stock-form-title").textContent = t("stocks.add_title");
    document.getElementById("st-submit-btn").textContent = t("stocks.btn_save_new");
  }
}

async function setLanguage(lang, { persistToServer = true } = {}) {
  const clean = lang === "de" ? "de" : "en";
  state.lang = clean;
  try { localStorage.setItem("stonkarr_lang", clean); } catch {}
  applyStaticI18n();
  if (state.auth && state.auth.require_auth && !state.auth.authenticated) {
    renderAuthScreenTexts();
  }
  if (state.data) {
    renderHeader();
    renderRunsList();
    renderCurrentRun();
    renderJournal();
    renderStocks();
    renderSettings();
    renderOps();
  }
  if (persistToServer && state.data) {
    try {
      await api("/api/v1/settings", {
        method: "POST",
        body: JSON.stringify({ ui_language: clean }),
      });
      if (state.data.settings) state.data.settings.ui_language = clean;
    } catch {}
    showToast(t("toast.lang_saved"));
  }
}

function toggleLanguage() {
  setLanguage(state.lang === "en" ? "de" : "en", { persistToServer: true });
}

["btn-lang-toggle", "btn-auth-lang"].forEach((id) => {
  const btn = document.getElementById(id);
  if (btn) btn.addEventListener("click", toggleLanguage);
});

function esc(value) {
  const s = value === null || value === undefined ? "" : String(value);
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeUrl(url) {
  const u = String(url || "").trim();
  return u.startsWith("https://") || u.startsWith("http://") ? esc(u) : "#";
}

function pad2(n) {
  return String(n).padStart(2, "0");
}

function getAppTimezone() {
  return (state.data && state.data.settings && state.data.settings.schedule_timezone) || "Europe/Berlin";
}

function fmtDate(value) {
  const s = String(value || "").trim();
  if (!s) return "-";
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: getAppTimezone(),
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
    }).formatToParts(d);
    const get = (type) => (parts.find((p) => p.type === type) || {}).value || "";
    return `${get("day")}-${get("month")}-${get("year")}`;
  } catch {
    return `${pad2(d.getDate())}-${pad2(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
}

function fmtDateTime(value) {
  const s = String(value || "").trim();
  if (!s) return "-";
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtDate(s);
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  try {
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: getAppTimezone(),
      hour: "2-digit",
      minute: "2-digit",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour12: false,
      hourCycle: "h23",
    }).formatToParts(d);
    const get = (type) => (parts.find((p) => p.type === type) || {}).value || "";
    const hh = get("hour") === "24" ? "00" : get("hour");
    return `${hh}:${get("minute")} ${get("day")}-${get("month")}-${get("year")}`;
  } catch {
    return `${pad2(d.getHours())}:${pad2(d.getMinutes())} ${pad2(d.getDate())}-${pad2(d.getMonth() + 1)}-${d.getFullYear()}`;
  }
}

function syncThemeButtons() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  const label = isLight ? "Dark" : "Light";
  ["btn-theme-toggle", "btn-auth-theme"].forEach((id) => {
    const btn = document.getElementById(id);
    if (btn) btn.textContent = label;
  });
}

function toggleTheme() {
  const isLight = document.documentElement.getAttribute("data-theme") === "light";
  if (isLight) {
    document.documentElement.removeAttribute("data-theme");
    try { localStorage.setItem("stonkarr_theme", "dark"); } catch {}
  } else {
    document.documentElement.setAttribute("data-theme", "light");
    try { localStorage.setItem("stonkarr_theme", "light"); } catch {}
  }
  syncThemeButtons();
}

["btn-theme-toggle", "btn-auth-theme"].forEach((id) => {
  const btn = document.getElementById(id);
  if (btn) btn.addEventListener("click", toggleTheme);
});
syncThemeButtons();
applyStaticI18n();

let toastTimer = null;
function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = "toast" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.csrfToken) {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  const res = await fetch(path, { ...options, headers });
  const body = await res.json().catch(() => ({}));
  if (res.status === 401) {
    await checkAuthAndBoot();
    throw new Error(body.error || t("auth.required"));
  }
  if (!res.ok) {
    throw new Error(body.error || `HTTP ${res.status}`);
  }
  return body;
}

function statusBadge(status) {
  const map = {
    ok: ["badge-ok", t("badge.ok")],
    sent: ["badge-ok", t("badge.sent")],
    warn: ["badge-warn", t("badge.warn")],
    error: ["badge-error", t("badge.error")],
    skipped: ["badge-muted", t("badge.skipped")],
    positiv: ["badge-ok", t("badge.positiv")],
    negativ: ["badge-error", t("badge.negativ")],
    neutral: ["badge-muted", t("badge.neutral")],
    unklar: ["badge-warn", t("badge.unklar")],
  };
  const [cls, label] = Object.prototype.hasOwnProperty.call(map, status) ? map[status] : ["badge-info", status || "-"];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

function actionBadge(action) {
  const a = String(action || "");
  if (a.includes("Verkauf") || a.includes("Sell")) return `<span class="badge badge-error">${esc(t("act.sell"))}</span>`;
  if (a.includes("Aufstockung") || a.includes("Add")) return `<span class="badge badge-ok">${esc(t("act.add"))}</span>`;
  if (a.includes("Kauf") || a.includes("Buy")) return `<span class="badge badge-ok">${esc(t("act.buy"))}</span>`;
  if (a.includes("Nicht bewertbar") || a.includes("Not ratable")) return `<span class="badge badge-warn">${esc(t("act.unratable"))}</span>`;
  if (a.includes("Abwarten") || a.includes("Wait")) return `<span class="badge badge-warn">${esc(t("act.wait"))}</span>`;
  if (a.includes("Beobachten") || a.includes("Watch")) return `<span class="badge badge-muted">${esc(t("act.watch"))}</span>`;
  if (a.includes("Halten") || a.includes("Hold")) return `<span class="badge badge-muted">${esc(t("act.hold"))}</span>`;
  return `<span class="badge badge-muted">${esc(a || "-")}</span>`;
}

// ---------------------------------------------------------------------------
// AUTH & BOOT
// ---------------------------------------------------------------------------

function renderAuthScreenTexts() {
  const auth = state.auth || {};
  const setupWrap = document.getElementById("auth-setup-key-wrap");
  const setupLabel = document.getElementById("auth-setup-key-label");
  const setupInput = document.getElementById("auth-setup-key");
  const errEl = document.getElementById("auth-error");
  if (!auth.initialized) {
    document.getElementById("auth-title").textContent = t("auth.setup_title");
    const useEnv = auth.setup_key_source === "env" || auth.setup_key_source === "env_invalid";
    if (useEnv) {
      document.getElementById("auth-subtitle").textContent = t("auth.setup_sub_env");
      if (setupLabel) setupLabel.innerHTML = `${esc(t("auth.setup_key_env"))} (<code>SETUP_SECRET</code>)`;
      if (setupInput) setupInput.placeholder = t("auth.setup_key_env_ph");
    } else {
      const keyFile = auth.setup_key_file || "/secrets/setup_key.txt";
      document.getElementById("auth-subtitle").textContent = t("auth.setup_sub", { file: keyFile });
      if (setupLabel) setupLabel.innerHTML = `${esc(t("auth.setup_key"))} <code>${esc(keyFile)}</code>)`;
      if (setupInput) setupInput.placeholder = t("auth.setup_key_ph");
    }
    if (auth.setup_key_source === "env_invalid" && auth.setup_secret_error && errEl) {
      errEl.textContent = auth.setup_secret_error;
      errEl.classList.remove("hidden");
    }
    document.getElementById("auth-submit").textContent = t("auth.setup_btn");
    setupWrap.classList.remove("hidden");
  } else {
    document.getElementById("auth-title").textContent = t("auth.login_title");
    document.getElementById("auth-subtitle").textContent = t("auth.login_sub");
    document.getElementById("auth-submit").textContent = t("auth.login_btn");
    setupWrap.classList.add("hidden");
  }
}

async function checkAuthAndBoot() {
  const auth = await fetch("/api/v1/auth/status").then((r) => r.json());
  state.auth = auth;
  state.csrfToken = auth.csrf_token || "";

  // Sync saved user language from server if no browser preference was chosen yet
  try {
    if (!localStorage.getItem("stonkarr_lang") && (auth.ui_language === "de" || auth.ui_language === "en")) {
      state.lang = auth.ui_language;
      localStorage.setItem("stonkarr_lang", state.lang);
      applyStaticI18n();
    }
  } catch {}

  const authScreen = document.getElementById("auth-screen");
  const appShell = document.getElementById("app-shell");

  if (auth.require_auth && !auth.authenticated) {
    authScreen.classList.remove("hidden");
    appShell.classList.add("hidden");
    renderAuthScreenTexts();
    return;
  }

  authScreen.classList.add("hidden");
  appShell.classList.remove("hidden");
  await loadState();
  loadLlmModels({ refresh: false, preserveCurrentSelection: true });
}

document.getElementById("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("auth-error");
  errEl.classList.add("hidden");
  const isSetup = state.auth && !state.auth.initialized;
  const endpoint = isSetup ? "/api/v1/auth/setup" : "/api/v1/auth/login";
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: document.getElementById("auth-user").value,
        password: document.getElementById("auth-pass").value,
        setup_key: document.getElementById("auth-setup-key").value,
        remember_me: document.getElementById("auth-remember").checked,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || t("auth.failed"));
    document.getElementById("auth-pass").value = "";
    await checkAuthAndBoot();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

function activateTab(tabId) {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tab === tabId);
  });
  document.querySelectorAll(".tab-panel").forEach((p) => {
    p.classList.toggle("active", p.id === tabId);
  });
  if (tabId === "tab-settings" && !state.llmModelsLoaded) {
    loadLlmModels({ refresh: false, preserveCurrentSelection: true });
  }
}

async function loadState({ preserveSettingsForm = false } = {}) {
  try {
    state.data = await api("/api/v1/state");
    if (state.data.auth && state.data.auth.csrf_token) {
      state.csrfToken = state.data.auth.csrf_token;
    }
    const serverLang = state.data.settings && state.data.settings.ui_language;
    if ((serverLang === "de" || serverLang === "en") && serverLang !== state.lang) {
      state.lang = serverLang;
      try { localStorage.setItem("stonkarr_lang", serverLang); } catch {}
      applyStaticI18n();
    }
    renderHeader();
    renderRunsList();
    if (state.journal?.symbol || state.journal?.model) await loadJournal();
    else {
      state.journalRequest++;
      state.journal = null;
      document.getElementById("journal-more").disabled = false;
      renderJournal();
    }
    renderStocks();
    if (preserveSettingsForm) {
      renderSecretBadges();
      renderOutbox();
    } else {
      renderSettings();
    }
    renderOps();
    if (state.data.active_run && state.data.active_run.running) {
      ensureRunWatcher(state.data.active_run);
    } else if (!state.runPollTimer) {
      renderActiveRunBanner(null);
    }
    if (!state.selectedRunId) {
      const requestedRun = Number(new URLSearchParams(window.location.search).get("run") || "0");
      if (requestedRun > 0) {
        activateTab("tab-today");
        await selectRun(requestedRun, { fallbackToFirst: true });
      } else if (state.data.runs.length > 0) {
        await selectRun(state.data.runs[0].id);
      }
    }
  } catch (err) {
    showToast(`${err.message}`, true);
  }
}

function renderHeader() {
  const d = state.data;
  const usage = d.today_usage || {};
  const gReq = (usage.gemini && usage.gemini.requests_count) || 0;
  const nReq = (usage.nvidia && usage.nvidia.requests_count) || 0;
  const aiReq = gReq + nReq;
  const eUnits = (usage.eodhd && usage.eodhd.units_used) || 0;
  const eCap = d.settings.eodhd_daily_units_cap || 20;
  const sched = d.scheduler || {};

  document.getElementById("env-badge").textContent = d.demo_mode ? "DEMO" : `v${d.version}`;
  document.getElementById("scheduler-subtitle").textContent = sched.enabled && !d.demo_mode
    ? t("hdr.next_run", { dt: fmtDateTime(sched.next_run_local), tz: sched.timezone })
    : t("hdr.paused");

  const logoutBtn = d.auth && d.auth.require_auth
    ? `<button id="btn-logout" class="btn btn-secondary btn-sm" type="button">${esc(t("auth.logout"))}</button>`
    : "";

  document.getElementById("header-usage").innerHTML = `
    <span class="pill">${esc(t("hdr.ai"))}: ${aiReq}</span>
    <span class="pill">EODHD: ${eUnits}/${eCap}</span>
    <span class="pill">${esc(t("hdr.stocks"))}: ${d.stocks.filter((s) => s.enabled).length}</span>
    ${logoutBtn}
  `;

  const lo = document.getElementById("btn-logout");
  if (lo) {
    lo.addEventListener("click", async () => {
      const headers = state.csrfToken ? { "X-CSRF-Token": state.csrfToken } : {};
      await fetch("/api/v1/auth/logout", { method: "POST", headers });
      location.reload();
    });
  }
}

// ---------------------------------------------------------------------------
// TAB 1: TODAY
// ---------------------------------------------------------------------------

function renderRunsList() {
  const runs = state.data.runs || [];
  const wrap = document.getElementById("runs-list");
  if (!runs.length) {
    wrap.innerHTML = `<p class="muted small">${esc(t("today.no_runs"))}</p>`;
    return;
  }
  wrap.innerHTML = runs.map((r) => {
    const active = r.id === state.selectedRunId ? " active" : "";
    const trig = r.trigger_source === "scheduled" ? '<span class="badge badge-ok">Auto</span>' : "";
    const mode = r.mode === "live" ? '<span class="badge badge-info">LIVE</span>' : '<span class="badge badge-muted">DEMO</span>';
    const ts = fmtDateTime(r.created_at);
    return `
      <button class="run-item${active}" data-run-id="${r.id}" type="button">
        <div class="run-item-top">
          <span>#${r.id} ${mode} ${trig}</span>
          ${statusBadge(r.status)}
        </div>
        <div class="muted small mono">${esc(ts)}</div>
        <div class="muted small">${r.stocks_count} ${esc(t("rep.stocks_unit"))} · ${r.evidence_count} ${esc(t("rep.evidence_unit"))}</div>
      </button>
    `;
  }).join("");

  wrap.querySelectorAll(".run-item").forEach((btn) => {
    btn.addEventListener("click", () => selectRun(Number(btn.dataset.runId)));
  });
}

async function selectRun(runId, { fallbackToFirst = false } = {}) {
  try {
    state.selectedRunId = runId;
    state.currentRun = await api(`/api/v1/runs/${runId}`);
    if (window.history && window.history.replaceState) {
      const targetUrl = new URL(window.location.href);
      targetUrl.searchParams.set("run", String(runId));
      window.history.replaceState(null, "", targetUrl.pathname + targetUrl.search);
    }
    renderRunsList();
    renderCurrentRun();
  } catch (err) {
    if (fallbackToFirst && state.data && state.data.runs && state.data.runs.length > 0) {
      showToast(t("toast.run_not_found", { id: runId }), true);
      await selectRun(state.data.runs[0].id, { fallbackToFirst: false });
      return;
    }
    showToast(`${err.message}`, true);
  }
}

function renderCurrentRun() {
  const run = state.currentRun;
  const emptyEl = document.getElementById("report-empty");
  const viewEl = document.getElementById("report-view");
  if (!run) {
    emptyEl.classList.remove("hidden");
    viewEl.classList.add("hidden");
    return;
  }
  emptyEl.classList.add("hidden");
  viewEl.classList.remove("hidden");

  const rep = run.report || {};
  const macro = run.macro || {};
  const diag = (run.evidence && run.evidence.diagnostics) || {};

  const fxUsd = macro.eur_fx && macro.eur_fx.USD ? `EUR/USD: ${macro.eur_fx.USD} (${fmtDate(macro.eur_fx_date)})` : "FX: n/a";
  const benchStr = Object.entries(macro.us_benchmarks || {}).map(([k, v]) => `${k} ${state.lang === "de" ? "5T" : "5D"}: ${v.return_5d_pct ?? "-"}%`).join(" · ");

  document.getElementById("report-header-card").innerHTML = `
    <div class="stock-card-header">
      <div>
        <h2>${esc(t("rep.report"))} #${run.id} ${run.mode === "live" ? '<span class="badge badge-info">LIVE</span>' : '<span class="badge badge-muted">DEMO</span>'} ${statusBadge(run.status)}</h2>
        <div class="muted small mono">${esc(fmtDateTime(run.created_at))} · ${esc(t("rep.model"))}: <code>${esc(run.model_used)}</code> · ${run.latency_ms} ms</div>
      </div>
      <div class="muted small" style="text-align:right">
        <div>Tokens: In ${run.input_tokens} · Out ${run.output_tokens} · Thinking ${run.thinking_tokens}</div>
        <div>${esc(t("rep.evidence"))}: ${run.evidence_count} · Paywall: ${Math.round((run.paywall_ratio || 0) * 100)} %</div>
      </div>
    </div>
    <div class="meta-strip">
      <span><strong>${esc(fxUsd)}</strong></span>
      ${benchStr ? `<span>Benchmarks: ${esc(benchStr)}</span>` : ""}
      <span>${esc(rep.mode_label || "Observation mode")}</span>
    </div>
    ${reportPerformance(run)}
    ${rep.error ? `<p class="badge badge-error">${esc(rep.error)}</p>` : `<p>${esc(rep.market_regime_summary || "")}</p>`}
  `;

  const risks = rep.risk_warnings || [];
  const opp = rep.daily_opportunity_priority;

  const riskHtml = risks.length
    ? `<div class="card highlight-risk"><h3>${esc(t("rep.risk_title"))} (${risks.length})</h3>${risks.map((w) => `<div class="mt-sm"><strong>${esc(w.symbol)}</strong> ${actionBadge(w.status)} <span class="badge badge-muted">${w.evidence_score}/10</span><div class="small">${esc(w.reason)}</div></div>`).join("")}</div>`
    : `<div class="card highlight-neutral"><h3>${esc(t("rep.risk_title"))}</h3><p class="muted small">${esc(t("rep.no_risk"))}</p></div>`;

  const oppHtml = opp
    ? `<div class="card highlight-opp"><h3>${esc(t("rep.opp_title"))}</h3><div><strong>${esc(opp.symbol)} (${esc(opp.name)})</strong> ${actionBadge(opp.action)} <span class="badge badge-ok">${opp.evidence_score}/10</span></div><p class="small mt-sm">${esc(opp.horizon_5d_summary)}</p><p class="muted small">${esc(opp.execution_note)}</p></div>`
    : `<div class="card highlight-neutral"><h3>${esc(t("rep.opp_title"))}</h3><p class="muted small"><strong>${esc(t("rep.no_opp"))}</strong></p></div>`;

  document.getElementById("report-highlights").innerHTML = riskHtml + oppHtml;

  const issues = rep.validation_issues || [];
  const valBox = document.getElementById("report-validation-box");
  if (issues.length) {
    valBox.classList.remove("hidden");
    valBox.innerHTML = `<h3>${esc(t("rep.val_title"))} (${issues.length})</h3><ul class="small">${issues.map((i) => `<li><strong>[${esc(i.code)}] ${esc(i.symbol)}:</strong> ${esc(i.message)}</li>`).join("")}</ul>`;
  } else {
    valBox.classList.add("hidden");
  }

  const fb = run.feedback;
  document.getElementById("fb-verdict").value = fb ? fb.verdict : "teilweise";
  document.getElementById("fb-rating").value = fb ? String(fb.rating) : "4";
  document.getElementById("fb-sources").checked = fb ? Boolean(fb.sources_relevant) : true;
  document.getElementById("fb-horizons").checked = fb ? Boolean(fb.horizons_distinct) : true;
  document.getElementById("fb-magnitude").checked = fb ? Boolean(fb.magnitude_realistic) : true;
  document.getElementById("fb-nohallu").checked = fb ? Boolean(fb.no_hallucinations) : true;
  document.getElementById("fb-notes").value = fb ? fb.notes : "";
  document.getElementById("fb-saved-hint").textContent = fb ? t("fb.saved", { dt: fmtDateTime(fb.updated_at) }) : "";

  const stocks = rep.stocks || [];
  const d1 = state.lang === "de" ? "1T" : "1D";
  const d5 = state.lang === "de" ? "5T" : "5D";
  const d20 = state.lang === "de" ? "20T" : "20D";
  document.getElementById("report-stocks").innerHTML = stocks.length
    ? stocks.map((st) => {
        const p = st.price_data || {};
        const priceLine = p.status === "ok"
          ? `${esc(p.feed || p.provider)}: ${p.latest_close} ${esc(p.currency || "")} (${esc(fmtDate(p.latest_date))}) · ${d1}: ${p.return_1d_pct ?? "-"}% · ${d5}: ${p.return_5d_pct ?? "-"}% · ${d20}: ${p.return_20d_pct ?? "-"}%`
          : `${esc(t("rep.price_missing"))}: ${esc(p.reason || "-")}`;
        const b = st.evidence_score_breakdown || {};
        const h5 = st.horizon_5d || {};
        const h20 = st.horizon_20d || {};
        const sc = st.scenarios || {};
        return `
          <div class="card">
            <div class="stock-card-header">
              <div>
                <strong>${esc(st.symbol)} – ${esc(st.name)}</strong>
                ${st.is_portfolio_holding ? `<span class="badge badge-info">${esc(t("rep.holding"))}</span>` : `<span class="badge badge-muted">${esc(t("rep.watchlist"))}</span>`}
                ${actionBadge(st.status)}
                <div class="muted small mt-sm">${priceLine}</div>
                ${st.reference_quote ? `<div class="small mt-sm">${esc(t("journal.quote"))} <strong>${esc(st.reference_quote.price)} ${esc(p.currency)}</strong> · ${esc(fmtDateTime(st.reference_quote.at))} · ${esc(quoteFeed(st.reference_quote.feed))}</div>` : ""}
              </div>
              <div class="score-box">
                <div class="score-big">${st.evidence_score}/10 <span class="small muted">${esc(t("rep.score_label"))}</span></div>
                <div class="muted small">Rel ${b.event_reliability ?? 0}/2 · Econ ${b.economic_link_and_magnitude ?? 0}/2 · Nov ${b.novelty_vs_expectations ?? 0}/2 · Price ${b.price_basis_usable ?? 0}/2</div>
              </div>
            </div>
            <div class="small">
              <ul>${(st.observed_facts || []).map((f) => `<li>${esc(f)}</li>`).join("") || `<li>${esc(t("rep.no_facts"))}</li>`}</ul>
              <p><strong>${esc(t("rep.magnitude"))}:</strong> ${esc(st.magnitude_vs_company_size || "-")}</p>
            </div>
            <div class="horizon-grid">
              <div class="horizon-box">
                <h4>${esc(t("rep.h5_title"))} ${statusBadge(h5.direction)}</h4>
                ${reportOutcome(run, st.symbol, 5)}
                <div class="small"><strong>${esc(t("rep.catalyst"))}:</strong> ${esc(h5.catalyst_summary || "-")}</div>
                <div class="small mt-sm">${esc(h5.thesis || "-")}</div>
                <div class="muted small mt-sm"><strong>${esc(t("rep.priced_in"))}</strong> ${esc(h5.priced_in_assessment || "-")}</div>
              </div>
              <div class="horizon-box">
                <h4>${esc(t("rep.h20_title"))} ${statusBadge(h20.direction)}</h4>
                ${reportOutcome(run, st.symbol, 20)}
                <div class="small"><strong>${esc(t("rep.driver"))}:</strong> ${esc(h20.catalyst_summary || "-")}</div>
                <div class="small mt-sm">${esc(h20.thesis || "-")}</div>
                <div class="muted small mt-sm"><strong>${esc(t("rep.context"))}:</strong> ${esc(h20.priced_in_assessment || "-")}</div>
              </div>
            </div>
            <div class="small">
              <div><strong>${esc(t("rep.counter"))}:</strong> ${esc(st.strongest_counterargument || "-")}</div>
              <div class="mt-sm"><strong>${esc(t("rep.invalidation"))}:</strong> ${esc(st.invalidation_condition || "-")}</div>
              <div class="mt-sm muted"><strong>${esc(t("rep.scenarios"))}:</strong> Bull: ${esc(sc.bull || "-")} | Base: ${esc(sc.base || "-")} | Bear: ${esc(sc.bear || "-")}</div>
              ${(st.issues || []).length ? `<div class="mt-sm"><span class="badge badge-warn">${esc(t("rep.rule_note"))}</span> ${esc(st.issues.join(" | "))}</div>` : ""}
            </div>
            <div class="evidence-pills">
              ${(st.cited_evidence || []).map((ev) => `
                <a class="ev-link" href="${safeUrl(ev.url)}" target="_blank" rel="noopener noreferrer">
                  <strong>${esc(ev.evidence_id)}</strong> ${esc(ev.source_name)}: ${esc(ev.title.slice(0, 70))}
                  ${ev.likely_paywall ? '<span class="badge badge-warn">Paywall</span>' : ""}
                </a>
              `).join("") || `<span class="muted small">${esc(t("rep.no_cited"))}</span>`}
            </div>
          </div>
        `;
      }).join("")
    : `<div class="card muted">${esc(t("rep.no_stocks"))}</div>`;

  const ideas = rep.new_ideas || [];
  document.getElementById("report-ideas").innerHTML = ideas.length
    ? ideas.map((idea) => `
      <div class="card">
        <strong>${esc(idea.company_name)}</strong> ${idea.ticker_hint ? `<code>${esc(idea.ticker_hint)}</code>` : ""}
        <p class="small mt-sm">${esc(idea.why_affected)}</p>
        <div class="small"><strong>${d5}:</strong> ${esc(idea.horizon_5d_view)} · <strong>${d20}:</strong> ${esc(idea.horizon_20d_view)}</div>
        <div class="muted small mt-sm"><strong>${esc(t("rep.risk"))}:</strong> ${esc(idea.key_risk)}</div>
      </div>
    `).join("")
    : `<div class="card muted small">${esc(t("rep.no_ideas"))}</div>`;

  const failed = diag.failed_sources || [];
  document.getElementById("report-diagnostics").innerHTML = `
    <div class="meta-strip">
      <span>${esc(t("rep.evidence"))}: ${diag.total_evidence ?? 0}</span>
      <span>${esc(t("rep.dups"))}: ${diag.duplicates_collapsed ?? 0}</span>
      <span>Headline-only: ${Math.round((diag.headline_only_ratio || 0) * 100)} %</span>
      <span>${esc(t("rep.failed_sources"))}: ${failed.length}</span>
    </div>
    ${failed.length ? `<div class="small"><strong>${esc(t("rep.failed_label"))}:</strong> ${failed.map((f) => `${esc(f.source)} (${esc(f.error)})`).join(", ")}</div>` : ""}
  `;
  const allEv = (run.evidence && run.evidence.evidence) || [];
  document.getElementById("report-evidence-list").innerHTML = `
    <table>
      <thead><tr><th>ID</th><th>${esc(t("rep.th_ref"))}</th><th>${esc(t("rep.th_src"))}</th><th>${esc(t("rep.th_title"))}</th></tr></thead>
      <tbody>${allEv.map((e) => `<tr><td><code>${esc(e.evidence_id)}</code></td><td>${esc(e.related_symbol)}</td><td>${esc(e.source_name)}</td><td><a href="${safeUrl(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a></td></tr>`).join("")}</tbody>
    </table>
  `;
  document.getElementById("report-prompt-preview").textContent = run.raw_prompt_preview || "";
}

// ---------------------------------------------------------------------------
// TAB 2: FORECAST JOURNAL
// ---------------------------------------------------------------------------

function quoteFeed(feed) {
  if (!feed || feed === "EOD") return t("journal.eod");
  return feed.replace("delayed", t("journal.delayed"));
}

function journalPercent(value, signed = true) {
  if (!Number.isFinite(value)) return "—";
  const formatted = new Intl.NumberFormat(state.lang, {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
    signDisplay: signed ? "exceptZero" : "never",
  }).format(value);
  const color = signed && value ? (value > 0 ? "up" : "down") : "";
  return `<span class="journal-value ${color}">${formatted} %</span>`;
}

function forecastResult(f) {
  if (!f) return "";
  if (!f.reference_price) return esc(t("journal.no_price"));
  if (f.outcome_return_pct == null) {
    if (f.run_mode === "demo") return "Demo";
    return esc(t(f.reference_symbol ? "journal.pending" : "journal.no_series"));
  }
  let label = "";
  if (f.legacy_outcome) label = `<span class="badge badge-muted">${esc(t("journal.legacy"))}</span>`;
  else if (f.outcome_hit != null) {
    label = `<span class="badge ${f.outcome_hit ? "badge-ok" : "badge-error"}">${esc(t(f.outcome_hit ? "journal.hit" : "journal.miss"))}</span>`;
  }
  const basis = f.adjusted_reference_price;
  const adjustment = basis && Math.abs(basis - f.reference_price) > 0.00005
    ? `<div class="muted small">${esc(t("journal.adjusted"))} ${esc(basis)}</div>` : "";
  return `${journalPercent(f.outcome_return_pct)} ${label}
    <div class="muted small">${esc(f.outcome_price)} ${esc(f.reference_currency)} · ${esc(fmtDate(f.outcome_date))}</div>${adjustment}`;
}

function reportOutcome(run, symbol, horizon) {
  if (run.mode !== "live") return "";
  const f = (run.forecasts || []).find((item) => item.symbol === symbol && item.horizon_days === horizon);
  if (!f) return "";
  return `<div class="journal-result small">${forecastResult(f)}
    ${f.strategy_return_pct == null ? "" : `<div>${esc(t("journal.strategy"))} <strong>${journalPercent(f.strategy_return_pct)}</strong></div>`}
  </div>`;
}

function reportPerformance(run) {
  if (run.mode !== "live" || run.status !== "ok") return "";
  return `<div class="meta-strip">
    <strong>${esc(t("journal.strategy"))}</strong>
    ${[5, 20].map((days) => {
      const metrics = run.forecast_stats?.[`h${days}d`] || {};
      const label = days + (state.lang === "de" ? "T" : "D");
      if (!metrics.strategy_count) return `<span>${label} · —</span>`;
      return `<span>${label} · ${metrics.complete_runs ? journalPercent(metrics.strategy_return_pct) : esc(t("journal.pending"))}
        (${esc(t("journal.hold"))} ${journalPercent(metrics.benchmark_return_pct)})</span>`;
    }).join("")}
  </div>`;
}

async function loadJournal(append = false) {
  const symbol = document.getElementById("journal-symbol").value;
  const model = document.getElementById("journal-model").value;
  const params = new URLSearchParams({ symbol, model });
  const previous = state.journal || state.data;
  if (append && previous.forecasts.length) {
    params.set("before", previous.forecasts[previous.forecasts.length - 1].id);
  }
  const requestId = ++state.journalRequest;
  const button = document.getElementById("journal-more");
  button.disabled = true;
  try {
    const page = await api(`/api/v1/forecasts?${params}`);
    if (requestId !== state.journalRequest) return;
    if (append) page.forecasts = previous.forecasts.concat(page.forecasts);
    state.journal = { ...page, symbol, model };
    renderJournal();
  } catch (err) {
    if (requestId !== state.journalRequest) return;
    document.getElementById("journal-symbol").value = state.journal?.symbol || "";
    document.getElementById("journal-model").value = state.journal?.model || "";
    showToast(err.message, true);
  } finally {
    if (requestId === state.journalRequest) button.disabled = false;
  }
}

function renderJournal() {
  const data = state.journal || state.data;
  const symbols = state.data.forecast_symbols || [];
  const selector = document.getElementById("journal-symbol");
  selector.innerHTML = `<option value="">${esc(t("journal.all"))}</option>` +
    symbols.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
  selector.value = data.symbol || "";
  const models = document.getElementById("journal-model");
  models.innerHTML = `<option value="">${esc(t("journal.models"))}</option>` +
    (state.data.forecast_models || []).map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
  models.value = data.model || "";
  document.getElementById("journal-stats-cards").innerHTML = [5, 20].map((days) => {
    const stats = data.forecast_stats[`h${days}d`];
    return `<div class="card">
      <h3>${esc(t(`journal.h${days}_title`))}${data.symbol ? ` · ${esc(data.symbol)}` : ""}</h3>
      <div class="journal-metrics small">
        <div>${esc(t("journal.hit_rate"))}<strong>${journalPercent(stats.hit_rate_pct, false)}</strong></div>
        <div>${esc(t("journal.strategy"))}<strong>${journalPercent(stats.strategy_return_pct)}</strong></div>
        <div>${esc(t("journal.hold"))}<strong>${journalPercent(stats.benchmark_return_pct)}</strong></div>
      </div>
      <div class="muted small">${esc(t("journal.sample", {
        done: stats.evaluated_count, total: stats.total_live_forecasts,
        directions: stats.directional_evaluated_count, runs: stats.complete_runs,
      }))}</div>
    </div>`;
  }).join("");

  const rows = data.forecasts || [];
  const dUnit = state.lang === "de" ? "T" : "D";
  const headers = ["briefing", "th_stock", "th_horizon", "th_ref", "th_out", "strategy"];
  document.getElementById("journal-more").classList.toggle("hidden", !data.more);
  document.getElementById("journal-table-wrap").innerHTML = rows.length
    ? `<table>
        <thead><tr>${headers.map((h) => `<th scope="col">${esc(t(`journal.${h}`))}</th>`).join("")}</tr></thead>
        <tbody>${rows.map((f) => `
          <tr>
            <td><a href="?run=${Number(f.run_id)}">#${Number(f.run_id)} · ${esc(fmtDateTime(f.created_at))}</a>
              <div class="muted small">${esc(f.model_used)}</div></td>
            <td><strong>${esc(f.symbol)}</strong> ${actionBadge(f.status)}
              <div class="muted small">${esc(f.evidence_score)}/10</div></td>
            <td><details><summary>${Number(f.horizon_days)}${dUnit} ${statusBadge(f.direction)}</summary>
              <div class="small mt-sm">${esc(f.catalyst_summary || "—")}</div></details></td>
            <td>${esc(f.reference_price ?? "—")} ${esc(f.reference_currency)}
              <div class="muted small">${esc(fmtDateTime(f.quote_at || f.reference_date))}</div>
              ${f.reference_price ? `<div class="muted small">${esc(quoteFeed(f.quote_feed))}</div>` : ""}</td>
            <td>${forecastResult(f)}</td>
            <td><strong>${journalPercent(f.strategy_return_pct)}</strong>
              ${f.exposure_pct === 0 ? `<div class="muted small">${esc(t("journal.cash"))}</div>` : ""}</td>
          </tr>`).join("")}</tbody>
      </table>`
    : `<p class="muted small">${esc(t("journal.empty"))}</p>`;
}

document.getElementById("journal-symbol").addEventListener("change", () => loadJournal());
document.getElementById("journal-model").addEventListener("change", () => loadJournal());
document.getElementById("journal-more").addEventListener("click", () => loadJournal(true));

// ---------------------------------------------------------------------------
// TAB 3: PORTFOLIO & STOCKS
// ---------------------------------------------------------------------------

function renderStocks() {
  const d = state.data;
  const proj = d.eodhd_projection || {};
  const cap = proj.daily_cap || 20;
  const estimated = proj.estimated_units_eod_and_snapshots_with_3_ideas || 0;
  const pct = Math.min(100, Math.round((estimated / cap) * 100));
  const cls = estimated > cap ? "over" : (pct >= 80 ? "warn" : "");

  document.getElementById("stocks-budget-card").innerHTML = `
    <div class="eyebrow">${esc(t("stocks.budget_eyebrow"))}</div>
    <h3>${esc(t("stocks.budget_title"))}</h3>
    <div class="small">
      <strong>${proj.enabled_total_stocks || 0} ${esc(t("stocks.budget_active"))}</strong> (${proj.enabled_us_stocks || 0} ${esc(t("stocks.budget_via_alpaca"))} · ${proj.enabled_non_us_stocks || 0} ${esc(t("stocks.budget_via_eodhd"))}) ·
      ${esc(t("stocks.budget_fx"))}
    </div>
    <div class="budget-bar-bg"><div class="budget-bar-fill ${cls}" style="width:${pct}%"></div></div>
    <div class="muted small mono">${esc(t("stocks.budget_need"))}: <strong>${estimated} / ${cap} ${esc(t("stocks.budget_units"))}</strong></div>
  `;

  document.getElementById("import-dir-path").textContent = d.import_dir || "/import";
  const trOn = d.settings && d.settings.tr_import_enabled !== false && !d.demo_mode;
  document.getElementById("import-status-badge").textContent = trOn ? t("import.active") : t("import.paused");
  const history = d.import_history || [];
  document.getElementById("import-history-wrap").innerHTML = history.length
    ? `<div class="small muted">${esc(t("import.last"))} (<span class="mono">${esc(fmtDateTime(history[0].created_at))}</span>): ${statusBadge(history[0].status)} ${esc(history[0].summary)} ${history[0].error_message ? `<span class="badge badge-error">${esc(history[0].error_message)}</span>` : ""}</div>`
    : `<div class="small muted">${esc(t("import.none"))}</div>`;

  document.getElementById("stocks-table-wrap").innerHTML = `
    <table>
      <thead><tr><th>${esc(t("stocks.th_active"))}</th><th>${esc(t("stocks.th_stock"))}</th><th>${esc(t("stocks.th_mapping"))}</th><th>${esc(t("stocks.th_action"))}</th></tr></thead>
      <tbody>
        ${(d.stocks || []).map((st) => `
          <tr>
            <td><input type="checkbox" class="toggle-stock" data-id="${st.id}" ${st.enabled ? "checked" : ""} /></td>
            <td>
              <strong>${esc(st.symbol)}</strong> – ${esc(st.name)}
              ${st.is_portfolio_holding ? `<span class="badge badge-info">${esc(t("rep.holding"))}</span>` : `<span class="badge badge-muted">${esc(t("rep.watchlist"))}</span>`}
              <div class="muted small">${esc(st.sector || "-")}</div>
            </td>
            <td class="small">
              ${st.alpaca_symbol ? `<span class="badge badge-ok">Alpaca: ${esc(st.alpaca_symbol)}</span>` : `<span class="badge badge-muted">EODHD: ${esc(st.eodhd_symbol || "-")}</span>`}
              ${st.sec_cik ? `<span class="badge badge-info">SEC</span>` : ""}
              <span class="muted">News: <code>${esc(st.gdelt_query || "-")}</code></span>
            </td>
            <td>
              <div class="action-group">
                <button class="btn btn-secondary btn-sm edit-stock" data-id="${st.id}" type="button">${esc(t("stocks.btn_edit"))}</button>
                <button class="btn btn-danger btn-sm del-stock" data-id="${st.id}" type="button">${esc(t("stocks.btn_delete"))}</button>
              </div>
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;

  document.querySelectorAll(".toggle-stock").forEach((cb) => {
    cb.addEventListener("change", async () => {
      await api(`/api/v1/stocks/${cb.dataset.id}/toggle`, { method: "POST", body: JSON.stringify({ enabled: cb.checked }) });
      await loadState();
    });
  });

  document.querySelectorAll(".edit-stock").forEach((btn) => {
    btn.addEventListener("click", () => {
      const st = (state.data.stocks || []).find((x) => String(x.id) === String(btn.dataset.id));
      if (!st) return;
      document.getElementById("st-edit-id").value = String(st.id);
      document.getElementById("st-symbol").value = st.symbol || "";
      document.getElementById("st-name").value = st.name || "";
      document.getElementById("st-isin").value = st.isin || "";
      document.getElementById("st-market").value = st.market || "";
      document.getElementById("st-alpaca").value = st.alpaca_symbol || "";
      document.getElementById("st-eodhd").value = st.eodhd_symbol || "";
      document.getElementById("st-sector").value = st.sector || "";
      document.getElementById("st-cik").value = st.sec_cik || "";
      document.getElementById("st-gdelt").value = st.gdelt_query || "";
      document.getElementById("st-ir").value = st.ir_feed_url || "";
      document.getElementById("st-mcap").value = st.market_cap_note || "";
      document.getElementById("st-rev").value = st.revenue_note || "";
      document.getElementById("st-earnings").value = st.next_earnings_date || "";
      document.getElementById("st-summary").value = st.business_summary || "";
      document.getElementById("st-holding").checked = Boolean(st.is_portfolio_holding);
      document.getElementById("stock-form-title").textContent = t("stocks.edit_title", { sym: st.symbol, name: st.name });
      document.getElementById("st-submit-btn").textContent = t("stocks.btn_save_edit");
      document.getElementById("st-cancel-btn").classList.remove("hidden");
      document.getElementById("stock-advanced-details").open = false;
      const details = document.getElementById("stock-editor-details");
      details.open = true;
      details.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });

  document.querySelectorAll(".del-stock").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/v1/stocks/${btn.dataset.id}`, { method: "DELETE" });
      await loadState();
      showToast(t("toast.stock_deleted"));
    });
  });

  document.getElementById("sources-table-wrap").innerHTML = `
    <table>
      <thead><tr><th>${esc(t("stocks.th_active"))}</th><th>${esc(t("sources.th_source"))}</th><th>URL</th><th></th></tr></thead>
      <tbody>
        ${(d.sources || []).map((s) => `
          <tr>
            <td><input type="checkbox" class="toggle-src" data-id="${s.id}" ${s.enabled ? "checked" : ""} /></td>
            <td><strong>${esc(s.name)}</strong></td>
            <td class="small"><code>${esc(s.url)}</code></td>
            <td><button class="btn btn-danger btn-sm del-src" data-id="${s.id}" type="button">${esc(t("stocks.btn_delete"))}</button></td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;

  document.querySelectorAll(".toggle-src").forEach((cb) => {
    cb.addEventListener("change", async () => {
      await api(`/api/v1/sources/${cb.dataset.id}/toggle`, { method: "POST", body: JSON.stringify({ enabled: cb.checked }) });
      await loadState();
    });
  });
  document.querySelectorAll(".del-src").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/v1/sources/${btn.dataset.id}`, { method: "DELETE" });
      await loadState();
    });
  });
}

// ---------------------------------------------------------------------------
// TAB 4: SETTINGS & PUSH
// ---------------------------------------------------------------------------

const FALLBACK_MODELS_BY_PROVIDER = {
  gemini: [
    { id: "gemini-helium", label: "Gemini Helium (gemini-helium)" },
    { id: "gemini-4-hydrogen", label: "Gemini Hydrogen (gemini-4-hydrogen)" },
    { id: "gemini-4-neon", label: "Gemini Neon (gemini-4-neon)" },
    { id: "gemini-4-carbon", label: "Gemini Carbon (gemini-4-carbon)" },
    { id: "gemini-3.8-flash", label: "Gemini 3.8 Flash (gemini-3.8-flash)" },
    { id: "gemini-3.5-flash-lite", label: "Gemini 3.5 Flash-Lite (gemini-3.5-flash-lite)" },
  ],
  nvidia: [
    { id: "nvidia/nemotron-3-ultra-550b-a55b", label: "nvidia/nemotron-3-ultra-550b-a55b" },
    { id: "deepseek-ai/deepseek-v4.1-flash", label: "deepseek-ai/deepseek-v4.1-flash" },
    { id: "moonshotai/kimi-k3", label: "moonshotai/kimi-k3" },
    { id: "z-ai/glm-5.3", label: "z-ai/glm-5.3" },
  ],
};

function getProviderModelCatalog(provider) {
  const entry = state.llmModels && state.llmModels[provider];
  if (entry && Array.isArray(entry.models) && (entry.live || entry.models.length > 0)) {
    return entry;
  }
  return { ok: false, live: false, models: FALLBACK_MODELS_BY_PROVIDER[provider] || [], error: "" };
}

function getSelectedModelValue(selectId, customId) {
  const sel = document.getElementById(selectId);
  const custom = document.getElementById(customId);
  if (!sel || sel.disabled) return "";
  if (sel.value === "__custom__") return (custom && custom.value ? custom.value.trim() : "");
  return (sel.value || "").trim();
}

function toggleCustomModelInput(selectId, customId) {
  const sel = document.getElementById(selectId);
  const custom = document.getElementById(customId);
  if (!sel || !custom) return;
  const isCustom = !sel.disabled && sel.value === "__custom__";
  custom.classList.toggle("hidden", !isCustom);
}

function populateModelSelect(selectId, customId, provider, preferredModel = "") {
  const sel = document.getElementById(selectId);
  const custom = document.getElementById(customId);
  if (!sel) return;

  if (!provider || provider === "none") {
    sel.innerHTML = `<option value="">—</option>`;
    sel.disabled = true;
    if (custom) custom.classList.add("hidden");
    return;
  }

  sel.disabled = false;
  const catalog = getProviderModelCatalog(provider);
  const models = catalog.models || [];
  const pref = (preferredModel || "").trim();
  const hasPref = pref && models.some((m) => m.id === pref);

  const opts = [];
  if (pref && !hasPref) {
    const note = catalog.live ? t("settings.model_not_in_api") : t("settings.model_saved");
    opts.push(`<option value="${esc(pref)}">${esc(pref)} (${esc(note)})</option>`);
  }
  for (const m of models) {
    opts.push(`<option value="${esc(m.id)}">${esc(m.label || m.id)}</option>`);
  }
  opts.push(`<option value="__custom__">${esc(t("settings.model_custom"))}</option>`);

  sel.innerHTML = opts.join("");
  if (pref) {
    sel.value = pref;
  } else if (models.length > 0) {
    sel.value = models[0].id;
  }
  toggleCustomModelInput(selectId, customId);
}

function renderAiModelsStatus() {
  const el = document.getElementById("ai-models-status");
  if (!el) return;
  const g = state.llmModels.gemini || {};
  const n = state.llmModels.nvidia || {};
  const parts = [];
  if (g.live) parts.push(`Gemini: ${g.models.length}`);
  else if (g.error) parts.push(`Gemini: ${t(state.data.secrets.gemini_api_key.configured ? "settings.models_failed" : "settings.models_no_key")}`);
  if (n.live) parts.push(`NVIDIA NIM: ${n.models.length}`);
  else if (n.error) parts.push(`NVIDIA NIM: ${t(state.data.secrets.nvidia_api_key.configured ? "settings.models_failed" : "settings.models_no_key")}`);
  el.textContent = parts.length ? `${t("settings.models_live")} · ${parts.join(" · ")}` : "";
}

function syncAiModelInputs({ onProviderChange = false } = {}) {
  const s = (state.data && state.data.settings) || {};
  const pProv = document.getElementById("set-primary-provider").value;
  const fProv = document.getElementById("set-fallback-provider").value;
  const fbBtn = document.getElementById("btn-test-fallback");

  let curPrimary = getSelectedModelValue("set-model", "set-model-custom");
  let curFallback = getSelectedModelValue("set-fallback-model", "set-fallback-model-custom");

  if (onProviderChange) {
    const pCatalog = getProviderModelCatalog(pProv).models || [];
    const pInCatalog = curPrimary && pCatalog.some((m) => m.id === curPrimary);
    if (!pInCatalog) {
      const savedForP = pProv === "nvidia" ? s.nvidia_model : s.gemini_model;
      curPrimary = (savedForP && pCatalog.some((m) => m.id === savedForP))
        ? savedForP
        : (pCatalog[0] ? pCatalog[0].id : savedForP || "");
    }
    if (fProv !== "none") {
      const fCatalog = getProviderModelCatalog(fProv).models || [];
      const fInCatalog = curFallback && fCatalog.some((m) => m.id === curFallback);
      if (!fInCatalog) {
        const savedForF = fProv === "nvidia"
          ? s.nvidia_model
          : (pProv === "nvidia" ? s.gemini_model : (s.gemini_fallback_model || s.gemini_model));
        curFallback = (savedForF && fCatalog.some((m) => m.id === savedForF))
          ? savedForF
          : (fCatalog[0] ? fCatalog[0].id : savedForF || "");
      }
    }
  }

  populateModelSelect("set-model", "set-model-custom", pProv, curPrimary);
  populateModelSelect("set-fallback-model", "set-fallback-model-custom", fProv, fProv === "none" ? "" : curFallback);
  if (fbBtn) fbBtn.disabled = fProv === "none";
  renderAiModelsStatus();
}

async function loadLlmModels({ refresh = false, preserveCurrentSelection = true } = {}) {
  const statusEl = document.getElementById("ai-models-status");
  const refreshBtn = document.getElementById("btn-refresh-models");
  const prevPProv = document.getElementById("set-primary-provider")?.value || "gemini";
  const prevFProv = document.getElementById("set-fallback-provider")?.value || "none";
  const prevPModel = preserveCurrentSelection ? getSelectedModelValue("set-model", "set-model-custom") : "";
  const prevFModel = preserveCurrentSelection ? getSelectedModelValue("set-fallback-model", "set-fallback-model-custom") : "";

  if (statusEl) statusEl.textContent = t("settings.models_loading");
  if (refreshBtn) refreshBtn.disabled = true;

  try {
    const qs = new URLSearchParams();
    if (refresh) qs.set("refresh", "1");
    const res = await api(`/api/v1/llm/models?${qs.toString()}`);
    if (res.gemini) state.llmModels.gemini = res.gemini;
    if (res.nvidia) state.llmModels.nvidia = res.nvidia;
    state.llmModelsLoaded = true;

    const s = (state.data && state.data.settings) || {};
    const pModel = prevPModel || s.llm_primary_model || (prevPProv === "nvidia" ? s.nvidia_model : s.gemini_model) || "";
    const fModel = prevFProv === "none" ? "" : (prevFModel || s.llm_fallback_model || (prevFProv === "nvidia" ? s.nvidia_model : s.gemini_fallback_model) || "");
    populateModelSelect("set-model", "set-model-custom", prevPProv, pModel);
    populateModelSelect("set-fallback-model", "set-fallback-model-custom", prevFProv, fModel);
    renderAiModelsStatus();
    if (refresh) showToast(t("toast.models_refreshed"));
  } catch (err) {
    renderAiModelsStatus();
    if (refresh) showToast(`${err.message}`, true);
  } finally {
    if (refreshBtn) refreshBtn.disabled = false;
  }
}

function renderSecretBadges() {
  const d = state.data;
  if (!d) return;
  for (const [key, info] of Object.entries(d.secrets || {})) {
    const el = document.getElementById(`status-${key}`);
    if (!el) continue;
    el.className = info.configured ? "badge badge-ok" : "badge badge-muted";
    el.textContent = info.configured ? `${t("secrets.saved")} (${info.masked})` : t("secrets.not_set");
  }
}

function renderOutbox() {
  const d = state.data;
  if (!d) return;
  const outbox = d.notifications || [];
  document.getElementById("outbox-table-wrap").innerHTML = outbox.length
    ? `
      <table>
        <thead><tr><th>${esc(t("outbox.th_time"))}</th><th>${esc(t("outbox.th_channel"))}</th><th>${esc(t("outbox.th_status"))}</th><th>${esc(t("outbox.th_msg"))}</th></tr></thead>
        <tbody>
          ${outbox.map((n) => `<tr><td class="small mono">${esc(fmtDateTime(n.created_at))}</td><td><code>${esc(n.channel)}</code></td><td>${statusBadge(n.status)}</td><td class="small">${esc(n.message_preview)} ${n.error_message ? `<span class="badge badge-error">${esc(n.error_message)}</span>` : ""}</td></tr>`).join("")}
        </tbody>
      </table>
    `
    : `<p class="muted small">${esc(t("outbox.empty"))}</p>`;
}

function renderSettings() {
  const d = state.data;
  const s = d.settings || {};

  renderSecretBadges();

  document.getElementById("set-sched-enabled").checked = Boolean(s.scheduler_enabled);
  document.getElementById("set-preset").value = s.schedule_preset || "europe_close";
  document.getElementById("set-tz").value = s.schedule_timezone || "Europe/Berlin";
  document.getElementById("set-time").value = s.schedule_time_hhmm || "17:15";

  const pProv = s.llm_primary_provider || "gemini";
  const fProv = s.llm_fallback_provider || "gemini";
  document.getElementById("set-primary-provider").value = pProv;
  document.getElementById("set-fallback-provider").value = fProv;
  document.getElementById("set-nvidia-base-url").value = s.nvidia_base_url || "https://integrate.api.nvidia.com/v1";

  const pModel = s.llm_primary_model || (pProv === "nvidia" ? (s.nvidia_model || "nvidia/nemotron-3-ultra-550b-a55b") : (s.gemini_model || "gemini-helium"));
  const fModel = fProv === "none"
    ? ""
    : (s.llm_fallback_model || (fProv === "nvidia" ? (s.nvidia_model || "nvidia/nemotron-3-ultra-550b-a55b") : (s.gemini_fallback_model || "gemini-4-hydrogen")));
  populateModelSelect("set-model", "set-model-custom", pProv, pModel);
  populateModelSelect("set-fallback-model", "set-fallback-model-custom", fProv, fModel);
  document.getElementById("btn-test-fallback").disabled = fProv === "none";
  renderAiModelsStatus();

  document.getElementById("set-thinking").value = s.gemini_thinking_level || "HIGH";
  document.getElementById("set-llm-timeout").value = s.llm_timeout_minutes || 20;
  document.getElementById("set-evidence-count").value = s.max_evidence_per_stock || 8;
  document.getElementById("set-eodhd-cap").value = s.eodhd_daily_units_cap || 20;
  document.getElementById("set-notify-enabled").checked = Boolean(s.notifications_enabled);
  document.getElementById("set-notify-mode").value = s.notify_mode || "daily_digest";
  document.getElementById("set-pushover-device").value = s.pushover_device || "";
  document.getElementById("set-pushover-priority").value = String(s.pushover_priority ?? 0);
  document.getElementById("set-pushover-high-action").checked = s.pushover_high_priority_on_action !== false;
  const extInput = document.getElementById("set-external-base-url");
  extInput.value = s.external_base_url || "";
  extInput.placeholder = d.external_base_url || window.location.origin;
  document.getElementById("set-tr-import-enabled").checked = s.tr_import_enabled !== false;
  document.getElementById("set-tr-disable-sold").checked = s.tr_import_disable_sold !== false;
  document.getElementById("set-tr-include-funds").checked = Boolean(s.tr_import_include_funds);

  renderOutbox();
}

// ---------------------------------------------------------------------------
// TAB 5: SYSTEM & BACKUPS
// ---------------------------------------------------------------------------

function renderOps() {
  const d = state.data;
  const sched = d.scheduler || {};
  document.getElementById("ops-status-cards").innerHTML = `
    <div class="card">
      <div class="eyebrow">${esc(t("ops.sys_eyebrow"))}</div>
      <h3>${esc(t("ops.container_title"))}</h3>
      <div class="small">Version: <strong>v${esc(d.version)}</strong> · Build: <code>${esc(d.build_sha)}</code> · DB-Schema: <strong>v${d.schema_version}</strong></div>
      <div class="small mt-sm">${esc(t("ops.env"))}: <code>${esc(d.app_env)}</code> · ${esc(t("ops.auth_active"))}: <strong>${d.auth && d.auth.require_auth ? esc(t("ops.yes")) : esc(t("ops.no_local"))}</strong> · Import: <code>${esc(d.import_dir || "/import")}</code></div>
    </div>
    <div class="card">
      <div class="eyebrow">${esc(t("ops.auto_eyebrow"))}</div>
      <h3>${esc(t("ops.sched_title"))}</h3>
      <div class="small">${esc(t("ops.bg_sched"))}: ${sched.running ? `<span class="badge badge-ok">${esc(t("ops.running"))}</span>` : `<span class="badge badge-warn">${esc(t("ops.stopped"))}</span>`} · ${esc(t("ops.next_run"))}: <strong class="mono">${esc(fmtDateTime(sched.next_run_local))}</strong></div>
      <div class="small mt-sm">${esc(t("ops.last_backup"))}: <strong class="mono">${esc(sched.last_backup_date ? fmtDate(sched.last_backup_date) : t("ops.next_tick"))}</strong> ${sched.last_error ? `<span class="badge badge-error">${esc(sched.last_error)}</span>` : ""}</div>
    </div>
  `;

  const checks = d.provider_checks || [];
  document.getElementById("ops-providers-table").innerHTML = checks.length
    ? `
      <table>
        <thead><tr><th>${esc(t("ops.th_provider"))}</th><th>Status</th><th>${esc(t("ops.th_latency"))}</th><th>${esc(t("ops.th_summary"))}</th><th></th></tr></thead>
        <tbody>${checks.map((c) => `<tr><td><code>${esc(c.provider)}</code></td><td>${statusBadge(c.status)}</td><td class="small mono">${c.latency_ms} ms</td><td class="small">${esc(c.summary)}</td><td><button class="btn btn-secondary btn-sm check-single-provider" data-provider="${esc(c.provider)}" type="button">${esc(t("ops.btn_test_single"))}</button></td></tr>`).join("")}</tbody>
      </table>
    `
    : `<p class="muted small">${esc(t("ops.no_checks"))}</p>`;

  document.querySelectorAll(".check-single-provider").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const prov = btn.dataset.provider;
      btn.disabled = true;
      showToast(t("toast.checking_single", { provider: prov }));
      try {
        await api("/api/v1/providers/check", { method: "POST", body: JSON.stringify({ provider: prov }) });
        await loadState();
        showToast(t("toast.providers_done"));
      } catch (err) {
        showToast(`${err.message}`, true);
      } finally {
        btn.disabled = false;
      }
    });
  });

  const backups = d.backups || [];
  document.getElementById("backups-table-wrap").innerHTML = backups.length
    ? `
      <table>
        <thead><tr><th>${esc(t("ops.th_file"))}</th><th>${esc(t("ops.th_size"))}</th><th>${esc(t("ops.th_created"))}</th></tr></thead>
        <tbody>${backups.map((b) => `<tr><td><code>${esc(b.filename)}</code></td><td class="small mono">${Math.round(b.size_bytes / 1024)} KiB</td><td class="small mono">${esc(fmtDateTime(b.modified_at))}</td></tr>`).join("")}</tbody>
      </table>
    `
    : `<p class="muted small">${esc(t("ops.no_backups"))}</p>`;
}

// ---------------------------------------------------------------------------
// EVENT HANDLERS
// ---------------------------------------------------------------------------

document.querySelectorAll(".tab").forEach((tabBtn) => {
  tabBtn.addEventListener("click", () => activateTab(tabBtn.dataset.tab));
});

document.getElementById("set-preset").addEventListener("change", (e) => {
  if (e.target.value === "europe_close") {
    document.getElementById("set-tz").value = "Europe/Berlin";
    document.getElementById("set-time").value = "17:15";
  } else if (e.target.value === "us_close") {
    document.getElementById("set-tz").value = "America/New_York";
    document.getElementById("set-time").value = "15:45";
  }
});

function formatDurationMMSS(totalSec) {
  const s = Math.max(0, Math.floor(Number(totalSec) || 0));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${pad2(mins)}:${pad2(secs)}`;
}

function getLiveElapsedSeconds() {
  if (!state.activeRun || !state.activeRun.running) return 0;
  const base = Number(state.activeRun.elapsed_seconds || 0);
  const delta = Math.max(0, Math.floor((Date.now() - (state.activeRun._syncedAtMs || Date.now())) / 1000));
  return base + delta;
}

function renderActiveRunBanner(statusObj) {
  const banner = document.getElementById("live-run-banner");
  const titleEl = document.getElementById("live-run-banner-title");
  const phaseEl = document.getElementById("live-run-banner-phase");
  const timerEl = document.getElementById("live-run-banner-timer");
  const b1 = document.getElementById("btn-run-demo");
  const b2 = document.getElementById("btn-run-live");
  if (!banner) return;

  if (!statusObj || !statusObj.running) {
    banner.classList.add("hidden");
    if (b1) b1.disabled = false;
    if (b2) {
      b2.disabled = false;
      b2.textContent = t("today.btn_live");
    }
    return;
  }

  const mmss = formatDurationMMSS(getLiveElapsedSeconds());
  const isSched = statusObj.trigger_source === "scheduled";
  const titleKey = statusObj.mode === "demo"
    ? "run.banner_demo"
    : (isSched ? "run.banner_sched" : "run.banner_live");
  titleEl.textContent = t(titleKey);
  phaseEl.textContent = statusObj.phase || statusObj.model_label || "";
  timerEl.textContent = mmss;
  banner.classList.remove("hidden");

  if (b1) b1.disabled = true;
  if (b2) {
    b2.disabled = true;
    b2.textContent = `${t("today.btn_live")} (${mmss})`;
  }
}

function stopRunWatcher() {
  if (state.runPollTimer) {
    clearInterval(state.runPollTimer);
    state.runPollTimer = null;
  }
  if (state.runTickTimer) {
    clearInterval(state.runTickTimer);
    state.runTickTimer = null;
  }
  state.activeRun = null;
  renderActiveRunBanner(null);
}

function ensureRunWatcher(initialStatus) {
  if (!initialStatus || !initialStatus.running) {
    stopRunWatcher();
    return;
  }
  state.activeRun = { ...initialStatus, _syncedAtMs: Date.now() };
  renderActiveRunBanner(state.activeRun);

  if (!state.runTickTimer) {
    state.runTickTimer = setInterval(() => {
      if (state.activeRun && state.activeRun.running) {
        renderActiveRunBanner(state.activeRun);
      }
    }, 1000);
  }

  if (!state.runPollTimer) {
    state.runPollTimer = setInterval(async () => {
      try {
        const st = await api("/api/v1/runs/status");
        if (st.running) {
          state.activeRun = { ...st, _syncedAtMs: Date.now() };
          renderActiveRunBanner(state.activeRun);
          return;
        }
        stopRunWatcher();
        if (st.error) {
          showToast(`${st.error}`, true);
          await loadState({ preserveSettingsForm: true });
          return;
        }
        await loadState({ preserveSettingsForm: true });
        if (st.run_id) await selectRun(st.run_id);
        const notifs = Array.isArray(st.notifications) ? st.notifications : [];
        const sentNotif = notifs.find((n) => n.status === "sent");
        const errNotif = notifs.find((n) => n.status === "error");
        if (errNotif) {
          showToast(t("toast.run_done_push_err", { err: errNotif.error || "Error" }), true);
        } else if (sentNotif) {
          showToast(t("toast.run_done_pushed"));
        } else {
          showToast(t("toast.run_done"));
        }
      } catch (err) {
        // Kurze Netzwerkunterbrechung beim Polling ignorieren, naechster Tick versucht es erneut
      }
    }, 3000);
  }
}

async function startRun(mode) {
  const b1 = document.getElementById("btn-run-demo");
  const b2 = document.getElementById("btn-run-live");
  b1.disabled = true;
  b2.disabled = true;
  showToast(mode === "demo" ? t("toast.demo_start") : t("toast.live_start"));
  try {
    const useAsync = mode === "live";
    const res = await api("/api/v1/runs", {
      method: "POST",
      body: JSON.stringify({ mode, notify: mode === "live", async: useAsync }),
    });
    if (useAsync && res.accepted && res.status) {
      ensureRunWatcher(res.status);
      return;
    }
    await loadState({ preserveSettingsForm: true });
    if (res.run && res.run.id) await selectRun(res.run.id);
    showToast(t("toast.run_done"));
  } catch (err) {
    showToast(`${err.message}`, true);
    b1.disabled = false;
    b2.disabled = false;
  }
}

document.getElementById("btn-run-demo").addEventListener("click", () => startRun("demo"));
document.getElementById("btn-run-live").addEventListener("click", () => startRun("live"));

document.getElementById("feedback-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.selectedRunId) return;
  try {
    await api(`/api/v1/runs/${state.selectedRunId}/feedback`, {
      method: "POST",
      body: JSON.stringify({
        verdict: document.getElementById("fb-verdict").value,
        rating: Number(document.getElementById("fb-rating").value),
        sources_relevant: document.getElementById("fb-sources").checked,
        horizons_distinct: document.getElementById("fb-horizons").checked,
        magnitude_realistic: document.getElementById("fb-magnitude").checked,
        no_hallucinations: document.getElementById("fb-nohallu").checked,
        notes: document.getElementById("fb-notes").value,
      }),
    });
    await selectRun(state.selectedRunId);
    showToast(t("toast.fb_saved"));
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

document.getElementById("btn-eval-forecasts").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/forecasts/evaluate", { method: "POST", body: "{}" });
    await loadState();
    if (state.selectedRunId) await selectRun(state.selectedRunId);
    showToast(t("toast.eval_done", { n: res.evaluated_count || 0 }));
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

function resetStockForm() {
  document.getElementById("stock-form").reset();
  document.getElementById("st-edit-id").value = "";
  document.getElementById("st-market").value = "";
  document.getElementById("stock-advanced-details").open = false;
  document.getElementById("stock-form-title").textContent = t("stocks.add_title");
  document.getElementById("st-submit-btn").textContent = t("stocks.btn_save_new");
  document.getElementById("st-cancel-btn").classList.add("hidden");
}

document.getElementById("st-cancel-btn").addEventListener("click", resetStockForm);

document.getElementById("btn-enrich-all").addEventListener("click", async () => {
  const btn = document.getElementById("btn-enrich-all");
  btn.disabled = true;
  try {
    const res = await api("/api/v1/stocks/enrich-all", { method: "POST", body: "{}" });
    await loadState();
    showToast(t("toast.enriched", { n: res.updated_count || 0 }));
  } catch (err) {
    showToast(`${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("stock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("st-edit-id").value.trim();
  const advOpen = document.getElementById("stock-advanced-details").open;
  const payload = {
    symbol: document.getElementById("st-symbol").value,
    name: document.getElementById("st-name").value,
    isin: document.getElementById("st-isin").value,
    market: document.getElementById("st-market").value,
    alpaca_symbol: document.getElementById("st-alpaca").value,
    eodhd_symbol: document.getElementById("st-eodhd").value,
    sector: document.getElementById("st-sector").value,
    sec_cik: document.getElementById("st-cik").value,
    gdelt_query: document.getElementById("st-gdelt").value,
    ir_feed_url: document.getElementById("st-ir").value,
    market_cap_note: document.getElementById("st-mcap").value,
    revenue_note: document.getElementById("st-rev").value,
    next_earnings_date: document.getElementById("st-earnings").value,
    business_summary: document.getElementById("st-summary").value,
    is_portfolio_holding: document.getElementById("st-holding").checked,
    auto_resolve: Boolean(editId && !advOpen),
  };
  try {
    if (editId) {
      await api(`/api/v1/stocks/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast(t("toast.stock_updated"));
    } else {
      await api("/api/v1/stocks", { method: "POST", body: JSON.stringify(payload) });
      showToast(t("toast.stock_added"));
    }
    resetStockForm();
    await loadState();
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

document.getElementById("source-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/v1/sources", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("src-name").value,
        url: document.getElementById("src-url").value,
        language: document.getElementById("src-lang").value,
      }),
    });
    e.target.reset();
    await loadState();
    showToast(t("toast.source_added"));
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

document.getElementById("secrets-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/v1/secrets", {
      method: "POST",
      body: JSON.stringify({
        gemini_api_key: document.getElementById("sec-gemini").value,
        nvidia_api_key: document.getElementById("sec-nvidia").value,
        alpaca_api_key: document.getElementById("sec-alpaca-key").value,
        alpaca_api_secret: document.getElementById("sec-alpaca-sec").value,
        eodhd_api_key: document.getElementById("sec-eodhd").value,
        pushover_api_token: document.getElementById("sec-pushover-token").value,
        pushover_user_key: document.getElementById("sec-pushover-user").value,
      }),
    });
    ["sec-gemini", "sec-nvidia", "sec-alpaca-key", "sec-alpaca-sec", "sec-eodhd", "sec-pushover-token", "sec-pushover-user"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    if (state.data && res.secrets) {
      state.data.secrets = res.secrets;
      renderSecretBadges();
    }
    showToast(t("toast.secrets_saved"));
    loadLlmModels({ refresh: true, preserveCurrentSelection: true });
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

document.getElementById("set-primary-provider").addEventListener("change", () => syncAiModelInputs({ onProviderChange: true }));
document.getElementById("set-fallback-provider").addEventListener("change", () => syncAiModelInputs({ onProviderChange: true }));
document.getElementById("set-model").addEventListener("change", () => toggleCustomModelInput("set-model", "set-model-custom"));
document.getElementById("set-fallback-model").addEventListener("change", () => toggleCustomModelInput("set-fallback-model", "set-fallback-model-custom"));
document.getElementById("btn-refresh-models").addEventListener("click", () => loadLlmModels({ refresh: true, preserveCurrentSelection: true }));

document.getElementById("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const timeVal = document.getElementById("set-time").value.trim();
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(timeVal)) {
    showToast(t("toast.time_invalid"), true);
    return;
  }
  const pProv = document.getElementById("set-primary-provider").value;
  const fProv = document.getElementById("set-fallback-provider").value;
  const pModel = getSelectedModelValue("set-model", "set-model-custom");
  const fModel = fProv === "none" ? "" : getSelectedModelValue("set-fallback-model", "set-fallback-model-custom");
  const nBaseUrl = document.getElementById("set-nvidia-base-url").value.trim();
  const payload = {
    ui_language: state.lang,
    scheduler_enabled: document.getElementById("set-sched-enabled").checked,
    schedule_preset: document.getElementById("set-preset").value,
    schedule_timezone: document.getElementById("set-tz").value.trim(),
    schedule_time_hhmm: timeVal,
    llm_primary_provider: pProv,
    llm_primary_model: pModel,
    llm_fallback_provider: fProv,
    llm_fallback_model: fModel,
    nvidia_base_url: nBaseUrl,
    gemini_thinking_level: document.getElementById("set-thinking").value,
    llm_timeout_minutes: Number(document.getElementById("set-llm-timeout").value) || 20,
    max_evidence_per_stock: Number(document.getElementById("set-evidence-count").value),
    eodhd_daily_units_cap: Number(document.getElementById("set-eodhd-cap").value),
    notifications_enabled: document.getElementById("set-notify-enabled").checked,
    notify_mode: document.getElementById("set-notify-mode").value,
    pushover_device: document.getElementById("set-pushover-device").value.trim(),
    pushover_priority: Number(document.getElementById("set-pushover-priority").value),
    pushover_high_priority_on_action: document.getElementById("set-pushover-high-action").checked,
    external_base_url: document.getElementById("set-external-base-url").value.trim(),
    tr_import_enabled: document.getElementById("set-tr-import-enabled").checked,
    tr_import_disable_sold: document.getElementById("set-tr-disable-sold").checked,
    tr_import_include_funds: document.getElementById("set-tr-include-funds").checked,
  };
  if (pProv === "gemini" && pModel) payload.gemini_model = pModel;
  if (pProv === "nvidia" && pModel) payload.nvidia_model = pModel;
  if (fProv === "gemini" && fModel) payload.gemini_fallback_model = fModel;
  if (fProv === "nvidia" && fModel && pProv !== "nvidia") payload.nvidia_model = fModel;

  try {
    await api("/api/v1/settings", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await loadState();
    showToast(t("toast.settings_saved"));
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

async function runSingleLlmTest(provider, explicitModel = "") {
  const s = (state.data && state.data.settings) || {};
  const pProv = document.getElementById("set-primary-provider").value;
  const fProv = document.getElementById("set-fallback-provider").value;
  const pModel = getSelectedModelValue("set-model", "set-model-custom");
  const fModel = getSelectedModelValue("set-fallback-model", "set-fallback-model-custom");
  const nBaseUrl = document.getElementById("set-nvidia-base-url").value.trim();

  let model = (explicitModel || "").trim();
  if (!model) {
    if (pProv === provider && pModel) model = pModel;
    else if (fProv === provider && fModel) model = fModel;
    else {
      const cat = getProviderModelCatalog(provider).models || [];
      const saved = provider === "nvidia" ? s.nvidia_model : s.gemini_model;
      model = saved || (cat[0] ? cat[0].id : "");
    }
  }

  const provLabel = provider === "nvidia" ? "NVIDIA NIM" : "Google Gemini";
  const box = document.getElementById("ai-test-result");
  const buttons = ["btn-test-gemini", "btn-test-nvidia", "btn-test-fallback"].map((id) => document.getElementById(id));
  buttons.forEach((b) => { if (b) b.disabled = true; });
  box.className = "ai-test-box";
  box.innerHTML = `<div class="small mono">${esc(t("toast.llm_testing", { provider: provLabel, model }))}</div>`;
  showToast(t("toast.llm_testing", { provider: provLabel, model }));

  try {
    const res = await api("/api/v1/llm/test", {
      method: "POST",
      body: JSON.stringify({
        provider,
        model,
        base_url: provider === "nvidia" ? nBaseUrl : "",
      }),
    });
    const r = res.result || {};
    // Nur Header & Betrieb aktualisieren – ungespeicherte Dropdown-Auswahl in Einstellungen NICHT ueberschreiben!
    if (state.data) {
      if (res.latest_checks) state.data.provider_checks = res.latest_checks;
      if (res.today_usage) state.data.today_usage = res.today_usage;
      renderHeader();
      renderOps();
    }
    if (r.ok) {
      box.className = "ai-test-box is-ok";
      box.innerHTML = `
        <div><strong>${esc(provLabel)}</strong> · <code>${esc(r.model || model)}</code> ${statusBadge("ok")}</div>
        <div class="small mono muted">${r.latency_ms || 0} ms · In: ${r.input_tokens || 0} · Out: ${r.output_tokens || 0}${r.thinking_tokens ? ` · Thinking: ${r.thinking_tokens}` : ""}</div>
      `;
      showToast(t("toast.llm_ok", { provider: provLabel, model: r.model || model, ms: r.latency_ms || 0 }));
    } else {
      box.className = "ai-test-box is-error";
      box.innerHTML = `
        <div><strong>${esc(provLabel)}</strong> · <code>${esc(r.model || model)}</code> ${statusBadge("error")}</div>
        <div class="small">${esc(r.error || "Unknown error")}</div>
      `;
      showToast(t("toast.llm_err", { provider: provLabel, model: r.model || model, err: (r.error || "").slice(0, 110) }), true);
    }
  } catch (err) {
    box.className = "ai-test-box is-error";
    box.innerHTML = `
      <div><strong>${esc(provLabel)}</strong> · <code>${esc(model)}</code> ${statusBadge("error")}</div>
      <div class="small">${esc(err.message)}</div>
    `;
    showToast(`${err.message}`, true);
  } finally {
    buttons.forEach((b) => { if (b) b.disabled = false; });
    const fbBtn = document.getElementById("btn-test-fallback");
    if (fbBtn) fbBtn.disabled = document.getElementById("set-fallback-provider").value === "none";
  }
}

document.getElementById("btn-test-gemini").addEventListener("click", () => runSingleLlmTest("gemini"));
document.getElementById("btn-test-nvidia").addEventListener("click", () => runSingleLlmTest("nvidia"));
document.getElementById("btn-test-fallback").addEventListener("click", () => {
  const fProv = document.getElementById("set-fallback-provider").value;
  if (fProv === "none") return;
  const fModel = getSelectedModelValue("set-fallback-model", "set-fallback-model-custom");
  runSingleLlmTest(fProv, fModel);
});

document.getElementById("btn-scan-import").addEventListener("click", async () => {
  const btn = document.getElementById("btn-scan-import");
  btn.disabled = true;
  try {
    const res = await api("/api/v1/import/scan", { method: "POST", body: "{}" });
    await loadState();
    if (res.processed_files > 0) {
      const first = res.results[0];
      showToast(first.ok ? first.summary : `${first.error}`, !first.ok);
    } else {
      showToast(t("toast.no_csv_found"));
    }
  } catch (err) {
    showToast(`${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("tr-csv-file").addEventListener("change", async (e) => {
  const input = e.target;
  const file = input.files && input.files[0];
  if (!file) return;
  try {
    const csvText = await file.text();
    const res = await api("/api/v1/import/csv", {
      method: "POST",
      body: JSON.stringify({ csv_text: csvText, filename: file.name }),
    });
    await loadState();
    showToast(res.summary || t("toast.csv_ok"));
  } catch (err) {
    showToast(`${err.message}`, true);
  } finally {
    input.value = "";
  }
});

document.getElementById("btn-test-notify").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/notifications/test", { method: "POST", body: "{}" });
    await loadState({ preserveSettingsForm: true });
    const first = (res.results || [])[0];
    if (first && first.status === "sent") {
      showToast(`${t("toast.push_sent")}${first.url ? ` (${first.url})` : ""}`);
    } else {
      showToast(`${(first && first.error) || "Pushover error"}`, true);
    }
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

document.getElementById("btn-check-providers").addEventListener("click", async () => {
  const btn = document.getElementById("btn-check-providers");
  btn.disabled = true;
  showToast(t("toast.checking_providers"));
  try {
    await api("/api/v1/providers/check", { method: "POST", body: "{}" });
    await loadState();
    showToast(t("toast.providers_done"));
  } catch (err) {
    showToast(`${err.message}`, true);
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("btn-create-backup").addEventListener("click", async () => {
  try {
    const res = await api("/api/v1/backups", { method: "POST", body: "{}" });
    await loadState();
    showToast(t("toast.backup_done", { file: res.backup.filename }));
  } catch (err) {
    showToast(`${err.message}`, true);
  }
});

checkAuthAndBoot();
