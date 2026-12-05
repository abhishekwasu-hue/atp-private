# Run AMW A1 chart analysis

Requires Python 3.10+ for analysis and Pillow 10.1+ for PNG exports. Run from the skill folder.

```bash
python scripts/analyze.py input.json
python scripts/analyze.py input.json --marathi
python scripts/analyze.py input.json --replay 1764669600 1764670500
python -m unittest discover -s tests -v
```

## OHLC input

Supply `instrument`, `exchange`, `as_of` (Unix seconds), `profile` (scalping, intraday, positional, swing, long-term), and `ohlc` keyed by timeframe. Each row takes `t`, `open`, `high`, `low`, `close` and optional `volume`. Convert source candle-open times to actual candle-close times before running, including session boundaries. Use `timeframes` for an ordered custom profile. The two pivot widths are configurable through `pivot_width` and `external_pivot_width`.

Optional `indicators` are keyed by timeframe. Supply samples with `t`, `known`, and configured `rsi` and/or `supertrend`. RSI is read at corresponding confirmed price pivots. ATR and relative volume in the evidence are descriptive SMA measurements. Strategy settings belong in the upstream indicator engine.

For zones, supply a `zone_policy` per timeframe with `atr_period`, `base_body`, `base_width_atr`, `departure_atr`, `departure_body` and `plotting` (full_range or wick_body). The executable detector uses the earlier AMW historical replay's one-base method and requires an explicit policy. Optional book-based keys, all off by default (P3a):

- `max_base_candles` (1–5): a base of up to N consecutive NRC candles before the departure. MK p30-31 says "less than six". One contiguous run only; bases are never merged.
- `leg_in_body` (0–1): the leg-in must be a leg candle with body ≥ this share of its range. MK's ideal leg candle (ERC) is 0.75.
- `validity_close` (true/false): the zone counts only from the first later candle that closes without touching it (SD24 p8). Visits before that are not counted.

`zone_candidates` defaults to the one-base method. The bundled OHLC policy (`ohlc_pipeline.ZONE_POLICY`) uses `max_base_candles=5` and `validity_close=true` by owner decision (1 Dec). `leg_in_body` stays unset until he decides.

**Broken-zone states (P3b, owner decisions 1 Dec).** `spring_window_bars` is 6 in the bundled policy. A violation is a close beyond the distal edge. After it, one of these follows:

- **SPRING:** a close back on the zone's side within 6 bars. Each spring is listed. `spring_reactivates` decides what happens next and awaits the owner's decision:
  - `false` (the bundled default until he decides): a flag only; the zone stays broken.
  - `true`: the zone is active again.
- **ROLE_REVERSAL_CONFIRMED (flip):** otherwise, on the first return, a closed bar beyond the distal edge in the new direction with a directional body (the A1 retest rule). The flip becomes a swap level on the other side. It is used only as an opposing level for clearance and targets, never as a setup zone.
- **BROKEN_DEAD:** the first return does not confirm a flip.
- **ROLE_REVERSAL_CANDIDATE:** no return yet.

Index spot has no volume, so the Wyckoff volume test of a spring is not available. Without `spring_window_bars` the old states are unchanged. Existing ATP policies should be carried through by the caller. A detected zone records the base, departure, boundaries, formation and confirmation. Revisit depth can exceed 100% after a wick through the distal boundary.

For A1, provide a frozen `setup` with `side` (+1 or -1), the exact detected `zone` object, `visit` close timestamp, `level` local structure pivot price, `minimum_clearance` in instrument points, and the upstream `indicator_gate` with `status` and `known`. A setup requires HTF alignment, a relevant confirmed shift, a closed break, a later directional retest and independently measured opposing zone clearance. Keep these anchors fixed for replay. Missing opposing-zone evidence keeps the classifier at WAIT. The status is analytical and creates no broker action.

## Wave evidence

The engine proposes windows of confirmed pivots for provisional review. To validate a researched hypothesis, provide `wave_timeframe` and `hypotheses`. Each hypothesis takes `pattern`, `anchors` as arrays of [occurrence time, exact wick price, confirmation time], optional `position`, `degree`, `current_wave`, `next_bias`, and `invalidation`. Supply `complete` and `subdivisions` only after verifying the lower-degree structure. Use validated child rules for complex counts. The CLI validates major pivot prices and confirmation timestamps against available candles. Degree and lower-degree interpretations are analyst inputs. Completed candidates failing a mandatory rule are excluded from selection.

