"""Belegpaket-Builder mit Deduplizierung, PR-vs-Risiko-Quoten, Google News RSS und Datenschutzpruefung."""

from __future__ import annotations

import hashlib
import re
import urllib.parse
from typing import Any, Dict, List, Set, Tuple

from .config import USER_AGENT
from .providers import (
    fetch_alpaca_bars,
    fetch_ecb_fx,
    fetch_eodhd_eod,
    fetch_eu_ted_notices,
    fetch_gdelt_news,
    fetch_google_news_rss,
    fetch_rss_feed,
    fetch_sec_filings,
    is_eodhd_cached,
)
from .secrets_store import SecretsStore
from .storage import AppDatabase, utc_now_iso

FORBIDDEN_PRIVATE_KEYS = {
    "quantity",
    "shares",
    "buy_in",
    "buy_in_eur",
    "account_value",
    "account_balance",
    "depot_weight",
    "depot_value",
    "pin",
    "api_key",
    "api_secret",
    "bot_token",
}

CONSUMER_NOISE_KEYWORDS = (
    "nebenkostenabrechnung",
    "weihnachten",
    "bahnfahren",
    "silvester",
    "urlaubs",
    "sommerzeit",
    "winterzeit",
    "rezept",
    "fußball",
    "bundesliga",
    "fake-shop",
    "verbraucherzentrale",
)


def normalize_url(url: str) -> str:
    parsed = urllib.parse.urlparse((url or "").strip())
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    filtered = [(k, v) for k, v in query_pairs if not k.lower().startswith(("utm_", "fbclid", "gclid", "mc_", "ref"))]
    clean_query = urllib.parse.urlencode(sorted(filtered))
    return urllib.parse.urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower().replace("www.", "", 1), parsed.path.rstrip("/"), "", clean_query, "")
    )


def title_fingerprint(title: str) -> str:
    tokens = re.findall(r"[a-z0-9äöüß]{3,}", (title or "").lower())
    stop = {"und", "der", "die", "das", "mit", "fuer", "von", "the", "and", "for", "with", "from", "nach", "ueber"}
    core = [t for t in tokens if t not in stop][:10]
    raw = " ".join(core)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12] if raw else ""


