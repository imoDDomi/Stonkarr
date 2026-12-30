"""Anbieter-Adapter fuer Kurse, FX, Pflicht-Filings und Nachrichten (reine Stdlib)."""

from __future__ import annotations

import datetime as dt
import html
import math
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .config import CLICKBAIT_TITLE_PATTERNS, LOW_QUALITY_SEO_DOMAINS, PAYWALL_DOMAINS, USER_AGENT
from .forecasts import valid_close
from .http_utils import HttpResponse, UnsafeUrlError, fetch_url
from .secrets_store import SecretsStore
from .storage import AppDatabase, utc_now_iso

_GDELT_LOCK = threading.Lock()
_GDELT_LAST_CALL_MONO = 0.0
_GDELT_MIN_INTERVAL_SEC = 5.4

_EODHD_CACHE_LOCK = threading.Lock()
_EODHD_DAILY_CACHE: Dict[Tuple[str, str], Dict[str, Any]] = {}


def clear_eodhd_cache() -> None:
    """Leert den tagesaktuellen In-Memory-Cache fuer EODHD-Schlusskurse."""
    with _EODHD_CACHE_LOCK:
        _EODHD_DAILY_CACHE.clear()


def is_eodhd_cached(symbol: str, days: int = 35) -> bool:
    """Prueft, ob fuer das Symbol heute (UTC) bereits ein EODHD-Schlusskurs im Cache liegt."""
    sym_key = (symbol or "").strip().upper()
    if not sym_key:
        return False
    today_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    with _EODHD_CACHE_LOCK:
        entry = _EODHD_DAILY_CACHE.get((sym_key, today_utc))
        return bool(entry and int(entry.get("days", 0)) >= int(days))


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _clean_html_snippet(raw: str, max_len: int = 420) -> str:
    text = html.unescape(raw or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[: max_len - 1].rstrip() + "…"
    return text


def extract_domain(url: str) -> str:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def is_likely_paywall(url: str) -> bool:
    domain = extract_domain(url)
    return any(domain == pw or domain.endswith("." + pw) for pw in PAYWALL_DOMAINS)


def is_clickbait_title(title: str) -> bool:
    low = (title or "").lower().strip()
    return any(pat in low for pat in CLICKBAIT_TITLE_PATTERNS)


def is_low_quality_seo_domain(url: str, publisher: str = "") -> bool:
    domain = extract_domain(url)
    pub_low = (publisher or "").lower()
    return any(
        domain == d or domain.endswith("." + d) or d.split(".")[0] in pub_low
        for d in LOW_QUALITY_SEO_DOMAINS
    )


# ---------------------------------------------------------------------------
# 1. EZB / Frankfurter FX (0 API-Keys, spart EODHD-Einheiten!)
# ---------------------------------------------------------------------------

def parse_ecb_xml(xml_text: str) -> Dict[str, Any]:
    root = ET.fromstring(xml_text)
    ref_date = ""
    rates: Dict[str, float] = {}
    for elem in root.iter():
        if _strip_ns(elem.tag) != "Cube":
            continue
        if "time" in elem.attrib and not ref_date:
            ref_date = elem.attrib["time"]
        if "currency" in elem.attrib and "rate" in elem.attrib:
            cur = elem.attrib["currency"].upper()
            if cur in ("USD", "CHF", "GBP", "JPY"):
                try:
                    rates[cur] = float(elem.attrib["rate"])
                except ValueError:
                    pass
    return {"date": ref_date, "rates": rates}


def fetch_ecb_fx() -> Dict[str, Any]:
    """Laedt offizielle EUR-Referenzkurse (Frankfurter API zuerst, EZB-XML als Fallback)."""
    ff_url = "https://api.frankfurter.dev/v1/latest?symbols=USD,CHF,GBP"
    try:
        resp = fetch_url(ff_url, timeout=10.0)
        if resp.status == 200:
            data = resp.json()
            if data.get("rates"):
                return {
                    "ok": True,
                    "source": "Frankfurter API (EZB-Referenzkurse)",
                    "url": ff_url,
                    "date": data.get("date", ""),
                    "rates": data.get("rates", {}),
                    "latency_ms": resp.elapsed_ms,
                }
        ff_err = f"HTTP {resp.status}"
    except Exception as exc:
        ff_err = str(exc)

    ecb_url = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
    try:
        resp = fetch_url(ecb_url, timeout=10.0)
        if resp.status == 200:
            parsed = parse_ecb_xml(resp.text())
            if parsed["rates"]:
                return {
                    "ok": True,
                    "source": "EZB XML (offiziell)",
                    "url": ecb_url,
                    "date": parsed["date"],
                    "rates": parsed["rates"],
                    "latency_ms": resp.elapsed_ms,
                }
        return {"ok": False, "error": f"Frankfurter: {ff_err}; EZB: HTTP {resp.status}", "latency_ms": resp.elapsed_ms}
    except Exception as exc:
        return {"ok": False, "error": f"Frankfurter: {ff_err}; EZB: {exc}", "latency_ms": 0}


# ---------------------------------------------------------------------------
# 2. RSS / Atom / Google News RSS (inkl. Clickbait- & SEO-Filter)
# ---------------------------------------------------------------------------

def parse_rss_or_atom(xml_text: str, source_name: str, source_url: str, max_items: int = 12) -> List[Dict[str, Any]]:
    root = ET.fromstring(xml_text)
    items: List[Dict[str, Any]] = []
    retrieved_at = utc_now_iso()

    for elem in root.iter():
        tag = _strip_ns(elem.tag).lower()
        if tag not in ("item", "entry"):
            continue
        title = ""
        link = ""
        published = ""
        summary = ""
        for child in elem:
            ctag = _strip_ns(child.tag).lower()
            text_val = (child.text or "").strip()
            if ctag == "title" and not title:
                title = _clean_html_snippet(text_val, 260)
            elif ctag == "link":
                href = (child.attrib.get("href") or "").strip()
                if href and not link:
                    link = href
                elif text_val and not link:
                    link = text_val
            elif ctag in ("pubdate", "published", "updated", "date") and not published:
                published = text_val
            elif ctag in ("description", "summary", "content") and not summary:
                summary = _clean_html_snippet(text_val, 420)

        if not title and not link:
            continue
        final_url = link or source_url
        items.append(
            {
                "source_name": source_name,
                "source_type": "rss",
                "title": title or "(ohne Titel)",
                "url": final_url,
                "domain": extract_domain(final_url),
                "published_at": published,
                "retrieved_at": retrieved_at,
                "snippet": summary,
                "headline_only": len(summary) < 35,
                "likely_paywall": is_likely_paywall(final_url),
                "low_quality_seo": False,
            }
        )
        if len(items) >= max_items:
            break
    return items


def fetch_rss_feed(source_name: str, url: str, max_items: int = 10) -> Dict[str, Any]:
    try:
        resp = fetch_url(url, timeout=10.0)
        if resp.status != 200:
            return {"ok": False, "source_name": source_name, "url": url, "latency_ms": resp.elapsed_ms, "error": f"HTTP {resp.status}", "items": []}
        items = parse_rss_or_atom(resp.text(), source_name, url, max_items=max_items)
        return {"ok": True, "source_name": source_name, "url": url, "latency_ms": resp.elapsed_ms, "items": items}
    except UnsafeUrlError as exc:
        return {"ok": False, "source_name": source_name, "url": url, "latency_ms": 0, "error": f"SSRF-Schutz: {exc}", "items": []}
    except Exception as exc:
        return {"ok": False, "source_name": source_name, "url": url, "latency_ms": 0, "error": str(exc), "items": []}


def parse_google_news_rss(xml_text: str, *, max_items: int = 6) -> List[Dict[str, Any]]:
    """Parst Google News Search RSS inkl. Herausgeber, Paywall- und Clickbait-/SEO-Filter."""
    root = ET.fromstring(xml_text)
    items: List[Dict[str, Any]] = []
    retrieved_at = utc_now_iso()

    for elem in root.iter():
        if _strip_ns(elem.tag).lower() != "item":
            continue
        title = ""
        link = ""
        published = ""
        publisher = ""
        publisher_url = ""
        for child in elem:
            ctag = _strip_ns(child.tag).lower()
            text_val = (child.text or "").strip()
            if ctag == "title" and not title:
                title = _clean_html_snippet(text_val, 260)
            elif ctag == "link" and not link:
                link = text_val
            elif ctag == "pubdate" and not published:
                published = text_val
            elif ctag == "source":
                publisher = text_val
                publisher_url = (child.attrib.get("url") or "").strip()

        if not title:
            continue
        if publisher and title.endswith(f" - {publisher}"):
            title = title[: -(len(publisher) + 3)].strip()
        if is_clickbait_title(title):
            continue

        domain = extract_domain(publisher_url) if publisher_url else extract_domain(link)
        paywall = is_likely_paywall(publisher_url or link)
        low_seo = is_low_quality_seo_domain(publisher_url or link, publisher)
        src_label = f"Google News ({publisher})" if publisher else "Google News RSS"
        items.append(
            {
                "source_name": src_label,
                "source_type": "google_news_rss",
                "title": title,
                "url": link or publisher_url,
                "domain": domain,
                "published_at": published,
                "retrieved_at": retrieved_at,
                "snippet": f"Meldung via {publisher or 'Google News'} (Ueberschrift/Metadaten; Volltext nicht geladen).",
                "headline_only": True,
                "likely_paywall": paywall,
                "low_quality_seo": low_seo,
            }
        )
        if len(items) >= max_items * 2:
            break

    # Echte Nachrichtenquellen vor SEO-/Clickbait-Portalen sortieren
    items.sort(key=lambda x: (1 if x.get("low_quality_seo") else 0, 1 if x.get("likely_paywall") else 0))
    return items[:max_items]


def fetch_google_news_rss(
    query: str,
    *,
    lang: str = "de",
    country: str = "DE",
    days: int = 5,
    max_items: int = 6,
) -> Dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Leere Suchanfrage", "items": [], "latency_ms": 0}
    hl = "de-DE" if lang.lower().startswith("de") else "en-US"
    gl = country.upper()
    ceid = f"{gl}:{'de' if lang.lower().startswith('de') else 'en'}"
    full_q = f"{q} when:{days}d"
    params = urllib.parse.urlencode({"q": full_q, "hl": hl, "gl": gl, "ceid": ceid})
    url = f"https://news.google.com/rss/search?{params}"
    try:
        resp = fetch_url(url, timeout=10.0)
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "items": [], "latency_ms": resp.elapsed_ms}
        items = parse_google_news_rss(resp.text(), max_items=max_items)
        return {"ok": True, "latency_ms": resp.elapsed_ms, "items": items, "query": full_q}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": [], "latency_ms": 0}


