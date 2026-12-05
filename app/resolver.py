"""Automatische Stammdaten-Ergaenzung fuer Aktien: Symbol + Name reichen fuer die Eingabe."""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import DATA_DIR, USER_AGENT
from .http_utils import fetch_url
from .secrets_store import SecretsStore

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_CACHE_PATH = DATA_DIR / "sec_tickers_cache.json"
SEC_CACHE_MAX_AGE_SECONDS = 7 * 24 * 3600

LEGAL_SUFFIX_RE = re.compile(
    r"\b(ag|se|corp\.?|corporation|inc\.?|incorporated|ltd\.?|limited|plc|n\.v\.|s\.a\.|gmbh|kgaa|vz\.?|st\.?|group|holdings?|co\.?|class\s+[a-z])\b",
    re.IGNORECASE,
)

KNOWN_STOCK_MAPPINGS: Dict[str, Dict[str, str]] = {
    "SON1": {"market": "US", "currency": "USD", "alpaca_symbol": "SONY", "eodhd_symbol": "SONY.US", "sec_cik": "0000313838", "sector": "Technologie / Gaming", "gdelt_query": "Sony"},
    "SONY": {"market": "US", "currency": "USD", "alpaca_symbol": "SONY", "eodhd_symbol": "SONY.US", "sec_cik": "0000313838", "sector": "Technologie / Gaming", "gdelt_query": "Sony"},
    "FIV": {"market": "US", "currency": "USD", "alpaca_symbol": "FISV", "eodhd_symbol": "FISV.US", "sec_cik": "0000798354", "sector": "FinTech / Zahlungsverkehr", "gdelt_query": "Fiserv"},
    "FI": {"market": "US", "currency": "USD", "alpaca_symbol": "FISV", "eodhd_symbol": "FISV.US", "sec_cik": "0000798354", "sector": "FinTech / Zahlungsverkehr", "gdelt_query": "Fiserv"},
    "FISV": {"market": "US", "currency": "USD", "alpaca_symbol": "FISV", "eodhd_symbol": "FISV.US", "sec_cik": "0000798354", "sector": "FinTech / Zahlungsverkehr", "gdelt_query": "Fiserv"},
    "MIGA": {"market": "US", "currency": "USD", "alpaca_symbol": "MSTR", "eodhd_symbol": "MSTR.US", "sec_cik": "0001050446", "sector": "Software / Bitcoin", "gdelt_query": "MicroStrategy"},
    "MSTR": {"market": "US", "currency": "USD", "alpaca_symbol": "MSTR", "eodhd_symbol": "MSTR.US", "sec_cik": "0001050446", "sector": "Software / Bitcoin", "gdelt_query": "MicroStrategy"},
    "NOV": {"market": "US", "currency": "USD", "alpaca_symbol": "NVO", "eodhd_symbol": "NVO.US", "sec_cik": "0000353278", "sector": "Pharma", "gdelt_query": '"Novo Nordisk"'},
    "NVO": {"market": "US", "currency": "USD", "alpaca_symbol": "NVO", "eodhd_symbol": "NVO.US", "sec_cik": "0000353278", "sector": "Pharma", "gdelt_query": '"Novo Nordisk"'},
    "NVD": {"market": "US", "currency": "USD", "alpaca_symbol": "NVDA", "eodhd_symbol": "NVDA.US", "sec_cik": "0001045810", "sector": "Technologie", "gdelt_query": "NVIDIA"},
    "NVDA": {"market": "US", "currency": "USD", "alpaca_symbol": "NVDA", "eodhd_symbol": "NVDA.US", "sec_cik": "0001045810", "sector": "Technologie", "gdelt_query": "NVIDIA"},
    "MSF": {"market": "US", "currency": "USD", "alpaca_symbol": "MSFT", "eodhd_symbol": "MSFT.US", "sec_cik": "0000789019", "sector": "Technologie", "gdelt_query": "Microsoft"},
    "MSFT": {"market": "US", "currency": "USD", "alpaca_symbol": "MSFT", "eodhd_symbol": "MSFT.US", "sec_cik": "0000789019", "sector": "Technologie", "gdelt_query": "Microsoft"},
    "APC": {"market": "US", "currency": "USD", "alpaca_symbol": "AAPL", "eodhd_symbol": "AAPL.US", "sec_cik": "0000320193", "sector": "Technologie", "gdelt_query": "Apple"},
    "AAPL": {"market": "US", "currency": "USD", "alpaca_symbol": "AAPL", "eodhd_symbol": "AAPL.US", "sec_cik": "0000320193", "sector": "Technologie", "gdelt_query": "Apple"},
    "AMZ": {"market": "US", "currency": "USD", "alpaca_symbol": "AMZN", "eodhd_symbol": "AMZN.US", "sec_cik": "0001018724", "sector": "Technologie", "gdelt_query": "Amazon"},
    "AMZN": {"market": "US", "currency": "USD", "alpaca_symbol": "AMZN", "eodhd_symbol": "AMZN.US", "sec_cik": "0001018724", "sector": "Technologie", "gdelt_query": "Amazon"},
    "ABEA": {"market": "US", "currency": "USD", "alpaca_symbol": "GOOGL", "eodhd_symbol": "GOOGL.US", "sec_cik": "0001652044", "sector": "Technologie", "gdelt_query": "Alphabet Google"},
    "ABEC": {"market": "US", "currency": "USD", "alpaca_symbol": "GOOG", "eodhd_symbol": "GOOG.US", "sec_cik": "0001652044", "sector": "Technologie", "gdelt_query": "Alphabet Google"},
    "TL0": {"market": "US", "currency": "USD", "alpaca_symbol": "TSLA", "eodhd_symbol": "TSLA.US", "sec_cik": "0001318605", "sector": "Auto / Tech", "gdelt_query": "Tesla"},
    "TSLA": {"market": "US", "currency": "USD", "alpaca_symbol": "TSLA", "eodhd_symbol": "TSLA.US", "sec_cik": "0001318605", "sector": "Auto / Tech", "gdelt_query": "Tesla"},
    "PLR": {"market": "US", "currency": "USD", "alpaca_symbol": "PLTR", "eodhd_symbol": "PLTR.US", "sec_cik": "0001321655", "sector": "Tech / Ruestung", "gdelt_query": "Palantir"},
    "PLTR": {"market": "US", "currency": "USD", "alpaca_symbol": "PLTR", "eodhd_symbol": "PLTR.US", "sec_cik": "0001321655", "sector": "Tech / Ruestung", "gdelt_query": "Palantir"},
    "LMT": {"market": "US", "currency": "USD", "alpaca_symbol": "LMT", "eodhd_symbol": "LMT.US", "sec_cik": "0000936468", "sector": "Ruestung", "gdelt_query": '"Lockheed Martin"'},
    "ASML": {"market": "US", "currency": "USD", "alpaca_symbol": "ASML", "eodhd_symbol": "ASML.US", "sec_cik": "0000937966", "sector": "Halbleiter", "gdelt_query": "ASML"},
    "3CP": {"market": "EU", "currency": "HKD", "alpaca_symbol": "", "eodhd_symbol": "1810.HK", "sec_cik": "", "sector": "Technologie", "gdelt_query": "Xiaomi"},
    "BY6": {"market": "EU", "currency": "HKD", "alpaca_symbol": "", "eodhd_symbol": "1211.HK", "sec_cik": "", "sector": "Auto / E-Mobilitaet", "gdelt_query": "BYD"},
    "DRH": {"market": "EU", "currency": "AUD", "alpaca_symbol": "", "eodhd_symbol": "DRO.AU", "sec_cik": "", "sector": "Ruestung / Drohnenabwehr", "gdelt_query": "DroneShield"},
    "RHM": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "RHM.XETRA", "sec_cik": "", "sector": "Ruestung", "gdelt_query": "Rheinmetall"},
    "HAG": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "HAG.XETRA", "sec_cik": "", "sector": "Ruestung", "gdelt_query": "Hensoldt"},
    "R3NK": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "R3NK.XETRA", "sec_cik": "", "sector": "Ruestung", "gdelt_query": "Renk"},
    "TUI1": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "TUI1.XETRA", "sec_cik": "", "sector": "Reisen / Touristik", "gdelt_query": "TUI"},
    "VOW3": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "VOW3.XETRA", "sec_cik": "", "sector": "Automobil", "gdelt_query": "Volkswagen"},
    "SAP": {"market": "DE", "currency": "EUR", "alpaca_symbol": "SAP", "eodhd_symbol": "SAP.XETRA", "sec_cik": "0001000184", "sector": "Technologie", "gdelt_query": "SAP"},
    "SIE": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "SIE.XETRA", "sec_cik": "", "sector": "Industrie / Tech", "gdelt_query": "Siemens"},
    "IFX": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "IFX.XETRA", "sec_cik": "", "sector": "Halbleiter", "gdelt_query": "Infineon"},
    "AIR": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "AIR.XETRA", "sec_cik": "", "sector": "Luftfahrt / Ruestung", "gdelt_query": "Airbus"},
    "ALV": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "ALV.XETRA", "sec_cik": "", "sector": "Versicherung", "gdelt_query": "Allianz"},
    "DTE": {"market": "DE", "currency": "EUR", "alpaca_symbol": "", "eodhd_symbol": "DTE.XETRA", "sec_cik": "", "sector": "Telekommunikation", "gdelt_query": '"Deutsche Telekom"'},
    "AMD": {"market": "US", "currency": "USD", "alpaca_symbol": "AMD", "eodhd_symbol": "AMD.US", "sec_cik": "0000002488", "sector": "Halbleiter", "gdelt_query": "AMD"},
    "META": {"market": "US", "currency": "USD", "alpaca_symbol": "META", "eodhd_symbol": "META.US", "sec_cik": "0001326801", "sector": "Technologie", "gdelt_query": '"Meta Platforms"'},
}

