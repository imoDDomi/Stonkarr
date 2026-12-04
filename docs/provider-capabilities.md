# Anbieterfaehigkeiten & P0-Ergebnisse (automatisch erzeugt)

> **Zuletzt aktualisiert:** `2026-12-03T17:40:46Z`  
> **Status fuer Uebergang zu P1:** `IN_BEWERTUNG` – 4 Live-Lauf/Laeufe vorhanden, bitte mindestens 2-3 Tage bewerten fuer sicheres Go.

Diese Datei wird vom lokalen Testprogramm (`spike`) automatisch nach jedem Anbieter-Check, Tageslauf und Nutzer-Feedback aktualisiert. Sie enthaelt **keine API-Schluessel** und **keine privaten Depotbetraege**.

## 1. Gepruefte Anbieter (P0-Matrix)

| Anbieter | Kategorie | Modus | Status | Latenz (ms) | Einheiten | Beobachtung |
|---|---|---|---|---:|---:|---|
| `pytr_broker` | broker | live | **WARNUNG** | 0 | 0 | pytr ist lokal nicht installiert (fuer den Spike nicht noetig; bestaetigt Entkopplung von Depot-Sync & Analyse). |
| `gemini_api` | llm | live | **OK** | 19109 | 1 | gemini-3.8-flash OK (thinking=HIGH): JSON-Schema valide in 19109 ms (In: 36, Out: 21, Thinking: 419 Tokens). |
| `alpaca_basic` | market_data | live | **OK** | 339 | 1 | Alpaca SIP OK (NVDA): Schluss 157.1015 USD (2026-12-01), 5T: -4.82 %, 20T: -22.25 %. |
| `ecb_fx` | market_data | live | **OK** | 98 | 0 | Frankfurter API (EZB-Spiegel): EUR/USD = 1.0907 (Stand 2026-12-01) – 0 EODHD-Einheiten. |
| `eodhd_free` | market_data | live | **OK** | 569 | 1 | EODHD OK (RHM.XETRA): Schluss 766.2 (2026-12-01). Budget-Plan fuer 3 Nicht-US + 3 Ideen: 6/20 EOD-Einheiten. |
| `gdelt_doc` | news_discovery | live | **FEHLER** | 21966 | 0 | GDELT Fehler: HTTP 429 |
| `rss_feeds` | news_discovery | live | **WARNUNG** | 1190 | 0 | 6/7 RSS/IR-Feeds erreichbar. Ohne IR-Feed-URL: RHM, SON1, TUI1. |
| `eu_ted` | news_primary | live | **OK** | 333 | 0 | EU TED v3 OK: 5 Beispiel-Vergaben geladen (ohne Key). |
| `sec_edgar` | news_primary | live | **OK** | 190 | 0 | SEC EDGAR OK: 4 aktuelle Filings fuer NVDA (kostenlos, ohne Key). |

## 2. EODHD- & Kursdaten-Budgetrechnung (fuer deine konfigurierten Test-Aktien)

- Aktive Test-Aktien gesamt: **4** (2 US, 2 Nicht-US)
- EUR/USD & Waehrungskurse: **0 EODHD-Einheiten** (ueber kostenlose EZB-XML / Frankfurter API)
- Bedarf nur EOD-Historie (Nicht-US + 3 neue Ideen): **5 / 20 Einheiten/Tag** (passt ins Gratisbudget)
- Bedarf EOD + zusaetzliche Snapshots: **10 / 20 Einheiten/Tag** (passt)

## 3. Gemini-Verbrauch & Kostenabschaetzung

- Konfiguriertes Modell: `gemini-3.8-flash` (`thinking_level=HIGH`)
- Ausgewertete Live-Laeufe: **4** (Demo-Laeufe: 0)
- Durchschnitt pro Live-Lauf: **7520** Input-Tokens, **3228** Output-Tokens, **5779** Thinking-Tokens
- Hochrechnung Pay-as-you-go (bei ca. 15 Aktien / ~5 Calls pro Handelstag): **ca. 0.1971 USD/Tag** (~**4.34 USD/Monat** bei 22 Handelstagen)

## 4. Nachrichtenabdeckung & Paywall-Befund

- Aktivierte RSS-/Branchenquellen: **6**
- Test-Aktien ohne eigene IR-RSS-URL: **3/4** (`RHM, SONY, TUI1`)
- Beobachteter Paywall-Anteil in gesammelten Belegen: **0 %**

## 5. Abgeleitete Architekturentscheidungen fuer P1+

- EZB-XML / Frankfurter API fest fuer EUR/USD nutzen (spart taeglich 2 EODHD-Einheiten bei 0 Kosten).
- EODHD Free (Cap 20) passt fuer EOD-Kurse deiner 2 Nicht-US-Werte + 3 Ideen (5/20 Einheiten), Snapshots nur gezielt abrufen.
- 3 von 4 Test-Aktien haben keine IR-RSS-URL -> fuer deutsche/europaeische Titel gezielt Ad-hoc-/EQS-Beobachtung oder Branchen-RSS ergaenzen.
- pytr/Trade Republic als optionalen Sync mit manuellem Bestands-Fallback bauen (wegen AWS-WAF & 24h-Session).
- 2-Minuten-Bid/Ask-Sperre fuer manuelles TR-Handeln lockern (15-20 Min Kurs + Hinweis 'Spread vor Order in TR pruefen').