# ---------------------------------------------------------------------------
# 3. SEC EDGAR, GDELT (Fallback), EU TED
# ---------------------------------------------------------------------------

def fetch_alpaca_news(symbol: str, api_key: str, api_secret: str) -> Dict[str, Any]:
    """Request only headlines and summaries for the same public US ticker as the bars."""
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=48)
    params = urllib.parse.urlencode({
        "symbols": symbol, "start": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "limit": 12, "sort": "desc", "include_content": "false",
    })
    try:
        resp = fetch_url(
            f"https://data.alpaca.markets/v1beta1/news?{params}",
            headers={"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret},
        )
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "items": []}
        items = []
        for article in resp.json().get("news") or []:
            if symbol.upper() not in (article.get("symbols") or []):
                continue
            title = _clean_html_snippet(article.get("headline"), 260)
            url = str(article.get("url") or "")
            if not title or is_clickbait_title(title) or not url.startswith(("https://", "http://")):
                continue
            summary = _clean_html_snippet(article.get("summary"))
            publisher = _clean_html_snippet(article.get("source"), 64)
            items.append({
                "source_name": f"Alpaca · {publisher}" if publisher else "Alpaca News",
                "source_type": "alpaca_news", "title": title, "snippet": summary,
                "url": url, "domain": extract_domain(url),
                "published_at": article.get("created_at") or "", "retrieved_at": utc_now_iso(),
                "headline_only": len(summary) < 35, "likely_paywall": is_likely_paywall(url),
                "low_quality_seo": is_low_quality_seo_domain(url),
            })
        return {"ok": True, "items": items}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "items": []}