KNOWN_ISIN_TO_KEY: Dict[str, str] = {
    "JP3435000009": "SONY",
    "US8356993076": "SONY",
    "US3377381088": "FISV",
    "US5949724083": "MSTR",
    "DK0062498333": "NVO",
    "US6701002056": "NVO",
    "US67066G1040": "NVDA",
    "US5949181045": "MSFT",
    "US0378331005": "AAPL",
    "US0231351067": "AMZN",
    "US02079K3059": "ABEA",
    "US02079K1079": "ABEC",
    "US88160R1014": "TSLA",
    "US69608A1088": "PLTR",
    "US5398301094": "LMT",
    "NL0010273215": "ASML",
    "KYG9830T1067": "3CP",
    "CNE100000296": "BY6",
    "AU000000DRO2": "DRH",
    "DE0007030009": "RHM",
    "DE000HAG0005": "HAG",
    "DE000RENK730": "R3NK",
    "DE000TUAG505": "TUI1",
    "DE0007664039": "VOW3",
    "DE0007164600": "SAP",
    "DE0007236101": "SIE",
    "DE0006231004": "IFX",
    "NL0000235190": "AIR",
    "DE0008404005": "ALV",
    "DE0005557508": "DTE",
    "US0079031078": "AMD",
    "US30303M1027": "META",
}