Optional `forms` lists verified subwave pattern names (e.g. A, B, C forms) and enables the book rules that depend on them (flat A/B never triangles; zigzag B band by form). Book guidelines are reported in each count's `guidelines` (MET / DEVIATES / NOT_YET / UNKNOWN) and never fail a count; see the v0.5.0 section of the study. Patterns include impulse, extended_1, extended_3, extended_5, truncated, leading, ending, zigzag, flat, triangle, double_zigzag, triple_zigzag, double_three and triple_three. Leading diagonal supports the Trade 5–3–5–3–5 convention and the 3–3–3–3–3 alternative from the study notes. The 90% Flat B threshold is a profile convention derived from the primary study. Equal-end tolerance and relative extension size in the validator are configurable classification conventions. Fibonacci ratios are analytical guidelines. An optional `fib_cluster_tolerance` in points enables clustering with independent swing anchors.

### Book channels / trendlines (v0.13.0)

`elliott.lines` = {primary, alternate, prior}: each a `scripts/ew_lines.book_lines` report (`form`, `lines`,
`events`, `targets`, `checks`, `note`). Lines are drawn only through the count's own wave pivots (x = bar index,
arithmetic scale): impulse 2-4 base + parallel (P3, or P1 when wave 3 is very steep); diagonal 1-3 / 2-4 with the
contracting check; zigzag A-B base + end-A parallel; triangle A-C / B-D with its type. Flats and combinations:
"no book channel for this form". `elliott.lines_log` lists each relabel's removed / built lines. Channel targets
join the clusters (source "channel") and the live target zone as a member (Q47); the report has one Marathi table per
count (`ew_lines.marathi_section`). S3 has one definition (`ew_lines.s3_offset`). Line events are guide evidence or existing setup triggers (S3, S11, S13),
never a discard. Thresholds: OPEN_QUESTIONS Q30-Q35.

### Time analysis (v0.12.0, completed v0.17.0)

A correction may complete in price, in time or both; time evidence is a guide (it changes scores, weights and
scenarios, never discards a count and never triggers an entry). Time is a bar count only (bar index distance; screenshot:
the candle-column order, blank x-space is no bar; a duration over an estimated candle is APPROXIMATE). Each count's
`time` holds per-leg bars / velocity, PR and TR of waves 2 / 4 / B and the whole correction with their character
(PRICE / TIME / HYBRID / INCOMPLETE?), windows .382-2.618, alternate time projections (`atp`), overbalance, degree
breaks with their relabel attempt (`degree_relabel`) and the book's bar-count projections. Guides: `time_depth*`,
`time_form`, `time_alternation`, `time_overbalance`, `time_divider`, `time_degree`. `elliott.full.time_live` is the
forming correction (bars elapsed, TR, next window ahead, character). Charts: time boxes "PR | TR | character" and
windows as light vertical bands labelled by ratio. Thresholds: OPEN_QUESTIONS Q28, Q48-Q50.

### Orders 5-8 final gap items (v0.20.0)

Group run (order 5 S1 / S2 / L1): `ew_engine.run_group({name: (bars, data)}, data)` or `analyze.py input.json --group
--marathi` with `{"instruments": {name: {"bars": [...] | "csv": path, own settings}}, "ew_policy": {"instrument_groups":
{group: [names]}}}`: each instrument is read by the full engine; each group of at least two gets the Comparison section
(position, pattern, depth, character, weight, invalidation) in every member's Marathi tables. Different character is
never a reject; direction is context unless `compare_direction_scored`. Wider view (K-J): input `wider_bars` (earlier
closed bars) -> the chart is read with them added; `wider_view` and the Marathi "Wider view" table log how each label of
the visible-bars count reads now. Order 8: matrix depth / PR / velocity and the whole-correction time measure end at the
orthodox end of a complete correction (E6, `ew_ewp.measure_point`); a wave-2 zigzag row gets the F6 guide against wave
1's own wave (ii) (`lesser_second_wave`); a triangle count's time report has its apex window (F8); golden division also
from wave 4's read extreme (F10); commodity: a wave-4 triangle expects an extended fifth (F11 / F14), and the five's
placement says whether it made a new extreme (phases may overlap, context only); `full.after_motive` labels a five
after a complete impulse "A or 1" and the three after it "B" (K-E4, EWP-C0). Defaults: OPEN_QUESTIONS Q67-Q72.

### Orders 1-3 gap items (v0.19.0)