def fetch_sec_filings(
    cik: str,
    company_name: str,
    user_agent: str = USER_AGENT,
    limit: int = 5,
    max_age_days: int = 14,
) -> Dict[str, Any]:
    digits = re.sub(r"\D", "", cik or "")
    if not digits:
        return {"ok": False, "error": "Keine gueltige SEC-CIK hinterlegt.", "items": [], "latency_ms": 0}
    cik_padded = digits.zfill(10)
    cik_int = str(int(digits))
    url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
    cutoff_date = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=max_age_days)).strftime("%Y-%m-%d")
    try:
        resp = fetch_url(url, headers={"User-Agent": user_agent or USER_AGENT}, timeout=12.0)
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "items": [], "latency_ms": resp.elapsed_ms}
        data = resp.json()
        recent = data.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        acc_nums = recent.get("accessionNumber", [])
        primary_docs = recent.get("primaryDocument", [])
        descs = recent.get("primaryDocDescription", [])

        items: List[Dict[str, Any]] = []
        retrieved_at = utc_now_iso()
        relevant_forms = {"8-K", "10-Q", "10-K", "6-K", "20-F"}
        for idx, form in enumerate(forms):
            if form not in relevant_forms:
                continue
            filing_date = dates[idx] if idx < len(dates) else ""
            if max_age_days > 0 and filing_date and filing_date < cutoff_date:
                continue
            acc_raw = acc_nums[idx] if idx < len(acc_nums) else ""
            acc_nodash = acc_raw.replace("-", "")
            doc = primary_docs[idx] if idx < len(primary_docs) else ""
            desc = descs[idx] if idx < len(descs) else ""
            doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{doc}" if (acc_nodash and doc) else url
            items.append(
                {
                    "source_name": f"SEC EDGAR ({form})",
                    "source_type": "sec_edgar",
                    "title": f"{company_name}: SEC {form} Filing vom {filing_date}" + (f" ({desc})" if desc else ""),
                    "url": doc_url,
                    "domain": "sec.gov",
                    "published_at": filing_date,
                    "retrieved_at": retrieved_at,
                    "snippet": f"Offizielle US-Pflichtmeldung Form {form} eingereicht am {filing_date} (Accession {acc_raw}).",
                    "headline_only": True,  # Filing metadata, not the contents of the filing.
                    "likely_paywall": False,
                    "low_quality_seo": False,
                }
            )
            if len(items) >= limit:
                break

        return {"ok": True, "entity_name": data.get("name", company_name), "cik": cik_padded, "latency_ms": resp.elapsed_ms, "items": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": [], "latency_ms": 0}


def _wait_gdelt_slot() -> None:
    global _GDELT_LAST_CALL_MONO
    with _GDELT_LOCK:
        now = time.monotonic()
        wait = _GDELT_MIN_INTERVAL_SEC - (now - _GDELT_LAST_CALL_MONO)
        if wait > 0:
            time.sleep(wait)
        _GDELT_LAST_CALL_MONO = time.monotonic()


def fetch_gdelt_news(query: str, *, timespan: str = "5d", max_records: int = 8, filter_de_en: bool = True) -> Dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Leere Suchanfrage", "items": [], "latency_ms": 0}
    full_query = f"{q} (sourcelang:german OR sourcelang:english)" if filter_de_en else q
    params = urllib.parse.urlencode(
        {"query": full_query, "mode": "artlist", "maxrecords": str(max_records), "format": "json", "timespan": timespan, "sort": "datedesc"}
    )
    url = f"https://api.gdeltproject.org/api/v2/doc/doc?{params}"
    try:
        total_ms = 0
        resp: Optional[HttpResponse] = None
        for attempt in range(2):
            _wait_gdelt_slot()
            resp = fetch_url(url, timeout=12.0)
            total_ms += resp.elapsed_ms
            if resp.status == 429 and attempt == 0:
                continue
            break
        assert resp is not None
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "items": [], "latency_ms": total_ms}
        raw_text = resp.text().strip()
        if not raw_text:
            return {"ok": True, "latency_ms": total_ms, "items": []}
        if not raw_text.startswith("{"):
            return {"ok": False, "error": f"Unerwartete GDELT-Antwort: {raw_text[:120]}", "items": [], "latency_ms": total_ms}
        articles = resp.json().get("articles") or []
        retrieved_at = utc_now_iso()
        items: List[Dict[str, Any]] = []
        for art in articles[:max_records]:
            art_url = str(art.get("url", "")).strip()
            title = _clean_html_snippet(str(art.get("title", "")), 260)
            if is_clickbait_title(title):
                continue
            domain = str(art.get("domain", "")).lower().strip() or extract_domain(art_url)
            items.append(
                {
                    "source_name": f"GDELT ({domain or 'web'})",
                    "source_type": "gdelt",
                    "title": title or "(ohne Titel)",
                    "url": art_url,
                    "domain": domain,
                    "published_at": "",
                    "first_seen_at": str(art.get("seendate", "")).strip(),
                    "retrieved_at": retrieved_at,
                    "snippet": f"GDELT-Entdeckung ({art.get('language') or 'unbek. Sprache'}). Nur Ueberschrift/Metadaten.",
                    "headline_only": True,
                    "likely_paywall": is_likely_paywall(art_url),
                    "low_quality_seo": is_low_quality_seo_domain(art_url),
                }
            )
        return {"ok": True, "latency_ms": total_ms, "items": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": [], "latency_ms": 0}


def fetch_eu_ted_notices(keyword: str = "defence", days_back: int = 14, limit: int = 5) -> Dict[str, Any]:
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_back)).strftime("%Y%m%d")
    url = "https://api.ted.europa.eu/v3/notices/search"
    body = {
        "query": f'(FT~"{keyword}") AND publication-date>={since} SORT BY publication-number DESC',
        "fields": ["publication-number", "publication-date", "notice-title", "buyer-country"],
        "limit": limit,
        "page": 1,
        "scope": "ALL",
        "paginationMode": "PAGE_NUMBER",
    }
    try:
        resp = fetch_url(url, method="POST", json_body=body, timeout=12.0)
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "items": [], "latency_ms": resp.elapsed_ms}
        data = resp.json()
        notices = data.get("notices") or []
        retrieved_at = utc_now_iso()
        items: List[Dict[str, Any]] = []
        for notice in notices[:limit]:
            pub_no = str(notice.get("publication-number", "")).strip()
            pub_date = str(notice.get("publication-date", "")).strip()
            raw_title = notice.get("notice-title", "")
            if isinstance(raw_title, dict):
                # Deutsch oder Englisch bevorzugen
                val = raw_title.get("deu") or raw_title.get("eng") or next(iter(raw_title.values()), "")
                title = val[0] if isinstance(val, list) and val else str(val)
            elif isinstance(raw_title, list):
                title = str(raw_title[0]) if raw_title else ""
            else:
                title = str(raw_title)
            title = _clean_html_snippet(title, 240) or f"TED Vergabebekanntmachung {pub_no}"
            items.append(
                {
                    "source_name": "EU TED",
                    "source_type": "eu_ted",
                    "title": f"{title} ({pub_no})",
                    "url": f"https://ted.europa.eu/en/notice/-/detail/{pub_no}" if pub_no else "https://ted.europa.eu/",
                    "domain": "ted.europa.eu",
                    "published_at": pub_date,
                    "retrieved_at": retrieved_at,
                    "snippet": "Oeffentliche EU-Ausschreibung (Ausschreibung != verbindlicher Zuschlag).",
                    "headline_only": False,
                    "likely_paywall": False,
                    "low_quality_seo": False,
                }
            )
        return {"ok": True, "total_count": data.get("totalNoticeCount", len(items)), "latency_ms": resp.elapsed_ms, "items": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "items": [], "latency_ms": 0}


