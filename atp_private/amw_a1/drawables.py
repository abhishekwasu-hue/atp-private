"""AMW-BOT A3: the plugin's own chart items (from the child, `_child.chart_items`) -> ATP's optional `EngineResult.drawables`
(contract.Drawable / DrawPoint, concept keys in contract.DRAW_CONCEPTS).

Only a mapping: every shape, point, price and label is the plugin builder's own (ew_overlay.items, auto_chart.build_items);
nothing is drawn here that the plugin does not draw, and no number is added.

- concept: from the item's layer (and, where one layer holds two concepts, its style / the side word of its label):
  Elliott Wave -> wave (the alternate's style / "alt " label -> wave_alt), Fibonacci -> fib, Channels -> channel,
  Triangle Thrust -> triangle, Setups -> setup, Demand-Supply -> zone_demand / zone_supply (a swap level is the other side,
  as the plugin's own swap zone; a spring mark belongs to the zone item before it), Market Structure -> structure,
  Trade Setup -> trade_entry (Trigger, Entry) / trade_stop (Stop) / trade_target (Target).
- kind: a zone -> box; a line -> polyline (more than two points, or one drawn light from a segment), level (two points at
  one price) or line; a single point -> marker (the plugin's event marks: Entry, Spring, Sweep) or label.
- style: the plugin's grey "no longer live" styles (Stale count, Broken zone) -> light; projected -> dashed; else solid.
- label: the plugin's text; a provisional item's label ends with "?".
"""
from datetime import UTC, datetime

LAYER_CONCEPT = {"Fibonacci": "fib", "Channels": "channel", "Triangle Thrust": "triangle", "Setups": "setup",
                 "Market Structure": "structure"}
TRADE_CONCEPT = {"Trigger": "trade_entry", "Entry": "trade_entry", "Stop": "trade_stop", "Target": "trade_target"}
ZONE_LAYER = "Demand–Supply"
SIDE_CONCEPT = {"Demand": "zone_demand", "Supply": "zone_supply"}
OTHER_SIDE = {"zone_demand": "zone_supply", "zone_supply": "zone_demand"}
MARKS = {"Entry", "Spring", "Sweep"}
LIGHT = {"Stale", "Broken"}


def concept_of(item, previous_zone=None):
    """The ATP concept of one plugin item, or None when the item has no concept (it is then not drawn)."""
    layer, style, label = item.get("layer"), item.get("style"), str(item.get("label") or "")
    if layer == "Elliott Wave":
        alt = style == "Alternate Wave Count" or (style == "Invalidation" and label.startswith("alt "))
        return "wave_alt" if alt else "wave"
    if layer == "Trade Setup":
        return TRADE_CONCEPT.get(style)
    if layer == ZONE_LAYER:
        if style in SIDE_CONCEPT:
            return SIDE_CONCEPT[style]
        if style == "Spring":
            return previous_zone
        if style == "Swap":                                  # "Swap level (was Demand)": the plugin's swap zone is the other side
            was = next((c for w, c in SIDE_CONCEPT.items() if f"(was {w})" in label), None)
            return OTHER_SIDE.get(was)
        return next((c for w, c in SIDE_CONCEPT.items() if label.startswith(w)), None)      # Broken: "Demand dead", ...
    return LAYER_CONCEPT.get(layer)


def kind_of(item):
    points = item.get("points") or []
    if item.get("shape") == "zone":
        return "box"
    if item.get("shape") == "line":
        if len(points) > 2 or item.get("light_from") is not None:
            return "polyline"
        return "level" if len(points) == 2 and points[0][1] == points[1][1] else "line"
    return "marker" if item.get("style") in MARKS else "label"


def style_of(item):
    if item.get("style") in LIGHT:
        return "light"
    return "dashed" if item.get("projected") else "solid"


def label_of(item):
    label = item.get("label")
    if label is None:
        return None
    label = str(label)
    return label + "?" if item.get("provisional") and not label.endswith("?") else label


def to_drawables(items, contract, to_atp):
    """Plugin items -> contract.Drawable tuple. `to_atp` maps the plugin's timeframe keys to ATP's."""
    out = []
    zone = None
    for item in items or []:
        concept = concept_of(item, zone)
        if item.get("layer") == ZONE_LAYER and item.get("style") != "Spring":
            zone = concept
        points = item.get("points") or []
        if concept is None or not points or item.get("tf") not in to_atp:
            continue
        kind = kind_of(item)
        out.append(contract.Drawable(
            concept=concept, kind=kind, timeframe=to_atp[item["tf"]],
            points=tuple(contract.DrawPoint(at=datetime.fromtimestamp(int(t), UTC), price=float(p)) for t, p in points),
            label=label_of(item), style=style_of(item),
            light_from=item.get("light_from") if kind == "polyline" else None))
    return tuple(out)
