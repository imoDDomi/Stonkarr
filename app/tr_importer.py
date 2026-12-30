"""Sicherer Trade-Republic CSV-Auto-Importer (/import Watch-Ordner + sofortige Loeschung).

Datenschutz-Garantie:
- Verarbeitet die CSV ausschliesslich im Arbeitsspeicher.
- Extrahiert NUR aktive/verkaufte Wertpapiere (ISIN + Name).
- Verwirft sofort Stueckzahlen, Euro-Betraege, Kurse, Steuern, IBANs und Gegenparteien.
- Loescht die CSV-Datei im Watch-Ordner unmittelbar nach dem Einlesen (auch bei Fehlern).
"""

from __future__ import annotations

import csv
import io
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import IMPORT_DIR
from .resolver import (
    KNOWN_ISIN_TO_KEY,
    KNOWN_NAME_TO_KEY,
    _normalize_company_name,
    enrich_all_stocks,
    resolve_stock_metadata,
)
from .secrets_store import SecretsStore
from .storage import AppDatabase

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MiB Schutzgrenze
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{10}$")
IGNORED_SUFFIXES = (".tmp", ".part", ".crdownload", ".swp", ".lock")


def _parse_float(raw: str) -> Optional[float]:
    val = (raw or "").strip().replace(" ", "")
    if not val:
        return None
    # Unterstuetzt sowohl 4.6932 (en) als auch 4,6932 (de)
    if "," in val and "." not in val:
        val = val.replace(",", ".")
    elif "," in val and "." in val:
        # z. B. 1.234,56 vs 1,234.56
        if val.rfind(",") > val.rfind("."):
            val = val.replace(".", "").replace(",", ".")
        else:
            val = val.replace(",", "")
    try:
        return float(val)
    except ValueError:
        return None


def _read_csv_rows(raw_text: str) -> List[Dict[str, str]]:
    """Liest sowohl Standard-TR-CSVs als auch komplett in Anfuehrungszeichen gewrappte Excel/TR-Exports."""
    text = (raw_text or "").lstrip("\ufeff").strip()
    if not text:
        raise ValueError("CSV-Datei ist leer.")

    # Schritt 1: Pruefen, ob jede Zeile als einzelnes gequotetes Feld vorliegt (z. B. '"datetime,""date"",..."')
    first_pass_rows = list(csv.reader(io.StringIO(text)))
    non_empty = [r for r in first_pass_rows if any(c.strip() for c in r)]
    if not non_empty:
        raise ValueError("CSV-Datei enthaelt keine Datenzeilen.")

    if len(non_empty[0]) == 1 and ("," in non_empty[0][0] or ";" in non_empty[0][0]):
        unwrapped_lines = [r[0] for r in non_empty if r]
        text = "\n".join(unwrapped_lines)
        first_line = unwrapped_lines[0]
        delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
        rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    else:
        first_line = text.splitlines()[0]
        delimiter = ";" if (len(non_empty[0]) == 1 and ";" in first_line) else ","
        rows = non_empty if delimiter == "," else list(csv.reader(io.StringIO(text), delimiter=delimiter))

    if len(rows) < 2:
        raise ValueError("CSV enthaelt nur eine Kopfzeile ohne Buchungen.")

    headers = [h.strip().strip('"').lower() for h in rows[0]]
    result: List[Dict[str, str]] = []
    for raw_row in rows[1:]:
        if not any(c.strip() for c in raw_row):
            continue
        item: Dict[str, str] = {}
        for idx, col in enumerate(headers):
            if col:
                item[col] = raw_row[idx].strip() if idx < len(raw_row) else ""
        result.append(item)
    return result


