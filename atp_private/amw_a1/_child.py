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
        items = None
    readings, counts = {}, {}
    try:                                                          # the chart reading is optional too (owner G0 round 1)
        readings = chart_readings(result, ohlc, req.get("context") or {}, cutoff, reading_data(data, req), counts=counts)
    except Exception:  # noqa: BLE001
        readings = {}
    if items is None:
        items = []                                                # the drawing failed: no items at all
    elif readings:
        try:                                                      # REV-DRAW: the count drawings from the reviewed read
            items = reviewed_items(items, counts, result, ohlc, cutoff, closed_bars,
                                   [t for t in timeframes if t != exec_tf] + [result.get("wave_timeframe")],
                                   reading_data(data, req))
        except Exception:  # noqa: BLE001, S110 - the drawing as before; the read and its signals are untouched
            pass
    plan = next((r.get("plan") for r in readings.values() if isinstance(r, dict) and r.get("plan")), None)
    try:                                                          # PAR-D1: the plan-only drawing (optional)
        drawn_plan = plan_items(readings, plan, {**(req.get("context") or {}), **ohlc}, cutoff, closed_bars)
    except Exception:  # noqa: BLE001
        drawn_plan = []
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
            "zones": zones, "items": items, "readings": readings, "plan": plan, "plan_items": drawn_plan}


REVIEWED_LAYERS = frozenset({"Elliott Wave", "Fibonacci", "Channels", "Triangle Thrust"})


def reviewed_items(items, counts, result, ohlc, cutoff, closed_bars, count_tfs, data):
    """REV-DRAW (owner 16 Dec, REV-Q1 default): the count-based drawings - the wave count and its alternate, the
    Fibonacci levels and clusters, the channels and the triangle thrust - come from the counts the REVIEWED chart
    reading draws (ew_chart_reading.readings(counts=...)), never from a second, unreviewed count. Zone history, market
    structure, divergence and the setup lines are kept as they are. A timeframe the reading draws no count on gets no
    count drawing. Only the timeframes that carried count drawings before (`count_tfs`: the wave timeframe and the
    middle ones) are drawn."""
    from ew_counts import _row
    from ew_engine import count_report
    from ew_overlay import a1_status
    from ew_overlay import items as ew_items
    from ew_types import Policy

    policy = Policy.from_data(data or {})
    out = [i for i in items if i.get("layer") not in REVIEWED_LAYERS]
    for tf in dict.fromkeys(t for t in count_tfs if t):
        c = counts.get(tf)
        bars = closed_bars(ohlc.get(tf) or [], cutoff)
        if not c or not c.get("primary") or not bars:
            continue
        rows = [_row(b) for b in bars]
        engine = count_report(on_bars(c["primary"], rows), on_bars(c.get("alternate"), rows), rows, policy)
        spec = {"time_axis": [(b.t, n) for n, b in enumerate(bars)], "price_axis": [(float("-inf"), 0), (float("inf"), 1)]}
        out += [_item(tf, i) for i in ew_items(engine, spec, status=a1_status(result))
                if i.get("points") and i.get("layer") in REVIEWED_LAYERS]
    return out


SNAP_SECONDS = 86_400          # a larger timeframe's bar (up to one daily bar) holds the point being placed


def on_bars(count, rows):
    """REV-DRAW: the count's points on THIS timeframe's own bars - a point the reading took from a larger timeframe (the
    one count drawn top-down, e.g. its origin on a daily bar) goes on the bar of this timeframe, inside that larger bar,
    whose high or low is nearest its price (the latest on a tie). Points already on a bar stay; a point with no bar of
    this timeframe inside its larger bar stays as it is (and is not drawn)."""
    if not count or not count.get("anchors") or not rows:
        return count
    times = {int(r["t"]) for r in rows}
    out = []
    for a in count["anchors"]:
        t, p = int(a[0]), float(a[1])
        if t not in times:
            near = [r for r in rows if t - SNAP_SECONDS < int(r["t"]) <= t]
            if near:
                best = min(near, key=lambda r: (min(abs(float(r["high"]) - p), abs(float(r["low"]) - p)), -int(r["t"])))
                t = int(best["t"])
        out.append((t, p, *tuple(a)[2:]))
    return dict(count, anchors=out)