Rules: I-R4 on read leg forms (`subdivision_forms`), every complete correction nets a retracement (`correction_net_retracement`,
M3-NET). Plans (`advance_plans.projections`) use the book set per wave role only (Q63). Triangle thrust: an E that is itself
a triangle is measured on the larger triangle (`ew_fib.triangle_thrust_for`, `nested_e`). Clusters count source swings
(Q61). `elliott.management[].tighten_triggers`: tighten triggers (a)(b)(c)(d)(f) detected from closed bars / counts after
a TRIGGERED setup's trigger bar (Q60). RSI tags carry `rsi_period` / `rsi_period_source` (Q65). Screenshot bundles add
`elliott_engine` (M4 score, M6 rank, M5 levels, M7 setups on the recorded counts; approximate, provisional).
Defaults: OPEN_QUESTIONS Q60-Q66.

### Frost & Prechter additions (v0.18.0, prompt 9)

Source: trade-data `research/books/notes/notes_EWP_FrostPrechter.md` (IDs EWP-...); the Gorman & Kennedy spec stays the
base (all-zigzag leading diagonal valid, D-R6; never a wave-2 triangle, T-R1; never an X triangle in a double three,
C-R3). Code: `scripts/ew_ewp.py`, rules in `ew_rules.py`. RULES (FAIL with ID, EQUAL-AT-LIMIT band as prompt 6 N2):
E1 EWP-M2 (`wave_4_vs_wave_3`, impulse and diagonal), E2 EWP-M3 (`wave_3_progress`), E3 EWP-M4 (`wave_3_not_shortest`
in points + `wave_3_not_shortest_pct`; one PASS one FAIL = SPLIT: kept, `count.split`, weight x `split_penalty`),
E4 EWP-C0 (`correction_not_a_five` for a five in a corrective position; `elliott.full.five_position` places a complete
five in the next larger reading before any trend call), E5 EWP-K2 (`one_zigzag_at_most`), E6 orthodox ends (`count.pivots`
with price, role and `non_orthodox_extreme`; drawn hollow). GUIDES (weight only, keys start with the F-item and EWP id,
numbers in the why text): F1 relabel 1-2, i-ii (`ewp_relabel`), F2 extension expectations, F3 position / type
frequencies (a running flat is never the primary while another count passes), F4 diagonal vs 1-2 series, F5 alternation
inside corrections, F6 depth refinements, F7 double zigzag vs combination, F8 equality in bars and triangle apex window,
F9 wave count, F10 ratio anchors (golden division, sharp retracements, Y = W, w4 vs w2; they join the clusters,
`elliott.ewp_levels`), F11 a-leg thrust (`elliott.thrust_a_leg`) and prolonged fifth, F12 targets monitor
(`elliott.full.target_monitor`; RECHECK re-ranks), F13 A decides the form, F14 `instrument_class` commodity. Not
included (Q-EWP-D): the 1-3 / wave-2 channel, scale switching, volume, news / breadth personality, calendar time.
Thresholds: OPEN_QUESTIONS Q51-Q58.

### Elliott engine (v0.9.0)

Every OHLC analysis returns `elliott` from `scripts/ew_engine.py` on the wave timeframe: `primary`, `alternate`
(the best non-FAIL count that differs), `agreement` (AGREE / OPPOSE; OPPOSE sets `dual_plan`), `levels` (M5),
`clusters`, `channels`, `thrust`, `setups` (S1-S14 structural levels with state ARMED / TRIGGERED /
INVALIDATED / INSUFFICIENT_DATA), `confirmations` (RSI wave-pair divergence), `management` (initial structural
level per setup) and `warnings`. It is context only: it never changes the A1 status and `execution_eligible` is
always false.