def deduplicate_items(items: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    seen_urls: Set[str] = set()
    seen_titles: Dict[str, Dict[str, Any]] = {}
    unique: List[Dict[str, Any]] = []
    collapsed = 0
    for item in items:
        norm_url = normalize_url(item.get("url", ""))
        fp = title_fingerprint(item.get("title", ""))
        if norm_url and norm_url in seen_urls:
            collapsed += 1
            continue
        if fp and fp in seen_titles:
            seen_titles[fp]["duplicate_sources_count"] = int(seen_titles[fp].get("duplicate_sources_count", 1)) + 1
            collapsed += 1
            continue
        copy_item = dict(item)
        copy_item["duplicate_sources_count"] = 1
        if norm_url:
            seen_urls.add(norm_url)
        if fp:
            seen_titles[fp] = copy_item
        unique.append(copy_item)
    return unique, collapsed


def assert_no_private_leak(payload: Any, secrets: SecretsStore) -> List[str]:
    violations: List[str] = []
    secret_values = secrets.all_secret_values()

    def _walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() in FORBIDDEN_PRIVATE_KEYS:
                    violations.append(f"Verbotenes Feld: {path}.{k}")
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for idx, v in enumerate(obj):
                _walk(v, f"{path}[{idx}]")
        elif isinstance(obj, str):
            for sec in secret_values:
                if sec in obj:
                    violations.append(f"Geheimnis gefunden bei {path}")

    _walk(payload, "root")
    return violations


def _is_consumer_noise(item: Dict[str, Any]) -> bool:
    blob = f"{item.get('title', '')} {item.get('snippet', '')}".lower()
    return any(kw in blob for kw in CONSUMER_NOISE_KEYWORDS)


def select_balanced_macro(items: List[Dict[str, Any]], *, max_total: int = 10, max_per_source: int = 2) -> List[Dict[str, Any]]:
    by_source: Dict[str, List[Dict[str, Any]]] = {}
    source_order: List[str] = []
    for item in items:
        src = str(item.get("source_name") or "unknown")
        if src not in by_source:
            by_source[src] = []
            source_order.append(src)
        by_source[src].append(item)

    for src in source_order:
        by_source[src].sort(key=lambda x: (1 if _is_consumer_noise(x) else 0, 1 if x.get("likely_paywall") else 0))

    selected: List[Dict[str, Any]] = []
    for slot_idx in range(max_per_source):
        for src in source_order:
            if len(selected) >= max_total:
                return selected
            bucket = by_source[src]
            if slot_idx < len(bucket) and (not _is_consumer_noise(bucket[slot_idx]) or len(source_order) == 1):
                selected.append(bucket[slot_idx])
    return selected[:max_total]


def select_balanced_stock_evidence(
    items: List[Dict[str, Any]],
    *,
    max_total: int = 5,
    max_company_ir: int = 2,
    max_sec: int = 1,
) -> List[Dict[str, Any]]:
    """Verhindert, dass Firmen-PR (company_ir) unabhaengige externe Risiko-News verdraengt."""
    sec_items = [x for x in items if x.get("source_type") == "sec_edgar"]
    ir_items = [x for x in items if x.get("source_type") == "company_ir"]
    ext_items = [x for x in items if x.get("source_type") not in ("sec_edgar", "company_ir")]

    ext_prio = {"rss": 0, "eu_ted": 1, "google_news_rss": 2, "gdelt": 3}
    ext_items.sort(
        key=lambda x: (
            ext_prio.get(str(x.get("source_type", "gdelt")), 5),
            1 if x.get("low_quality_seo") else 0,
            1 if x.get("likely_paywall") else 0,
            1 if x.get("headline_only") else 0,
        )
    )

    selected: List[Dict[str, Any]] = []
    selected.extend(sec_items[:max_sec])

    ext_reserved = max(2, max_total - max_company_ir - len(selected))
    taken_ext = ext_items[:ext_reserved]
    selected.extend(taken_ext)
    remaining_ext = ext_items[len(taken_ext):]

    remaining_slots = max(0, max_total - len(selected))
    selected.extend(ir_items[: min(max_company_ir, remaining_slots)])

    remaining_slots = max(0, max_total - len(selected))
    if remaining_slots > 0 and remaining_ext:
        selected.extend(remaining_ext[:remaining_slots])
    return selected[:max_total]


def build_live_evidence_packet(db: AppDatabase, secrets: SecretsStore) -> Dict[str, Any]:
    settings = db.get_settings()
    stocks = db.list_stocks(only_enabled=True)
    sources = db.list_sources(only_enabled=True)
    max_per_stock = int(settings.get("max_evidence_per_stock", 5))
    sec_ua = str(settings.get("sec_user_agent") or USER_AGENT)
    eodhd_cap = int(settings.get("eodhd_daily_units_cap", 20))

    source_health: List[Dict[str, Any]] = []
    raw_macro_news: List[Dict[str, Any]] = []

    fx = fetch_ecb_fx()
    source_health.append({"source": "Frankfurter/EZB FX", "ok": bool(fx.get("ok")), "error": fx.get("error", "")})

    a_key = secrets.get("alpaca_api_key")
    a_sec = secrets.get("alpaca_api_secret")
    e_key = secrets.get("eodhd_api_key")

    benchmarks: Dict[str, Any] = {}
    if a_key and a_sec:
        for bench in ("SPY", "QQQ", "ITA"):
            b_res = fetch_alpaca_bars(bench, a_key, a_sec, days=35)
            db.record_usage("alpaca", units=1, requests=1)
            if b_res.get("ok"):
                benchmarks[bench] = b_res["metrics"]

    macro_snapshot: Dict[str, Any] = {
        "captured_at": utc_now_iso(),
        "eur_fx": fx.get("rates", {}) if fx.get("ok") else {},
        "eur_fx_date": fx.get("date", "") if fx.get("ok") else "",
        "us_benchmarks": benchmarks,
        "note": "US-Benchmarks via Alpaca SIP (15+ Min verzoegert)." if benchmarks else "Keine US-Benchmarks geladen.",
    }

    for src in sources:
        r = fetch_rss_feed(src["name"], src["url"], max_items=8)
        source_health.append({"source": src["name"], "ok": bool(r.get("ok")), "items_count": len(r.get("items", [])), "error": r.get("error", "")})
        for item in r.get("items", []):
            item["category"] = src.get("category", "general")
            raw_macro_news.append(item)

    ted = fetch_eu_ted_notices("defence", days_back=10, limit=3)
    source_health.append({"source": "EU TED v3", "ok": bool(ted.get("ok")), "items_count": len(ted.get("items", [])), "error": ted.get("error", "")})
    for item in ted.get("items", []):
        item["category"] = "eu_procurement"
        raw_macro_news.append(item)

    dedup_macro, macro_dups = deduplicate_items(raw_macro_news)

    evidence_items: List[Dict[str, Any]] = []
    stock_packages: List[Dict[str, Any]] = []
    ev_counter = 1
    total_dups = macro_dups

    def _assign_id(item: Dict[str, Any], related_symbol: str) -> Dict[str, Any]:
        nonlocal ev_counter
        entry = dict(item)
        entry["evidence_id"] = f"EV-{ev_counter:03d}"
        entry["related_symbol"] = related_symbol
        ev_counter += 1
        evidence_items.append(entry)
        return entry

    macro_evidence_ids: List[str] = []
    for item in select_balanced_macro(dedup_macro, max_total=10, max_per_source=2):
        assigned = _assign_id(item, "MACRO")
        macro_evidence_ids.append(assigned["evidence_id"])

    usage_today = db.get_today_usage()
    eodhd_used = int(usage_today.get("eodhd", {}).get("units_used", 0))

    for st in stocks:
        sym = st["symbol"]
        stock_raw_news: List[Dict[str, Any]] = []
        stock_price: Dict[str, Any] = {"status": "missing", "reason": "Kein passender Kursanbieter konfiguriert."}

        if st.get("alpaca_symbol") and a_key and a_sec:
            p = fetch_alpaca_bars(st["alpaca_symbol"], a_key, a_sec, days=35)
            db.record_usage("alpaca", units=1, requests=1)
            if p.get("ok"):
                stock_price = {"status": "ok", "provider": "alpaca_basic_sip", "feed": "sip (15+ Min verzoegert)", "currency": "USD", **p["metrics"]}
            else:
                stock_price = {"status": "error", "reason": p.get("error", "Alpaca Fehler")}
        elif st.get("eodhd_symbol") and e_key:
            if is_eodhd_cached(st["eodhd_symbol"], days=35) or eodhd_used < eodhd_cap:
                p = fetch_eodhd_eod(st["eodhd_symbol"], e_key, days=35)
                u = int(p.get("units_used", 0))
                if u:
                    eodhd_used += u
                    db.record_usage("eodhd", units=u, requests=1)
                if p.get("ok"):
                    stock_price = {"status": "ok", "provider": "eodhd_free", "feed": "EOD (Tagesende)", "currency": st.get("currency", "EUR"), **p["metrics"]}
                else:
                    stock_price = {"status": "error", "reason": p.get("error", "EODHD Fehler")}
            else:
                stock_price = {"status": "budget_capped", "reason": f"EODHD Tageslimit ({eodhd_used}/{eodhd_cap}) erreicht (T13)."}

        if st.get("sec_cik"):
            sec = fetch_sec_filings(st["sec_cik"], st["name"], user_agent=sec_ua, limit=2, max_age_days=14)
            source_health.append({"source": f"SEC EDGAR ({sym})", "ok": bool(sec.get("ok")), "items_count": len(sec.get("items", [])), "error": sec.get("error", "")})
            stock_raw_news.extend(sec.get("items", []))

        if st.get("ir_feed_url"):
            ir = fetch_rss_feed(f"IR {sym}", st["ir_feed_url"], max_items=4)
            source_health.append({"source": f"IR-Feed ({sym})", "ok": bool(ir.get("ok")), "items_count": len(ir.get("items", [])), "error": ir.get("error", "")})
            for ir_item in ir.get("items", []):
                tagged = dict(ir_item)
                tagged["source_type"] = "company_ir"
                stock_raw_news.append(tagged)

        news_term = str(st.get("gdelt_query") or st["name"].split()[0]).strip()
        if news_term:
            term_q = news_term if news_term.startswith('"') else (f'"{news_term}"' if " " in news_term else news_term)
            is_us = str(st.get("market", "")).upper() == "US"
            gn_queries = (
                [(f"{term_q} (stock OR earnings OR guidance OR shares)", "en", "US")]
                if is_us
                else [
                    (f"{term_q} (Aktie OR Zahlen OR Prognose OR Auftrag OR Umsatz)", "de", "DE"),
                    (f"{term_q} (stock OR earnings OR sales OR demand)", "en", "US"),
                ]
            )
            gn_total = 0
            gn_errors: List[str] = []
            for gq, glang, gcountry in gn_queries:
                gn = fetch_google_news_rss(gq, lang=glang, country=gcountry, days=5, max_items=4)
                if gn.get("ok"):
                    gn_items = gn.get("items", [])
                    gn_total += len(gn_items)
                    stock_raw_news.extend(gn_items)
                else:
                    gn_errors.append(str(gn.get("error", "")))
            source_health.append(
                {
                    "source": f"Google News RSS ({sym})",
                    "ok": gn_total > 0 or not gn_errors,
                    "items_count": gn_total,
                    "error": "; ".join(gn_errors) if gn_errors and gn_total == 0 else "",
                }
            )

        q_clean = str(st.get("gdelt_query") or "").replace('"', "").strip().lower()
        keywords = {kw for kw in (sym.lower(), st["name"].split()[0].lower(), q_clean) if len(kw) >= 3}
        for m_item in dedup_macro:
            blob = f"{m_item.get('title', '')} {m_item.get('snippet', '')}".lower()
            if any(kw in blob for kw in keywords):
                stock_raw_news.append(m_item)

        ext_so_far = [x for x in stock_raw_news if x.get("source_type") not in ("sec_edgar", "company_ir")]
        if len(ext_so_far) < 2:
            gd = fetch_gdelt_news(news_term or st["name"].split()[0], timespan="5d", max_records=5, filter_de_en=True)
            source_health.append({"source": f"GDELT Fallback ({sym})", "ok": bool(gd.get("ok")), "items_count": len(gd.get("items", [])), "error": gd.get("error", "")})
            stock_raw_news.extend(gd.get("items", []))

        dedup_stock, s_dups = deduplicate_items(stock_raw_news)
        total_dups += s_dups
        selected_stock_ev = select_balanced_stock_evidence(dedup_stock, max_total=max_per_stock, max_company_ir=2, max_sec=1)
        ev_ids = [_assign_id(item, sym)["evidence_id"] for item in selected_stock_ev]

        stock_packages.append(
            {
                "symbol": sym,
                "name": st["name"],
                "isin": st.get("isin", ""),
                "market": st.get("market", ""),
                "currency": st.get("currency", ""),
                "sector": st.get("sector", ""),
                "is_portfolio_holding": bool(st.get("is_portfolio_holding", 1)),
                "fundamental_anchor": {
                    "market_cap_note": st.get("market_cap_note", ""),
                    "revenue_note": st.get("revenue_note", ""),
                    "business_summary": st.get("business_summary", ""),
                    "next_earnings_date": st.get("next_earnings_date", "") or "unbekannt",
                },
                "price_data": stock_price,
                "evidence_ids": ev_ids,
            }
        )

    paywall_count = sum(1 for e in evidence_items if e.get("likely_paywall"))
    headline_only_count = sum(1 for e in evidence_items if e.get("headline_only"))
    failed_sources = [s for s in source_health if not s.get("ok")]

    return {
        "generated_at": utc_now_iso(),
        "mode": "live",
        "macro": macro_snapshot,
        "macro_evidence_ids": macro_evidence_ids,
        "stocks": stock_packages,
        "evidence": evidence_items,
        "diagnostics": {
            "total_evidence": len(evidence_items),
            "duplicates_collapsed": total_dups,
            "paywall_count": paywall_count,
            "paywall_ratio": round(paywall_count / len(evidence_items), 3) if evidence_items else 0.0,
            "headline_only_count": headline_only_count,
            "headline_only_ratio": round(headline_only_count / len(evidence_items), 3) if evidence_items else 0.0,
            "sources_total": len(source_health),
            "sources_failed_count": len(failed_sources),
            "failed_sources": failed_sources,
        },
    }


def build_demo_evidence_packet(db: AppDatabase) -> Dict[str, Any]:
    """Synthetisches Belegpaket fuer lokalen Demo- & CI-Betrieb ohne externe Keys."""
    stocks = db.list_stocks(only_enabled=True)
    now = utc_now_iso()

    macro = {
        "captured_at": now,
        "eur_fx": {"USD": 1.0907, "CHF": 0.9193, "GBP": 0.8354},
        "eur_fx_date": "2026-12-03",
        "us_benchmarks": {
            "SPY": {"latest_close": 739.69, "return_1d_pct": 0.92, "return_5d_pct": 2.41, "return_20d_pct": -1.65},
            "QQQ": {"latest_close": 670.45, "return_1d_pct": 1.87, "return_5d_pct": 2.98, "return_20d_pct": -1.56},
            "ITA": {"latest_close": 72.22, "return_1d_pct": 1.45, "return_5d_pct": 5.46, "return_20d_pct": 0.92},
        },
        "note": "Synthetische Demo-Daten (keine echten aktuellen Empfehlungen).",
    }

    evidence: List[Dict[str, Any]] = [
        {
            "evidence_id": "EV-001",
            "related_symbol": "MACRO",
            "source_name": "Federal Reserve (Demo)",
            "source_type": "rss",
            "title": "Fed bestaetigt datenabhaengigen Zinspfad ohne kurzfristige Ueberraschung",
            "url": "https://www.federalreserve.gov/demo",
            "domain": "federalreserve.gov",
            "published_at": now,
            "retrieved_at": now,
            "snippet": "Stabiles Zinsumfeld entlastet zinssensitive Wachstumswerte moderat.",
            "headline_only": False,
            "likely_paywall": False,
            "duplicate_sources_count": 1,
        },
        {
            "evidence_id": "EV-002",
            "related_symbol": "MACRO",
            "source_name": "Hartpunkt (Demo)",
            "source_type": "rss",
            "title": "EU-Beschaffungsprogramm fuer Luftverteidigung und Sensorik konkretisiert",
            "url": "https://www.hartpunkt.de/demo",
            "domain": "hartpunkt.de",
            "published_at": now,
            "retrieved_at": now,
            "snippet": "Haushaltsausschuss gibt erste Tranche frei; verbindliche Einzelabrufe folgen.",
            "headline_only": False,
            "likely_paywall": False,
            "duplicate_sources_count": 2,
        },
    ]

    ev_counter = 3
    stock_packages: List[Dict[str, Any]] = []
    for idx, st in enumerate(stocks):
        sym = st["symbol"]
        ev_id = f"EV-{ev_counter:03d}"
        ev_counter += 1
        evidence.append(
            {
                "evidence_id": ev_id,
                "related_symbol": sym,
                "source_name": "Demo-Primaerquelle",
                "source_type": "rss",
                "title": f"{st['name']}: Operatives Update fuer das laufende Quartal (Demo)",
                "url": f"https://example.org/demo/{sym.lower()}",
                "domain": "example.org",
                "published_at": now,
                "retrieved_at": now,
                "snippet": f"Synthetischer Demo-Beleg fuer {st['name']} zur Pruefung von UI, Validierung und Push-Zustellung.",
                "headline_only": False,
                "likely_paywall": False,
                "duplicate_sources_count": 1,
            }
        )
        stock_packages.append(
            {
                "symbol": sym,
                "name": st["name"],
                "isin": st.get("isin", ""),
                "market": st.get("market", ""),
                "currency": st.get("currency", "EUR"),
                "sector": st.get("sector", ""),
                "is_portfolio_holding": bool(st.get("is_portfolio_holding", 1)),
                "fundamental_anchor": {
                    "market_cap_note": st.get("market_cap_note", ""),
                    "revenue_note": st.get("revenue_note", ""),
                    "business_summary": st.get("business_summary", ""),
                    "next_earnings_date": st.get("next_earnings_date", "") or "unbekannt",
                },
                "price_data": {
                    "status": "ok",
                    "provider": "demo_feed",
                    "feed": "Demo EOD",
                    "currency": st.get("currency", "EUR"),
                    "latest_close": round(100.0 + idx * 35.5, 2),
                    "latest_date": "2026-12-03",
                    "return_1d_pct": round(0.8 - idx * 0.4, 2),
                    "return_5d_pct": round(2.1 - idx * 1.3, 2),
                    "return_20d_pct": round(-4.5 + idx * 2.2, 2),
                    "volatility_ann_pct": 34.0,
                },
                "evidence_ids": [ev_id],
            }
        )

    return {
        "generated_at": now,
        "mode": "demo",
        "macro": macro,
        "macro_evidence_ids": ["EV-001", "EV-002"],
        "stocks": stock_packages,
        "evidence": evidence,
        "diagnostics": {
            "total_evidence": len(evidence),
            "duplicates_collapsed": 2,
            "paywall_count": 0,
            "paywall_ratio": 0.0,
            "headline_only_count": 0,
            "headline_only_ratio": 0.0,
            "sources_total": 5,
            "sources_failed_count": 0,
            "failed_sources": [],
        },
    }
