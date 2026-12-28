# Changelog: amw-a1-chart-analysis

## 0.35.1: every forming wave of the count chain is drawn (owner, "Not satisfactory")

- ew_grade.labels_on: at a pivot several waves share, a confirmed lower wave still gives way to the higher one, but a
  forming ("?") wave keeps its own label. Every forming wave of the chain ends at the latest extreme, so before only
  the daily "4?" was drawn while the count line named "4? · (y)? · c? · [v]?" (review E4 flagged it). Each forming
  wave is now drawn on the charts that show its degree. Reading logic unchanged.

## 0.35.0: TG-GRADE - one count tree, one pivot set, the 15m plan of record, a review pass (owner order 14)

- Stage A (ew_grade.Pivots): every count point is ONE pivot with an id; each chart places it on its own bar (the
  larger bar that holds it, or the smaller bar whose high / low equals it; else that chart's own extreme, named).
- Stage B (ew_grade.build_tree / confirm / labels_on / tree_line): one count tree for the instrument - the daily
  count, the move after it, the forming wave's legs on 1h, each leg's legs on 15m, the forming leaf's legs on 5m.
  Each leg is counted only inside its own start and end, and only with the forms its position allows (ew_topdown
  `allowed`, ew_grade.family). A node is confirmed once price leaves it the other way; the forming chain carries "?"
  (the daily "4?" while its legs form). Labels per chart from the tree only, one per pivot. One count line:
  "D: 4? of ... · 1h: (y)? of 4 · 15m: c? of (y)". The rule check runs on every node.
- B5-B9 (ew_grade_plan): the correction forms with their legs; the completion zone from >= 2 independent book
  measurements (retracements of the corrected wave, Y = W / C = A ratios, triangle legs and lines, the 1-3 channel),
  clustered at `cluster_tolerance` x the correction's span; projections with formula and points (5 = 1, 5 = .618 x 1,
  5 = .382 / .618 / 1.618 x (1 to 3); a 5 short of 3 is marked truncated).
- Stage C: zones per timeframe (one fresh zone a side, no taller than its base candle, strength from the departure
  candle), REZ on the refine timeframe, S/R from >= 2 swing turns (`sr_min_touches` 2), momentum (speed ratio; RSI
  divergence "not checked" without a period), one confluence line.
- Stage D (plan_of_record): side, area of record (the completion cluster near price; the daily area as context),
  WATCH / ARMED / READY / IN TRADE / DONE / VOID on the commitment timeframe's closed bars, trigger per closed bar,
  entry = next open, SL beyond the correction extreme (+ buffer), VOID beyond the rule level, T1-T3 with formula,
  points and R (information), the horizon verdict ("context, not a trade" when T1 is beyond the typical move / reach),
  the option block (sold strike = the first strike beyond SL; "chain not given"), the shallow / deeper cases.
- Stage E (ew_grade.review): recompute the plan numbers, rule results per node, label-on-pivot and parent / child
  state, the count line against the drawing, zones, plan fields, the label budget; PASS / n fixed / UNVERIFIED.
- Owner settings (`grade_settings`, order section 2) are passed through the child request; each one used is listed
  in `settings_used` with "provisional" when not given.

## 0.34.0: TG-READ - the forming wave's minor waves on 1h / 15m, a support and a resistance on every chart (owner 24 Dec)

- TG-Q2 (ew_chart_reading.own_start): the forming wave's start on a smaller chart is that chart's own extreme when the
  bar the larger chart's point maps to does not hold its price (another data source, a session's official high / low):
  the highest high (a falling forming wave) / the lowest low (a rising one) between the move's point before the start
  and its last point. Before, no swing reading had that bar as a swing, so `after_count` found nothing and the note said
  "the forming wave has fewer than two legs" on 1h, 15m and 5m. NIFTY bars to 23 Dec: 1h / 15m / 5m now carry the
  sub-count (w) (x) (y)? of the forming wave.
- TG-Q3 (ew_classic.levels): a side with no level inside the relevance range shows its nearest confirmed level beyond
  it (still within `sr_max_levels`); the relevance range and the other picks are unchanged.

## 0.33.0: ENG-COUNT - rule gate on the drawn count, a count on every timeframe (owner order, engine count fix)

- R2 (ew_chart_reading.off_extreme / orthodox_only): a count whose wave end is not on the most extreme bar of its leg is
  left out of the ranked pool and the following count before ranking (the next count of the list is drawn - the leg is
  recounted, not only its label moved); the largest structure stays the frame of reference and is named. The self-review
  R2 label move stays as the backstop.
