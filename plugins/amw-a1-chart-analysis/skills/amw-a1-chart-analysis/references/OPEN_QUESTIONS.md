# Open questions: Elliott-wave engine (v0.9.0)

Each item has the provisional default the engine uses now. The owner answers at his own pace; a change only
touches `ew_types.Policy` (one policy object, C6) or the named module.

| ID | Question | Provisional default (in code now) | Where |
|---|---|---|---|
| Q1 | "Wave 4 should not enter wave-2 territory" (VG, App. A). Wave 2's range lies inside wave 1's range, so as written it repeats rule I-R3. | Not coded (neither rule nor guide). | ew_rules |
| Q2 | Pivot threshold per degree. The book gives no pivot algorithm. | Existing chart-reader settings: higher = `external_pivot_width` (5), middle = `pivot_width` (2), lower = `internal_wave_pivot_width` (1). No new value invented. | Policy.degree_widths |
| Q3 | RSI period for divergence. The book states none. | The plugin's existing `rsi_period` setting (14 unless the input sets it). Read the real dashboard value before relying on it. | Policy.rsi_period |
| Q4 | A break = intrabar trade beyond the level, or a closed bar beyond it? | `CLOSED_BAR` (owner's A1 workflow). `INTRABAR` stays a switch. | Policy.break_semantics |
| Q5 | Tolerances the book leaves as words: "about equal / same level", Fibonacci fit, cluster width, "well into the body", "very steep wave 3". | `equal_tolerance` .02 and `flat_min` .90 (existing plugin values). `fib_fit_tolerance`, `cluster_tolerance`, `dark_cloud_depth`, `steep_wave3_ratio`, `expiry_buffer_bars`: **unset**. An unset value makes the dependent check INSUFFICIENT_DATA; nothing is guessed. | Policy |
| Q6 | Entry style: Kennedy confirmation vs Gorman early-cluster entry. | `CONSERVATIVE` (confirmation). Gorman style = `AGGRESSIVE`, off. | Policy.entry_style |
| Q7 | Diagonal rule "wave 4 not beyond the end of wave 2" was a rule in the old validator; the book's App. A rule list (D-R1..D-R6) does not contain it. | Dropped as a rule (book-aligned); contracting geometry (len4 < len2, converging lines) still applies. | ew_rules |
| Q8 | Old triangle "overlap" and double-three "zigzag_limit" rules are not in the book's rule list (T-R1..T-R3, C-R1..C-R3). | Dropped; C-R2 (one triangle, last only) and C-R3 (X never a triangle) are coded instead. | ew_rules |
| Q9 | I-R1 and I-R2 strictness: wave 2 ending exactly at P0, wave 3 exactly equal to the shortest. | Strict, as the review asked (`>`): equality FAILs. | ew_rules |
| Q10 | Two counts tie on rule status, guide score and recency (e.g. impulse 0..5 vs zigzag 2..5 ending at the same pivot). The book gives no tie-break. | The count with more anchors (it explains more confirmed structure) ranks first; the other becomes the alternate. | ew_counts |
| Q11 | A count with rules still at INSUFFICIENT_DATA (e.g. a diagonal with no known position) reads PENDING like a fully checked count. | Ranked after status by the number of INSUFFICIENT_DATA rules (fewer first), before the guide score. Book: diagonals need a position match, "never shape alone". | ew_counts |
| Q12 | Cluster tolerance unit. | Unset until the owner decides; when set it is a fraction of the reference swing length (band = tolerance x abs(reference swing), at least 3 levels from at least 2 source swings, notes_FibDecks.md). | Policy.cluster_tolerance |
| Q13 | flat_b_size guide with `fib_fit_tolerance` unset. | The book's 1.382 x A itself is the limit (tolerance 0); a set tolerance widens it to 1.382 x (1 + tolerance). Guide only. | ew_guides |
| Q14 | Cluster tolerance value (calibration, v0.9.2; reference swing = the count's full price range). | Still unset. Book clusters with 3+ levels need 2.75% (EUR/USD iv), 7.22% (SBUX w5), 7.91% (Cocoa C), 7.98% (EUR/USD v): 7.98% captures all four; 3% and 5% capture one. BANKNIFTY 15m walk-forward (3,250 bars): 3% -> 1 cluster (1 false), 5% -> 2 (2 false), 7.98% -> 8 (5 held, 3 false). Owner sets the value. | Policy.cluster_tolerance |
| Q15 | `fib_fit_tolerance` (unset). With it unset, the v0.9.1 synthetic impulse stays alternate to a flat (flat 2/3 guides met vs impulse 1/2); with .05 or .10 the impulse ranks primary (its wave 4 fits .382 of wave 3; the flat's C misses its ratios). | Unset until the owner decides. | Policy.fib_fit_tolerance |
| Q14, Q15 answered | Owner (1 Dec): "fib_fit_tolerance 0.05 ani cluster_tolerance 8% set kar". | `fib_fit_tolerance` = 0.05, `cluster_tolerance` = 0.08 are now the Policy defaults (an input's `ew_policy` can still override). The other Q5 tolerances stay unset. | ew_types.Policy |
