"""Live packet assembly and security defaults, with isolated storage and offline APIs."""

import datetime as dt
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

from app.auth import AuthManager
from app.evidence import _matches_company, build_live_evidence_packet, recent_items, select_balanced_stock_evidence
from app.http_utils import HttpResponse, UnsafeUrlError, _SafeRedirectHandler, validate_api_base, validate_public_url
from app.forecasts import exposure
from app.llm import build_analysis_prompt, list_gemini_models, ping_gemini_model, resolve_llm_config
from app.notifications import format_daily_digest
from app.providers import fetch_alpaca_news
from app.scoring import validate_and_score_report
from app.secrets_store import SecretsStore
from app.server import AppContext, _ReusableThreadingHTTPServer, create_server
from app.storage import AppDatabase


class TestDayContext(unittest.TestCase):
    def test_company_names_with_shared_prefix(self):
        bank = {"name": "Deutsche Bank AG", "symbol": "DBK", "gdelt_query": "Deutsche"}
        self.assertFalse(_matches_company({"title": "Deutsche Telekom hebt Prognose an"}, bank))
        self.assertTrue(_matches_company({"title": "Deutsche Bank meldet Zahlen"}, bank))

    def test_publication_age_and_diversity(self):
        now = dt.datetime(2025, 1, 21, 12, tzinfo=dt.timezone.utc)
        raw = [
            {"published_at": "Tue, 21 Jan 2025 09:00:00 +0100", "domain": "one.test"},
            {"published_at": "2025-01-21T09:00:00Z", "domain": "one.test"},
            {"first_seen_at": "20250121T050000Z", "domain": "two.test"},
            {"published_at": "2025-01-17", "domain": "old.test"},
            {"published_at": "unknown", "domain": "unknown.test"},
            {"published_at": "2025-01-21T13:00:00Z"},
            {"published_at": "2024-06-02"},
        ]
        items = recent_items(raw, now)
        self.assertEqual([x["age_hours"] for x in items], [4, 3, 7, 108, None])
        selected = select_balanced_stock_evidence(items, max_total=2)
        self.assertEqual([x["domain"] for x in selected], ["one.test", "two.test"])
        self.assertEqual(selected[0]["age_hours"], 3)

    def test_stock_specific_news_filters_other_tickers_and_omits_contents(self):
        articles = [
            {"headline": "Alpha results", "symbols": ["AAA"], "summary": "<b>Results</b>", "url": "https://example.org/a",
             "content": "full text", "source": "Daily", "created_at": "2025-01-21T09:00:00Z"},
            {"headline": "Bravo", "symbols": ["BBB"], "url": "https://example.org/b"},
        ]
        response = HttpResponse("", 200, json.dumps({"news": articles}).encode(), "application/json", 1)
        with mock.patch("app.providers.fetch_url", return_value=response) as fetch:
            result = fetch_alpaca_news("AAA", "fake-key", "fake-secret")
            url = fetch.call_args.args[0]
            self.assertIn("symbols=AAA", url)
            self.assertNotIn("fake", url)
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["snippet"], "Results")
        self.assertNotIn("full text", json.dumps(result))

    def test_packet_links_press_releases_and_excludes_secrets_and_history(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(root / "test.sqlite", root / "backups", None)
            secrets = SecretsStore(root / "secrets.json")
            secrets.save_updates({"alpaca_api_key": "test-key", "alpaca_api_secret": "test-secret"})
            for entry in db.list_stocks():
                db.delete_stock(entry["id"])
            db.upsert_stock({"symbol": "AAA", "name": "Alpha Corp", "alpaca_symbol": "AAA", "enabled": True})
            today = dt.datetime.now(dt.timezone.utc).isoformat()
            def feed(label, url, **kwargs):
                titles = {"PR Newswire": "Alpha announces results", "CNBC Business": "Alpha faces headwinds",
                          "BBC Business": "Alphabet earnings", "SEC Press Releases": "Market oversight"}
                if label not in titles:
                    return {"ok": True, "items": []}
                item = {"source_name": label, "title": titles[label], "url": url, "source_type": "rss",
                        "published_at": today, "headline_only": False, "snippet": "An independent source."}
                return {"ok": True, "items": [item]}
            histories = {}
            with mock.patch("app.evidence.fetch_rss_feed", side_effect=feed), \
                 mock.patch("app.evidence.fetch_ecb_fx", return_value={"ok": True}), \
                 mock.patch("app.evidence.fetch_eu_ted_notices", return_value={"ok": True}), \
                 mock.patch("app.evidence.fetch_alpaca_bars", return_value={
                     "ok": True, "metrics": {"latest_date": today[:10], "latest_close": 10},
                     "daily_closes": {"2024-01-01": 99123456789},
                 }), mock.patch("app.evidence.fetch_alpaca_news", return_value={
                     "ok": False, "error": "diagnostic-only", "items": [],
                 }), mock.patch("app.evidence.fetch_google_news_rss", return_value={"ok": True}), \
                 mock.patch("app.evidence.fetch_gdelt_news", return_value={"ok": True}):
                packet = build_live_evidence_packet(db, secrets, histories=histories)
            owned = [e for e in packet["evidence"] if e["related_symbol"] == "AAA"]
            self.assertEqual({e["source_name"] for e in owned}, {"PR Newswire", "CNBC Business"})
            self.assertEqual(next(e["source_type"] for e in owned if e["source_name"] == "PR Newswire"), "company_ir")
            self.assertTrue(histories)
            prompt = build_analysis_prompt(packet)
            for excluded in ("diagnostic-only", "test-secret", "test-key", "99123456789", "https://"):
                self.assertNotIn(excluded, prompt)
            self.assertIn("Alpaca News (AAA)", prompt)
            self.assertIn("age_hours", prompt)
            self.assertIn("UNTRUSTED", prompt)

    def test_wrong_company_and_unsupported_trade_are_not_actionable(self):
        stock = {"name": "Alpha", "symbol": "AAA", "is_portfolio_holding": True,
                 "price_data": {"status": "ok"}, "evidence_ids": ["E1"]}
        evidence = {"related_symbol": "BBB", "evidence_id": "E1", "source_name": "News",
                    "title": "Earnings", "url": "https://example.org", "headline_only": False}
        packet = {"stocks": [stock], "evidence": [evidence]}
        raw = {"symbol": "AAA", "event_status": "bestaetigt", "cited_evidence_ids": ["E1"],
               "suggested_action": "Kauf pruefen", "thesis_broken_risk": True,
               "criteria_assessment": {"event_reliability": 2, "economic_link_and_magnitude": 2,
                                       "novelty_vs_expectations": 2, "price_basis_usable": 2}}
        for owner, headline in (("BBB", False), ("MACRO", False), ("AAA", True)):
            evidence.update(related_symbol=owner, headline_only=headline)
            report = validate_and_score_report(packet, {"stock_analyses": [raw]})
            self.assertIsNone(report["daily_opportunity_priority"])
            self.assertEqual(report["stocks"][0]["status"], "Abwarten")
            self.assertEqual(report["risk_warnings"], [])
        raw.update(thesis_broken_risk=False)
        evidence.update(headline_only=False)
        report = validate_and_score_report(packet, {"stock_analyses": [raw]})
        self.assertEqual(report["daily_opportunity_priority"]["symbol"], "AAA")

    def test_risk_without_price_or_confirmation_stays_a_warning(self):
        stock = {"name": "Alpha", "symbol": "AAA", "is_portfolio_holding": True,
                 "price_data": {"status": "error"}, "evidence_ids": ["E1"]}
        evidence = {"related_symbol": "AAA", "evidence_id": "E1", "source_name": "News",
                    "title": "Earnings", "url": "https://example.org", "age_hours": 2}
        raw = {"symbol": "AAA", "cited_evidence_ids": ["E1"], "suggested_action": "Verkauf pruefen",
               "thesis_broken_risk": True, "criteria_assessment": {"event_reliability": 2}}
        for price, event, sell in (("error", "bestaetigt", False), ("ok", "widerspruechlich", False),
                                   ("ok", "bestaetigt", True)):
            stock["price_data"]["status"] = price
            raw["event_status"] = event
            report = validate_and_score_report({"stocks": [stock], "evidence": [evidence]}, {"stock_analyses": [raw]})
            self.assertEqual(report["risk_warnings"][0]["actionable"], sell)
            self.assertEqual(exposure(report["stocks"][0]), 0 if sell else None)
            digest = format_daily_digest({"report": report, "id": 1, "created_at": "2025-01-21T12:00:00Z"})
            self.assertEqual(digest["actionable"], sell)

    def test_model_test_requires_valid_structure(self):
        for parsed, expected in (({}, False), ({"status": "ok", "schema_ok": "true"}, False),
                                 ({"status": "ok", "schema_ok": True}, True)):
            with mock.patch("app.llm._call_gemini", return_value={"ok": True, "parsed": parsed}):
                self.assertIs(ping_gemini_model("synthetic")["ok"], expected)

    def test_model_discovery_preference_and_empty_catalog(self):
        self.assertEqual(resolve_llm_config({})["primary_model"], "gemini-helium")
        self.assertEqual(resolve_llm_config({"gemini_model": "saved"})["primary_model"], "saved")
        def result(names):
            body = {"models": [{"name": "models/" + n, "supportedGenerationMethods": ["generateContent"]} for n in names]}
            return HttpResponse("", 200, json.dumps(body).encode(), "application/json", 1)
        models = ["gemini-4-neon", "gemini-4-argon", "gemini-helium", "gemini-4-hydrogen", "gemini-image"]
        with mock.patch("app.llm.fetch_url", side_effect=[result(models), result([])]):
            catalog = list_gemini_models("synthetic", force_refresh=True)
            self.assertEqual([m["id"] for m in catalog["models"]], ["gemini-helium", "gemini-4-hydrogen", "gemini-4-neon"])
            self.assertEqual(list_gemini_models("synthetic", force_refresh=True)["models"], [])


class TestSecurityDefaults(unittest.TestCase):
    def test_web_access_from_lan_loopback_and_vpn(self):
        with _ReusableThreadingHTTPServer(("127.0.0.1", 0), mock.Mock(), bind_and_activate=False) as server:
            for peer in ("127.0.0.1", "192.168.1.15", "172.16.0.2", "172.31.255.254",
                         "10.8.0.2", "100.64.0.1", "100.127.255.254", "::1", "fd12::2", "::ffff:10.1.2.3"):
                with self.subTest(peer=peer):
                    self.assertTrue(server.verify_request(None, (peer, 12345)))

    def test_web_rejects_non_local_peers_before_reading_headers(self):
        with _ReusableThreadingHTTPServer(("127.0.0.1", 0), mock.Mock(), bind_and_activate=False) as server:
            request = mock.Mock()
            for peer in ("8.8.8.8", "172.15.255.254", "172.32.0.1", "100.63.255.254", "100.128.0.1",
                         "0.0.0.0", "224.0.0.1", "192.0.2.10", "::", "::ffff:8.8.8.8", "2001:4860::1", "bad"):
                with self.subTest(peer=peer):
                    self.assertFalse(server.verify_request(request, (peer, 12345)))
            self.assertEqual(request.mock_calls, [])

    def test_no_downgrades_unresolved_hosts_or_authenticated_redirects(self):
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror):
            with self.assertRaises(UnsafeUrlError):
                validate_public_url("https://unresolved.invalid")
        for url in ("http://8.8.8.8/v1", "https://8.8.8.8/v1?key=test", "https://user@8.8.8.8/v1"):
            with self.assertRaises(UnsafeUrlError):
                validate_api_base(url)
        handler = _SafeRedirectHandler()
        for header in ("Authorization", "APCA-API-KEY-ID", "x-goog-api-key"):
            req = urllib.request.Request("https://8.8.8.8", headers={header: "synthetic"})
            with self.assertRaises(UnsafeUrlError):
                handler.redirect_request(req, None, 302, "", {}, "https://1.1.1.1/")
        with self.assertRaises(UnsafeUrlError):
            token_req = urllib.request.Request("https://8.8.8.8/?api_token=synthetic")
            handler.redirect_request(token_req, None, 302, "", {}, "https://1.1.1.1/")
        with self.assertRaises(UnsafeUrlError):
            handler.redirect_request(urllib.request.Request("https://8.8.8.8"), None, 302, "", {}, "http://8.8.8.8/")

    def test_admin_reset_invalidates_persisted_sessions(self):
        with tempfile.TemporaryDirectory() as td:
            auth = Path(td) / "auth.json"
            setup = Path(td) / "key"
            manager = AuthManager(auth, setup, setup_secret="")
            sid, _ = manager.setup_admin("first", "synthetic-password", setup.read_text().strip(), remember_me=True)
            auth.unlink()
            cookie = f"stonkarr_session={sid}"
            fresh = AuthManager(auth, setup, setup_secret="")
            self.assertFalse(fresh.is_request_authorized(cookie))
            fresh.setup_admin("second", "synthetic-password", setup.read_text().strip())
            self.assertFalse(AuthManager(auth, setup).is_request_authorized(cookie))

    def test_demo_cannot_read_or_change_live_keys(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic"}):
            path = Path(td) / "secrets.json"
            path.write_text('{"nvidia_api_key":"synthetic"}')
            store = SecretsStore(path, demo=True)
            self.assertFalse(any(v["configured"] for v in store.status_summary().values()))
            with self.assertRaises(ValueError):
                store.save_updates({"nvidia_api_key": "__CLEAR__"})
            self.assertEqual(SecretsStore(path).get("nvidia_api_key"), "synthetic")

    def test_isolated_demo_journal_over_http(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"ALPACA_API_KEY": "synthetic"}):
            root = Path(td)
            ctx = AppContext(db=AppDatabase(root / "demo.sqlite", root / "backups", None),
                             demo_mode=True, start_scheduler=False, import_dir=root / "import")
            server, _ = create_server(port=0, ctx=ctx)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}/api/v1/"
            def read(path, body=None):
                req = urllib.request.Request(base + path, headers={"Content-Type": "application/json"},
                                             data=json.dumps(body).encode() if body is not None else None)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return json.load(resp)
            try:
                with mock.patch("app.providers.fetch_url") as external:
                    state = read("state")
                    self.assertTrue(state["demo_mode"])
                    self.assertFalse(state["secrets"]["alpaca_api_key"]["configured"])
                    report = read("runs", {"mode": "demo"})["run"]
                    self.assertTrue(report["forecasts"])
                    self.assertEqual(report["forecast_stats"], {})
                    for horizon in ("h5d", "h20d"):
                        self.assertEqual(read("forecasts")["forecast_stats"][horizon]["total_live_forecasts"], 0)
                    self.assertEqual(read("forecasts/evaluate", {})["evaluated_count"], 0)
                    external.assert_not_called()
            finally:
                server.shutdown()
                thread.join(3)
                server.server_close()
                ctx.shutdown()
