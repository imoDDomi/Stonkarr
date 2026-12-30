"""Versionierte SQLite-Migrationen + automatisches WAL-sicheres Online-Backup (Zero-Maintenance)."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Callable, List, Tuple

from .config import ADDITIONAL_SOURCES, BACKUPS_DIR, LEGACY_SPIKE_DB_PATH
from .forecasts import exposure


def create_online_backup(db_path: Path, backups_dir: Path = BACKUPS_DIR, *, tag: str = "manual", keep: int = 14) -> Path:
    """Erstellt ein konsistentes SQLite-Online-Backup (WAL-sicher via sqlite3.Connection.backup)."""
    backups_dir.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    target = backups_dir / f"app-{tag}-{ts}.sqlite"
    src = sqlite3.connect(str(db_path), timeout=20.0)
    dst = sqlite3.connect(str(target), timeout=20.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    # Automatische Rotation: nur die letzten `keep` Backups behalten
    all_backups = sorted(backups_dir.glob("app-*.sqlite"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in all_backups[max(1, keep):]:
        try:
            old.unlink()
        except OSError:
            pass
    return target


def _migration_v1_initial(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS stocks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            isin TEXT DEFAULT '',
            market TEXT DEFAULT 'US',
            currency TEXT DEFAULT 'USD',
            sector TEXT DEFAULT '',
            eodhd_symbol TEXT DEFAULT '',
            alpaca_symbol TEXT DEFAULT '',
            sec_cik TEXT DEFAULT '',
            gdelt_query TEXT DEFAULT '',
            ir_feed_url TEXT DEFAULT '',
            market_cap_note TEXT DEFAULT '',
            revenue_note TEXT DEFAULT '',
            business_summary TEXT DEFAULT '',
            next_earnings_date TEXT DEFAULT '',
            is_portfolio_holding INTEGER DEFAULT 1,
            enabled INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS news_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            adapter_type TEXT NOT NULL DEFAULT 'rss',
            url TEXT NOT NULL UNIQUE,
            language TEXT DEFAULT 'de',
            category TEXT DEFAULT 'general',
            enabled INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS provider_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            checked_at TEXT NOT NULL,
            provider TEXT NOT NULL,
            category TEXT NOT NULL,
            status TEXT NOT NULL,
            mode TEXT NOT NULL DEFAULT 'live',
            latency_ms INTEGER DEFAULT 0,
            units_used INTEGER DEFAULT 0,
            summary TEXT NOT NULL,
            details_json TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS provider_usage (
            usage_date TEXT NOT NULL,
            provider TEXT NOT NULL,
            units_used INTEGER NOT NULL DEFAULT 0,
            requests_count INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            thinking_tokens INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (usage_date, provider)
        );

        CREATE TABLE IF NOT EXISTS analysis_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            run_date_local TEXT NOT NULL DEFAULT '',
            trigger_source TEXT NOT NULL DEFAULT 'manual',
            mode TEXT NOT NULL,
            model_used TEXT NOT NULL,
            thinking_level TEXT NOT NULL,
            status TEXT NOT NULL,
            stocks_count INTEGER NOT NULL DEFAULT 0,
            evidence_count INTEGER NOT NULL DEFAULT 0,
            paywall_ratio REAL NOT NULL DEFAULT 0.0,
            validation_issues_count INTEGER NOT NULL DEFAULT 0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            thinking_tokens INTEGER NOT NULL DEFAULT 0,
            macro_json TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            report_json TEXT NOT NULL,
            raw_prompt_preview TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS forecasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            symbol TEXT NOT NULL,
            name TEXT NOT NULL,
            horizon_days INTEGER NOT NULL,
            direction TEXT NOT NULL,
            status TEXT NOT NULL,
            evidence_score INTEGER NOT NULL,
            calibrated_probability REAL DEFAULT NULL,
            reference_price REAL DEFAULT NULL,
            reference_currency TEXT DEFAULT '',
            reference_date TEXT DEFAULT '',
            catalyst_summary TEXT DEFAULT '',
            outcome_price REAL DEFAULT NULL,
            outcome_date TEXT DEFAULT '',
            outcome_return_pct REAL DEFAULT NULL,
            outcome_hit INTEGER DEFAULT NULL,
            evaluated_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS notification_outbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER REFERENCES analysis_runs(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            channel TEXT NOT NULL,
            status TEXT NOT NULL,
            message_preview TEXT NOT NULL,
            error_message TEXT DEFAULT '',
            external_id TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS run_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL UNIQUE REFERENCES analysis_runs(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            verdict TEXT NOT NULL,
            rating INTEGER NOT NULL,
            sources_relevant INTEGER NOT NULL DEFAULT 0,
            horizons_distinct INTEGER NOT NULL DEFAULT 0,
            magnitude_realistic INTEGER NOT NULL DEFAULT 0,
            no_hallucinations INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT ''
        );
        """
    )


