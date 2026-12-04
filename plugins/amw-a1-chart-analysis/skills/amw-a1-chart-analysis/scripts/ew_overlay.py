"""Chart items for the Elliott-wave engine output (ew_engine.run): layers Elliott Wave, Alternate Wave Count,
Fibonacci, Channels, Triangle Thrust and Setups. Observed structure solid; projections dashed (projected=True)."""
from __future__ import annotations

LABELS = {"motive": "12345", "triangle": "ABCDE", "combination": "WXYXZ", "three": "ABC"}


def _labels(pattern: str) -> str:
    if pattern.startswith("triangle") or pattern.endswith("triangle"):
        return LABELS["triangle"]
    if pattern.startswith(("double_", "triple_")):
        return LABELS["combination"]
    if pattern in ("zigzag", "flat") or "flat" in pattern:
        return LABELS["three"]
    return LABELS["motive"]


def zoom_bars(bars, engine: dict, *, minimum: int = 40):
    """The bars from a margin before the earliest count anchor to the last closed bar (a readable count chart)."""
    anchors = [a[0] for key in ("primary", "alternate") for a in (engine.get(key) or {}).get("anchors", [])]
    if not anchors:
        return bars
    idx = next((i for i, b in enumerate(bars) if b.t >= min(anchors)), 0)
    span = len(bars) - idx
    start = max(0, min(idx - span // 2, len(bars) - minimum))
    return bars[start:]


def key_prices(engine: dict, bars, *, per_count: int = 2, reach: float = 1.0) -> list[float]:
    """Prices the engine chart must include: count invalidations, the nearest levels of each count, the triangle
    thrust and setup levels; each at most `reach` x the bars' range beyond it (a far level stays off the chart)."""
    if not bars:
        return []
    lo, hi = min(b.low for b in bars), max(b.high for b in bars)
    span = (hi - lo) or 1.0
    last = bars[-1].close
    out = []
    for key in ("primary", "alternate"):
        c = engine.get(key) or {}
        if (c.get("invalidation") or {}).get("price") is not None:
            out.append(c["invalidation"]["price"])
        levels = [lv["price"] for lv in engine.get("levels", []) if bool(lv.get("alternate")) == (key == "alternate")]
        out += sorted(levels, key=lambda p: abs(p - last))[:per_count]
    if engine.get("thrust"):
        out.append(engine["thrust"]["price"])
    for s in engine.get("setups", []):
        out += [p for p in (s.get("trigger_level"), s.get("invalidation_level")) if p is not None]
    return [p for p in out if lo - reach * span <= p <= hi + reach * span]


def readable(name: str) -> str:
    return str(name).replace("flat_family_subtype_provisional", "flat (subtype provisional)").replace("_", " ")


def _px(price: float) -> str:
    return f"{price:,.0f}" if abs(price) >= 1000 else f"{price:,.2f}"


def count_name(count: dict) -> str:
    """Readable name; a flat whose B passed A's start with C forming reads "expanded flat? (C forming)"."""
    if count.get("forming_reading") == "expanded_flat":
        return "expanded flat? (C forming)"
    return readable(count.get("subtype") or count["pattern"])


def count_text(count: dict) -> str:
    """'(0) 1,400 · A 800 · B 1,450 · C? 930' (a forming last wave carries '?')."""
    names = _labels(count["pattern"])
    prices = [a[1] for a in count["anchors"]]
    forming = not count.get("complete")
    parts = [f"(0) {_px(prices[0])}"]
    for k, (label, price) in enumerate(zip(names, prices[1:]), start=1):
        mark = "?" if forming and k == len(prices) - 1 else ""
        parts.append(f"{label}{mark} {_px(price)}")
    return " · ".join(parts)


def _shares(p: dict | None, a: dict | None) -> tuple[float, float] | None:
    """Prompt 6 L2: the primary's and the alternate's relative weight % against each other."""
    if not p or not a or p.get("weight_raw") is None or a.get("weight_raw") is None:
        return None
    total = p["weight_raw"] + a["weight_raw"]
    return (round(100 * p["weight_raw"] / total, 1), round(100 * a["weight_raw"] / total, 1)) if total else None


def status_lines(engine: dict, status: dict | None = None) -> list[str]:
    """Prompt 4, Part C status panel: PRIMARY / ALTERNATE (or each rejected alternate with the rule it fails) / STALE /
    relabel event / STATUS (WAIT + pending A1 gates) / RSI divergence."""
    p, a = engine.get("primary"), engine.get("alternate")
    lines = []
    shares = _shares(p, a)
    if p:
        state = (p.get("count_state") or {}).get("state") or ""
        weight = f"  {shares[0]}%" if shares else ""                               # prompt 6 L2: weight %
        ratio = f"  B/A {b_over_a(p):.2f}" if b_over_a(p) is not None else ""                # F3: ratios such as B/A
        lines.append(f"PRIMARY: {count_name(p)}{weight}  {count_text(p)}{ratio}  {state}".rstrip())
        c_line = forming_leg_line(p, engine)
        if c_line:
            lines.append(c_line)
    if p:
        inv, conf = p.get("invalidation"), p.get("confirmation")
        level_text = []
        if inv:
            level_text.append(f"invalidation {_px(inv['price'])}")
        if conf:
            level_text.append(f"confirmation: close beyond {_px(conf['price'])}")
        if level_text:
            lines.append("  " + " · ".join(level_text))
    if a:
        weight = f"  {shares[1]}%" if shares else ""
        lines.append(f"ALTERNATE: {count_name(a)}{weight}  {count_text(a)}")
        if shares and shares[1] > shares[0]:
            lines.append("  note: the alternate scores better on the guides; the primary has more rules verified")
    else:
        lines.append("ALTERNATE: none passes the rules")
    # Each rejected alternate with the rule it fails: motive readings first (the ones a trader weighs against a
    # correction), one line per family, at most four.
    family = lambda name: "diagonal" if name in ("leading", "ending") else name          # noqa: E731
    order = sorted(engine.get("rejected_counts", []),
                   key=lambda r: 0 if r["pattern"] in ("impulse", "leading", "ending") else 1)
    seen = set()
    for r in order:
        key = family(r["pattern"])
        if key in seen or len(seen) >= 4:
            continue
        seen.add(key)
        prices = "-".join(_px(x) for x in r["anchors"])
        ids = r.get("failed_ids") or []                                                  # prompt 6: book rule IDs
        named = [f"{i} {k}" if i != k else k for i, k in zip(ids, r["failed"])] if len(ids) == len(r["failed"]) else r["failed"]
        lines.append(f"  rejected: {readable(r['pattern'])} {prices} ({', '.join(named[:2])} FAIL)")
    stale = engine.get("stale", [])[-2:]
    if stale:
        lines.append("STALE: " + "; ".join(
            "-".join(_px(x[1]) for x in st["anchors"])
            + (f" (beyond {_px((st.get('trigger') or {})['level'])})" if (st.get("trigger") or {}).get("level")
               is not None else "") for st in stale))
    if engine.get("relabels"):
        e = engine["relabels"][-1]
        trig = e["trigger"]
        lines.append(f"RELABEL: {e['old']['label']} -> {(e.get('new') or {}).get('label', '-')} "
                     f"({trig['kind'].lower()}" + (f" at {_px(trig['level'])}" if trig.get("level") is not None else "") + ")")
    full = engine.get("full") or {}
    if full:                                                                             # prompt 6 L2: readings
        top = "; ".join(f"{x['pattern']} {x['weight']}%" for x in full.get("pooled", [])[:2])
        lines.append(f"READINGS: {full.get('agreement')} ({top}) · {full.get('status')}")
    got = last_correction(p)                                                             # prompt 7 L2: PR / TR
    if got and got[1].get("tr") is not None:
        rep = got[1]
        name = {3: "wave 4", 1: "wave 2" if (p or {}).get("pattern") in ("impulse", "extended_1", "extended_3",
                                                                          "extended_5", "truncated", "leading", "ending")
                else "B"}[got[0]]
        lines.append(f"TIME {name}: PR {rep['pr']:.2f} | TR {rep['tr']:.2f} ({rep.get('bars_correction')} / "
                     f"{rep.get('bars_wave')} bars) | {rep.get('character') or '-'}")
    if (p or {}).get("time", {}).get("overbalanced"):
        lines.append("  OVERBALANCED in time and price: the larger trend may be changing")
    tm = (p or {}).get("time") or {}
    for br, rl in list(zip(tm.get("degree_breaks", []), tm.get("degree_relabel") or [{}] * 9))[:1]:
        lines.append(f"  degree break: legs {br['legs'][0]}-{br['legs'][1]} ({br['bars'][0]} / {br['bars'][1]} bars)"
                     + (f" -> {rl['note']}" if rl.get("note") else ""))
    tl = full.get("time_live") or {}
    if tl.get("bars_elapsed") is not None:                                               # prompt 7 T10
        nw = tl.get("next_window") or {}
        lines.append(f"TIME live wave {tl.get('position')}: {tl['bars_elapsed']} bars | PR {tl.get('pr')} | TR "
                     f"{tl.get('tr')} | {tl.get('character') or '-'}"
                     + (f" | next {nw['ratio']:g} in {nw['bar'] - tl['last_bar']:+g} bars" if nw and
                        tl.get("last_bar") is not None else ""))
    if tm.get("wave5_projection"):                                                       # prompt 7 T8
        lines.append("  wave-5 bars (book): " + ", ".join(f"{w['ratio']:g} = {w['bars']:g}" for w in tm["wave5_projection"]))
    zone = (engine.get("live") or {}).get("zone") or {}
    if zone.get("low") is not None:                                                      # prompt 6 L2: target zone
        lines.append(f"TARGET ZONE: {_px(zone['low'])}-{_px(zone['high'])} ({', '.join(zone.get('members', []))})")
    live = engine.get("live") or {}
    stale = [x["name"] for x in live.get("projections") or [] if x["state"] == "STALE"]
    if stale:                                                                            # prompt 6 L2 / I2
        nxt = live.get("next_projection")
        lines.append(f"STALE targets: {', '.join(stale[:3])}" + (f" · next {nxt['name']} {_px(nxt['price'])}" if nxt else ""))
    for pl in live.get("plans") or []:                                                   # prompt 6 J1 / J2
        lines.append(f"PLAN {pl['degree']}: {pl['state']} ({pl['structure']})")
    status = status or {}
    pending = status.get("pending") or []
    lines.append(f"STATUS: {status.get('status', 'WAIT')}" + (f" - pending: {', '.join(pending[:4])}" if pending else ""))
    for side, gates in (status.get("sides") or {}).items():                             # F3: pending A1 gates per side
        lines.append(f"  {side}: " + (f"pending {', '.join(gates[:4])}" if gates else "all A1 gates met"))
    rsi = next((c for c in engine.get("confirmations", []) if c.get("count") == "primary"), None)
    if status.get("rsi_pane") is False:
        lines.append("RSI divergence: RSI pane not on chart")                                 # F3 (screenshot mode)
    else:
        lines.append("RSI divergence: " + (str(rsi.get("type") or rsi.get("status") or "none").replace("_", " ").lower()
                                           if rsi else "not read"))
    if status.get("pixel_tolerance") is not None:
        lines.append(f"prices are pixel readings (about +/-{_px(status['pixel_tolerance'])})")
    lines.append("analysis only")
    return lines


def b_over_a(count: dict | None) -> float | None:
    """F3: B's length over A's length for a three-wave correction (zigzag / flat family)."""
    a = (count or {}).get("anchors") or []
    if _labels((count or {}).get("pattern", "")) != LABELS["three"] or len(a) < 3 or a[1][1] == a[0][1]:
        return None
    return abs(a[2][1] - a[1][1]) / abs(a[1][1] - a[0][1])


def forming_leg_line(count: dict, engine: dict) -> str | None:
    """F3: the forming last leg's state: its label, the last closed price, whether the confirmation level is crossed by
    a close, and the lower-degree sub-count of the leg when the engine read one."""
    if count.get("complete") or len(count.get("anchors") or []) < 2:
        return None
    names = _labels(count["pattern"])
    legs = len(count["anchors"]) - 1
    name = names[legs - 1] if legs - 1 < len(names) else "last leg"
    parts = [f"{name} forming"]
    last = engine.get("last_close")
    if last is not None:
        parts.append(f"last close {_px(last)}")
    conf = count.get("confirmation")
    if conf and last is not None:
        d = 1 if count["anchors"][-1][1] > count["anchors"][-2][1] else -1
        crossed = (last - conf["price"]) * d > 0
        parts.append(f"close beyond {_px(conf['price'])}: {'yes' if crossed else 'not yet'}")
    sub = engine.get("sub_count")
    if sub:
        parts.append("sub-count " + " ".join(f"{lab} {_px(p)}" for _, p, lab in sub["labels"]))
    return "  " + " · ".join(parts)


def degree_labels(pattern: str, depth: int) -> list[str]:
    """Lower-degree labels: one degree below the primary a-b-c(-d-e) / w-x-y / (i)-(v); two below a'-b'-c' / 1-5."""
    motive = pattern in ("impulse", "leading", "ending")
    if motive:
        return ["(i)", "(ii)", "(iii)", "(iv)", "(v)"] if depth <= 1 else ["1", "2", "3", "4", "5"]
    base = "wxyxz" if str(pattern).startswith(("double_", "triple_")) else "abcde"
    return [ch if depth <= 1 else ch + "'" for ch in base]


def a1_status(result: dict | None, *, off_screen: bool = False) -> dict:
    """The A1 status for the panel: its status word and the gates still pending (zone visit, closed break, retest)."""
    result = result or {}
    status = "WAIT" if off_screen else str(result.get("status") or "WAIT")
    pending = []
    if off_screen:
        pending.append("latest bars off-screen")
    if status != "SETUP_CONFIRMED":
        if result.get("setup_visit") is None:
            pending.append("zone visit")
        if (result.get("evidence") or {}).get("trigger_break_at") is None:
            pending.append("closed break")
        if result.get("retest_at") is None:
            pending.append("retest close")
    # F3: the gates per side. The side of the A1 zone being worked carries the gates above; the other side has not
    # started, so every gate is pending there (and both wait while the latest bars are off-screen).
    side = (result.get("support") or {}).get("side") or (result.get("trade_plan") or {}).get("side")
    full = (["latest bars off-screen"] if off_screen else []) + ["zone visit", "closed break", "retest close"]
    sides = {"Sell": pending if side == -1 else full, "Buy": pending if side == 1 else full} if side in (1, -1) else \
        {"Sell": pending, "Buy": pending}
    return {"status": status, "pending": pending, "sides": sides}


def wave_items(engine: dict, *, seen_times, price_lo: float, price_hi: float, right: int,
               status: dict | None = None) -> list[dict]:
    """Prompt 4, Part C: the count layout. Primary solid with labelled anchors and prices, the forming leg dashed with
    "?", composed sub-waves in a thin lower-degree style, invalidation and confirmation lines with prices, an alternate
    only when it passes the rules, stale counts grey ("stale"), one small relabel note, and the status panel."""
    out: list[dict] = []
    seen = set(seen_times)

    def add(layer, points, **attrs):
        if points and all(t in seen and price_lo <= p <= price_hi for t, p in points):
            out.append({"layer": layer, "points": [tuple(x) for x in points], **attrs})

    unverified = set(engine.get("unverified_anchors") or [])

    def draw_leg(leg: dict, depth: int) -> None:
        """E4: the next lower degree inside a composed leg (a-b-c / (i)-(v)), and one more below it (a'-b'-c' / 1-5)."""
        run = [(t, p) for t, p, *_ in leg["anchors"]]
        style = "Subwave a-b-c" if depth <= 1 else "Subwave a'-b'-c'"            # F2: purple one degree, teal two
        add("Elliott Wave", run, shape="line", style=style, thin=True)
        names = degree_labels(leg["pattern"], depth)
        for k, (t, p) in enumerate(run[1:-1]):
            if k < len(names):
                add("Elliott Wave", [(t, p)], label=names[k], style=style, small=True)
        for sub in leg.get("composition") or []:
            draw_leg(sub, depth + 1)

    for st in engine.get("stale", [])[-2:]:
        pts = [(t, p) for t, p, *_ in st["anchors"]]
        add("Elliott Wave", pts, shape="line", style="Stale", thin=True, projected=True)
        add("Elliott Wave", [pts[-1]], label="stale", style="Stale", small=True, provisional=True)
    for style, key in (("Elliott Wave", "primary"), ("Alternate Wave Count", "alternate")):
        count = engine.get(key)
        if not count:
            continue
        alt = key == "alternate"
        layer = "Elliott Wave"                      # one wave layer; the alternate differs by its style (colour, dash)
        anchors = [(t, p) for t, p, *_ in count["anchors"]]
        forming = not count.get("complete")
        solid = anchors[:-1] if forming and len(anchors) > 2 else anchors
        add(layer, solid, shape="line", style=style, thick=not alt)                  # F2: primary thick solid
        if forming and len(anchors) >= 2:
            add(layer, anchors[-2:], shape="line", style=style, projected=True)
        names = _labels(count["pattern"])
        tag = "alt " if alt else ""
        # Prompt 9 OUT-2 / E6: a price extreme that is not an orthodox end (e.g. wave 3 above a truncated 5, an expanded
        # flat's B) is drawn with a hollow marker and tagged; orthodox ends keep the filled marker.
        extreme = {pv["t"] for pv in count.get("pivots") or [] if pv.get("non_orthodox_extreme")}
        for k, (label, anchor) in enumerate(zip(names, anchors[1:]), start=1):
            mark = "?" if forming and k == len(anchors) - 1 else ""
            check = " (unverified)" if anchor[0] in unverified else ""
            ext = " (extreme, not orthodox)" if anchor[0] in extreme else ""
            add(layer, [anchor], label=f"{tag}{label}{mark} {_px(anchor[1])}{ext}{check}",
                provisional=bool(mark or check), hollow=anchor[0] in extreme, style=style, boxed=not alt)
        add(layer, [anchors[0]], label=f"{tag}(0) {_px(anchors[0][1])} {count_name(count)}", style=style, boxed=not alt)
        if not alt:
            for leg in count.get("composition") or []:
                draw_leg(leg, 1)
            # E4: a single leg whose inner swings are not readable is marked "unverified" (small, at its middle bar).
            subs = count.get("subdivisions")
            if isinstance(subs, list):
                times = sorted(seen)
                for k, ev in enumerate(subs):
                    if isinstance(ev, dict) or k + 1 >= len(anchors):
                        continue
                    mid = [t for t in times if anchors[k][0] < t < anchors[k + 1][0]]
                    if mid:
                        t = mid[len(mid) // 2]
                        price = anchors[k][1] + (anchors[k + 1][1] - anchors[k][1]) * (
                            (t - anchors[k][0]) / max(1, anchors[k + 1][0] - anchors[k][0]))
                        add("Elliott Wave", [(t, price)], label="unverified", style="Stale", small=True,
                            provisional=True)
        inv = count.get("invalidation")
        if inv:
            add(layer, [(anchors[-1][0], inv["price"]), (right, inv["price"])], shape="line", projected=True,
                label=f'{tag}invalidation {_px(inv["price"])}', style="Invalidation", label_at="start")
        conf = count.get("confirmation")
        if conf and not alt:
            add(layer, [(anchors[-1][0], conf["price"]), (right, conf["price"])], shape="line", projected=True,
                label=f'confirmation: close beyond {_px(conf["price"])}', style="Confirmation", label_at="start")
    extra_items(engine, add, right)
    if engine.get("relabels"):
        trig = engine["relabels"][-1]["trigger"]
        if trig.get("t") is not None and trig.get("level") is not None:
            add("Elliott Wave", [(trig["t"], trig["level"])], label=f'relabel: beyond {_px(trig["level"])}',
                style="Stale", small=True, provisional=True)
    out.extend(i for i in time_items(engine.get("primary"), seen) if all(price_lo <= p <= price_hi for _, p in i["points"]))
    out.append({"layer": "Elliott Wave", "shape": "panel", "points": [], "lines": status_lines(engine, status)})
    return out


def extra_items(engine: dict, add, right) -> None:
    """Prompt 4, F2: gaps (yellow boxes with their book tag), the forming leg's lower-degree impulse (light blue) with
    its sub-count invalidation (orange dashed) and WATCH area (purple, "not an entry"), and the grey retracement levels
    of the prior motive with their ratios. Every value comes from the engine output; `add` drops what is off the chart."""
    for g in engine.get("gaps") or []:
        add("Elliott Wave", [(g["t0"], g["low"]), (g["t1"], g["high"])], shape="zone", style="Gap", label=g["tag"],
            small=True)
    sub = engine.get("sub_count")
    if sub:
        pts = [tuple(a) for a in sub["anchors"]]
        add("Elliott Wave", pts, shape="line", style="Subwave", thin=True)
        for t, p, lab in sub["labels"]:
            add("Elliott Wave", [(t, p)], label=f"{lab} {_px(p)}", style="Subwave", small=True, boxed=True)
        inv = sub["invalidation"]
        add("Elliott Wave", [(pts[1][0], inv["price"]), (right, inv["price"])], shape="line", projected=True,
            style="Sub invalidation", label=f'{inv["text"]} {_px(inv["price"])}', label_at="start", small=True)
        w = sub.get("watch")
        if w:
            add("Elliott Wave", [(w["from_t"], w["low"]), (right, w["high"])], shape="zone", style="Watch",
                label=f'WATCH (not an entry) {_px(w["low"])}-{_px(w["high"])}', small=True)
    live_items(engine, add, right)
    p = engine.get("primary") or {}
    if p.get("anchors"):
        t0 = p["anchors"][0][0]
        for r in engine.get("retracements") or []:
            add("Elliott Wave", [(t0, r["price"]), (right, r["price"])], shape="line", projected=True, thin=True,
                style="Retracement", label=f'{r["ratio"]:g} {_px(r["price"])}', label_at="start", small=True)


def live_items(engine: dict, add, right) -> None:
    """Prompt 6 L2 (engine["live"], ew_full.live_state): the target zone box labelled with its contributing
    measurements, the projections already crossed drawn grey ("stale"), and - when the chart's own primary has no
    sub-count - the forming leg's sub-count in the lower-degree style."""
    live = engine.get("live") or {}
    z = live.get("zone") or {}
    if z.get("low") is not None and live.get("zone_from_t") is not None:
        add("Fibonacci", [(live["zone_from_t"], z["low"]), (right, z["high"])], shape="zone", projected=True,
            style="Fib cluster", label=f'TARGET ZONE {_px(z["low"])}-{_px(z["high"])}: ' + " | ".join(z.get("members", [])))
    t0 = live.get("from_t")
    for pr in [x for x in live.get("projections") or [] if x["state"] == "STALE"][:4]:
        if t0 is not None:
            add("Fibonacci", [(t0, pr["price"]), (right, pr["price"])], shape="line", projected=True, thin=True,
                style="Stale", label=f'stale {pr["name"]} {_px(pr["price"])}', label_at="start", small=True)
    sub = live.get("sub_count")
    if sub and not engine.get("sub_count") and sub.get("rules") != "FAIL":
        pts = [tuple(sub["start"])] + [(t, p) for t, p, _ in sub["labels"]]
        add("Elliott Wave", pts, shape="line", style="Subwave", thin=True)
        for t, p, lab in sub["labels"]:
            add("Elliott Wave", [(t, p)], label=f"{lab} {_px(p)}", style="Subwave", small=True, boxed=True)


def last_correction(count: dict | None) -> tuple[int, dict] | None:
    """Prompt 7: the count's last measured correction (wave 4, else wave 2, else B) and its time report."""
    t = (count or {}).get("time") or {}
    for key, k in (("wave4", 3), ("wave2", 1), ("B", 1)):
        if t.get(key) and t[key].get("pr") is not None:
            return k, t[key]
    return None


def time_items(count: dict | None, seen) -> list[dict]:
    """Prompt 7 L2: a time box (width = duration, height = price range) for the corrected wave and for its correction,
    labelled "PR x.xx | TR y.yy | character", and the time windows that fall inside the drawn bars (no dates)."""
    got = last_correction(count)
    if not got:
        return []
    k, rep = got
    a = count["anchors"]
    if k + 1 >= len(a):
        return []
    wave, corr = (a[k - 1], a[k]), (a[k], a[k + 1])
    label = f'PR {rep["pr"]:.2f} | TR {rep["tr"]:.2f} | {rep.get("character") or "-"}' if rep.get("tr") is not None else None
    items = [{"layer": "Elliott Wave", "shape": "zone", "style": "Time box", "thin": True,
              "points": [(wave[0][0], wave[0][1]), (wave[1][0], wave[1][1])], "label": "corrected wave"},
             {"layer": "Elliott Wave", "shape": "zone", "style": "Time box",
              "points": [(corr[0][0], corr[0][1]), (corr[1][0], corr[1][1])], "label": label}]
    times = sorted(seen)
    if wave[1][0] in times:
        i_end = times.index(wave[1][0])
        for w in rep.get("windows") or []:
            centre = i_end + int(round(w["ratio"] * (rep.get("bars_wave") or 0)))
            half = int(round(w["half"]))
            j0, j1 = centre - half, centre + half
            if j1 < 0:
                continue
            # L2: a light vertical band over the full plot height, labelled with the ratio only (no dates). Bands right
            # of the last drawn bar are placed by the chart's own bar spacing (overlay "vband"); a band that would
            # fall outside the plot is not drawn (the live next window is in the status panel's TIME line).
            items.append({"layer": "Elliott Wave", "shape": "vband", "style": "Time window", "thin": True,
                          "points": [], "bars": (max(0, j0), j1), "label": f'{w["ratio"]:g}',
                          "ahead": j1 >= len(times)})
    return items


def items(engine: dict, spec: dict, *, max_levels: int = 6, status: dict | None = None) -> list[dict]:
    """Overlay items for one chart. Only candles and prices this chart shows are used (the caller fits them)."""
    times = sorted(t for t, _ in spec["time_axis"])
    if not times or not engine:
        return []
    lo, hi = spec["price_axis"][0][0], spec["price_axis"][-1][0]
    if not engine.get("primary"):
        # Prompt 6 L2: the full engine's live state (target zone, stale targets, forming sub-count) belongs to the
        # verified readings primary; it is drawn with the status panel even when the chart's own primary is missing.
        if not engine.get("live"):
            return []
        return wave_items(engine, seen_times=times, price_lo=lo, price_hi=hi, right=times[-1], status=status)
    right = times[-1]
    seen = set(times)
    out: list[dict] = wave_items(engine, seen_times=times, price_lo=lo, price_hi=hi, right=right, status=status)

    def add(layer, points, **attrs):
        if points and all(t in seen and lo <= p <= hi for t, p in points):
            out.append({"layer": layer, "points": [tuple(x) for x in points], **attrs})

    primary_levels = [lv for lv in engine.get("levels", []) if not lv.get("alternate")]
    last_t = engine["primary"]["anchors"][-1][0]
    for lv in primary_levels[:max_levels]:
        add("Fibonacci", [(last_t, lv["price"]), (right, lv["price"])], shape="line", projected=True,
            label=f'conditional {lv["name"]} {lv["price"]:.2f}', style="Fib level", label_at="start")
    # Alternate count's levels (v0.9.1), fewer and marked "Alt", from the alternate's own last anchor.
    if engine.get("alternate"):
        alt_t = engine["alternate"]["anchors"][-1][0]
        for lv in [lv for lv in engine.get("levels", []) if lv.get("alternate")][:max_levels // 2]:
            add("Fibonacci", [(alt_t, lv["price"]), (right, lv["price"])], shape="line", projected=True,
                label=f'Alt conditional {lv["name"]} {lv["price"]:.2f}', style="Alternate Wave Count", label_at="start")
    for c in engine.get("clusters", [])[:3]:
        # F2: the green cluster box lists its contributing measurements.
        members = " | ".join(str(m) for m in (c.get("members") or [])[:4])
        add("Fibonacci", [(last_t, c["low"]), (right, c["high"])], shape="zone", projected=True,
            label=f'CLUSTER {_px(c["low"])}-{_px(c["high"])}: {members}' if members else f'Cluster x{c["count"]}',
            style="Fib cluster")
    off = off_chart_note(engine, lo, hi, max_levels)
    if off:
        out.append(off)
    for ch in engine.get("channels", []):
        # Prompt 8 CH-OUT: base lines solid, parallels dashed; the line's value at the last bar printed at its end.
        value = f' {ch["value_last"]:,.2f}' if ch.get("value_last") is not None else ""
        pts, light = list(ch["points"]), ch.get("light_from")
        if ch.get("next_value") is not None and pts and right > pts[-1][0]:
            # CH-OUT: the part right of the last closed bar (the chart's next-bar slot) is projected: drawn lighter.
            pts.append((right, ch["next_value"]))
            light = len(pts) - 2 if light is None else light
        add("Channels", pts, shape="line", projected=bool(ch.get("projected")), label=ch["name"] + value,
            light_from=light,
            style="Alternate Wave Count" if ch.get("alternate") else "Channel")
    th = engine.get("thrust")
    if th:
        price, where = th["price"], ""
        if not lo <= price <= hi:                      # beyond the chart: mark it at the edge, say so in the label
            pad = (hi - lo) * .02
            price, where = (hi - pad, " (above chart)") if th["price"] > hi else (lo + pad, " (below chart)")
        add("Triangle Thrust", [(th["t"], price), (right, price)], shape="line", projected=True,
            label=f'Thrust min {th["price"]:.2f}{where}', style="Thrust")
    for s in engine.get("setups", []):
        tag = f'{s["id"]} {s["side"]} {s["state"]}'
        if s.get("trigger_level") is not None:
            add("Setups", [(last_t, s["trigger_level"]), (right, s["trigger_level"])], shape="line",
                projected=True, label=f'{tag} trigger {s["trigger_level"]:.2f}', style="Trigger")
        if s.get("invalidation_level") is not None:
            add("Setups", [(last_t, s["invalidation_level"]), (right, s["invalidation_level"])], shape="line",
                projected=True, label=f'{s["id"]} invalidation {s["invalidation_level"]:.2f}', style="Invalidation")
    return out


def off_chart_note(engine: dict, lo: float, hi: float, max_levels: int = 6) -> dict | None:
    """Prompt 4, F2: the primary's projections beyond the drawn price range, as ONE boxed note at the bottom edge,
    labelled conditional (never drawn as lines off the chart)."""
    far = [lv for lv in engine.get("levels", []) if not lv.get("alternate") and not lo <= lv["price"] <= hi][:max_levels]
    if not far:
        return None
    text = " | ".join(f'{lv["name"]} {_px(lv["price"])}' for lv in far)
    return {"layer": "Fibonacci", "shape": "note", "style": "Off-chart", "points": [],
            "lines": [f"Next (off-chart, conditional): {text}"]}
