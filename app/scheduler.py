"""Boersentags-Scheduler (Europe/Berlin & America/New_York, Feiertage, Backup, Outcome-Nachlauf)."""

from __future__ import annotations

import datetime as dt
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Set

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9 Fallback
    ZoneInfo = None  # type: ignore[assignment]

from .config import IMPORT_DIR
from .providers import fetch_alpaca_bars, fetch_eodhd_eod
from .secrets_store import SecretsStore
from .storage import AppDatabase
from .tr_importer import scan_import_directory


def _easter_sunday(year: int) -> dt.date:
    """Gauss/Meeus-Algorithmus fuer Ostersonntag (fuer Karfreitag & Ostermontag)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(year, month, day)


def xetra_holidays(year: int) -> Set[dt.date]:
    """Wesentliche Xetra-Boersenfeiertage (Neujahr, Karfreitag, Ostermontag, 1. Mai, Weihnachten, Silvester)."""
    easter = _easter_sunday(year)
    return {
        dt.date(year, 1, 1),
        easter - dt.timedelta(days=2),  # Karfreitag
        easter + dt.timedelta(days=1),  # Ostermontag
        dt.date(year, 5, 1),
        dt.date(year, 12, 24),
        dt.date(year, 12, 25),
        dt.date(year, 12, 26),
        dt.date(year, 12, 31),
    }


def is_trading_day(day: dt.date, preset: str = "europe_close") -> bool:
    if day.weekday() >= 5:  # Sa/So
        return False
    if preset == "europe_close":
        return day not in xetra_holidays(day.year)
    # Fuer US-Fenster zumindest Neujahr, Weihnachten, Karfreitag ausschliessen
    easter = _easter_sunday(day.year)
    us_basic = {dt.date(day.year, 1, 1), easter - dt.timedelta(days=2), dt.date(day.year, 7, 4), dt.date(day.year, 12, 25)}
    return day not in us_basic


def count_trading_days_between(start_date: dt.date, end_date: dt.date, preset: str = "europe_close") -> int:
    if end_date <= start_date:
        return 0
    count = 0
    cur = start_date + dt.timedelta(days=1)
    while cur <= end_date:
        if is_trading_day(cur, preset=preset):
            count += 1
        cur += dt.timedelta(days=1)
    return count


def get_zone(tz_name: str) -> dt.tzinfo:
    if ZoneInfo is not None:
        try:
            return ZoneInfo(tz_name)
        except Exception:
            pass
    return dt.timezone.utc


def compute_next_run_info(settings: Dict[str, Any], now_utc: Optional[dt.datetime] = None) -> Dict[str, Any]:
    """Berechnet den naechsten geplanten Boersentags-Lauf in lokaler Boersenzeitzone."""
    now = now_utc or dt.datetime.now(dt.timezone.utc)
    preset = str(settings.get("schedule_preset", "europe_close"))
    tz_name = str(settings.get("schedule_timezone", "Europe/Berlin"))
    hhmm = str(settings.get("schedule_time_hhmm", "17:15"))
    try:
        hour_s, min_s = hhmm.split(":", 1)
        hour, minute = max(0, min(23, int(hour_s))), max(0, min(59, int(min_s)))
    except Exception:
        hour, minute = 17, 15

    tz = get_zone(tz_name)
    local_now = now.astimezone(tz)
    candidate_date = local_now.date()
    for _ in range(14):
        if is_trading_day(candidate_date, preset=preset):
            target = dt.datetime(candidate_date.year, candidate_date.month, candidate_date.day, hour, minute, tzinfo=tz)
            if target >= local_now - dt.timedelta(minutes=int(settings.get("publish_missed_after_minutes", 45))):
                return {
                    "enabled": bool(settings.get("scheduler_enabled", True)),
                    "timezone": tz_name,
                    "time_hhmm": f"{hour:02d}:{minute:02d}",
                    "next_run_local": target.isoformat(),
                    "target_date_local": candidate_date.isoformat(),
                    "is_due_now": local_now >= target and local_now <= target + dt.timedelta(minutes=int(settings.get("publish_missed_after_minutes", 45))),
                }
        candidate_date += dt.timedelta(days=1)
    return {"enabled": False, "timezone": tz_name, "time_hhmm": hhmm, "next_run_local": "", "target_date_local": "", "is_due_now": False}


def evaluate_due_forecasts(db: AppDatabase, secrets: SecretsStore) -> int:
    """Prueft faellige 5T/20T-Prognosen gegen reale spaetere Kurse und traegt das Ergebnis ins Journal ein."""
    due_rows = db.get_due_unevaluated_forecasts()
    if not due_rows:
        return 0
    stocks_by_sym = {s["symbol"].upper(): s for s in db.list_stocks()}
    a_key, a_sec = secrets.get("alpaca_api_key"), secrets.get("alpaca_api_secret")
    e_key = secrets.get("eodhd_api_key")
    today = dt.datetime.now(dt.timezone.utc).date()
    price_cache: Dict[str, Dict[str, Any]] = {}
    updated = 0

    for fc in due_rows:
        ref_date_s = str(fc.get("reference_date") or str(fc.get("created_at", ""))[:10])
        try:
            ref_date = dt.date.fromisoformat(ref_date_s[:10])
        except ValueError:
            continue
        elapsed_td = count_trading_days_between(ref_date, today)
        if elapsed_td < int(fc["horizon_days"]):
            continue

        sym = str(fc["symbol"]).upper()
        st = stocks_by_sym.get(sym)
        if not st:
            continue
        if sym not in price_cache:
            if st.get("alpaca_symbol") and a_key and a_sec:
                p = fetch_alpaca_bars(st["alpaca_symbol"], a_key, a_sec, days=10)
                price_cache[sym] = p.get("metrics", {}) if p.get("ok") else {}
            elif st.get("eodhd_symbol") and e_key:
                p = fetch_eodhd_eod(st["eodhd_symbol"], e_key, days=10)
                price_cache[sym] = p.get("metrics", {}) if p.get("ok") else {}
            else:
                price_cache[sym] = {}

        latest = price_cache[sym].get("latest_close")
        latest_date = str(price_cache[sym].get("latest_date", today.isoformat()))
        ref_price = float(fc["reference_price"])
        if not latest or ref_price <= 0:
            continue

        ret_pct = ((float(latest) / ref_price) - 1.0) * 100.0
        direction = str(fc.get("direction", "")).lower()
        hit: Optional[int] = None
        if direction == "positiv":
            hit = 1 if ret_pct > 0 else 0
        elif direction == "negativ":
            hit = 1 if ret_pct < 0 else 0

        db.record_forecast_outcome(
            int(fc["id"]),
            outcome_price=float(latest),
            outcome_date=latest_date,
            outcome_return_pct=ret_pct,
            outcome_hit=hit,
        )
        updated += 1
    return updated


class DailyScheduler:
    """Einzelprozess-Hintergrundscheduler mit SIGTERM-sauberem Stopp."""

    def __init__(
        self,
        db: AppDatabase,
        secrets: SecretsStore,
        run_callback: Callable[[str, str], Dict[str, Any]],
        *,
        demo_mode: bool = False,
        poll_interval_seconds: float = 10.0,
        import_dir: Path = IMPORT_DIR,
        import_lock: Optional[threading.Lock] = None,
    ) -> None:
        self.db = db
        self.secrets = secrets
        self.run_callback = run_callback
        self.demo_mode = demo_mode
        self.poll_interval_seconds = poll_interval_seconds
        self.import_dir = import_dir
        self.import_lock = import_lock or threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.last_tick_at = ""
        self.last_backup_date = ""
        self.last_error = ""

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="daily-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)

    def status(self) -> Dict[str, Any]:
        settings = self.db.get_settings()
        nxt = compute_next_run_info(settings)
        return {
            "running": bool(self._thread and self._thread.is_alive()),
            "demo_mode_disabled": self.demo_mode,
            "last_tick_at": self.last_tick_at,
            "last_backup_date": self.last_backup_date,
            "last_error": self.last_error,
            **nxt,
        }

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception as exc:
                self.last_error = str(exc)
            self._stop_event.wait(self.poll_interval_seconds)

    def _tick(self) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        self.last_tick_at = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        if self.demo_mode:
            return

        settings = self.db.get_settings()

        # Automatischer Trade-Republic CSV Watch-Ordner (/import -> einlesen -> sofort loeschen)
        if settings.get("tr_import_enabled", True):
            if self.import_lock.acquire(blocking=False):
                try:
                    scan_import_directory(
                        self.db,
                        self.secrets,
                        self.import_dir,
                        allow_network=not self.demo_mode,
                        min_file_age_seconds=1.0,
                    )
                except Exception as exc:
                    self.last_error = f"Import-Fehler: {exc}"
                finally:
                    self.import_lock.release()

        # Taegliches automatisches SQLite-Online-Backup (Zero-Maintenance!)
        today_utc = now.strftime("%Y-%m-%d")
        if self.last_backup_date != today_utc:
            try:
                self.db.create_backup(tag="daily")
                self.last_backup_date = today_utc
            except Exception as exc:
                self.last_error = f"Backup-Fehler: {exc}"

        if not settings.get("scheduler_enabled", True):
            return

        info = compute_next_run_info(settings, now_utc=now)
        target_date = str(info.get("target_date_local", ""))
        if info.get("is_due_now") and target_date and not self.db.has_scheduled_run_for_date(target_date):
            if self.secrets.get("gemini_api_key"):
                self.run_callback("live", target_date)
                try:
                    evaluate_due_forecasts(self.db, self.secrets)
                except Exception:
                    pass
