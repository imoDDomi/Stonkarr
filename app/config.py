"""Zentrale Konfiguration aus Umgebungsvariablen (Container /data & /secrets, lokal .local)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List

from . import __version__

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"

# Im Docker-Container standardmaessig /data, /secrets und /import; lokal .local/
_default_local = PROJECT_ROOT / ".local"
DATA_DIR = Path(os.environ.get("DATA_DIR", str(_default_local))).resolve()
SECRETS_DIR = Path(os.environ.get("SECRETS_DIR", str(_default_local))).resolve()
APP_ENV = os.environ.get("APP_ENV", "development").strip().lower()
IMPORT_DIR = Path(
    os.environ.get("IMPORT_DIR", "/import" if APP_ENV == "production" else str(_default_local / "import"))
).resolve()
DEMO_MODE = os.environ.get("DEMO_MODE", "0").strip().lower() in ("1", "true", "yes")
if DEMO_MODE:
    # Even when launched with production volume mounts, the unauthenticated
    # demo must never read the live database, import folder or credentials.
    DATA_DIR = DATA_DIR / "demo"
    SECRETS_DIR = SECRETS_DIR / "demo"
    IMPORT_DIR = IMPORT_DIR / "demo"
BACKUPS_DIR = DATA_DIR / "backups"
DB_PATH = DATA_DIR / "app.sqlite"
LEGACY_SPIKE_DB_PATH = DATA_DIR / "spike.sqlite"
SECRETS_PATH = SECRETS_DIR / "secrets.json"
AUTH_PATH = SECRETS_DIR / "auth.json"
SESSIONS_PATH = SECRETS_DIR / "sessions.json"
SETUP_KEY_PATH = SECRETS_DIR / "setup_key.txt"

SETUP_SECRET = os.environ.get("SETUP_SECRET", "").strip()
EXTERNAL_BASE_URL = os.environ.get("EXTERNAL_BASE_URL", "").strip().rstrip("/")
BUILD_SHA = os.environ.get("BUILD_SHA", "dev").strip()

USER_AGENT = f"Stonkarr/{__version__} (self-hosted-research; contact=local-user@example.invalid)"
GEMINI_MODEL = "gemini-helium"
GEMINI_FALLBACK = "gemini-4-hydrogen"

# Bekannte Paywall-/Bot-Blocker-Domains (fuer transparente Kennzeichnung)
PAYWALL_DOMAINS = {
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "handelsblatt.com",
    "boersen-zeitung.de",
    "faz.net",
    "welt.de",
    "spiegel.de",
    "barrons.com",
    "seekingalpha.com",
    "economist.com",
    "reuters.com",
    "theinformation.com",
    "manager-magazin.de",
    "wiwo.de",
}

# SEO-/Clickbait-Muster fuer Google News RSS (werden herausgefiltert oder herunterpriorisiert)
CLICKBAIT_TITLE_PATTERNS = (
    "stock price, news, quote and history",
    "lohnt sich der einstieg jetzt",
    "ist jetzt der richtige zeitpunkt",
    "worauf wartet der markt",
    "sollte man jetzt kaufen",
    "jetzt kaufen oder verkaufen",
    "das muessen anleger jetzt wissen",
    "das müssen anleger jetzt wissen",
    "kursziel, prognose, dividende",
)

LOW_QUALITY_SEO_DOMAINS = {
    "boerse.de",
    "finanztrends.de",
    "boerse-global.de",
    "sharedeals.de",
    "wallstreet-online.de",
    "fool.com",
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "language": "de",
    "app_mode": "observation",  # Beobachtungsbetrieb (vorlaeufige Signale)
    "llm_primary_provider": "gemini",  # gemini | nvidia
    "llm_primary_model": "",  # leer -> nutzt gemini_model oder nvidia_model je nach Provider
    "llm_fallback_provider": "gemini",  # none | gemini | nvidia
    "llm_fallback_model": "",  # leer -> nutzt gemini_fallback_model oder nvidia_model
    "gemini_model": GEMINI_MODEL,
    "gemini_fallback_model": GEMINI_FALLBACK,
    "nvidia_model": "nvidia/nemotron-3-ultra-550b-a55b",
    "nvidia_base_url": "https://integrate.api.nvidia.com/v1",
    "gemini_thinking_level": "HIGH",
    "llm_timeout_minutes": 20,
    "gemini_daily_request_cap": 0,  # 0 = kein kuenstliches Tageslimit (interner Schutz: max. 50 Live-Laeufe/Tag)
    "eodhd_daily_units_cap": 20,
    "max_evidence_per_stock": 8,
    "sec_user_agent": USER_AGENT,
    # Zeitplan (automatischer Boersentags-Lauf)
    "scheduler_enabled": True,
    "schedule_preset": "europe_close",  # europe_close (17:15 Berlin) | us_close (15:45 NY) | custom
    "schedule_timezone": "Europe/Berlin",
    "schedule_time_hhmm": "17:15",
    "publish_missed_after_minutes": 45,
    # Pushover-Benachrichtigungen (datensparsam: keine Depotbetraege oder Stueckzahlen!)
    "notifications_enabled": False,
    "notify_mode": "daily_digest",  # daily_digest | actionable_only
    "pushover_device": "",
    "pushover_priority": 0,  # -1 (leise) | 0 (normal) | 1 (hoch)
    "pushover_high_priority_on_action": True,
    "external_base_url": "",
    # Sprache (Standard: Englisch, umschaltbar auf Deutsch in der Web-UI)
    "ui_language": "en",
    # Automatischer Trade-Republic-CSV-Import (/import)
    "tr_import_enabled": True,
    "tr_import_include_funds": False,
    "tr_import_disable_sold": True,
    # Backups
    "backup_retention_count": 14,
}

DEFAULT_STOCKS: List[Dict[str, Any]] = [
    {
        "symbol": "RHM",
        "name": "Rheinmetall AG",
        "isin": "DE0007030009",
        "market": "DE",
        "currency": "EUR",
        "sector": "Ruestung",
        "eodhd_symbol": "RHM.XETRA",
        "alpaca_symbol": "",
        "sec_cik": "",
        "gdelt_query": "Rheinmetall",
        "ir_feed_url": "",
        "market_cap_note": "ca. 60-80 Mrd. EUR",
        "revenue_note": "ca. 10-13 Mrd. EUR Jahresumsatz",
        "business_summary": "Deutscher Ruestungskonzern (Landfahrzeuge, Munition, Luftverteidigung, Elektronik).",
        "next_earnings_date": "",
        "is_portfolio_holding": 1,
        "enabled": 1,
    },
    {
        "symbol": "NVDA",
        "name": "NVIDIA Corp.",
        "isin": "US67066G1040",
        "market": "US",
        "currency": "USD",
        "sector": "Technologie",
        "eodhd_symbol": "NVDA.US",
        "alpaca_symbol": "NVDA",
        "sec_cik": "0001045810",
        "gdelt_query": "NVIDIA",
        "ir_feed_url": "https://nvidianews.nvidia.com/releases.xml",
        "market_cap_note": "ca. 3+ Bio. USD",
        "revenue_note": "ca. 130+ Mrd. USD Jahresumsatz",
        "business_summary": "KI-Rechenzentrums-GPUs, Netzwerktechnik und CUDA-Oekosystem.",
        "next_earnings_date": "",
        "is_portfolio_holding": 1,
        "enabled": 1,
    },
    {
        "symbol": "SONY",
        "name": "Sony Group Corp.",
        "isin": "JP3435000009",
        "market": "US",
        "currency": "USD",
        "sector": "Technologie / Gaming",
        "eodhd_symbol": "SONY.US",
        "alpaca_symbol": "SONY",
        "sec_cik": "0000313838",
        "gdelt_query": "Sony",
        "ir_feed_url": "",
        "market_cap_note": "ca. 100-130 Mrd. USD",
        "revenue_note": "ca. 80-90 Mrd. USD Jahresumsatz",
        "business_summary": "PlayStation/Gaming, Musik, Film/Entertainment und Bildsensoren.",
        "next_earnings_date": "",
        "is_portfolio_holding": 1,
        "enabled": 1,
    },
    {
        "symbol": "TUI1",
        "name": "TUI AG",
        "isin": "DE000TUAG505",
        "market": "DE",
        "currency": "EUR",
        "sector": "Reisen / Touristik",
        "eodhd_symbol": "TUI1.XETRA",
        "alpaca_symbol": "",
        "sec_cik": "",
        "gdelt_query": "TUI",
        "ir_feed_url": "",
        "market_cap_note": "ca. 3,5-5 Mrd. EUR",
        "revenue_note": "ca. 22-24 Mrd. EUR Jahresumsatz",
        "business_summary": "Europaeischer Touristikkonzern (Veranstalter, Hotels, Kreuzfahrten, Fluggesellschaften).",
        "next_earnings_date": "",
        "is_portfolio_holding": 1,
        "enabled": 1,
    },
]

# Seed once when upgrading existing installations. Never re-enable a disabled feed.
ADDITIONAL_SOURCES = [
    {"name": name, "adapter_type": "rss", "url": url, "language": "en", "category": category, "enabled": 1}
    for name, url, category in (
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml", "business"),
        ("CNBC Business", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147", "business"),
        ("SEC Press Releases", "https://www.sec.gov/news/pressreleases.rss", "regulation"),
        ("PR Newswire", "https://www.prnewswire.com/rss/news-releases-list.rss", "company_ir"),
    )
]

DEFAULT_SOURCES: List[Dict[str, Any]] = [
    {
        "name": "tagesschau Wirtschaft",
        "adapter_type": "rss",
        "url": "https://www.tagesschau.de/wirtschaft/index~rss2.xml",
        "language": "de",
        "category": "macro_de",
        "enabled": 1,
    },
    {
        "name": "tagesschau Ausland",
        "adapter_type": "rss",
        "url": "https://www.tagesschau.de/ausland/index~rss2.xml",
        "language": "de",
        "category": "geopolitics_de",
        "enabled": 1,
    },
    {
        "name": "Federal Reserve Press Releases",
        "adapter_type": "rss",
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "language": "en",
        "category": "central_bank",
        "enabled": 1,
    },
    {
        "name": "Defense News",
        "adapter_type": "rss",
        "url": "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml",
        "language": "en",
        "category": "defense",
        "enabled": 1,
    },
    {
        "name": "Hartpunkt (DE Ruestung)",
        "adapter_type": "rss",
        "url": "https://www.hartpunkt.de/feed/",
        "language": "de",
        "category": "defense",
        "enabled": 1,
    },
    *ADDITIONAL_SOURCES,
]
