# Analytical signal output

Install Python jsonschema for contract validation. Use `python scripts/analyze.py evidence.json --signals`. Use `--replay 1710000000 1710000900` with closed historical OHLC for chronological snapshots. The engine groups candidates by scalping, intraday, short swing, swing and positional profiles. Override with `signal_profiles` or explicit `plans`. Use `directions` LONG, SHORT or BOTH. Supply `instrument_type` as SPOT, FUTURES or OPTIONS when known.

Configure `minimum_reward_risk` (the user's own setting; unset means the `minimum_reward_risk` gate reads `NOT_SET` and never blocks) and a frozen `setup` with optional `expires_at` in Unix seconds. Historical BOS, CHoCH, MSS, sweeps, reversal areas and selected wave opportunities are watch candidates until a qualifying setup is supported. IDs are derived from structural evidence, independent of the cutoff. Historical watch candidates are not new entry alerts. Output differentiates exact setup levels from candidate reference pivots.

The contract is [signal.schema.json](signal.schema.json). External risk inputs and broker attestations are unavailable in this plugin, so the validated producer always emits `execution_eligible: false` and a null broker position, even for an analytical A1. There are no broker calls or order instructions. Replay validates evidence chronologically and does not estimate historical P&L.

The existing chart exporter accepts `overlays` with up to five separately configured views. Give each view a unique PNG destination. For derived annotations on multiple plans, set `plan` and `evidence_timeframe` on each configuration. For original screenshot annotations, provide manually verified chart coordinates. The exporter checks dimensions and decodability.
