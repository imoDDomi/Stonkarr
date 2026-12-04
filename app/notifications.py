"""Datensparsame Zustelladapter (Telegram, ntfy, Discord, Webhook) ueber gemeinsames DailyReportV1."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import EXTERNAL_BASE_URL
from .http_utils import fetch_url
from .secrets_store import SecretsStore
from .storage import AppDatabase


def format_daily_digest(run: Dict[str, Any], *, external_url: str = EXTERNAL_BASE_URL) -> Dict[str, Any]:
    """
    Erzeugt eine datensparsame Kurzfassung (DailyReportV1).
    Enthaelt NIEMALS persoenliche Depotbetraege, Stueckzahlen, Gewichte oder Buy-ins!
    """
    rep = run.get("report") or {}
    run_id = run.get("id", "?")
    run_date = run.get("run_date_local") or str(run.get("created_at", ""))[:10]
    risks = rep.get("risk_warnings") or []
    opp = rep.get("daily_opportunity_priority")
    ideas = rep.get("new_ideas") or []
    stocks = rep.get("stocks") or []

    actionable = bool(risks or opp or any(s.get("status") in ("Verkauf pruefen", "Aufstockung pruefen", "Kauf pruefen") for s in stocks))

    lines: List[str] = [f"Stonkarr – Tagesbericht {run_date} (#{run_id})"]
    if run.get("mode") == "demo":
        lines[0] += " [DEMO]"

    if risks:
        lines.append("")
        lines.append(f"RISIKO-WARNUNGEN ({len(risks)}):")
        for w in risks:
            lines.append(f"- {w['symbol']} ({w['status']}, {w['evidence_score']}/10): {str(w.get('reason', ''))[:140]}")

    lines.append("")
    if opp:
        lines.append(f"TAGESPRIORITAET: {opp['symbol']} – {opp['action']} ({opp['evidence_score']}/10)")
        lines.append(f"  {str(opp.get('horizon_5d_summary', ''))[:160]}")
    else:
        lines.append("TAGESPRIORITAET: Heute keine ausreichend belegte Handlung (Enthaltung).")

    if stocks:
        lines.append("")
        lines.append("UEBERBLICK (5T / 20T):")
        for s in stocks[:15]:
            h5 = (s.get("horizon_5d") or {}).get("direction", "?")
            h20 = (s.get("horizon_20d") or {}).get("direction", "?")
            lines.append(f"- {s['symbol']}: {s.get('status')} ({s.get('evidence_score')}/10) | 5T: {h5}, 20T: {h20}")

    if ideas:
        lines.append("")
        lines.append("NEUE IDEEN:")
        for idea in ideas[:3]:
            hint = f" ({idea['ticker_hint']})" if idea.get("ticker_hint") else ""
            lines.append(f"- {idea['company_name']}{hint}: {str(idea.get('why_affected', ''))[:120]}")

    if external_url:
        lines.append("")
        lines.append(f"Details in Web-UI: {external_url}")

    text = "\n".join(lines)
    title = (
        f"Stonkarr {run_date}: {opp['symbol']} ({opp['action']})"
        if opp
        else (
            f"Stonkarr {run_date}: {len(risks)} Risikowarnung(en)"
            if risks
            else f"Stonkarr {run_date}: Keine Handlung"
        )
    )
    return {
        "schema": "DailyReportV1",
        "run_id": run.get("id"),
        "date": run_date,
        "title": title,
        "text": text,
        "actionable": actionable,
        "risk_count": len(risks),
        "has_priority": bool(opp),
    }


def send_telegram(bot_token: str, chat_id: str, text: str) -> Dict[str, Any]:
    if not bot_token or not chat_id:
        return {"ok": False, "error": "Telegram Bot-Token oder Chat-ID fehlt."}
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    resp = fetch_url(
        url,
        method="POST",
        json_body={"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True},
        timeout=12.0,
    )
    if resp.status == 200:
        data = resp.json()
        msg_id = str((data.get("result") or {}).get("message_id", ""))
        return {"ok": True, "external_id": msg_id}
    return {"ok": False, "error": f"HTTP {resp.status}: {resp.text()[:180]}"}


def send_ntfy(base_url: str, topic: str, title: str, text: str, *, token: str = "", allow_private: bool = False) -> Dict[str, Any]:
    clean_base = (base_url or "https://ntfy.sh").strip().rstrip("/")
    clean_topic = (topic or "").strip().lstrip("/")
    if not clean_topic:
        return {"ok": False, "error": "ntfy Topic fehlt."}
    url = f"{clean_base}/{clean_topic}"
    headers: Dict[str, str] = {
        "Title": title[:180],
        "Content-Type": "text/plain; charset=utf-8",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = fetch_url(
        url,
        method="POST",
        headers=headers,
        raw_body=text[:3800].encode("utf-8"),
        timeout=12.0,
        allow_private=allow_private,
    )
    if 200 <= resp.status < 300:
        ext_id = ""
        try:
            ext_id = str(resp.json().get("id", ""))
        except Exception:
            pass
        return {"ok": True, "external_id": ext_id}
    return {"ok": False, "error": f"HTTP {resp.status}: {resp.text()[:180]}"}


def send_discord(webhook_url: str, text: str) -> Dict[str, Any]:
    if not webhook_url:
        return {"ok": False, "error": "Discord Webhook-URL fehlt."}
    resp = fetch_url(webhook_url, method="POST", json_body={"content": text[:1950]}, timeout=12.0)
    if 200 <= resp.status < 300:
        return {"ok": True, "external_id": ""}
    return {"ok": False, "error": f"HTTP {resp.status}: {resp.text()[:180]}"}


def send_generic_webhook(url: str, payload: Dict[str, Any], *, bearer_token: str = "", allow_private: bool = False) -> Dict[str, Any]:
    if not url:
        return {"ok": False, "error": "Webhook-URL fehlt."}
    headers = {"Authorization": f"Bearer {bearer_token}"} if bearer_token else None
    resp = fetch_url(url, method="POST", headers=headers, json_body=payload, timeout=12.0, allow_private=allow_private)
    if 200 <= resp.status < 300:
        return {"ok": True, "external_id": ""}
    return {"ok": False, "error": f"HTTP {resp.status}: {resp.text()[:180]}"}


def dispatch_report_notifications(
    db: AppDatabase,
    secrets: SecretsStore,
    run: Dict[str, Any],
    *,
    force_test: bool = False,
) -> List[Dict[str, Any]]:
    """Versendet die Kurzfassung ueber alle aktivierten Kanaele (idempotent per run_id+channel)."""
    settings = db.get_settings()
    if not force_test and not settings.get("notifications_enabled"):
        return []

    digest = format_daily_digest(run)
    if not force_test and settings.get("notify_mode") == "actionable_only" and not digest["actionable"]:
        return []

    run_id: Optional[int] = run.get("id")
    allow_priv = bool(settings.get("allow_private_notify_hosts", False))
    results: List[Dict[str, Any]] = []

    channels_to_try = []
    if settings.get("notify_telegram_enabled"):
        channels_to_try.append("telegram")
    if settings.get("notify_ntfy_enabled"):
        channels_to_try.append("ntfy")
    if settings.get("notify_discord_enabled"):
        channels_to_try.append("discord")
    if settings.get("notify_webhook_enabled"):
        channels_to_try.append("webhook")

    for ch in channels_to_try:
        if not force_test and run_id is not None and db.has_sent_notification(run_id, ch):
            continue
        try:
            if ch == "telegram":
                res = send_telegram(secrets.get("telegram_bot_token"), str(settings.get("telegram_chat_id", "")), digest["text"])
            elif ch == "ntfy":
                res = send_ntfy(
                    str(settings.get("ntfy_url", "https://ntfy.sh")),
                    str(settings.get("ntfy_topic", "")),
                    digest["title"],
                    digest["text"],
                    token=secrets.get("ntfy_token"),
                    allow_private=allow_priv,
                )
            elif ch == "discord":
                res = send_discord(secrets.get("discord_webhook_url"), digest["text"])
            else:
                res = send_generic_webhook(
                    str(settings.get("webhook_url", "")),
                    digest,
                    bearer_token=secrets.get("webhook_bearer_token"),
                    allow_private=allow_priv,
                )
        except Exception as exc:
            res = {"ok": False, "error": str(exc)}

        entry = db.record_notification(
            run_id=run_id,
            channel=ch,
            status="sent" if res.get("ok") else "error",
            message_preview=digest["title"],
            error_message="" if res.get("ok") else str(res.get("error", "")),
            external_id=str(res.get("external_id", "")),
        )
        results.append(entry)

    return results
