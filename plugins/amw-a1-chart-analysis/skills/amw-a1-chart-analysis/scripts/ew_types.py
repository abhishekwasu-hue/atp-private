"""Shared types, the one policy object and small geometry helpers for the Elliott-wave engine (M1-M10).

Source of truth: trade-data research/books/notes/notes_VisualGuideEW_IMPLEMENTATION.md (Visual Guide to Elliott
Wave Trading, Gorman & Kennedy). Constraints: closed bars only, no clock/day logic (bar counts only), no R:R
filters / sizing / orders, RULE fails a count, GUIDE only scores, missing evidence = INSUFFICIENT_DATA.

Status words
  rules:  PASS | FAIL | PENDING | INSUFFICIENT_DATA        (FAIL rejects the count)
  guides: PASS | WARN | INSUFFICIENT_DATA                    (never rejects)
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from math import isfinite
from typing import Any

PASS, FAIL, PENDING, INSUFFICIENT = "PASS", "FAIL", "PENDING", "INSUFFICIENT_DATA"
WARN = "WARN"
# Prompt 6 N2: a rule level met within Policy.rule_tolerance - kept, flagged, weight reduced (never a FAIL).
EQUAL_AT_LIMIT = "EQUAL_AT_LIMIT"
# Prompt 9 E3 (EWP-M4): wave 3 shortest in points but not in percent (or the reverse) - kept, flagged, weight reduced.
SPLIT = "SPLIT"
HIGH, LOW = "HIGH", "LOW"

# Book ratio sets per use (App. A); no global list (review L2).
RATIOS = {
    "retrace_w2": (.5, .618, .786),           # wave 2 of 1: deep, focus .618
    "retrace_w4": (.236, .382, .5),            # wave 4 of 3: shallow, focus .382 (.236 acceptable)
    "w3_of_w1": (1.618, 2.618),                # from P2
    "w5_of_net13": (.382, .618),               # from P4; 1.618 when wave 5 is extended
    "w5_of_net13_extended": (1.618,),
    "w5_of_w1_w3_extended": (1.0, .618),       # from P4 when wave 3 is extended
    "net35_of_w1_w1_extended": (.618,),        # from P2 when wave 1 is extended
    "zigzag_c_of_a": (1.0, .618, 1.618),       # from P_B
    "beyond_end": (.618,),                     # "C ends .618 A beyond A's end" (also Y beyond W)
    "dzz_y_of_w": (1.0, .618, 1.618),          # from P_X
    "flat_c_of_a": (1.618,),                   # expanded flat C, from P_B
    "flat_b_of_a": (1.236, 1.382),             # expanded flat B, from A's end
    "triangle_leg": (.618, 1.618),             # contracting / expanding alternate legs
    "divider": (.618, .382, .5),               # wave-4 start/end as golden / half point of 0->5
    "bars_w5_of_w13": (.382, .5, .618),        # bar-count projection (informational)
}
# Zigzag B retracement of A by the form of B (book table A.21), as fractions.
B_BANDS = {"zigzag": (.50, .79), "triangle": (.38, .50), "running_triangle": (.10, .40),
           "flat": (.38, .79), "combination": (.38, .50)}


@dataclass(frozen=True)
class Pivot:
    """One confirmed swing extreme. `known` = close time of the bar that confirms it (no look-ahead)."""
    idx: int
    t: int
    known: int
    price: float
    kind: str          # HIGH | LOW
    degree: str        # higher | middle | lower

    @property
    def side(self) -> int:
        return 1 if self.kind == HIGH else -1


# Prompt 6 N4: guide weights (a guide not named weighs 1.0). The calibration store (ew_likelihood) re-weights them from
# measured hit-rates, and the owner may set them (Policy.guide_weights). Calibration never touches a rule.
GUIDE_WEIGHTS: dict = {}
# Prompt 6 N4 "book emphasis": the emphasis word the book notes attach to each guide (notes_VisualGuideEW_IMPLEMENTATION
# guide tables: I-G4, Z-G1, Z-G4, ZZ-G1 / C-R3, F-G1, F-G2, D-R2). The book gives words, not numbers: the weight of each
# word is Policy.emphasis_weights (OPEN_QUESTIONS Q42). A guide without an emphasis word weighs 1.0.
GUIDE_EMPHASIS: dict = {
    "c_beyond_a": "almost always",            # Z-G1
    "wave_4_overlaps_wave_1": "almost always",  # D-R2 (a guide in the book's own words)
    "slope_w2_vs_w1": "usually",              # I-G4
    "X_usually_zigzag": "usually",            # ZZ-G1 / C-R3
    "flat_b_min": "usually",                  # F-G1
    "flat_B_at_least_flat_min": "usually",    # F-G1 (the M3 copy)
    "slope_c_vs_a": "usually",                # F-G2
    "channel_break": "often",                 # Z-G4
}

@dataclass
class Policy:
    """Every threshold the book leaves unquantified, in one place (C6). None = not set by the owner:
    the dependent check returns INSUFFICIENT_DATA instead of guessing (Q5)."""
    # M1: pivot widths per degree, reused from the plugin's existing settings (Q2): external / pivot / internal.
    degree_widths: dict = field(default_factory=lambda: {"higher": 5, "middle": 2, "lower": 1})
    # M2
    candidate_windows: int = 3            # last N pivot windows per pattern size (the plugin's existing value)
    # M2 leg composition (prompt 4, A2): a leg may be a run of 3 or 5 consecutive legs that validates at the next lower
    # degree, recursively up to this depth (0 = consecutive windows only). Composed windows span at most
    # compose_max_legs middle-degree legs (bounds the search; the book gives no number).
    max_compose_depth: int = 2
    compose_max_legs: int = 11
    # Prompt 4, B3: a live (ACTIVE) primary is relabelled only when a challenger outranks it by more than
    # relabel_margin guide-score units on relabel_confirm consecutive evaluations (hysteresis, no flip-flop).
    # track_evaluations = how many of the newest pivot confirmations are replayed to keep that state.
    relabel_margin: float = .25
    relabel_confirm: int = 2
    track_evaluations: int = 12
    # Prompt 4, B7: a header / last-price label further than this many pixels (x the screenshot's price resolution)
    # from the last visible candle's range means the latest bars are off-screen.
    screenshot_price_tolerance_px: int = 3
    # Prompt 4 gaps (OPEN_QUESTIONS Q36-Q40). B7: the chart's last-price label read from pixels: a box in the price-axis
    # strip whose rows are filled with a candle colour over at least `price_label_min_fill` of the strip width, and whose
    # height in pixels lies inside `price_label_height_px`. A3.6: a regular flat's C ends "slightly" beyond A's end or
    # within `flat_c_regular_tolerance` x A of it. F2: the prior motive's retracement ratios drawn grey. F1: the screenshot
    # annotation is scaled up to at least `annotation_min_width` pixels wide (whole multiples of the source).
    price_label_min_fill: float = .6
    price_label_height_px: tuple = (8, 40)
    flat_c_regular_tolerance: float = .1
    prior_retracements: tuple = (.382, .5, .618)
    annotation_min_width: int = 1800
    # K-E (owner 2 Dec, real NIFTY 15m): the chart is read as one unit at the LARGEST middle-degree swing width (of the
    # configured one and these) that still shows at least `min_degree_swings` swings - about one five-wave move and its
    # correction. The lower degree is the next smaller width, the higher twice the chosen one. Empty ladder = the
    # configured degree only.
    degree_ladder: tuple = (5, 8, 12, 16)
    min_degree_swings: int = 9
    # Prompt 6 N2: a RULE level met within this many price units (screenshot mode: the pixel tolerance converted to
    # price) is EQUAL-AT-LIMIT - kept, flagged, its weight multiplied by `at_limit_factor`; beyond it the rule FAILs.
    # Prompt 7 Part T (time, bar counts only; guide evidence): a correction is shallow in price below `shallow_pr`, long
    # in time from `long_tr` (time / corrected-wave bars); a time window is +/- max(`time_window_min_bars`,
    # `time_window_frac` x its base); two adjacent waves below `degree_ratio` of each other in price AND bars cannot be of
    # one degree; an OVERBALANCED correction multiplies the weight of the counts that assume the trend continues by
    # `overbalance_factor`.
    shallow_pr: float = 0.382
    long_tr: float = 0.618
    time_window_min_bars: int = 2
    time_window_frac: float = 0.10
    degree_ratio: float = 1 / 3
    overbalance_factor: float = 0.75
    # Owner G0 round 1 (prompt 6 H4 flat guide): a flat whose B retraces less than `flat_min` of A has its weight
    # multiplied by `flat_short_b_factor` (a guide, never a discard); the B % is reported with the reading.
    flat_short_b_factor: float = 0.75
    time_scenario_factor: float = 1.25
    # Prompt 7 T0 (screenshot mode, data not a threshold): bar times whose candle column the screenshot could not read
    # cleanly (touching candles split at the thinnest column, digitize "split"); a duration over one is APPROXIMATE.
    approximate_bars: tuple = ()
    # Owner Q27: the most finer-degree legs one count may span when every leg is read at one finer pivot set.
    finer_max_legs: int = 25          # T10: the scenario a forming correction's time evidence favours
    rule_tolerance: float = 0.0
    # Prompt 6 G1 / Q2: the pivot readings of the same bars (pivot widths, small to large; each is run with equal-extreme
    # merging on and off), and the cross-check loop's stop: the ranking unchanged for `stable_passes` passes, or
    # `max_passes`. merge_equal_extremes: equal adjacent extremes merge into the later one (the engine's M1 rule).
    reading_thresholds: tuple = (2, 5, 8)
    merge_equal_extremes: bool = True
    stable_passes: int = 2
    max_passes: int = 6
    at_limit_factor: float = 0.5
    # Prompt 6 N4: guide weights (book emphasis; 1.0 when not named) and the calibration store's minimum resolved
    # cases per pattern / position before a measured hit-rate is reported or used to re-weight guides.
    guide_weights: dict = field(default_factory=lambda: dict(GUIDE_WEIGHTS))
    min_calibration_cases: int = 20
    # N4: the weight of each book emphasis word (GUIDE_EMPHASIS); used while `guide_weights` is empty (an owner-supplied
    # `guide_weights` replaces them). `calibration_store`: the JSON-lines file of resolved counts (None = no store); the
    # engine reads its re-weighted guides and its hit-rate report, and records each count it sees resolved.
    emphasis_weights: dict = field(default_factory=lambda: {"almost always": 1.0, "usually": 1.0, "often": 1.0})
    calibration_store: str | None = None
    # C-4 (prompt 6 gaps, OPEN_QUESTIONS Q42): the cross-check's named numbers. `ranking_top`: how many leaders must keep
    # their order for "ranking unchanged" (Q2); pooled weight = mean share x (support_floor + (1 - support_floor) x
    # support); `nesting_factor`: weight cut of a count not nested in the larger reading when `nesting_reject` is off;
    # `falsified_factor`: weight cut per reading / alternate that falsifies the leader (Q1).
    ranking_top: int = 3
    support_floor: float = .5
    nesting_factor: float = .5
    falsified_factor: float = .5
    # G2: a reading's count that does not fit as one leg of a rule-passing count of the next larger reading is not
    # accepted (it leaves the pooled ranking); off = it stays with its weight x nesting_factor.
    nesting_reject: bool = True
    # H1 / H2: how many pooled counts (higher-degree contexts) and how many spans in all get a reading matrix.
    matrix_contexts: int = 4
    matrix_max_spans: int = 12
    # S1 / S2: related instruments analysed in one run ({group: [instrument, ...]}); direction agreement is context
    # only unless `compare_direction_scored` is on - then a count whose direction disagrees with the group's majority
    # has its weight multiplied by `direction_disagree_factor`.
    instrument_groups: dict = field(default_factory=dict)
    compare_direction_scored: bool = False
    direction_disagree_factor: float = .5
    # M3 / M4 tolerances (existing plugin values: equal_tolerance .02, flat_min .90)
    equal_tolerance: float = .02          # "about equal / about the same level", as a fraction of the reference leg
    flat_min: float = .90                 # flat B retracement guideline
    extension_ratio_fallback: float = 1.618   # used only when subwaves are missing; labelled FALLBACK
    steep_wave3_ratio: float | None = None    # "very steep wave 3" -> channel through P1 (Q5: unset)
    # Prompt 8 (book channels, OPEN_QUESTIONS Q31-Q34): "well beyond" the P1 parallel (redraw through P3), as a fraction
    # of the channel's width at P5; "decisive" close beyond a diagonal's 2-4 line, as a fraction of wave 5's length
    # (0 = any closed bar beyond it, the notes' reading); "near" (C at the zigzag parallel, E at the A-C line) and the
    # role-reversal "collapse" / "touch", as a fraction of the channel's width.
    channel_well_beyond: float = .25
    decisive_close: float = 0.0
    channel_near: float = .10
    # M4 / M5 fits
    # Owner decision (1 Dec): 0.05 of the base length. None -> Fibonacci fit INSUFFICIENT_DATA.
    fib_fit_tolerance: float | None = .05
    # Fraction of the reference swing (v0.9.1, notes_FibDecks C2): band = cluster_tolerance x |reference swing|,
    # a cluster needs at least 3 levels from at least 2 source swings. Unset -> clusters not formed (Q5 / Q12).
    # Owner decision (1 Dec): 8% (calibration: 7.98% captures all four 3-level book clusters). None -> no clusters.
    cluster_tolerance: float | None = .08
    # M7
    trigger_buffer: float = 0.0           # price units beyond a structural level (book: "a few ticks")
    break_semantics: str = "CLOSED_BAR"   # CLOSED_BAR (Q4 default) | INTRABAR
    entry_style: str = "CONSERVATIVE"     # CONSERVATIVE (Q6 default) | MODERATE | AGGRESSIVE
    # M8 (only RSI divergence on by default; the owner's indicator)
    rsi_period: int = 14                  # the plugin's existing setting key `rsi_period`
    enable_macd: bool = False
    enable_candles: bool = False
    dark_cloud_depth: float | None = None     # "well into the prior body" (Q5: unset)
    bear_control_max: float = .20         # book: bears in control -> close in the bottom 10-20% of the range
    bull_control_min: float = .80         # mirror
    control_mid: float = .50              # book: a close above 50% means bears were not in control
    # M10
    expiry_buffer_bars: int | None = None
    # Prompt 9 (Frost & Prechter, OPEN_QUESTIONS Q51-Q57): E3 a SPLIT "wave 3 shortest" (points vs percent) multiplies the
    # weight by `split_penalty`; F2 / F8 "about equal" = within `equal_band` of the larger; F4 the fifth subwave is "slower"
    # than the third at a speed ratio <= `slowdown_ratio`; F12 a target exceeded by more than `target_overshoot` x its
    # base reruns the cross-check; F14 `instrument_class` index | commodity; F9 "few overlaps" = at most `few_overlaps`;
    # F7 Y "continues sideways" when its end is not beyond W's end by more than `combination_sideways` x W.
    split_penalty: float = .5
    equal_band: float = .10
    slowdown_ratio: float = 1.0
    target_overshoot: float = .25
    instrument_class: str = "index"
    few_overlaps: int = 1
    combination_sideways: float = .382
    # Prompt 9 K-E4 in the engine (ew_ewp.after_motive, OPEN_QUESTIONS Q67): the three that follows the five must end
    # at one of the `after_motive_newest` newest swings of the reading (the moves after a motive are read at the end of
    # the chart, where the labels are used).
    after_motive_newest: int = 2
    # Prompt 10/11 S1 (golden harness, OPEN_QUESTIONS Q73-Q88). CP2: the top two counts are shown as a pair with the
    # deciding level when their weights differ by at most `alternate_margin` (weight points, 0-100 scale).
    alternate_margin: float = 15.0
    # AMW-PARITY (owner decisions PAR-D2 / D3 / D4; ew_plan): the analyst's plan in the chart reading. `prompt_plan` False
    # keeps the earlier reading (G0 rounds: "range" Q1, two-member area, plan_of). Timeframe keys are the plugin's own
    # ("1D", "1H", "15m", "5m"): the plan is worked on `plan_timeframe`, its commitment candle on `trigger_timeframe`.
    # Relevance range (owner settings, the same defaults as the vision path): `relevance_bars` daily bars x
    # `relevance_multiplier`, or `relevance_pct` % of the last price, the larger. `plan_rsi_period`: the user's RSI period
    # (None = RSI divergence is not evaluated, as the prompt: "if RSI is given"); `divergence_width`: bars each side of
    # a correction swing. A correction is slower when its points per bar / the corrected leg's < `correction_slower_ratio`;
    # a commitment candle's body is at least `commitment_body_share` of its range.
    # Owner ZONE-1C: a plan zone spans ONE candle - the origin candle of the move (the last base candle before the
    # departure) on the zone's own timeframe, never a merged base; `zone_span` "wick" = its high to low (default,
    # owner question ZONE-1C-Q1), "body" = its open to close.
    prompt_plan: bool = True
    plan_timeframe: str = "15m"
    trigger_timeframe: str = "5m"
    daily_timeframe: str = "1D"
    zone_timeframes: tuple = ("15m", "1H")
    rez_timeframes: tuple = ("5m", "15m")
    plan_rsi_timeframe: str = "15m"
    relevance_bars: int = 10
    relevance_multiplier: float = 1.0
    relevance_pct: float = 2.0
    plan_rsi_period: int | None = None
    divergence_width: int = 2
    correction_slower_ratio: float = 1.0
    commitment_body_share: float = .5
    # READY-Q2 (owner 17 Dec): the daily history the larger degree is read from; fewer bars are named in checklist C2
    # ("the count can change with more history") - an operational data setting, never a trading rule.
    min_daily_bars: int = 500
    zone_span: str = "wick"
    # AMW-MAP (owner 16 Dec; prompt v2.9 8f / 8c, ew_classic): classic support / resistance and trend lines. Prices within
    # `sr_tolerance_pct` % of the last price are one level / on one line (the owner's Vision setting "S/R tolerance %");
    # a horizontal level needs `sr_min_touches` swings; at most `sr_max_levels` levels and `classic_max_lines` lines.
    sr_tolerance_pct: float = .1
    sr_min_touches: int = 2                 # 8f / TG-GRADE C3 (order 14, Murphy): a level needs >= 2 swing turns
    sr_max_levels: int = 3
    classic_max_lines: int = 2
    # AMW-CHECK C21 (prompt v2.9 section 7, "Trade horizon"): the owner's horizon in bars of the plan's setup timeframe
    # (an operational setting from his input, never a reading rule). None -> horizon_fit UNKNOWN. Information only.
    horizon_bars: int | None = None
    # AMW-MAP (MAP-Q1 / Q2): every label on one chart, inner waves and the provisional count included (prompt section
    # 10 label budget); over it the inner waves go first, leg by leg, the earliest first.
    chart_label_budget: int = 20
    # TG-GRADE (order 14, C1): a zone is "strong" when its departure candle's body is at least this share of its range
    zone_strong_body_share: float = .75
    grade_completion_keep: int = 4          # TG-GRADE B6: completion clusters kept (nearest the correction's start)
    # ENG-COUNT R5 (owner 22 Dec; prompt v2.9 section 10): an inner (lower-degree) wave group is drawn on a chart only
    # when each of its waves spans at least `inner_min_bars` bars there; otherwise it shows on the lower charts only.
    inner_min_bars: int = 3
    # AMW-SELFREVIEW (ew_selfreview.reviewed): at most `review_fix_rounds` fix rounds and `review_rebuilds` rebuilds
    # after an R1 rule failure, then the final re-review (loop bounds of the self-review, not trading numbers).
    review_fix_rounds: int = 2
    review_rebuilds: int = 3
    # GT4: a label matches when its x is within `golden_x_tol` of the image width and its price within the case's read
    # tolerance (`golden_price_tol` x the chart's price span when the expected file gives none). `golden_alt_rank` =
    # how many ranked counts below the primary count as "alternate" for ALT_MATCH.
    golden_x_tol: float = .05
    golden_price_tol: float = .03
    golden_alt_rank: int = 3
    # RG: a drop of more than `regression_tol` (fraction of cases) overall or per pattern type blocks the merge.
    regression_tol: float = .05
    # GT3 book-chart extraction: dark ink = grey level <= `golden_ink_level`; an annotation colour = channel spread >=
    # `golden_colour_spread`; a grid row / column = ink over >= `golden_grid_share` of the plot; the axis fit must leave
    # every tick within `golden_axis_residual` px; log scale is taken when its residual is below `golden_semilog_ratio` x
    # the linear one; the chart is OHLC bars when blank columns split the ink into >= `golden_min_bars` groups; a line
    # chart is sampled every `golden_line_step_px` px; extraction fails below `golden_min_bars` bars or when more than
    # `golden_max_gap_share` of the plot width has no price (masked or blank); OCR runs at `golden_ocr_scale` x.
    golden_ink_level: int = 200
    golden_colour_spread: int = 60
    golden_grid_share: float = .35
    golden_axis_residual: float = 2.5
    golden_semilog_ratio: float = .5
    golden_min_bars: int = 12
    golden_line_step_px: int = 4
    golden_max_gap_share: float = .35
    golden_ocr_scale: int = 3
    golden_ocr_max_px: int = 1800     # the OCR copy is at most this wide (large prints are not upscaled further)
    golden_speck_px: int = 4          # 8-connected ink specks this small are grid dots, not bars / curve
    golden_tick_max_px: int = 7       # a thin stroke longer than this across is a printed line, not an open / close tick
    golden_ocr_conf: float = 70.0     # an OCR word masks the plot only at this confidence (junk reads of bars are low)
    # Prompt 12 X2 / X3 (ew_topdown, OPEN_QUESTIONS Q89-Q92): readings by price-swing size - `swing_fractions` of the
    # visible price range and `swing_atr_multiples` x the mean true range, each with every reading_thresholds bar width;
    # at most `max_candidates` counts are judged per top-down reading (largest reading / span first, never by recency);
    # `whole_series`: screenshot mode - the main M2 windows (ew_patterns; composed windows unchanged) cover the whole series
    # (set by data["source"] == "screenshot"); `topdown`: run the top-down reading in ew_engine.run;
    # `nest_rejected_max`: NEST-1 rejects listed in the report.
    swing_fractions: tuple = (.015, .03, .06, .12)
    swing_atr_multiples: tuple = (2.0, 4.0, 8.0, 16.0)
    max_candidates: int = 1500
    whole_series: bool = False
    topdown: bool = True
    nest_rejected_max: int = 20
    # Prompt 12, PART X1 (screenshot candle extraction, digitize.extract_candles). The book and the owner give no numbers
    # for these; they are measurement settings, not trading rules.
    # X1.1 the bar pitch is read from the image (periodogram of the column edge signal) between `extract_min_pitch_px`
    # and `extract_max_pitch_px`; a multiple k x peak (k = 2..4) is the pitch when its power is >= `extract_harmonic_share`
    # of the peak's (the peak was a harmonic; a true pitch has almost no power at 2 x itself). Any blob wider than
    # `max_candle_width_pitch` x pitch is split into single candles (never merged).
    max_candle_width_pitch: float = 1.25
    extract_min_pitch_px: float = 2.0
    extract_max_pitch_px: float = 80.0
    extract_harmonic_share: float = .2
    # X1.2 object rejection: anything wholly above the candle series' highest high by more than `header_gap` px (or
    # below its lowest low) is header / legend; a component is a glyph when >= `extract_glyph_share` of its columns hold
    # two separate strokes; a filled box (fill >= `extract_tag_fill`) touching the pane's side is a tag; specks under
    # `extract_speck_px` pixels are noise. Candidates join the series when the next one lies within `extract_link_bars`
    # pitches in time and within `extract_link_gap_ranges` x the median candle height in price; a separate run joins only
    # with at least `extract_min_chain` candles. Pieces of one candle cut by a drawn line (stacked in one time column, at
    # most `extract_join_gap_px` apart) are joined again.
    # Colour consistency: candle ink needs >= `extract_chroma_share` of its candle colour's chroma and a hue within
    # `extract_hue_diff` degrees (grey text / icons near a dark candle colour are not ink).
    header_gap: int = 6
    extract_join_gap_px: int = 3
    extract_chroma_share: float = .25
    extract_hue_diff: float = 45.0
    extract_glyph_share: float = .3
    extract_tag_fill: float = .6
    extract_speck_px: int = 3
    extract_link_bars: float = 2.5
    extract_link_gap_ranges: float = 1.5
    extract_min_chain: int = 3
    # X1.2 drawn lines: at least this many components with the SAME top and bottom pixel rows (+-1) and the same width
    # are the dashes of a drawn horizontal line (a price / alert line in a candle colour), never candles.
    extract_dash_min: int = 6
    # X1.3 sanity checks: prices within `extract_price_tolerance_px` x the price resolution of the chart's High / Low tags
    # and last-price label; bar count within `extract_bar_count_tolerance` of span / pitch; at least
    # `extract_min_candles` candles.
    extract_price_tolerance_px: float = 2.0
    extract_bar_count_tolerance: float = .05
    extract_min_candles: int = 10

    def __post_init__(self):
        if self.relevance_bars < 1 or self.relevance_multiplier <= 0 or self.relevance_pct <= 0 \
                or (self.plan_rsi_period is not None and int(self.plan_rsi_period) < 2) or self.divergence_width < 1 \
                or self.correction_slower_ratio <= 0 or not 0 <= self.commitment_body_share <= 1 \
                or self.min_daily_bars < 0 or self.zone_span not in ("wick", "body"):
            raise ValueError("Invalid plan (AMW-PARITY) policy")
        if self.sr_tolerance_pct < 0 or int(self.sr_min_touches) < 1 or int(self.sr_max_levels) < 0 \
                or int(self.classic_max_lines) < 0:
            raise ValueError("Invalid classic lines (AMW-MAP) policy")
        if self.horizon_bars is not None and int(self.horizon_bars) < 1:
            raise ValueError("horizon_bars must be at least 1 bar (or None)")
        if int(self.review_fix_rounds) < 1 or int(self.review_rebuilds) < 0:
            raise ValueError("Invalid self-review (AMW-SELFREVIEW) policy")
        if self.break_semantics not in ("CLOSED_BAR", "INTRABAR"):
            raise ValueError("break_semantics must be CLOSED_BAR or INTRABAR")
        if self.entry_style not in ("CONSERVATIVE", "MODERATE", "AGGRESSIVE"):
            raise ValueError("entry_style must be CONSERVATIVE, MODERATE or AGGRESSIVE")
        if self.max_compose_depth < 0 or self.compose_max_legs < 3 or self.relabel_confirm < 1 or self.min_degree_swings < 4 \
                or self.track_evaluations < 1 or self.relabel_margin < 0:
            raise ValueError("Invalid composition / relabel policy")
        if not 0 < self.flat_min <= 1 or not 0 <= self.equal_tolerance < 1:
            raise ValueError("Invalid wave policy")
        # G1: at least three pivot readings (small to large).
        if len({int(w) for w in self.reading_thresholds}) < 3 or any(int(w) < 1 for w in self.reading_thresholds) \
                or self.stable_passes < 2 or self.max_passes < self.stable_passes or self.ranking_top < 1:
            raise ValueError("Invalid readings policy")
        if self.rule_tolerance < 0 or not 0 < self.at_limit_factor <= 1 or self.min_calibration_cases < 1 \
                or any(float(w) < 0 for w in self.guide_weights.values()) \
                or any(float(w) < 0 for w in self.emphasis_weights.values()) or not 0 <= self.support_floor <= 1 \
                or not 0 < self.nesting_factor <= 1 or not 0 < self.falsified_factor <= 1:
            raise ValueError("Invalid likelihood policy")
        if self.matrix_contexts < 1 or self.matrix_max_spans < 1 or not 0 < self.direction_disagree_factor <= 1:
            raise ValueError("Invalid matrix / comparison policy")
        if self.instrument_class not in ("index", "commodity") or not 0 < self.split_penalty <= 1 \
                or not 0 <= self.equal_band < 1 or self.slowdown_ratio <= 0 or self.target_overshoot < 0 \
                or self.few_overlaps < 0 or self.combination_sideways < 0 or self.after_motive_newest < 1:
            raise ValueError("Invalid prompt 9 (EWP) policy")
        if self.alternate_margin < 0 or not 0 < self.golden_x_tol < 1 or not 0 < self.golden_price_tol < 1 \
                or self.golden_alt_rank < 1 or not 0 <= self.regression_tol < 1 or not 0 < self.golden_ink_level < 255 \
                or not 0 < self.golden_colour_spread < 255 or not 0 < self.golden_grid_share <= 1 \
                or self.golden_axis_residual <= 0 or not 0 < self.golden_semilog_ratio <= 1 or self.golden_min_bars < 3 \
                or self.golden_line_step_px < 1 or not 0 <= self.golden_max_gap_share < 1 or self.golden_ocr_scale < 1 \
                or self.golden_ocr_max_px < 100 \
                or not 0 <= self.golden_ocr_conf <= 100 or self.golden_speck_px < 0 or self.golden_tick_max_px < 1:
            raise ValueError("Invalid golden-harness policy")
        if len({float(f) for f in self.swing_fractions}) < 4 or any(not 0 < float(f) < 1 for f in self.swing_fractions) \
                or any(float(m) <= 0 for m in self.swing_atr_multiples) or self.max_candidates < 1 \
                or self.nest_rejected_max < 0:
            raise ValueError("Invalid prompt 12 top-down policy")
        lo, hi = self.price_label_height_px
        if not 0 < self.price_label_min_fill <= 1 or not 0 < lo <= hi or self.flat_c_regular_tolerance < 0 \
                or self.annotation_min_width < 1 or any(not 0 < float(r) < 1 for r in self.prior_retracements):
            raise ValueError("Invalid prompt 4 layout / screenshot policy")
        if self.max_candle_width_pitch < 1 or not 2 <= self.extract_min_pitch_px < self.extract_max_pitch_px \
                or not 0 < self.extract_harmonic_share <= 1 or self.header_gap < 0 \
                or not 0 < self.extract_glyph_share <= 1 or not 0 < self.extract_tag_fill <= 1 \
                or self.extract_speck_px < 0 or self.extract_link_bars < 1 or self.extract_link_gap_ranges <= 0 \
                or self.extract_min_chain < 1 or self.extract_dash_min < 2 or self.extract_join_gap_px < 0 \
                or not 0 <= self.extract_chroma_share <= 1 or not 0 < self.extract_hue_diff <= 180 \
                or self.extract_price_tolerance_px <= 0 or not 0 < self.extract_bar_count_tolerance < 1 \
                or self.extract_min_candles < 2:
            raise ValueError("Invalid prompt 12 (X1 extraction) policy")

    @classmethod
    def from_data(cls, data: dict | None) -> "Policy":
        """Build from an analysis input: `ew_policy` keys, plus the plugin's existing setting names."""
        data = data or {}
        values = dict(data.get("ew_policy") or {})
        widths = {"higher": data.get("external_pivot_width", 5), "middle": data.get("pivot_width", 2),
                  "lower": data.get("internal_wave_pivot_width", 1)}
        values.setdefault("degree_widths", widths)
        policy = data.get("wave_policy") or {}
        for key in ("equal_tolerance", "flat_min"):
            if key in policy:
                values.setdefault(key, policy[key])
        if "rsi_period" in data:
            values.setdefault("rsi_period", data["rsi_period"])
        # Prompt 6 N2: in screenshot mode the rule tolerance band is the pixel tolerance converted to price
        # (`ew_screenshot.price_tolerance`, set by auto_chart), unless the input sets its own `rule_tolerance`.
        shot = data.get("ew_screenshot") or {}
        if shot.get("price_tolerance") is not None:
            values.setdefault("rule_tolerance", float(shot["price_tolerance"]))
        if data.get("source") == "screenshot":
            values.setdefault("whole_series", True)
        if shot.get("approximate_bars"):
            values.setdefault("approximate_bars", tuple(shot["approximate_bars"]))
        return cls(**values)

    @staticmethod
    def rsi_period_source(data: dict | None) -> str:
        """Order 1 Q3: INPUT when the analysis input carries the user's `rsi_period` (top level or `ew_policy`), else
        DEFAULT (the plugin's code default, which is not the dashboard value; owner rule A.2)."""
        data = data or {}
        return "INPUT" if "rsi_period" in data or "rsi_period" in (data.get("ew_policy") or {}) else "DEFAULT"

    def as_dict(self) -> dict:
        return asdict(self)

    def effective_guide_weights(self) -> dict:
        """N4: the owner's `guide_weights` when set, else the book-emphasis weights (GUIDE_EMPHASIS x emphasis_weights)."""
        if self.guide_weights:
            return dict(self.guide_weights)
        return {name: float(self.emphasis_weights.get(word, 1.0)) for name, word in GUIDE_EMPHASIS.items()}


