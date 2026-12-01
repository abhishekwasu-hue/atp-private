# AMW A1 v0.5.0 (P2 Elliott corrections): screenshot regression

The input is the same deterministic 15m fixture as `../v0.4.8/input` (synthetic data, not market data).

To reproduce, run `python ../../skills/amw-a1-chart-analysis/scripts/analyze.py input/config.json --screenshot-output OUT` from `../v0.4.8`.

Compared with `../v0.4.8/after`:

- **Charts:** all 6 PNGs are byte-identical. The chart still draws only the C completion levels.
- **Marathi report:**
  - each count lists its book guidelines (`C_beyond_A_end = MET`);
  - the C table gains a "type" column and the VG p.273 level "C = .618 × A past A" (primary ≈ 21,964.60);
  - every previous value is unchanged.
- **JSON:** `wave_projections` gains `measurement` PAST_A rows. Counts carry `guidelines`.

The book references for every P2 change are in `skills/amw-a1-chart-analysis/references/market-structure-study.md` (section v0.5.0).