def _migration_v2_import_history(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS import_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_label TEXT NOT NULL,
            status TEXT NOT NULL,
            added_count INTEGER NOT NULL DEFAULT 0,
            updated_count INTEGER NOT NULL DEFAULT 0,
            disabled_count INTEGER NOT NULL DEFAULT 0,
            ignored_funds_count INTEGER NOT NULL DEFAULT 0,
            active_symbols_json TEXT NOT NULL DEFAULT '[]',
            sold_symbols_json TEXT NOT NULL DEFAULT '[]',
            summary TEXT NOT NULL DEFAULT '',
            error_message TEXT NOT NULL DEFAULT ''
        );
        """
    )


def _migration_v3_forecast_basis(conn: sqlite3.Connection) -> None:
    conn.execute("BEGIN")
    for column in (
        "reference_provider TEXT NOT NULL DEFAULT ''",
        "reference_symbol TEXT NOT NULL DEFAULT ''",
        "quote_at TEXT NOT NULL DEFAULT ''",
        "quote_feed TEXT NOT NULL DEFAULT ''",
        "anchor_date TEXT NOT NULL DEFAULT ''",
        "anchor_close REAL",
        "exposure_pct INTEGER CHECK (exposure_pct IN (0, 100))",
        "adjusted_reference_price REAL",
        "strategy_return_pct REAL",
        "legacy_outcome INTEGER NOT NULL DEFAULT 0",
    ):
        conn.execute(f"ALTER TABLE forecasts ADD COLUMN {column}")
    conn.execute("CREATE INDEX forecasts_run ON forecasts(run_id, symbol)")
    conn.execute("CREATE INDEX forecasts_open ON forecasts(reference_date) WHERE evaluated_at = ''")
    # Keep the original fallback reason in the report, but group forecasts by
    # the model that answered, regardless of which primary model failed.
    conn.execute("""
        CREATE VIEW forecast_runs AS
        SELECT id, mode, status, model_used,
               CASE WHEN instr(model_used, ' (Fallback via ') > 0
                    THEN substr(model_used, 1, instr(model_used, ' (Fallback via ') - 1)
                    ELSE model_used END AS model_id
        FROM analysis_runs
    """)
    # Older outcomes used the latest available bar. Preserve those values but
    # keep them out of the new session-specific statistics.
    conn.execute("UPDATE forecasts SET legacy_outcome = 1 WHERE evaluated_at <> ''")
    stocks = {sym: (a, e, cur) for sym, a, e, cur in conn.execute(
        "SELECT symbol, alpaca_symbol, eodhd_symbol, currency FROM stocks"
    )}
    for run_id, raw in conn.execute("SELECT id, report_json FROM analysis_runs WHERE status = 'ok'"):
        try:
            report = json.loads(raw)
        except ValueError:
            continue
        for stock in report.get("stocks") or []:
            sym = stock.get("symbol", "")
            price = stock.get("price_data") or {}
            provider = price.get("provider", "")
            a, e, cur = stocks.get(sym, ("", "", ""))
            ticker = ""
            if provider == "alpaca_basic_sip" and price.get("currency") == "USD":
                ticker = a
            elif provider == "eodhd_free" and price.get("currency") == cur:
                ticker = e
            conn.execute(
                "UPDATE forecasts SET reference_provider=?, reference_symbol=?, exposure_pct=? "
                "WHERE run_id=? AND symbol=?",
                (provider, ticker or "", exposure(stock), run_id, sym),
            )

    if conn.execute("SELECT 1 FROM news_sources LIMIT 1").fetchone():
        conn.executemany(
            "INSERT OR IGNORE INTO news_sources(name, adapter_type, url, language, category, enabled, created_at) "
            "VALUES (:name, :adapter_type, :url, :language, :category, :enabled, CURRENT_TIMESTAMP)",
            ADDITIONAL_SOURCES,
        )


MIGRATIONS: List[Tuple[int, Callable[[sqlite3.Connection], None]]] = [
    (1, _migration_v1_initial),
    (2, _migration_v2_import_history),
    (3, _migration_v3_forecast_basis),
]


def run_migrations(db_path: Path, backups_dir: Path = BACKUPS_DIR) -> int:
    """Fuehrt ausstehende Migrationen aus und legt bei bestehenden DBs automatisch vorher ein Backup an."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_existed = db_path.exists() and db_path.stat().st_size > 0

    conn = sqlite3.connect(str(db_path), timeout=20.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        applied = {int(r[0]) for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
        pending = [(v, fn) for v, fn in MIGRATIONS if v not in applied]
        if pending and db_existed:
            conn.close()
            create_online_backup(db_path, backups_dir, tag="pre-migration")
            conn = sqlite3.connect(str(db_path), timeout=20.0)
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")

        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        for version, fn in pending:
            fn(conn)
            conn.execute(
                "INSERT OR REPLACE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (version, now),
            )
            conn.commit()
        current_version = max([0] + [int(r[0]) for r in conn.execute("SELECT version FROM schema_migrations").fetchall()])
        return current_version
    finally:
        conn.close()


def import_legacy_spike_stocks_if_available(target_conn: sqlite3.Connection, legacy_path: Path = LEGACY_SPIKE_DB_PATH) -> int:
    """Uebernimmt beim allerersten Wechsel von spike -> app automatisch bereits gepflegte Aktien."""
    if not legacy_path.exists():
        return 0
    try:
        src = sqlite3.connect(str(legacy_path), timeout=5.0)
        src.row_factory = sqlite3.Row
        rows = src.execute("SELECT * FROM stocks").fetchall()
        src.close()
    except Exception:
        return 0

    imported = 0
    for r in rows:
        d = dict(r)
        try:
            target_conn.execute(
                """
                INSERT OR IGNORE INTO stocks (
                    symbol, name, isin, market, currency, sector,
                    eodhd_symbol, alpaca_symbol, sec_cik, gdelt_query,
                    ir_feed_url, market_cap_note, revenue_note,
                    business_summary, next_earnings_date,
                    is_portfolio_holding, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    d["symbol"],
                    d["name"],
                    d.get("isin", ""),
                    d.get("market", "US"),
                    d.get("currency", "USD"),
                    d.get("sector", ""),
                    d.get("eodhd_symbol", ""),
                    d.get("alpaca_symbol", ""),
                    d.get("sec_cik", ""),
                    d.get("gdelt_query", ""),
                    d.get("ir_feed_url", ""),
                    d.get("market_cap_note", ""),
                    d.get("revenue_note", ""),
                    d.get("business_summary", ""),
                    d.get("next_earnings_date", ""),
                    d.get("is_portfolio_holding", 1),
                    d.get("enabled", 1),
                    d.get("created_at", ""),
                ),
            )
            imported += 1
        except Exception:
            pass
    return imported