def parse_trade_republic_csv(csv_text: str, *, include_funds: bool = False) -> Dict[str, Any]:
    """
    Analysiert einen offiziellen Trade-Republic Transaktionsexport im Arbeitsspeicher.
    Gibt AUSSCHLIESSLICH datensparsame ISIN-/Namenslisten zurueck (keine Stueckzahlen, keine Euro-Betraege, keine IBANs).
    """
    rows = _read_csv_rows(csv_text)
    sample_cols = set(rows[0].keys())
    if not ({"category", "type"} <= sample_cols or {"symbol", "type"} <= sample_cols or {"isin", "type"} <= sample_cols):
        raise ValueError("Unbekanntes CSV-Format: Erwartete Trade-Republic-Spalten (category/type/symbol) fehlen.")

    # Chronologisch sortieren, damit Kaeufe/Verkaeufe/Dividenden in richtiger Reihenfolge ausgewertet werden
    rows.sort(key=lambda r: (r.get("datetime") or r.get("date") or ""))

    tracked: Dict[str, Dict[str, Any]] = {}
    ignored_funds: set = set()

    for row in rows:
        category = (row.get("category") or "").strip().upper()
        tx_type = (row.get("type") or "").strip().upper()
        asset_class = (row.get("asset_class") or "").strip().upper()
        name = (row.get("name") or "").strip()
        raw_sym = (row.get("isin") or row.get("symbol") or "").strip().upper()
        dt_key = (row.get("datetime") or row.get("date") or "").strip()
        shares = _parse_float(row.get("shares") or row.get("quantity") or "")

        # Nur echte Wertpapier-Zeilen mit ISIN/Symbol betrachten (niemals Ueberweisungen, Zinsen, IBANs)
        if not raw_sym or not name:
            continue
        if category == "CASH" and tx_type != "DIVIDEND":
            continue
        if asset_class in ("CASH", "CURRENCY", "CRYPTO"):
            continue
        if asset_class in ("FUND", "ETF") and not include_funds:
            ignored_funds.add(raw_sym)
            continue
        if asset_class and asset_class not in ("STOCK", "EQUITY", "ADR", "FUND", "ETF"):
            continue
        # Falls asset_class leer ist, nur akzeptieren wenn es wie eine ISIN aussieht und Trading/Dividend ist
        if not asset_class and not ISIN_RE.match(raw_sym):
            continue

        entry = tracked.setdefault(
            raw_sym,
            {
                "isin": raw_sym if ISIN_RE.match(raw_sym) else "",
                "raw_symbol": raw_sym,
                "name": name,
                "asset_class": asset_class or "STOCK",
                "net_shares": 0.0,
                "has_buy": False,
                "has_sell": False,
                "last_sell_dt": "",
                "last_dividend_dt": "",
            },
        )
        # Aktuelleren/klareren Namen bevorzugen
        if name:
            entry["name"] = name

        if category == "TRADING" or tx_type in ("BUY", "SELL", "SAVINGS_PLAN", "TRADE_BUY", "TRADE_SELL"):
            if shares is None:
                continue
            if "SELL" in tx_type:
                delta = -abs(shares)
                entry["has_sell"] = True
                entry["last_sell_dt"] = max(entry["last_sell_dt"], dt_key)
            else:
                delta = abs(shares)
                entry["has_buy"] = True
            entry["net_shares"] += delta
        elif tx_type == "DIVIDEND" and (shares is None or shares > 0):
            # Eine Dividende bestaetigt aktiven Bestand (auch bei Teilzeitraum-CSVs ohne frueheren Kauf!)
            entry["last_dividend_dt"] = max(entry["last_dividend_dt"], dt_key)

    active_holdings: List[Dict[str, str]] = []
    sold_holdings: List[Dict[str, str]] = []

    for key, info in sorted(tracked.items()):
        net = float(info["net_shares"])
        div_proves_active = bool(info["last_dividend_dt"]) and (
            not info["last_sell_dt"] or info["last_dividend_dt"] > info["last_sell_dt"]
        )
        is_active = (net > 1e-6) or (div_proves_active and net >= -1e-6)

        # Strikt datensparsame Ausgabe: KEINE Stueckzahlen, KEINE Betraege!
        clean_item = {
            "isin": info["isin"],
            "raw_symbol": info["raw_symbol"],
            "name": info["name"],
            "asset_class": info["asset_class"],
        }
        if is_active:
            active_holdings.append(clean_item)
        elif info["has_sell"]:
            sold_holdings.append(clean_item)

    return {
        "rows_scanned": len(rows),
        "active_holdings": active_holdings,
        "sold_holdings": sold_holdings,
        "ignored_funds_count": len(ignored_funds),
    }