- R1 / R-D1 / R-I6 (ew_rules._partial_misfit): a motive / diagonal whose legs read so far already fit no allowed
  subdivision fails `subdivisions` (a diagonal's one-bar wave 2 read as five, ...); no read leg is still INSUFFICIENT.
- R1 / R3 (count_check, count_note): the drawn count's rule check in the prompt's ids - an overlap names the diagonal
  (leading / ending, contracting / expanding, kept / rejected, R-D1 legs verified or not); the counts a rule removed
  (Judge.failed_forming: impulse R-I3, diagonal R-D1 / R-D3, R2 off-extreme) are named; "Count: UNVERIFIED - <reason>"
  when none is drawn. New reading field `count_note` (ATP ChartReading.count_note).
- R4 (forming_start / forming_subcounts): the forming parent wave (the new move's last leg, else the "?" wave, else the
  move after a complete last wave) is counted at the next lower degree on 1h and the plan timeframe (15m) on their own
  bars (ew_topdown.after_count, with its alternate), mapped to the trigger timeframe (5m); `sub_count` / `sub_note`.
- R5 (degree_place, Policy.inner_min_bars): the daily chart keeps only its own degree; an inner group is drawn on a
  chart only when each of its waves spans at least `inner_min_bars` bars there.
- Area (ew_plan.area_of, ELLIOTT_MEASURES): every area pair holds an Elliott measurement of the correction
  (retracement, fourth wave, projection, channel); a swing and a zone alone are no area.
- Private answer key K-ENG-COUNT (trade-data): fails on 0.32.0 (wave "4?" above the wave-1 end), passes here.

## 0.32.0: AMW-READY - the area holds price, the commitment candle leaves the area once (owner 17 Dec, READY-Q1 / Q2)

- ew_plan.members: members between the corrected leg's start and its END (no longer only up to the last price), so the
  area does not vanish while price is inside it; area_of skips a pair wholly on the wrong side of price (passed through).
- Self-review R6: an area holding price is kept; only an area wholly on the wrong side is removed.
- ew_plan.commitment (C15 "a decisive closed candle leaving the area"): the candle itself is in the band and closes out of
  it in the trend direction; once per visit (a visit = the run of consecutive bars in the band) - a later candle of the
  same visit gives WAIT "the commitment candle of this visit already closed". Self-review R5 uses the same function.
- Policy.min_daily_bars (500, an operational setting): fewer daily bars are named in checklist C2 ("the larger-degree
  count can change with more history"); the plan is not changed by it.

## 0.31.0: AREA-Q1 - the area per prompt v2.9 section 8 (owner 17 Dec, "Area build kara")

- ew_plan.area_of: no agreement tolerance. The area = the tightest pair of two different kinds of measurement (ties:
  nearest the last price) plus every other kind with a member inside that pair; edges = the lowest and highest member;
  None with fewer than two kinds. `tolerance` in the area is None. cluster_band stays for the projection clusters.
- Self-review R6 no longer removes an area for its width; every other R6 / R10 check stays.
- Checklist C12: "no area (only one kind of measurement found)" / "(N kinds found, removed by the self-review)".
- Proof before the build (same 20 reads, public data): area 2/20 -> 9/20, widths 1-125 points, READY 0/20 both.

## 0.30.0: AMW-CHECK - the engine checklist on every read (owner 17 Dec, CHK-Q1..Q3)

- C17 never at a breakout: tests prove plan A is READY only after the correction came into the area (P6 / P7 already
  required it; a close beyond the corrected leg's end moves that end, so no correction is left).
- C2 `cannot_read` ("cannot read: <reason>") on every reading when the larger degree is not decided (no complete
  structure on the highest timeframe, or the count's origin not visible, N5); the plan then waits with "larger degree
  not decided: <reason>" named.
- C18 `plan_b` per timeframe: {setup, side, state READY | WAIT, trigger, invalidation, projections, missing} only from
  the book setups ew_setups detects on that timeframe's own count (smaller timeframes' counts as the lower degree), on
  the side of the daily-degree correction; closed-bar trigger; projections never beyond the plan-A area; ends when
  price reached it. Display only, never a plan_ready signal.
- C21 `plan.horizon`: the next T-6 time window (bars from the newest bar on the plan timeframe) and `fit`
  FITS / BEYOND / UNKNOWN against the new `Policy.horizon_bars` (default None; from the user's `horizon_bars` setting).
  Information only.
- C24 `note` on each support / resistance level ("was support" / "was resistance" on a retest after a close through
  it; "with the area" / "with the REZ") and the confluence note on trend lines. Labels only.
- C20 `plan.projections`: clusters of at least two kinds of measurement (wave multiples, channel values, previous
  fourth wave, retracements of the running correction) within the plan's agreement band, nearest first, beyond the
  extreme reached, at most 2. The drawn next levels are unchanged.
- Checklist `checklist` = C1..C28 {id, state pass | fail | na, text} on every reading, from what the read did; the plan
  carries its `evidence` (candidate measurements, zone counts, the newest trigger bar) so C12-C15 explain a WAIT.
  `scripts/ew_checklist.py BARS_DIR_OR_JSON` prints it for any bars dump.
- Provider: `checklist`, `plan_b` and `SRLevel.note` reach an ATP contract that has them; `horizon_bars` setting passed.

## 0.29.0: AMW-MAP - inner waves, provisional count, trade map, support / resistance and trend lines (owner 16 Dec)

- `inner_labels`: each completed leg of the current count drawn with its own inner count (degree 1, kind "inner"),
  whole or not at all, only when its sub-count starts and ends on the count's anchors (MAP-Q1).
- `provisional_labels`: after a "complete or extending" last wave, the move from its extreme counted with "?" labels
  (kind "provisional"); none when R11 already counts that move (MAP-Q2). The count, Next and Invalid do not change.
- `trade_map`: Trend, Wave, Side, Area, Weakening, Commitment, Decision steps in structure words (MAP-Q3).
- `ew_classic`: support / resistance levels and trend lines / channels per prompt v2.9 8f / 8c from each timeframe's own
  closed swings, inside the relevance range (`sr_tolerance_pct`, `sr_min_touches`, `sr_max_levels`,
  `classic_max_lines`); `chart_label_budget` caps the extra labels (inner legs dropped first).
- Provider: `sr_levels`, `trend_lines`, `trade_map` and the label `kind` in the reading; plan items skip the extra labels.

## 0.28.0: REV-DRAW - the chart draws the reviewed read (owner 16 Dec, REV-Q1 / REV-Q2 defaults)

- `readings(..., counts={})` fills `counts` with the counts the REVIEWED reading draws per timeframe
  ({"primary", "alternate"}); the primary's wave points are where the reviewed reading draws its degree-0 labels
  (`as_drawn`). `ew_selfreview.reviewed(..., keep={})` hands back the final read's context.
- `ew_engine.count_report(primary, alternate, rows, policy)`: run()'s drawable part (levels, clusters, channels,
  triangle thrust) for given counts.
- `_child.reviewed_items`: the count-based drawings (wave count and alternate, Fibonacci, channels, triangle thrust) come
  from the reviewed counts, never a second unreviewed count; zone history, market structure, divergence and the setup
  lines unchanged. A failed drawing still answers with no items.
- `note_line`: "Review: FIX - ..." lists only fixes that change something drawn; a review whose only fixes reworded a
  note (R9 trend note, `TEXT_FIXES`) says "Review: PASS (note reworded)".

## 0.27.0: AMW-SELFREVIEW - the chart reading reviews itself (review -> fix -> re-review)

- `ew_selfreview.review(read, rows_by_tf, policy)` -> `{verdict: PASS | FIX, findings: [{id, item, wrong, correct,
  rule}]}`, `fix(read, findings)` -> the corrected read; `readings()` always returns the reviewed read (at most
  `Policy.review_fix_rounds` (2) fix rounds and `Policy.review_rebuilds` (3) count rebuilds, then a final re-review). Every timeframe's reading carries
  `review` {verdict, findings, fixed, final, left} and `note` ("Review: PASS" / "Review: FIX - <list>").
- Checks: R1 the drawn count re-run through `ew_rules.validate_count` (a FAIL drops that count; the next of the ranked
  pool is drawn), a forming last wave judged with the incomplete-wave rules (a rule that holds once the wave goes on is
  no failure yet), and each chart's degree-1 sub-count from its parent's start (failing every form its letters name
  drops only the sub-count); R2 labels on the swing's true bar high / low, one notation per degree (moved to the extreme candle);
  R6 areas on the plan's side from two agreeing kinds within `cluster_tolerance` x the corrected leg, zones FRESH /
  STRONG / one candle, the REZ inside the area (removed on a failure); R4 / R5 Invalid, Decides and Next on their sides,
  one side on every timeframe, READY recomputed step by step (WAIT with the reason named); R9 no structure tags, no
  label over another (a peak and a trough label on one bar do not overlap; a degree-1 label on its parent's own end is
  drawn beside it, `beside`), stated levels equal drawn levels; R10
  every level traces to a bar price or a computed measurement (removed otherwise). No new setting, no trading rule.
- Report card (measures only): `grade` / `summary` grade past reads forward (area reached, Invalid broken first, READY
  resolved with / against the plan) with `ew_track`'s crossing rule; CLI `python scripts/ew_selfreview.py BARS.json`.
- `ew_chart_reading`: `current_of` / `count_key` and `_read(..., drop=)` (the read before its review); the read before
  the review is unchanged.

## 0.26.0: AMW-PARITY - the chart reading's plan the way the AMW A1 analyst reads it (owner decisions PAR-D1..D5)

- PAR-D2: Q1 is always a direction when a count exists (`ew_plan.decided_q1`): a correction inside a larger correction
  takes the trend the larger one corrects; "range" is no longer a trend result of `readings()` (`build()` keeps the
  earlier word unless `decide=True`).
- PAR-D3 (`ew_plan.plan`, `Policy.prompt_plan`): relevance range (owner settings); FRESH + STRONG zones only (a base built
  inside the correction still running is not a zone; the base must be the origin of a completed move); at most the
  nearest zone above / below per zone timeframe with its role; the area from at least two kinds of independent
  measurement (retracement, prior swing, the correction's own projection, previous fourth wave of lesser degree,
  channel value, fresh strong zone) that AGREE: at least two kinds within `cluster_tolerance` x the corrected leg of
  each other (every candidate searched; the most kinds, then nearest to price, then tightest; edges = that cluster's
  members, listed in `basis` with `width` and `tolerance`); no agreement = no area and the plan is WAIT with "no area"
  named (never a wide band from far-apart members); ONE refined entry zone (REZ) inside the area up to the
  rule level; the weakening correction (pattern at its last leg or complete, RSI divergence only with the user's RSI
  period, slower points per bar); the commitment candle on the trigger timeframe; Q4 READY / WAIT (missing steps named)
  / NO_TRADE; `plan_invalidation` = the start of the corrected leg.
- PAR-D4: the plan is worked on 15 min (`plan_timeframe`), the commitment candle on 5 min (`trigger_timeframe`); each
  timeframe's own area from its own bars (never merged).
- Owner ZONE-1C (`ew_plan.zones`, `Policy.zone_span`): a plan zone spans ONE candle - the origin candle of the move
  (the last base candle before the departure, from the engine's own base / departure detection) - its high to low
  ("wick", default) or open to close ("body"); never a merged base. Confirmation and state use the one-candle edges.
  Applies to the active zones, the area's zone member and the REZ; `market.zone_candidates` itself is unchanged.
- PAR-D1 (provider): `plan_items` - only the plan is drawn: the count labels, the plan area, the invalidation and the
  deciding level inside the relevance range (no structure marks, fresh zones, REZ box or next levels; a level's tag
  starts after the newest count label); used with the user's setting {"drawables": "plan"}.
- Provider: with the user's setting {"plan_signals": true} the plan READY on the newest closed trigger bar is a signal of
  its own model (`amw_a1.plan_ready`); without it nothing changes. PAPER rules unchanged (PAR-D5).
- tests/test_amw_parity.py (plugin), tests/test_amw_a1_parity.py (provider): synthetic bars only.

## 0.25.1: AMW-DIAG follow-up (the drawn alternate of the largest structure)

- When the chart reading draws the largest structure, its alternate is the best-weighted reading of the same span from
  the other pattern family (motive vs corrective, `reading_list` rows "largest complete, other form"), when the list
  holds one and the alternate so far is missing or of the drawn family. Golden gate and holdout chart-reading
  alternates unchanged.

## 0.25.0: AMW-DIAG engine fix (the missing ending diagonal; owner order AMW_ENGINE_FIX_missing_diagonal)

- Fix 1: leading / ending diagonals are composed forms (4 and 5 composed legs, each leg a corrective three) and may form
  in the last position; a forming even-legged last part is composed too. Method G-10: on every span where the impulse
  rules I-R3 / I-R2 fail, the leading and ending diagonal on the same anchors are judged and, on a forming span, the
  "1-2, i-ii, extended 3" reading is added. A forming count with fewer than five legs is checked against the prefix of
  the form's leg pattern (rule application to forming counts, the rules themselves unchanged). An INSUFFICIENT
  wave-position rule no longer drops a diagonal from the largest-structure keys.
- Fix 2 (X3.2): a largest structure whose end is the visible extreme, followed only by a reaction smaller than its last
  wave (`top_down.open_end`), is read both "complete" and "last wave still forming": the forming readings from its start
  and the G-10 diagonals from inside it are generated and weighed (`top_down.largest_reading`: PRIMARY / AMBIGUOUS,
  levels: close beyond the end -> forming, close beyond the reaction's extreme -> complete, the forming reading's
  invalidation and live limits). The chart reading draws the forming reading when it leads and names the other one as
  the alternate with the deciding level (reason `complete_or_forming`). NEST-1 drops none of these forming readings.
- Fix 3 (G-2 / EWP-F3): a running flat is found at every position (X, B, 2, 4, nested), including a provisional flat of
  running shape whose C is done; the F3 guide (WARN, never primary) is set per position, and the top-down ordering, the
  largest-structure keys and ew_counts.rank never put such a count first while another count passes.
- Fix 4: one reading list (`reading_list`: role, pattern, weight, complete, anchors, invalidation, status,
  running-flat positions, G-10 note, limits) in the engine report (`top_down`), the chart reading and the screenshot
  bundle's `engine_context`.
- Fix 5: tests/test_amw_diag.py (neutral twin and its mirror; private key K-AMW-DIAG and its mirror via AMW_TRADE_DATA;
  G-2 positions, G-10 trigger, open end, shared list).

## 0.24.0: owner G0 rounds 3-7 (the chart reading, the trade-side plan, the new move, Q1 from both sources)

- Round 3: the alternate differs from the drawn count; weighed among clean counts; UNVERIFIED is a reading status.
- Round 4: Q1 trend from the larger structure (a corrective working count gives the opposite trend, RANGE when the
  larger is corrective too); the largest structure prefers counts whose legs subdivide cleanly, else the unresolved
  legs are named and the next degree is the working count; degree-1 labels as one whole pattern inside the forming
  wave; action area = nearest retracement + nearest swing of the trend leg, no tolerance.
- Round 5: R10 trade-side panel invalidation (the correction's end; the count's own as count_invalidation); R11 the
  new move after a completed correction counted top-down (new_move, PR / TR); R12 Q1-side Next levels or the reason.
- Round 6: R-D3 on every count (expanding diagonal 3 > 1 AND 4 > 2); R13 a new trend starts with an impulse or a
  leading diagonal, else AMBIGUOUS "new_move_corrective"; R14 move_points drawn on every chart holding the pattern.
- Round 7: F1 `components_subdivide` (W, Y (Z) each a corrective three; three single legs stay A-B-C); F2 counts
  re-read against the smallest timeframe's closed bars after their own last bar; F3 plan after a completed correction
  (area, commitment condition, Next, Invalid; the commitment text in `pending`); F4 Q1 from the larger EW structure
  AND the price structure - differ -> AMBIGUOUS "trend_disagree" with both and the deciding level, and (owner answer
  to Q112) the plan still shown on the EW side with `plan.q1_note`.

## 0.23.0: owner G0 round 1, the chart reading (top-down count, consistency check, highest-weight primary)

- Owner G0 round 2 ("Default yes"): R6 - a W-X-Y(-X-Z) count whose Y (Z) has not gone beyond W's (Y's) end is AMBIGUOUS
  (reason `y_not_beyond_w`); nothing discarded.
- `ew_chart_reading` (new): one chart reading per timeframe from the prompt 12 X2 top-down reading - the largest
  structure labelled first (degree 0), the current count after it, the forming leg's sub-count (degree 1) only inside
  its labelled parent leg; trend word, invalidation, at most two next levels (the trend wave's own projections not yet
  reached, a correction's next leg, or after a complete count the prior retracements not yet reached); consistency
  check (inval_side, trend_mismatch, target_passed, no_invalidation) -> AMBIGUOUS; complete or extending (the last
  wave beyond the previous wave's end) with the deciding level; key highs / lows; higher-timeframe context.
  `readings(frames)` reads several timeframes larger first, each the next one's context.
- `ew_topdown`: the primary / following / forming count is the highest-WEIGHT reading (`_wkey`); each top-down step
  has its own `max_candidates` budget; the higher timeframe's completed largest structure is judged on the smaller
  timeframe's own bars and, at the same span, read first (a smaller timeframe never renames the same move).
- `ew_likelihood`: a flat with B < `flat_min` x A has its weight multiplied by `Policy.flat_short_b_factor` (0.75);
  the why text gives the B %.
- `ew_engine.attach_top_down`: report["chart_reading"].

## 0.22.0: prompt 12, screenshot extraction, top-down degrees, one chart

- X1 `digitize.extract_candles`: bar pitch from the image (periodogram with harmonics up to 6x), split of touching
  candles (never a merge), rejection of non-candle objects (header / legend text, price / High / Low / last-price tags,
  buttons, icons, drawn lines incl. dashed lines in a candle colour), sanity checks X1-PITCH / X1-MIN-CANDLES /
  X1-BARS (bars hidden behind chart text are not counted missing) / X1-HIGH-TAG / X1-LOW-TAG / X1-LAST-IN-RANGE /
  X1-LAST-CANDLE; FAILED = no wave count, the report says why; `extraction_proof` image (config `extraction_proof`).
  `auto_chart.run` uses it; a refined price axis that breaks the scale keeps the read anchors.
- X2 / X3 `ew_topdown`: readings by swing size (fractions of range, ATR multiples) x bar width, candidates over the
  whole visible series, largest -> following -> forming structure, NEST-1 degree boundary, position of a five,
  higher-timeframe context (`ew_engine.run_timeframes`), AMBIGUOUS with the deciding level, guide "why" table.
  The largest five on mixed-size waves stays open (OPEN_QUESTIONS Q93).
- X4 `one_chart`: ONE chart per analysis with the panel below (at most 7 lines), labels coloured by degree, levels right
  of the last bar, no HH / HL, at most 20 labels / 6 levels, no white or bordered label boxes (pixel check); one label
  per pivot (the forming leg's start under the larger degree's label); Marathi report in the order's sequence (count
  direction in words, readings with their anchors, the guide table as columns). Old layer PNGs only with `debug_layers`.
- Fixes: a count rule / status EQUAL_AT_LIMIT or SPLIT no longer breaks the legacy report path (`analyze`, `waves`).

## 0.21.1: CP1 book prior counts grouped library entries

- `ew_decide.book_prior`: an entry with `count` (CP1 part B groups engine non-matches per form pair) counts as that many
  cases in `cases` and `confirmed`; other entries count 1. Information only - counts' weights are unchanged (CP2).

## 0.21.0: prompt 10/11 stage S1, the book golden-case harness (GT3-GT5, RP, CP2, RG, NX)

- GT3 `golden_extract.extract`: printed book charts (OHLC bars and line charts, black / grey prints, ~400-550 px,
  arithmetic or semilog axes): tesseract OCR of the tick labels (consensus fit, log vs linear), annotation masks
  (coloured ink, OCR text, grid lines, specks, printed trend lines), bars with ticks only (a projected path is not a
  bar), line traces sampled into bars; EXTRACTION_FAILED with its reason, never invented bars (Q79-Q81, Q87, Q88).
- GT1 / GT2 `golden_cases`: case selection from INDEX.md, the expected-file loader (GT2 schema), trade sequences.
- GT4 `golden_score.score_case`: form PRIMARY_MATCH / ALT_MATCH / MISS, label agreement (Policy.golden_x_tol,
  case tolerance), key levels, discards with rule IDs, reason codes (Q74-Q77, Q82).
- GT5 `golden_board`: scoreboard Markdown + JSON (totals by book, class, pattern, reason; one line per case),
  side-by-side PNGs, Marathi report (tables only).
- RP `golden_replay`: Gorman trade cases replayed figure by figure (closed bars of each figure only), step tables,
  relabel-step agreement, early / late, invalidation crossed, deciding level per step, reproduced decisions (Q83).
- CP2 `ew_decide.deciding` -> `ew_engine.run()["deciding"]` + Marathi table: top two counts within
  Policy.alternate_margin, the feature to watch and the DECIDING LEVEL; CP1 library frequencies as a flagged
  "book prior" (information only) (Q73, Q85). Report only: no ranking or rule changed.
- RG `scripts/golden_gate.py`: full golden set (GT + RP) with AMW_GOLDEN_DIR, outputs to trade-data
  research/amw_a1/golden_scoreboard/, HISTORY.md row per run, DELTA.md, BLOCK beyond Policy.regression_tol (Q78).
- NX `golden_nearest.nearest` -> `ew_engine.run()["nearest_examples"]` + Marathi table: up to two golden cases with
  the same pattern and position (instrument class when known); paths only, images only with the local checkout (Q86).
- Tests: tests/test_golden_harness.py (made-up data, CI); tests/test_golden_keys.py (K-G1, K-G2, K-G3, K-R1, K-C1 from
  the private key file, skipped without AMW_TRADE_DATA; engine parts not reproduced are expected failures, Q84).

## 0.20.0: remaining gap items of orders 5-8 (prompts 6-9), reached from ew_engine.run

- O5 S1 / S2 / L1: `ew_engine.run_group` (+ `analyze.py --group`) runs related instruments together; every
  Policy.instrument_groups group gets the Comparison section (`ew_full.comparison_section`) in each member's Marathi
  tables; the engine's full report carries `compare_row` (ew_full.group_rows). `analyze_group` is kept.
- O5 K-J: input `wider_bars` -> the engine reads the series with the earlier bars and logs `wider_view` (both origins,
  origin moved, relabel log; Marathi "Wider view" table).
- O5 L2: a test drives `ew_engine.run` itself (no hand-set live state) to a drawn target zone, both directions, replay.
- O8 E6 / K-E6: `ew_ewp.measure_point` / `signed_depth` (orthodox_end / depth_from_orthodox): matrix depth, PR,
  velocity, overbalance and the count's whole-correction measure end at the orthodox end; the extreme so far while
  forming (`forming` passed from ew_full.matrices through span_readings / correction_matrix) (Q68).
- O8 F6: `ew_ewp.lesser_second_wave` on wave-2 matrix rows, wave 1's wave (ii) from `ew_full._prior_lower_second` (Q69).
- O8 F8: triangle counts' `time.apex` (`triangle_apex`) and a Marathi time-table line (Q71).
- O8 F10: `ew_ewp.wave4_extreme` -> `golden_division(..., p4_extreme)` in `extra_levels` (Q71).
- O8 F14: commodity wave-4 triangle -> F11 expects an extended fifth; `five_position` reports `phase` (new extreme or
  overlapping phases, context only) (Q70).
- O8 K-E4: `ew_ewp.after_motive` via `ew_readings.after_motive_labels` -> `full.after_motive` and a Marathi EWP-C0 line:
  the five after a complete impulse is "A or 1", the following three "B" (Policy.after_motive_newest, Q67).
- test_ew_m3_m6: the expanding-diagonal expectedFailure is now an explicit assertion that EWP-M2 FAILs.
- Tests: tests/test_ew_p58_final.py (synthetic, both directions), tests/test_ew_p58_final_keys.py (K-E4 / K-E6 keys).

## 0.19.0: remaining PARTIAL rows of orders 1-3 (build prompt, follow-ups 1 and 2)

- M3-d: I-R4 on the legs' read forms (`ew_rules.subdivision_forms`): waves 1 / 5 motive (a leading diagonal only as 1,
  an ending diagonal only as 5), wave 3 an impulse, waves 2 / 4 corrective; unread legs are not evidence (Q66).
- M3-l: `correction_net_retracement` (M3-NET): a complete zigzag / flat / triangle / combination must end beyond its
  start in its own direction (Q62).
- M5-c / INT-b: `advance_plans.projections` takes every role from the book set (`book_ratios`: waves 2 / 3 / 4, zigzag
  C, flat C by subtype, zigzag B as the band edges by B's form, flat B = A); the global ratio list is no longer read (Q63).
- M5-f: `ew_fib.triangle_thrust_for` / `contains_as_e`; `ew_engine.thrust` measures the larger triangle when the
  triangle is the E of a larger one in the ranked pool (`nested_e`).
- M6-e: `extension.degree_basis` and `ew_counts.extension_degree_check` expose the subwave vs next-higher-degree basis
  of the extension post-mortem (logic unchanged, Q64).
- M9-b: `ew_manage.detect_triggers` (a, b, c, d, f from closed bars / counts; e FAST_MOVE undefined, Q60);
  `ew_engine.tighten_triggers` fills `management[].tighten_triggers` for TRIGGERED setups (`setup.triggered_t`).
- INT-c: `screenshot_bundle.engine_context` -> report key `elliott_engine` (M4 score, M6 rank / agreement / flags,
  M5 levels, M7 setups on the recorded counts).
- INT-e: the "no cluster" line names the set tolerance (it said "not set" even with the owner's 8%); RSI lines show
  the period and whether it came from the input (Q3 / Q65).
- Order 2 item 8: clusters need >= 2 source swings, a level's source swing being its measured base (Q61).
- Order 3 item 6: OPEN_QUESTIONS Q5 / Q12 corrected to the owner's tolerances (fib_fit .05, cluster .08).
- Tests: tests/test_ew_orders_1_3_gaps.py (made-up numbers, bull and bear) for every row incl. the test-only rows
  M3-e/g/i/j, M4-d/f, M5-b, M8-b/c, M10-b, INT-d, T3, Q3 and the calibration script (book cases private, AMW_TRADE_DATA).
  No existing test or key changed; the 5 reference charts keep their primary / alternate, setups and clusters.

## 0.18.0: prompt 9 - additions from "Elliott Wave Principle" (Frost & Prechter), order 8

Source notes: trade-data `research/books/notes/notes_EWP_FrostPrechter.md` (IDs EWP-...). Gorman & Kennedy stays the base.
- Rules (`ew_rules`, FAIL with ID): E1 EWP-M2 wave 4 never retraces all of wave 3 (impulse and diagonal); E2 EWP-M3 ID on
  `wave_3_progress` (with the N2 band); E3 EWP-M4 wave 3 not the shortest in points AND percent of each start price
  (SPLIT = kept, `count.split`, weight x `Policy.split_penalty`); E4 EWP-C0 a five in a corrective position fails, a
  complete five is placed in the next larger reading before a trend call (`ew_readings.five_positions`,
  `elliott.full.five_position`); E5 EWP-K2 at most one zigzag in a double / triple three; E6 orthodox pivots per count
  (`count.pivots`).
- Guides (`scripts/ew_ewp.py`, weight only): F1 relabel "1-2, i-ii" candidates (`ew_counts.build`), F2 extension
  expectations (`Policy.equal_band`), F3 position / type frequencies (running flat never the primary while another count
  passes), F4 diagonal vs 1-2 series (`slowdown_ratio`), F5 alternation inside corrections, F6 depth refinements, F7
  double zigzag vs combination, F8 time equality + triangle apex window, F9 wave count, F10 ratio anchors joining the
  clusters (`elliott.ewp_levels`), F11 a-leg thrust (`elliott.thrust_a_leg`) and prolonged fifth, F12 targets monitor
  (`target_overshoot`; RECHECK re-ranks), F13 A decides the form, F14 `instrument_class` commodity targets / weight.
- OUT: EWP IDs in the matrix FAIL column, F-item + EWP id with their numbers in the "why" text (also a "कारण" column
  in the reading-matrix table, SPLIT result); a non-orthodox price extreme is drawn with a hollow marker.
- Changed behaviour: an expanding ending diagonal whose wave 4 retraces more than all of wave 3 now FAILs EWP-M2 (the
  synthetic review probe is an expected failure, Q52); a triple three with two zigzags now FAILs EWP-K2.
- Tests: tests/test_ew_prompt9.py (made-up numbers, every item), tests/test_ew_prompt9_keys.py (private K-E1 .. K-E17,
  trade-data fixtures/amw_keys/K-EWP.json). Open items Q51-Q58, Q-EWP-D.

## 0.17.0: prompt 7 (time analysis) and prompt 8 (book channels) gap items (audit of orders 6 and 7)

- T0: a duration over a screenshot candle whose column had to be estimated (touching candles split by `digitize`,
  candle flag `split`) is flagged APPROXIMATE (`ew_time.approximate_span`, `Policy.approximate_bars`, fed by
  `auto_chart`). K-T7 now also runs through the screenshot path: a blank x-gap between sessions adds no bar.
- T5: `ew_time.atp_series` compares every swing with the previous same-direction swing of the count (bar / price ratios,
  windows .618 / 1 / 1.618); the overbalance is also a guide (`time_overbalance`) next to the existing weight factor.
- T6: the divider passes on the end of wave 4 or, failing that, wave 2 (both ratios reported). T7: a degree break is a
  guide (`time_degree`) and triggers a relabel attempt (`ew_time.recompose` + `ew_guides.degree_relabel`: the smaller
  wave becomes a sub-wave, the recomposed pivots are judged by the book rules; report only, never a discard).
- T8: the diagonal reversal projection only after an ENDING diagonal; wave-5 bar projection in the report and panel.
  T9: `ew_time.velocity_ratio` (correction vs corrected wave) on waves 2 / 4, B and the whole correction.
- T10 / L1 / L2 / R: `ew_full.analyze` returns `time_live`; Marathi `time_table` (PR / TR side by side, velocity, live
  correction, ATP, degree breaks, bar-count projections); scenarios table shows its time windows; status panel
  "TIME live" and wave-5 bars lines; time windows drawn as light full-height vertical bands, also right of the last bar
  (overlay shape `vband`, bar pitch of the chart). H4: matrix rows carry T4-T7 and T9 (context: previous correction,
  complete impulse) via `ew_full.time_context`.
- CH4: ONE S3 definition (`ew_lines.s3_offset` / `s3_trigger`) used by the line event and the S3 setup; fix:
  `ew_setups.family` now maps the engine's own diagonal names (`leading`, `ending`), so the engine path builds S2-S4.
- CH-OUT: line tables in the engine's Marathi report and the screenshot `_MR.md` (`ew_lines.marathi_section`); lines
  drawn one bar right of the last closed bar, lighter (`next_value`); the zigzag channel's C target joins the prompt-6
  target zone as a member when it lies inside it (Q47).
- Tests: tests/test_ew_prompt7_gaps.py, tests/test_ew_prompt8_gaps.py (CH0 screenshot lines, CH6 types, K-L5 parallel,
  NIFTY 30m reference check from the private key REF-NIFTY30m-check: reproduction is an expected failure, Q35).

## 0.16.0: prompt 6 gap items (audit of order 5)

- Main gap: `ew_full.analyze` now builds the live state of its verified primary and the engine sets `engine["live"]`
  (I1-I3, J2): last price (last closed bar, or the screenshot's last-price label - off-screen keeps every plan WAIT),
  `ew_live.correction_state` with its target zone for a wave 4 forming as a zigzag (prior lower-degree fourth wave read from
  wave 3's own subwaves), the primary's projections ACTIVE / STALE and the next one, the forming motive leg's sub-count from
  the lower degree (`ew_live.forming_leg`, sub-wave rules checked; a provisional newest extreme is never a formed (iv)) and
  `ew_live.plans` at two degrees.
- C-4: named Policy numbers `ranking_top`, `support_floor`, `nesting_factor`, `falsified_factor`, `nesting_reject`,
  `matrix_contexts`, `matrix_max_spans`, `instrument_groups`, `compare_direction_scored`, `direction_disagree_factor`,
  `emphasis_weights`, `calibration_store`.
- N2: screenshot mode passes its pixel tolerance (in price) as `rule_tolerance`; the band also covers the triangle limits
  (T-R2) and diagonal lengths (D-R3) once a tolerance is set. N4: book emphasis words per guide (`GUIDE_EMPHASIS`, weights
  `emphasis_weights`, all 1.0 by default); the engine reads / records / reports the calibration store (replay-safe:
  only resolutions known at the cutoff). N5: the origin is VERIFIED only as a confirmed window pivot of the largest
  reading; `ew_readings.wider_view` / `relabel_log` log how the narrow view's labels read in the wider view (K-J).
- P2: after an extended fifth, the retracement targets include wave ii of the extension (when its subwaves were read).
  G1: at least three readings enforced. G2: every count a reading puts forward must nest in the next larger reading or it
  is not accepted (`not_nested` listed). Q1: the leader is also challenged by every alternate's price levels.
- H1 / H2 / H5: a matrix for every corrective span (2, 4, B, X, Y, Z) of the top pooled contexts and for the forming
  correction; each row carries its confirmation, weight and why (FAIL rows: their rule IDs); a composed leg's book guides
  are read and shown (`book_guides`, e.g. the W flat's B size).
- R1 / R2: scenarios of the forming correction with the prior lower-degree fourth wave; `ew_live.scenario_events` voids a
  scenario on a close beyond its void level, re-ranks and logs it. S1 / S2: `ew_full.analyze_group` compares each
  `instrument_groups` group side by side; the direction score effect is a Policy switch.
- K1 / K2: verification recomputes every leg ratio and checks the stored B / A, lists crossed projections as STALE, and
  checks the notation across degrees; a failed check relabels to the next count that passes (logged), else UNVERIFIED.
- L1: Marathi tables add all correction spans, scenario events, comparison, live state, plans, relabel and calibration.
  L2: the chart draws the target zone box with its measurements, the stale targets grey and the forming sub-count; the
  panel lists stale targets and the plans. Both are drawn even when the chart's own tracked primary is missing.
- Tests: tests/test_ew_prompt6_gaps.py (synthetic, both directions; K-F / K-G key variants with AMW_TRADE_DATA).

## 0.15.1: answer keys read from the private trade-data checkout

- Privacy (owner order AMW prompt 10+11): every answer-key value (book K1-K20, K-A, K-E, K-F, K-G, K-T1), the
  reference readings in OPEN_QUESTIONS and the book cluster cases of backtest/ew_cluster_calibration.py now live only in
  the private trade-data checkout (fixtures/amw_keys). Tests read them through `tests/private_keys.py`
  (`AMW_TRADE_DATA`, fallback `AMW_GOLDEN_DIR`) and skip without it; a neutral twin on made-up numbers covers each rule
  in CI. `tests/fixtures/ka_bars.py` builds the same expanded-flat bars from passed-in pivots (neutral by default).
  No engine change.

## 0.15.0: prompt 4 gap items (audit of order 4)

- A1.4 / A1.5: flat A / B "rarely a flat" guides tested; new guide `X_usually_zigzag` (X legs of doubles / triples; guide only,
  weights the ranking, never a rule). A3.6: `flat_c_position` tested per subtype; its regular-flat tolerance is now
  `Policy.flat_c_regular_tolerance` (same value).
- B4: relabel events and stale counts in the OHLC Marathi engine report (advance_plans.engine_lines). B5: retired setups keep
  frozen trigger / invalidation (`frozen_at`); the new count's setups carry their count and `armed_after_relabel`. B6:
  `ew_pivots.after_anchor` + engine `pivot_coverage` (range extremes and every swing after the primary's last anchor).
  B7: the last-price label is read from the price-axis pixels (`digitize.last_price_label`); off-screen -> every plan WAIT.
- E3: the wick-pixel check is `auto_chart.verify_anchors` (tested with a failing wick). E4: both lower degrees drawn
  (purple a-b-c, teal a'-b'-c'), unreadable legs marked "unverified".
- F1: screenshot mode also writes `<prefix>_Annotated.png` - the source scaled up (whole factor, >= 1800 px) with the
  Elliott + Fibonacci layers and the status panel under the plot (report["annotation"]; the six existing views unchanged).
  F2: thick primary with boxed labels, yellow gap boxes with their tag, the forming leg's lower-degree impulse with its
  orange sub-count invalidation and purple WATCH area (ew_live I3 wired to the engine as `sub_count`), grey retracements of
  the prior motive, green cluster box listing its measurements, off-chart levels in one boxed conditional note.
  F3: panel lines B/A, forming-leg state, STATUS per side (Sell / Buy), "RSI pane not on chart", pixel tolerance, "analysis
  only". F4: renderer draws zones before lines (a zone fill used to erase lines under it, e.g. the primary under the time
  box); labels keep their order; tests for label clearance of each other, the last bars and the price axis.
- New Policy defaults: OPEN_QUESTIONS Q36-Q41. E5 / F5 screenshot comparison skipped: the K-E source screenshot is not in
  trade-data (Q39).

## 0.14.0: AMW-BOT A3 - ATP's live-chart drawables from the plugin's own builders (no method change)

- atp_private/amw_a1 (the ATP bridge) now also returns the plugin's own chart items for each read: ew_overlay.items on the
  wave timeframe (counts, M5 levels and clusters, channels with light_from, triangle thrust, setups) and
  auto_chart.build_items (book projections on the wave timeframe; Demand-Supply, Market Structure and Trade Setup on the
  execution timeframe), on the closed bars up to as_of only. The bridge maps each item to an ATP concept key.
- No script logic, rule, threshold or drawing changed; only the version moves so installed copies stay in step.

## 0.13.0: prompt 8 - the book's channel / trendline engine (Gorman & Kennedy only)

- ew_lines (CH0-CH10): lines only through the count's own wave pivots, x = bar index, arithmetic price scale. Impulse:
  2-4 base, parallel through P3 (P1 when wave 3 is very steep), wave-5 target, redraw through P3 when wave 5 is well
  beyond the P1 parallel, throw-over, base-line break after wave 5. Diagonal: 1-3 and 2-4 lines, the contracting check
  (D-R3: lengths and converging lines), throw-over size (D-G1), S3 decisive close beyond 2-4. Zigzag: A-B base and end-A
  parallel, C target, C near / short / beyond the parallel, opposite-line break (Z-G4, the S13 correction-channel break).
  Triangle: A-C and B-D lines, type contracting / barrier / expanding (T-T1), E at / short of / beyond A-C (T-G3), B-D
  break after E (S11). Role reversal: after a collapse through a base line, the first touch back is reported
  (resistance / support). Flats, double / triple threes, multiple zigzags and X waves: no line ("no book channel for
  this form").
- Engine: `lines` (primary, alternate, and the motive count the primary correction corrects when one is ranked),
  `lines_log` (a relabel removes the old count's lines and builds the new count's), `channels` built from the book lines
  (base solid, parallel dashed, value at the last bar in the label); channel targets join the target clusters as one more
  anchor set. Every line event is guide evidence or an existing setup trigger, never a discard.
- Policy: `channel_well_beyond` .25, `decisive_close` 0, `channel_near` .10 (OPEN_QUESTIONS Q30-Q34; Q35 closed: a count that fails a rule gets no line, stated as fact).
- Completion evidence as guides (never a discard): zigzag `channel_break` (CH5, Z-G4: close back through the A-B base
  after C); `prior_channel_break` on a correction whose corrected impulse broke its 2-4 line after wave 5 (CH3: raises
  the counts that treat the impulse as complete); the impulse's own `channel_break` / `channel_fit` (throw-over) stay.
- Chart: the part of a channel line beyond the count's last pivot (the projection) is drawn lighter.
- Tests: K-L1 .. K-L8 and the completion guides (tests/test_ew_prompt8.py).

## 0.12.0: prompt 7 - time analysis (bar counts only, guide evidence only)

- ew_time: durations in bars (T0), price and time retracement with time windows .382 / .618 / 1.0 / 1.618 / 2.618
  (+/- max(2 bars, 10% of the corrected wave)) (T1), correction character PRICE / TIME / HYBRID / INCOMPLETE? (T2),
  form vs character (T3), alternation in time with the 4 / 2 bar ratio reported only (T4), alternate time projection and
  OVERBALANCED warning (T5), time dividers (T6), degree break (T7), the book's bar-count projections (T8), velocity (T9),
  the forming correction's time state (T10).
- Guides: time_depth_2 / time_depth_4 / time_alternation / time_divider on motive counts; time_depth / time_form on a
  correction after a complete motive count and on every reading-matrix row (depth passes in price OR in time). An
  OVERBALANCED count's weight is multiplied by `overbalance_factor` (never a discard). Scenarios carry their time windows
  and T10 shifts their weights.
- Report: PR / TR / time character in the matrix table and the status panel; the chart draws the time boxes of the last
  correction and its corrected wave and the time windows inside the drawn bars (no dates).
- Answer keys K-T1 .. K-T8 in tests/test_ew_prompt7.py; OPEN_QUESTIONS Q28.

## 0.11.0: prompt 6 - the full Elliott Wave engine (rules discard, guides rank, several readings, self-check)

- Book rule IDs on every FAIL (I-R1..4, D-R1..6, Z-R1/2, ZZ-R1/2, F-R1/2, T-R1/2, C-R1..3); EQUAL-AT-LIMIT band
  (`rule_tolerance`, kept with `at_limit_factor`) for I-R1, I-R3, Z-R2, ZZ-R2.
- Likelihood: weight % per span from the weighted guide balance, a "why" column, a calibration store (hit-rate per
  pattern / position after `min_calibration_cases`; re-weights guides only).
- Reading matrix: every corrective form x leg partition x position, ends included (the rest = the forming next wave),
  FAIL rows kept with their rule IDs; supplied labels tested as hypotheses (N1); character SHARP / SIDEWAYS, depth.
- Several readings (`reading_thresholds` 2 / 5 / 8 x equal-extreme merging on / off), AGREED / AMBIGUOUS, an iterative
  cross-check that falsifies a leader failing a rule in another reading (pass log, `stable_passes`, `max_passes`);
  origin UNVERIFIED at the chart edge.
- Live state: stale projections, the target zone from independent anchors, wave-5 projections, the forming leg's
  sub-count, plans at two degrees (armed only in their own zone; option structure type only), deep / sideways
  scenarios, the related-instrument comparison.
- Self-verification table (ratios, wick check, bars after the last anchor, rules re-run, origin, notation) and the
  Marathi tables; the chart panel shows weights %, rule IDs, READINGS and the target zone.
- The count's own read lower-degree legs now feed the guides (extension, truncation, third-of-third, gap position, wave-4
  depth, B form); a correction after a complete motive count reads that count's wave 4 as its depth target; the 2-4 line
  broken after wave 5 is completion evidence (`channel_break`); the extension post-mortem compares the extended wave's
  own subwaves; a reading's primary that is not one leg of a count in the next larger reading is NOT_NESTED (G2).
- Answer keys K-F .. K-N in tests/test_ew_prompt6.py; references/PROMPT6_PLAN.md; OPEN_QUESTIONS Q23-Q26.

## 0.10.1: K-E from real bars - the degree a chart is read at (owner 2 Dec: "use the data, backtest it")

- The chart is read at the LARGEST middle swing width (configured, or `Policy.degree_ladder` 5 / 8 / 12 / 16) that still
  shows at least `Policy.min_degree_swings` (9) swings - one five-wave move and its correction; lower = the next smaller
  width. On the K-E chart (NIFTY 15m) it reads the K-E answer key: expanded flat, B = a-b-c with b = expanded flat
  a'-b'-c', C forming; invalidation at B; C = A, 1.618 A and .618 A past A levels (window, width and prices: see the
  private key file K-E).
- A COMPLETED primary gives way once a count of the move after it exists (its last anchor is newer).
- Ranking: equal score -> simpler form, then end recency, then the count that starts earlier (explains more of the chart).
  A composed run prefers the simpler form, then more of its own legs verified.
- Not yet matched (OPEN_QUESTIONS Q21): the four-level cluster, c' in five waves and C (i)-(iii) labels (lower degree).

## 0.10.0: corrective-wave reading + automatic re-marking (prompt 4; supersedes prompt 3)

- Part A: `ew_compose` builds counts whose legs are runs of 3 / 5 legs validated at the next lower degree by position
  (root cause of the NIFTY 30m mis-marking: a three-leg B ending beyond the start of A was never proposed). Forms by
  position (triangle only as 4 / B of a zigzag / X of a double zigzag / last component), net direction of each composed
  leg, lower-degree labels. Live invalidation / confirmation for C forming; `forming_reading` expanded flat; diagonal
  lengths checked as soon as the wave exists. Guides: composed-leg subdivision, flat C position, gaps inside C,
  B of a flat not a flat; forming-C guides NOT_YET. Equal scores: simpler form, then more evidence.
- Part B: `ew_track` re-reads the counts at each pivot confirmation and the last closed bar; ACTIVE / COMPLETED /
  STALE / INVALIDATED from a post-anchor scan; relabel with margin + consecutive confirmation (no flip-flop); relabel
  log (old, new, trigger level / price / bar); stale counts; old setups retired as INVALIDATED; range extremes always
  pivots; screenshot "latest bars off-screen" keeps every plan WAIT.
- Part C: chart layout (solid primary with prices, dashed forming leg "?", thin sub-waves, invalidation and
  confirmation lines, "conditional" projections, grey stale counts, status panel, labels clear of the last bars).
- Part E: screenshot mode runs the full engine on extracted candles: axis snapped from read ticks, green / red candles
  preferred, price lines / dashed lines / label boxes / body-less strokes dropped, touching candles split, values
  APPROXIMATE; the engine as in OHLC mode; drawn anchors wick-checked ("unverified" otherwise); lower degrees drawn
  (a-b-c / (i)-(v), a'-b'-c' / 1-5). K-E waits for the clean source screenshot (OPEN_QUESTIONS Q21).
- Part D: `tests/test_ew_prompt4.py` (K-A NIFTY pivots, K-B forms by position both directions, K-C relabel and
  hysteresis, K-D replay). OPEN_QUESTIONS Q16-Q20.

## 0.9.2: guide score, flat B size, book wave-5 set, one pivot per equal extreme (owner follow-up 2)

- Guide score = (PASS - WARN) / evaluated guides (INSUFFICIENT_DATA / NOT_YET not evaluated); none -> 0. Shown as
  "met/evaluated, deviations" in the report and on the engine chart.
- New guide `flat_b_size`: PASS when B/A <= 1.382 x (1 + fib_fit_tolerance), WARN when larger (guide only).
- `advance_plans.projections` wave-5 group: .382 / .618 / 1.618 x net(1..3) and 1.0 / .618 x wave 1 only.
- `market.pivots` delegates to `ew_pivots` (equal extremes = one pivot at the later bar) for structure and zones.
  BANKNIFTY 20-session sample: the final A1 status, trade plans and the 4 trade-opportunity rows are unchanged; the
  structural-observation log has 1,332 rows instead of 1,326 (reversal / sweep events at equal extremes).
- Cluster band reference = the count's full price range. `backtest/ew_cluster_calibration.py` calibrates the
  tolerance on book clusters and a BANKNIFTY walk-forward (OPEN_QUESTIONS Q14); no live value is set.
- Regression: the synthetic impulse (waves 1-4) ranks primary over the flat when `fib_fit_tolerance` is set.
- Owner decision (1 Dec): `fib_fit_tolerance` = 0.05 and `cluster_tolerance` = 0.08 are the Policy defaults, so the
  synthetic impulse is primary by default and clusters form; the OHLC settings table lists both with their source.

## 0.9.1: one wave-count source for A1 (owner follow-up after the overseer check)

- `analyze.py` takes primary / alternate from `ew_counts.rank` and pivots from `ew_pivots` (equal extremes = one
  pivot). The legacy `wave_candidates` ranking (number of PASS rules + former-rule weights) is removed; analyst
  `hypotheses` are M3-validated, M4-scored and ranked by the same `ew_counts.rank`, and the engine's levels,
  channels, thrust and setups then follow those counts. Zone and structure logic unchanged.
- Count conflict = the non-FAIL primary and alternate imply opposite next directions (ew_counts `dual_plan`;
  an analyst's stated `next_bias` is used when given), no longer PASS counts only.
- Combinations: `double_three` / `triple_three` FAIL when every component is a zigzag (`not_all_zigzags`); such a
  structure is a double / triple zigzag, where "X not beyond the start of W" applies.
- Wave-5 levels from wave 1 (wave 3 extended): {1.0, .618} x w1 from P4 only; the .382 x w1 level is removed.
- M2 adds the newest 5-anchor window (waves 1-4 of a motive wave, A-D of a triangle) so wave-5 / E levels exist
  while the last wave forms; an incomplete structure's `anchor_count` is PENDING (FAIL once complete).
- Ranking (Q11): after rule status, counts with fewer INSUFFICIENT_DATA rules first (a diagonal needs a position,
  "never shape alone"), then guide score, recency, anchors.
- Answer keys K16 and K18. Engine chart: alternate levels and channels, price range widened to the key levels.
- BANKNIFTY 20-session sample vs 0.9.0: every A1 status, signal time, entry, retest and trade plan is unchanged;
  count conflict stays false in all five plans; only the reported alternate count labels differ.

## 0.9.0: Elliott-wave engine rebuilt per "Visual Guide to Elliott Wave Trading" (owner build prompt AMW_EW_BUILD_PROMPT)

New modules (scripts/), one policy object `ew_types.Policy` (C6):
- M1 `ew_pivots`: closed-bar pivots per degree (widths from the existing settings), equal extremes = one pivot.
- M2 `ew_patterns`: 4- and 6-anchor candidate windows for all 14 patterns, lower-degree subdivision evidence.
- M3 `ew_rules`: book RULE validator (I-R1..I-R3 strict, live wave-3 check, diagonal D-R1..D-R4, zigzag, flat,
  triangle T-R1..T-R3 live with fewer anchors, combinations C-R1..C-R3, every correction retraces), automatic
  invalidation per pattern and live limits. `waves.validate` is now a wrapper (legacy rule names kept).
- M4 `ew_guides`: book GUIDE scorer (alternation, slopes, extension, truncation, channel, depth, gaps, B bands,
  Fibonacci fit). Guides only score.
- M5 `ew_fib` + `ew_channels`: per-wave ratio sets, wave 5 never from wave-3 length, dividers, depth of
  correction, triangle thrust, independent-anchor clusters, bar counts (informational), channels and breaks.
- M6 `ew_counts`: primary + alternate (best non-FAIL count that differs), agreement flag, breach demotion,
  post-mortem flags.
- M7 `ew_setups` (S1-S14, dual plan OCO), M8 `ew_confirm` (RSI divergence on; MACD / candles switchable),
  M9 `ew_manage` (structural stop phases, levels only), M10 `ew_options` (structure + payoff maths, supplied
  premiums only). `execution_eligible` is always false.
- `ew_engine` (one entry point), `ew_overlay` (chart layers).

Integration: `analyze` returns `elliott`; its Fibonacci levels come from M5; the alternate is now the best non-FAIL
count (review H1). OHLC output adds a zoomed "Elliott Engine" chart per plan and an "Elliott engine" section in
Advance_Plans_MR.md. The A1 lifecycle is unchanged: on the BANKNIFTY 20-session sample every A1 status, signal
time, entry, trigger and trade plan equals v0.8.1; only the reported primary/alternate count labels differ.

Removed rules not in the book's rule list (see references/OPEN_QUESTIONS.md Q7-Q8): diagonal "wave 4 above wave-2
end", triangle "overlap", double-three "zigzag_limit".
