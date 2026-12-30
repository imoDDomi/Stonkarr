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
from .forecasts import outcome
from .llm import resolve_llm_config
from .providers import fetch_alpaca_bars, fetch_eodhd_eod, is_eodhd_cached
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


def evaluate_due_forecasts(
    db: AppDatabase, secrets: SecretsStore, *, histories: Optional[dict] = None,
) -> int:
    """Group by the original instrument, not the current contents of the watchlist."""
    today = dt.datetime.now(dt.timezone.utc).date()
    groups: Dict[tuple, list] = {}
    for fc in db.get_due_unevaluated_forecasts():
        try:
            ref = dt.date.fromisoformat(fc["reference_date"])
            issued = dt.date.fromisoformat(fc["created_at"][:10])
        except ValueError:
            continue
        if (today - max(ref, issued)).days >= fc["horizon_days"]:
            groups.setdefault((fc["reference_provider"], fc["reference_symbol"]), []).append(fc)
    if not groups:
        return 0

    a_key, a_sec = secrets.get("alpaca_api_key"), secrets.get("alpaca_api_secret")
    e_key = secrets.get("eodhd_api_key")
    cap = int(db.get_settings()["eodhd_daily_units_cap"])
    used = int(db.get_today_usage().get("eodhd", {}).get("units_used", 0))
    updated = 0
    for (provider, ticker), calls in groups.items():
        first = min(f["anchor_date"] or f["reference_date"] for f in calls)
        days = max(35, (today - dt.date.fromisoformat(first)).days + 2)
        closes = (histories or {}).get((provider, ticker), {})
        if first not in closes:
            if provider == "alpaca_basic_sip" and a_key and a_sec:
                result = fetch_alpaca_bars(ticker, a_key, a_sec, days=days)
                db.record_usage("alpaca", units=1, requests=1)
            elif provider == "eodhd_free" and e_key and (used < cap or is_eodhd_cached(ticker, days)):
                result = fetch_eodhd_eod(ticker, e_key, days=days)
                units = int(result.get("units_used", 1))
                if units:
                    db.record_usage("eodhd", units=units, requests=1)
                    used += units
            else:
                result = {}
            if result.get("ok"):
                closes = result.get("daily_closes") or closes
        for fc in calls:
            values = outcome(fc, closes, today)
            if values:
                updated += int(db.record_forecast_outcome(fc["id"], **values))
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
        self.last_evaluation_date = ""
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
        if not info.get("is_due_now") or not target_date:
            return
        provider = resolve_llm_config(settings)["primary_provider"]
        if self.secrets.get(f"{provider}_api_key") and not self.db.has_scheduled_run_for_date(target_date):
            self.run_callback("live", target_date)
            self.last_evaluation_date = target_date
        elif self.last_evaluation_date != target_date:
            # Price checks remain useful without an LLM key or after a restart.
            self.last_evaluation_date = target_date
            evaluate_due_forecasts(self.db, self.secrets)