# ---- geometry (prices directionalized by d = +1 up / -1 down) -------------------------------------------

def direction(p0: float, p1: float) -> int:
    if not (isfinite(p0) and isfinite(p1)) or p0 == p1:
        raise ValueError("A wave needs two different finite prices")
    return 1 if p1 > p0 else -1


def beyond(d: int, a: float, b: float) -> bool:
    """True when a is beyond b in direction d."""
    return d * (a - b) > 0


def length(a: float, b: float) -> float:
    return abs(b - a)


def net(prices, i: int, j: int) -> float:
    """Net distance from the start of wave i+1 (prices[i]) to prices[j]: e.g. net(P,0,3) = waves 1..3."""
    return abs(prices[j] - prices[i])


def slope(price_a: float, price_b: float, idx_a: int, idx_b: int) -> float | None:
    bars = idx_b - idx_a
    return None if bars <= 0 else abs(price_b - price_a) / bars


def project(anchor: float, d: int, ratio: float, base: float) -> float:
    """Book projection formula: end = anchor + d * ratio * base_length."""
    return anchor + d * ratio * base


def worst(statuses) -> str:
    """Count status from rule statuses: FAIL > PENDING > INSUFFICIENT_DATA > PASS (EQUAL_AT_LIMIT and SPLIT count as PASS;
    the count carries it in `at_limit` and its weight is reduced, prompt 6 N2)."""
    values = list(statuses)
    for s in (FAIL, PENDING, INSUFFICIENT):
        if s in values:
            return s
    return PASS


def new_count(pattern: str, d: int, anchors, *, degree: str = "middle", position: str | None = None) -> dict:
    """The one count schema shared by M2-M7 (plain dict so it serialises to JSON)."""
    return {"pattern": pattern, "subtype": None, "direction": d, "degree": degree, "position": position,
            "anchors": [tuple(a) for a in anchors],          # (t, price, known) in time order; P0 first
            "rules": {}, "status": PENDING, "guides": {}, "score": 0.0,
            "invalidation": None,                             # {"price", "scope": WAVE_RULE|USER, "reason"}
            "confirmation": None,                             # {"price", "reason"}: a close beyond it confirms
            "live_limits": [],                                # [{"price", "reason"}]
            "subdivisions": "UNVERIFIED", "projections": [], "warnings": []}
