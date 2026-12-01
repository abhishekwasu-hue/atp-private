# Changelog: amw-a1-chart-analysis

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
