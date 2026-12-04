# Architekturentscheidungen (`docs/decisions.md`)

Diese Entscheidungen basieren auf den empirischen Live-Tests (P0 / P0.5, Laeufe #1 bis #6 vom 30.11. bis 03.12.2026) und den Anforderungen an minimalen Wartungsaufwand auf Unraid.

## ADR-01: Reine Python-Standardbibliothek & 0 externe CDNs
- **Entscheidung:** Die gesamte Produktions-App (`app/`) nutzt ausschliesslich die Python-Standardbibliothek (Python 3.12 im Container, kompatibel ab Python 3.9 lokal) und selbst gehostetes HTML/CSS/JS ohne Fremd-CDNs.
- **Grund:** Keine abhaengigen Build-Ketten, keine Supply-Chain-/Dependency-Updates, schnelle CI-Laeufe (< 20 s), minimales Docker-Image (`python:3.12-slim` + `tzdata` + `ca-certificates`).

## ADR-02: Google News RSS (primaer) + Clickbait-/SEO-Filter statt GDELT-Zwang
- **Entscheidung:** Pro Aktie wird primaer `news.google.com/rss/search` (`when:5d`) mit automatischem Clickbait- und Low-Quality-SEO-Filter abgefragt. GDELT DOC 2.0 bleibt nur als global gedrosselter Fallback (>= 5,4 s Abstand) aktiv, falls Google News weniger als 2 Artikel liefert.
- **Grund:** Live-Tests zeigten bei GDELT striktes 1-Req/5s-Limit (`HTTP 429`), haeufige SSL-Handshake-Timeouts und das Untergehen kleinerer Werte in OR-Batches. Google News RSS lieferte sofort zuverlaessige Treffer fuer SONY, TUI1, NVDA und RHM ohne API-Key.

## ADR-03: Gemini 3.8 Flash mit maximal 1 Retry bei HTTP 503 + automatischer Fallback
- **Entscheidung:** Primaermodell ist `gemini-3.8-flash` (`thinkingLevel=HIGH`, `responseSchema` mit OpenAPI-Großbuchstaben-Typen). Bei `HTTP 503 UNAVAILABLE` erfolgt maximal **1 Retry** (ca. 4 s Pause); schlaegt auch dieser fehl, faellt der Lauf transparent auf `gemini-3.5-flash-lite` zurueck.
- **Grund:** Seit der Abschaltung von `gemini-2.5-pro` am 01.12.2026 traten bei `gemini-3.8-flash` regelmaessig 503-Lastspitzen auf. Mit 1 Retry + Fallback sank die Laufzeit im Live-Test #6 von ~90 s auf ~37 s bei 100 % Zuverlaessigkeit und 0 Validierungsfehlern.

## ADR-04: Frankfurter FX (primaer) + EZB-XML (Fallback)
- **Entscheidung:** Der taegliche EUR/USD-Referenzkurs wird primaer ueber `api.frankfurter.dev` (EZB-Daten, kostenlos, ohne Key) bezogen; `ecb.europa.eu` dient als Fallback.
- **Grund:** Spart 2 EODHD-Einheiten pro Tag und vermeidet die in Live-Test #1–#4 beobachteten SSL-/Zertifikatsfehler auf `ecb.europa.eu`.

## ADR-05: 2-Feld-Aktieneingabe (Symbol + Name) + Trade-Republic-ADR-Mapping
- **Entscheidung:** Im UI genuegen **Symbol** und **Name**. Ein eingebauter Resolver (`app/resolver.py`) ergaenzt Markt, Waehrung, Alpaca-/EODHD-Symbol, SEC-CIK, Sektor und Suchanfrage automatisch (inkl. Mapping deutscher Trade-Republic-Ticker wie `SON1 -> SONY`, `FIV -> FI`, `MIGA -> MSTR`, `NOV -> NVO` auf Alpaca + SEC).
- **Grund:** Deutsche Zweitnotierungs-Ticker erzeugten auf `.XETRA` `HTTP 404` und belasteten das EODHD-Free-Limit (20 Einheiten/Tag). Ueber Alpaca Basic + SEC EDGAR kosten diese Werte 0 EODHD-Einheiten.

## ADR-06: Ausgewogene Evidenz-Quoten (PR darf Risiken nicht verdraengen)
- **Entscheidung:** Pro Aktie duerfen unternehmenseigene IR-/PR-Feeds (`company_ir`) maximal 2 Evidenz-Slots belegen; mindestens 2 Slots bleiben fuer unabhaengige externe Nachrichten reserviert. Makro-Feeds werden per Round-Robin (max. 2 pro Quelle) gemischt und um reine Verbraucher-Tipps bereinigt.
- **Grund:** In Live-Test #3 verdraengten 6 NVIDIA-Blogposts eine laufende US-Kongressanhoerung; mit den Quoten erschien das Risiko in Lauf #4 sofort prominent.

## ADR-07: Bewusst zurueckgestellte Features (Scope-Disziplin)
- **Keine Wahrscheinlichkeitskalibrierung (`scikit-learn`):** Bei einem kleinen Privatdepot (~10–15 Aktien) ist die unabhaengige Stichprobe fuer statistisch belastbare Kalibrierung zu klein; stattdessen bleibt es beim ehrlichen Evidenz-Score (1–10, gedeckelt auf 8) plus deskriptivem Prognosejournal (Trefferquote & reale 5T/20T-Rendite).
- **Keine Derivate (P11) und kein automatisches `pytr`-Scraping im Tageslauf:** Trade Republic nutzt kurzlebige Sessions, AWS-WAF und Push-MFA, was unbeaufsichtigte Unraid-Tageslaeufe unzuverlaessig machen wuerde.

## ADR-08: Einzelcontainer-Deployment auf Unraid (UID 99:100, GHCR privat, Auto-Update)
- **Entscheidung:** Ein einziger Container (`USER 99:100`, `HEALTHCHECK`, `STOPSIGNAL SIGTERM`, `/data` + `/secrets` getrennt), privates GHCR-Image mit identisch getestetem Digest fuer `:sha-<commit>` und `:stable`, persistenter GHCR-Login via Unraid *User Scripts* (`At Startup of Array`) und automatisches Update via *CA Auto Update Applications*.
- **Grund:** Maximal wartungsarmer Betrieb ohne Root-Container, ohne Datenverlust bei Container-Updates und mit sofortigem Rollback per Commit-Tag + SQLite-Online-Backup.
