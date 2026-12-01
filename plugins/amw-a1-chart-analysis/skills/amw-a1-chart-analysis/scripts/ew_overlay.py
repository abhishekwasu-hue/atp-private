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


def items(engine: dict, spec: dict, *, max_levels: int = 6) -> list[dict]:
    """Overlay items for one chart. Only candles and prices this chart shows are used (the caller fits them)."""
    times = sorted(t for t, _ in spec["time_axis"])
    if not times or not engine or not engine.get("primary"):
        return []
    lo, hi = spec["price_axis"][0][0], spec["price_axis"][-1][0]
    right = times[-1]
    seen = set(times)
    out: list[dict] = []

    def add(layer, points, **attrs):
        if points and all(t in seen and lo <= p <= hi for t, p in points):
            out.append({"layer": layer, "points": [tuple(x) for x in points], **attrs})

    for layer, key in (("Elliott Wave", "primary"), ("Alternate Wave Count", "alternate")):
        count = engine.get(key)
        if not count:
            continue
        anchors = [(t, p) for t, p, *_ in count["anchors"]]
        add(layer, anchors, shape="line", style=layer)
        provisional = count["status"] != "PASS"
        mark = "?" if provisional else ""
        name = readable(count.get("subtype") or count["pattern"])
        for label, anchor in zip(_labels(count["pattern"]), anchors[1:]):
            add(layer, [anchor], label=label + mark, provisional=provisional, style=layer)
        add(layer, [anchors[0]], label=f'{name} ({count["status"]}, guides {(count.get("score_detail") or {}).get("text", "-")})',
            provisional=provisional, style=layer)
        inv = count.get("invalidation")
        if inv:
            add(layer, [(anchors[-1][0], inv["price"]), (right, inv["price"])], shape="line", projected=True,
                label=f'{"Alt " if key == "alternate" else ""}invalidation {inv["price"]:.2f}', style="Invalidation")
    primary_levels = [lv for lv in engine.get("levels", []) if not lv.get("alternate")]
    last_t = engine["primary"]["anchors"][-1][0]
    for lv in primary_levels[:max_levels]:
        add("Fibonacci", [(last_t, lv["price"]), (right, lv["price"])], shape="line", projected=True,
            label=f'{lv["name"]} {lv["price"]:.2f}', style="Fib level")
    # Alternate count's levels (v0.9.1), fewer and marked "Alt", from the alternate's own last anchor.
    if engine.get("alternate"):
        alt_t = engine["alternate"]["anchors"][-1][0]
        for lv in [lv for lv in engine.get("levels", []) if lv.get("alternate")][:max_levels // 2]:
            add("Fibonacci", [(alt_t, lv["price"]), (right, lv["price"])], shape="line", projected=True,
                label=f'Alt {lv["name"]} {lv["price"]:.2f}', style="Alternate Wave Count")
    for c in engine.get("clusters", [])[:3]:
        add("Fibonacci", [(last_t, c["low"]), (right, c["high"])], shape="zone", projected=True,
            label=f'Cluster x{c["count"]}', style="Fib cluster")
    for ch in engine.get("channels", []):
        add("Channels", ch["points"], shape="line", projected=bool(ch.get("projected")), label=ch["name"],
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
