"""SQLite-Persistenz (WAL) mit Migrationen, Prognosejournal, Outbox und Online-Backups."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .config import BACKUPS_DIR, DB_PATH, DEFAULT_SETTINGS, DEFAULT_SOURCES, DEFAULT_STOCKS, LEGACY_SPIKE_DB_PATH
from .forecasts import exposure, summarize, valid_close
from .migrations import create_online_backup, import_legacy_spike_stocks_if_available, run_migrations


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def utc_today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class AppDatabase:
    """Zentrale SQLite-Datenhaltung fuer Stonkarr."""

    def __init__(
        self,
        db_path: Path = DB_PATH,
        backups_dir: Path = BACKUPS_DIR,
        legacy_spike_db: Optional[Path] = LEGACY_SPIKE_DB_PATH,
    ) -> None:
        self.db_path = db_path
        self.backups_dir = backups_dir
        self.legacy_spike_db = legacy_spike_db
        self.schema_version = run_migrations(self.db_path, self.backups_dir)
        self._seed_defaults()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _seed_defaults(self) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            first_setup = conn.execute("SELECT 1 FROM settings LIMIT 1").fetchone() is None
            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                    (key, json.dumps(value), now),
                )

            stock_count = conn.execute("SELECT COUNT(*) FROM stocks").fetchone()[0]
            if stock_count == 0:
                imported = 0
                if self.legacy_spike_db is not None and self.legacy_spike_db.exists():
                    imported = import_legacy_spike_stocks_if_available(conn, self.legacy_spike_db)
                if imported == 0:
                    for st in DEFAULT_STOCKS:
                        conn.execute(
                            """
                            INSERT INTO stocks (
                                symbol, name, isin, market, currency, sector,
                                eodhd_symbol, alpaca_symbol, sec_cik, gdelt_query,
                                ir_feed_url, market_cap_note, revenue_note,
                                business_summary, next_earnings_date,
                                is_portfolio_holding, enabled, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                st["symbol"],
                                st["name"],
                                st["isin"],
                                st["market"],
                                st["currency"],
                                st["sector"],
                                st["eodhd_symbol"],
                                st["alpaca_symbol"],
                                st["sec_cik"],
                                st["gdelt_query"],
                                st["ir_feed_url"],
                                st["market_cap_note"],
                                st["revenue_note"],
                                st["business_summary"],
                                st["next_earnings_date"],
                                st["is_portfolio_holding"],
                                st["enabled"],
                                now,
                            ),
                        )

            src_count = conn.execute("SELECT COUNT(*) FROM news_sources").fetchone()[0]
            if first_setup and src_count == 0:
                for src in DEFAULT_SOURCES:
                    conn.execute(
                        """
                        INSERT INTO news_sources (name, adapter_type, url, language, category, enabled, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            src["name"],
                            src["adapter_type"],
                            src["url"],
                            src["language"],
                            src["category"],
                            src["enabled"],
                            now,
                        ),
                    )

    # --- Settings ---

    def get_settings(self) -> Dict[str, Any]:
        result = dict(DEFAULT_SETTINGS)
        with self._connect() as conn:
            for row in conn.execute("SELECT key, value_json FROM settings"):
                try:
                    result[row["key"]] = json.loads(row["value_json"])
                except Exception:
                    pass
        return result

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        allowed = set(DEFAULT_SETTINGS.keys())
        with self._connect() as conn:
            for key, value in updates.items():
                if key not in allowed:
                    continue
                conn.execute(
                    """
                    INSERT INTO settings (key, value_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                    """,
                    (key, json.dumps(value), now),
                )
        return self.get_settings()

    # --- Stocks ---

    def list_stocks(self, only_enabled: bool = False) -> List[Dict[str, Any]]:
        query = "SELECT * FROM stocks"
        if only_enabled:
            query += " WHERE enabled = 1"
        query += " ORDER BY enabled DESC, is_portfolio_holding DESC, symbol ASC"
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query)]

    def upsert_stock(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        symbol = str(payload.get("symbol", "")).strip().upper()
        name = str(payload.get("name", "")).strip()
        if not symbol or not name:
            raise ValueError("Symbol und Name sind Pflichtfelder.")

        market = str(payload.get("market", "US")).strip().upper() or "US"
        currency = str(payload.get("currency") or ("EUR" if market == "DE" else "USD")).strip().upper()
        eodhd_symbol = str(payload.get("eodhd_symbol", "")).strip() or (
            f"{symbol}.XETRA" if market == "DE" else f"{symbol}.US"
        )
        alpaca_symbol = str(payload.get("alpaca_symbol", "")).strip()
        if not alpaca_symbol and market == "US":
            alpaca_symbol = symbol
        gdelt_query = str(payload.get("gdelt_query", "")).strip() or name.split()[0]
        now = utc_now_iso()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO stocks (
                    symbol, name, isin, market, currency, sector,
                    eodhd_symbol, alpaca_symbol, sec_cik, gdelt_query,
                    ir_feed_url, market_cap_note, revenue_note,
                    business_summary, next_earnings_date,
                    is_portfolio_holding, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol) DO UPDATE SET
                    name=excluded.name,
                    isin=excluded.isin,
                    market=excluded.market,
                    currency=excluded.currency,
                    sector=excluded.sector,
                    eodhd_symbol=excluded.eodhd_symbol,
                    alpaca_symbol=excluded.alpaca_symbol,
                    sec_cik=excluded.sec_cik,
                    gdelt_query=excluded.gdelt_query,
                    ir_feed_url=excluded.ir_feed_url,
                    market_cap_note=excluded.market_cap_note,
                    revenue_note=excluded.revenue_note,
                    business_summary=excluded.business_summary,
                    next_earnings_date=excluded.next_earnings_date,
                    is_portfolio_holding=excluded.is_portfolio_holding,
                    enabled=excluded.enabled
                """,
                (
                    symbol,
                    name,
                    str(payload.get("isin", "")).strip().upper(),
                    market,
                    currency,
                    str(payload.get("sector", "")).strip(),
                    eodhd_symbol,
                    alpaca_symbol,
                    str(payload.get("sec_cik", "")).strip(),
                    gdelt_query,
                    str(payload.get("ir_feed_url", "")).strip(),
                    str(payload.get("market_cap_note", "")).strip(),
                    str(payload.get("revenue_note", "")).strip(),
                    str(payload.get("business_summary", "")).strip(),
                    str(payload.get("next_earnings_date", "")).strip(),
                    1 if payload.get("is_portfolio_holding", True) else 0,
                    1 if payload.get("enabled", True) else 0,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM stocks WHERE symbol = ?", (symbol,)).fetchone()
            return dict(row)

    def update_stock(self, stock_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        symbol = str(payload.get("symbol", "")).strip().upper()
        name = str(payload.get("name", "")).strip()
        if not symbol or not name:
            raise ValueError("Symbol und Name sind Pflichtfelder.")

        market = str(payload.get("market", "US")).strip().upper() or "US"
        currency = str(payload.get("currency") or ("EUR" if market in ("DE", "EU") else "USD")).strip().upper()
        eodhd_symbol = str(payload.get("eodhd_symbol", "")).strip() or (
            f"{symbol}.XETRA" if market == "DE" else f"{symbol}.US"
        )
        alpaca_symbol = str(payload.get("alpaca_symbol", "")).strip()
        if not alpaca_symbol and market == "US":
            alpaca_symbol = symbol
        gdelt_query = str(payload.get("gdelt_query", "")).strip() or name.split()[0]

        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM stocks WHERE id = ?", (stock_id,)).fetchone()
            if not existing:
                raise ValueError(f"Aktie #{stock_id} nicht gefunden.")
            conflict = conn.execute("SELECT id FROM stocks WHERE symbol = ? AND id != ?", (symbol, stock_id)).fetchone()
            if conflict:
                raise ValueError(f"Symbol '{symbol}' existiert bereits bei einer anderen Aktie.")
            enabled_val = (1 if payload["enabled"] else 0) if "enabled" in payload else int(existing["enabled"])
            conn.execute(
                """
                UPDATE stocks SET
                    symbol=?, name=?, isin=?, market=?, currency=?, sector=?,
                    eodhd_symbol=?, alpaca_symbol=?, sec_cik=?, gdelt_query=?,
                    ir_feed_url=?, market_cap_note=?, revenue_note=?,
                    business_summary=?, next_earnings_date=?,
                    is_portfolio_holding=?, enabled=?
                WHERE id = ?
                """,
                (
                    symbol,
                    name,
                    str(payload.get("isin", "")).strip().upper(),
                    market,
                    currency,
                    str(payload.get("sector", "")).strip(),
                    eodhd_symbol,
                    alpaca_symbol,
                    str(payload.get("sec_cik", "")).strip(),
                    gdelt_query,
                    str(payload.get("ir_feed_url", "")).strip(),
                    str(payload.get("market_cap_note", "")).strip(),
                    str(payload.get("revenue_note", "")).strip(),
                    str(payload.get("business_summary", "")).strip(),
                    str(payload.get("next_earnings_date", "")).strip(),
                    1 if payload.get("is_portfolio_holding", True) else 0,
                    enabled_val,
                    stock_id,
                ),
            )
            row = conn.execute("SELECT * FROM stocks WHERE id = ?", (stock_id,)).fetchone()
            return dict(row)

    def delete_stock(self, stock_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM stocks WHERE id = ?", (stock_id,))
            return cur.rowcount > 0

    def toggle_stock(self, stock_id: int, enabled: bool) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE stocks SET enabled = ? WHERE id = ?", (1 if enabled else 0, stock_id))
            return cur.rowcount > 0

    # --- Sources ---

    def list_sources(self, only_enabled: bool = False) -> List[Dict[str, Any]]:
        query = "SELECT * FROM news_sources"
        if only_enabled:
            query += " WHERE enabled = 1"
        query += " ORDER BY id ASC"
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query)]

    def add_source(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        name = str(payload.get("name", "")).strip()
        url = str(payload.get("url", "")).strip()
        if not name or not url:
            raise ValueError("Quellenname und URL sind Pflichtfelder.")
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO news_sources (name, adapter_type, url, language, category, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    name=excluded.name,
                    language=excluded.language,
                    category=excluded.category,
                    enabled=excluded.enabled
                """,
                (
                    name,
                    str(payload.get("adapter_type", "rss")).strip() or "rss",
                    url,
                    str(payload.get("language", "de")).strip() or "de",
                    str(payload.get("category", "custom")).strip() or "custom",
                    1 if payload.get("enabled", True) else 0,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM news_sources WHERE url = ?", (url,)).fetchone()
            return dict(row)

    def toggle_source(self, source_id: int, enabled: bool) -> bool:
        with self._connect() as conn:
            cur = conn.execute("UPDATE news_sources SET enabled = ? WHERE id = ?", (1 if enabled else 0, source_id))
            return cur.rowcount > 0

    def delete_source(self, source_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM news_sources WHERE id = ?", (source_id,))
            return cur.rowcount > 0

    # --- Usage Tracking ---

    def record_usage(
        self,
        provider: str,
        *,
        units: int = 0,
        requests: int = 1,
        input_tokens: int = 0,
        output_tokens: int = 0,
        thinking_tokens: int = 0,
    ) -> None:
        today = utc_today_str()
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_usage (
                    usage_date, provider, units_used, requests_count,
                    input_tokens, output_tokens, thinking_tokens, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(usage_date, provider) DO UPDATE SET
                    units_used = units_used + excluded.units_used,
                    requests_count = requests_count + excluded.requests_count,
                    input_tokens = input_tokens + excluded.input_tokens,
                    output_tokens = output_tokens + excluded.output_tokens,
                    thinking_tokens = thinking_tokens + excluded.thinking_tokens,
                    updated_at = excluded.updated_at
                """,
                (today, provider, units, requests, input_tokens, output_tokens, thinking_tokens, now),
            )

    def get_today_usage(self) -> Dict[str, Dict[str, Any]]:
        today = utc_today_str()
        result: Dict[str, Dict[str, Any]] = {}
        with self._connect() as conn:
            for row in conn.execute("SELECT * FROM provider_usage WHERE usage_date = ?", (today,)):
                result[row["provider"]] = dict(row)
        return result

    # --- Provider Checks ---

    def save_provider_check(
        self,
        *,
        provider: str,
        category: str,
        status: str,
        mode: str,
        latency_ms: int,
        units_used: int,
        summary: str,
        details: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO provider_checks (
                    checked_at, provider, category, status, mode,
                    latency_ms, units_used, summary, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (now, provider, category, status, mode, latency_ms, units_used, summary, json.dumps(details, ensure_ascii=False)),
            )
            row = conn.execute("SELECT * FROM provider_checks WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _hydrate_check(row)

    def get_latest_provider_checks(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT pc.*
                FROM provider_checks pc
                INNER JOIN (
                    SELECT provider, MAX(id) AS max_id
                    FROM provider_checks
                    GROUP BY provider
                ) latest ON pc.id = latest.max_id
                ORDER BY pc.category ASC, pc.provider ASC
                """
            ).fetchall()
            return [_hydrate_check(r) for r in rows]

    # --- Analysis Runs & Forecast Journal ---

    def has_scheduled_run_for_date(self, run_date_local: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM analysis_runs WHERE trigger_source = 'scheduled' AND run_date_local = ? LIMIT 1",
                (run_date_local,),
            ).fetchone()
            return row is not None

    def save_analysis_run(
        self,
        *,
        mode: str,
        model_used: str,
        thinking_level: str,
        status: str,
        stocks_count: int,
        evidence_count: int,
        paywall_ratio: float,
        validation_issues_count: int,
        latency_ms: int,
        input_tokens: int,
        output_tokens: int,
        thinking_tokens: int,
        macro: Dict[str, Any],
        evidence: Dict[str, Any],
        report: Dict[str, Any],
        raw_prompt_preview: str = "",
        trigger_source: str = "manual",
        run_date_local: str = "",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        rdate = run_date_local or utc_today_str()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO analysis_runs (
                    created_at, run_date_local, trigger_source, mode, model_used, thinking_level, status,
                    stocks_count, evidence_count, paywall_ratio,
                    validation_issues_count, latency_ms,
                    input_tokens, output_tokens, thinking_tokens,
                    macro_json, evidence_json, report_json, raw_prompt_preview
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    rdate,
                    trigger_source,
                    mode,
                    model_used,
                    thinking_level,
                    status,
                    stocks_count,
                    evidence_count,
                    round(paywall_ratio, 4),
                    validation_issues_count,
                    latency_ms,
                    input_tokens,
                    output_tokens,
                    thinking_tokens,
                    json.dumps(macro, ensure_ascii=False),
                    json.dumps(evidence, ensure_ascii=False),
                    json.dumps(report, ensure_ascii=False),
                    raw_prompt_preview,
                ),
            )
            run_id = int(cur.lastrowid)

            # Unveraenderliches Prognosejournal (nur fuer gueltige Live-/Demo-Berichte)
            if status == "ok" and isinstance(report.get("stocks"), list):
                for st in report["stocks"]:
                    p = st.get("price_data") or {}
                    ref_price = p.get("latest_close") if p.get("status") == "ok" and valid_close(p.get("latest_close")) else None
                    ref_cur = str(p.get("currency", ""))
                    ref_date = str(p.get("latest_date", ""))
                    quote = st.get("reference_quote") or {}
                    quote_at = quote.get("at", "")
                    anchor_date, anchor_close = ref_date, ref_price
                    if quote_at and valid_close(quote.get("price")) and ref_price is not None:
                        ref_date, ref_price = quote_at[:10], quote["price"]
                    for horizon_days, hkey in ((5, "horizon_5d"), (20, "horizon_20d")):
                        h = st.get(hkey) or {}
                        conn.execute(
                            """
                            INSERT INTO forecasts (
                                run_id, created_at, symbol, name, horizon_days, direction, status,
                                evidence_score, calibrated_probability, reference_price,
                                reference_currency, reference_date, catalyst_summary,
                                reference_provider, reference_symbol, exposure_pct,
                                quote_at, quote_feed, anchor_date, anchor_close
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                run_id,
                                now,
                                str(st.get("symbol", "")),
                                str(st.get("name", "")),
                                horizon_days,
                                str(h.get("direction", "unklar")),
                                str(st.get("status", "Abwarten")),
                                int(st.get("evidence_score", 1)),
                                ref_price,
                                ref_cur,
                                ref_date,
                                str(h.get("catalyst_summary", ""))[:260],
                                str(p.get("provider", "")),
                                str(p.get("provider_symbol", "")),
                                exposure(st),
                                quote_at,
                                quote.get("feed", "EOD") if ref_price is not None else "",
                                anchor_date,
                                anchor_close,
                            ),
                        )
        return self.get_analysis_run(run_id)  # type: ignore[return-value]

    def list_analysis_runs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, f.verdict AS fb_verdict, f.rating AS fb_rating,
                       f.sources_relevant AS fb_sources_relevant,
                       f.horizons_distinct AS fb_horizons_distinct,
                       f.magnitude_realistic AS fb_magnitude_realistic,
                       f.no_hallucinations AS fb_no_hallucinations,
                       f.notes AS fb_notes, f.updated_at AS fb_updated_at
                FROM analysis_runs r
                LEFT JOIN run_feedback f ON f.run_id = r.id
                ORDER BY r.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [_hydrate_run_summary(r) for r in rows]

    def get_analysis_run(self, run_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT r.*, f.verdict AS fb_verdict, f.rating AS fb_rating,
                       f.sources_relevant AS fb_sources_relevant,
                       f.horizons_distinct AS fb_horizons_distinct,
                       f.magnitude_realistic AS fb_magnitude_realistic,
                       f.no_hallucinations AS fb_no_hallucinations,
                       f.notes AS fb_notes, f.updated_at AS fb_updated_at
                FROM analysis_runs r
                LEFT JOIN run_feedback f ON f.run_id = r.id
                WHERE r.id = ?
                """,
                (run_id,),
            ).fetchone()
            if not row:
                return None
            run = _hydrate_run_full(row)
            run["forecasts"] = [dict(f) for f in conn.execute(
                "SELECT * FROM forecasts WHERE run_id = ? ORDER BY symbol, horizon_days", (run_id,)
            )]
            run["forecast_stats"] = summarize(run["forecasts"]) if run["mode"] == "live" else {}
            return run

    def get_latest_ok_run(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT id FROM analysis_runs WHERE status = 'ok' ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        return self.get_analysis_run(int(row["id"]))

    # --- Forecast Journal & Outcomes ---

    def forecast_symbols(self) -> List[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute("SELECT DISTINCT symbol FROM forecasts ORDER BY symbol")]

    def forecast_models(self) -> List[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                "SELECT DISTINCT model_id FROM forecast_runs WHERE mode='live' AND status='ok' ORDER BY model_id"
            )]

    def list_forecasts(self, limit: int = 80, *, before: int = 0, symbol: str = "", model: str = "") -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT f.*, r.mode AS run_mode, r.model_used
                FROM forecasts f
                INNER JOIN forecast_runs r ON r.id = f.run_id
                WHERE (? = 0 OR f.id < ?) AND (? = '' OR f.symbol = ?)
                  AND (? = '' OR r.model_id = ?)
                ORDER BY f.id DESC LIMIT ?
                """,
                (before, before, symbol, symbol, model, model, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_due_unevaluated_forecasts(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT f.*
                FROM forecasts f
                INNER JOIN analysis_runs r ON r.id = f.run_id
                WHERE r.mode = 'live' AND r.status = 'ok'
                  AND f.evaluated_at = '' AND f.reference_price > 0
                  AND f.reference_symbol <> '' AND f.reference_date <> ''
                ORDER BY f.id
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def record_forecast_outcome(
        self,
        forecast_id: int,
        *,
        outcome_price: float,
        outcome_date: str,
        outcome_return_pct: float,
        outcome_hit: Optional[int],
        adjusted_reference_price: float,
        strategy_return_pct: Optional[float],
    ) -> bool:
        with self._connect() as conn:
            written = conn.execute(
                """
                UPDATE forecasts
                SET outcome_price = ?, outcome_date = ?, outcome_return_pct = ?,
                    outcome_hit = ?, adjusted_reference_price = ?, strategy_return_pct = ?, evaluated_at = ?
                WHERE id = ? AND evaluated_at = ''
                """,
                (outcome_price, outcome_date, outcome_return_pct, outcome_hit, adjusted_reference_price,
                 strategy_return_pct, utc_now_iso(), forecast_id),
            )
            return written.rowcount == 1

    def get_forecast_stats(self, symbol: str = "", model: str = "") -> Dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT f.run_id, f.horizon_days, f.outcome_return_pct, f.outcome_hit,
                       f.exposure_pct, f.strategy_return_pct, f.legacy_outcome
                FROM forecasts f JOIN forecast_runs r ON r.id = f.run_id
                WHERE r.mode = 'live' AND r.status = 'ok' AND (? = '' OR f.symbol = ?)
                  AND (? = '' OR r.model_id = ?)
                """,
                (symbol, symbol, model, model),
            )
            return summarize(dict(r) for r in rows)

    # --- Notification Outbox ---

    def record_notification(
        self,
        *,
        run_id: Optional[int],
        channel: str,
        status: str,
        message_preview: str,
        error_message: str = "",
        external_id: str = "",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO notification_outbox (
                    run_id, created_at, channel, status, message_preview, error_message, external_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, now, channel, status, message_preview[:500], error_message[:300], external_id[:120]),
            )
            row = conn.execute("SELECT * FROM notification_outbox WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def has_sent_notification(self, run_id: int, channel: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM notification_outbox WHERE run_id = ? AND channel = ? AND status = 'sent' LIMIT 1",
                (run_id, channel),
            ).fetchone()
            return row is not None

    def list_notifications(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM notification_outbox ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    # --- User Feedback ---

    def save_feedback(self, run_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
        verdict = str(payload.get("verdict", "teilweise")).strip().lower()
        if verdict not in ("hilfreich", "teilweise", "unbrauchbar"):
            verdict = "teilweise"
        rating = max(1, min(5, int(payload.get("rating", 3))))
        now = utc_now_iso()
        with self._connect() as conn:
            exists = conn.execute("SELECT id FROM analysis_runs WHERE id = ?", (run_id,)).fetchone()
            if not exists:
                raise ValueError(f"Analyselauf #{run_id} nicht gefunden.")
            conn.execute(
                """
                INSERT INTO run_feedback (
                    run_id, created_at, updated_at, verdict, rating,
                    sources_relevant, horizons_distinct, magnitude_realistic,
                    no_hallucinations, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    updated_at=excluded.updated_at,
                    verdict=excluded.verdict,
                    rating=excluded.rating,
                    sources_relevant=excluded.sources_relevant,
                    horizons_distinct=excluded.horizons_distinct,
                    magnitude_realistic=excluded.magnitude_realistic,
                    no_hallucinations=excluded.no_hallucinations,
                    notes=excluded.notes
                """,
                (
                    run_id,
                    now,
                    now,
                    verdict,
                    rating,
                    1 if payload.get("sources_relevant") else 0,
                    1 if payload.get("horizons_distinct") else 0,
                    1 if payload.get("magnitude_realistic") else 0,
                    1 if payload.get("no_hallucinations") else 0,
                    str(payload.get("notes", "")).strip(),
                ),
            )
            row = conn.execute("SELECT * FROM run_feedback WHERE run_id = ?", (run_id,)).fetchone()
            return dict(row)

    # --- Trade-Republic CSV-Import-Protokoll (strikt datensparsam, ohne Euro/Stueckzahlen/IBAN) ---

    def record_import_event(
        self,
        *,
        source_label: str,
        status: str,
        added_count: int = 0,
        updated_count: int = 0,
        disabled_count: int = 0,
        ignored_funds_count: int = 0,
        active_symbols: Optional[List[str]] = None,
        sold_symbols: Optional[List[str]] = None,
        summary: str = "",
        error_message: str = "",
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO import_history (
                    created_at, source_label, status,
                    added_count, updated_count, disabled_count, ignored_funds_count,
                    active_symbols_json, sold_symbols_json, summary, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    source_label[:120],
                    status,
                    int(added_count),
                    int(updated_count),
                    int(disabled_count),
                    int(ignored_funds_count),
                    json.dumps(active_symbols or [], ensure_ascii=False),
                    json.dumps(sold_symbols or [], ensure_ascii=False),
                    summary[:400],
                    error_message[:400],
                ),
            )
            row = conn.execute("SELECT * FROM import_history WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _hydrate_import_event(row)

    def list_import_history(self, limit: int = 15) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM import_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [_hydrate_import_event(r) for r in rows]

    # --- Backups ---

    def create_backup(self, tag: str = "manual") -> Dict[str, Any]:
        keep = int(self.get_settings().get("backup_retention_count", 14))
        path = create_online_backup(self.db_path, self.backups_dir, tag=tag, keep=keep)
        return {"filename": path.name, "size_bytes": path.stat().st_size, "path": str(path)}

    def list_backups(self) -> List[Dict[str, Any]]:
        if not self.backups_dir.exists():
            return []
        files = sorted(self.backups_dir.glob("app-*.sqlite"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [
            {
                "filename": f.name,
                "size_bytes": f.stat().st_size,
                "modified_at": datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z"),
            }
            for f in files[:30]
        ]


def _hydrate_import_event(row: sqlite3.Row) -> Dict[str, Any]:
    data = dict(row)
    for col, key in (("active_symbols_json", "active_symbols"), ("sold_symbols_json", "sold_symbols")):
        try:
            data[key] = json.loads(data.pop(col, "[]"))
        except Exception:
            data[key] = []
    return data


def _hydrate_check(row: sqlite3.Row) -> Dict[str, Any]:
    data = dict(row)
    try:
        data["details"] = json.loads(data.pop("details_json", "{}"))
    except Exception:
        data["details"] = {}
    return data


def _extract_feedback(row: sqlite3.Row) -> Optional[Dict[str, Any]]:
    if row["fb_verdict"] is None:
        return None
    return {
        "verdict": row["fb_verdict"],
        "rating": row["fb_rating"],
        "sources_relevant": bool(row["fb_sources_relevant"]),
        "horizons_distinct": bool(row["fb_horizons_distinct"]),
        "magnitude_realistic": bool(row["fb_magnitude_realistic"]),
        "no_hallucinations": bool(row["fb_no_hallucinations"]),
        "notes": row["fb_notes"] or "",
        "updated_at": row["fb_updated_at"],
    }


def _hydrate_run_summary(row: sqlite3.Row) -> Dict[str, Any]:
    error_message = ""
    failed_sources: List[Dict[str, Any]] = []
    try:
        rep = json.loads(row["report_json"] or "{}")
        if isinstance(rep, dict) and rep.get("error"):
            error_message = str(rep["error"])[:300]
    except Exception:
        pass
    try:
        ev = json.loads(row["evidence_json"] or "{}")
        if isinstance(ev, dict):
            fs = ev.get("diagnostics", {}).get("failed_sources") or []
            if isinstance(fs, list):
                failed_sources = [
                    {"source": str(x.get("source", "")), "error": str(x.get("error", ""))[:160]}
                    for x in fs
                    if isinstance(x, dict)
                ]
    except Exception:
        pass

    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "run_date_local": row["run_date_local"],
        "trigger_source": row["trigger_source"],
        "mode": row["mode"],
        "model_used": row["model_used"],
        "thinking_level": row["thinking_level"],
        "status": row["status"],
        "stocks_count": row["stocks_count"],
        "evidence_count": row["evidence_count"],
        "paywall_ratio": row["paywall_ratio"],
        "validation_issues_count": row["validation_issues_count"],
        "latency_ms": row["latency_ms"],
        "input_tokens": row["input_tokens"],
        "output_tokens": row["output_tokens"],
        "thinking_tokens": row["thinking_tokens"],
        "error_message": error_message,
        "failed_sources": failed_sources,
        "feedback": _extract_feedback(row),
    }


def _hydrate_run_full(row: sqlite3.Row) -> Dict[str, Any]:
    data = _hydrate_run_summary(row)
    for col, key in (
        ("macro_json", "macro"),
        ("evidence_json", "evidence"),
        ("report_json", "report"),
    ):
        try:
            data[key] = json.loads(row[col])
        except Exception:
            data[key] = {}
    data["raw_prompt_preview"] = row["raw_prompt_preview"]
    return data