v0.9.1: the A1 path uses this one source. `primary`, `alternate` and `evidence.mtf.count_conflict` come from
`ew_counts.rank` (automatic counts from `ew_pivots`, or the analyst's `hypotheses` validated, scored and ranked the
same way; the engine's levels and setups then follow those counts). `count_conflict` is true when the non-FAIL
primary and alternate imply opposite next directions (a stated `next_bias` is used when given). The newest 5-anchor
window (waves 1-4, triangle A-D) is also proposed, so wave-5 / E levels exist while the last wave forms.

Rule status: PASS / FAIL / PENDING / INSUFFICIENT_DATA. A RULE failure rejects a count; a GUIDE only adds to
`score`; missing evidence (no subwaves, unset tolerance) is INSUFFICIENT_DATA, never PASS. Ranking: rule status,
then fewer INSUFFICIENT_DATA rules, then guide score ((PASS - WARN) / evaluated guides, shown as
"met/evaluated, deviations"), then the newest end anchor, then more anchors. Each count carries `invalidation`
({price, scope WAVE_RULE | USER, reason}) and `live_limits`.

All thresholds are in one object, set with `ew_policy` (keys of `ew_types.Policy`): `degree_widths` (defaults
from `external_pivot_width` / `pivot_width` / `internal_wave_pivot_width`), `candidate_windows`,
`equal_tolerance`, `flat_min`, `extension_ratio_fallback`, `steep_wave3_ratio`, `fib_fit_tolerance`,
`cluster_tolerance`, `trigger_buffer`, `break_semantics` (CLOSED_BAR | INTRABAR), `entry_style`
(CONSERVATIVE | MODERATE | AGGRESSIVE), `rsi_period`, `enable_macd`, `enable_candles`, `dark_cloud_depth`,
`bear_control_max`, `bull_control_min`, `control_mid`, `expiry_buffer_bars`. Owner defaults (1 Dec): `fib_fit_tolerance` 0.05 (fraction of the base length) and `cluster_tolerance` 0.08.
`cluster_tolerance` is a fraction of the
reference swing (band = tolerance x the count's full price range; a cluster needs at least 3 levels from at least 2 source swings).
Unset tolerances stay unset (no silent defaults); open items and their defaults are in [OPEN_QUESTIONS](OPEN_QUESTIONS.md).

### Corrective waves and automatic re-marking (v0.10.0, prompt 4)

- Leg composition (`scripts/ew_compose.py`): a leg of a count may be a run of 3 or 5 consecutive legs that validates at
  the next lower degree in the form its position allows (wave 2: zigzag / flat / double-triple zigzag / double-triple
  three, never a triangle; wave 4: any form incl. a triangle; B of a zigzag: any; A / B of a flat: never a triangle;
  X of a double / triple three: never a triangle; W / Y of a double zigzag: zigzags; 1 / 3 / 5 / A / C: motive).
  `composition` lists each composed leg (its run, form, lower-degree labels a-b-c / w-x-y / a-e / i-v); the run is the
  leg's subdivision evidence and adds the guide `leg_k_subdivision` (PASS when the run's own guides show no deviation).
  `Policy.max_compose_depth` (2) and `Policy.compose_max_legs` (11) bound the search.
- Live corrections carry `invalidation` and `confirmation` by position: C forming = beyond the end of B invalidates,
  a close beyond the end of A confirms; zigzag B: start of A; triangle: beyond C = E label, beyond A = triangle.
  A flat whose B passed A's start with C forming reads `forming_reading = expanded_flat` (subtype stays provisional).
  Diagonals are checked as soon as wave 3 / 4 exists (`diagonal_lengths`: contracting needs w3 < w1 and w4 < w2,
  expanding needs w3 > w1).
- Guides: `flat_c_position`, `c_gap` (gaps inside C tagged breakaway / acceleration / exhaustion; a gap on C's first
  bar = evidence C began), `flat_B_not_flat`; a guide that measures where a forming C ends is NOT_YET (never a WARN).
  Equal scores: the simpler form first (single before double before triple), then more evaluated guides.
- Self-correction (`scripts/ew_track.py`): the counts are re-read at each pivot confirmation (newest
  `Policy.track_evaluations`) and at the last closed bar; every count gets `count_state` ACTIVE / COMPLETED / STALE /
  INVALIDATED from all bars after its last anchor. A STALE / INVALIDATED primary, a COMPLETED one outranked, or a live
  one outranked by more than `Policy.relabel_margin` on `Policy.relabel_confirm` consecutive evaluations is relabelled.
  `elliott.relabels` logs old count, new count and trigger (rule or crossed level, price, bar index); `elliott.stale`
  lists the crossed counts (drawn grey), `elliott.retired_setups` the old count's setups (INVALIDATED, never
  re-anchored), `elliott.rejected_counts` each FAIL count with the rule it fails.
- Pivot coverage: every degree holds the range's highest high and lowest low (an edge extreme is added as a pivot).
- Screenshot integrity (`auto_chart.screenshot_integrity`): `scroll_to_latest_visible: true` or a `last_price_label`
  outside the last visible candle (by more than `Policy.screenshot_price_tolerance_px` pixels) gives
  `integrity.status = LATEST_BARS_OFF_SCREEN`, and every plan stays WAIT for that reason.
