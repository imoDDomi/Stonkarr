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

from app.auth import AuthManager, RateLimitError
from app.evidence import (
    assert_no_private_leak,
    build_demo_evidence_packet,
    deduplicate_items,
    select_balanced_macro,
    select_balanced_stock_evidence,
)
from app.http_utils import HttpResponse, SseResponse, UnsafeUrlError, validate_public_url
from app.llm import (
    analyze_with_gemini,
    analyze_with_llm,
    clear_models_cache,
    list_gemini_models,
    list_nvidia_models,
    resolve_llm_config,
    simulate_demo_analysis,
)
from app.notifications import dispatch_report_notifications, format_daily_digest, send_pushover
from app.providers import (
    calculate_eodhd_budget_projection,
    clear_eodhd_cache,
    fetch_eodhd_eod,
    is_eodhd_cached,
    parse_ecb_xml,
    parse_google_news_rss,
    parse_rss_or_atom,
    run_provider_health_checks,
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
from app.tr_importer import apply_tr_import, parse_trade_republic_csv, scan_import_directory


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
            store.save_updates(
                {
                    "gemini_api_key": "FAKE_SECRET_KEY_1234567890",
                    "pushover_api_token": "aFAKE_PUSHOVER_TOKEN_12345",
                    "pushover_user_key": "uFAKE_PUSHOVER_USER_67890",
                    "telegram_bot_token": "SHOULD_BE_IGNORED",
                }
            )
            if os.name == "posix":  # Windows uses directory ACLs instead of Unix permission bits.
                self.assertEqual(os.stat(sp).st_mode & 0o777, 0o600)
            self.assertEqual(list(sp.parent.glob("*.tmp")), [])
            summary = store.status_summary()
            self.assertTrue(summary["gemini_api_key"]["configured"])
            self.assertTrue(summary["pushover_api_token"]["configured"])
            self.assertTrue(summary["pushover_user_key"]["configured"])
            self.assertNotIn("telegram_bot_token", summary)
            self.assertNotIn("FAKE_SECRET_KEY_1234567890", summary["gemini_api_key"]["masked"])
            redacted = store.redact_text("Fehler mit Key FAKE_SECRET_KEY_1234567890 und uFAKE_PUSHOVER_USER_67890 im Log")
            self.assertNotIn("FAKE_SECRET_KEY_1234567890", redacted)
            self.assertNotIn("uFAKE_PUSHOVER_USER_67890", redacted)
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

        # Fiserv wechselte am 11.11.2025 von NYSE FI zurueck zu Nasdaq FISV
        fisv_old = resolve_stock_metadata(
            {"symbol": "FI", "name": "Fiserv", "isin": "US3377381088", "alpaca_symbol": "FI", "eodhd_symbol": "FI.US"},
            allow_network=False,
            force_refresh=True,
        )
        self.assertEqual(fisv_old["alpaca_symbol"], "FISV")
        self.assertEqual(fisv_old["eodhd_symbol"], "FISV.US")
        self.assertEqual(fisv_old["sec_cik"], "0000798354")

        fisv_tr = resolve_stock_metadata({"symbol": "US3377381088", "name": "Fiserv"}, allow_network=False)
        self.assertEqual(fisv_tr["symbol"], "FISV")
        self.assertEqual(fisv_tr["alpaca_symbol"], "FISV")

        unknown = resolve_stock_metadata({"symbol": "ACME", "name": "Acme Robotics AG"}, allow_network=False)
        self.assertEqual(unknown["symbol"], "ACME")
        self.assertTrue(unknown["gdelt_query"])

    def test_eodhd_same_day_cache_and_alpaca_spy_fallback(self) -> None:
        clear_eodhd_cache()
        calls: list[str] = []
        sample_rows = [
            {"date": "2026-12-03", "close": 510.0, "adjusted_close": 510.0},
            {"date": "2026-12-04", "close": 525.5, "adjusted_close": 525.5},
        ]

        def fake_fetch(url: str, **kwargs):
            calls.append(url)
            return HttpResponse(
                url=url,
                status=200,
                body=json.dumps(sample_rows).encode("utf-8"),
                content_type="application/json",
                elapsed_ms=42,
            )

        with mock.patch("app.providers.fetch_url", side_effect=fake_fetch):
            first = fetch_eodhd_eod("RHM.XETRA", "demo-key", days=35)
            self.assertTrue(first["ok"])
            self.assertEqual(first["units_used"], 1)
            self.assertFalse(first["cached"])
            self.assertTrue(is_eodhd_cached("RHM.XETRA", days=35))
            self.assertTrue(is_eodhd_cached("RHM.XETRA", days=10))

            second = fetch_eodhd_eod("RHM.XETRA", "demo-key", days=35)
            self.assertTrue(second["ok"])
            self.assertEqual(second["units_used"], 0)
            self.assertTrue(second["cached"])
            self.assertEqual(second["metrics"]["latest_close"], 525.5)
            self.assertEqual(len(calls), 1)
        clear_eodhd_cache()

        # Alpaca Health-Check: wenn erstes Portfolio-Symbol (z. B. veraltetes FI) keine Balken liefert,
        # prueft Stonkarr SPY und meldet sauber 'warn' statt irrefuehrend 'error'.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            secrets.save_updates({"alpaca_api_key": "PKTEST", "alpaca_api_secret": "SKTEST"})
            for s in db.list_stocks():
                db.delete_stock(int(s["id"]))
            db.upsert_stock(
                {
                    "symbol": "FI",
                    "name": "Fiserv",
                    "market": "US",
                    "currency": "USD",
                    "alpaca_symbol": "FI",
                    "eodhd_symbol": "FI.US",
                    "enabled": True,
                }
            )

            def fake_alpaca(sym: str, key: str, sec: str, days: int = 45):
                if sym == "FI":
                    return {"ok": False, "error": "Keine Balken erhalten.", "latency_ms": 120}
                return {
                    "ok": True,
                    "latency_ms": 95,
                    "metrics": {"latest_close": 605.25, "latest_date": "2026-12-04"},
                }

            with mock.patch("app.providers.fetch_alpaca_bars", side_effect=fake_alpaca):
                checks = run_provider_health_checks(db, secrets, only_provider="alpaca_basic", simulate=False)
            self.assertEqual(len(checks), 1)
            self.assertEqual(checks[0]["status"], "warn")
            self.assertIn("SPY", checks[0]["summary"])
            self.assertIn("FI", checks[0]["summary"])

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

    def test_gemini_timeout_triggers_clean_fallback_instead_of_crash(self) -> None:
        calls = []

        def fake_fetch(url, **kwargs):
            calls.append(url)
            if "gemini-3.8-flash" in url:
                raise TimeoutError("The read operation timed out")
            body = json.dumps(
                {
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {
                                        "text": json.dumps(
                                            {"macro_summary": "OK", "stock_analyses": [], "new_ideas": []}
                                        )
                                    }
                                ]
                            },
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 20, "thoughtsTokenCount": 5},
                }
            ).encode("utf-8")
            return HttpResponse(url=url, status=200, body=body, content_type="application/json", elapsed_ms=25)

        with mock.patch("app.llm.fetch_url", side_effect=fake_fetch):
            res = analyze_with_gemini(
                "FAKE_KEY",
                {"generated_at": "2026-12-05T15:00:00Z", "macro": {}, "stocks": [], "evidence": []},
                model="gemini-3.8-flash",
                fallback_model="gemini-3.5-flash-lite",
            )
        self.assertTrue(res["ok"])
        self.assertTrue(res.get("fallback_used"))
        self.assertIn("Timeout", res["model_used"])
        self.assertEqual(len([u for u in calls if "gemini-3.8-flash" in u]), 1)
        self.assertEqual(len([u for u in calls if "gemini-3.5-flash-lite" in u]), 1)

    def test_nvidia_sse_streaming_json_and_cross_provider_fallback(self) -> None:
        # 1. Konfigurationsaufloesung (Cross-Provider NVIDIA -> Gemini)
        cfg = resolve_llm_config(
            {
                "llm_primary_provider": "nvidia",
                "llm_primary_model": "nvidia/nemotron-3-ultra-550b-a55b",
                "llm_fallback_provider": "gemini",
                "llm_fallback_model": "gemini-3.8-flash",
                "nvidia_base_url": "https://integrate.api.nvidia.com/v1/",
            }
        )
        self.assertEqual(cfg["primary_provider"], "nvidia")
        self.assertEqual(cfg["primary_model"], "nvidia/nemotron-3-ultra-550b-a55b")
        self.assertEqual(cfg["fallback_provider"], "gemini")
        self.assertEqual(cfg["gemini_model"], "gemini-3.8-flash")
        self.assertEqual(cfg["nvidia_base_url"], "https://integrate.api.nvidia.com/v1")

        # 2. NVIDIA NIM SSE-Stream mit reasoning_content + Markdown-JSON sauber geparst
        sse_events = [
            json.dumps({"choices": [{"delta": {"reasoning_content": "Analyzing balance sheet and filings... "}}]}),
            json.dumps({"choices": [{"delta": {"content": "```json\n{\"market_regime_summary\": \"NVIDIA OK\", "}}]}),
            json.dumps({"choices": [{"delta": {"content": "\"stock_analyses\": [], \"new_ideas\": []}\n```"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 120, "completion_tokens": 45}}),
        ]

        def fake_sse_ok(url: str, **kwargs):
            return SseResponse(url=url, status=200, content_type="text/event-stream", elapsed_ms=180, events=sse_events, raw_body=b"")

        with mock.patch("app.llm.fetch_sse_stream", side_effect=fake_sse_ok):
            res_nv = analyze_with_llm(
                {"generated_at": "2026-12-06T04:00:00Z", "macro": {}, "stocks": [], "evidence": []},
                primary_provider="nvidia",
                primary_model="nvidia/nemotron-3-ultra-550b-a55b",
                fallback_provider="gemini",
                fallback_model="gemini-3.8-flash",
                nvidia_api_key="nvapi-FAKE123456",
                gemini_api_key="AIzaFAKE123456",
            )
        self.assertTrue(res_nv["ok"])
        self.assertEqual(res_nv["provider_used"], "nvidia")
        self.assertEqual(res_nv["parsed"]["market_regime_summary"], "NVIDIA OK")
        self.assertEqual(res_nv["input_tokens"], 120)
        self.assertGreater(res_nv["thinking_tokens"], 0)

        # 3. Cross-Provider-Fallback: NVIDIA Timeout -> automatisch Gemini
        def fake_sse_timeout(url: str, **kwargs):
            raise TimeoutError("The read operation timed out")

        def fake_gemini_fb(url: str, **kwargs):
            body = json.dumps(
                {
                    "candidates": [
                        {
                            "finishReason": "STOP",
                            "content": {
                                "parts": [
                                    {"text": json.dumps({"market_regime_summary": "Gemini Fallback OK", "stock_analyses": [], "new_ideas": []})}
                                ]
                            },
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 60, "candidatesTokenCount": 25, "thoughtsTokenCount": 10},
                }
            ).encode("utf-8")
            return HttpResponse(url=url, status=200, body=body, content_type="application/json", elapsed_ms=55)

        with mock.patch("app.llm.fetch_sse_stream", side_effect=fake_sse_timeout), \
             mock.patch("app.llm.fetch_url", side_effect=fake_gemini_fb):
            res_fb = analyze_with_llm(
                {"generated_at": "2026-12-06T04:00:00Z", "macro": {}, "stocks": [], "evidence": []},
                primary_provider="nvidia",
                primary_model="nvidia/nemotron-3-ultra-550b-a55b",
                fallback_provider="gemini",
                fallback_model="gemini-3.8-flash",
                nvidia_api_key="nvapi-FAKE123456",
                gemini_api_key="AIzaFAKE123456",
            )
        self.assertTrue(res_fb["ok"])
        self.assertTrue(res_fb.get("fallback_used"))
        self.assertEqual(res_fb["provider_used"], "gemini")
        self.assertIn("Fallback via gemini", res_fb["model_used"])
        self.assertEqual(res_fb["parsed"]["market_regime_summary"], "Gemini Fallback OK")

    def test_nvidia_parallel_batching_merges_stocks_in_order(self) -> None:
        stocks = [
            {"symbol": f"S{i}", "name": f"Stock {i}", "evidence_ids": [f"EV-00{i}"]}
            for i in range(1, 8)
        ]
        evidence = [
            {
                "evidence_id": f"EV-00{i}",
                "related_symbol": f"S{i}",
                "source_name": "Reuters",
                "source_type": "news",
                "title": f"News for S{i}",
                "published_at": "2026-12-06",
                "snippet": f"Details S{i}",
                "headline_only": False,
                "likely_paywall": False,
            }
            for i in range(1, 8)
        ]
        pkt = {
            "generated_at": "2026-12-06T12:00:00Z",
            "language": "de",
            "macro": {"regime": "neutral"},
            "macro_evidence_ids": [],
            "stocks": stocks,
            "evidence": evidence,
        }
        seen_batches: list[list[str]] = []

        def fake_sse_batch(url: str, *, json_body=None, **kwargs):
            user_msg = json_body["messages"][1]["content"]
            data_str = user_msg.split("DATA PACKET (JSON):\n", 1)[1]
            sub = json.loads(data_str)
            syms = [s["symbol"] for s in sub["stocks"]]
            seen_batches.append(syms)
            out_obj = {
                "market_regime_summary": "Makro OK" if "S1" in syms else "",
                "stock_analyses": [{"symbol": sym, "suggested_action": "Halten"} for sym in syms],
                "new_ideas": [{"company_name": "ASML", "ticker_hint": "ASML"}] if "S1" in syms else [],
            }
            ev = json.dumps(
                {
                    "choices": [{"delta": {"content": json.dumps(out_obj)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 30},
                }
            )
            return SseResponse(url=url, status=200, content_type="text/event-stream", elapsed_ms=20, events=[ev], raw_body=b"")

        progress_msgs: list[str] = []
        with mock.patch("app.llm.fetch_sse_stream", side_effect=fake_sse_batch), \
             mock.patch("app.llm.time.sleep", return_value=None):
            res = analyze_with_llm(
                pkt,
                primary_provider="nvidia",
                primary_model="nvidia/nemotron-3-ultra-550b-a55b",
                fallback_provider="none",
                fallback_model="",
                thinking_level="HIGH",
                nvidia_api_key="nvapi-FAKE123456",
                timeout_seconds=1200.0,
                progress_callback=progress_msgs.append,
            )
        self.assertTrue(res["ok"])
        self.assertEqual(len(seen_batches), 3)
        self.assertTrue(any("3/3" in m for m in progress_msgs))
        self.assertEqual([a["symbol"] for a in res["parsed"]["stock_analyses"]], [f"S{i}" for i in range(1, 8)])
        self.assertEqual(res["parsed"]["market_regime_summary"], "Makro OK")
        self.assertEqual(len(res["parsed"]["new_ideas"]), 1)
        self.assertEqual(res["input_tokens"], 150)
        self.assertEqual(res["output_tokens"], 90)
        self.assertEqual(resolve_llm_config({})["timeout_minutes"], "20")
        self.assertEqual(resolve_llm_config({"llm_timeout_minutes": 999})["timeout_minutes"], "60")

    def test_dynamic_llm_model_discovery_gemini_and_nvidia(self) -> None:
        clear_models_cache()
        calls: list[str] = []

        def fake_fetch(url: str, **kwargs):
            calls.append(url)
            if "generativelanguage.googleapis.com" in url:
                payload = {
                    "models": [
                        {
                            "name": "models/text-embedding-004",
                            "displayName": "Text Embedding",
                            "supportedGenerationMethods": ["embedContent"],
                        },
                        {
                            "name": "models/gemini-3.5-flash-lite",
                            "displayName": "Gemini 3.5 Flash-Lite",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/gemini-4.5-future-pro",
                            "displayName": "Gemini 4.5 Future Pro",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/gemini-3.8-flash",
                            "displayName": "Gemini 3.8 Flash",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                        {
                            "name": "models/imagen-4.0",
                            "displayName": "Imagen 4",
                            "supportedGenerationMethods": ["generateContent"],
                        },
                    ]
                }
                return HttpResponse(url=url, status=200, body=json.dumps(payload).encode("utf-8"), content_type="application/json", elapsed_ms=30)
            payload = {
                "object": "list",
                "data": [
                    {"id": "nvidia/nv-embedqa-e5-v5"},
                    {"id": "black-forest-labs/flux.1-dev"},
                    {"id": "meta/llama-4-maverick"},
                    {"id": "deepseek-ai/deepseek-v5-future"},
                    {"id": "nvidia/nemotron-3-ultra-550b-a55b"},
                ],
            }
            return HttpResponse(url=url, status=200, body=json.dumps(payload).encode("utf-8"), content_type="application/json", elapsed_ms=35)

        with mock.patch("app.llm.fetch_url", side_effect=fake_fetch):
            g = list_gemini_models("AIzaTESTKEY123456")
            self.assertTrue(g["ok"])
            self.assertTrue(g["live"])
            g_ids = [m["id"] for m in g["models"]]
            self.assertEqual(g_ids, ["gemini-4.5-future-pro", "gemini-3.8-flash", "gemini-3.5-flash-lite"])

            # Zweiter Aufruf kommt aus dem Cache
            g2 = list_gemini_models("AIzaTESTKEY123456")
            self.assertEqual([m["id"] for m in g2["models"]], g_ids)
            self.assertEqual(len(calls), 1)

            n = list_nvidia_models("nvapi-TESTKEY123456")
            self.assertTrue(n["ok"])
            self.assertTrue(n["live"])
            n_ids = [m["id"] for m in n["models"]]
            self.assertEqual(n_ids, ["nvidia/nemotron-3-ultra-550b-a55b", "deepseek-ai/deepseek-v5-future", "meta/llama-4-maverick"])
        clear_models_cache()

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

    def test_auth_manager_setup_login_csrf_and_remember_me_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            auth = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            self.assertFalse(auth.is_initialized())
            setup_key = (root / "setup_key.txt").read_text(encoding="utf-8").strip()

            with self.assertRaises(ValueError):
                auth.setup_admin("admin", "StarkesPasswort123!", "FALSCHER_KEY")

            sid, csrf = auth.setup_admin("admin", "StarkesPasswort123!", setup_key, remember_me=True)
            self.assertTrue(auth.is_initialized())
            self.assertFalse((root / "setup_key.txt").exists())

            # Persistent Cookie hat Max-Age und sessions.json enthaelt nur Hash (kein Klartext-SID)
            hdr_remember = auth.build_set_cookie_header(sid, remember_me=True)
            self.assertIn("Max-Age=7776000", hdr_remember)
            sessions_file = root / "sessions.json"
            self.assertTrue(sessions_file.exists())
            if os.name == "posix":
                self.assertEqual(os.stat(sessions_file).st_mode & 0o777, 0o600)
            self.assertEqual(list(root.glob("*.tmp")), [])
            self.assertNotIn(sid, sessions_file.read_text(encoding="utf-8"))

            cookie = f"stonkarr_session={sid}"
            self.assertTrue(auth.is_request_authorized(cookie, require_csrf=False))
            self.assertFalse(auth.is_request_authorized(cookie, require_csrf=True, csrf_header="wrong"))
            self.assertTrue(auth.is_request_authorized(cookie, require_csrf=True, csrf_header=csrf))

            # Simuliere Container-Neustart: neuer AuthManager liest gespeicherte Session!
            auth_restarted = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            self.assertTrue(auth_restarted.is_request_authorized(cookie, require_csrf=False))
            self.assertTrue(auth_restarted.is_request_authorized(cookie, require_csrf=True, csrf_header=csrf))

            # Abmelden loescht Session auch dauerhaft auf Disk
            auth_restarted.logout(cookie)
            self.assertFalse(auth_restarted.is_request_authorized(cookie, require_csrf=False))
            auth_after_logout = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            self.assertFalse(auth_after_logout.is_request_authorized(cookie, require_csrf=False))

            # Login OHNE Remember-Me: kein Max-Age und ueberlebt keinen Neustart
            sid_short, _ = auth_after_logout.login("admin", "StarkesPasswort123!", remember_me=False)
            hdr_short = auth_after_logout.build_set_cookie_header(sid_short, remember_me=False)
            self.assertNotIn("Max-Age=", hdr_short)
            self.assertTrue(auth_after_logout.is_request_authorized(f"stonkarr_session={sid_short}", require_csrf=False))
            auth_restarted_2 = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            self.assertFalse(auth_restarted_2.is_request_authorized(f"stonkarr_session={sid_short}", require_csrf=False))

    def test_mandatory_auth_rate_limiting_and_password_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # REQUIRE_AUTH=0 in Env darf Auth im Live-Modus niemals deaktivieren
            with mock.patch.dict(os.environ, {"REQUIRE_AUTH": "0"}, clear=False):
                db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=root / "none.sqlite")
                sec = SecretsStore(path=root / "secrets.json")
                ctx_live = AppContext(
                    db=db,
                    secrets=sec,
                    auth=AuthManager(auth_path=root / "a1.json", setup_key_path=root / "k1.txt"),
                    import_dir=root / "imp",
                    demo_mode=False,
                    start_scheduler=False,
                )
                self.assertTrue(ctx_live.auth.require_auth)
                ctx_default = AppContext(db=db, secrets=sec, import_dir=root / "imp", demo_mode=False, start_scheduler=False)
                self.assertTrue(ctx_default.auth.require_auth)
                ctx_demo = AppContext(db=db, secrets=sec, import_dir=root / "imp", demo_mode=True, start_scheduler=False)
                self.assertFalse(ctx_demo.auth.require_auth)

            auth = AuthManager(
                auth_path=root / "auth.json",
                setup_key_path=root / "setup_key.txt",
                require_auth=True,
                rate_limit_max_attempts=3,
                rate_limit_window_seconds=120,
            )
            setup_key = (root / "setup_key.txt").read_text(encoding="utf-8").strip()
            # Passwort-Obergrenze verhindert PBKDF2-DoS
            with self.assertRaises(ValueError):
                auth.setup_admin("admin", "A" * 300, setup_key, client_id="10.0.0.1")

            auth.setup_admin("admin", "ValidPassword2026!", setup_key, remember_me=True, client_id="10.0.0.1")
            self.assertIn("Secure", auth.build_clear_cookie_header(secure=True))
            self.assertNotIn("Secure", auth.build_clear_cookie_header(secure=False))

            # 3 Fehlversuche von 10.0.0.2 -> 4. Versuch wird mit RateLimitError blockiert
            for _ in range(3):
                with self.assertRaises(ValueError):
                    auth.login("admin", "WrongPass!", client_id="10.0.0.2")
            with self.assertRaises(RateLimitError) as rl_ctx:
                auth.login("admin", "ValidPassword2026!", client_id="10.0.0.2")
            self.assertGreaterEqual(rl_ctx.exception.retry_after, 1)

            # Andere Client-IP bleibt unbeeintraechtigt und kann sich anmelden
            sid_ok, _ = auth.login("admin", "ValidPassword2026!", client_id="10.0.0.3")
            self.assertTrue(bool(sid_ok))

    def test_setup_secret_env_var_validation_setup_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)

            # 1. Zu kurzes / Platzhalter- / schwaches SETUP_SECRET wird abgewiesen
            for bad_secret in ("short123", "replace-with-my-random-secret", "aaaaaaaaaaaaaaaaaaaa"):
                auth_bad = AuthManager(
                    auth_path=root / "auth_bad.json",
                    setup_key_path=root / "setup_bad.txt",
                    require_auth=True,
                    setup_secret=bad_secret,
                )
                self.assertFalse((root / "setup_bad.txt").exists())
                st_bad = auth_bad.status()
                self.assertEqual(st_bad["setup_key_source"], "env_invalid")
                self.assertTrue(bool(st_bad["setup_secret_error"]))
                with self.assertRaises(ValueError):
                    auth_bad.setup_admin("admin", "StrongPass2026!", bad_secret)

            # 2. Gultiges generiertes SETUP_SECRET (z. B. 48-stelliges Hex-Secret)
            gen_secret = "9f84c2e17b03a5d6c8f1204b7e3a91d4f6c2e8a0b5179d3c"
            with mock.patch.dict(os.environ, {"SETUP_SECRET": gen_secret}, clear=False):
                auth_env = AuthManager(
                    auth_path=root / "auth_env.json",
                    setup_key_path=root / "setup_env.txt",
                    require_auth=True,
                )
                self.assertFalse((root / "setup_env.txt").exists())
                st_env = auth_env.status()
                self.assertEqual(st_env["setup_key_source"], "env")
                self.assertEqual(st_env["setup_key_file"], "")

                # Falsches Secret wird abgewiesen
                with self.assertRaises(ValueError):
                    auth_env.setup_admin("admin", "StrongPass2026!", "wrong-secret-value-123456")

                # Richtiges SETUP_SECRET schaltet Setup frei & erzeugt persistente 90-Tage-Session
                sid, csrf = auth_env.setup_admin("admin", "StrongPass2026!", gen_secret, remember_me=True)
                self.assertTrue(auth_env.is_initialized())
                self.assertEqual(auth_env.status()["setup_key_source"], "")

                # Erneutes Setup trotz vorhandenem SETUP_SECRET bleibt dauerhaft gesperrt
                with self.assertRaises(ValueError):
                    auth_env.setup_admin("hacker", "OtherPass2026!", gen_secret)

                # SecretsStore maskiert auch SETUP_SECRET in Logs/Fehlermeldungen
                sec_store = SecretsStore(path=root / "secrets.json")
                self.assertNotIn(gen_secret, sec_store.redact_text(f"Fehler mit {gen_secret}"))

            # 3. Neustart OHNE SETUP_SECRET: Admin-Konto & 90-Tage-Session funktionieren weiter!
            auth_after = AuthManager(
                auth_path=root / "auth_env.json",
                setup_key_path=root / "setup_env.txt",
                require_auth=True,
                setup_secret="",
            )
            self.assertTrue(auth_after.is_initialized())
            self.assertTrue(auth_after.is_request_authorized(f"stonkarr_session={sid}", require_csrf=True, csrf_header=csrf))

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

    def test_pushover_digest_action_headlines_no_hold_headline_and_deeplink(self) -> None:
        # Fall 1: Sofortiger Handlungsbedarf (VERKAUF + KAUF) -> klare Headline + Direktlink
        action_run = {
            "id": 42,
            "run_date_local": "2026-12-05",
            "mode": "live",
            "report": {
                "stocks": [
                    {
                        "symbol": "RHM",
                        "status": "Verkauf pruefen",
                        "evidence_score": 7,
                        "is_portfolio_holding": True,
                        "thesis_broken_risk": True,
                        "horizon_5d": {"direction": "negativ", "catalyst_summary": "Exportstopp belastet Ausblick"},
                        "horizon_20d": {"direction": "negativ"},
                    },
                    {
                        "symbol": "NVDA",
                        "status": "Aufstockung pruefen",
                        "evidence_score": 8,
                        "is_portfolio_holding": True,
                        "thesis_broken_risk": False,
                        "horizon_5d": {"direction": "positiv", "catalyst_summary": "Neuer Grossauftrag bestaetigt"},
                        "horizon_20d": {"direction": "positiv"},
                    },
                    {
                        "symbol": "SONY",
                        "status": "Halten",
                        "evidence_score": 6,
                        "is_portfolio_holding": True,
                        "thesis_broken_risk": False,
                        "horizon_5d": {"direction": "neutral"},
                        "horizon_20d": {"direction": "positiv"},
                    },
                ],
                "risk_warnings": [],
                "daily_opportunity_priority": None,
                "new_ideas": [],
            },
        }
        # Default English: Immediate Buy/Sell headline + deep link
        digest_en = format_daily_digest(action_run, external_url="http://192.168.178.50:8088")
        self.assertTrue(digest_en["actionable"])
        self.assertEqual(digest_en["title"], "ACT NOW: SELL RHM | BUY NVDA")
        self.assertIn("CHECK SELL:", digest_en["text"])
        self.assertIn("CHECK BUY / ADD:", digest_en["text"])
        self.assertNotIn("HOLD:", digest_en["text"].upper())
        self.assertEqual(digest_en["url"], "http://192.168.178.50:8088/?run=42")
        self.assertEqual(digest_en["url_title"], "Open report #42 in Stonkarr")
        self.assertLessEqual(len(digest_en["text"]), 1024)

        # German language switch
        digest_de = format_daily_digest(action_run, external_url="http://192.168.178.50:8088", language="de")
        self.assertEqual(digest_de["title"], "HANDELN: VERKAUF RHM | KAUF NVDA")
        self.assertIn("VERKAUF PRUEFEN:", digest_de["text"])
        self.assertIn("KAUF / AUFSTOCKUNG PRUEFEN:", digest_de["text"])
        self.assertNotIn("HALTEN:", digest_de["text"].upper())
        self.assertEqual(digest_de["url_title"], "Bericht #42 in Stonkarr oeffnen")

        # Case 2: Hold-only -> NO Hold / Halten headline!
        hold_run = {
            "id": 43,
            "run_date_local": "2026-12-05",
            "mode": "live",
            "report": {
                "stocks": [
                    {
                        "symbol": "SONY",
                        "status": "Halten",
                        "evidence_score": 5,
                        "is_portfolio_holding": True,
                        "thesis_broken_risk": False,
                        "horizon_5d": {"direction": "neutral"},
                        "horizon_20d": {"direction": "positiv"},
                    },
                ],
                "risk_warnings": [],
                "daily_opportunity_priority": None,
                "new_ideas": [],
            },
        }
        hold_digest = format_daily_digest(hold_run, external_url="http://192.168.178.50:8088")
        self.assertFalse(hold_digest["actionable"])
        self.assertNotIn("hold", hold_digest["title"].lower())
        self.assertIn("05-12-2026", hold_digest["title"])  # 24h / DD-MM-YYYY Format!
        self.assertNotIn("HOLD:", hold_digest["text"].upper())
        self.assertEqual(hold_digest["url"], "http://192.168.178.50:8088/?run=43")

        hold_digest_de = format_daily_digest(hold_run, external_url="http://192.168.178.50:8088", language="de")
        self.assertNotIn("halten", hold_digest_de["title"].lower())
        self.assertIn("Kein Handlungsbedarf", hold_digest_de["title"])

    def test_pushover_wire_format_priority_and_idempotency(self) -> None:
        captured_requests = []

        def fake_fetch(url, **kwargs):
            captured_requests.append((url, kwargs))
            return HttpResponse(
                url=url,
                status=200,
                body=b'{"status":1,"request":"po-req-999"}',
                content_type="application/json",
                elapsed_ms=15,
            )

        with mock.patch("app.notifications.fetch_url", side_effect=fake_fetch):
            res = send_pushover(
                "aTESTTOKEN",
                "uTESTUSER",
                "HANDELN: KAUF NVDA",
                "KAUF / AUFSTOCKUNG PRUEFEN:\n• NVDA (8/10)",
                url="http://192.168.178.50:8088/?run=7",
                url_title="Bericht #7 in Stonkarr oeffnen",
                device="iphone",
                priority=1,
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["external_id"], "po-req-999")
        self.assertEqual(captured_requests[0][0], "https://api.pushover.net/1/messages.json")
        body_str = captured_requests[0][1]["raw_body"].decode("utf-8")
        self.assertIn("url=http%3A%2F%2F192.168.178.50%3A8088%2F%3Frun%3D7", body_str)
        self.assertIn("priority=1", body_str)
        self.assertIn("device=iphone", body_str)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            secrets.save_updates({"pushover_api_token": "aTESTTOKEN", "pushover_user_key": "uTESTUSER"})
            db.update_settings(
                {
                    "notifications_enabled": True,
                    "notify_mode": "daily_digest",
                    "pushover_priority": 0,
                    "pushover_high_priority_on_action": True,
                    "external_base_url": "http://192.168.178.50:8088",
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
                run_date_local="2026-12-05",
            )

            sent_calls = []

            def fake_pushover(*args, **kwargs):
                sent_calls.append((args, kwargs))
                return {"ok": True, "external_id": "po-123"}

            with mock.patch("app.notifications.send_pushover", side_effect=fake_pushover):
                r1 = dispatch_report_notifications(db, secrets, saved, force_test=False)
                r2 = dispatch_report_notifications(db, secrets, saved, force_test=False)

            self.assertEqual(len(r1), 1)
            self.assertEqual(r1[0]["channel"], "pushover")
            self.assertEqual(r1[0]["status"], "sent")
            self.assertEqual(r1[0]["url"], f"http://192.168.178.50:8088/?run={saved['id']}")
            self.assertEqual(len(r2), 0)  # Idempotenz verhindert Doppelversand!
            self.assertEqual(len(sent_calls), 1)
            # Bei Demo-Lauf mit Handlungsbedarf wird Prioritaet automatisch auf 1 erhoeht
            if format_daily_digest(saved)["actionable"]:
                self.assertEqual(sent_calls[0][1]["priority"], 1)

    def test_trade_republic_csv_parser_watch_folder_and_auto_delete(self) -> None:
        # Exaktes Trade-Republic-Format (inkl. komplett gequoteter Zeilen, Teilzeitraum mit Dividende & Verkauf)
        sample_tr_csv = "\n".join(
            [
                '"datetime,""date"",""account_type"",""category"",""type"",""asset_class"",""name"",""symbol"",""shares"",""price"",""amount"",""fee"",""tax"",""currency"",""original_amount"",""original_currency"",""fx_rate"",""description"",""transaction_id"",""counterparty_name"",""counterparty_iban"",""payment_reference"",""mcc_code"""',
                '"2026-09-02T14:37:17.573Z,""2026-09-02"",""DEFAULT"",""TRADING"",""BUY"",""FUND"",""MSCI ACWI USD (Acc)"",""IE00B6R52259"",""4.5"",""100.0"",""-450.00"","""","""",""EUR"","""","""","""",""Savings plan execution"",""tx1"","""","""","""","""""',
                '"2026-09-07T02:02:48Z,""2026-09-07"",""DEFAULT"",""CASH"",""TRANSFER_INBOUND"","""",""Max Mustermann"","""","""","""",""1000.00"","""","""",""EUR"","""","""","""",""Incoming transfer"",""tx2"",""Max Mustermann"",""DE89370400440532013000"","""","""""',
                '"2026-11-09T16:35:53Z,""2026-11-09"",""DEFAULT"",""TRADING"",""SELL"",""STOCK"",""SAP"",""DE0007164600"",""-10.0"",""210.0"",""2100.00"",""-1.00"",""-100.00"",""EUR"","""","""","""",""Sell trade DE0007164600 SAP SE, quantity: 10"",""tx3"","""","""","""","""""',
                '"2026-11-09T16:36:59Z,""2026-11-09"",""DEFAULT"",""TRADING"",""BUY"",""STOCK"",""NVIDIA"",""US67066G1040"",""12.0"",""150.0"",""-1800.00"",""-1.00"","""",""EUR"","""","""","""",""Buy trade US67066G1040 NVIDIA CORP., quantity: 12"",""tx4"","""","""","""","""""',
                '"2026-11-12T14:53:14Z,""2026-11-12"",""DEFAULT"",""TRADING"",""BUY"",""STOCK"",""Rheinmetall"",""DE0007030009"",""5.0"",""750.0"",""-3750.00"",""-1.00"","""",""EUR"","""","""","""",""Buy trade DE0007030009 RHEINMETALL AG, quantity: 5"",""tx5"","""","""","""","""""',
                '"2026-11-15T10:15:00Z,""2026-11-15"",""DEFAULT"",""TRADING"",""BUY"",""STOCK"",""AMD"",""US0079031078"",""8.0"",""140.0"",""-1120.00"",""-1.00"","""",""EUR"","""","""","""",""Buy trade US0079031078 AMD, quantity: 8"",""tx5b"","""","""","""","""""',
                '"2026-12-05T03:47:24Z,""2026-12-04"",""DEFAULT"",""CASH"",""DIVIDEND"",""STOCK"",""Sony"",""JP3435000009"",""50.0"","""",""9.50"","""",""-1.20"",""EUR"",""1600"",""JPY"",""0.006"",""Cash Dividend for ISIN JP3435000009"",""tx6"","""","""","""","""""',
            ]
        )

        parsed = parse_trade_republic_csv(sample_tr_csv, include_funds=False)
        active_isins = {i["isin"] for i in parsed["active_holdings"]}
        sold_isins = {i["isin"] for i in parsed["sold_holdings"]}
        self.assertEqual(active_isins, {"US67066G1040", "DE0007030009", "US0079031078", "JP3435000009"})
        self.assertEqual(sold_isins, {"DE0007164600"})
        self.assertEqual(parsed["ignored_funds_count"], 1)
        # Strikt datensparsam: keine Namen, IBANs, Euro-Betraege oder Stueckzahlen im Output!
        parsed_json = json.dumps(parsed)
        self.assertNotIn("Mustermann", parsed_json)
        self.assertNotIn("DE89370400440532013000", parsed_json)
        self.assertNotIn("3750", parsed_json)
        self.assertNotIn("shares", parsed_json)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            imp_dir = root / "import"
            imp_dir.mkdir()
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            # SAP vorher als aktiv anlegen (muss durch SELL deaktiviert werden) + halb-leere Aktie (muss auto-ergaenzt werden!)
            db.upsert_stock({"symbol": "SAP", "name": "SAP SE", "isin": "DE0007164600", "enabled": True})
            db.upsert_stock({"symbol": "MIGA", "name": "Strategy", "alpaca_symbol": "", "sec_cik": "", "enabled": True})

            csv_file = imp_dir / "tr_export.csv"
            csv_file.write_text(sample_tr_csv, encoding="utf-8")
            results = scan_import_directory(db, secrets, imp_dir, allow_network=False, min_file_age_seconds=0.0)
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0]["ok"])
            self.assertGreater(results[0]["enriched_count"], 0)
            # Sicherheitsgarantie: CSV-Datei MUSS sofort geloescht worden sein!
            self.assertFalse(csv_file.exists())

            by_sym = {s["symbol"]: s for s in db.list_stocks()}
            self.assertTrue(by_sym["NVDA"]["enabled"])
            self.assertEqual(by_sym["NVDA"]["isin"], "US67066G1040")
            self.assertTrue(by_sym["RHM"]["enabled"])
            self.assertTrue(by_sym["SONY"]["enabled"])
            self.assertEqual(by_sym["SONY"]["isin"], "JP3435000009")
            self.assertEqual(by_sym["SONY"]["sec_cik"], "0000313838")
            self.assertIn("AMD", by_sym)
            self.assertEqual(by_sym["AMD"]["alpaca_symbol"], "AMD")
            self.assertEqual(by_sym["AMD"]["sec_cik"], "0000002488")
            self.assertEqual(by_sym["MIGA"]["alpaca_symbol"], "MSTR")  # Automatisch ergaenzt!
            self.assertFalse(by_sym["SAP"]["enabled"])  # Verkauft -> deaktiviert!

            # Auch kaputte CSV im Watch-Ordner wird sofort geloescht
            bad_csv = imp_dir / "broken.csv"
            bad_csv.write_text("keine,gueltigen,spalten\n1,2,3\n", encoding="utf-8")
            bad_res = scan_import_directory(db, secrets, imp_dir, allow_network=False, min_file_age_seconds=0.0)
            self.assertEqual(len(bad_res), 1)
            self.assertFalse(bad_res[0]["ok"])
            self.assertFalse(bad_csv.exists())

            # Import-Protokoll enthaelt keine privaten Daten
            hist_blob = json.dumps(db.list_import_history())
            self.assertNotIn("Mustermann", hist_blob)
            self.assertNotIn("DE89370400440532013000", hist_blob)
            self.assertNotIn("3750", hist_blob)


class TestHTTPServerEndToEnd(unittest.TestCase):
    def test_full_auth_stock_demo_run_and_backup_flow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = AppDatabase(db_path=root / "app.sqlite", backups_dir=root / "backups", legacy_spike_db=None)
            secrets = SecretsStore(path=root / "secrets.json")
            auth = AuthManager(auth_path=root / "auth.json", setup_key_path=root / "setup_key.txt", require_auth=True)
            imp_dir = root / "import"
            imp_dir.mkdir()
            ctx = AppContext(db=db, secrets=secrets, auth=auth, import_dir=imp_dir, demo_mode=False, start_scheduler=False)
            server, _ = create_server(host="127.0.0.1", port=0, ctx=ctx)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"

            try:
                # 1. Health-, Asset- & Icon-Endpunkte ohne Login + Security-Header pruefen
                for pub_path in ("/", "/theme-init.js", "/health/live", "/health/ready", "/icon.svg", "/icon.png", "/apple-touch-icon.png", "/favicon.ico", "/manifest.webmanifest"):
                    with urllib.request.urlopen(f"{base}{pub_path}", timeout=3) as r:
                        self.assertEqual(r.status, 200, msg=f"Failed {pub_path}")
                        self.assertGreater(len(r.read()), 10)
                        self.assertIn("script-src 'self'", r.headers.get("Content-Security-Policy", ""))
                        self.assertEqual(r.headers.get("X-Frame-Options"), "DENY")
                        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
                        self.assertEqual(r.headers.get("Referrer-Policy"), "no-referrer")
                        self.assertIn("camera=()", r.headers.get("Permissions-Policy", ""))
                        self.assertEqual(r.headers.get("Server"), "Stonkarr")
                        if pub_path in ("/icon.svg", "/icon.png", "/apple-touch-icon.png", "/favicon.ico"):
                            self.assertEqual(r.headers.get("Cross-Origin-Resource-Policy"), "cross-origin")
                        else:
                            self.assertEqual(r.headers.get("Cross-Origin-Resource-Policy"), "same-origin")
                req_https = urllib.request.Request(f"{base}/health/live", headers={"X-Forwarded-Proto": "https"})
                with urllib.request.urlopen(req_https, timeout=3) as r:
                    self.assertIn("max-age=", r.headers.get("Strict-Transport-Security", ""))
                req_head = urllib.request.Request(f"{base}/icon.png", method="HEAD")
                with urllib.request.urlopen(req_head, timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(r.headers.get("Content-Type"), "image/png")
                    self.assertGreater(int(r.headers.get("Content-Length", "0")), 1000)

                # 2. Geschuetzte Route liefert 401 vor Login
                with self.assertRaises(urllib.error.HTTPError) as err_ctx:
                    urllib.request.urlopen(f"{base}/api/v1/state", timeout=3)
                self.assertEqual(err_ctx.exception.code, 401)
                with self.assertRaises(urllib.error.HTTPError) as journal_error:
                    urllib.request.urlopen(f"{base}/api/v1/forecasts", timeout=3)
                self.assertEqual(journal_error.exception.code, 401)

                # 3. Einmal-Setup mit Setup-Key & Remember-Me
                setup_key = (root / "setup_key.txt").read_text(encoding="utf-8").strip()
                req_setup = urllib.request.Request(
                    f"{base}/api/v1/auth/setup",
                    data=json.dumps(
                        {
                            "username": "admin",
                            "password": "SicheresTestPasswort2026",
                            "setup_key": setup_key,
                            "remember_me": True,
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_setup, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    set_cookie = r.headers.get("Set-Cookie", "")
                    self.assertIn("Max-Age=7776000", set_cookie)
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

                # 7. Pushover-Einstellungen + Test-Push mit klickbarem Link zum Lauf
                req_sec = urllib.request.Request(
                    f"{base}/api/v1/secrets",
                    data=json.dumps({"pushover_api_token": "aTESTTOKEN", "pushover_user_key": "uTESTUSER"}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_sec, timeout=5) as r:
                    self.assertEqual(r.status, 200)

                req_set = urllib.request.Request(
                    f"{base}/api/v1/settings",
                    data=json.dumps(
                        {
                            "ui_language": "de",
                            "notifications_enabled": True,
                            "external_base_url": "http://192.168.178.50:8088",
                        }
                    ).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_set, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(json.loads(r.read().decode("utf-8"))["settings"]["ui_language"], "de")

                with urllib.request.urlopen(f"{base}/api/v1/auth/status", timeout=3) as r:
                    self.assertEqual(json.loads(r.read().decode("utf-8"))["ui_language"], "de")

                pushed = []

                def fake_push(*args, **kwargs):
                    pushed.append((args, kwargs))
                    return {"ok": True, "external_id": "po-e2e"}

                with mock.patch("app.notifications.send_pushover", side_effect=fake_push):
                    req_push = urllib.request.Request(
                        f"{base}/api/v1/notifications/test",
                        data=b"{}",
                        headers=auth_headers,
                        method="POST",
                    )
                    with urllib.request.urlopen(req_push, timeout=5) as r:
                        self.assertEqual(r.status, 200)
                        push_res = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(push_res["results"][0]["status"], "sent")
                        self.assertEqual(
                            push_res["results"][0]["url"],
                            f"http://192.168.178.50:8088/?run={run_data['id']}",
                        )
                self.assertEqual(len(pushed), 1)
                self.assertEqual(pushed[0][1]["url"], f"http://192.168.178.50:8088/?run={run_data['id']}")

                # 7b. Separate KI-Tests fuer Gemini & NVIDIA NIM + manueller Live-Lauf mit Pushover
                req_keys = urllib.request.Request(
                    f"{base}/api/v1/secrets",
                    data=json.dumps({"gemini_api_key": "AIzaDUMMYKEY123456", "nvidia_api_key": "nvapi-DUMMYKEY123456"}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_keys, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    sec_summary = json.loads(r.read().decode("utf-8"))["secrets"]
                    self.assertTrue(sec_summary["nvidia_api_key"]["configured"])
                    self.assertNotIn("DUMMYKEY", sec_summary["nvidia_api_key"]["masked"])

                def fake_ping_llm(provider, api_key, *, model, **kwargs):
                    return {
                        "ok": True,
                        "provider_used": provider,
                        "model_used": model,
                        "latency_ms": 123,
                        "input_tokens": 20,
                        "output_tokens": 12,
                        "thinking_tokens": 4,
                    }

                with mock.patch("app.server.ping_llm_provider", side_effect=fake_ping_llm):
                    for prov, mod in (("gemini", "gemini-3.8-flash"), ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")):
                        req_t = urllib.request.Request(
                            f"{base}/api/v1/llm/test",
                            data=json.dumps({"provider": prov, "model": mod}).encode("utf-8"),
                            headers=auth_headers,
                            method="POST",
                        )
                        with urllib.request.urlopen(req_t, timeout=5) as r:
                            self.assertEqual(r.status, 200)
                            td_res = json.loads(r.read().decode("utf-8"))
                            self.assertTrue(td_res["result"]["ok"])
                            self.assertEqual(td_res["result"]["provider"], prov)
                            self.assertEqual(td_res["result"]["model"], mod)

                # SSRF-Schutz blockiert interne nvidia_base_url
                req_bad_url = urllib.request.Request(
                    f"{base}/api/v1/llm/test",
                    data=json.dumps({"provider": "nvidia", "model": "x", "base_url": "http://127.0.0.1:9999/v1"}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as ssrf_ctx:
                    urllib.request.urlopen(req_bad_url, timeout=5)
                self.assertEqual(ssrf_ctx.exception.code, 400)

                # Dynamische Modell-Liste ueber API (inkl. SSRF-Schutz auf base_url)
                with mock.patch(
                    "app.server.list_gemini_models",
                    return_value={"ok": True, "live": True, "provider": "gemini", "count": 1, "models": [{"id": "gemini-4-hydrogen", "label": "Gemini 4 Hydrogen"}], "error": ""},
                ), mock.patch(
                    "app.server.list_nvidia_models",
                    return_value={"ok": True, "live": True, "provider": "nvidia", "count": 1, "models": [{"id": "nvidia/nemotron-3-ultra-550b-a55b", "label": "nvidia/nemotron-3-ultra-550b-a55b"}], "error": ""},
                ):
                    req_mods = urllib.request.Request(f"{base}/api/v1/llm/models?refresh=1", headers=auth_headers, method="GET")
                    with urllib.request.urlopen(req_mods, timeout=5) as r:
                        self.assertEqual(r.status, 200)
                        m_res = json.loads(r.read().decode("utf-8"))
                        self.assertEqual(m_res["gemini"]["models"][0]["id"], "gemini-4-hydrogen")
                        self.assertEqual(m_res["nvidia"]["models"][0]["id"], "nvidia/nemotron-3-ultra-550b-a55b")

                req_bad_mods = urllib.request.Request(
                    f"{base}/api/v1/llm/models?base_url=http://127.0.0.1:8080/v1",
                    headers=auth_headers,
                    method="GET",
                )
                with self.assertRaises(urllib.error.HTTPError) as ssrf_m_ctx:
                    urllib.request.urlopen(req_bad_mods, timeout=5)
                self.assertEqual(ssrf_m_ctx.exception.code, 400)

                def fake_live_llm(pkt, **kwargs):
                    res = simulate_demo_analysis(pkt)
                    res["provider_used"] = kwargs.get("primary_provider", "gemini")
                    res["model_used"] = kwargs.get("primary_model", "gemini-3.8-flash")
                    return res

                with mock.patch("app.server.build_live_evidence_packet", side_effect=lambda d, s, **kw: build_demo_evidence_packet(d)), \
                     mock.patch("app.server.analyze_with_llm", side_effect=fake_live_llm), \
                     mock.patch("app.notifications.send_pushover", side_effect=fake_push):
                    req_live = urllib.request.Request(
                        f"{base}/api/v1/runs",
                        data=json.dumps({"mode": "live"}).encode("utf-8"),
                        headers=auth_headers,
                        method="POST",
                    )
                    with urllib.request.urlopen(req_live, timeout=10) as r:
                        self.assertEqual(r.status, 201)
                        live_res = json.loads(r.read().decode("utf-8"))
                        live_id = live_res["run"]["id"]
                        self.assertEqual(len(live_res["notifications"]), 1)
                        self.assertEqual(live_res["notifications"][0]["status"], "sent")
                        self.assertEqual(
                            live_res["notifications"][0]["url"],
                            f"http://192.168.178.50:8088/?run={live_id}",
                        )
                self.assertEqual(len(pushed), 2)

                live_run = live_res["run"]
                symbol = live_run["report"]["stocks"][0]["symbol"]
                filtered = urllib.parse.urlencode({"model": live_run["model_used"], "symbol": symbol})
                req = urllib.request.Request(f"{base}/api/v1/forecasts?{filtered}", headers=auth_headers)
                with urllib.request.urlopen(req, timeout=5) as r:
                    page = json.load(r)
                    self.assertEqual(len(page["forecasts"]), 2)
                    self.assertFalse(page["more"])
                    self.assertEqual(page["forecast_stats"]["h5d"]["total_live_forecasts"], 1)
                    self.assertEqual({f["run_id"] for f in page["forecasts"]}, {live_id})
                    self.assertEqual({f["symbol"] for f in page["forecasts"]}, {symbol})
                self.assertEqual(len(live_run["forecasts"]), len(live_run["report"]["stocks"]) * 2)

                # 7c. Asynchroner Lauf (202 Accepted + Status-Polling ohne Browser-Timeout)
                req_async = urllib.request.Request(
                    f"{base}/api/v1/runs",
                    data=json.dumps({"mode": "demo", "async": True}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_async, timeout=5) as r:
                    self.assertEqual(r.status, 202)
                    acc = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(acc["accepted"])

                async_done = None
                for _ in range(30):
                    req_st = urllib.request.Request(f"{base}/api/v1/runs/status", headers=auth_headers, method="GET")
                    with urllib.request.urlopen(req_st, timeout=5) as r:
                        st = json.loads(r.read().decode("utf-8"))
                        if not st.get("running"):
                            async_done = st
                            break
                    threading.Event().wait(0.05)
                self.assertIsNotNone(async_done)
                self.assertEqual(async_done["error"], "")
                self.assertIsNotNone(async_done["run_id"])

                # 7d. Einstellbares KI-Timeout (Standard 20 Min., gueltig 1..60) & active_run im State
                req_to_ok = urllib.request.Request(
                    f"{base}/api/v1/settings",
                    data=json.dumps({"llm_timeout_minutes": 25}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_to_ok, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(json.loads(r.read().decode("utf-8"))["settings"]["llm_timeout_minutes"], 25)

                req_to_bad = urllib.request.Request(
                    f"{base}/api/v1/settings",
                    data=json.dumps({"llm_timeout_minutes": 999}).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as to_ctx:
                    urllib.request.urlopen(req_to_bad, timeout=5)
                self.assertEqual(to_ctx.exception.code, 400)

                req_state2 = urllib.request.Request(f"{base}/api/v1/state", headers=auth_headers, method="GET")
                with urllib.request.urlopen(req_state2, timeout=5) as r:
                    st2 = json.loads(r.read().decode("utf-8"))
                    self.assertIn("active_run", st2)
                    self.assertFalse(st2["active_run"]["running"])

                # 8. Trade-Republic CSV Watch-Ordner Scan via API (und sofortige Loeschung)
                watch_csv = imp_dir / "auto.csv"
                watch_csv.write_text(
                    "datetime,date,account_type,category,type,asset_class,name,symbol,shares,price,amount,currency\n"
                    "2026-12-01T10:00:00Z,2026-12-01,DEFAULT,TRADING,BUY,STOCK,Palantir,US69608A1088,5,60,-300,EUR\n",
                    encoding="utf-8",
                )
                req_scan = urllib.request.Request(f"{base}/api/v1/import/scan", data=b"{}", headers=auth_headers, method="POST")
                with urllib.request.urlopen(req_scan, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    scan_data = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(scan_data["processed_files"], 1)
                    self.assertTrue(scan_data["results"][0]["ok"])
                self.assertFalse(watch_csv.exists())

                # 9. Manuelles Online-Backup via API
                req_bk = urllib.request.Request(f"{base}/api/v1/backups", data=b"{}", headers=auth_headers, method="POST")
                with urllib.request.urlopen(req_bk, timeout=5) as r:
                    self.assertEqual(r.status, 201)
                    bk = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(bk["backup"]["filename"].startswith("app-manual-"))
                    self.assertGreaterEqual(len(bk["backups"]), 1)

                # 10. Logout erfordert CSRF-Token bei aktiver Session und meldet sauber ab
                req_lo_no_csrf = urllib.request.Request(
                    f"{base}/api/v1/auth/logout",
                    data=b"{}",
                    headers={"Content-Type": "application/json", "Cookie": cookie_pair},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as lo_err:
                    urllib.request.urlopen(req_lo_no_csrf, timeout=3)
                self.assertEqual(lo_err.exception.code, 401)

                req_lo_ok = urllib.request.Request(
                    f"{base}/api/v1/auth/logout",
                    data=b"{}",
                    headers={**auth_headers, "X-Forwarded-Proto": "https"},
                    method="POST",
                )
                with urllib.request.urlopen(req_lo_ok, timeout=3) as r:
                    self.assertEqual(r.status, 200)
                    clear_hdr = r.headers.get("Set-Cookie", "")
                    self.assertIn("Max-Age=0", clear_hdr)
                    self.assertIn("Secure", clear_hdr)

                # 11. HTTPS-Login setzt Secure-Cookie + Brute-Force-Rate-Limit liefert 429 + Retry-After
                req_https_login = urllib.request.Request(
                    f"{base}/api/v1/auth/login",
                    data=json.dumps({"username": "admin", "password": "SicheresTestPasswort2026", "remember_me": True}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "X-Forwarded-Proto": "https"},
                    method="POST",
                )
                with urllib.request.urlopen(req_https_login, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn("Secure", r.headers.get("Set-Cookie", ""))

                for _ in range(5):
                    req_bad_pw = urllib.request.Request(
                        f"{base}/api/v1/auth/login",
                        data=json.dumps({"username": "admin", "password": "FalschesPasswort"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as bad_ctx:
                        urllib.request.urlopen(req_bad_pw, timeout=5)
                    self.assertEqual(bad_ctx.exception.code, 400)

                req_rate_limited = urllib.request.Request(
                    f"{base}/api/v1/auth/login",
                    data=json.dumps({"username": "admin", "password": "SicheresTestPasswort2026"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as rl_http_ctx:
                    urllib.request.urlopen(req_rate_limited, timeout=5)
                self.assertEqual(rl_http_ctx.exception.code, 429)
                self.assertTrue(int(rl_http_ctx.exception.headers.get("Retry-After", "0")) >= 1)
            finally:
                server.shutdown()
                ctx.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
