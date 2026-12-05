---
name: amw-a1-chart-analysis
description: Analyze trading charts, screenshots or OHLC data by combining Elliott Wave and demand/supply zones for AMW A1 pullback and retest confirmation. Use for NIFTY, BANKNIFTY or other instruments when asked for wave counts, zigzag versus flat, diagonals, zone validity, or bullish and bearish setup analysis in Marathi or English.
---

# AMW A1 Chart Analysis

## Any uploaded chart: run the full engine automatically (do this first)

When the user uploads a chart image, do not stop at a visual read.
1. Read four things from the image:
   - the timeframe;
   - the price pane box `[left, top, right, bottom]` in pixels (candles only; leave out the axis and any empty space after the last candle);
   - at least three price-axis values with their approximate pixel y, in ascending price, and the axis strip box
     `axis_box` [left, top, right, bottom] (the plugin snaps each value to its label's exact pixel row);
   - whether the last candle is closed (default: not known);
   - whether the chart's scroll-to-latest control is visible (`scroll_to_latest_visible`) and the header / last-price
     label value (`last_price_label`): either one off the last visible candle means the latest bars are off-screen,
     and every plan stays WAIT.
2. Write them to `chart.json` (keys: `source`, `instrument`, `timeframe`, `plot`, `price_axis`, `last_candle_closed`,
   `axis_box`, `scroll_to_latest_visible`, `last_price_label`).
3. Run `python3 "<skill folder>/scripts/analyze.py" chart.json --chart-output OUT`.

The plugin then works out the rest itself:
- It finds every candle from its colours.
- It runs the full engine: the owner's zone policy, broken-zone states (spring / flip / dead, swap levels), structure across the whole chart, Elliott counts with the book projections, and A1 discovery.
- It draws ONE chart on the original image (`*_Chart.png`): wave labels by degree (yellow larger, violet forming), book
  channel lines, retracement / target levels right of the last bar, invalidation and confirmation lines, at most two zones,
  and a short panel below the chart.

Show the one chart, then the Marathi report `*_MR.md` (tables only). The old layer PNGs (Structure, Zones, Waves, Setup,
Fibonacci, Combined, Annotated) are produced only with `"debug_layers": true` in the config (tests / debugging); never
show them to the user.

Always say these limits:
- prices are screenshot estimates (± about one pixel);
- candle times are not read;
- the last candle is dropped unless it is known to be closed;
- zones close to the policy thresholds can differ from what true OHLC gives;
- no confirmed entry comes from a screenshot alone; ask for OHLC to confirm.

Read [the source study](references/market-structure-study.md) for pattern definitions, competing conventions, zone geometry and source provenance. Apply this workflow to the supplied data. Treat the combined workflow as AMW analysis. Attribute each book's own criteria separately when comparing methods.

1. Establish instrument, exchange, spot or futures, timeframe, as-of time and whether the latest candle has closed. Use only visible, supplied, or independently verified evidence. Label stale or unavailable inputs. Use 1H or 30m for intraday context, 15m for setup structure and optional RSI, and 5m for trigger by default when supplied. Honor the user's timeframes. Preserve native chart timestamps and distinguish a pivot's occurrence from its confirmation.
2. Read confirmed HTF swing structure and classify trend or range. Give the preferred Elliott count, a plausible alternate when supported, degree, confirmed anchors and what price action would invalidate each. Enforce mandatory pattern rules before applying Fibonacci, alternation or channeling. Treat partial structures as provisional. Wait when materially plausible alternatives disagree on direction. Do not label an ending diagonal from a wedge alone.
3. Map supporting demand or supply using a confirmed departure and a consistent base boundary convention. State timeframe, formation, proximal/distal prices, freshness, retest count when observable, and violation evidence. Mark the nearest active opposing zone across the available relevant timeframes. Report measured clearance only with readable prices and valid zone coverage. Treat Fibonacci confluence as supporting evidence, without double-counting equivalent measurements.
4. Require a pullback to the mapped area, a directional closed-bar break of local structure, and a subsequent retest with a closed directional confirmation. For bullish setups, require a close above the relevant local lower high and a retest that defends the frozen level. For bearish setups, mirror at the local higher low. A touch, wick, unfinished candle or immediate breakout leaves the setup WAIT. RSI divergence, when available and confirmed at matched pivots, is supporting evidence unless the user specifies it as mandatory.
5. Return one status. Use INVALIDATED if a previously identified setup breached its stated rule. Use NO_SETUP if the available evidence rules out the setup. Use WAIT if essential evidence is missing, the count is unresolved, clearance cannot be established or the retest is pending. Use SETUP_CONFIRMED and A1 only when all required evidence agrees, the invalidation can be read, and the first opposing zone leaves adequate space under the user's criteria. When no opposing zone lies ahead, the setup is not blocked: it is a trade with the structural stop and a target at the owner's reward/risk of 1:3 (`no_target_reward_risk`, owner decisions, 1 Dec). Missing zone evidence is different and still means WAIT. Ask for required inputs when they are unavailable rather than inventing prices, minimum clearance, final candles or RSI values. If no minimum clearance criterion is supplied, give measured space, zone context and an explicitly qualitative judgment. Ambiguous clearance remains WAIT.
6. For historical charts, hide candles and higher-timeframe information unavailable at the evaluation timestamp. Separate subsequent outcomes from the original analytical decision. Use date, instrument and source for any fetched market facts. Report no projected performance from the study alone. Treat spot and derivative instruments separately and require actual derivative data for conclusions about premiums or fills. Keep the workflow analytical and never submit transactions.

## Response

Reply in Marathi unless the user asks otherwise. Lead with side and status. Then show as-of/timeframes; structure and primary/alternate count; supporting and opposing zones with clearance; closed trigger/retest and optional RSI evidence; invalidation; and the next observable condition that would change the status. Mark which details are observed, inferred, or unavailable. For a screenshot, distinguish a readable plotted value from an approximate visual estimate.

## Executable analysis

Use the bundled [input and usage reference](references/usage.md). With an executor, call `python scripts/analyze.py INPUT.json` from the skill directory for rules and evidence. Add `--marathi` for the formatted decision. Use the same input and an earlier `--replay` cutoff to reproduce an earlier closed-bar snapshot. Keep setup anchors and invalidation frozen as originally recorded.

For an OHLC chart, pass the available timeframe series, each indexed by actual close time. Supply existing indicator samples and zone policy when available. Never fill required gates with a guessed PASS. For an image, inspect the original chart, calibrate readable ticks, and pass observed candle pixels for provisional hypotheses. Document uncertainty where a candle date, close, or internal subdivision is unreadable. Only conclude Running Flat after checking a completed C with validated subdivisions.

When asked to mark a chart, use the original image with stable plot coordinates and choose the requested annotation layer. Show an alternate only when its anchors and structure are independently supported. Summarize with the Marathi decision fields, and put rule evidence in a collapsed details section when the client supports it.

## Full-chart review required on every chart

Before choosing a count, inspect the entire visible history from the first readable candle to the last, using at least three contiguous chronological sections. Zoom or crop the source for inspection if needed. Establish the broader trend, range or transition, then the last material expansion and correction, then the current break, reaction or retest. Relate the current swing to earlier structure and state what changed. Do not limit the analysis to the right edge. A 4H chart can show broader visible 4H context. Label Daily or Weekly as unavailable unless supplied.

For each structural conclusion, identify the relevant swing or close and approximate location. Compare a structurally plausible primary and alternate interpretation when supported. Explain which rule rejects an attractive but invalid alternative. If subdivisions cannot be read, identify the missing evidence and keep the count provisional. State current, unresolved, and invalidated separately. Read RSI and volume panes when present, using corresponding price and indicator pivots. An indicator's printed Bull/Bear tag alone is insufficient evidence.

For screenshots, run [chart review and export](references/chart-review.md). Visually resolve each mark on the actual candle at zoom and cross-check the wick pixel through the bundled review script. Only then annotate that anchor. Give observed bars and projection lines different styles. When a zone's base and departure cannot be seen, say potential area or omit it. Do not present the word “Major” as a grade without a structural reason from the visible chart.

A supplied chart calls for **both** the expert review and an annotated original PNG by default, even if the request simply says analyze. Mark earlier structure as well as the current setup where readable. Display the PNG inline and provide a working download or file attachment when supported. Verify the export opens and matches the original dimensions. When given an already marked screenshot, use markings only as hypotheses and request the clean input if they hide candles. If export or anchor verification is unavailable, explain exactly which marks could not be verified and what can still be concluded. Never claim a generated image or download exists without checking it.

Lead with a short Marathi decision and the exact next observable confirmation. Below it show a compact Early / Middle / Recent structure table, primary and alternate counts, zone evidence, and the gates still pending. Show prices as approximate visual readings when calibrated. If a source is too compressed for a detailed count, still report the readable broader structure.

## AMW A1 Advanced Chart Intelligence V2

Read [V2 evidence and execution](references/v2.md). Use the executable evidence before describing a count. For each material provisional label, give its proposed role, visible internal pivots, candidate subdivision pattern, passed and unverified rules, alternative, and the next observed confirmation or invalidation. Use explicit states and omit bare question marks. Explain independently why B could be a correction. A three-leg silhouette does not establish a Zigzag or a Flat.

Present Swing and Intraday separately, with their own context, refined area, trigger, retest, structural stop, opposing clearance, T1–T3 and reward/risk where measurable. Mark missing execution timeframes and keep each plan at WAIT until its own evidence is sufficient. Select or omit targets based on actual structure. Show the one chart (`*_Chart.png`) for a screenshot, then the Marathi report. Use conditional styling for projections. Read the chart across its full visible history before selecting setups.

## Trade opportunity contract

Use `python scripts/analyze.py evidence.json --signals` for the versioned analytical JSON contract. Show the highest validated grades first, marking the difference between a watch candidate and a closed-candle confirmed setup. Use only confirmed data for numerical entries and explain external risk blocks. Add a Marathi summary table with category, side, wave, trigger, retest, stop, targets, R:R and lifecycle. Explain any conflicting directions as independent timeframe hypotheses. Read [signal usage](references/signals.md).

## OHLC to chart, analysis and signals

For actual candle data, prefer `python scripts/analyze.py input.json --ohlc-output output`. It creates original candle charts and a validated combined report. Use [OHLC input and aggregation](references/ohlc-pipeline.md). Show supported charts and timeframe gaps, then confirmed and pending pullback setups. Missing source bars or unverified indicator gates keep confirmation pending.

## Evidence views are part of the analysis output

For screenshots, prepare the wick-checked evidence config and call `python scripts/analyze.py config.json --screenshot-output output`. This generates the one chart (`*_Chart.png`) plus validated analytical records; show the one chart, then the Marathi report (the separate Wave, Fibonacci, Structure, Demand–Supply, Intraday and Swing PNGs only with `"debug_layers": true`). Calibrate linear or logarithmic scale from readable ticks before computing approximate levels. List any output layer blocked by input quality. Attach the verified outputs, and explain what is conditional. For OHLC use `--ohlc-output` to emit derived views with the report.

When a readable clean screenshot shows a recognizable base and departure, pass verified `visual_zones` to the screenshot runner so the user can see potential Demand and Supply rectangles. Follow [chart review](references/chart-review.md). Read the [original Elliott Wave source study](references/market-structure-study.md) for mandatory rules, pattern conventions and subdivisions before interpreting wave labels.

For the screenshot output, show the report's conditional Elliott C projection levels and approximate Long/Short references separately for Intraday and Swing. Show visual Demand/Supply zones when the runner verifies the supplied base and departure. For a missing zone say unavailable. Swing references derived from the visible chart are context markers, and do not establish a swing zone or an entry. Show WAIT and the missing timeframes or retest evidence.

For advance planning, use the four explicit Intraday Long/Short and Swing Long/Short records from `advance_plans` and present them in the main Marathi response even at WAIT. Attach the generated Marathi plan and annotated charts. Read primary and independently anchored alternate `wave_projections`, including off-chart levels. Give projected prices and WATCH areas as conditional evidence. Only use source-timeframe references for a screenshot without higher-timeframe evidence. Keep those references in the separate chart-references section, never in a Swing row; show Swing Buy and Swing Sell as WAIT with empty levels until Daily/4H context and 1H execution evidence exist. Show each plan's execution timeframe, keep watch area, trigger and confirmed entry separate, and label a distance to an unverified zone as visual distance. See the v0.4.8 contract in [chart review](references/chart-review.md).

## Plan vocabulary and safety (always apply)

Keep four different things apart in every plan and in the Marathi summary:
- **Structure reference** (`reference_level`): a swing level for context. It is not a zone and not an entry.
- **Watch zone** (`planned_area`, kind WATCH_AREA or ZONE_PROJECTION_CONFLUENCE): where price is to be observed. Projected Elliott levels are conditional.
- **Trigger**: the frozen local-structure level that needs a closed-bar break after the pullback into the watch zone.
- **Confirmed entry**: exists only when lifecycle reaches CONFIRMED, meaning pullback, then a closed break, then a LATER closed directional retest that defends the broken level. A touch, wick, unfinished candle or a break and retest inside one bar is never an entry. Entry stays null otherwise.

Always present all four independent plans (Intraday Buy, Intraday Sell, Swing Buy, Swing Sell) in Marathi, each with its own status, even when all are WAIT. The four plans are the `advance_plans` records of `--ohlc-output` (OHLC) or `--screenshot-output` (screenshot); `--signals` alone does not emit them. Missing or unverifiable evidence means WAIT. Never fill a missing gate with a guess. Conflicting directions are independent timeframe hypotheses, not a contradiction. Broker execution is disabled: `execution_eligible` is always false, there are no orders, no broker calls and no position sizing. This is analysis only, not investment advice.

## Running the scripts

Requires Python 3.10+; PNG export needs `Pillow` and signal validation needs `jsonschema` (`requirements.txt`). Without them the analysis JSON still runs, and each blocked output must be named as unavailable, never implied.

- **Claude Code (plugin):** `python3 "${CLAUDE_SKILL_DIR}/scripts/analyze.py" INPUT.json [--marathi | --signals | --ohlc-output DIR | --screenshot-output DIR]`. Write outputs to a folder in the current project, not inside the plugin folder.
- **Claude App (uploaded skill):** find the uploaded file (usually under `/mnt/user-data/uploads`) and this skill's folder with `SK=$(dirname "$(find / -path '*amw-a1-chart-analysis/scripts/analyze.py' 2>/dev/null | head -1)")/..`; never assume a laptop path. If a module is missing, try `pip install Pillow jsonschema`. Save outputs to `/mnt/user-data/outputs` when it exists.
- For OHLC or CSV input build the JSON described in `references/usage.md` and `references/ohlc-pipeline.md`; for a screenshot follow `references/chart-review.md`. Never invent bars, RSI values or zones.
- The ATP bridge (`atp_zone_settings`, `scripts/atp_adapter.py`) needs a private ATP backend that is not part of this skill; use supplied zone records or the bundled zone policy instead.