# ---------------------------------------------------------------------------
# 4. Kursdaten: Alpaca Basic (US/US-ADRs) & EODHD Free (DE/EU/Global)
# ---------------------------------------------------------------------------

def compute_price_metrics(closes: List[float], dates: List[str]) -> Dict[str, Any]:
    if not closes:
        return {}
    latest = closes[-1]
    out: Dict[str, Any] = {
        "latest_close": latest,
        "latest_date": dates[-1] if dates else "",
        "bars_count": len(closes),
    }

    def _pct(steps_back: int) -> Optional[float]:
        if len(closes) > steps_back and closes[-(steps_back + 1)] > 0:
            return round(((latest / closes[-(steps_back + 1)]) - 1.0) * 100.0, 2)
        return None

    out["return_1d_pct"] = _pct(1)
    out["return_5d_pct"] = _pct(5)
    out["return_20d_pct"] = _pct(20)
    if len(closes) >= 6:
        rets = [(closes[i] / closes[i - 1]) - 1.0 for i in range(1, len(closes)) if closes[i - 1] > 0]
        if len(rets) >= 5:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)
            out["volatility_ann_pct"] = round(math.sqrt(var) * math.sqrt(252) * 100.0, 2)
    return out


def _daily_prices(rows: List[Dict[str, Any]], *, alpaca: bool = False) -> Dict[str, Any]:
    """Keep dates paired with closes. Do not silently skip a corrupt session."""
    now = dt.datetime.now(dt.timezone.utc)
    last = now.date()
    if alpaca:
        try:
            ny = now.astimezone(ZoneInfo("America/New_York"))
        except ZoneInfoNotFoundError:
            ny = now.astimezone(dt.timezone(dt.timedelta(hours=-5)))
        # A current SIP daily bar can still be moving before the delayed close.
        last = ny.date() if ny.time() >= dt.time(16, 16) else ny.date() - dt.timedelta(days=1)

    daily: Dict[str, float] = {}
    for row in rows:
        date = dt.date.fromisoformat(str(row["t" if alpaca else "date"])[:10])
        if date > last:
            continue
        value = row.get("c" if alpaca else "adjusted_close")
        if value is None and not alpaca:
            value = row.get("close")
        price = float(value)
        day = date.isoformat()
        if not valid_close(price) or (day in daily and daily[day] != price):
            raise ValueError("Invalid daily close")
        daily[day] = price
    dates = sorted(daily)
    return {
        "ok": bool(daily),
        "daily_closes": daily,
        "metrics": compute_price_metrics([daily[d] for d in dates], dates),
        "error": "" if daily else "No completed trading sessions.",
    }