KNOWN_NAME_TO_KEY: Dict[str, str] = {
    "sony": "SONY",
    "fiserv": "FISV",
    "microstrategy": "MSTR",
    "micro strategy": "MSTR",
    "strategy": "MSTR",
    "novo nordisk": "NVO",
    "xiaomi": "3CP",
    "byd": "BY6",
    "droneshield": "DRH",
    "rheinmetall": "RHM",
    "hensoldt": "HAG",
    "renk": "R3NK",
    "tui": "TUI1",
    "volkswagen": "VOW3",
    "nvidia": "NVDA",
    "microsoft": "MSFT",
    "palantir": "PLTR",
    "lockheed": "LMT",
    "apple": "AAPL",
    "amazon": "AMZN",
    "alphabet": "ABEA",
    "tesla": "TSLA",
    "asml": "ASML",
    "airbus": "AIR",
    "siemens": "SIE",
    "infineon": "IFX",
    "sap": "SAP",
    "allianz": "ALV",
    "deutsche telekom": "DTE",
    "amd": "AMD",
    "meta": "META",
}


def clean_news_query_from_name(name: str, fallback_symbol: str = "") -> str:
    cleaned = LEGAL_SUFFIX_RE.sub(" ", (name or "").strip())
    cleaned = re.sub(r"[^A-Za-z0-9äöüÄÖÜß&\-\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return fallback_symbol.strip()
    if " " in cleaned and len(cleaned.split()) <= 3:
        return f'"{cleaned}"'
    return cleaned


def _normalize_company_name(name: str) -> str:
    s = LEGAL_SUFFIX_RE.sub(" ", (name or "").lower())
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def _load_sec_tickers(
    *,
    allow_network: bool = True,
    user_agent: str = USER_AGENT,
    cache_path: Path = SEC_CACHE_PATH,
) -> List[Dict[str, str]]:
    if cache_path.exists():
        try:
            age = time.time() - cache_path.stat().st_mtime
            if age < SEC_CACHE_MAX_AGE_SECONDS or not allow_network:
                raw = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(raw, list):
                    return raw
        except Exception:
            pass

    if not allow_network:
        return []

    try:
        resp = fetch_url(SEC_TICKERS_URL, headers={"User-Agent": user_agent or USER_AGENT}, timeout=10.0, max_bytes=4 * 1024 * 1024)
        if resp.status != 200:
            return []
        data = resp.json()
        entries: List[Dict[str, str]] = []
        iterable = data.values() if isinstance(data, dict) else (data if isinstance(data, list) else [])
        for row in iterable:
            if not isinstance(row, dict):
                continue
            ticker = str(row.get("ticker", "")).upper().strip()
            title = str(row.get("title", "")).strip()
            cik = str(row.get("cik_str", "")).strip()
            if ticker and cik:
                entries.append(
                    {
                        "ticker": ticker,
                        "title": title,
                        "norm_title": _normalize_company_name(title),
                        "cik": cik.zfill(10),
                    }
                )
        if entries:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(entries), encoding="utf-8")
        return entries
    except Exception:
        return []