def _find_matching_existing_stock(
    existing_stocks: List[Dict[str, Any]],
    *,
    isin: str,
    name: str,
    resolved_symbol: str,
) -> Optional[Dict[str, Any]]:
    clean_isin = (isin or "").strip().upper()
    clean_sym = (resolved_symbol or "").strip().upper()
    norm_name = _normalize_company_name(name)

    # 1. Exakter ISIN-Treffer
    if clean_isin:
        for st in existing_stocks:
            if str(st.get("isin", "")).strip().upper() == clean_isin:
                return st

    # 2. Exakter Symbol- oder Alpaca-Treffer
    if clean_sym:
        for st in existing_stocks:
            if str(st.get("symbol", "")).strip().upper() == clean_sym:
                return st
            if str(st.get("alpaca_symbol", "")).strip().upper() == clean_sym:
                return st

    # 3. Normalisierter Firmenname
    if len(norm_name) >= 3:
        for st in existing_stocks:
            st_norm = _normalize_company_name(str(st.get("name", "")))
            if st_norm and (st_norm == norm_name or st_norm.startswith(norm_name + " ") or norm_name.startswith(st_norm + " ")):
                return st
    return None


def _derive_symbol_for_item(item: Dict[str, str]) -> str:
    isin = item.get("isin", "").upper()
    if isin in KNOWN_ISIN_TO_KEY:
        return KNOWN_ISIN_TO_KEY[isin]
    norm = _normalize_company_name(item.get("name", ""))
    for phrase, mapped in KNOWN_NAME_TO_KEY.items():
        if norm == phrase or norm.startswith(phrase + " ") or phrase in norm.split():
            return mapped
    return isin or item.get("raw_symbol", "")


def apply_tr_import(
    db: AppDatabase,
    secrets: SecretsStore,
    csv_text: str,
    *,
    source_label: str = "CSV-Import",
    allow_network: bool = True,
) -> Dict[str, Any]:
    """Parst eine Trade-Republic-CSV, aktualisiert die lokale Aktienliste und protokolliert datensparsam."""
    settings = db.get_settings()
    include_funds = bool(settings.get("tr_import_include_funds", False))
    disable_sold = bool(settings.get("tr_import_disable_sold", True))
    ua = str(settings.get("sec_user_agent") or "")

    try:
        parsed = parse_trade_republic_csv(csv_text, include_funds=include_funds)
    except Exception as exc:
        event = db.record_import_event(
            source_label=source_label,
            status="error",
            summary="CSV-Import fehlgeschlagen.",
            error_message=str(exc),
        )
        return {"ok": False, "error": str(exc), "event": event}

    existing = db.list_stocks()
    added_syms: List[str] = []
    updated_syms: List[str] = []
    disabled_syms: List[str] = []

    for item in parsed["active_holdings"]:
        cand_sym = _derive_symbol_for_item(item)
        match = _find_matching_existing_stock(
            existing,
            isin=item["isin"],
            name=item["name"],
            resolved_symbol=cand_sym,
        )
        if match is not None:
            needs_update = (
                (item["isin"] and not str(match.get("isin", "")).strip())
                or not bool(match.get("enabled"))
                or not bool(match.get("is_portfolio_holding"))
            )
            if needs_update:
                updated_payload = dict(match)
                if item["isin"] and not str(updated_payload.get("isin", "")).strip():
                    updated_payload["isin"] = item["isin"]
                updated_payload["enabled"] = True
                updated_payload["is_portfolio_holding"] = True
                saved = db.update_stock(int(match["id"]), updated_payload)
                match.update(saved)
                updated_syms.append(saved["symbol"])
        else:
            enriched = resolve_stock_metadata(
                {
                    "symbol": cand_sym,
                    "name": item["name"],
                    "isin": item["isin"],
                    "is_portfolio_holding": True,
                    "enabled": True,
                },
                secrets=secrets,
                allow_network=allow_network,
                force_refresh=False,
                user_agent=ua,
            )
            enriched.pop("_resolution_source", None)
            saved = db.upsert_stock(enriched)
            existing.append(saved)
            added_syms.append(saved["symbol"])

    if disable_sold:
        for item in parsed["sold_holdings"]:
            cand_sym = _derive_symbol_for_item(item)
            match = _find_matching_existing_stock(
                existing,
                isin=item["isin"],
                name=item["name"],
                resolved_symbol=cand_sym,
            )
            if match is not None and bool(match.get("enabled")):
                db.toggle_stock(int(match["id"]), False)
                match["enabled"] = False
                disabled_syms.append(match["symbol"])

    # Direkt nach CSV-Import 'Alle automatisch ergaenzen' ausfuehren, damit neue & bestehende Aktien sofort vollstaendig sind
    enriched_count = 0
    if added_syms or updated_syms or parsed["active_holdings"]:
        enriched_list = enrich_all_stocks(db, secrets, allow_network=allow_network)
        enriched_count = len(enriched_list)

    active_all = [
        _derive_symbol_for_item(i) for i in parsed["active_holdings"]
    ]
    summary_parts = [
        f"{len(added_syms)} neu",
        f"{len(updated_syms)} aktualisiert",
        f"{len(disabled_syms)} verkauft/deaktiviert",
    ]
    if enriched_count > 0:
        summary_parts.append(f"{enriched_count} automatisch ergaenzt")
    if parsed["ignored_funds_count"] > 0:
        summary_parts.append(f"{parsed['ignored_funds_count']} ETF(s) ignoriert")
    summary = "Trade-Republic-Import: " + ", ".join(summary_parts) + "."

    event = db.record_import_event(
        source_label=source_label,
        status="ok",
        added_count=len(added_syms),
        updated_count=len(updated_syms),
        disabled_count=len(disabled_syms),
        ignored_funds_count=int(parsed["ignored_funds_count"]),
        active_symbols=sorted(set(added_syms + updated_syms + active_all)),
        sold_symbols=sorted(set(disabled_syms)),
        summary=summary,
    )
    return {
        "ok": True,
        "added": added_syms,
        "updated": updated_syms,
        "disabled": disabled_syms,
        "enriched_count": enriched_count,
        "ignored_funds_count": int(parsed["ignored_funds_count"]),
        "summary": summary,
        "event": event,
    }