def reading_data(data, req):
    """AMW-PARITY: the chart reading's input - the A1 read's data plus the user's own plan settings (ew_plan): his RSI
    period and timeframe (None = RSI divergence not evaluated), his relevance multiplier / percentage and his zone span
    ("wick" / "body", owner ZONE-1C) when set."""
    pol = dict(data.get("ew_policy") or {})
    if req.get("rsi_period"):
        pol["plan_rsi_period"] = int(req["rsi_period"])
    if req.get("rsi_tf"):
        pol["plan_rsi_timeframe"] = str(req["rsi_tf"])
    for key in ("relevance_multiplier", "relevance_pct", "sr_tolerance_pct"):     # AMW-MAP: + the S/R tolerance
        if isinstance(req.get(key), (int, float)) and not isinstance(req.get(key), bool) and req[key] > 0:
            pol[key] = float(req[key])
    if req.get("zone_span") in ("wick", "body"):
        pol["zone_span"] = req["zone_span"]
    hb = req.get("horizon_bars")                                # AMW-CHECK C21: bars of the plan timeframe (information)
    if isinstance(hb, int) and not isinstance(hb, bool) and hb > 0:
        pol["horizon_bars"] = hb
    out = {**data, "ew_policy": pol}
    if isinstance(req.get("grade_settings"), dict):           # TG-GRADE (order 14): the owner's settings of section 2
        out["grade_settings"] = dict(req["grade_settings"])
    return out


STRUCTURE_TAGS = frozenset({"HH", "HL", "LH", "LL", "EQH", "EQL", "SH", "SL", "BOS", "CHOCH", "MSS"})


def _structure_tag(label) -> bool:
    """A market-structure mark (higher high / swing low ...) rather than a wave of the count."""
    word = str(label or "").strip("()?[] ").upper()
    return word in STRUCTURE_TAGS or word.startswith("SWING")


def plan_items(readings, plan, ohlc, cutoff, closed_bars):
    """PAR-D1 (owner: the chart draws only the plan): per timeframe of the one count - its count labels, the plan area
    (that timeframe's own agreeing area, when there is one), the invalidation level and the deciding level. Nothing else:
    no structure marks (higher high / lower low / swing marks), no fresh zones, no REZ box, no next levels, no
    alternate, no guides (the REZ and the zones stay in the plan's data). Levels outside the plan's relevance range are
    left out. A level's tag starts after the newest count label on its timeframe, so a tag never sits on a label."""
    out = []
    rng = (plan or {}).get("relevance")

    def inside(p):
        return rng is None or rng["low"] <= float(p) <= rng["high"]
    for tf, r in (readings or {}).items():
        bars = closed_bars(ohlc.get(tf) or [], cutoff)
        if not bars or not isinstance(r, dict) or not (r.get("labels") or r.get("area")):
            continue
        times = [int(b.t) for b in bars]
        t0, t1 = times[0], times[-1]
        if (plan or {}).get("since_t") is not None:           # the plan's band / levels start at the corrected leg's end
            t0 = min(max(t0, int(plan["since_t"])), t1)
        labels = [x for x in r.get("labels") or [] if not _structure_tag(x.get("label"))
                  and x.get("kind") is None]                     # AMW-MAP layers: drawn by ATP from the reading
        for x in labels:
            out.append({"layer": "Elliott Wave", "shape": "label", "style": "Primary Wave Count", "label": str(x["label"]),
                        "points": [[int(x["t"]), float(x["price"])]], "tf": tf})
        area = r.get("area")
        if area:
            word = "Demand" if area["side"] == "demand" else "Supply"
            out.append({"layer": "Demand–Supply", "shape": "zone", "style": word, "label": f"{word} area",
                        "points": [[t0, float(area["low"])], [t1, float(area["high"])]], "tf": tf})
        newest = max((int(x["t"]) for x in labels), default=None)
        later = [t for t in times if newest is None or t > newest]
        lt0 = max(t0, later[0]) if later else t0                # the tag starts on the first bar after the newest label
        lt0 = min(lt0, t1)
        inval, dec = r.get("invalidation"), r.get("deciding_level")
        for word, p in (("Invalid", inval), ("Decides", None if dec == inval else dec)):
            if p is None or not inside(p):
                continue
            out.append({"layer": "Elliott Wave", "shape": "line", "style": "Level", "label": word,
                        "projected": False, "points": [[lt0, float(p)], [t1, float(p)]], "tf": tf})
    return out


def chart_readings(result, ohlc, context, cutoff, data, counts=None):
    """Owner G0 round 1: one chart reading per timeframe (ew_chart_reading.readings) from each timeframe's OWN closed
    bars - the profile's timeframes and the context timeframes (the daily, D2) - larger first, each the next one's
    context. The A1 read and its signals never see the context bars. Each reading carries the A1 read's first pending
    step (the summary line's "WAIT: ..."); owner G0 round 7: the reading's own commitment condition after a completed
    correction (F3) and the two Q1 sources when they differ (F4, shown beside the plan - owner Q112) go there first."""
    from ew_chart_reading import readings
    from ew_overlay import a1_status
    from market import closed_bars

    frames = {tf: closed_bars(bars or [], cutoff) for tf, bars in {**context, **ohlc}.items()}
    out = readings({tf: bars for tf, bars in frames.items() if bars}, data, cutoff, counts=counts)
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
