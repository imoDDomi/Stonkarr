"""Deterministic journal tests. Prices and account settings here are synthetic."""

import datetime as dt
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from app import migrations
from app.config import ADDITIONAL_SOURCES
from app.forecasts import exposure, outcome
from app.http_utils import HttpResponse
from app.providers import _daily_prices, capture_reference_quotes
from app.scheduler import DailyScheduler, evaluate_due_forecasts
from app.secrets_store import SecretsStore
from app.storage import AppDatabase


START = "2024-01-02"
# A missing public holiday, weekends and extra sessions after the horizons.
SESSIONS = [
    "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09",
    "2024-01-10", "2024-01-11", "2024-01-12", "2024-01-16", "2024-01-17",
    "2024-01-18", "2024-01-19", "2024-01-22", "2024-01-23", "2024-01-24",
    "2024-01-25", "2024-01-26", "2024-01-29", "2024-01-30", "2024-01-31",
    "2024-02-01",
]


def series(start=100, fifth=110, twentieth=90):
    return {**dict.fromkeys(reversed(SESSIONS), 102), START: start, SESSIONS[4]: fifth,
            SESSIONS[19]: twentieth, SESSIONS[-1]: 150}


def stock(symbol="AAA", action="Kauf pruefen", *, held=False, us=True):
    return {
        "symbol": symbol, "name": symbol, "status": action, "is_portfolio_holding": held,
        "price_data": {"status": "ok", "latest_date": START, "latest_close": 100,
                       "provider_symbol": symbol if us else symbol + ".XETRA",
                       "provider": "alpaca_basic_sip" if us else "eodhd_free",
                       "currency": "USD" if us else "EUR"},
        "horizon_5d": {"direction": "positiv", "catalyst_summary": "New product"},
        "horizon_20d": {"direction": "negativ", "catalyst_summary": "Cost pressure"},
    }


def save(db, stocks, mode="live", status="ok", model="test-model"):
    with mock.patch("app.storage.utc_now_iso", return_value=START + "T21:40:00Z"):
        return db.save_analysis_run(
            mode=mode, model_used=model, thinking_level="HIGH", status=status,
            stocks_count=len(stocks), evidence_count=0, paywall_ratio=0, validation_issues_count=0,
            latency_ms=0, input_tokens=0, output_tokens=0, thinking_tokens=0, macro={}, evidence={},
            report={"stocks": stocks}, run_date_local=START,
        )