def fetch_alpaca_bars(symbol: str, api_key: str, api_secret: str, days: int = 45) -> Dict[str, Any]:
    if not api_key or not api_secret:
        return {"ok": False, "skipped": True, "error": "Alpaca-Schluessel nicht hinterlegt.", "latency_ms": 0}
    end_dt = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=16)
    start_dt = end_dt - dt.timedelta(days=days)
    params = urllib.parse.urlencode(
        {
            "timeframe": "1Day",
            "feed": "sip",
            "adjustment": "split",
            "start": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "limit": "10000",
        }
    )
    url = f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(symbol)}/bars?{params}"
    headers = {"APCA-API-KEY-ID": api_key, "APCA-API-SECRET-KEY": api_secret}
    try:
        resp = fetch_url(url, headers=headers, timeout=12.0)
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "latency_ms": resp.elapsed_ms}
        data = resp.json()
        if data.get("next_page_token"):
            return {"ok": False, "error": "Incomplete bar history.", "latency_ms": resp.elapsed_ms}
        return {
            **_daily_prices(data.get("bars") or [], alpaca=True),
            "provider": "alpaca_basic_sip",
            "feed": "sip (15+ Min verzoegert)",
            "symbol": symbol,
            "currency": "USD",
            "latency_ms": resp.elapsed_ms,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "latency_ms": 0}


def fetch_eodhd_eod(symbol: str, api_key: str, days: int = 45) -> Dict[str, Any]:
    if not api_key:
        return {"ok": False, "skipped": True, "error": "EODHD-Schluessel nicht hinterlegt.", "latency_ms": 0, "units_used": 0}
    sym_key = (symbol or "").strip().upper()
    today_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    with _EODHD_CACHE_LOCK:
        cached_entry = _EODHD_DAILY_CACHE.get((sym_key, today_utc))
        if cached_entry and int(cached_entry.get("days", 0)) >= int(days):
            cached_res = dict(cached_entry["result"])
            cached_res["metrics"] = dict(cached_res.get("metrics") or {})
            cached_res["units_used"] = 0
            cached_res["latency_ms"] = 0
            cached_res["cached"] = True
            return cached_res

    start_date = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    params = urllib.parse.urlencode({"api_token": api_key, "fmt": "json", "from": start_date})
    url = f"https://eodhd.com/api/eod/{urllib.parse.quote(symbol)}?{params}"
    try:
        resp = fetch_url(url, timeout=12.0)
        if resp.status != 200:
            return {"ok": False, "error": f"HTTP {resp.status}", "latency_ms": resp.elapsed_ms, "units_used": 1}
        rows = resp.json()
        if not isinstance(rows, list) or not rows:
            return {"ok": False, "error": "Leere Antwort von EODHD.", "latency_ms": resp.elapsed_ms, "units_used": 1}
        result = {
            **_daily_prices(rows),
            "provider": "eodhd_free",
            "feed": "EOD (Tagesende)",
            "symbol": symbol,
            "latency_ms": resp.elapsed_ms,
            "units_used": 1,
            "cached": False,
        }
        if result["ok"] and sym_key:
            with _EODHD_CACHE_LOCK:
                stale_keys = [k for k in _EODHD_DAILY_CACHE if k[1] != today_utc]
                for k in stale_keys:
                    _EODHD_DAILY_CACHE.pop(k, None)
                _EODHD_DAILY_CACHE[(sym_key, today_utc)] = {
                    "days": int(days),
                    "result": {**result, "metrics": dict(result["metrics"])},
                }
        return result
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__, "latency_ms": 0, "units_used": 1}


