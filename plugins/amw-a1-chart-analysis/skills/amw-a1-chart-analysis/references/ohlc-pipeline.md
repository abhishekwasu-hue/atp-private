# OHLC workflow

Run `python scripts/analyze.py input.json --ohlc-output output` with Python 3.10+, Pillow and jsonschema. The output has one PNG per supported timeframe and report.json with coordinates, analyses and validated signals. Use the existing JSON `ohlc` map, or use `csv` with one entry per timeframe, for example `"15m":{"file":"bars.csv","time_column":"timestamp","timezone":"Asia/Kolkata","close_offset_seconds":900}`. CSV columns are open, high, low, close and optional volume. Timestamps are Unix seconds or ISO; explicitly convert bar-open times to closes with the offset. Keep the series chronological and unique.

Set `source_timeframe` and chronological nonoverlapping `sessions` as Unix-second [open, close] pairs to synthesize requested higher frames from intraday inputs. The engine uses only fully covered, closed groups within a session. Uncovered groups and unfinished session tails are omitted. Supply Weekly directly. Smaller bars cannot be recovered from larger bars. Source bars with unavailable volume produce null aggregate volume.

The engine checks recent structure shifts for a matching prior zone visit and sends a frozen candidate through the existing pullback verifier. Set `indicator_gates` by profile with timestamped, validated evidence and set `minimum_clearance` and `minimum_reward_risk` as appropriate. The bundled standalone zone policy is used unless overridden, and can be disabled with `auto_zone_policy: false`. Set profile-specific `setup` when supplying externally validated setup anchors. A detected candidate can remain WAIT, and all signal execution eligibility remains false.

## Settings and their source (v0.4.9)

- `minimum_reward_risk` is the user's own setting.
  - When it is unset, no watch, plan or signal is filtered by R:R: the first-target R:R is reported, and the signal gate reads `NOT_SET`.
  - When it is set, a first target below it is rejected.
- `minimum_clearance` is also the user's setting. Without it, A1 confirmation stays WAIT.
- `structure_model_lookback_bars` sets how many closed 1m bars structure models read. The default of 375 is a plugin convention.
  - The chart is read as one continuous unit, across session boundaries.
  - A model expires only after `structure_model_expiry_bars` execution bars, when the user sets it; otherwise it stays until invalidated.
- Zone-policy numbers (`atr_period`, `base_body`, `base_width_atr`, `departure_atr`, `departure_body`, `plotting`) are a plugin convention, not a book rule, unless the user supplies a `zone_policy` for that timeframe.
- `--ohlc-output` reports every value with its source (`USER` / `PLUGIN_CONVENTION` / `NOT_SET`) in `settings` and in the Marathi report's Settings table.
- No opposing zone ahead (owner decision, 1 Dec): the watch is not rejected and A1 is not blocked by clearance. The plan keeps its structural stop and takes a target at `no_target_reward_risk` × risk (owner value 1:3, "1 risk reward 1:3"). With the setting removed (null) there is no target and the signal R:R gate reads `NO_TARGET`. Missing zone evidence still keeps WAIT.
