"""Deterministische lokale Validierung, 1-10 Belegstaerke und Prioritaetsregeln."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set

RULE_VERSION = "app-rules-v2"


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _clamp_0_2(value: Any) -> int:
    try:
        return max(0, min(2, int(value)))
    except Exception:
        return 0


def _jaccard_similarity(text_a: str, text_b: str) -> float:
    toks_a = set(re.findall(r"[a-z0-9äöüß]{4,}", (text_a or "").lower()))
    toks_b = set(re.findall(r"[a-z0-9äöüß]{4,}", (text_b or "").lower()))
    if not toks_a or not toks_b:
        return 0.0
    return len(toks_a & toks_b) / len(toks_a | toks_b)


def validate_and_score_report(evidence_packet: Dict[str, Any], llm_parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Prueft Beleg-IDs (T04), Vollstaendigkeit (T27), 5T/20T-Trennung, 1-10 Score (T26) und Prioritaeten."""
    valid_ev_ids: Set[str] = {str(e["evidence_id"]) for e in evidence_packet.get("evidence", []) if e.get("evidence_id")}
    ev_lookup: Dict[str, Dict[str, Any]] = {str(e["evidence_id"]): e for e in evidence_packet.get("evidence", []) if e.get("evidence_id")}
    stocks_by_sym: Dict[str, Dict[str, Any]] = {str(s["symbol"]).upper(): s for s in evidence_packet.get("stocks", [])}

    analysis_by_sym: Dict[str, Dict[str, Any]] = {}
    for item in _as_list(llm_parsed.get("stock_analyses")):
        if not isinstance(item, dict):
            continue
        sym = str(item.get("symbol", "")).upper().strip()
        if sym:
            analysis_by_sym[sym] = item

    validation_issues: List[Dict[str, Any]] = []
    evaluated_stocks: List[Dict[str, Any]] = []
    risk_warnings: List[Dict[str, Any]] = []
    opportunity_candidates: List[Dict[str, Any]] = []

    for sym, st_pkg in stocks_by_sym.items():
        raw = analysis_by_sym.get(sym)
        price_ok = st_pkg.get("price_data", {}).get("status") == "ok"

        if raw is None:
            validation_issues.append(
                {
                    "code": "MISSING_STOCK_IN_LLM_OUTPUT",
                    "symbol": sym,
                    "severity": "error",
                    "message": f"Modell hat fuer {sym} keine Analyse geliefert -> Status 'Nicht bewertbar' (T27).",
                }
            )
            evaluated_stocks.append(
                {
                    "symbol": sym,
                    "name": st_pkg["name"],
                    "is_portfolio_holding": st_pkg["is_portfolio_holding"],
                    "price_data": st_pkg["price_data"],
                    "status": "Nicht bewertbar",
                    "event_status": "fehlt",
                    "evidence_score": 1,
                    "evidence_score_breakdown": {
                        "rule_version": RULE_VERSION,
                        "event_reliability": 0,
                        "economic_link_and_magnitude": 0,
                        "novelty_vs_expectations": 0,
                        "price_basis_usable": 0,
                        "proven_forecast_quality": 0,
                        "cap_applied": "Modellantwort fehlte (T27)",
                    },
                    "calibrated_probability": None,
                    "calibrated_probability_label": "Noch nicht belastbar kalibriert",
                    "cited_evidence": [],
                    "horizon_5d": {"direction": "unklar", "catalyst_summary": "-", "thesis": "Keine Modellantwort erhalten.", "priced_in_assessment": "-"},
                    "horizon_20d": {"direction": "unklar", "catalyst_summary": "-", "thesis": "Keine Modellantwort erhalten.", "priced_in_assessment": "-"},
                    "issues": ["Modellantwort fuer dieses Symbol fehlte."],
                }
            )
            continue

        item_issues: List[str] = []
        cited_raw = [x.strip() for x in _as_list(raw.get("cited_evidence_ids")) if isinstance(x, str) and x.strip()]
        valid_cited: List[Dict[str, Any]] = []
        invalid_ids: List[str] = []
        for eid in dict.fromkeys(cited_raw):
            source = ev_lookup.get(eid)
            owner = str((source or {}).get("related_symbol") or "").upper()
            if source and (owner == "MACRO" or (owner in ("", sym) and eid in st_pkg.get("evidence_ids", [eid]))):
                valid_cited.append(source)
            else:
                invalid_ids.append(eid)

        if invalid_ids:
            msg = f"Erfundene/unbekannte Quellen-IDs entfernt: {', '.join(invalid_ids)} (T04)."
            item_issues.append(msg)
            validation_issues.append({"code": "HALLUCINATED_EVIDENCE_ID", "symbol": sym, "severity": "error", "message": msg})

        horizons = []
        for key in ("horizon_5d", "horizon_20d"):
            h = dict(raw[key]) if isinstance(raw.get(key), dict) else {}
            if h.get("direction") not in ("positiv", "neutral", "negativ", "unklar"):
                h["direction"] = "unklar"
            horizons.append(h)
        h5, h20 = horizons
        sim = _jaccard_similarity(str(h5.get("thesis", "")), str(h20.get("thesis", "")))
        if sim >= 0.72:
            msg = f"5T- und 20T-These sind sehr aehnlich (Ueberlappung {int(sim * 100)} %)."
            item_issues.append(msg)
            validation_issues.append({"code": "HORIZONS_TOO_SIMILAR", "symbol": sym, "severity": "warn", "message": msg})

        crit = raw["criteria_assessment"] if isinstance(raw.get("criteria_assessment"), dict) else {}
        c_rel = _clamp_0_2(crit.get("event_reliability"))
        c_mag = _clamp_0_2(crit.get("economic_link_and_magnitude"))
        c_nov = _clamp_0_2(crit.get("novelty_vs_expectations"))
        c_price = _clamp_0_2(crit.get("price_basis_usable")) if price_ok else 0
        c_proven = 0

        company_evidence = [e for e in valid_cited if e.get("related_symbol") != "MACRO"]
        supported = any(not e.get("headline_only") and not e.get("likely_paywall")
                        and not e.get("low_quality_seo") and e.get("age_hours", 0) is not None
                        for e in company_evidence)
        if not supported:
            c_rel = min(c_rel, 1 if company_evidence else 0)
            item_issues.append("Keine datierte, aussagekräftige Unternehmensmeldung für eine Handelsentscheidung."
                               if evidence_packet.get("language") == "de"
                               else "No dated, substantive company evidence to support a trade.")

        score = max(1, c_rel + c_mag + c_nov + c_price + c_proven)
        cap_reason = "Max. 8/10 ohne statistische Kalibrierung (T26)"
        event_status = str(raw.get("event_status", "kein_neues_ereignis"))
        if invalid_ids:
            score = min(score, 3)
            cap_reason = "Gedeckelt auf <=3 wegen ungueltiger Quellen-ID (T04)"
        elif event_status == "widerspruechlich" or c_rel == 0:
            score = min(score, 3)
            cap_reason = "Gedeckelt auf <=3 wegen unbestaetigter/widerspruechlicher Faktenlage"
        elif not price_ok:
            score = min(score, 6)
            cap_reason = "Gedeckelt auf <=6 wegen fehlender aktueller Preisbasis"

        status = str(raw.get("suggested_action", "Abwarten"))
        if status not in ("Kauf pruefen", "Aufstockung pruefen", "Verkauf pruefen", "Halten",
                          "Beobachten", "Abwarten", "Nicht bewertbar"):
            status = "Abwarten"
        actionable = supported and c_rel > 0 and not invalid_ids and event_status in ("bestaetigt", "angekuendigt")
        if invalid_ids or (not actionable and status in ("Kauf pruefen", "Aufstockung pruefen", "Verkauf pruefen")):
            status = "Abwarten"
        elif not st_pkg["is_portfolio_holding"] and status in ("Halten", "Verkauf pruefen"):
            status = "Beobachten"
        elif not price_ok and status in ("Aufstockung pruefen", "Kauf pruefen", "Verkauf pruefen", "Halten"):
            status = "Abwarten" if st_pkg["is_portfolio_holding"] else "Beobachten"
            item_issues.append("Kein Handelssignal ohne gültigen Kurs."
                               if evidence_packet.get("language") == "de"
                               else "A trade needs a valid price.")
        elif score < 7 and status in ("Aufstockung pruefen", "Kauf pruefen"):
            status = "Beobachten" if not st_pkg["is_portfolio_holding"] else "Halten"
            item_issues.append(f"Belegstaerke {score}/10 < 7 -> keine hervorgehobene Kauf-/Aufstockungsprioritaet.")

        failed_for_sym = [
            fs for fs in evidence_packet.get("diagnostics", {}).get("failed_sources", [])
            if f"({sym})" in str(fs.get("source", ""))
        ]
        if failed_for_sym and not valid_cited and status == "Halten":
            status = "Abwarten"
            item_issues.append("Datenquelle fuer dieses Symbol ausgefallen -> kein scheinbar bestaetigtes 'Halten' (T07).")

        reported_risk = raw.get("thesis_broken_risk") is True and supported and not invalid_ids
        thesis_broken = reported_risk and actionable and price_ok
        if reported_risk and st_pkg["is_portfolio_holding"]:
            status = "Verkauf pruefen" if thesis_broken else "Abwarten"

        entry = {
            "symbol": sym,
            "name": st_pkg["name"],
            "market": st_pkg.get("market", ""),
            "sector": st_pkg.get("sector", ""),
            "is_portfolio_holding": bool(st_pkg["is_portfolio_holding"]),
            "fundamental_anchor": st_pkg.get("fundamental_anchor", {}),
            "price_data": st_pkg["price_data"],
            "status": status,
            "event_status": event_status,
            "evidence_score": score,
            "evidence_score_breakdown": {
                "rule_version": RULE_VERSION,
                "event_reliability": c_rel,
                "economic_link_and_magnitude": c_mag,
                "novelty_vs_expectations": c_nov,
                "price_basis_usable": c_price,
                "proven_forecast_quality": c_proven,
                "cap_applied": cap_reason,
            },
            "calibrated_probability": None,
            "calibrated_probability_label": "Noch nicht belastbar kalibriert",
            "cited_evidence": [
                {
                    "evidence_id": e["evidence_id"],
                    "source_name": e["source_name"],
                    "title": e["title"],
                    "url": e["url"],
                    "published_at": e.get("published_at") or e.get("first_seen_at") or "",
                    "likely_paywall": bool(e.get("likely_paywall")),
                    "headline_only": bool(e.get("headline_only")),
                }
                for e in valid_cited
            ],
            "observed_facts": raw["observed_facts"] if isinstance(raw.get("observed_facts"), list) else [],
            "magnitude_vs_company_size": raw.get("magnitude_vs_company_size", ""),
            "horizon_5d": h5,
            "horizon_20d": h20,
            "horizon_overlap_pct": int(sim * 100),
            "strongest_counterargument": raw.get("strongest_counterargument", ""),
            "invalidation_condition": raw.get("invalidation_condition", ""),
            "scenarios": raw.get("scenarios") or {},
            "thesis_broken_risk": thesis_broken,
            "missing_data_notes": raw.get("missing_data_notes", ""),
            "issues": item_issues,
        }
        evaluated_stocks.append(entry)

        if entry["is_portfolio_holding"] and (reported_risk or status == "Verkauf pruefen"):
            risk_warnings.append(
                {
                    "symbol": sym,
                    "name": entry["name"],
                    "evidence_score": score,
                    "status": status,
                    "actionable": status == "Verkauf pruefen",
                    "reason": h5.get("catalyst_summary") or entry["strongest_counterargument"],
                }
            )

        if status in ("Aufstockung pruefen", "Kauf pruefen") and score >= 7 and price_ok and not invalid_ids:
            opportunity_candidates.append(entry)

    opportunity_candidates.sort(key=lambda x: x["evidence_score"], reverse=True)
    daily_opportunity_priority = None
    if opportunity_candidates:
        top = opportunity_candidates[0]
        daily_opportunity_priority = {
            "symbol": top["symbol"],
            "name": top["name"],
            "action": top["status"],
            "evidence_score": top["evidence_score"],
            "horizon_5d_summary": top["horizon_5d"].get("catalyst_summary", ""),
            "execution_note": (
                "Vorlaeufiger Beobachtungsbetrieb: Aktuellen Geld-/Briefkurs und Spread vor einer Order "
                "direkt in Trade Republic pruefen (Kosten-Szenarien: 0,2 % / 0,5 % / 1,0 %)."
            ),
        }

    held_names = {s["name"].lower() for s in stocks_by_sym.values()}
    held_syms = set(stocks_by_sym.keys())
    validated_ideas: List[Dict[str, Any]] = []
    for idea in _as_list(llm_parsed.get("new_ideas"))[:5]:
        if not isinstance(idea, dict):
            continue
        ticker_hint = str(idea.get("ticker_hint", "")).upper().strip()
        comp_name = str(idea.get("company_name", "")).strip()
        if not comp_name:
            continue
        if ticker_hint.split(".")[0] in held_syms or comp_name.lower() in held_names:
            validation_issues.append(
                {"code": "IDEA_ALREADY_TRACKED", "symbol": ticker_hint or comp_name, "severity": "warn", "message": f"Neue Idee '{comp_name}' war bereits im Depot/Watchlist (T10)."}
            )
            continue
        idea_eids = [e for e in _as_list(idea.get("cited_evidence_ids")) if isinstance(e, str) and e in valid_ev_ids]
        if not idea_eids:
            validation_issues.append(
                {"code": "IDEA_WITHOUT_VALID_EVIDENCE", "symbol": ticker_hint or comp_name, "severity": "warn", "message": f"Neue Idee '{comp_name}' ohne gueltige Beleg-ID verworfen (T04)."}
            )
            continue
        validated_ideas.append(
            {
                "company_name": comp_name,
                "ticker_hint": ticker_hint,
                "cited_evidence": [{"evidence_id": eid, "title": ev_lookup[eid]["title"], "url": ev_lookup[eid]["url"]} for eid in idea_eids],
                "why_affected": idea.get("why_affected", ""),
                "horizon_5d_view": idea.get("horizon_5d_view", ""),
                "horizon_20d_view": idea.get("horizon_20d_view", ""),
                "key_risk": idea.get("key_risk", ""),
            }
        )
        if len(validated_ideas) >= 3:
            break

    evaluated_stocks.sort(key=lambda x: (1 if x["is_portfolio_holding"] else 0, x["evidence_score"]), reverse=True)

    return {
        "rule_version": RULE_VERSION,
        "mode_label": "Beobachtungsbetrieb (vorlaeufig – keine Anlageberatung)",
        "market_regime_summary": llm_parsed.get("market_regime_summary", ""),
        "risk_warnings": risk_warnings,
        "daily_opportunity_priority": daily_opportunity_priority,
        "stocks": evaluated_stocks,
        "new_ideas": validated_ideas,
        "new_ideas_scope_label": "Beste qualifizierte Ideen im heute abgedeckten Suchraum (max. 3)",
        "validation_issues": validation_issues,
        "cost_scenarios_pct": [0.2, 0.5, 1.0],
    }