def scan_import_directory(
    db: AppDatabase,
    secrets: SecretsStore,
    import_dir: Path = IMPORT_DIR,
    *,
    allow_network: bool = True,
    min_file_age_seconds: float = 1.0,
) -> List[Dict[str, Any]]:
    """
    Prueft den gemappten /import-Ordner auf neue CSV-Dateien, importiert sie und
    LOESCHT jede gefundene CSV unmittelbar danach spurlos vom Datentraeger.
    """
    try:
        import_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return []

    if not import_dir.exists() or not import_dir.is_dir():
        return []

    now = time.time()
    candidates: List[Path] = []
    for entry in sorted(import_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_file():
            continue
        name_low = entry.name.lower()
        if entry.name.startswith(".") or name_low.endswith(IGNORED_SUFFIXES):
            continue
        if not name_low.endswith(".csv"):
            continue
        try:
            st = entry.stat()
            if min_file_age_seconds > 0 and (now - st.st_mtime) < min_file_age_seconds:
                continue
        except OSError:
            continue
        candidates.append(entry)

    results: List[Dict[str, Any]] = []
    for csv_path in candidates:
        res: Dict[str, Any]
        try:
            if csv_path.is_symlink():
                raise ValueError("CSV symlinks are not supported.")
            size = csv_path.stat().st_size
            if size > MAX_CSV_BYTES:
                raise ValueError(f"CSV ueberschreitet das Sicherheitslimit von {MAX_CSV_BYTES // (1024 * 1024)} MiB.")
            raw_bytes = csv_path.read_bytes()
            try:
                text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw_bytes.decode("latin-1", errors="replace")
            res = apply_tr_import(
                db,
                secrets,
                text,
                source_label=f"Watch-Ordner ({csv_path.name})",
                allow_network=allow_network,
            )
        except Exception as exc:
            event = db.record_import_event(
                source_label=f"Watch-Ordner ({csv_path.name})",
                status="error",
                summary="CSV konnte nicht gelesen werden (Datei wurde sicherheitshalber geloescht).",
                error_message=str(exc),
            )
            res = {"ok": False, "error": str(exc), "event": event}
        finally:
            # Sicherheitsgarantie: Die gesamte CSV wird sofort nach Verarbeitung restlos geloescht!
            try:
                csv_path.unlink()
            except OSError:
                pass
        results.append(res)
    return results
