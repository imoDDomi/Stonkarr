"""Datensparsame Pushover-Benachrichtigungen mit direktem Link zum Lauf und klarem Handlungsfokus."""

from __future__ import annotations

import datetime as dt
import urllib.parse
from typing import Any, Dict, List, Optional, Set
from zoneinfo import ZoneInfo

from .config import EXTERNAL_BASE_URL
from .http_utils import fetch_url
from .secrets_store import SecretsStore
from .storage import AppDatabase

PUSHOVER_API_URL = "https://api.pushover.net/1/messages.json"


def format_date_dmy(date_str: str) -> str:
    """Formatiert YYYY-MM-DD in gut lesbares DD-MM-YYYY."""
    s = (date_str or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return f"{s[8:10]}-{s[5:7]}-{s[0:4]}"
    return s


def format_datetime_24h(iso_str: str, tz_name: str = "Europe/Berlin") -> str:
    """Formatiert ISO-Zeitstempel in 24h-Format HH:MM DD-MM-YYYY."""
    raw = (iso_str or "").strip()
    if not raw:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        try:
            tz = ZoneInfo(tz_name or "Europe/Berlin")
        except Exception:
            tz = dt.timezone.utc
        local_dt = parsed.astimezone(tz)
        return local_dt.strftime("%H:%M %d-%m-%Y")
    except Exception:
        return format_date_dmy(raw)


def _resolve_base_url(settings: Optional[Dict[str, Any]] = None, explicit_url: str = "") -> str:
    candidates = [
        explicit_url,
        str((settings or {}).get("external_base_url", "")),
        EXTERNAL_BASE_URL,
        str((settings or {}).get("detected_base_url", "")),
    ]
    for cand in candidates:
        cleaned = (cand or "").strip().rstrip("/")
        if cleaned.startswith(("http://", "https://")):
            return cleaned
    return ""


def _build_run_url(base_url: str, run_id: Optional[int]) -> str:
    clean = (base_url or "").strip().rstrip("/")
    if not clean:
        return ""
    if run_id is not None:
        return f"{clean}/?run={run_id}"
    return f"{clean}/"


def _short_reason(stock: Dict[str, Any]) -> str:
    h5 = stock.get("horizon_5d") or {}
    raw = str(h5.get("catalyst_summary") or h5.get("thesis") or stock.get("strongest_counterargument") or "").strip()
    raw = " ".join(raw.split())
    return raw[:110] if raw else "Details im Bericht"


def format_daily_digest(
    run: Dict[str, Any],
    *,
    external_url: str = EXTERNAL_BASE_URL,
    tz_name: str = "Europe/Berlin",
    language: str = "en",
) -> Dict[str, Any]:
    """
    Erzeugt eine kompakte, handlungsorientierte Pushover-Nachricht (DailyReportV1).
    - Unterstuetzt Englisch ('en', Standard) und Deutsch ('de').
    - Sofort sichtbar im Titel & oben im Text, wenn bei Positionen KAUF oder VERKAUF ansteht.
    - 'Halten'/'Hold' bekommt KEINE eigene Headline.
    - Klickbarer Deep-Link direkt auf den konkreten Analyselauf (/?run=<id>).
    - Zeitangaben im 24h-Format HH:MM DD-MM-YYYY bzw. DD-MM-YYYY.
    - Enthaelt NIEMALS persoenliche Depotbetraege, Stueckzahlen, Gewichte oder Buy-ins!
    """
    is_de = (language or "en").strip().lower() == "de"
    rep = run.get("report") or {}
    run_id: Optional[int] = run.get("id")
    run_date_raw = run.get("run_date_local") or str(run.get("created_at", ""))[:10]
    run_date_dmy = format_date_dmy(run_date_raw)
    run_ts_24h = format_datetime_24h(str(run.get("created_at", "")), tz_name=tz_name) or run_date_dmy
    dir_map = (
        {"positiv": "positiv", "negativ": "negativ", "neutral": "neutral", "unklar": "unklar"}
        if is_de
        else {"positiv": "positive", "negativ": "negative", "neutral": "neutral", "unklar": "unclear"}
    )
    risks = rep.get("risk_warnings") or []
    opp = rep.get("daily_opportunity_priority")
    ideas = rep.get("new_ideas") or []
    stocks = rep.get("stocks") or []

    sell_items: List[Dict[str, Any]] = []
    buy_items: List[Dict[str, Any]] = []
    passive_items: List[Dict[str, Any]] = []
    seen_sell: Set[str] = set()
    seen_buy: Set[str] = set()

    for s in stocks:
        sym = str(s.get("symbol", "")).upper().strip()
        if not sym:
            continue
        status = str(s.get("status", "")).strip()
        score = s.get("evidence_score", "?")
        is_holding = bool(s.get("is_portfolio_holding", True))
        thesis_broken = bool(s.get("thesis_broken_risk", False))
        h5_dir = str((s.get("horizon_5d") or {}).get("direction", "?"))

        if status == "Verkauf pruefen" or (is_holding and thesis_broken):
            seen_sell.add(sym)
            sell_items.append(
                {
                    "symbol": sym,
                    "score": score,
                    "action": status or "Verkauf pruefen",
                    "reason": _short_reason(s),
                    "h5": h5_dir,
                }
            )
        elif status in ("Aufstockung pruefen", "Kauf pruefen"):
            seen_buy.add(sym)
            buy_items.append(
                {
                    "symbol": sym,
                    "score": score,
                    "action": status,
                    "reason": _short_reason(s),
                    "h5": h5_dir,
                }
            )
        else:
            passive_items.append(s)

    # Zusaetzliche Risikowarnungen beruecksichtigen, falls nicht schon ueber stocks erfasst
    for w in risks:
        sym = str(w.get("symbol", "")).upper().strip()
        if sym and sym not in seen_sell:
            seen_sell.add(sym)
            sell_items.append(
                {
                    "symbol": sym,
                    "score": w.get("evidence_score", "?"),
                    "action": str(w.get("status") or "Verkauf pruefen"),
                    "reason": " ".join(str(w.get("reason", "")).split())[:110] or "Risikowarnung",
                    "h5": "negativ",
                }
            )

    # Tagesprioritaet beruecksichtigen, falls nicht schon in buy_items
    if opp and isinstance(opp, dict):
        sym = str(opp.get("symbol", "")).upper().strip()
        if sym and sym not in seen_buy and sym not in seen_sell:
            seen_buy.add(sym)
            buy_items.append(
                {
                    "symbol": sym,
                    "score": opp.get("evidence_score", "?"),
                    "action": str(opp.get("action") or "Kauf pruefen"),
                    "reason": " ".join(str(opp.get("horizon_5d_summary", "")).split())[:110] or "Tagesprioritaet",
                    "h5": "positiv",
                }
            )

    actionable = bool(sell_items or buy_items)

    # Sperrbildschirm-Titel: Sofort erkennbar bei KAUF/VERKAUF – KEINE Headline fuer 'Halten'/'Hold'!
    title_parts: List[str] = []
    if sell_items:
        syms = ", ".join(x["symbol"] for x in sell_items[:3])
        title_parts.append(f"{'VERKAUF' if is_de else 'SELL'} {syms}")
    if buy_items:
        syms = ", ".join(x["symbol"] for x in buy_items[:3])
        title_parts.append(f"{'KAUF' if is_de else 'BUY'} {syms}")

    if title_parts:
        prefix = "HANDELN: " if is_de else "ACT NOW: "
        title = prefix + " | ".join(title_parts)
    else:
        title = (
            f"Stonkarr {run_date_dmy}: Kein Handlungsbedarf"
            if is_de
            else f"Stonkarr {run_date_dmy}: No action needed"
        )

    if run.get("mode") == "demo":
        title = f"[DEMO] {title}"

    # Nachrichtentext (Pushover-Limit: 1024 Zeichen)
    lines: List[str] = []

    if sell_items:
        lines.append("VERKAUF PRUEFEN:" if is_de else "CHECK SELL:")
        for item in sell_items:
            h5_lbl = dir_map.get(item["h5"], item["h5"])
            lines.append(f"• {item['symbol']} ({item['score']}/10, {'5T' if is_de else '5D'} {h5_lbl}): {item['reason']}")

    if buy_items:
        if lines:
            lines.append("")
        lines.append("KAUF / AUFSTOCKUNG PRUEFEN:" if is_de else "CHECK BUY / ADD:")
        for item in buy_items:
            h5_lbl = dir_map.get(item["h5"], item["h5"])
            lines.append(f"• {item['symbol']} ({item['score']}/10, {'5T' if is_de else '5D'} {h5_lbl}): {item['reason']}")

    if not actionable:
        if is_de:
            run_label = f"Lauf #{run_id} ({run_ts_24h})" if run_id is not None else f"Test ({run_date_dmy})"
            lines.append(f"{run_label}: Kein sofortiger Handlungsbedarf bei deinen Positionen.")
        else:
            run_label = f"Run #{run_id} ({run_ts_24h})" if run_id is not None else f"Test ({run_date_dmy})"
            lines.append(f"{run_label}: No immediate action needed on your positions.")

    # Passive Positionen (Halten/Beobachten/Abwarten) kompakt ohne eigene 'Halten'/'Hold'-Headline
    if passive_items:
        compact = []
        for s in passive_items[:12]:
            h5_raw = str((s.get("horizon_5d") or {}).get("direction", "?"))
            h20_raw = str((s.get("horizon_20d") or {}).get("direction", "?"))
            h5 = dir_map.get(h5_raw, h5_raw)
            h20 = dir_map.get(h20_raw, h20_raw)
            if is_de:
                compact.append(f"{s['symbol']} (5T {h5}/20T {h20})")
            else:
                compact.append(f"{s['symbol']} (5D {h5}/20D {h20})")
        if lines:
            lines.append("")
        lines.append(("Ohne Aktion: " if is_de else "No action: ") + ", ".join(compact))

    if ideas:
        idea_labels = []
        for idea in ideas[:2]:
            hint = f" ({idea['ticker_hint']})" if idea.get("ticker_hint") else ""
            idea_labels.append(f"{idea['company_name']}{hint}")
        lines.append(("Neue Ideen: " if is_de else "New ideas: ") + ", ".join(idea_labels))

    text = "\n".join(lines).strip()
    if len(text) > 1020:
        text = text[:1017].rstrip() + "…"

    run_url = _build_run_url(external_url, run_id)
    if is_de:
        url_title = f"Bericht #{run_id} in Stonkarr oeffnen" if run_id is not None else "Stonkarr oeffnen"
    else:
        url_title = f"Open report #{run_id} in Stonkarr" if run_id is not None else "Open Stonkarr"

    return {
        "schema": "DailyReportV1",
        "run_id": run_id,
        "date": run_date_dmy,
        "title": title[:250],
        "text": text,
        "url": run_url[:512],
        "url_title": url_title[:100],
        "actionable": actionable,
        "sell_count": len(sell_items),
        "buy_count": len(buy_items),
        "risk_count": len(sell_items),
        "has_priority": bool(buy_items),
    }


def send_pushover(
    api_token: str,
    user_key: str,
    title: str,
    message: str,
    *,
    url: str = "",
    url_title: str = "",
    device: str = "",
    priority: int = 0,
) -> Dict[str, Any]:
    """Sendet eine Pushover-Nachricht ueber die offizielle Messages API v1."""
    token = (api_token or "").strip()
    user = (user_key or "").strip()
    if not token or not user:
        return {"ok": False, "error": "Pushover API-Token oder User-Key fehlt."}

    prio = max(-2, min(1, int(priority)))
    form_data: Dict[str, str] = {
        "token": token,
        "user": user,
        "title": (title or "Stonkarr")[:250],
        "message": (message or "Stonkarr Benachrichtigung")[:1024],
        "priority": str(prio),
    }
    if url:
        form_data["url"] = url[:512]
        if url_title:
            form_data["url_title"] = url_title[:100]
    if (device or "").strip():
        form_data["device"] = device.strip()

    encoded = urllib.parse.urlencode(form_data).encode("utf-8")
    resp = fetch_url(
        PUSHOVER_API_URL,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        raw_body=encoded,
        timeout=12.0,
    )
    if resp.status == 200:
        ext_id = ""
        try:
            data = resp.json()
            ext_id = str(data.get("request", ""))
            if int(data.get("status", 0)) != 1:
                errs = ", ".join(str(e) for e in (data.get("errors") or []))
                return {"ok": False, "error": f"Pushover lehnte Anfrage ab: {errs or resp.text()[:180]}"}
        except Exception:
            pass
        return {"ok": True, "external_id": ext_id}

    err_detail = resp.text()[:180]
    try:
        data = resp.json()
        if data.get("errors"):
            err_detail = ", ".join(str(e) for e in data["errors"])
    except Exception:
        pass
    return {"ok": False, "error": f"HTTP {resp.status}: {err_detail}"}


def dispatch_report_notifications(
    db: AppDatabase,
    secrets: SecretsStore,
    run: Dict[str, Any],
    *,
    force_test: bool = False,
    base_url_override: str = "",
) -> List[Dict[str, Any]]:
    """Versendet die Pushover-Kurzfassung (idempotent per run_id)."""
    settings = db.get_settings()
    run_id: Optional[int] = run.get("id")
    if not force_test and not settings.get("notifications_enabled"):
        print(f"[notify] Skipped Pushover (run=#{run_id}): notifications_enabled is off in Settings.", flush=True)
        return []

    base_url = _resolve_base_url(settings, explicit_url=base_url_override)
    tz_name = str(settings.get("schedule_timezone", "Europe/Berlin"))
    language = str(settings.get("ui_language", "en"))
    digest = format_daily_digest(run, external_url=base_url, tz_name=tz_name, language=language)

    if not force_test and settings.get("notify_mode") == "actionable_only" and not digest["actionable"]:
        print(
            f"[notify] Skipped Pushover (run=#{run_id}): notify_mode=actionable_only and no Buy/Sell action needed.",
            flush=True,
        )
        return []

    if not force_test and run_id is not None and db.has_sent_notification(run_id, "pushover"):
        print(f"[notify] Skipped Pushover (run=#{run_id}): already sent.", flush=True)
        return []

    base_prio = int(settings.get("pushover_priority", 0))
    if digest["actionable"] and bool(settings.get("pushover_high_priority_on_action", True)):
        prio = max(base_prio, 1)
    else:
        prio = base_prio

    try:
        res = send_pushover(
            secrets.get("pushover_api_token"),
            secrets.get("pushover_user_key"),
            digest["title"],
            digest["text"],
            url=digest["url"],
            url_title=digest["url_title"],
            device=str(settings.get("pushover_device", "")),
            priority=prio,
        )
    except Exception as exc:
        res = {"ok": False, "error": str(exc)}

    status = "sent" if res.get("ok") else "error"
    err = "" if res.get("ok") else secrets.redact_text(str(res.get("error", "Unbekannter Fehler")))
    preview = f"{digest['title']} | {digest['text'][:160]}"
    if digest["url"]:
        preview += f" -> {digest['url']}"

    db.record_notification(
        run_id=run_id,
        channel="pushover",
        status=status,
        message_preview=preview[:300],
        external_id=str(res.get("external_id", "")),
        error_message=err,
    )
    if status == "sent":
        print(f"[notify] Pushover sent (run=#{run_id}, prio={prio}): {digest['title']}", flush=True)
    else:
        print(f"[notify] Pushover error (run=#{run_id}): {err}", flush=True)
    return [
        {
            "channel": "pushover",
            "status": status,
            "error": err,
            "url": digest["url"],
            "title": digest["title"],
        }
    ]