def _quote(price: Any, timestamp: dt.datetime, feed: str) -> Dict[str, Any]:
    now = dt.datetime.now(dt.timezone.utc)
    if not valid_close(price) or not dt.timedelta(0) <= now - timestamp < dt.timedelta(days=1):
        return {}
    return {"price": price, "feed": feed,
            "at": timestamp.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")}


def capture_reference_quotes(db: AppDatabase, secrets: SecretsStore, report: Dict[str, Any]) -> None:
    """Take a fresh snapshot after inference. Keep the model's original input separate."""
    stocks = report["stocks"]
    a_key, a_sec = secrets.get("alpaca_api_key"), secrets.get("alpaca_api_secret")
    e_key = secrets.get("eodhd_api_key")
    remaining = (int(db.get_settings()["eodhd_daily_units_cap"])
                 - db.get_today_usage().get("eodhd", {}).get("units_used", 0))
    quotes: Dict[tuple, dict] = {}
    for stock in stocks:
        p = stock.get("price_data") or {}
        symbol = p.get("provider_symbol")
        key = (p.get("provider"), symbol)
        if p.get("status") != "ok" or not symbol or key in quotes:
            continue
        quotes[key] = {}
        if key[0] == "eodhd_free" and remaining > 0 and e_key:
            remaining -= 1
            db.record_usage("eodhd", units=1)
            params = urllib.parse.urlencode({"api_token": e_key, "fmt": "json"})
            ticker = urllib.parse.quote(symbol, safe="")
            try:
                resp = fetch_url(f"https://eodhd.com/api/real-time/{ticker}?{params}", timeout=5.0)
                if resp.status == 200:
                    data = resp.json()
                    if data.get("code", "").upper() == symbol.upper():
                        stamp = dt.datetime.fromtimestamp(int(data["timestamp"]), dt.timezone.utc)
                        quotes[key] = _quote(float(data["close"]), stamp, "EODHD · delayed")
            except Exception:
                # Provider outages or plan restrictions must not suppress a report.
                continue

    us = [sym for provider, sym in quotes if provider == "alpaca_basic_sip"]
    if a_key and a_sec:
        for i in range(0, len(us), 50):
            batch = us[i:i + 50]
            params = urllib.parse.urlencode({"symbols": ",".join(batch), "feed": "iex"})
            db.record_usage("alpaca", units=1)
            try:
                response = fetch_url(f"https://data.alpaca.markets/v2/stocks/trades/latest?{params}",
                                     headers={"APCA-API-KEY-ID": a_key, "APCA-API-SECRET-KEY": a_sec}, timeout=5.0)
                trades = response.json().get("trades", {}) if response.status == 200 else {}
            except Exception:
                continue
            for ticker in batch:
                try:
                    trade = trades[ticker]
                    stamp = dt.datetime.fromisoformat(trade["t"][:19] + "+00:00")
                    quotes[("alpaca_basic_sip", ticker)] = _quote(trade["p"], stamp, "Alpaca IEX")
                except (KeyError, ValueError, TypeError):
                    continue
    for stock in stocks:
        p = stock.get("price_data") or {}
        quote = quotes.get((p.get("provider"), p.get("provider_symbol")))
        if quote and quote["at"][:10] > p.get("latest_date", ""):
            stock["reference_quote"] = quote


def calculate_eodhd_budget_projection(stocks: List[Dict[str, Any]], daily_cap: int = 20) -> Dict[str, Any]:
    enabled = [s for s in stocks if s.get("enabled")]
    via_alpaca = [s for s in enabled if str(s.get("alpaca_symbol", "")).strip() or str(s.get("market", "")).upper() == "US"]
    via_eodhd = [s for s in enabled if s not in via_alpaca]
    eod_only = len(via_eodhd) + 3
    eod_plus_snapshots = (len(via_eodhd) * 2) + 6
    return {
        "enabled_total_stocks": len(enabled),
        "enabled_non_us_stocks": len(via_eodhd),
        "enabled_us_stocks": len(via_alpaca),
        "daily_cap": daily_cap,
        "estimated_units_eod_only_with_3_ideas": eod_only,
        "estimated_units_eod_and_snapshots_with_3_ideas": eod_plus_snapshots,
        "fx_units_saved_via_ecb": 2,
        "fits_eod_only": eod_only <= daily_cap,
        "fits_with_snapshots": eod_plus_snapshots <= daily_cap,
    }


def run_provider_health_checks(
    db: AppDatabase,
    secrets: SecretsStore,
    *,
    only_provider: Optional[str] = None,
    simulate: bool = False,
) -> List[Dict[str, Any]]:
    """Prueft alle konfigurierten Daten- & KI-Anbieter fuer die Betriebsansicht."""
    settings = db.get_settings()
    stocks = db.list_stocks(only_enabled=True)
    sources = db.list_sources(only_enabled=True)
    usage = db.get_today_usage()
    results: List[Dict[str, Any]] = []

    def _want(name: str) -> bool:
        return only_provider is None or only_provider == name

    if _want("ecb_fx"):
        if simulate:
            res = db.save_provider_check(provider="ecb_fx", category="market_data", status="ok", mode="demo", latency_ms=80, units_used=0, summary="Demo: EUR/USD = 1.0907 (0 EODHD-Einheiten).", details={})
        else:
            fx = fetch_ecb_fx()
            res = db.save_provider_check(
                provider="ecb_fx", category="market_data", status="ok" if fx.get("ok") else "error", mode="live",
                latency_ms=int(fx.get("latency_ms", 0)), units_used=0,
                summary=f"{fx.get('source')}: EUR/USD = {fx.get('rates', {}).get('USD', '?')} ({fx.get('date')})" if fx.get("ok") else f"FX Fehler: {fx.get('error')}",
                details=fx,
            )
        results.append(res)

    if _want("google_news_rss"):
        sample = stocks[0] if stocks else {"symbol": "RHM", "gdelt_query": "Rheinmetall", "market": "DE"}
        if simulate:
            res = db.save_provider_check(provider="google_news_rss", category="news_discovery", status="ok", mode="demo", latency_ms=190, units_used=0, summary="Demo: Google News RSS liefert 6 Treffer.", details={})
        else:
            gn = fetch_google_news_rss(f"{sample.get('gdelt_query') or sample['symbol']} (Aktie OR stock)", lang="en" if sample.get("market") == "US" else "de", country="US" if sample.get("market") == "US" else "DE", days=5, max_items=6)
            res = db.save_provider_check(
                provider="google_news_rss", category="news_discovery", status="ok" if gn.get("ok") and gn.get("items") else ("warn" if gn.get("ok") else "error"), mode="live",
                latency_ms=int(gn.get("latency_ms", 0)), units_used=0,
                summary=f"Google News RSS OK ({sample['symbol']}): {len(gn.get('items', []))} Treffer." if gn.get("ok") else f"Fehler: {gn.get('error')}",
                details={"items_count": len(gn.get("items", []))},
            )
        results.append(res)

    if _want("sec_edgar"):
        sample = next((s for s in stocks if s.get("sec_cik")), {"name": "NVIDIA Corp.", "sec_cik": "0001045810", "symbol": "NVDA"})
        if simulate:
            res = db.save_provider_check(provider="sec_edgar", category="news_primary", status="ok", mode="demo", latency_ms=180, units_used=0, summary=f"Demo: SEC EDGAR OK ({sample['symbol']}).", details={})
        else:
            sec = fetch_sec_filings(sample["sec_cik"], sample["name"], user_agent=str(settings.get("sec_user_agent") or USER_AGENT), limit=4, max_age_days=180)
            res = db.save_provider_check(
                provider="sec_edgar", category="news_primary", status="ok" if sec.get("ok") else "error", mode="live",
                latency_ms=int(sec.get("latency_ms", 0)), units_used=0,
                summary=f"SEC EDGAR OK ({sample['symbol']}): {len(sec.get('items', []))} Filings." if sec.get("ok") else f"SEC Fehler: {sec.get('error')}",
                details={"tested_symbol": sample["symbol"]},
            )
        results.append(res)

    if _want("rss_feeds"):
        feed_targets: List[Tuple[str, str]] = [(s["name"], s["url"]) for s in sources]
        for st in stocks:
            if st.get("ir_feed_url"):
                feed_targets.append((f"IR {st['symbol']}", st["ir_feed_url"]))
        if simulate:
            res = db.save_provider_check(provider="rss_feeds", category="news_discovery", status="ok", mode="demo", latency_ms=260, units_used=0, summary=f"Demo: {len(feed_targets)}/{len(feed_targets)} Feeds OK.", details={})
        else:
            ok_n = 0
            total_ms = 0
            for fn, fu in feed_targets:
                r = fetch_rss_feed(fn, fu, max_items=3)
                total_ms += int(r.get("latency_ms", 0))
                if r.get("ok"):
                    ok_n += 1
            status = "ok" if ok_n == len(feed_targets) and feed_targets else ("warn" if ok_n > 0 else "error")
            res = db.save_provider_check(provider="rss_feeds", category="news_discovery", status=status, mode="live", latency_ms=total_ms, units_used=0, summary=f"{ok_n}/{len(feed_targets)} RSS/IR-Feeds erreichbar.", details={})
        results.append(res)

    if _want("alpaca_basic"):
        a_key, a_sec = secrets.get("alpaca_api_key"), secrets.get("alpaca_api_secret")
        sample = next((s for s in stocks if s.get("alpaca_symbol")), {"alpaca_symbol": "SPY"})
        test_sym = str(sample.get("alpaca_symbol") or "SPY").strip().upper()
        if simulate:
            res = db.save_provider_check(provider="alpaca_basic", category="market_data", status="ok", mode="demo", latency_ms=150, units_used=0, summary="Demo: Alpaca SIP OK.", details={})
        elif not a_key or not a_sec:
            res = db.save_provider_check(provider="alpaca_basic", category="market_data", status="skipped", mode="live", latency_ms=0, units_used=0, summary="Alpaca Keys nicht hinterlegt.", details={})
        else:
            alp = fetch_alpaca_bars(test_sym, a_key, a_sec, days=35)
            units = 1
            status = "ok" if alp.get("ok") else "error"
            m = alp.get("metrics") or {}
            summary = (
                f"Alpaca SIP OK ({test_sym}): {m.get('latest_close')} USD ({m.get('latest_date')})"
                if alp.get("ok")
                else f"Alpaca Fehler ({test_sym}): {alp.get('error')}"
            )
            if not alp.get("ok") and test_sym != "SPY":
                fb = fetch_alpaca_bars("SPY", a_key, a_sec, days=35)
                units += 1
                if fb.get("ok"):
                    fm = fb.get("metrics") or {}
                    status = "warn"
                    summary = (
                        f"Alpaca API OK (SPY: {fm.get('latest_close')} USD), aber Symbol {test_sym} lieferte keine Balken "
                        f"— ggf. 'Alle automatisch ergaenzen' ausfuehren."
                    )
                    alp = {**fb, "failed_sample_symbol": test_sym, "failed_sample_error": alp.get("error", "")}
            db.record_usage("alpaca", units=units, requests=units)
            res = db.save_provider_check(
                provider="alpaca_basic", category="market_data", status=status, mode="live",
                latency_ms=int(alp.get("latency_ms", 0)), units_used=units,
                summary=summary,
                details={k: v for k, v in alp.items() if k != "daily_closes"},
            )
        results.append(res)

    if _want("eodhd_free"):
        e_key = secrets.get("eodhd_api_key")
        cap = int(settings.get("eodhd_daily_units_cap", 20))
        used = int(usage.get("eodhd", {}).get("units_used", 0))
        proj = calculate_eodhd_budget_projection(stocks, daily_cap=cap)
        sample = next((s for s in stocks if not s.get("alpaca_symbol") and s.get("eodhd_symbol")), {"eodhd_symbol": "RHM.XETRA"})
        sample_sym = str(sample.get("eodhd_symbol") or "RHM.XETRA").strip()
        if simulate:
            res = db.save_provider_check(provider="eodhd_free", category="market_data", status="ok", mode="demo", latency_ms=200, units_used=0, summary=f"Demo: EODHD Budget {proj['estimated_units_eod_only_with_3_ideas']}/{cap}.", details={"projection": proj})
        elif not e_key:
            res = db.save_provider_check(provider="eodhd_free", category="market_data", status="skipped", mode="live", latency_ms=0, units_used=0, summary=f"Kein EODHD-Key hinterlegt (Plan: {proj['estimated_units_eod_only_with_3_ideas']}/{cap} Einheiten).", details={"projection": proj})
        elif used >= cap and not is_eodhd_cached(sample_sym, days=35):
            res = db.save_provider_check(provider="eodhd_free", category="market_data", status="warn", mode="live", latency_ms=0, units_used=0, summary=f"EODHD Tageslimit erreicht ({used}/{cap}).", details={"projection": proj})
        else:
            eod = fetch_eodhd_eod(sample_sym, e_key, days=35)
            u = int(eod.get("units_used", 0))
            if u:
                db.record_usage("eodhd", units=u, requests=1)
            m = eod.get("metrics") or {}
            cache_tag = ", Tages-Cache (0 Einheiten)" if eod.get("cached") else ""
            res = db.save_provider_check(
                provider="eodhd_free", category="market_data", status="ok" if eod.get("ok") else "error", mode="live",
                latency_ms=int(eod.get("latency_ms", 0)), units_used=u,
                summary=f"EODHD OK ({sample_sym}{cache_tag}): {m.get('latest_close')} ({m.get('latest_date')})" if eod.get("ok") else f"EODHD Fehler ({sample_sym}): {eod.get('error')}",
                details={"projection": proj, "cached": bool(eod.get("cached"))},
            )
        results.append(res)

    if _want("gemini_api"):
        from .llm import ping_gemini_model, resolve_llm_config

        cfg = resolve_llm_config(settings)
        g_key = secrets.get("gemini_api_key")
        model = cfg["gemini_model"]
        if simulate:
            res = db.save_provider_check(provider="gemini_api", category="llm", status="ok", mode="demo", latency_ms=420, units_used=0, summary=f"Demo: {model} OK.", details={"model": model})
        elif not g_key:
            res = db.save_provider_check(provider="gemini_api", category="llm", status="skipped", mode="live", latency_ms=0, units_used=0, summary="Kein Gemini-API-Key hinterlegt.", details={"model": model})
        else:
            ping = ping_gemini_model(g_key, model=model, thinking_level="LOW")
            db.record_usage(
                "gemini",
                units=1,
                requests=1,
                input_tokens=int(ping.get("input_tokens", 0)),
                output_tokens=int(ping.get("output_tokens", 0)),
                thinking_tokens=int(ping.get("thinking_tokens", 0)),
            )
            res = db.save_provider_check(
                provider="gemini_api",
                category="llm",
                status="ok" if ping.get("ok") else "error",
                mode="live",
                latency_ms=int(ping.get("latency_ms", 0)),
                units_used=1,
                summary=(
                    f"{model} OK in {ping['latency_ms']} ms."
                    if ping.get("ok")
                    else f"Gemini Fehler ({model}): {' '.join(str(ping.get('error', '')).split())[:180]}"
                ),
                details={"model": model, "provider": "gemini"},
            )
        results.append(res)

    if _want("nvidia_api"):
        from .llm import ping_nvidia_model, resolve_llm_config

        cfg = resolve_llm_config(settings)
        n_key = secrets.get("nvidia_api_key")
        model = cfg["nvidia_model"]
        base_url = cfg["nvidia_base_url"]
        if simulate:
            res = db.save_provider_check(provider="nvidia_api", category="llm", status="ok", mode="demo", latency_ms=510, units_used=0, summary=f"Demo: {model} OK.", details={"model": model})
        elif not n_key:
            res = db.save_provider_check(provider="nvidia_api", category="llm", status="skipped", mode="live", latency_ms=0, units_used=0, summary="Kein NVIDIA-NIM-API-Key hinterlegt.", details={"model": model})
        else:
            ping = ping_nvidia_model(n_key, model=model, base_url=base_url, thinking_level="LOW")
            db.record_usage(
                "nvidia",
                units=1,
                requests=1,
                input_tokens=int(ping.get("input_tokens", 0)),
                output_tokens=int(ping.get("output_tokens", 0)),
                thinking_tokens=int(ping.get("thinking_tokens", 0)),
            )
            res = db.save_provider_check(
                provider="nvidia_api",
                category="llm",
                status="ok" if ping.get("ok") else "error",
                mode="live",
                latency_ms=int(ping.get("latency_ms", 0)),
                units_used=1,
                summary=(
                    f"{model} OK in {ping['latency_ms']} ms."
                    if ping.get("ok")
                    else f"NVIDIA Fehler ({model}): {' '.join(str(ping.get('error', '')).split())[:180]}"
                ),
                details={"model": model, "provider": "nvidia", "base_url": base_url},
            )
        results.append(res)

    for r in results:
        print(f"[check] {r['provider']}: {r['status']} ({r['latency_ms']} ms)", flush=True)
    return results
