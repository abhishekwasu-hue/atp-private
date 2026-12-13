"""AMW-BOT A1/A2 (owner 2 Dec): the child process of the AMW A1 provider. It runs the plugin IN PLACE (its scripts folder
first on sys.path, so the plugin's flat module names - market, signals, overlay, ... - never meet ATP's modules) and does
exactly what the plugin's own walk-forward replay does at one cutoff (backtest/a1_replay.py): analyze -> discover ->
analyze with the frozen setup. JSON in on stdin, JSON out on stdout. No network, no order, no file written.

AMW-BOT A3: `items` are the plugin's OWN chart items for that read, from its own builders run in place, exactly as its OHLC
pipeline uses them (ohlc_pipeline.full_chart_items / the Elliott engine view): ew_overlay.items on the wave timeframe (counts,
M5 levels and clusters, channels with light_from, triangle thrust, setups) and auto_chart.build_items for the book projections
(wave timeframe) and Demand-Supply / Market Structure / Trade Setup (the profile's execution timeframe). The builders get the
closed bars of that timeframe up to as_of and an unbounded price window: the live chart scales itself, so no item is dropped
or moved to a pane edge (the window only sizes the plugin's PNG). The bridge maps each item to ATP's concepts."""
import json
import os
import sys


def _scripts():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(os.path.dirname(here))
    return os.path.join(root, "plugins", "amw-a1-chart-analysis", "skills", "amw-a1-chart-analysis", "scripts")


def run(req):
    sys.path.insert(0, _scripts())
    from analyze import (
        analyze,
    )
    from market import closed_bars
    from ohlc_pipeline import ZONE_POLICY, discover
    from technical import rsi_samples

    cutoff = int(req["as_of"])
    ohlc = req["ohlc"]
    timeframes = req["timeframes"]
    exec_tf = timeframes[-1]
    samples = {}
    rsi_tf, rsi_period = req.get("rsi_tf"), req.get("rsi_period")
    if rsi_tf and rsi_period and rsi_tf in ohlc:
        samples[rsi_tf] = rsi_samples(closed_bars(ohlc[rsi_tf], cutoff), int(rsi_period))
    policy = {tf: {**ZONE_POLICY, **(req.get("zone_options") or {})} for tf in ohlc}
    data = {"instrument": req.get("instrument"), "as_of": cutoff, "profile": req["profile"].lower(), "timeframes": list(timeframes),
            "ohlc": ohlc, "zone_policy": policy,
            "indicators": {k: [s for s in v if s.get("known", s["t"]) <= cutoff] for k, v in samples.items()}}
    if req.get("no_target_reward_risk") is not None:
        data["no_target_reward_risk"] = req["no_target_reward_risk"]
    prelim = analyze(data)
    closed_exec = closed_bars(ohlc.get(exec_tf, []), cutoff)
    gate = {"status": "PASS"}                                  # as the replay: the indicator gate is not evaluated here
    setup = discover(prelim, closed_exec, lookback=int(req.get("discover_lookback", 48)),
                     minimum_clearance=float(req.get("minimum_clearance") or 0.0), indicator_gate=gate)
    result = prelim
    if setup is not None:
        setup["indicator_gate"] = {"status": "PASS", "known": setup["visit"]}
        result = analyze({**data, "setup": setup})
    zones = []
    try:                                                          # the drawing is optional: a failure there never costs the signals
        items = chart_items(result, ohlc, cutoff, exec_tf, closed_bars, timeframes=timeframes, data=data)
    except Exception:  # noqa: BLE001
        items = []
    readings = {}
    try:                                                          # the chart reading is optional too (owner G0 round 1)
        readings = chart_readings(result, ohlc, req.get("context") or {}, cutoff, data)
    except Exception:  # noqa: BLE001
        readings = {}
    for tf, ev in (result.get("evidence") or {}).items():
        if isinstance(ev, dict):
            for z in ev.get("zones") or []:
                zz = z.get("zone") or {}
                zones.append({"tf": tf, "side": zz.get("side"), "low": zz.get("low"), "high": zz.get("high"),
                              "confirmed": zz.get("confirmed"), "state": z.get("state") or z.get("status")})
    return {"status": result.get("status"), "signal_at": result.get("signal_at"), "retest_at": result.get("retest_at"),
            "entry_price": result.get("entry_price"),
            "invalidation": result.get("invalidation"), "trade_plan": result.get("trade_plan"), "bias": result.get("bias"),
            "setup": None if setup is None else {"side": setup.get("side"), "zone": setup.get("zone"), "visit": setup.get("visit"),
                                                  "level": setup.get("level")},
            "primary": (result.get("primary") or {}).get("pattern") if isinstance(result.get("primary"), dict) else None,
            "zones": zones, "items": items, "readings": readings}


def chart_readings(result, ohlc, context, cutoff, data):
    """Owner G0 round 1: one chart reading per timeframe (ew_chart_reading.readings) from each timeframe's OWN closed
    bars - the profile's timeframes and the context timeframes (the daily, D2) - larger first, each the next one's
    context. The A1 read and its signals never see the context bars. Each reading carries the A1 read's first pending
    step (the summary line's "WAIT: ..."); owner G0 round 7: the reading's own commitment condition after a completed
    correction (F3) and the two Q1 sources when they differ (F4, shown beside the plan - owner Q112) go there first."""
    from ew_chart_reading import readings
    from ew_overlay import a1_status
    from market import closed_bars

    frames = {tf: closed_bars(bars or [], cutoff) for tf, bars in {**context, **ohlc}.items()}
    out = readings({tf: bars for tf, bars in frames.items() if bars}, data, cutoff)
    pending = (a1_status(result).get("pending") or [None])[0]
    for reading in out.values():
        first = [x for x in (reading.get("q1_note"), reading.get("commitment")) if x]
        reading["pending"] = "; ".join(first) if first else pending
    return out


