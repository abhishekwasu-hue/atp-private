# AMW A1 Advanced Chart & Trade Intelligence V2

The AMW A1 skill: Elliott Wave and Demand–Supply analysis of supplied charts or OHLC. It writes the
four independent plans (Intraday Buy/Sell, Swing Buy/Sell) and Marathi reports. It is analytical only:
broker execution is disabled and missing evidence means WAIT.

## Elliott engine: what it reads (v0.10.0)

- Corrective waves by position: a leg may be a run of three or five smaller legs (an expanded flat whose B is a
  zigzag, a wave 2 that is a double zigzag, a wave-4 triangle), checked with the book's rules for that position.
- The markings correct themselves: on every new closed bar each count is ACTIVE, COMPLETED, STALE or INVALIDATED;
  a crossed count is relabelled, the change is logged and noted on the chart, and old projections turn grey.
- A screenshot whose latest bars are off-screen keeps every plan at WAIT.
- v0.16.0 (prompt 6 gaps): the full engine now builds the live state of its verified primary - target zone, stale
  projections, the forming leg's sub-count and the plans at two degrees - plus a reading matrix for every correction span,
  scenario events when price chooses, related-instrument comparison, calibration from a store, and a relabel on a failed
  self-check; the chart draws the target zone box and greys the stale targets.
- v0.15.1: the answer-key tests read their values from a private trade-data checkout (`AMW_TRADE_DATA`) and skip
  without it; neutral twins on made-up numbers cover the same rules in CI.
- v0.15.0 (prompt 4 gaps): screenshot mode also writes `<prefix>_Annotated.png` - the chart scaled up with the status
  panel under it, gap boxes with their tag, the forming leg's sub-count with its invalidation and a WATCH area (not an
  entry), grey retracements, cluster boxes listing their measurements, off-chart levels in one conditional note; the
  last-price label is read from the axis pixels (open items Q36-Q41).
- Details: `skills/amw-a1-chart-analysis/references/usage.md` ("Corrective waves and automatic re-marking");
  open items with their defaults: `references/OPEN_QUESTIONS.md` (Q16-Q20).
- v0.13.0: the book's channel / trendline lines for each count (impulse 2-4 + parallel, diagonal 1-3 / 2-4,
  zigzag A-B + end-A parallel, triangle A-C / B-D), only through the count's own pivots; flats and combinations get
  no line. Rebuilt on every relabel. Details: `usage.md` ("Book channels / trendlines"); defaults: Q30-Q35.
- v0.17.0: time analysis complete (bar counts only, guide evidence only): PR / TR, character, ATP, dividers,
  degree breaks with a relabel attempt, live correction, windows as bands; one S3 definition; line tables in the report.
  Details: `usage.md` ("Time analysis"); defaults: Q28, Q47-Q50.
- v0.18.0 (prompt 9): additions from "Elliott Wave Principle" (Frost & Prechter; source notes in trade-data
  `research/books/notes/notes_EWP_FrostPrechter.md`, IDs EWP-...). New rules: wave 4 never retraces all of wave 3
  (EWP-M2), wave 3 beyond wave 1 (EWP-M3), wave 3 not shortest in points AND percent (EWP-M4, SPLIT kept with less
  weight), a five never a complete correction (EWP-C0), at most one zigzag in a double / triple three (EWP-K2); orthodox
  pivots (hollow marker for a non-orthodox extreme). Guides F1-F14 weight only; their IDs and numbers show in the "why"
  column. Gorman & Kennedy stays the base. Details: `usage.md` ("Frost & Prechter additions"); defaults: Q51-Q58.
- v0.19.0: remaining gap items of orders 1-3: I-R4 on leg forms, net retracement of every complete correction, book
  ratio sets only in the plans, nested-E triangle thrust, source-swing clusters, tighten-trigger detection, the
  screenshot bundle's engine section, RSI period source. Details: `usage.md` ("Orders 1-3 gap items"); defaults: Q60-Q66.
- v0.20.0: remaining gap items of orders 5-8, now reached from the engine run: related instruments in one run with the
  Comparison table (`ew_engine.run_group`, `analyze.py --group`), the wider view (`wider_bars`) with its relabel log,
  orthodox measuring ends, the lesser second-wave depth guide, the triangle apex window, wave 4's extreme as a golden
  division point, the commodity wave-4 triangle and overlapping phases, "the following three is B". Details: `usage.md`
  ("Orders 5-8 final gap items"); defaults: Q67-Q72.
- v0.21.0: prompt 10/11 stage S1, the book golden-case harness: book-chart extraction (OCR axis, semilog, masks),
  per-case scoring, scoreboard / PNGs / Marathi report, Gorman replay, the confusion-pair deciding level in every
  report (`deciding`), the regression gate (`scripts/golden_gate.py`) and the nearest book examples
  (`nearest_examples`). Private data only from AMW_GOLDEN_DIR / AMW_TRADE_DATA; defaults: Q73-Q88.

## Claude Code (auto-update from this repository)

Run this once on the laptop; the repository is private, so it uses your git login:

```bash
claude plugin marketplace add abhishekwasu-hue/atp-private
claude plugin install amw-a1-chart-analysis@atp-private
python3 -m pip install Pillow jsonschema
```

Turn on auto-update in a session: `/plugin` → Marketplaces → `atp-private` → enable auto-update.
Auto-update is off by default for this kind of marketplace. Once it is on, Claude Code refreshes
the marketplace after your first message of a session, within about ten minutes, and installs any
new plugin version merged to `main`.

To update right away instead:

```bash
claude plugin marketplace update atp-private
claude plugin update amw-a1-chart-analysis@atp-private
```

Then run `/reload-plugins` or start a new session.

If the laptop has no GitHub SSH key, set `CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1`, because background
updates do not fall back to HTTPS on their own.

Invoke the skill with `/amw-a1-chart-analysis:amw-a1-chart-analysis <chart or OHLC file + request>`.

## Claude App (claude.ai web, desktop or mobile)

Uploaded skills do not update from GitHub; each new version has to be uploaded again.
Every CI run builds the ZIP from that commit: open the run → Artifacts → `AMW_A1_Claude_App_Skill`.
To build it locally instead, run `python plugins/amw-a1-chart-analysis/build_app_zip.py`.

Upload it on claude.ai web or desktop: Customize → Skills → Upload skill. Mobile cannot upload.
Replace the older copy so that only one is enabled.

## Releasing

Every change under `plugins/amw-a1-chart-analysis/` must bump `version` in `.claude-plugin/plugin.json`.
The same number goes in `plugin.json`, `.codex-plugin/plugin.json`, and `strategy_version` in
`scripts/signals.py` and `scripts/ohlc_pipeline.py`. CI enforces this; installed copies never see
an unbumped change.

Do not put a version in the marketplace entry.
