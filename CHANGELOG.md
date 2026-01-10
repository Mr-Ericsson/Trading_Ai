# Changelog

## v1.01 – 2026-01-10

**Added:**
- Loader-funktion i AnalysisPage för att ladda och validera senaste exportbatch (index + analysis_pack-filer).
- UI: Dropdowns för trade_style och timeframe, knapp för "Ladda senaste export", tabell för resultat och status.
- Robust felhantering och loggning vid laddning av exports och packs.

**Behavior:**
- Användaren kan nu välja stil/tidsram och ladda senaste exportbatch, se status per symbol och validering direkt i appen.

**Notes:**
- Ingen analys/strategi, ingen bearbetning av prompt-filer, ingen vidare dataanalys – endast loader och visning.
