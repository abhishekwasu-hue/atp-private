# AMW A1 v0.8.0: automatic chart pipeline (any uploaded chart)

- **Input:** the deterministic 15m fixture from `../v0.4.8/input` (synthetic data).
- **Config:** `chart.json`, which holds only what Claude reads off an image: the timeframe, the price pane box and 3 axis values.
- **To reproduce,** run this from `../v0.4.8`: `python ../../skills/amw-a1-chart-analysis/scripts/analyze.py ../v0.8.0/chart.json --chart-output OUT`

**Result:**
- 100/100 candles digitized, each within 1 px (1 point).
- The full engine ran.
- Six layer PNGs (Waves, Fibonacci, Structure, Zones, Setup, Combined), all at the original size.
- A Marathi summary and a JSON report.

A real-data check (BANKNIFTY 15m drawn by a different renderer) is in private trade-data `research/amw_a1/2026-12-01_v080_auto_chart`.