class TestForecasts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = (self.root / "app.sqlite", self.root / "backups", None)
        self.db = AppDatabase(*self.args)
        self.secrets = SecretsStore(self.root / "secrets.json")
        self.secrets.save_updates({"alpaca_api_key": "test-key", "alpaca_api_secret": "test-secret",
                                   "eodhd_api_key": "test-eod"})

    def test_exact_sessions_after_delay_and_immutable_across_restarts(self):
        first = save(self.db, [stock()])
        second = save(self.db, [stock()])
        save(self.db, [stock()], mode="demo")
        save(self.db, [stock()], status="error")
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(len(self.db.list_forecasts()), 6)
        # No AAA in today's stock list. The archived provider instrument wins.
        with mock.patch("app.scheduler.fetch_alpaca_bars", return_value={"ok": True, "daily_closes": series()}) as fetch:
            self.assertEqual(evaluate_due_forecasts(self.db, self.secrets), 4)
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.args[0], "AAA")
            self.assertGreater(fetch.call_args.kwargs["days"], 35)
            self.assertEqual(evaluate_due_forecasts(self.db, self.secrets), 0)
            fetch.assert_called_once()
        restored = AppDatabase(*self.args)
        run = restored.get_analysis_run(first["id"])
        self.assertEqual(run["report"], first["report"])
        five, twenty = run["forecasts"]
        self.assertEqual((five["reference_price"], five["reference_date"]), (100, START))
        self.assertEqual((five["outcome_date"], five["outcome_hit"], five["strategy_return_pct"]),
                         ("2024-01-09", 1, 10))
        self.assertEqual((twenty["outcome_date"], twenty["outcome_hit"], twenty["strategy_return_pct"]),
                         ("2024-01-31", 1, -10))
        self.assertEqual(restored.get_forecast_stats()["h5d"]["complete_runs"], 2)
        self.assertEqual(restored.get_forecast_stats()["h20d"]["hit_rate_pct"], 100)
        self.assertEqual(restored.get_today_usage()["alpaca"]["requests_count"], 1)

    def test_filter_includes_the_same_model_used_as_a_fallback(self):
        save(self.db, [stock()])
        label = "test-model (Fallback via gemini nach Timeout auf gemini:primary)"
        retry = save(self.db, [stock()], model=label)
        save(self.db, [stock()], model="another")
        self.assertEqual(self.db.forecast_models(), ["another", "test-model"])
        self.assertEqual(len(self.db.list_forecasts(model="test-model")), 4)
        self.assertEqual(self.db.get_forecast_stats(model="test-model")["h5d"]["total_live_forecasts"], 2)
        self.assertEqual(self.db.get_analysis_run(retry["id"])["model_used"], label)

    def test_actions_and_complete_basket_only(self):
        sell = stock("BBB", "Verkauf pruefen", held=True)
        sell["horizon_5d"]["direction"] = "negativ"
        hold = stock("CCC", "Halten", held=True)
        hold["horizon_5d"]["direction"] = "neutral"
        wait = stock("DDD", "Beobachten")
        wait["horizon_5d"]["direction"] = "unklar"
        run = save(self.db, [stock(), sell, hold, wait])
        self.assertEqual(exposure(stock(action="Aufstockung pruefen", held=True)), 100)
        self.assertIsNone(exposure(stock(action="Halten")))
        self.assertIsNone(exposure(stock(action="Abwarten")))
        cache = {("alpaca_basic_sip", s): series(fifth=f)
                 for s, f in (("AAA", 112), ("BBB", 70), ("DDD", 185))}
        cache[("alpaca_basic_sip", "CCC")] = {START: 100}
        self.assertEqual(evaluate_due_forecasts(self.db, self.secrets, histories=cache), 6)
        self.assertIsNone(self.db.get_forecast_stats()["h5d"]["strategy_return_pct"])
        cache[("alpaca_basic_sip", "CCC")] = series(fifth=94)
        self.assertEqual(evaluate_due_forecasts(self.db, self.secrets, histories=cache), 2)
        metrics = self.db.get_analysis_run(run["id"])["forecast_stats"]["h5d"]
        self.assertEqual(metrics["directional_evaluated_count"], 2)
        self.assertEqual(metrics["hit_rate_pct"], 100)
        self.assertEqual(metrics["strategy_return_pct"], 2)  # (12 + 0 - 6) / 3
        self.assertEqual(metrics["benchmark_return_pct"], -8)
        self.assertEqual(self.db.get_forecast_stats("BBB")["h5d"]["strategy_return_pct"], 0)
        self.assertIsNone(self.db.get_forecast_stats("DDD")["h5d"]["strategy_return_pct"])
        save(self.db, [stock()])
        evaluate_due_forecasts(self.db, self.secrets, histories=cache)
        self.assertEqual(self.db.get_forecast_stats()["h5d"]["strategy_return_pct"], 7)

    def test_split_delayed_reference_incomplete_series_and_no_fabricated_hit(self):
        fc = save(self.db, [stock()])["forecasts"][0]
        today = dt.date(2024, 2, 1)
        closes = series(start=50, fifth=55)
        result = outcome(fc, closes, today)
        self.assertEqual(result["adjusted_reference_price"], 50)
        self.assertEqual(result["outcome_return_pct"], 10)
        self.assertEqual(fc["reference_price"], 100)
        self.assertIsNone(outcome(fc, closes, dt.date(2024, 1, 8)))
        self.assertIsNone(outcome(fc, {**closes, START: None}, today))
        self.assertIsNone(outcome(fc, {**closes, SESSIONS[4]: 0}, today))
        self.assertEqual(outcome(fc, series(fifth=99), today)["outcome_hit"], 0)
        self.assertEqual(outcome(fc, series(fifth=100), today)["outcome_hit"], 0)
        fc["created_at"] = SESSIONS[0] + "T12:00:00Z"
        self.assertEqual(outcome(fc, closes, today)["outcome_date"], SESSIONS[5])
        fc.update(quote_at=SESSIONS[0] + "T11:00:00Z", reference_date=SESSIONS[0], reference_price=120)
        self.assertEqual(outcome(fc, closes, today)["adjusted_reference_price"], 60)

    def test_eodhd_budget_missing_and_over_one_hundred_open_calls(self):
        unknown = stock("MISSING")
        unknown["price_data"] = {"status": "missing"}
        save(self.db, [unknown] + [stock("D" + str(i), us=False) for i in range(52)])
        self.assertEqual(len(self.db.get_due_unevaluated_forecasts()), 104)
        self.db.update_settings({"eodhd_daily_units_cap": 1})
        with mock.patch("app.scheduler.fetch_eodhd_eod", return_value={
            "ok": True, "daily_closes": series(), "units_used": 1,
        }) as fetch, mock.patch("app.scheduler.is_eodhd_cached", return_value=False):
            self.assertEqual(evaluate_due_forecasts(self.db, self.secrets), 2)
            self.assertEqual(evaluate_due_forecasts(self.db, self.secrets), 0)
            fetch.assert_called_once()
        self.assertEqual(self.db.get_today_usage()["eodhd"]["units_used"], 1)
        self.assertEqual(len(self.db.list_forecasts(symbol="D51")), 2)
        self.assertIsNone(self.db.list_forecasts(symbol="MISSING")[0]["reference_price"])
        first = self.db.list_forecasts(limit=60)
        second = self.db.list_forecasts(limit=60, before=first[-1]["id"])
        self.assertEqual(len({f["id"] for f in first + second}), 106)

    def test_quote_capture_is_batched_timestamped_and_budgeted(self):
        now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=15)
        stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        def fake(url, **kw):
            if "alpaca.markets" in url:
                body = {"trades": {"AAA": {"p": 104, "t": stamp}, "BBB": {"p": -1, "t": stamp}}}
            else:
                body = {"code": "CCC.XETRA", "timestamp": int(now.timestamp()), "close": 98}
            return HttpResponse(url, 200, json.dumps(body).encode(), "application/json", 3)
        self.db.update_settings({"eodhd_daily_units_cap": 1})
        stocks = [stock(), stock("BBB"), stock("CCC", us=False), stock("DDD", us=False)]
        with mock.patch("app.providers.fetch_url", side_effect=fake) as fetch:
            capture_reference_quotes(self.db, self.secrets, {"stocks": stocks})
            self.assertEqual(fetch.call_count, 2)
        run = save(self.db, stocks)
        captured = run["forecasts"][::2]
        self.assertEqual([f["reference_price"] for f in captured], [104, 100, 98, 100])
        self.assertEqual([f["quote_at"] for f in captured], [stamp, "", stamp, ""])
        self.assertEqual(run["report"]["stocks"][0]["price_data"]["latest_close"], 100)
        self.assertEqual(self.db.get_today_usage()["eodhd"]["units_used"], 1)

    def test_provider_order_validation_and_dedup(self):
        rows = [{"date": date, "adjusted_close": close, "close": 13} for date, close in series().items()]
        parsed = _daily_prices(rows + rows[:1])
        self.assertEqual(parsed["metrics"]["latest_date"], SESSIONS[-1])
        self.assertEqual(parsed["metrics"]["bars_count"], 22)
        self.assertEqual(parsed["daily_closes"][SESSIONS[4]], 110)
        for invalid in (float("nan"), 0, float("inf"), -2):
            with self.assertRaises(ValueError):
                _daily_prices([{"t": START, "c": invalid}], alpaca=True)
        with self.assertRaises(ValueError):
            _daily_prices(rows + [{"date": START, "close": 25}])

    def test_scheduler_works_without_gemini_or_with_nvidia_primary(self):
        save(self.db, [stock()])
        callback = mock.Mock()
        scheduler = DailyScheduler(self.db, self.secrets, callback, import_dir=self.root / "import")
        self.db.update_settings({"tr_import_enabled": False, "llm_primary_provider": "nvidia"})
        with mock.patch("app.scheduler.compute_next_run_info", return_value={"is_due_now": True,
                         "target_date_local": "2024-02-08"}), mock.patch("app.scheduler.fetch_alpaca_bars",
                         return_value={"ok": True, "daily_closes": series()}) as fetch, mock.patch.dict(os.environ, {}, clear=True):
            scheduler._tick()
            scheduler._tick()
            fetch.assert_called_once()
            callback.assert_not_called()
            self.secrets.save_updates({"nvidia_api_key": "test-key"})
            scheduler._tick()
            callback.assert_called_once_with("live", "2024-02-08")

    def test_upgrade_v2_preserves_results_preferences_and_deleted_sources(self):
        path = self.root / "legacy.sqlite"
        with mock.patch.object(migrations, "MIGRATIONS", migrations.MIGRATIONS[:2]):
            migrations.run_migrations(path, self.root / "backups")
        with sqlite3.connect(path) as conn:
            old = stock("AAA", "Halten", held=True)
            old["price_data"].pop("provider_symbol")
            conn.execute("INSERT INTO stocks(symbol, name, alpaca_symbol, created_at) VALUES ('AAA','A','US_A',?)", (START,))
            conn.execute("INSERT INTO news_sources(name,url,enabled,created_at) VALUES ('Custom',?,0,?)",
                         (ADDITIONAL_SOURCES[0]["url"], START))
            conn.execute("""INSERT INTO analysis_runs(created_at,mode,model_used,thinking_level,status,macro_json,
                         evidence_json,report_json) VALUES (?,'live','old','LOW','ok','{}','{}',?)""",
                         (START, json.dumps({"stocks": [old]})))
            for h in (5, 20):
                conn.execute("""INSERT INTO forecasts(run_id,created_at,symbol,name,horizon_days,direction,status,
                    evidence_score,reference_price,reference_date) VALUES (1,?,'AAA','A',?,'positiv','Halten',5,100,?)""",
                             (START, h, START))
            conn.execute("UPDATE forecasts SET outcome_return_pct=25,evaluated_at=? WHERE horizon_days=5", (START,))
        conn.close()
        db = AppDatabase(path, self.root / "backups", None)
        self.assertEqual(db.get_forecast_stats()["h5d"]["evaluated_count"], 0)
        pending, legacy = db.list_forecasts()
        self.assertEqual((pending["reference_symbol"], pending["exposure_pct"]), ("US_A", 100))
        self.assertEqual((legacy["legacy_outcome"], legacy["outcome_return_pct"]), (1, 25))
        self.assertEqual(len(list((self.root / "backups").glob("app-pre-migration-*"))), 1)
        self.assertEqual(len(db.list_sources()), len(ADDITIONAL_SOURCES))
        self.assertFalse(next(x for x in db.list_sources() if x["name"] == "Custom")["enabled"])
        db.delete_source(db.list_sources()[0]["id"])
        self.assertEqual(len(AppDatabase(path, self.root / "backups", None).list_sources()), len(ADDITIONAL_SOURCES) - 1)
