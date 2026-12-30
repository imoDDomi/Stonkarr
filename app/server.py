"""Produktions-Webserver fuer Stonkarr (Einzelcontainer, SIGTERM-fest, Auth/CSRF)."""

from __future__ import annotations

import argparse
import ipaddress
import json
import mimetypes
import os
import re
import signal
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import APP_NAME, __version__
from .auth import AuthManager, RateLimitError
from .config import APP_ENV, BUILD_SHA, DEMO_MODE, EXTERNAL_BASE_URL, IMPORT_DIR, STATIC_DIR
from .evidence import assert_no_private_leak, build_demo_evidence_packet, build_live_evidence_packet
from .http_utils import UnsafeUrlError, validate_api_base, validate_public_url
from .llm import (
    DEFAULT_GEMINI_MODELS,
    DEFAULT_NVIDIA_MODELS,
    NVIDIA_DEFAULT_BASE_URL,
    SUPPORTED_LLM_PROVIDERS,
    analyze_with_llm,
    clear_models_cache,
    list_gemini_models,
    list_nvidia_models,
    ping_llm_provider,
    resolve_llm_config,
    simulate_demo_analysis,
)
from .notifications import dispatch_report_notifications
from .providers import calculate_eodhd_budget_projection, capture_reference_quotes, run_provider_health_checks
from .resolver import enrich_all_stocks, resolve_stock_metadata
from .scheduler import DailyScheduler, evaluate_due_forecasts
from .scoring import validate_and_score_report
from .secrets_store import SecretsStore
from .storage import AppDatabase
from .tr_importer import apply_tr_import, scan_import_directory


