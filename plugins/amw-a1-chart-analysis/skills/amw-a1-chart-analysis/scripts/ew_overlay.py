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
    """'(0) 25,995 · A 25,335 · B 26,081 · C? 25,532' (a forming last wave carries '?')."""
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
        lines.append(f"PRIMARY: {count_name(p)}{weight}  {count_text(p)}  {state}".rstrip())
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
    for br in ((p or {}).get("time") or {}).get("degree_breaks", [])[:1]:
        lines.append(f"  degree break: legs {br['legs'][0]}-{br['legs'][1]} ({br['bars'][0]} / {br['bars'][1]} bars)")
    zone = (engine.get("live") or {}).get("zone") or {}
    if zone.get("low") is not None:                                                      # prompt 6 L2: target zone
        lines.append(f"TARGET ZONE: {_px(zone['low'])}-{_px(zone['high'])} ({', '.join(zone.get('members', []))})")
    status = status or {}
    pending = status.get("pending") or []
    lines.append(f"STATUS: {status.get('status', 'WAIT')}" + (f" - pending: {', '.join(pending[:4])}" if pending else ""))
    rsi = next((c for c in engine.get("confirmations", []) if c.get("count") == "primary"), None)
    lines.append("RSI divergence: " + (str(rsi.get("type") or rsi.get("status") or "none").replace("_", " ").lower()
                                       if rsi else "not read"))
    return lines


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
    return {"status": status, "pending": pending}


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
        add("Elliott Wave", run, shape="line", style="Subwave", thin=True)
        names = degree_labels(leg["pattern"], depth)
        for k, (t, p) in enumerate(run[1:-1]):
            if k < len(names):
                add("Elliott Wave", [(t, p)], label=names[k], style="Subwave", small=True)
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
        add(layer, solid, shape="line", style=style)
        if forming and len(anchors) >= 2:
            add(layer, anchors[-2:], shape="line", style=style, projected=True)
        names = _labels(count["pattern"])
        tag = "alt " if alt else ""
        for k, (label, anchor) in enumerate(zip(names, anchors[1:]), start=1):
            mark = "?" if forming and k == len(anchors) - 1 else ""
            check = " (unverified)" if anchor[0] in unverified else ""
            add(layer, [anchor], label=f"{tag}{label}{mark} {_px(anchor[1])}{check}",
                provisional=bool(mark or check), style=style)
        add(layer, [anchors[0]], label=f"{tag}(0) {_px(anchors[0][1])} {count_name(count)}", style=style)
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
    if engine.get("relabels"):
        trig = engine["relabels"][-1]["trigger"]
        if trig.get("t") is not None and trig.get("level") is not None:
            add("Elliott Wave", [(trig["t"], trig["level"])], label=f'relabel: beyond {_px(trig["level"])}',
                style="Stale", small=True, provisional=True)
    out.extend(i for i in time_items(engine.get("primary"), seen) if all(price_lo <= p <= price_hi for _, p in i["points"]))
    out.append({"layer": "Elliott Wave", "shape": "panel", "points": [], "lines": status_lines(engine, status)})
    return out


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
        lo, hi = min(wave[0][1], corr[1][1]), max(wave[0][1], wave[1][1])
        for w in rep.get("windows") or []:
            centre = i_end + int(round(w["ratio"] * (rep.get("bars_wave") or 0)))
            half = int(round(w["half"]))
            j0, j1 = centre - half, centre + half
            if 0 <= j0 and j1 < len(times):
                items.append({"layer": "Elliott Wave", "shape": "zone", "style": "Time window", "thin": True,
                              "points": [(times[j0], lo), (times[j1], hi)], "label": f'{w["ratio"]:g}'})
    return items


def items(engine: dict, spec: dict, *, max_levels: int = 6, status: dict | None = None) -> list[dict]:
    """Overlay items for one chart. Only candles and prices this chart shows are used (the caller fits them)."""
    times = sorted(t for t, _ in spec["time_axis"])
    if not times or not engine or not engine.get("primary"):
        return []
    lo, hi = spec["price_axis"][0][0], spec["price_axis"][-1][0]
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
        add("Fibonacci", [(last_t, c["low"]), (right, c["high"])], shape="zone", projected=True,
            label=f'Cluster x{c["count"]}', style="Fib cluster")
    for ch in engine.get("channels", []):
        # Prompt 8 CH-OUT: base lines solid, parallels dashed; the line's value at the last bar printed at its end.
        value = f' {ch["value_last"]:,.2f}' if ch.get("value_last") is not None else ""
        add("Channels", ch["points"], shape="line", projected=bool(ch.get("projected")), label=ch["name"] + value,
            light_from=ch.get("light_from"),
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