- Chart layout: primary solid with labelled anchors and prices, the forming leg dashed with "?", composed sub-waves
  thin with lower-degree labels, invalidation and confirmation lines, projections labelled "conditional", stale counts
  grey, the alternate only when it passes the rules, a status panel (PRIMARY / ALTERNATE / rejected / STALE / RELABEL /
  STATUS / RSI divergence) in the emptier left corner; labels keep clear of the last three bars and the price axis.

### Screenshot mode runs the full engine (v0.10.0, prompt 4 Part E)

- E1 candles (`scripts/digitize.py`): the price axis from at least three read tick labels (`axis_box` snaps each read
  value to its label's pixel row, `refine_axis`; `overlay.price_mapping` checks the residuals, linear or log); green /
  red candle colours preferred over annotation colours; every candle column's high / low and body; touching columns
  split into one bar each; horizontal price lines, dashed lines (a row where thin ink spans a quarter of the pane),
  label boxes (with their text) and body-less strokes dropped. Bars are ordered by x (no clock time); every value is
  APPROXIMATE.
- E2: `auto_chart.run` feeds that series to `analyze` and the Elliott engine exactly as in OHLC mode (pivots at three
  degrees, composition, rules, guides, clusters, gaps, post-anchor scan, relabel); the report carries
  `engine_primary` / `engine_alternate` (anchors, composed legs, state, invalidation, confirmation).
- E3: every drawn anchor passes the wick-pixel test (`review.wick_verified`) or is labelled "(unverified)".
- E4: the chart draws the primary degree, the next lower degree inside each composed leg (a-b-c / w-x-y / (i)-(v)) and
  the one below it (a'-b'-c' / 1-5); a single leg whose inner swings are not readable is marked "unverified".

Tests: `python -m unittest discover -s tests -v` (CI runs the same command). Engine tests:
`tests/test_ew_m1_m2.py`, `test_ew_m3_m6.py`, `test_ew_m4_m5.py`, `test_ew_m7_m10.py`, `test_ew_prompt4.py` (answer keys, review
probes, mirrored bull / bear cases, replay at a cutoff).

## Screenshots and overlay

Use `screenshot` with a `plot` pixel box, three or more ordered `price_axis` pairs [price, y], and optional candidate objects with `pattern` and `pixels` as [x,y] pairs. Treat derived levels as visual estimates. Screenshot mode keeps completion provisional and returns WAIT. Keep `as_of` absent if the chart omits it.

Use optional `overlay` with `source`, `destination` and `spec`. The spec contains a `plot`, calibrated `price_axis`, an ordered `time_axis` [candle timestamp, pixel x] and `items`. For charts with unreadable session dates, use explicitly documented pixel ids instead of timestamps. Each item has a `layer`, timestamp/price `points`, optional `label`, `style` (Demand/Supply), `shape` (point, line, zone), `provisional` and `projected`. Use `legend: true` and select a single layer or Combined Analysis. Use Clean Chart to export without overlays. Supply corresponding pane coordinates when annotating RSI. Pixel mapping requires a verified linear price scale. PNG export leaves the source file untouched.

## Research and coverage

The primary specification is AMW_Elliott_Demand_Supply_Study.md, summarized in `market-structure-study.md`. The accompanying Trade Elliott rules and ATP Private book-view instructions were read as repository text. Published Waveopedia pattern definitions cross-check the research notes. The named books and slide decks have study notes and page indexes in trade-data. These sources are cited in the study with their original-document verification limits. An ATP independent book view retains its own conditions and attribution.

This skill evaluates supplied evidence. Whole-chart nested subdivision discovery, multi-candle base detection, automatic screenshot axis recognition and scale calibration, and historical strategy performance evaluation are outside the validated workflow. Screenshots, annotations and caller-supplied hypotheses require inspection. Keep threshold defaults from existing upstream settings when integrating with ATP.

To reuse ATP's original multi-candle zone engine, make the existing ATP backend importable as `app` and pass `atp_zone_settings` keyed by timeframe. Values go through ATP's own settings validator. Alternatively pass exported normalized zone records in `zones`. Supply one zone source per timeframe. The optional direct import requires an installed ATP backend. Replay reports the first confirmation observed at the requested cutoffs. Include every eligible candle close if the exact first confirmation matters.

With OHLC data, set `overlay.evidence_timeframe` to add anchored wave, structure, zone, selected Fibonacci and setup overlays from the analysis automatically. Use the coordinate map from the chart renderer. Supply manually calibrated marks for screenshot hypotheses and separate RSI panes. Set optional `wave_policy` for the validator's `flat_min`, `equal_tolerance` or `extension_ratio`.