class AppContext:
    """Kapselt Datenbank, Geheimnisse, Auth, Scheduler und Exklusivsperre fuer Tageslaeufe."""

    def __init__(
        self,
        *,
        db: Optional[AppDatabase] = None,
        secrets: Optional[SecretsStore] = None,
        auth: Optional[AuthManager] = None,
        import_dir: Path = IMPORT_DIR,
        demo_mode: bool = DEMO_MODE,
        start_scheduler: bool = True,
    ) -> None:
        self.db = db or AppDatabase()
        self.secrets = SecretsStore(demo=True) if demo_mode else (secrets or SecretsStore())
        self.auth = auth or AuthManager(require_auth=not demo_mode)
        self.import_dir = import_dir
        self.demo_mode = demo_mode
        self.run_lock = threading.Lock()
        self.import_lock = threading.Lock()
        self._run_state_lock = threading.Lock()
        self._run_state: Dict[str, Any] = {
            "running": False,
            "job_id": 0,
            "mode": "",
            "trigger_source": "",
            "model_label": "",
            "phase": "",
            "started_mono": 0.0,
            "run_id": None,
            "notifications": [],
            "error": "",
        }
        self.scheduler = DailyScheduler(
            self.db,
            self.secrets,
            run_callback=self._scheduled_run_callback,
            demo_mode=self.demo_mode,
            import_dir=self.import_dir,
            import_lock=self.import_lock,
        )
        if start_scheduler:
            self.scheduler.start()

    def shutdown(self) -> None:
        self.scheduler.stop()

    def _scheduled_run_callback(self, mode: str, target_date_local: str) -> Dict[str, Any]:
        return self.execute_analysis_run(
            mode=mode,
            trigger_source="scheduled",
            run_date_local=target_date_local,
            notify=True,
        )

    def _set_run_phase(self, phase: str, *, model_label: Optional[str] = None) -> None:
        with self._run_state_lock:
            self._run_state["phase"] = phase
            if model_label is not None:
                self._run_state["model_label"] = model_label

    def get_run_status(self) -> Dict[str, Any]:
        with self._run_state_lock:
            st = dict(self._run_state)
        started_m = float(st.pop("started_mono", 0.0) or 0.0)
        st["elapsed_seconds"] = int(time.monotonic() - started_m) if st.get("running") and started_m > 0 else 0
        return st

    def start_async_run(
        self,
        mode: str = "live",
        *,
        trigger_source: str = "manual",
        notify: bool = False,
        base_url_override: str = "",
    ) -> Dict[str, Any]:
        if mode not in ("demo", "live"):
            raise ValueError("Modus muss 'demo' oder 'live' sein.")
        if self.demo_mode and mode == "live":
            raise ValueError("Im Demo-Profil sind Live-Laeufe deaktiviert. Nutze den Demo-Lauf.")
        model_label = "demo-simulator"
        if mode == "live":
            llm_cfg = resolve_llm_config(self.db.get_settings())
            p_prov = llm_cfg["primary_provider"]
            model_label = f"{p_prov}:{llm_cfg['primary_model']}"
            if p_prov == "nvidia" and not self.secrets.get("nvidia_api_key"):
                raise ValueError(
                    "Fuer den Live-Lauf mit NVIDIA NIM wird ein NVIDIA-API-Key benoetigt (Tab 'Einstellungen & Push') – "
                    "oder waehle Google Gemini als Primaer-Anbieter."
                )
            if p_prov == "gemini" and not self.secrets.get("gemini_api_key"):
                raise ValueError(
                    "Fuer den Live-Lauf mit Google Gemini wird ein Gemini-API-Key benoetigt (Tab 'Einstellungen & Push') – "
                    "oder waehle NVIDIA NIM als Primaer-Anbieter."
                )

        with self._run_state_lock:
            if self._run_state["running"] or self.run_lock.locked():
                raise RuntimeError("Es laeuft bereits eine Analyse. Bitte kurz warten.")
            job_id = int(self._run_state.get("job_id", 0)) + 1
            self._run_state = {
                "running": True,
                "job_id": job_id,
                "mode": mode,
                "trigger_source": trigger_source,
                "model_label": model_label,
                "phase": "Marktdaten & Nachrichten werden gesammelt…" if mode == "live" else "Demo-Lauf startet…",
                "started_mono": time.monotonic(),
                "run_id": None,
                "notifications": [],
                "error": "",
            }

        def _worker() -> None:
            try:
                saved = self.execute_analysis_run(
                    mode=mode,
                    trigger_source=trigger_source,
                    notify=notify,
                    base_url_override=base_url_override,
                    _already_tracked=True,
                )
                notifs = saved.pop("_notifications", [])
                with self._run_state_lock:
                    self._run_state["running"] = False
                    self._run_state["phase"] = ""
                    self._run_state["run_id"] = saved.get("id")
                    self._run_state["notifications"] = notifs
                    self._run_state["error"] = ""
            except Exception as exc:
                err_txt = self.secrets.redact_text(str(exc))
                print(f"[run] Async run failed: {type(exc).__name__}", flush=True)
                with self._run_state_lock:
                    self._run_state["running"] = False
                    self._run_state["phase"] = ""
                    self._run_state["error"] = err_txt

        t = threading.Thread(target=_worker, name=f"stonkarr-run-{job_id}", daemon=True)
        t.start()
        return self.get_run_status()

    def execute_analysis_run(
        self,
        mode: str = "live",
        *,
        trigger_source: str = "manual",
        run_date_local: str = "",
        notify: bool = False,
        base_url_override: str = "",
        _already_tracked: bool = False,
    ) -> Dict[str, Any]:
        if mode not in ("demo", "live"):
            raise ValueError("Modus muss 'demo' oder 'live' sein.")
        if self.demo_mode and mode == "live":
            raise ValueError("Im Demo-Profil sind Live-Laeufe deaktiviert. Nutze den Demo-Lauf.")

        if not self.run_lock.acquire(blocking=False):
            raise RuntimeError("Es laeuft bereits eine Analyse. Bitte kurz warten.")

        if not _already_tracked:
            with self._run_state_lock:
                job_id = int(self._run_state.get("job_id", 0)) + 1
                self._run_state = {
                    "running": True,
                    "job_id": job_id,
                    "mode": mode,
                    "trigger_source": trigger_source,
                    "model_label": "",
                    "phase": "Marktdaten & Nachrichten werden gesammelt…" if mode == "live" else "Demo-Lauf startet…",
                    "started_mono": time.monotonic(),
                    "run_id": None,
                    "notifications": [],
                    "error": "",
                }

        saved_run_id: Optional[int] = None
        saved_notifs: List[Dict[str, Any]] = []
        run_error = ""
        try:
            settings = self.db.get_settings()
            llm_cfg = resolve_llm_config(settings)
            primary_provider = llm_cfg["primary_provider"]
            primary_model = llm_cfg["primary_model"]
            fallback_provider = llm_cfg["fallback_provider"]
            fallback_model = llm_cfg["fallback_model"]
            nvidia_base_url = llm_cfg["nvidia_base_url"]
            thinking = llm_cfg["thinking_level"]
            timeout_seconds = float(int(llm_cfg.get("timeout_minutes", "20"))) * 60.0
            self._set_run_phase(
                "Marktdaten & Nachrichten werden gesammelt…" if mode == "live" else "Demo-Belege werden erstellt…",
                model_label=f"{primary_provider}:{primary_model}" if mode == "live" else "demo-simulator",
            )

            if mode == "live":
                g_key = self.secrets.get("gemini_api_key")
                n_key = self.secrets.get("nvidia_api_key")
                if primary_provider == "nvidia" and not n_key:
                    raise ValueError(
                        "Fuer den Live-Lauf mit NVIDIA NIM wird ein NVIDIA-API-Key benoetigt (Tab 'Einstellungen & Push') – "
                        "oder waehle Google Gemini als Primaer-Anbieter."
                    )
                if primary_provider == "gemini" and not g_key:
                    raise ValueError(
                        "Fuer den Live-Lauf mit Google Gemini wird ein Gemini-API-Key benoetigt (Tab 'Einstellungen & Push') – "
                        "oder waehle NVIDIA NIM als Primaer-Anbieter."
                    )
                # Grosszuegiger interner Schutz gegen Endlosschleifen (ohne Test-Pings zu zaehlen)
                today_live_runs = sum(
                    1
                    for r in self.db.list_analysis_runs(limit=60)
                    if r.get("mode") == "live" and str(r.get("created_at", "")).startswith(time.strftime("%Y-%m-%d", time.gmtime()))
                )
                if today_live_runs >= 50:
                    raise ValueError("Interner Tages-Schutz erreicht (50 Live-Laeufe heute).")
                t0 = time.monotonic()
                print(
                    f"[run] Collecting live market data & news (trigger={trigger_source}, primary={primary_provider}:{primary_model}, timeout={int(timeout_seconds)}s)...",
                    flush=True,
                )
                histories: Dict[tuple, dict] = {}
                evidence_packet = build_live_evidence_packet(self.db, self.secrets, histories=histories)
                try:
                    evaluate_due_forecasts(self.db, self.secrets, histories=histories)
                except Exception as exc:
                    self.scheduler.last_error = f"Forecast evaluation: {type(exc).__name__}"
                print(
                    f"[run] Evidence collected in {int((time.monotonic() - t0) * 1000)} ms "
                    f"({len(evidence_packet.get('stocks', []))} stocks, "
                    f"{evidence_packet.get('diagnostics', {}).get('total_evidence', 0)} items, "
                    f"{len(evidence_packet.get('diagnostics', {}).get('failed_sources', []))} failed sources)",
                    flush=True,
                )
            else:
                evidence_packet = build_demo_evidence_packet(self.db)

            evidence_packet["language"] = str(settings.get("ui_language", "en")).lower()

            leaks = assert_no_private_leak(evidence_packet, self.secrets)
            if leaks:
                raise RuntimeError("Datenschutz-Schutz ausgeloest: " + "; ".join(leaks))

            if mode == "live":
                self._set_run_phase(f"KI-Analyse laeuft ({primary_provider}: {primary_model})…")
                llm_res = analyze_with_llm(
                    evidence_packet,
                    primary_provider=primary_provider,
                    primary_model=primary_model,
                    fallback_provider=fallback_provider,
                    fallback_model=fallback_model,
                    thinking_level=thinking,
                    gemini_api_key=self.secrets.get("gemini_api_key"),
                    nvidia_api_key=self.secrets.get("nvidia_api_key"),
                    nvidia_base_url=nvidia_base_url,
                    timeout_seconds=timeout_seconds,
                    progress_callback=lambda msg: self._set_run_phase(msg),
                )
                provider_used = str(llm_res.get("provider_used") or primary_provider)
                if provider_used not in SUPPORTED_LLM_PROVIDERS:
                    provider_used = primary_provider
                self.db.record_usage(
                    provider_used,
                    units=1,
                    requests=1,
                    input_tokens=int(llm_res.get("input_tokens", 0)),
                    output_tokens=int(llm_res.get("output_tokens", 0)),
                    thinking_tokens=int(llm_res.get("thinking_tokens", 0)),
                )
            else:
                llm_res = simulate_demo_analysis(evidence_packet)

            actual_model_used = str(llm_res.get("model_used") or primary_model) if mode == "live" else "demo-simulator"
            diag = evidence_packet.get("diagnostics", {})

            if not llm_res.get("ok"):
                err_saved = self.db.save_analysis_run(
                    mode=mode,
                    model_used=actual_model_used,
                    thinking_level=thinking,
                    status="error",
                    stocks_count=len(evidence_packet.get("stocks", [])),
                    evidence_count=int(diag.get("total_evidence", 0)),
                    paywall_ratio=float(diag.get("paywall_ratio", 0.0)),
                    validation_issues_count=1,
                    latency_ms=int(llm_res.get("latency_ms", 0)),
                    input_tokens=int(llm_res.get("input_tokens", 0)),
                    output_tokens=int(llm_res.get("output_tokens", 0)),
                    thinking_tokens=int(llm_res.get("thinking_tokens", 0)),
                    macro=evidence_packet.get("macro", {}),
                    evidence=evidence_packet,
                    report={"error": self.secrets.redact_text(str(llm_res.get("error", "Unbekannter KI-Fehler")))},
                    raw_prompt_preview=str(llm_res.get("prompt_preview", "")),
                    trigger_source=trigger_source,
                    run_date_local=run_date_local,
                )
                saved_run_id = err_saved.get("id")
                return err_saved

            self._set_run_phase("Bericht wird geprueft & gespeichert…")
            scored_report = validate_and_score_report(evidence_packet, llm_res["parsed"])
            if mode == "live":
                capture_reference_quotes(self.db, self.secrets, scored_report)
            saved = self.db.save_analysis_run(
                mode=mode,
                model_used=actual_model_used,
                thinking_level=thinking,
                status="ok",
                stocks_count=len(evidence_packet.get("stocks", [])),
                evidence_count=int(diag.get("total_evidence", 0)),
                paywall_ratio=float(diag.get("paywall_ratio", 0.0)),
                validation_issues_count=len(scored_report.get("validation_issues", [])),
                latency_ms=int(llm_res.get("latency_ms", 0)),
                input_tokens=int(llm_res.get("input_tokens", 0)),
                output_tokens=int(llm_res.get("output_tokens", 0)),
                thinking_tokens=int(llm_res.get("thinking_tokens", 0)),
                macro=evidence_packet.get("macro", {}),
                evidence=evidence_packet,
                report=scored_report,
                raw_prompt_preview=str(llm_res.get("prompt_preview", "")),
                trigger_source=trigger_source,
                run_date_local=run_date_local,
            )

            # Zustellung erst nach konsistenter Speicherung des Berichts!
            notif_results: List[Dict[str, Any]] = []
            if notify and mode == "live" and not self.demo_mode:
                try:
                    notif_results = dispatch_report_notifications(
                        self.db,
                        self.secrets,
                        saved,
                        force_test=False,
                        base_url_override=base_url_override,
                    )
                except Exception as exc:
                    print(f"[notify] Dispatch failed: {type(exc).__name__}", flush=True)
            saved_run_id = saved.get("id")
            saved_notifs = notif_results
            saved["_notifications"] = notif_results
            return saved
        except Exception as exc:
            run_error = self.secrets.redact_text(str(exc))
            raise
        finally:
            if not _already_tracked:
                with self._run_state_lock:
                    self._run_state["running"] = False
                    self._run_state["phase"] = ""
                    self._run_state["run_id"] = saved_run_id
                    self._run_state["notifications"] = saved_notifs
                    self._run_state["error"] = run_error
            self.run_lock.release()


CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)
PUBLIC_ICON_PATHS = ("/icon.svg", "/icon.png", "/apple-touch-icon.png", "/favicon.ico")
STATIC_ASSET_PATHS = (
    "/styles.css",
    "/app.js",
    "/theme-init.js",
    "/icon.svg",
    "/icon.png",
    "/apple-touch-icon.png",
    "/manifest.webmanifest",
)


def make_handler(ctx: AppContext):
    class AppRequestHandler(BaseHTTPRequestHandler):
        server_version = "Stonkarr"
        sys_version = ""

        def version_string(self) -> str:
            return "Stonkarr"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Keep request targets, query strings and header values out of logs.
            pass

        def _internal_error(self, exc: Exception) -> None:
            # Exception messages can contain imported values or provider responses.
            print(f"[app] {self.command} failed: {type(exc).__name__}", flush=True)
            self._send_json({"error": "Internal server error."}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def _is_https_request(self) -> bool:
            xfp = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
            return xfp == "https"

        def _send_security_headers(self, *, is_public_icon: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
            self.send_header("Cross-Origin-Opener-Policy", "same-origin")
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin" if is_public_icon else "same-origin")
            self.send_header("Content-Security-Policy", CSP_POLICY)
            if self._is_https_request():
                self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

        def _send_json(self, data: Any, status: int = HTTPStatus.OK, *, extra_headers: Optional[Dict[str, str]] = None) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self._send_security_headers()
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _send_file(self, path: Path, *, head_only: bool = False, is_public_icon: bool = False) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "Nicht gefunden"}, HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(path))
            content_type = mime or "application/octet-stream"
            if content_type.startswith("text/") or content_type.endswith("javascript"):
                content_type += "; charset=utf-8"
            raw = path.read_bytes()
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-cache")
                self._send_security_headers(is_public_icon=is_public_icon)
                self.end_headers()
                if not head_only:
                    self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            limit = (12 * 1024 * 1024 if urlparse(self.path).path == "/api/v1/import/csv" else 128 * 1024)
            if not 0 <= length <= limit or self.headers.get("Transfer-Encoding"):
                raise ValueError("Invalid request length.")
            if length and self.headers.get_content_type() != "application/json":
                raise ValueError("Expected application/json.")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            if not raw.strip():
                return {}
            parsed = json.loads(raw.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("JSON-Objekt erwartet.")
            return parsed

        def _detect_request_base_url(self) -> str:
            host = (self.headers.get("Host") or "").strip()
            if not re.fullmatch(r"(?:[a-zA-Z0-9.-]+|\[[0-9a-fA-F:]+\])(?::\d{1,5})?", host):
                return ""
            proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
            if proto not in ("http", "https"):
                proto = "https" if EXTERNAL_BASE_URL.startswith("https://") else "http"
            return f"{proto}://{host}".rstrip("/")

        def _check_auth(self, *, write: bool = False) -> bool:
            cookie = self.headers.get("Cookie", "")
            csrf = self.headers.get("X-CSRF-Token", "")
            if not ctx.auth.is_request_authorized(cookie, require_csrf=write, csrf_header=csrf):
                self._send_json({"error": "Anmeldung erforderlich."}, HTTPStatus.UNAUTHORIZED)
                return False
            return True

        def do_HEAD(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path in ("/health/live", "/health/ready"):
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self._send_security_headers()
                self.end_headers()
                return
            if path in ("/", "/index.html"):
                self._send_file(STATIC_DIR / "index.html", head_only=True)
                return
            if path in STATIC_ASSET_PATHS:
                self._send_file(STATIC_DIR / path.lstrip("/"), head_only=True, is_public_icon=path in PUBLIC_ICON_PATHS)
                return
            if path == "/favicon.ico":
                self._send_file(STATIC_DIR / "icon.png", head_only=True, is_public_icon=True)
                return
            self.send_response(HTTPStatus.NOT_FOUND)
            self._send_security_headers()
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path

            # Oeffentliche Health- & Auth-Status-Endpunkte (ohne sensible Details)
            if path == "/health/live":
                self._send_json({"status": "ok", "app": APP_NAME, "version": __version__, "build_sha": BUILD_SHA})
                return

            if path == "/health/ready":
                self._send_json(
                    {
                        "status": "ok",
                        "version": __version__,
                        "schema_version": ctx.db.schema_version,
                        "scheduler_running": ctx.scheduler.status()["running"],
                        "demo_mode": ctx.demo_mode,
                    }
                )
                return

            if path == "/api/v1/auth/status":
                status_payload = dict(ctx.auth.status(self.headers.get("Cookie", "")))
                status_payload["ui_language"] = str(ctx.db.get_settings().get("ui_language", "en")).lower()
                self._send_json(status_payload)
                return

            if path in ("/", "/index.html"):
                self._send_file(STATIC_DIR / "index.html")
                return
            if path in STATIC_ASSET_PATHS:
                self._send_file(STATIC_DIR / path.lstrip("/"), is_public_icon=path in PUBLIC_ICON_PATHS)
                return
            if path == "/favicon.ico":
                self._send_file(STATIC_DIR / "icon.png", is_public_icon=True)
                return

            if not self._check_auth(write=False):
                return

            if path == "/api/v1/state":
                settings = ctx.db.get_settings()
                detected = self._detect_request_base_url()
                stocks = ctx.db.list_stocks()
                forecasts = ctx.db.list_forecasts(limit=61)
                eodhd_cap = int(settings.get("eodhd_daily_units_cap", 20))
                effective_base_url = (
                    str(settings.get("external_base_url", "")).strip()
                    or EXTERNAL_BASE_URL
                    or detected
                )
                self._send_json(
                    {
                        "version": __version__,
                        "build_sha": BUILD_SHA,
                        "app_env": APP_ENV,
                        "demo_mode": ctx.demo_mode,
                        "external_base_url": effective_base_url,
                        "schema_version": ctx.db.schema_version,
                        "auth": ctx.auth.status(self.headers.get("Cookie", "")),
                        "settings": settings,
                        "secrets": ctx.secrets.status_summary(),
                        "stocks": stocks,
                        "sources": ctx.db.list_sources(),
                        "provider_checks": ctx.db.get_latest_provider_checks(),
                        "runs": ctx.db.list_analysis_runs(limit=30),
                        "today_usage": ctx.db.get_today_usage(),
                        "eodhd_projection": calculate_eodhd_budget_projection(stocks, daily_cap=eodhd_cap),
                        "scheduler": ctx.scheduler.status(),
                        "active_run": ctx.get_run_status(),
                        "forecasts": forecasts[:60],
                        "forecast_symbols": ctx.db.forecast_symbols(),
                        "forecast_models": ctx.db.forecast_models(),
                        "more": len(forecasts) > 60,
                        "forecast_stats": ctx.db.get_forecast_stats(),
                        "notifications": ctx.db.list_notifications(limit=25),
                        "backups": ctx.db.list_backups(),
                        "import_dir": str(ctx.import_dir),
                        "import_history": ctx.db.list_import_history(limit=15),
                    }
                )
                return

            if path == "/api/v1/forecasts":
                qs = parse_qs(urlparse(self.path).query)
                symbol = qs.get("symbol", [""])[0].strip().upper()
                model = qs.get("model", [""])[0].strip()
                before = qs.get("before", ["0"])[0]
                if not re.fullmatch(r"[0-9]{1,18}", before) or len(symbol) > 64:
                    self._send_json({"error": "Invalid journal filter."}, HTTPStatus.BAD_REQUEST)
                    return
                rows = ctx.db.list_forecasts(limit=61, before=int(before), symbol=symbol, model=model)
                self._send_json({
                    "forecasts": rows[:60], "more": len(rows) > 60,
                    "forecast_stats": ctx.db.get_forecast_stats(symbol, model),
                })
                return

            if path == "/api/v1/llm/models":
                qs = parse_qs(urlparse(self.path).query)
                only_prov = (qs.get("provider", [""])[0] or "").strip().lower()
                force_refresh = (qs.get("refresh", ["0"])[0] or "0").strip().lower() in ("1", "true", "yes")
                req_base_url = (qs.get("base_url", [""])[0] or "").strip().rstrip("/")
                settings = ctx.db.get_settings()
                cfg = resolve_llm_config(settings)
                eff_nvidia_url = cfg["nvidia_base_url"]
                if req_base_url and req_base_url != eff_nvidia_url:
                    self._send_json({"error": "Save the API base URL first."}, HTTPStatus.BAD_REQUEST)
                    return

                out_models: Dict[str, Any] = {}
                if not only_prov or only_prov == "gemini":
                    if ctx.demo_mode:
                        out_models["gemini"] = {
                            "ok": True,
                            "live": False,
                            "provider": "gemini",
                            "count": len(DEFAULT_GEMINI_MODELS),
                            "models": list(DEFAULT_GEMINI_MODELS),
                            "error": "",
                        }
                    else:
                        g_res = list_gemini_models(ctx.secrets.get("gemini_api_key"), force_refresh=force_refresh)
                        if g_res.get("error"):
                            g_res["error"] = ctx.secrets.redact_text(str(g_res["error"]))
                        out_models["gemini"] = g_res
                if not only_prov or only_prov == "nvidia":
                    if ctx.demo_mode:
                        out_models["nvidia"] = {
                            "ok": True,
                            "live": False,
                            "provider": "nvidia",
                            "count": len(DEFAULT_NVIDIA_MODELS),
                            "models": list(DEFAULT_NVIDIA_MODELS),
                            "error": "",
                        }
                    else:
                        n_res = list_nvidia_models(
                            ctx.secrets.get("nvidia_api_key"),
                            base_url=eff_nvidia_url,
                            force_refresh=force_refresh,
                        )
                        if n_res.get("error"):
                            n_res["error"] = ctx.secrets.redact_text(str(n_res["error"]))
                        out_models["nvidia"] = n_res
                self._send_json(out_models)
                return

            if path == "/api/v1/runs/status":
                self._send_json(ctx.get_run_status())
                return

            if path == "/api/v1/reports/latest":
                latest = ctx.db.get_latest_ok_run()
                if not latest:
                    self._send_json({"error": "Noch kein Bericht vorhanden"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(latest)
                return

            m_run = re.fullmatch(r"/api/v1/runs/(\d+)", path)
            if m_run:
                run = ctx.db.get_analysis_run(int(m_run.group(1)))
                if not run:
                    self._send_json({"error": "Analyselauf nicht gefunden"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_json(run)
                return

            self._send_json({"error": "Route nicht gefunden"}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": f"Ungueltiges JSON: {exc}"}, HTTPStatus.BAD_REQUEST)
                return

            is_https = self._is_https_request()
            client_id = str(self.client_address[0]) if self.client_address else "unknown"

            try:
                # Auth-Routen (ohne vorherige Session)
                if path == "/api/v1/auth/setup":
                    remember_me = bool(body.get("remember_me", True))
                    sid, csrf = ctx.auth.setup_admin(
                        str(body.get("username", "admin")),
                        str(body.get("password", "")),
                        str(body.get("setup_key", "")),
                        remember_me=remember_me,
                        client_id=client_id,
                    )
                    self._send_json(
                        {"ok": True, "csrf_token": csrf, "remember_me": remember_me},
                        extra_headers={
                            "Set-Cookie": ctx.auth.build_set_cookie_header(sid, secure=is_https, remember_me=remember_me)
                        },
                    )
                    return

                if path == "/api/v1/auth/login":
                    remember_me = bool(body.get("remember_me", False))
                    sid, csrf = ctx.auth.login(
                        str(body.get("username", "")),
                        str(body.get("password", "")),
                        remember_me=remember_me,
                        client_id=client_id,
                    )
                    self._send_json(
                        {"ok": True, "csrf_token": csrf, "remember_me": remember_me},
                        extra_headers={
                            "Set-Cookie": ctx.auth.build_set_cookie_header(sid, secure=is_https, remember_me=remember_me)
                        },
                    )
                    return

                if path == "/api/v1/auth/logout":
                    cookie_hdr = self.headers.get("Cookie", "")
                    if ctx.auth.require_auth and ctx.auth.get_session_from_cookie(cookie_hdr) is not None:
                        if not self._check_auth(write=True):
                            return
                    ctx.auth.logout(cookie_hdr)
                    self._send_json(
                        {"ok": True},
                        extra_headers={"Set-Cookie": ctx.auth.build_clear_cookie_header(secure=is_https)},
                    )
                    return

                if not self._check_auth(write=True):
                    return

                if path == "/api/v1/settings":
                    body = dict(body)
                    body.pop("detected_base_url", None)
                    for key in ("scheduler_enabled", "notifications_enabled", "pushover_high_priority_on_action",
                                "tr_import_enabled", "tr_import_include_funds", "tr_import_disable_sold"):
                        if key in body and not isinstance(body[key], bool):
                            raise ValueError(f"{key} must be a boolean.")
                    for key, choices in (("gemini_thinking_level", ("LOW", "MEDIUM", "HIGH")),
                                         ("notify_mode", ("daily_digest", "actionable_only")),
                                         ("schedule_preset", ("europe_close", "us_close", "custom"))):
                        if key in body and body[key] not in choices:
                            raise ValueError(f"Invalid {key}.")
                    if "schedule_time_hhmm" in body and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", str(body["schedule_time_hhmm"])):
                        raise ValueError("Invalid schedule time.")
                    for key, low, high in (("max_evidence_per_stock", 3, 12), ("eodhd_daily_units_cap", 1, 100),
                                           ("backup_retention_count", 1, 365), ("publish_missed_after_minutes", 1, 1440),
                                           ("pushover_priority", -1, 1)):
                        if key in body and (type(body[key]) is not int or not low <= body[key] <= high):
                            raise ValueError(f"{key} must be an integer between {low} and {high}.")
                    for key in ("llm_primary_model", "llm_fallback_model", "gemini_model", "gemini_fallback_model", "nvidia_model"):
                        if key in body and (not isinstance(body[key], str) or not re.fullmatch(r"[A-Za-z0-9:._/@+-]{0,200}", body[key])):
                            raise ValueError("Invalid model ID.")
                    if "ui_language" in body:
                        lang = str(body.get("ui_language", "en")).strip().lower()
                        if lang not in ("en", "de"):
                            raise ValueError("ui_language must be 'en' or 'de'.")
                        body["ui_language"] = lang
                    ext_url = str(body.get("external_base_url", "")).strip().rstrip("/")
                    if "external_base_url" in body:
                        if ext_url:
                            validate_public_url(ext_url, allow_private=True)
                        body["external_base_url"] = ext_url
                    if "llm_primary_provider" in body:
                        pp = str(body.get("llm_primary_provider", "gemini")).strip().lower()
                        if pp not in SUPPORTED_LLM_PROVIDERS:
                            raise ValueError("llm_primary_provider must be 'gemini' or 'nvidia'.")
                        body["llm_primary_provider"] = pp
                    if "llm_fallback_provider" in body:
                        fp = str(body.get("llm_fallback_provider", "none")).strip().lower()
                        if fp not in ("none", *SUPPORTED_LLM_PROVIDERS):
                            raise ValueError("llm_fallback_provider must be 'none', 'gemini' or 'nvidia'.")
                        body["llm_fallback_provider"] = fp
                    if "nvidia_base_url" in body:
                        n_url = str(body.get("nvidia_base_url", "")).strip().rstrip("/")
                        if n_url and n_url != NVIDIA_DEFAULT_BASE_URL:
                            validate_api_base(n_url)
                            body["nvidia_base_url"] = n_url
                        else:
                            body["nvidia_base_url"] = NVIDIA_DEFAULT_BASE_URL
                    if "llm_timeout_minutes" in body:
                        try:
                            tm = int(body.get("llm_timeout_minutes", 20))
                        except (TypeError, ValueError) as exc:
                            raise ValueError("llm_timeout_minutes muss eine ganze Zahl zwischen 1 und 60 sein.") from exc
                        if tm < 1 or tm > 60:
                            raise ValueError("llm_timeout_minutes muss zwischen 1 und 60 Minuten liegen.")
                        body["llm_timeout_minutes"] = tm
                    # Synchronisiere Einzelmodell-Felder fuer direkte Provider-Health-Checks
                    cur_settings = ctx.db.get_settings()
                    eff_pp = str(body.get("llm_primary_provider", cur_settings.get("llm_primary_provider", "gemini"))).strip().lower()
                    eff_fp = str(body.get("llm_fallback_provider", cur_settings.get("llm_fallback_provider", "gemini"))).strip().lower()
                    eff_pm = str(body.get("llm_primary_model", "")).strip()
                    eff_fm = str(body.get("llm_fallback_model", "")).strip()
                    if eff_pp == "gemini" and eff_pm and "gemini_model" not in body:
                        body["gemini_model"] = eff_pm
                    if eff_pp == "nvidia" and eff_pm and "nvidia_model" not in body:
                        body["nvidia_model"] = eff_pm
                    if eff_fp == "gemini" and eff_fm and "gemini_fallback_model" not in body:
                        body["gemini_fallback_model"] = eff_fm
                    if eff_fp == "nvidia" and eff_fm and eff_pp != "nvidia" and "nvidia_model" not in body:
                        body["nvidia_model"] = eff_fm
                    updated = ctx.db.update_settings(body)
                    self._send_json({"settings": updated, "scheduler": ctx.scheduler.status()})
                    return

                if path == "/api/v1/secrets":
                    summary = ctx.secrets.save_updates(body)
                    clear_models_cache()
                    self._send_json({"secrets": summary})
                    return

                if path == "/api/v1/stocks":
                    ir_url = str(body.get("ir_feed_url", "")).strip()
                    if ir_url:
                        validate_public_url(ir_url)
                    settings = ctx.db.get_settings()
                    enriched = resolve_stock_metadata(
                        body,
                        secrets=ctx.secrets,
                        allow_network=not ctx.demo_mode,
                        force_refresh=False,
                        user_agent=str(settings.get("sec_user_agent") or ""),
                    )
                    source_tag = enriched.pop("_resolution_source", "")
                    saved = ctx.db.upsert_stock(enriched)
                    self._send_json({"stock": saved, "resolution_source": source_tag}, HTTPStatus.CREATED)
                    return

                if path == "/api/v1/stocks/enrich-all":
                    updated_stocks = enrich_all_stocks(ctx.db, ctx.secrets, allow_network=not ctx.demo_mode)
                    self._send_json({"updated_count": len(updated_stocks), "stocks": updated_stocks})
                    return

                m_toggle_stock = re.fullmatch(r"/api/v1/stocks/(\d+)/toggle", path)
                if m_toggle_stock:
                    ok = ctx.db.toggle_stock(int(m_toggle_stock.group(1)), bool(body.get("enabled", True)))
                    self._send_json({"ok": ok})
                    return

                if path == "/api/v1/sources":
                    url = str(body.get("url", "")).strip()
                    validate_public_url(url)
                    saved = ctx.db.add_source(body)
                    self._send_json({"source": saved}, HTTPStatus.CREATED)
                    return

                m_toggle_src = re.fullmatch(r"/api/v1/sources/(\d+)/toggle", path)
                if m_toggle_src:
                    ok = ctx.db.toggle_source(int(m_toggle_src.group(1)), bool(body.get("enabled", True)))
                    self._send_json({"ok": ok})
                    return

                if path == "/api/v1/providers/check":
                    only_provider = body.get("provider")
                    simulate = bool(body.get("simulate", False)) or ctx.demo_mode
                    checks = run_provider_health_checks(ctx.db, ctx.secrets, only_provider=only_provider, simulate=simulate)
                    self._send_json({"checks": checks, "latest_checks": ctx.db.get_latest_provider_checks()})
                    return

                if path == "/api/v1/llm/test":
                    provider = str(body.get("provider", "gemini")).strip().lower()
                    if provider not in SUPPORTED_LLM_PROVIDERS:
                        raise ValueError("Anbieter muss 'gemini' oder 'nvidia' sein.")
                    settings = ctx.db.get_settings()
                    cfg = resolve_llm_config(settings)
                    model = str(body.get("model", "")).strip() or (
                        cfg["nvidia_model"] if provider == "nvidia" else cfg["gemini_model"]
                    )
                    if not re.fullmatch(r"[A-Za-z0-9:._/@+-]{1,200}", model):
                        raise ValueError("Invalid model ID.")
                    base_url = str(body.get("base_url", "")).strip().rstrip("/") or cfg["nvidia_base_url"]
                    if provider == "nvidia":
                        if base_url != cfg["nvidia_base_url"]:
                            raise ValueError("Save the API base URL first.")
                        if not ctx.demo_mode:
                            validate_api_base(base_url)

                    check_name = "nvidia_api" if provider == "nvidia" else "gemini_api"
                    if ctx.demo_mode:
                        ping: Dict[str, Any] = {
                            "ok": True,
                            "provider_used": provider,
                            "model_used": model,
                            "latency_ms": 380,
                            "input_tokens": 24,
                            "output_tokens": 18,
                            "thinking_tokens": 0,
                        }
                        saved_chk = ctx.db.save_provider_check(
                            provider=check_name,
                            category="llm",
                            status="ok",
                            mode="demo",
                            latency_ms=380,
                            units_used=0,
                            summary=f"Demo: {model} OK.",
                            details={"provider": provider, "model": model},
                        )
                    else:
                        api_key = ctx.secrets.get("nvidia_api_key" if provider == "nvidia" else "gemini_api_key")
                        if not api_key:
                            label = "NVIDIA NIM" if provider == "nvidia" else "Gemini"
                            raise ValueError(f"Bitte zuerst den {label}-API-Key links speichern.")
                        ping = ping_llm_provider(
                            provider,
                            api_key,
                            model=model,
                            thinking_level="LOW",
                            base_url=base_url,
                        )
                        ctx.db.record_usage(
                            provider,
                            units=1,
                            requests=1,
                            input_tokens=int(ping.get("input_tokens", 0)),
                            output_tokens=int(ping.get("output_tokens", 0)),
                            thinking_tokens=int(ping.get("thinking_tokens", 0)),
                        )
                        err_clean = ctx.secrets.redact_text(" ".join(str(ping.get("error", "")).split())[:220])
                        if not ping.get("ok"):
                            ping["error"] = err_clean
                        saved_chk = ctx.db.save_provider_check(
                            provider=check_name,
                            category="llm",
                            status="ok" if ping.get("ok") else "error",
                            mode="live",
                            latency_ms=int(ping.get("latency_ms", 0)),
                            units_used=1,
                            summary=(
                                f"{model} OK in {ping['latency_ms']} ms."
                                if ping.get("ok")
                                else f"{'NVIDIA' if provider == 'nvidia' else 'Gemini'} Fehler ({model}): {err_clean}"
                            ),
                            details={"provider": provider, "model": model},
                        )
                        print(
                            f"[check] {saved_chk['provider']}: {saved_chk['status']} ({saved_chk['latency_ms']} ms)",
                            flush=True,
                        )
                    self._send_json(
                        {
                            "result": {
                                "ok": bool(ping.get("ok")),
                                "provider": provider,
                                "model": model,
                                "latency_ms": int(ping.get("latency_ms", 0)),
                                "input_tokens": int(ping.get("input_tokens", 0)),
                                "output_tokens": int(ping.get("output_tokens", 0)),
                                "thinking_tokens": int(ping.get("thinking_tokens", 0)),
                                "error": str(ping.get("error", "")),
                            },
                            "check": saved_chk,
                            "latest_checks": ctx.db.get_latest_provider_checks(),
                            "today_usage": ctx.db.get_today_usage(),
                        }
                    )
                    return

                if path == "/api/v1/runs":
                    mode = str(body.get("mode", "demo" if ctx.demo_mode else "live")).strip().lower()
                    notify = bool(body.get("notify", mode == "live"))
                    run_async = bool(body.get("async", False))
                    settings = ctx.db.get_settings()
                    fallback_origin = ""
                    if not str(settings.get("external_base_url", "")).strip() and not EXTERNAL_BASE_URL:
                        fallback_origin = self._detect_request_base_url()
                    if run_async:
                        job = ctx.start_async_run(
                            mode=mode,
                            trigger_source="manual",
                            notify=notify,
                            base_url_override=fallback_origin,
                        )
                        self._send_json({"accepted": True, "status": job}, HTTPStatus.ACCEPTED)
                        return
                    run = ctx.execute_analysis_run(
                        mode=mode,
                        trigger_source="manual",
                        notify=notify,
                        base_url_override=fallback_origin,
                    )
                    notifs = run.pop("_notifications", [])
                    self._send_json(
                        {"run": run, "notifications": notifs, "today_usage": ctx.db.get_today_usage()},
                        HTTPStatus.CREATED,
                    )
                    return

                m_fb = re.fullmatch(r"/api/v1/runs/(\d+)/feedback", path)
                if m_fb:
                    fb = ctx.db.save_feedback(int(m_fb.group(1)), body)
                    self._send_json({"feedback": fb})
                    return

                if path == "/api/v1/forecasts/evaluate":
                    if ctx.demo_mode:
                        self._send_json({"evaluated_count": 0, "note": "Im Demo-Modus deaktiviert."})
                        return
                    if not ctx.run_lock.acquire(blocking=False):
                        raise RuntimeError("Analysis or evaluation already running.")
                    try:
                        cnt = evaluate_due_forecasts(ctx.db, ctx.secrets)
                    finally:
                        ctx.run_lock.release()
                    self._send_json({"evaluated_count": cnt, "forecast_stats": ctx.db.get_forecast_stats()})
                    return

                if path == "/api/v1/notifications/test":
                    if ctx.demo_mode:
                        raise ValueError("Im Demo-Modus werden keine echten Pushover-Nachrichten gesendet.")
                    if not ctx.secrets.get("pushover_api_token") or not ctx.secrets.get("pushover_user_key"):
                        raise ValueError("Bitte zuerst Pushover API-Token und User-Key links speichern.")
                    latest = ctx.db.get_latest_ok_run()
                    if not latest:
                        latest = {
                            "id": None,
                            "run_date_local": "TEST",
                            "mode": "live",
                            "report": {
                                "risk_warnings": [],
                                "daily_opportunity_priority": None,
                                "stocks": [],
                                "new_ideas": [],
                            },
                        }
                    settings = ctx.db.get_settings()
                    fallback_origin = ""
                    if not str(settings.get("external_base_url", "")).strip() and not EXTERNAL_BASE_URL:
                        fallback_origin = self._detect_request_base_url()
                    sent = dispatch_report_notifications(
                        ctx.db,
                        ctx.secrets,
                        latest,
                        force_test=True,
                        base_url_override=fallback_origin,
                    )
                    self._send_json({"results": sent})
                    return

                if path == "/api/v1/backups":
                    info = ctx.db.create_backup(tag="manual")
                    self._send_json({"backup": info, "backups": ctx.db.list_backups()}, HTTPStatus.CREATED)
                    return

                if path == "/api/v1/import/scan":
                    with ctx.import_lock:
                        results = scan_import_directory(
                            ctx.db,
                            ctx.secrets,
                            ctx.import_dir,
                            allow_network=not ctx.demo_mode,
                            min_file_age_seconds=0.0,
                        )
                    self._send_json(
                        {
                            "processed_files": len(results),
                            "results": results,
                            "import_history": ctx.db.list_import_history(limit=15),
                        }
                    )
                    return

                if path == "/api/v1/import/csv":
                    csv_text = str(body.get("csv_text", ""))
                    fname = str(body.get("filename", "Upload.csv")).strip()[:80] or "Upload.csv"
                    if not csv_text.strip():
                        raise ValueError("Keine CSV-Daten uebermittelt.")
                    with ctx.import_lock:
                        res = apply_tr_import(
                            ctx.db,
                            ctx.secrets,
                            csv_text,
                            source_label=f"Web-Upload ({fname})",
                            allow_network=not ctx.demo_mode,
                        )
                    if not res.get("ok"):
                        raise ValueError(str(res.get("error", "CSV-Import fehlgeschlagen.")))
                    self._send_json(
                        {
                            **res,
                            "import_history": ctx.db.list_import_history(limit=15),
                        },
                        HTTPStatus.CREATED,
                    )
                    return

                self._send_json({"error": "Route nicht gefunden"}, HTTPStatus.NOT_FOUND)
            except RateLimitError as exc:
                self._send_json(
                    {"error": str(exc)},
                    HTTPStatus.TOO_MANY_REQUESTS,
                    extra_headers={"Retry-After": str(exc.retry_after)},
                )
            except (ValueError, UnsafeUrlError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except RuntimeError as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.CONFLICT)
            except Exception as exc:
                self._internal_error(exc)

        def do_PUT(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if not self._check_auth(write=True):
                return
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"error": f"Ungueltiges JSON: {exc}"}, HTTPStatus.BAD_REQUEST)
                return

            try:
                m_stock = re.fullmatch(r"/api/v1/stocks/(\d+)", path)
                if m_stock:
                    ir_url = str(body.get("ir_feed_url", "")).strip()
                    if ir_url:
                        validate_public_url(ir_url)
                    settings = ctx.db.get_settings()
                    force_resolve = bool(body.pop("auto_resolve", False))
                    enriched = resolve_stock_metadata(
                        body,
                        secrets=ctx.secrets,
                        allow_network=not ctx.demo_mode,
                        force_refresh=force_resolve,
                        user_agent=str(settings.get("sec_user_agent") or ""),
                    )
                    enriched.pop("_resolution_source", None)
                    saved = ctx.db.update_stock(int(m_stock.group(1)), enriched)
                    self._send_json({"stock": saved})
                    return

                self._send_json({"error": "Route nicht gefunden"}, HTTPStatus.NOT_FOUND)
            except RateLimitError as exc:
                self._send_json(
                    {"error": str(exc)},
                    HTTPStatus.TOO_MANY_REQUESTS,
                    extra_headers={"Retry-After": str(exc.retry_after)},
                )
            except (ValueError, UnsafeUrlError) as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            except Exception as exc:
                self._internal_error(exc)

        def do_DELETE(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if not self._check_auth(write=True):
                return

            m_stock = re.fullmatch(r"/api/v1/stocks/(\d+)", path)
            if m_stock:
                self._send_json({"ok": ctx.db.delete_stock(int(m_stock.group(1)))})
                return

            m_src = re.fullmatch(r"/api/v1/sources/(\d+)", path)
            if m_src:
                self._send_json({"ok": ctx.db.delete_source(int(m_src.group(1)))})
                return

            self._send_json({"error": "Route nicht gefunden"}, HTTPStatus.NOT_FOUND)

    return AppRequestHandler


# Accept loopback, private LANs and common VPN address ranges (including Tailscale).
# Use an explicit list. ipaddress.is_private also includes special-purpose ranges.
_WEB_CLIENT_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7",
))


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def verify_request(self, request, client_address: tuple) -> bool:
        """Check the socket peer before starting any HTTP handler, including login and health."""
        try:
            peer = ipaddress.ip_address(client_address[0])
        except ValueError:
            return False
        if isinstance(peer, ipaddress.IPv6Address) and peer.ipv4_mapped is not None:
            peer = peer.ipv4_mapped
        return peer.is_loopback or any(peer in network for network in _WEB_CLIENT_NETWORKS)


def create_server(host: str = "127.0.0.1", port: int = 8080, ctx: Optional[AppContext] = None) -> Tuple[ThreadingHTTPServer, AppContext]:
    app_ctx = ctx or AppContext()
    server = _ReusableThreadingHTTPServer((host, port), make_handler(app_ctx))
    server.daemon_threads = True
    return server, app_ctx


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=f"{APP_NAME} v{__version__}")
    parser.add_argument("--host", default="0.0.0.0" if APP_ENV == "production" else "127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    server, app_ctx = create_server(host=args.host, port=args.port)

    def _graceful_stop(signum: int, _frame: Any) -> None:
        print(f"[app] Signal {signum} empfangen – fahre Scheduler und Webserver sauber herunter…", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _graceful_stop)
    signal.signal(signal.SIGINT, _graceful_stop)

    print(
        f"[app] {APP_NAME} v{__version__} ({BUILD_SHA}) gestartet auf http://{args.host}:{args.port} "
        f"(env={APP_ENV}, demo={app_ctx.demo_mode}, auth={app_ctx.auth.require_auth})",
        flush=True,
    )
    if app_ctx.auth.require_auth and not app_ctx.auth.is_initialized():
        if app_ctx.auth.setup_secret:
            if app_ctx.auth.setup_secret_error:
                print(f"[app] WARNUNG: {app_ctx.auth.setup_secret_error}", flush=True)
            else:
                print(
                    "[app] Ersteinrichtung: SETUP_SECRET aus Umgebungsvariable aktiv (keine setup_key.txt noetig).",
                    flush=True,
                )
        else:
            print(
                f"[app] Ersteinrichtung: Einmal-Setup-Schluessel liegt in {app_ctx.auth.setup_key_path}",
                flush=True,
            )

    try:
        server.serve_forever()
    finally:
        app_ctx.shutdown()
        server.server_close()
        print("[app] Sauber beendet.", flush=True)
        sys.exit(0)


if __name__ == "__main__":
    main()
