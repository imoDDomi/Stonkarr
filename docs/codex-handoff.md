# Automatischer Uebergabe-Auftrag fuer P1+ (Codex / Entwicklungs-KI)

> **Stand:** `2026-12-03T17:40:46Z` | **Readiness:** `IN_BEWERTUNG`

Kopiere den folgenden Block direkt als Startauftrag fuer die nächste Ausbauphase (P1+), sobald du mit den Ergebnissen aus dem Vorab-Test zufrieden bist.

```text
Lies docs/provider-capabilities.md, docs/spike-findings.json und docs/spike-log.md vollstaendig.
Nutze die dort empirisch gemessenen Ergebnisse aus unserem P0/P0.5-Spike als verbindliche Grundlage fuer P1+:

- Geprueftes Aktienprofil: 4 Test-Aktien (2 US, 2 Nicht-US).
- Anbieterstatus aus dem Spike: Gemini=ok, EODHD=ok, Alpaca=ok.
- EODHD-Budget: 5/20 Einheiten/Tag (EOD inkl. 3 Ideen); Waehrungskurse (EUR/USD) zwingend kostenlos ueber EZB-XML / Frankfurter API beziehen.
- Gemessener Paywall-Anteil in Nachrichten: 0 %.
- Durchschnittlicher Live-Tokenverbrauch: In=7520, Out=3228, Thinking=5779 Tokens (ca. 4.34 USD/Monat bei Pay-as-you-go).
- Bewertete Spike-Laeufe: 0 (Durchschnittsnote: noch offen/5).

Verbindliche Architekturanpassungen aus dem Spike:
1. Trade Republic / pytr als optionalen Sync mit manuellem Bestands-Fallback umsetzen (kein harter Blocker bei AWS-WAF/24h-Session).
2. Keine harte 2-Minuten-Bid/Ask-Sperre fuer manuelle TR-Ausfuehrung; stattdessen verzögerte Kurse + Hinweis zur Spread-Pruefung in TR.
3. Fundamental-Anker (Marktkapitalisierung, Umsatz, Kerngeschaeft, Earnings) und taeglichen Makro-/Sektor-Snapshot immer im Analyse-Prompt mitgeben.
4. 5-Tage- und 20-Tage-Horizont inhaltlich klar trennen und lokal auf Ueberlappung pruefen.
5. Ungedeckelte Risiko-/Verkaufswarnungen getrennt von maximal einer Kauf-/Aufstockungsprioritaet pro Tag.
6. ML-Wahrscheinlichkeitskalibrierung (scikit-learn) und Derivate-Bewertung (P11) fuer V1 zunaechst ausgelagert lassen; Prognosejournal + deskriptive Auswertung bleiben drin.
7. Die bereits funktionierende Logik in spike/ (Quellen-Adapter, SSRF-Schutz, Beleg-Deduplizierung, lokale 1-10 Validierung) als Ausgangspunkt uebernehmen oder sauber in app/ ueberfuehren.
```
