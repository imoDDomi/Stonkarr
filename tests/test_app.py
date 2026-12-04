"""Umfassende Unit- und Integrationstests fuer Stonkarr (app/)."""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from app.auth import AuthManager
from app.evidence import (
    assert_no_private_leak,
    build_demo_evidence_packet,
    deduplicate_items,
    select_balanced_macro,
    select_balanced_stock_evidence,
)
from app.http_utils import HttpResponse, UnsafeUrlError, validate_public_url
from app.llm import analyze_with_gemini, simulate_demo_analysis
from app.notifications import dispatch_report_notifications, format_daily_digest
from app.providers import (
    calculate_eodhd_budget_projection,
    parse_ecb_xml,
    parse_google_news_rss,
    parse_rss_or_atom,
)
from app.resolver import resolve_stock_metadata
from app.scheduler import (
    compute_next_run_info,
    count_trading_days_between,
    is_trading_day,
    xetra_holidays,
)
from app.scoring import validate_and_score_report
from app.secrets_store import SecretsStore
from app.server import AppContext, create_server
from app.storage import AppDatabase


class TestParsersAndFilters(unittest.TestCase):
    def test_parse_ecb_xml(self) -> None:
        sample = """<?xml version="1.0" encoding="UTF-8"?>
        <gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01" xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">
          <Cube><Cube time="2026-12-03"><Cube currency="USD" rate="1.0842"/><Cube currency="JPY" rate="162.50"/></Cube></Cube>
        </gesmes:Envelope>"""
        parsed = parse_ecb_xml(sample)
        self.assertEqual(parsed["date"], "2026-12-03")
        self.assertAlmostEqual(parsed["rates"]["USD"], 1.0842)
        self.assertAlmostEqual(parsed["rates"]["JPY"], 162.50)

    def test_parse_rss_and_atom(self) -> None:
        rss = """<?xml version="1.0"?>
        <rss version="2.0"><channel><title>Demo</title>
          <item>
            <title>Rheinmetall erhaelt Grossauftrag ueber 2 Mrd. EUR</title>
            <link>https://www.tagesschau.de/wirtschaft/rhm-auftrag</link>
            <description>Der Ruestungskonzern meldet einen neuen Rahmenvertrag.</description>
            <pubDate>Thu, 03 Dec 2026 07:00:00 GMT</pubDate>
          </item>
        </channel></rss>"""
        items = parse_rss_or_atom(rss, "Tagesschau", "https://www.tagesschau.de/rss")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["source_name"], "Tagesschau")
        self.assertIn("Grossauftrag", items[0]["title"])
        self.assertFalse(items[0]["headline_only"])

    def test_google_news_rss_filters_clickbait_and_downranks_seo(self) -> None:
        gnews = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel>
          <item>
            <title>Rheinmetall Aktie: Lohnt sich der Einstieg jetzt? - Boerse Express</title>
            <link>https://news.google.com/rss/articles/clickbait1</link>
            <pubDate>Thu, 03 Dec 2026 06:00:00 GMT</pubDate>
            <source url="https://www.boerse-express.com">Boerse Express</source>
          </item>
          <item>
            <title>Rheinmetall steigert Auftragsbestand auf Rekordhoch - Wallstreet Online</title>
            <link>https://news.google.com/rss/articles/seo1</link>
            <pubDate>Thu, 03 Dec 2026 06:30:00 GMT</pubDate>
            <source url="https://www.wallstreet-online.de">Wallstreet Online</source>
          </item>
          <item>
            <title>Rheinmetall meldet verbindlichen Rahmenvertrag fuer Artillerie - Tagesschau</title>
            <link>https://news.google.com/rss/articles/solid1</link>
            <pubDate>Thu, 03 Dec 2026 06:45:00 GMT</pubDate>
            <source url="https://www.tagesschau.de">Tagesschau</source>
          </item>
        </channel></rss>"""
        items = parse_google_news_rss(gnews, max_items=5)
        self.assertEqual(len(items), 2)
        # Clickbait-Eintrag muss entfernt sein
        self.assertTrue(all("Lohnt sich der Einstieg" not in it["title"] for it in items))
        # Solide Quelle (Tagesschau) muss vor Low-Quality-SEO (Wallstreet Online) liegen
        self.assertIn("Tagesschau", items[0]["source_name"])

    def test_eodhd_budget_projection_t13(self) -> None:
        stocks = [
            {"symbol": "NVDA", "enabled": True, "market": "US", "alpaca_symbol": "NVDA", "eodhd_symbol": ""},
            {"symbol": "SONY", "enabled": True, "market": "US", "alpaca_symbol": "SONY", "eodhd_symbol": ""},
            {"symbol": "RHM", "enabled": True, "market": "DE", "alpaca_symbol": "", "eodhd_symbol": "RHM.XETRA"},
            {"symbol": "TUI1", "enabled": True, "market": "DE", "alpaca_symbol": "", "eodhd_symbol": "TUI1.XETRA"},
        ]
        proj = calculate_eodhd_budget_projection(stocks, daily_cap=20)
        self.assertEqual(proj["enabled_non_us_stocks"], 2)
        self.assertEqual(proj["enabled_us_stocks"], 2)
        self.assertEqual(proj["estimated_units_eod_only_with_3_ideas"], 5)
        self.assertTrue(proj["fits_eod_only"])


class TestSecurityAndSSRF(unittest.TestCase):
    def test_validate_public_url_blocks_internal_targets(self) -> None:
        for bad in (
            "http://127.0.0.1:8080/health",
            "http://localhost/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.50/secret",
            "http://10.0.0.1/internal",
            "file:///etc/passwd",
            "ftp://example.com/file",
        ):
            with self.assertRaises(UnsafeUrlError, msg=f"Hatte blockiert werden muessen: {bad}"):
                validate_public_url(bad)

    def test_validate_public_url_allows_private_only_with_opt_in(self) -> None:
        validate_public_url("http://192.168.1.50:8085/aktien", allow_private=True)
        validate_public_url("https://api.frankfurter.dev/v1/latest")

    def test_secrets_store_permissions_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sp = Path(td) / "secrets.json"
            store = SecretsStore(path=sp)
            store.save_updates({"gemini_api_key": "FAKE_SECRET_KEY_1234567890", "telegram_bot_token": "99999:FAKE_TOKEN_XYZ"})
            mode = os.stat(sp).st_mode & 0o777
            self.assertEqual(mode, 0o600)
            summary = store.status_summary()
            self.assertTrue(summary["gemini_api_key"]["configured"])
            self.assertNotIn("FAKE_SECRET_KEY_1234567890", summary["gemini_api_key"]["masked"])
            redacted = store.redact_text("Fehler mit Key FAKE_SECRET_KEY_1234567890 im Log")
            self.assertNotIn("FAKE_SECRET_KEY_1234567890", redacted)
            self.assertIn("[REDACTED_SECRET]", redacted)


class TestResolverAndEvidence(unittest.TestCase):
    def test_two_field_auto_resolver_known_tr_aliases(self) -> None:
        sony = resolve_stock_metadata({"symbol": "SON1", "name": "Sony Group"}, allow_network=False)
        self.assertEqual(sony["market"], "US")
        self.assertEqual(sony["alpaca_symbol"], "SONY")
        self.assertEqual(sony["sec_cik"], "0000313838")

        xiaomi = resolve_stock_metadata({"symbol": "3CP", "name": "Xiaomi"}, allow_network=False)
        self.assertEqual(xiaomi["eodhd_symbol"], "1810.HK")

        mstr = resolve_stock_metadata({"symbol": "MIGA", "name": "Strategy"}, allow_network=False)
        self.assertEqual(mstr["alpaca_symbol"], "MSTR")

        drh = resolve_stock_metadata({"symbol": "DRH", "name": "DroneShield"}, allow_network=False)
        self.assertEqual(drh["eodhd_symbol"], "DRO.AU")

        unknown = resolve_stock_metadata({"symbol": "ACME", "name": "Acme Robotics AG"}, allow_network=False)
        self.assertEqual(unknown["symbol"], "ACME")
        self.assertTrue(unknown["gdelt_query"])

    def test_deduplication_t08(self) -> None:
        raw = [
            {"url": "https://example.com/news?utm_source=twitter", "title": "NVIDIA hebt Prognose an", "snippet": "Kurz"},
            {"url": "https://example.com/news", "title": "NVIDIA hebt Prognose an", "snippet": "Duplikat-URL"},
            {"url": "https://other.example/article", "title": "NVIDIA hebt Prognose an!", "snippet": "Zweitquelle"},
        ]
        deduped, collapsed = deduplicate_items(raw)
        self.assertEqual(len(deduped), 1)
        self.assertEqual(collapsed, 2)
        self.assertEqual(deduped[0]["duplicate_sources_count"], 2)

    def test_balanced_macro_and_pr_vs_risk_quotas(self) -> None:
        macro = [
            {"source_name": "Tagesschau Wirtschaft", "title": "Verbraucherzentrale warnt vor Fake-Shops im Winter"},
            {"source_name": "Tagesschau Wirtschaft", "title": "EZB diskutiert Zinspfad fuer 2027"},
            {"source_name": "Tagesschau Wirtschaft", "title": "Inflation im Euroraum bleibt ueber Ziel"},
            {"source_name": "Tagesschau Wirtschaft", "title": "Deutsche Industrieauftraege steigen leicht"},
            {"source_name": "Fed Press Releases", "title": "Federal Reserve issues FOMC statement"},
        ]
        selected_macro = select_balanced_macro(macro, max_total=4, max_per_source=2)
        self.assertTrue(all("Fake-Shops" not in m["title"] for m in selected_macro))
        ts_count = sum(1 for m in selected_macro if m["source_name"] == "Tagesschau Wirtschaft")
        self.assertLessEqual(ts_count, 2)

        stock_ev = [
            {"source_type": "company_ir", "title": f"PR Blogpost {i}"} for i in range(6)
        ] + [
            {"source_type": "sec_edgar", "title": "SEC Form 8-K Material Event"},
            {"source_type": "google_news_rss", "title": "US-Kongress anhoert Chip-Exportkontrollen"},
            {"source_type": "google_news_rss", "title": "Wettbewerber kuendigt Preissenkung an"},
        ]
        picked = select_balanced_stock_evidence(stock_ev, max_total=6, max_company_ir=2, max_sec=2)
        ir_count = sum(1 for p in picked if p["source_type"] == "company_ir")
        ext_count = sum(1 for p in picked if p["source_type"] == "google_news_rss")
        self.assertLessEqual(ir_count, 2)
        self.assertEqual(ext_count, 2)

    def test_privacy_guard_catches_secrets_and_private_fields(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SecretsStore(path=Path(td) / "secrets.json")
            store.save_updates({"gemini_api_key": "SUPER_SECRET_TEST_TOKEN_987654"})
            leaks = assert_no_private_leak(
                {"stocks": [{"symbol": "NVDA", "quantity": 42, "note": "SUPER_SECRET_TEST_TOKEN_987654"}]},
                store,
            )
            self.assertGreaterEqual(len(leaks), 2)


class TestLLMRetryAndScoring(unittest.TestCase):
    def test_gemini_503_max_1_retry_then_fallback(self) -> None:
        calls = []

        def fake_fetch(url, **kwargs):
            calls.append(url)
            if "gemini-3.8-flash" in url:
                return HttpResponse(url=url, status=503, body=b'{"error":"UNAVAILABLE"}', content_type="application/json", elapsed_ms=10)
            body = json.dumps(
                {
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {
                                                "macro_summary": "Stabil",
                                                "stock_analyses": [],
                                                "new_ideas": [],
                                            }
                                        )
                                    }
                                ]
                            },
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 50, "thoughtsTokenCount": 10},
                }
            ).encode("utf-8")
            return HttpResponse(url=url, status=200, body=body, content_type="application/json", elapsed_ms=20)

        with mock.patch("app.llm.fetch_url", side_effect=fake_fetch), mock.patch("app.llm.time.sleep"):
            res = analyze_with_gemini(
                "FAKE_KEY",
                {"generated_at": "2026-12-03T07:30:00Z", "macro": {}, "stocks": [], "evidence": []},
                model="gemini-3.8-flash",
                fallback_model="gemini-3.5-flash-lite",
            )
        self.assertTrue(res["ok"])
        self.assertIn("gemini-3.5-flash-lite", res["model_used"])
        self.assertIn("Fallback", res["model_used"])
        # Exakt 2 Versuche auf gemini-3.8-flash (Initial + max. 1 Retry), dann 1 Fallback-Aufruf
        primary_calls = [u for u in calls if "gemini-3.8-flash" in u]
        fallback_calls = [u for u in calls if "gemini-3.5-flash-lite" in u]
        self.assertEqual(len(primary_calls), 2)
        self.assertEqual(len(fallback_calls), 1)

    def test_scoring_rules_t04_t07_t10_t26_t27(self) -> None:
        packet = {
            "stocks": [
                {"symbol": "NVDA", "name": "NVIDIA", "is_portfolio_holding": True, "price_data": {"status": "ok", "last_close": 180.0}},
                {"symbol": "RHM", "name": "Rheinmetall", "is_portfolio_holding": True, "price_data": {"status": "error", "error": "Timeout"}},
                {"symbol": "SONY", "name": "Sony", "is_portfolio_holding": True, "price_data": {"status": "ok", "last_close": 25.0}},
            ],
            "evidence": [
                {"evidence_id": "EV-001", "source_name": "SEC", "title": "NVDA 8-K", "url": "https://www.sec.gov/1", "headline_only": False},
                {"evidence_id": "EV-002", "source_name": "Tagesschau", "title": "RHM Warnung", "url": "https://www.tagesschau.de/2", "headline_only": False},
            ],
            "diagnostics": {"failed_sources": [{"source": "EODHD (RHM)", "error": "Timeout"}], "paywall_ratio": 0.0, "total_evidence": 2},
        }
        llm_parsed = {
            "macro_summary": "Gemischt.",
            "stock_analyses": [
                {
                    "symbol": "NVDA",
                    "event_status": "neues_ereignis",
                    "suggested_action": "Aufstockung pruefen",
                    "cited_evidence_ids": ["EV-001", "EV-HALLUCINATED"],
                    "horizon_5d": {"direction": "positiv", "catalyst_summary": "8-K Auftrag", "thesis": "Kurzfristiger Impuls durch neuen Grossauftrag.", "priced_in_assessment": "Teilweise"},
                    "horizon_20d": {"direction": "positiv", "catalyst_summary": "Quartalszahlen", "thesis": "Mittelfristig starker Ausblick auf Rechenzentren und Margen.", "priced_in_assessment": "Offen"},
                    "criteria_assessment": {
                        "event_reliability": 2,
                        "economic_link_and_magnitude": 2,
                        "novelty_vs_expectations": 2,
                        "price_basis_usable": 2,
                    },
                },
                {
                    "symbol": "RHM",
                    "event_status": "neues_ereignis",
                    "suggested_action": "Verkauf pruefen",
                    "thesis_broken_risk": True,
                    "cited_evidence_ids": ["EV-002"],
                    "horizon_5d": {"direction": "negativ", "catalyst_summary": "Exportstopp", "thesis": "Akutes Risiko fuer Lieferungen im laufenden Quartal.", "priced_in_assessment": "Nein"},
                    "horizon_20d": {"direction": "negativ", "catalyst_summary": "Margendruck", "thesis": "Moegliche Verzoegerung bei Abrufen im naechsten Monat.", "priced_in_assessment": "Teilweise"},
                    "criteria_assessment": {
                        "event_reliability": 2,
                        "economic_link_and_magnitude": 2,
                        "novelty_vs_expectations": 2,
                        "price_basis_usable": 2,
                    },
                },
                # SONY fehlt bewusst -> T27!
            ],
            "new_ideas": [
                {"company_name": "NVIDIA Corp", "ticker_hint": "NVDA", "why_affected": "Bereits im Depot", "horizon_focus": "5T", "cited_evidence_ids": ["EV-001"]},
                {"company_name": "ASML Holding", "ticker_hint": "ASML", "why_affected": "Lieferkette profitiert", "horizon_focus": "20T", "cited_evidence_ids": ["EV-001"]},
            ],
        }
        scored = validate_and_score_report(packet, llm_parsed)
        by_sym = {s["symbol"]: s for s in scored["stocks"]}

        # T04: Erfundene ID -> Score <= 3
        self.assertLessEqual(by_sym["NVDA"]["evidence_score"], 3)
        self.assertIsNone(by_sym["NVDA"]["calibrated_probability"])

        # T07 & T26: Fehlende Kursdaten -> Score <= 6, trotzdem Risikowarnung erzeugt
        self.assertLessEqual(by_sym["RHM"]["evidence_score"], 6)
        self.assertTrue(any(w["symbol"] == "RHM" for w in scored["risk_warnings"]))

        # T27: Fehlendes Depot-Symbol -> Nicht bewertbar
        self.assertEqual(by_sym["SONY"]["status"], "Nicht bewertbar")
        self.assertEqual(by_sym["SONY"]["evidence_score"], 1)

        # T10: NVDA darf nicht als neue Idee auftauchen, ASML schon
        idea_syms = [i["ticker_hint"] for i in scored["new_ideas"]]
        self.assertNotIn("NVDA", idea_syms)
        self.assertIn("ASML", idea_syms)


class TestPersistenceAuthSchedulerNotifications(unittest.TestCase):
    def test_legacy_spike_import_and_backups_and_stock_edit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            legacy_db = root / "spike.sqlite"
            conn = sqlite3.connect(str(legacy_db))
            conn.execute(
                """CREATE TABLE stocks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
                    isin TEXT DEFAULT '', market TEXT DEFAULT 'US', currency TEXT DEFAULT 'USD',
                    sector TEXT DEFAULT '', eodhd_symbol TEXT DEFAULT '', alpaca_symbol TEXT DEFAULT '',
                    sec_cik TEXT DEFAULT '', gdelt_query TEXT DEFAULT '', ir_feed_url TEXT DEFAULT '',
                    market_cap_note TEXT DEFAULT '', revenue_note TEXT DEFAULT '',
                    business_summary TEXT DEFAULT '', next_earnings_date TEXT DEFAULT '',
                    is_portfolio_holding INTEGER DEFAULT 1, enabled INTEGER DEFAULT 1, created_at TEXT NOT NULL
                )"""
            )
            conn.execute(
                "INSERT INTO stocks (symbol, name, market, alpaca_symbol, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("SONY", "Sony Group", "US", "SONY", 1, "2026-12-01T00:00:00Z"),
            )
            conn.commit()
            conn.close()

            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=legacy_db)
            stocks = db.list_stocks()
            self.assertEqual(len(stocks), 1)
            self.assertEqual(stocks[0]["symbol"], "SONY")

            # Aktie bearbeiten ohne Duplikat
            edited = db.update_stock(stocks[0]["id"], {"symbol": "SON1", "name": "Sony Group Corp"})
            self.assertEqual(edited["symbol"], "SON1")
            self.assertEqual(len(db.list_stocks()), 1)

            # Online-Backup
            bk = db.create_backup(tag="test")
            self.assertTrue(Path(bk["path"]).exists())
            self.assertGreaterEqual(len(db.list_backups()), 1)

    def test_auth_manager_setup_login_csrf(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            auth = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            self.assertFalse(auth.is_initialized())
            setup_key = (root / "setup_key.txt").read_text(encoding="utf-8").strip()

            with self.assertRaises(ValueError):
                auth.setup_admin("domi", "StarkesPasswort123!", "FALSCHER_KEY")

            sid, csrf = auth.setup_admin("domi", "StarkesPasswort123!", setup_key)
            self.assertTrue(auth.is_initialized())
            self.assertFalse((root / "setup_key.txt").exists())

            cookie = f"stonkarr_session={sid}"
            self.assertTrue(auth.is_request_authorized(cookie, require_csrf=False))
            self.assertFalse(auth.is_request_authorized(cookie, require_csrf=True, csrf_header="wrong"))
            self.assertTrue(auth.is_request_authorized(cookie, require_csrf=True, csrf_header=csrf))

            auth.logout(cookie)
            self.assertFalse(auth.is_request_authorized(cookie, require_csrf=False))

            sid2, _ = auth.login("domi", "StarkesPasswort123!")
            self.assertTrue(auth.is_request_authorized(f"stonkarr_session={sid2}", require_csrf=False))

    def test_scheduler_holidays_and_trading_days(self) -> None:
        holidays = xetra_holidays(2026)
        self.assertIn(dt.date(2026, 4, 3), holidays)  # Karfreitag 2026
        self.assertIn(dt.date(2026, 4, 6), holidays)  # Ostermontag 2026
        self.assertIn(dt.date(2026, 5, 1), holidays)  # Tag der Arbeit
        self.assertFalse(is_trading_day(dt.date(2026, 4, 3)))
        self.assertFalse(is_trading_day(dt.date(2026, 12, 5)))  # Samstag
        self.assertTrue(is_trading_day(dt.date(2026, 12, 3)))   # Donnerstag

        # 5 Handelstage zwischen Mo 30.11.2026 und Mo 07.12.2026
        self.assertEqual(count_trading_days_between(dt.date(2026, 11, 30), dt.date(2026, 12, 7)), 5)

        info = compute_next_run_info(
            {"scheduler_enabled": True, "schedule_time_hhmm": "07:30", "schedule_timezone": "Europe/Berlin"},
            now_utc=dt.datetime(2026, 12, 3, 6, 0, tzinfo=dt.timezone.utc),  # 07:00 CET
        )
        self.assertEqual(info["target_date_local"], "2026-12-03")

    def test_notifications_digest_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            db.update_settings(
                {
                    "notifications_enabled": True,
                    "notify_mode": "always",
                    "notify_ntfy_enabled": True,
                    "ntfy_url": "https://ntfy.sh",
                    "ntfy_topic": "test-topic-unit",
                }
            )
            pkt = build_demo_evidence_packet(db)
            sim = simulate_demo_analysis(pkt)
            scored = validate_and_score_report(pkt, sim["parsed"])
            saved = db.save_analysis_run(
                mode="demo",
                model_used="demo-simulator",
                thinking_level="HIGH",
                status="ok",
                stocks_count=len(pkt["stocks"]),
                evidence_count=len(pkt["evidence"]),
                paywall_ratio=0.0,
                validation_issues_count=0,
                latency_ms=12,
                input_tokens=0,
                output_tokens=0,
                thinking_tokens=0,
                macro=pkt["macro"],
                evidence=pkt,
                report=scored,
                raw_prompt_preview="",
                run_date_local="2026-12-03",
            )
            digest = format_daily_digest(saved)
            self.assertEqual(digest["schema"], "DailyReportV1")
            self.assertNotIn("buy_in", digest["text"].lower())

            sent_calls = []

            def fake_ntfy(*args, **kwargs):
                sent_calls.append(args)
                return {"ok": True, "external_id": "ntfy-123"}

            with mock.patch("app.notifications.send_ntfy", side_effect=fake_ntfy):
                r1 = dispatch_report_notifications(db, secrets, saved, force_test=False)
                r2 = dispatch_report_notifications(db, secrets, saved, force_test=False)

            self.assertEqual(len(r1), 1)
            self.assertEqual(r1[0]["status"], "sent")
            self.assertEqual(len(r2), 0)  # Idempotenz verhindert Doppelversand!
            self.assertEqual(len(sent_calls), 1)


class TestHTTPServerEndToEnd(unittest.TestCase):
    def test_full_auth_stock_demo_run_and_backup_flow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            auth = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            ctx = AppContext(db=db, secrets=secrets, auth=auth, demo_mode=False, start_scheduler=False)
            server, _ = create_server(host="127.0.0.1", port=0, ctx=ctx)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"

            try:
                # 1. Health-Endpunkte ohne Login
                with urllib.request.urlopen(f"{base}/health/live", timeout=3) as r:
                    self.assertEqual(r.status, 200)
                with urllib.request.urlopen(f"{base}/health/ready", timeout=3) as r:
                    self.assertEqual(r.status, 200)

                # 2. Geschuetzte Route liefert 401 vor Login
                with self.assertRaises(urllib.error.HTTPError) as err_ctx:
                    urllib.request.urlopen(f"{base}/api/v1/state", timeout=3)
                self.assertEqual(err_ctx.exception.code, 401)

                # 3. Einmal-Setup mit Setup-Key
                setup_key = (root / "setup_key.txt").read_text(encoding="utf-8").strip()
                req_setup = urllib.request.Request(
                    f"{base}/api/v1/auth/setup",
                    data=json.dumps({"username": "domi", "password": "SicheresTestPasswort2026", "setup_key": setup_key}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_setup, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    set_cookie = r.headers.get("Set-Cookie", "")
                    cookie_pair = set_cookie.split(";", 1)[0]
                    csrf = json.loads(r.read().decode("utf-8"))["csrf_token"]

                # 4. POST ohne CSRF-Header wird abgewiesen (401)
                req_no_csrf = urllib.request.Request(
                    f"{base}/api/v1/backups",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "Cookie": cookie_pair},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as csrf_err:
                    urllib.request.urlopen(req_no_csrf, timeout=3)
                self.assertEqual(csrf_err.exception.code, 401)

                auth_headers = {"Content-Type": "application/json", "Cookie": cookie_pair, "X-CSRF-Token": csrf}

                # 5. Aktie nur mit Symbol + Name anlegen -> Auto-Resolver + Bearbeiten ohne Duplikat
                req_add = urllib.request.Request(
                    f"{base}/api/v1/stocks",
                    data=json.dumps({"symbol": "MIGA", "name": "Strategy"}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_add, timeout=10) as r:
                    self.assertEqual(r.status, 201)
                    added = json.loads(r.read().decode("utf-8"))["stock"]
                    self.assertEqual(added["alpaca_symbol"], "MSTR")

                req_edit = urllib.request.Request(
                    f"{base}/api/v1/stocks/{added['id']}",
                    data=json.dumps({"symbol": "MSTR", "name": "Strategy Inc."}).encode("utf-8"),
                    headers=auth_headers,
                    method="PUT",
                )
                with urllib.request.urlopen(req_edit, timeout=10) as r:
                    self.assertEqual(r.status, 200)
                    edited = json.loads(r.read().decode("utf-8"))["stock"]
                    self.assertEqual(edited["symbol"], "MSTR")

                # 6. Demo-Analyse ausloesen -> erzeugt Bericht + Prognosejournal
                req_run = urllib.request.Request(
                    f"{base}/api/v1/runs",
                    data=json.dumps({"mode": "demo"}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_run, timeout=10) as r:
                    self.assertEqual(r.status, 201)
                    run_data = json.loads(r.read().decode("utf-8"))["run"]
                    self.assertEqual(run_data["status"], "ok")

                req_latest = urllib.request.Request(f"{base}/api/v1/reports/latest", headers={"Cookie": cookie_pair})
                with urllib.request.urlopen(req_latest, timeout=5) as r:
                    latest = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(latest["id"], run_data["id"])

                req_state = urllib.request.Request(f"{base}/api/v1/state", headers={"Cookie": cookie_pair})
                with urllib.request.urlopen(req_state, timeout=5) as r:
                    st = json.loads(r.read().decode("utf-8"))
                    self.assertGreater(len(st["forecasts"]), 0)

                # 7. Manuelles Online-Backup via API
                req_bk = urllib.request.Request(f"{base}/api/v1/backups", data=b"{}", headers=auth_headers, method="POST")
                with urllib.request.urlopen(req_bk, timeout=5) as r:
                    self.assertEqual(r.status, 201)
                    bk = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(bk["backup"]["filename"].startswith("app-manual-"))
                    self.assertGreaterEqual(len(bk["backups"]), 1)
            finally:
                server.shutdown()
                ctx.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
