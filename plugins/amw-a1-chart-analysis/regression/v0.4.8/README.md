# AMW A1 v0.4.8 screenshot regression

The NIFTY v0.4.7 regression artifacts were not found in this repository or the build environment.
This regression uses a deterministic synthetic NIFTY-like 15m screenshot instead
(`skills/amw-a1-chart-analysis/tests/fixtures/screenshot_15m.py`, rebuilt byte-identically on every run).
Its prices are fictional, and it is not market data.

- `input/`: the fixture PNG (1200×700) and the screenshot config.
- `before/`: the v0.4.7 output for the same input (commit 0168615).
- `after/`: the v0.4.8 output: the Marathi report, the validated JSON and six annotated PNGs.
- `comparison/`: before (left) and after (right) for each view.

Run `python ../../skills/amw-a1-chart-analysis/scripts/analyze.py input/config.json --screenshot-output OUT` from this folder; it reproduces `after/` byte for byte.
The same checks are automated in `tests/test_screenshot_regression.py`.

| Defect seen in v0.4.7 (`before/`) | v0.4.8 (`after/`) |
|---|---|
| The Swing rows show 15m levels (22,450 / 22,100) | Swing Buy and Swing Sell are WAIT with every level empty. The missing evidence is Daily/4H context and 1H execution. |
| Raw labels (S2, LH) appear on the charts | Labels show the wave role, or are generic swing labels. 15m levels are in a separate "15m Chart References" section. |
| The broken Demand is offered as the Buy zone | It is labelled as a potential retest area, with role reversal unverified. Buy has no watch area. |
| No execution timeframe, trigger rule or clearance basis | Each plan has an execution TF, a trigger rule and a pending trigger. Distances are labelled as visual distance, and trade clearance stays PENDING. |
| Two zigzag tables with no anchors, formula or invalidation | Each count shows its anchor set, the measured B, its subdivision status, its invalidation, and C at 0.618 / 1 / 1.618, including levels off the chart. |