ITEM_KEYS = ("layer", "shape", "style", "label", "projected", "provisional", "light_from")
WAVE_LAYERS = {"Fibonacci"}                                  # build_items on the wave timeframe: the book projections
EXEC_LAYERS = {"Demand–Supply", "Market Structure", "Trade Setup"}  # build_items on the execution timeframe
MIDDLE_LAYERS = {"Demand–Supply", "Market Structure"}       # build_items on a profile timeframe between the two (its own zones)


def _item(tf, item):
    out = {k: item.get(k) for k in ITEM_KEYS}
    out["tf"] = tf
    out["points"] = [[int(t), float(p)] for t, p in item.get("points") or []]
    return out


def chart_items(result, ohlc, cutoff, exec_tf, closed_bars, *, timeframes=(), data=None):
    """The plugin's own chart items for this read (see the module text). Only closed bars up to `cutoff` are used.

    Owner 5 Dec ("15 minute var pan chartavar drawing vhayla pahije"): a profile timeframe between the wave and the
    execution timeframe (15 min in INTRADAY) is drawn too, each from its OWN bars - never another timeframe's drawing
    moved onto it (areas / timeframes never merged): its own zones and market structure (build_items on that timeframe's
    evidence) and its own Elliott reading (ew_engine.run_timeframes, prompt 12 X2.5: the larger wave timeframe is read
    first and the smaller one nests in its structure). The A1 read and its signals do not change."""
    from advance_plans import projections
    from auto_chart import build_items, fit_items
    from ew_overlay import a1_status
    from ew_overlay import items as ew_items

    lo, hi = float("-inf"), float("inf")
    setup_result = result if result.get("setup_visit") else None
    wave_tf = result.get("wave_timeframe")
    out = []
    for tf, layers in ((wave_tf, WAVE_LAYERS), (exec_tf, EXEC_LAYERS)):
        bars = closed_bars(ohlc.get(tf) or [], cutoff)
        if not bars:
            continue
        times = [b.t for b in bars]
        levels = []
        if tf == wave_tf:
            levels = [dict(level, hypothesis=h) for h, key in (("PRIMARY", "primary"), ("ALTERNATE", "alternate"))
                      for level in projections(result.get(key), tf, observed=bars)]
        built = build_items(result, setup_result, tf, times=times, price_lo=lo, price_hi=hi, right_t=times[-1],
                            wave_levels=levels, bars=bars)
        out += [_item(tf, i) for i in fit_items(built, set(times), times[0]) if i.get("layer") in layers]
    engine = result.get("elliott") or {}
    bars = closed_bars(ohlc.get(wave_tf) or [], cutoff)
    if engine.get("primary") and bars:
        spec = {"time_axis": [(b.t, n) for n, b in enumerate(bars)], "price_axis": [(lo, 0), (hi, 1)]}
        out += [_item(wave_tf, i) for i in ew_items(engine, spec, status=a1_status(result)) if i.get("points")]
    for tf in [t for t in timeframes if t not in (wave_tf, exec_tf)]:
        out += middle_items(result, ohlc, cutoff, tf, wave_tf, closed_bars, data or {})
    return out


def middle_items(result, ohlc, cutoff, tf, wave_tf, closed_bars, data):
    """One middle timeframe's own drawing (see chart_items). A failure here leaves only that timeframe undrawn."""
    from auto_chart import build_items, fit_items
    from ew_engine import run_timeframes
    from ew_overlay import a1_status
    from ew_overlay import items as ew_items

    bars = closed_bars(ohlc.get(tf) or [], cutoff)
    if not bars:
        return []
    lo, hi = float("-inf"), float("inf")
    times = [b.t for b in bars]
    out = []
    try:
        built = build_items(result, None, tf, times=times, price_lo=lo, price_hi=hi, right_t=times[-1], wave_levels=[],
                            bars=bars)
        out += [_item(tf, i) for i in fit_items(built, set(times), times[0]) if i.get("layer") in MIDDLE_LAYERS]
    except Exception:  # noqa: BLE001, S110 - that part of this timeframe stays undrawn; the read is untouched
        pass
    try:
        frames = {tf: (bars, {})}
        larger = closed_bars(ohlc.get(wave_tf) or [], cutoff) if wave_tf else []
        if larger:
            frames[wave_tf] = (larger, {})
        engine = run_timeframes(frames, data, cutoff)["reports"].get(tf) or {}
        spec = {"time_axis": [(b.t, n) for n, b in enumerate(bars)], "price_axis": [(lo, 0), (hi, 1)]}
        out += [_item(tf, i) for i in ew_items(engine, spec, status=a1_status(result)) if i.get("points")]
    except Exception:  # noqa: BLE001, S110 - that part of this timeframe stays undrawn; the read is untouched
        pass
    return out


if __name__ == "__main__":
    out = run(json.load(sys.stdin))
    sys.stdout.write(json.dumps(out, default=str))
