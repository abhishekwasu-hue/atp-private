# Changelog: amw-a1-chart-analysis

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