def _lookup_sec(symbol: str, name: str, *, allow_network: bool, user_agent: str) -> Optional[Dict[str, str]]:
    entries = _load_sec_tickers(allow_network=allow_network, user_agent=user_agent)
    if not entries:
        return None
    sym = symbol.upper().strip()
    norm_name = _normalize_company_name(name)

    for e in entries:
        if e["ticker"] == sym:
            if not norm_name or norm_name.split()[0] in e["norm_title"] or e["norm_title"].startswith(norm_name):
                return e

    if len(norm_name) >= 4:
        for e in entries:
            if e["norm_title"] == norm_name:
                return e
        for e in entries:
            if e["norm_title"].startswith(norm_name + " "):
                return e
    return None


def _lookup_eodhd_search(query: str, api_key: str) -> Optional[Dict[str, str]]:
    if not api_key or not query:
        return None
    url = f"https://eodhd.com/api/search/{urllib.parse.quote(query)}?api_token={urllib.parse.quote(api_key)}&limit=10&fmt=json"
    try:
        resp = fetch_url(url, timeout=8.0)
        if resp.status != 200:
            return None
        rows = resp.json()
        if not isinstance(rows, list) or not rows:
            return None
        equities = [r for r in rows if str(r.get("Type", "")).lower() in ("common stock", "adr", "etf", "")]
        candidates = equities or rows
        prio = {"US": 0, "XETRA": 1, "F": 2, "HK": 3, "AU": 4, "CO": 5, "LSE": 6, "PA": 7, "AS": 8, "SW": 9}
        candidates.sort(key=lambda r: prio.get(str(r.get("Exchange", "")).upper(), 50))
        best = candidates[0]
        code = str(best.get("Code", "")).strip()
        exch = str(best.get("Exchange", "")).upper().strip()
        cur = str(best.get("Currency", "")).upper().strip() or ("USD" if exch == "US" else "EUR")
        if not code or not exch:
            return None
        return {
            "market": "US" if exch == "US" else ("DE" if exch in ("XETRA", "F") else "EU"),
            "currency": cur,
            "alpaca_symbol": code if exch == "US" else "",
            "eodhd_symbol": f"{code}.{exch}",
        }
    except Exception:
        return None


