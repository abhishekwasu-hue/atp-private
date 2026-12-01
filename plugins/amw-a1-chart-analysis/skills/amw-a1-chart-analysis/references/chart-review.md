# Whole-chart evidence and export

1. Inspect the original image and identify the bounds of the visible price action. Exclude the time-axis, indicators, toolbars and right-side blank future space. Break the price action into early, middle and recent sections with inclusive x ranges and note one material observation per section. Read indicators separately.
2. Zoom each proposed pivot. Trace the actual wick to its extremity and sample candle ink from the local chart palette. Supply pixel anchors only from the original pane. Similar colors can appear in guides, text or prior overlays. Validate the candle visually in addition to the pixel check.
3. Run `python scripts/review.py original.png review.json`. The JSON takes `plot: [left,top,right,bottom]`, `clean_source: true` only for the clear source, `sections: [{"x":[start,end],"observation":"..."}]`, `candle_colors: [[r,g,b], ...]` and `anchors: [{"label":"A","pixel":[x,y],"side":"low"}]`. Coverage sections must be contiguous and extend to both edges of the visible price action. `WICK_PIXEL_MATCH` is a necessary cross-check, not proof of a pivot or of a valid count. If the palette or source resolution prevents a match, retain qualitative observations and omit the unverified marker. Use exact prices only from OHLC or explicitly readable labels, never inferred screenshot pixels.
4. Feed eligible anchors into the existing overlay workflow in [usage](usage.md). Provide the original image as source and a separate PNG destination. Add earlier structure anchors and the current hypothesis where supported. Keep the default view readable. Confirm the PNG opens and is the same size as the source before delivering it.

Use `--screenshot-output` for the multi-view runner. Its config names the original `source`, `instrument`, `timeframes` and `file_prefix`. The screenshot evidence is the review JSON above with a calibrated `price_axis`, `scale` (linear or log), x-coordinate `view_right`, ordered anchor labels in `wave_order` and optional `structure_labels`, `wave_limitations` and `intraday_watch` labels by direction. Watch levels are approximate price references and all exact execution fields stay null. The output reports rule results, conditional C ratios, chart files and schema-validated signals.

An original screenshot may also supply `visual_zones` after zooming the actual base and departure. Each record has `side` (Demand/Supply), `base_pixels` [left, top, right, bottom] around visible base candles and `departure_pixel` [x,y] on the later candle moving away. The runner checks geometry and candle ink and shows these as potential visual areas. This cross-check does not establish freshness, ATR, an exact zone or trade eligibility. Explicitly read the original Elliott Wave source study before evaluating counts and keep its rules, guidelines and competing conventions intact.

## v0.4.8 screenshot reporting contract

- One recorded anchor set per count (`counts[].anchor_set`) drives the JSON, `*_Plans_MR.md` and every PNG label; `chart_levels` cross-checks each drawn C level against `wave_projections` and records whether the label was actually drawn. Off-chart C levels are reported and marked at the chart edge.
- Optional keys: `displayed_prices` {anchor label: printed price} (source `DISPLAYED_LABEL`, else `SCREENSHOT_ESTIMATE`), `invalidation` and `alternate_invalidation`, `parent_context` (context only, never an alternate), `reference_definitions` {label: {formula, evidence}}, `last_price` or `last_price_pixel`, and config-level `intraday_timeframes` / `swing_timeframes` {context, setup, execution}. Defaults: Intraday 1H/30m → 15m → 5m; Swing Daily/4H → 1H.
- `price_axis` must list ascending prices with descending pixel Y; wave anchors must run left to right.
- An alternate count is kept only with its own anchor set, no mandatory-rule FAIL and an invalidation; otherwise it is listed in `rejected_alternates`. Zigzag and Flat stay provisional (5–3–5 / 3–3–5 subdivisions and C completion unverified).
- Swing rows stay WAIT with every level empty unless Daily/4H and 1H evidence exists. Screenshot-timeframe levels go to `chart_references` ("15m Chart References"), never into a plan. Raw anchor labels appear only when explained by a wave role or `reference_definitions`.
- Each plan keeps `watch_area`, `trigger` (numeric only once the execution pivot is identifiable; otherwise `trigger_status` plus `trigger_rule`) and `entry` (confirmed only) separate, and names its `execution_timeframe`.
- A zone needs a visible base and departure; a zone the last price has passed is a `POTENTIAL_RETEST_AREA` with role reversal UNVERIFIED. `trade_clearance` is MEASURED only from a planned range to a verified opposing zone; otherwise the figure is a labelled `visual_distance` and trade clearance stays PENDING.

## v0.8.0 automatic chart pipeline (`--chart-output`, scripts/auto_chart.py, scripts/digitize.py)

- **Input:** `source`, `timeframe`, `plot`, `price_axis` (≥ 2 values, ascending price), optional `last_candle_closed`, `colours`/`bull`, `scale`, `file_prefix`.
- **Digitizing:** the candle colours are the two most frequent saturated colours in the pane. Each column run becomes one candle; the wick gives high and low, and the body rows give open and close.
- **Measured accuracy:**
  - The PIL fixture: 100/100 candles, all ≤ 1 px.
  - A matplotlib-rendered dark chart of real BANKNIFTY 15m: 120/120 candles and directions; high/low median 1.4–1.7 points, max 2.5 points (≈ 1.5 px).
- **Engine:** candles get synthetic consecutive times (the chart is one continuous unit) and go through `analyze()` with the bundled owner zone policy, `discover()` and the book projections.
- **Drawing:** zones in every state (active, spring, broken/dead in grey, flip as a purple swap level), every confirmed swing (first swings marked H/L), recent BOS/CHoCH/MSS and sweeps, counts, projections (off-chart ones as labelled edge markers), and the A1 trigger/SL/targets when a setup exists.
- **Known limit:** zone detection uses hard thresholds, so pixel error can flip a zone. On the BANKNIFTY test chart, true OHLC gave 4 zones and the image gave 2; bias and primary count matched.

