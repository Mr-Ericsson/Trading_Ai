# Changelog v1.02

## Version 1.02 (2026-01-10)

**Viktiga förändringar jämfört med v1.01:**

- **Robustare strategi-analys:**
  - All åtkomst till OHLCV-data i `analyze_strategy1` använder nu nycklar (t.ex. `c["close"]`) istället för list-index, vilket eliminerar fel vid analys av exporterade data.
  - Strategin är nu helt kompatibel med loader/export-formatet och klarar även framtida ändringar i candle-strukturen.

- **Förbättrad felhantering och debug:**
  - Om ett fel uppstår i strategin loggas nu hela undantagsmeddelandet och traceback i debug/reasons, vilket gör felsökning mycket enklare.
  - Loadern visar nu signal, entry, SL, TP, confidence och reasons för varje analys-pack direkt i resultat-tabellen.

- **UI och kodstruktur:**
  - Loadern i AnalysisPage har fått förbättrad logik och tydligare statusmeddelanden.
  - Resultattabellen visar nu fler kolumner och all relevant strategi-output.

- **Övrigt:**
  - Mindre kodstädning och förbättrad robusthet i analysflödet.

---

**Sammanfattning:**
Denna version gör analysen betydligt mer robust mot datafel, förbättrar felsökning och ger tydligare feedback i UI:t. Rekommenderas för alla användare!