def resolve_stock_metadata(
    payload: Dict[str, Any],
    *,
    secrets: Optional[SecretsStore] = None,
    allow_network: bool = True,
    force_refresh: bool = False,
    user_agent: str = USER_AGENT,
) -> Dict[str, Any]:
    """Ergaenzt Markt, Waehrung, Alpaca-, EODHD-Symbol, SEC CIK und News-Suchbegriff aus Symbol/ISIN + Name."""
    out = dict(payload)
    isin = str(out.get("isin", "")).strip().upper()
    symbol = str(out.get("symbol", "")).strip().upper()
    name = str(out.get("name", "")).strip()

    # Falls ISIN bekannt ist und Symbol fehlt oder selbst eine 12-stellige ISIN ist -> sauberes Ticker-Symbol nutzen
    if isin in KNOWN_ISIN_TO_KEY and (not symbol or symbol == isin or re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", symbol)):
        symbol = KNOWN_ISIN_TO_KEY[isin]
        out["symbol"] = symbol
    elif symbol in KNOWN_ISIN_TO_KEY:
        isin = symbol
        out["isin"] = isin
        symbol = KNOWN_ISIN_TO_KEY[isin]
        out["symbol"] = symbol

    if not symbol or not name:
        return out

    matched: Optional[Dict[str, str]] = KNOWN_STOCK_MAPPINGS.get(symbol)
    resolution_source = "known_mapping" if matched else ""
    if not matched and isin in KNOWN_ISIN_TO_KEY:
        mapped_sym = KNOWN_ISIN_TO_KEY[isin]
        matched = KNOWN_STOCK_MAPPINGS.get(mapped_sym)
        resolution_source = "known_isin_mapping"
    if not matched:
        norm_name = _normalize_company_name(name)
        for key_phrase, mapped_sym in KNOWN_NAME_TO_KEY.items():
            if norm_name == key_phrase or norm_name.startswith(key_phrase + " ") or key_phrase in norm_name.split():
                matched = KNOWN_STOCK_MAPPINGS.get(mapped_sym)
                resolution_source = "known_name_mapping"
                break

    if not matched:
        sec_hit = _lookup_sec(symbol, name, allow_network=allow_network, user_agent=user_agent)
        if sec_hit:
            matched = {
                "market": "US",
                "currency": "USD",
                "alpaca_symbol": sec_hit["ticker"],
                "eodhd_symbol": f"{sec_hit['ticker']}.US",
                "sec_cik": sec_hit["cik"],
                "gdelt_query": clean_news_query_from_name(name, symbol),
            }
            if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", symbol):
                out["symbol"] = sec_hit["ticker"]
                symbol = sec_hit["ticker"]
            resolution_source = "sec_edgar_lookup"

    if not matched and allow_network and secrets is not None:
        e_key = secrets.get("eodhd_api_key")
        if e_key:
            eod_hit = (
                (_lookup_eodhd_search(isin, e_key) if isin else None)
                or _lookup_eodhd_search(name, e_key)
                or _lookup_eodhd_search(symbol, e_key)
            )
            if eod_hit:
                matched = {
                    **eod_hit,
                    "sec_cik": "",
                    "gdelt_query": clean_news_query_from_name(name, symbol),
                }
                if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", symbol):
                    cand_sym = eod_hit.get("alpaca_symbol") or eod_hit.get("eodhd_symbol", "").split(".")[0]
                    if cand_sym:
                        out["symbol"] = cand_sym.upper()
                        symbol = out["symbol"]
                resolution_source = "eodhd_search"

    def _should_fill(field: str) -> bool:
        val = str(out.get(field, "") or "").strip()
        if not val:
            return True
        if force_refresh and matched is not None and field in (
            "market",
            "currency",
            "alpaca_symbol",
            "eodhd_symbol",
            "sec_cik",
            "gdelt_query",
        ):
            return True
        return False

    if matched:
        for field in ("market", "currency", "alpaca_symbol", "eodhd_symbol", "sec_cik", "sector", "gdelt_query"):
            mval = matched.get(field, "")
            if _should_fill(field):
                if mval or (force_refresh and field == "alpaca_symbol"):
                    out[field] = mval
                else:
                    out.setdefault(field, "")
    else:
        if not str(out.get("market", "")).strip():
            looks_de = bool(re.search(r"\d", symbol)) or bool(re.search(r"\b(ag|gmbh|kgaa|vz\.?)\b", name, re.IGNORECASE))
            out["market"] = "DE" if looks_de else "US"
        mkt = str(out["market"]).upper()
        if not str(out.get("currency", "")).strip():
            out["currency"] = "EUR" if mkt in ("DE", "EU") else "USD"
        if not str(out.get("alpaca_symbol", "")).strip():
            out["alpaca_symbol"] = symbol if mkt == "US" else ""
        if not str(out.get("eodhd_symbol", "")).strip():
            out["eodhd_symbol"] = f"{symbol}.XETRA" if mkt == "DE" else f"{symbol}.US"
        if not str(out.get("gdelt_query", "")).strip():
            out["gdelt_query"] = clean_news_query_from_name(name, symbol)
        resolution_source = "heuristic"

    if not str(out.get("gdelt_query", "")).strip():
        out["gdelt_query"] = clean_news_query_from_name(name, symbol)

    out["_resolution_source"] = resolution_source
    return out


def enrich_all_stocks(
    db: Any,
    secrets: Optional[SecretsStore] = None,
    *,
    allow_network: bool = True,
) -> List[Dict[str, Any]]:
    """Fuehrt 'Alle automatisch ergaenzen' fuer saemtliche gespeicherten Aktien aus."""
    settings = db.get_settings()
    ua = str(settings.get("sec_user_agent") or USER_AGENT)
    updated_stocks: List[Dict[str, Any]] = []
    for st in db.list_stocks():
        enriched = resolve_stock_metadata(
            st,
            secrets=secrets,
            allow_network=allow_network,
            force_refresh=True,
            user_agent=ua,
        )
        enriched.pop("_resolution_source", None)
        try:
            saved = db.update_stock(int(st["id"]), enriched)
        except ValueError:
            # Falls das aufgeloeste Symbol schon bei einem anderen Eintrag existiert, bisheriges Symbol beibehalten
            enriched["symbol"] = st["symbol"]
            saved = db.update_stock(int(st["id"]), enriched)
        updated_stocks.append(saved)
    return updated_stocks
