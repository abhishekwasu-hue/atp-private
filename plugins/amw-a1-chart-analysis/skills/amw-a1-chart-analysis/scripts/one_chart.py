"""Prompt 12, PART X4: ONE chart per analysis (any chart, any theme) and the Marathi report in the order's sequence.

The chart is drawn from the original screenshot (or a plotted OHLC series, `render_series`) and the engine report:
  - wave labels at the pivots, coloured by degree, at most two degrees (larger = yellow, forming / corrective = violet);
  - the book channel lines (prompt 8) blue; retracement levels .382 green / .5 orange / .618 red, dashed, only RIGHT of
    the last bar, value at the line's left end; the target zone as a translucent box with an outline at the right edge;
    invalidation red dashed, confirmation orange dashed;
  - at most the last BOS / CHoCH as one short line, at most two zones (nearest valid above / below the last price), at
    most Policy.max_chart_levels (6) horizontal levels; no HH / HL / LH / LL labels; time windows only right of the last
    bar; stale counts are not drawn; the forming leg is labelled at its current extreme;
  - a panel of at most 7 lines BELOW the chart (the canvas is extended); labels never cover a pivot candle (moved, with
    a leader line); bold text about 1.1% of the image width; no white or bordered label boxes (a backing, when the
    label sits on chart content, is the chart's own background colour at alpha ~0.85); colours picked for contrast with
    the detected background; prices only on key pivots; no legend boxes (the meaning is in the panel).

Input contract (read defensively; every key may be missing):
  engine["top_down"] = {"largest": STRUCT|None, "following": STRUCT|None, "forming": STRUCT|None, "rejected": [...],
                        "context": ..., "origin_verified": bool}
  STRUCT = {"pattern", "direction", "degree": int, "labels": [{"label", "index", "price", "degree"}], "complete": bool}
  engine["discrimination"] = {"status": "AMBIGUOUS"|"PRIMARY", "primary": {"pattern", "position", "weight"},
                              "alternate": ..., "deciding_level": {"price", "feature", "selects"}|None, "why": [...]}
  Without top_down the primary count's anchors (and the forming leg's sub-count) are labelled instead.

`chart` (geometry): {"plot": [l, t, r, b], "time_axis": [(t, x), ...], "price_axis": [[price, y], >= 3],
  "scale": "linear"|"log", "bars": [{"t", "high", "low", ...}] (closed bars, optional), "last_t": t (optional)}.
`extras`: {"last_price", "zones": [{"side": 1|-1|"Demand"|"Supply", "low", "high", "state", "formed"}],
  "structure_event": {"label": "BOS"|"CHoCH", "price", "t0", "t1"}, "trend": str, "status": a1_status dict,
  "pixel_tolerance": float, "rsi_pane": bool, "instrument", "timeframe"}.
"""
from __future__ import annotations

from bisect import bisect_left
from statistics import median

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
STRUCTURE_TOKENS = {"HH", "HL", "LH", "LL"}
LEVEL_KINDS = ("invalidation", "confirmation", "target_zone", "zone", "bos")   # X4.3: count towards the 6 levels
RIGHT_ONLY = ("invalidation", "confirmation", "retracement", "target_zone")     # X4.1: drawn right of the last bar
BROKEN = ("BROKEN_DEAD", "ROLE_REVERSAL_CANDIDATE")
RETRACE_RATIOS = (.382, .5, .618)
MOTIVE = ("impulse", "leading", "ending", "extended_1", "extended_3", "extended_5", "truncated")

PALETTE = {
    "dark": {"larger": (255, 214, 10), "forming": (188, 140, 255), "channel": (56, 139, 253),
             ".382": (63, 185, 80), ".5": (255, 166, 87), ".618": (248, 81, 73), "invalidation": (248, 81, 73),
             "confirmation": (255, 166, 87), "target": (248, 81, 73), "demand": (63, 185, 80),
             "supply": (248, 81, 73), "bos": (139, 148, 158), "time": (139, 148, 158), "text": (230, 237, 243),
             "muted": (139, 148, 158)},
    "light": {"larger": (161, 98, 7), "forming": (109, 40, 217), "channel": (29, 78, 216),
              ".382": (21, 128, 61), ".5": (194, 65, 12), ".618": (185, 28, 28), "invalidation": (185, 28, 28),
              "confirmation": (194, 65, 12), "target": (185, 28, 28), "demand": (21, 128, 61),
              "supply": (185, 28, 28), "bos": (75, 85, 99), "time": (107, 114, 128), "text": (17, 24, 39),
              "muted": (75, 85, 99)},
}


def _policy_value(policy, name, default):
    return getattr(policy, name, default) if policy is not None else default


def _px(price: float) -> str:
    return f"{price:,.0f}" if abs(price) >= 1000 else f"{price:,.2f}"


def _ratio(r: float) -> str:
    return f"{r:.3f}".rstrip("0").rstrip(".") if r < 1 else f"{r:g}"


def _font(size: int, bold: bool = True):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT_BOLD if bold else FONT_REGULAR, size)
    except OSError:
        return ImageFont.load_default(size=size)


# --------------------------------------------------------------------------------------------------------------------
# theme and geometry
# --------------------------------------------------------------------------------------------------------------------

def detect_theme(image, plot=None) -> dict:
    """The chart's background colour (most common colour of the price pane, sampled on a grid) and whether the theme is
    dark (luminance < 128); `palette` holds the role colours chosen for contrast with it."""
    rgb = image.convert("RGB")
    x0, y0, x1, y1 = plot or (0, 0, rgb.width - 1, rgb.height - 1)
    counts: dict = {}
    sx, sy = max(1, (x1 - x0) // 120), max(1, (y1 - y0) // 80)
    for y in range(int(y0), int(y1) + 1, sy):
        for x in range(int(x0), int(x1) + 1, sx):
            r, g, b = rgb.getpixel((x, y))
            key = (r // 8, g // 8, b // 8)
            counts[key] = counts.get(key, 0) + 1
    q = max(counts, key=counts.get)
    # the exact colour: the first sampled pixel in the winning bucket
    bg = next(rgb.getpixel((x, y)) for y in range(int(y0), int(y1) + 1, sy) for x in range(int(x0), int(x1) + 1, sx)
              if tuple(c // 8 for c in rgb.getpixel((x, y))) == q)
    lum = .299 * bg[0] + .587 * bg[1] + .114 * bg[2]
    theme = "dark" if lum < 128 else "light"
    return {"background": tuple(bg), "theme": theme, "palette": PALETTE[theme]}


class Geometry:
    """Bar time <-> pixel x (candle centres; beyond the last bar by the chart's own bar pitch) and price <-> pixel y."""

    def __init__(self, chart: dict):
        from overlay import price_mapping
        self.plot = list(chart["plot"])
        axis = sorted((tuple(p) for p in chart["time_axis"]), key=lambda a: a[0])
        self.times = [t for t, _ in axis]
        self.xs = [x for _, x in axis]
        self.y, self.price = price_mapping([list(a) for a in chart["price_axis"]], chart.get("scale", "linear"))
        dx = [b - a for a, b in zip(self.xs, self.xs[1:]) if b > a]
        dt = [b - a for a, b in zip(self.times, self.times[1:]) if b > a]
        self.pitch = float(chart.get("pitch") or (median(dx) if dx else 8.0))
        self.step = float(median(dt) if dt else 1.0)
        self.bars = {b["t"]: b for b in chart.get("bars") or []}
        last = chart.get("last_t")
        if last is None:
            last = max(self.bars) if self.bars else self.times[-1]
        self.last_t = last
        self.last_x = self.x(last)
        self.half = max(2.0, self.pitch * .4)

    def shift(self, at: float, by: float) -> None:
        """A strip of `by` pixels was inserted at x = `at`: every x right of it moves (the price axis keeps its y)."""
        self.xs = [x + by if x >= at else x for x in self.xs]
        self.plot[2] += by                          # the strip is inserted at the pane's right edge: the pane widens
        if self.last_x >= at:
            self.last_x += by

    def x(self, t) -> float:
        i = bisect_left(self.times, t)
        if i < len(self.times) and self.times[i] == t:
            return float(self.xs[i])
        if i == 0:
            return self.xs[0] - (self.times[0] - t) / self.step * self.pitch
        if i == len(self.times):
            return self.xs[-1] + (t - self.times[-1]) / self.step * self.pitch
        t0, t1, x0, x1 = self.times[i - 1], self.times[i], self.xs[i - 1], self.xs[i]
        return x0 + (x1 - x0) * (t - t0) / (t1 - t0)

    def index_t(self, index):
        if index is None:
            return None
        i = int(index)
        if 0 <= i < len(self.times):
            return self.times[i]
        return None

    def visible(self, price) -> bool:
        return price is not None and self.plot[1] <= self.y(price) <= self.plot[3]

    def candle_box(self, t, price=None) -> tuple:
        x = self.x(t)
        bar = self.bars.get(t)
        if bar:
            return (x - self.half, self.y(bar["high"]) - 1, x + self.half, self.y(bar["low"]) + 1)
        y = self.y(price)
        return (x - self.half, y - self.half, x + self.half, y + self.half)


# --------------------------------------------------------------------------------------------------------------------
# what to draw (pure; prices and times only)
# --------------------------------------------------------------------------------------------------------------------

def _motive(pattern) -> bool:
    return str(pattern or "") in MOTIVE


def _names(pattern) -> str:
    from ew_overlay import _labels
    return _labels(str(pattern or "zigzag"))


def wave_structures(engine: dict, geom: Geometry | None = None) -> list[dict]:
    """At most two degrees (X4.1): [{"role": "larger"|"forming", "pattern", "complete", "labels": [{"label", "t",
    "price"}]}]. top_down (largest, then following or forming) when present; else the primary count and the forming
    leg's sub-count. Stale counts are never returned (X4.4)."""
    out = []
    td = engine.get("top_down") or {}
    picks = [s for s in (td.get("largest"), td.get("following") or td.get("forming")) if s and s.get("labels")]
    if not picks and td.get("forming") and td["forming"].get("labels"):
        picks = [td["forming"]]
    for role, s in zip(("larger", "forming"), picks):
        labels = []
        for lab in s["labels"]:
            t = lab.get("t")
            if t is None and geom is not None:
                t = geom.index_t(lab.get("index"))
            if t is None or lab.get("price") is None:
                continue
            labels.append({"label": str(lab["label"]), "t": t, "price": float(lab["price"])})
        if labels:
            out.append({"role": role, "pattern": s.get("pattern"), "direction": s.get("direction"),
                        "complete": bool(s.get("complete", True)), "degree": s.get("degree"), "labels": labels})
    if out:
        return out
    p = engine.get("primary")
    if p and p.get("anchors"):
        names = _names(p.get("pattern"))
        anchors = [(a[0], float(a[1])) for a in p["anchors"]]
        labels = [{"label": "0", "t": anchors[0][0], "price": anchors[0][1]}]
        labels += [{"label": n, "t": t, "price": pr} for n, (t, pr) in zip(names, anchors[1:])]
        out.append({"role": "larger", "pattern": p.get("pattern"), "complete": bool(p.get("complete")),
                    "labels": labels})
    live_sub = (engine.get("live") or {}).get("sub_count") or {}
    sub = engine.get("sub_count") or (live_sub if live_sub.get("rules") != "FAIL" else None)
    if sub and sub.get("labels"):
        out.append({"role": "forming", "pattern": "impulse", "complete": False,
                    "labels": [{"label": str(lab), "t": t, "price": float(pr)} for t, pr, lab in sub["labels"]]})
    return out[:2]


def _one_label_per_pivot(structures: list[dict]) -> list[dict]:
    """A pivot labelled by the larger degree keeps that one label: the forming degree's label at the same bar (its start,
    which is the larger wave's end) is not drawn again on top of it."""
    larger = {lab["t"] for s in structures if s["role"] == "larger" for lab in s["labels"]}
    out = []
    for s in structures:
        if s["role"] == "forming":
            s = dict(s, labels=[lab for lab in s["labels"] if lab["t"] not in larger])
        if s["labels"]:
            out.append(s)
    return out


def _current_extreme(geom: Geometry, after_t, rising: bool):
    """The forming leg's current extreme: the highest high (rising) / lowest low after the previous label's bar."""
    bars = [b for t, b in sorted(geom.bars.items()) if after_t < t <= geom.last_t]
    if not bars:
        return None
    b = max(bars, key=lambda r: r["high"]) if rising else min(bars, key=lambda r: r["low"])
    return b["t"], float(b["high"] if rising else b["low"])


def wave_labels(structures: list[dict], geom: Geometry) -> list[dict]:
    """Label records: text, pivot time / price, side (+1 above a high, -1 below a low), role, priority. Prices only on
    key pivots (the larger structure's origin and its extreme ends); the forming last label moves to the current
    extreme with '?'."""
    out = []
    for s in structures:
        labs = [dict(x) for x in s["labels"] if x["t"] <= geom.last_t]
        if not labs:
            continue
        if not s["complete"] and len(labs) >= 2:
            rising = labs[-1]["price"] > labs[-2]["price"]
            got = _current_extreme(geom, labs[-2]["t"], rising)
            if got:
                labs[-1]["t"], labs[-1]["price"] = got
            if not labs[-1]["label"].endswith("?"):
                labs[-1]["label"] += "?"
        prices = [x["price"] for x in labs]
        for k, x in enumerate(labs):
            nb = [prices[j] for j in (k - 1, k + 1) if 0 <= j < len(prices)]
            side = 1 if all(x["price"] >= q for q in nb) else -1
            key = s["role"] == "larger" and (k == 0 or x["price"] in (max(prices), min(prices)))
            text = x["label"] + (f"  {_px(x['price'])}" if key else "")
            out.append({"kind": "wave", "role": s["role"], "text": text, "t": x["t"], "price": x["price"],
                        "side": side, "priority": 0 if s["role"] == "larger" else 1})
    return out


def _retracements(engine: dict) -> list[dict]:
    """X4.1: .382 / .5 / .618 of the largest completed structure (top_down) when given, else the engine's retracements of
    the prior motive."""
    td = engine.get("top_down") or {}
    big = td.get("largest")
    if big and big.get("complete") and len(big.get("labels") or []) >= 2:
        p0, p1 = float(big["labels"][0]["price"]), float(big["labels"][-1]["price"])
        return [{"ratio": r, "price": p1 - (p1 - p0) * r} for r in RETRACE_RATIOS]
    out = []
    for r in engine.get("retracements") or []:
        if any(abs(float(r["ratio"]) - q) < 1e-6 for q in RETRACE_RATIOS):
            out.append({"ratio": float(r["ratio"]), "price": float(r["price"])})
    return out


def nearest_zones(zones, last_price) -> list[dict]:
    """X4.3: the nearest valid (not broken / dead) zone above and below the last price (at most two)."""
    if last_price is None:
        return []
    valid = [z for z in zones or [] if z.get("state") not in BROKEN and z.get("low") is not None]
    above = [z for z in valid if z["low"] > last_price]
    below = [z for z in valid if z["high"] < last_price]
    inside = [z for z in valid if z["low"] <= last_price <= z["high"]]
    out = []
    if above:
        out.append(min(above, key=lambda z: z["low"]))
    if below:
        out.append(max(below, key=lambda z: z["high"]))
    if len(out) < 2 and inside:
        out.append(inside[0])
    return out[:2]


def _side_name(side) -> str:
    if side in (1, "Demand", "demand", "LONG"):
        return "Demand"
    return "Supply"


def time_windows(engine: dict, geom: Geometry) -> list[dict]:
    """X4.4: the primary's time windows (prompt 7) ahead of the last bar only: [{"x0", "x1", "text"}]."""
    from ew_overlay import last_correction
    p = engine.get("primary") or {}
    got = last_correction(p)
    out = []
    n = sum(1 for t in geom.times if t <= geom.last_t)
    if got:
        k, rep = got
        a = p.get("anchors") or []
        if k < len(a) and a[k][0] in geom.times:
            i_end = geom.times.index(a[k][0])            # the corrected wave's end (prompt 7 time_items)
            for w in rep.get("windows") or []:
                centre = i_end + int(round(w["ratio"] * (rep.get("bars_wave") or 0)))
                half = int(round(w.get("half", 0)))
                j0, j1 = max(centre - half, n), centre + half
                if j1 >= n and j0 <= j1:
                    out.append({"j0": j0, "j1": j1, "text": _ratio(float(w["ratio"]))})
    tl = ((engine.get("full") or {}).get("time_live") or {})
    nw = tl.get("next_window") or {}
    if nw.get("bar") is not None and tl.get("last_bar") is not None and nw["bar"] > tl["last_bar"]:
        j = n - 1 + int(round(nw["bar"] - tl["last_bar"]))
        out.append({"j0": j, "j1": j, "text": _ratio(float(nw.get("ratio", 0)))})
    seen, res = set(), []
    for w in out:
        x0 = geom.last_x + (w["j0"] - (n - 1)) * geom.pitch - geom.pitch / 2
        x1 = geom.last_x + (w["j1"] - (n - 1)) * geom.pitch + geom.pitch / 2
        x0 = max(x0, geom.last_x + geom.pitch / 2)
        if x1 <= x0 or x0 >= geom.plot[2] or (w["text"], round(x0)) in seen:
            continue
        seen.add((w["text"], round(x0)))
        res.append({"kind": "time_window", "x0": x0, "x1": min(x1, geom.plot[2]), "text": w["text"]})
    return res[:3]


def plan_levels(engine: dict, geom: Geometry, extras: dict, policy=None) -> tuple[list, list, list]:
    """Horizontal levels, boxes and channels. Levels / boxes right of the last bar except zones (from their base) and the
    BOS line (one short line). The X4.3 kinds are capped at Policy.max_chart_levels (6) by priority."""
    max_levels = _policy_value(policy, "max_chart_levels", 6)
    p = engine.get("primary") or {}
    levels, boxes, budget = [], [], max_levels
    right0 = geom.last_x + max(geom.pitch * 1.5, 6)

    def take(n):
        nonlocal budget
        if budget < n:
            return False
        budget -= n
        return True

    for key in ("invalidation", "confirmation"):
        lv = p.get(key) or {}
        price = lv.get("price")
        if price is not None and geom.visible(price) and take(1):
            levels.append({"kind": key, "price": float(price), "x0": right0, "x1": geom.plot[2],
                           "text": f"{key} {_px(float(price))}", "colour": key, "dash": True})
    zone = (engine.get("live") or {}).get("zone") or {}
    if zone.get("low") is not None and geom.visible(zone["low"]) and geom.visible(zone["high"]) and take(2):
        boxes.append({"kind": "target_zone", "low": float(zone["low"]), "high": float(zone["high"]),
                      "x0": None, "x1": geom.plot[2], "text": f"target zone {_px(zone['low'])}-{_px(zone['high'])}",
                      "colour": "target"})
    for z in nearest_zones(extras.get("zones"), extras.get("last_price") or engine.get("last_close")):
        lo, hi = max(float(z["low"]), geom.price(geom.plot[3])), min(float(z["high"]), geom.price(geom.plot[1]))
        if lo < hi and take(1):
            name = _side_name(z.get("side"))
            x0 = geom.x(z["formed"]) if z.get("formed") is not None else geom.plot[0]
            boxes.append({"kind": "zone", "low": lo, "high": hi, "x0": max(geom.plot[0], x0), "x1": geom.plot[2],
                          "text": f"{name} {_px(z['low'])}-{_px(z['high'])}", "colour": name.lower()})
    ev = extras.get("structure_event") or {}
    if ev.get("price") is not None and geom.visible(ev["price"]) and take(1):
        x0 = geom.x(ev["t0"]) if ev.get("t0") is not None else geom.last_x - 6 * geom.pitch
        x1 = geom.x(ev["t1"]) if ev.get("t1") is not None else geom.last_x
        levels.append({"kind": "bos", "price": float(ev["price"]), "x0": x0, "x1": max(x1, x0 + 4 * geom.pitch),
                       "text": f'{ev.get("label", "BOS")} {_px(float(ev["price"]))}', "colour": "bos", "dash": False})
    for r in _retracements(engine):
        if geom.visible(r["price"]):
            key = {.382: ".382", .5: ".5", .618: ".618"}[min(RETRACE_RATIOS, key=lambda q: abs(q - r["ratio"]))]
            levels.append({"kind": "retracement", "price": r["price"], "x0": right0, "x1": geom.plot[2],
                           "text": f"{_ratio(r['ratio'])} {_px(r['price'])}", "colour": key, "dash": True})
    channels = []
    for ch in engine.get("channels") or []:
        if ch.get("alternate") or ch.get("prior") or len(channels) >= 2:
            continue
        pts = [(geom.x(t), geom.y(pr)) for t, pr in ch.get("points") or []]
        if ch.get("next_value") is not None and pts:
            pts.append((geom.x(geom.last_t + geom.step), geom.y(ch["next_value"])))
        if len(pts) >= 2:
            channels.append({"kind": "channel", "points": pts, "colour": "channel", "dash": bool(ch.get("projected"))})
    return levels, boxes, channels


# --------------------------------------------------------------------------------------------------------------------
# panel
# --------------------------------------------------------------------------------------------------------------------

def _struct_text(s: dict | None) -> str | None:
    if not s or not s.get("labels"):
        return None
    labs = " ".join(f'{x["label"]} {_px(float(x["price"]))}' for x in s["labels"] if x.get("price") is not None)
    state = "complete" if s.get("complete", True) else "forming"
    return f'{str(s.get("pattern") or "-").replace("_", " ")} {_dir_word(s.get("direction"))} {labs} ({state})'.replace("  ", " ")


def discrimination_text(engine: dict) -> str | None:
    """X3.2 / X4.5: PRIMARY / ALTERNATE with weight %, or AMBIGUOUS, and the deciding level."""
    from ew_overlay import _shares
    d = engine.get("discrimination") or {}
    p, a = d.get("primary") or {}, d.get("alternate") or {}
    dl = d.get("deciding_level") or {}
    if p.get("pattern"):
        def w(x):
            return f' {x["weight"]:g}%' if x.get("weight") is not None else ""
        head = "AMBIGUOUS" if d.get("status") == "AMBIGUOUS" else "PRIMARY"
        text = f'{head}: {str(p["pattern"]).replace("_", " ")}{w(p)}'
        if a.get("pattern"):
            text += f' | alternate {str(a["pattern"]).replace("_", " ")}{w(a)}'
        if dl.get("price") is not None:
            text += f' | deciding level {_px(float(dl["price"]))}' + (f' ({dl["feature"]})' if dl.get("feature") else "")
        return text
    pc, ac = engine.get("primary"), engine.get("alternate")
    if not pc:
        return None
    sh = _shares(pc, ac)
    head = "AMBIGUOUS" if sh and abs(sh[0] - sh[1]) < .1 else "PRIMARY"       # X3.2: never a "primary" at 50 / 50
    text = f'{head}: {str(pc.get("pattern")).replace("_", " ")}' + (f" {sh[0]:g}%" if sh else "")
    if ac:
        text += f' | alternate {str(ac.get("pattern")).replace("_", " ")}' + (f" {sh[1]:g}%" if sh else "")
    dec = engine.get("deciding") or {}
    if isinstance(dec, dict) and dec.get("level") is not None:
        try:
            text += f' | deciding level {_px(float(dec["level"]))}'
        except (TypeError, ValueError):
            pass
    return text


def panel_lines(engine: dict, extras: dict | None = None, policy=None) -> list[tuple[str, str]]:
    """X4.2: at most Policy.max_panel_lines (7) lines below the chart, each (text, colour role). The colour meaning is
    written here (no legend boxes on the chart)."""
    extras = extras or {}
    out: list[tuple[str, str]] = []
    td = engine.get("top_down") or {}
    structs = wave_structures(engine)
    big = _struct_text(td.get("largest"))
    cur = _struct_text(td.get("following") or td.get("forming"))
    if big:
        out.append(("Larger degree (yellow): " + big + ("" if td.get("origin_verified", True) else " - origin UNVERIFIED"),
                    "larger"))
    elif structs:
        s = structs[0]
        out.append((f'Count (yellow): {str(s["pattern"]).replace("_", " ")} '
                    + " ".join(f'{x["label"]} {_px(x["price"])}' for x in s["labels"])
                    + ("" if s["complete"] else " (last leg forming)"), "larger"))
    if cur:
        out.append(("Current / forming (violet): " + cur, "forming"))
    elif len(structs) > 1:
        out.append(("Forming leg sub-count (violet): " + " ".join(f'{x["label"]} {_px(x["price"])}'
                                                                  for x in structs[1]["labels"]), "forming"))
    disc = discrimination_text(engine)
    if disc:
        out.append((disc, "text"))
    p = engine.get("primary") or {}
    parts = []
    for key in ("invalidation", "confirmation"):
        if (p.get(key) or {}).get("price") is not None:
            parts.append(f'{key} {_px(float(p[key]["price"]))}')
    z = (engine.get("live") or {}).get("zone") or {}
    if z.get("low") is not None:
        parts.append(f'target zone {_px(z["low"])}-{_px(z["high"])}')
    if parts:
        out.append(("Levels (right of the last bar): " + " | ".join(parts), "text"))
    from ew_overlay import last_correction
    got = last_correction(p)
    tl = ((engine.get("full") or {}).get("time_live") or {})
    tparts = []
    if got and got[1].get("tr") is not None:
        tparts.append(f'PR {got[1]["pr"]:.2f} TR {got[1]["tr"]:.2f} ({got[1].get("character") or "-"})')
    if tl.get("bars_elapsed") is not None:
        tparts.append(f'live wave {tl.get("position")}: {tl["bars_elapsed"]} bars')
    if tparts:
        out.append(("Time: " + " | ".join(tparts) + " | grey bands = time windows ahead", "muted"))
    out.append(("Colours: yellow larger degree | violet forming / corrective | blue channel | green .382 orange .5 "
                "red .618 | red dashed invalidation | orange dashed confirmation", "muted"))
    status = extras.get("status") or {}
    tail = f'Status: {status.get("status", "WAIT")}'
    if extras.get("pixel_tolerance") is not None:
        tail += f' | prices are pixel readings (about +/-{_px(float(extras["pixel_tolerance"]))})'
    tail += " | analysis only"
    out.append((tail, "text"))
    cap = _policy_value(policy, "max_panel_lines", 7)
    if len(out) > cap:                          # the colour line goes first, then the middle; the status line stays
        out = [x for x in out if not x[0].startswith("Colours:")]
    if len(out) > cap:
        out = out[:cap - 1] + [out[-1]]
    return out


# --------------------------------------------------------------------------------------------------------------------
# layout
# --------------------------------------------------------------------------------------------------------------------

def _overlap(a, b, pad=1) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def _busy(base, box, bg, tolerance=40, share=.03) -> bool:
    """True when chart content (not the background) fills more than `share` of the box: a backing is needed there."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(base.width - 1, x1), min(base.height - 1, y1)
    if x1 <= x0 or y1 <= y0:
        return False
    n = hit = 0
    for y in range(y0, y1 + 1, 2):
        for x in range(x0, x1 + 1, 2):
            r, g, b = base.getpixel((x, y))[:3]
            n += 1
            hit += abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > tolerance
    return n > 0 and hit / n > share


def _place(draw, font, text, anchor, side, taken, avoid, bounds, gap) -> tuple[tuple, bool]:
    """A label box near its pivot (above a high / below a low) that overlaps no placed label and no pivot candle; moved
    away step by step (a leader line marks a moved label)."""
    l, t, r, b = draw.textbbox((0, 0), text, font=font)
    w, h = r - l, b - t
    ax, ay = anchor
    best = None
    for dy in range(0, 8):
        for dx in (0, -.6, .6, -1.2, 1.2):
            x = ax - w / 2 + dx * w
            y = ay - gap - h - dy * (h * .9) if side > 0 else ay + gap + dy * (h * .9)
            box = (x - 2, y - 2, x + w + 2, y + h + 2)
            if box[0] < bounds[0] or box[2] > bounds[2] or box[1] < bounds[1] or box[3] > bounds[3]:
                continue
            if any(_overlap(box, o) for o in taken) or any(_overlap(box, o, 0) for o in avoid):
                continue
            best = (box, dy > 1 or dx != 0)
            break
        if best:
            break
    return best if best else (None, False)


def clip_segment(p0, p1, rect):
    """The part of segment p0-p1 inside rect (Liang-Barsky), or None: channel lines never leave the price pane."""
    (x0, y0), (x1, y1) = p0, p1
    dx, dy = x1 - x0, y1 - y0
    u0, u1 = 0.0, 1.0
    for p, q in ((-dx, x0 - rect[0]), (dx, rect[2] - x0), (-dy, y0 - rect[1]), (dy, rect[3] - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            u0 = max(u0, r)
        else:
            u1 = min(u1, r)
        if u0 > u1:
            return None
    return (x0 + u0 * dx, y0 + u0 * dy), (x0 + u1 * dx, y0 + u1 * dy)


def _dashed(draw, p0, p1, fill, width, dash):
    from math import hypot
    (x0, y0), (x1, y1) = p0, p1
    n = hypot(x1 - x0, y1 - y0)
    if n == 0:
        return
    k = 0.0
    while k < n:
        e = min(k + dash, n)
        draw.line((x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n, x0 + (x1 - x0) * e / n, y0 + (y1 - y0) * e / n),
                  fill=fill, width=width)
        k += dash * 2


def render_one_chart(source, destination, engine: dict, chart: dict, extras: dict | None = None, policy=None) -> dict:
    """Draw THE one chart (X4.0-X4.6) from `source` (the original screenshot or a plotted series) and the engine report.
    Returns the layout record: {"file", "size", "plot", "last_x", "theme", "background", "labels", "levels", "boxes",
    "vbands", "pivot_boxes", "panel", "violations"} (violations = layout_check on the drawn image)."""
    from pathlib import Path
    from PIL import Image, ImageDraw

    extras = dict(extras or {})
    engine = engine or {}
    with Image.open(source) as im:
        base = im.convert("RGB")
    geom = Geometry(chart)
    th = detect_theme(base, geom.plot)
    bg, pal = th["background"], th["palette"]
    W = base.width
    size = max(12, round(W * _policy_value(policy, "label_font_share", .011)))
    font, small = _font(size), _font(max(11, round(size * .9)))
    rows = panel_lines(engine, extras, policy)
    levels, boxes, channels = plan_levels(engine, geom, extras, policy)
    # room right of the last bar for the levels and the target box: insert a strip at the plot's right edge when short
    probe = ImageDraw.Draw(base)
    need = max([probe.textlength(lv["text"], font=small) for lv in levels if lv["kind"] in RIGHT_ONLY] + [0])
    need = need + 60 + (size * 4 if any(b["kind"] == "target_zone" for b in boxes) else 0) if need else 0
    room = geom.plot[2] - geom.last_x
    strip = int(max(0, need - room)) if need else 0
    if strip:
        at = geom.plot[2] + 1
        wide = Image.new("RGB", (W + strip, base.height), bg)
        wide.paste(base.crop((0, 0, at, base.height)), (0, 0))
        wide.paste(base.crop((at, 0, W, base.height)), (at + strip, 0))
        base = wide
        geom.shift(at, strip)
        levels, boxes, channels = plan_levels(engine, geom, extras, policy)
    line_h = round(size * 1.55)
    panel_h = line_h * len(rows) + 2 * line_h // 2
    canvas = Image.new("RGB", (base.width, base.height + panel_h), bg)
    canvas.paste(base, (0, 0))
    ink = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(ink)
    record = {"file": str(destination), "plot": list(geom.plot), "last_x": geom.last_x, "theme": th["theme"],
              "background": bg, "labels": [], "levels": [], "boxes": [], "vbands": [], "pivot_boxes": [],
              "chart_bottom": base.height}
    right0 = geom.last_x + max(geom.pitch * 1.5, 6)
    width = max(2, size // 6)
    # boxes: zones from their base, the target zone at the right edge
    for b in boxes:
        y0, y1 = geom.y(b["high"]), geom.y(b["low"])
        x0 = b["x0"] if b["x0"] is not None else max(right0 + (geom.plot[2] - right0) * .55, geom.plot[2] - size * 6)
        col = pal[b["colour"]]
        draw.rectangle((x0, y0, b["x1"], y1), fill=col + (48,), outline=col + (230,), width=max(1, width - 1))
        record["boxes"].append({"kind": b["kind"], "x0": x0, "x1": b["x1"], "y0": y0, "y1": y1, "text": b["text"]})
    for ch in channels:
        col = pal["channel"] + (235,)
        for seg in zip(ch["points"], ch["points"][1:]):
            got = clip_segment(*seg, geom.plot)
            if not got:
                continue
            p0, p1 = got
            (_dashed(draw, p0, p1, col, width, size * .6) if ch["dash"] else draw.line((*p0, *p1), fill=col, width=width))
    for w in time_windows(engine, geom):
        draw.rectangle((w["x0"], geom.plot[1], w["x1"], geom.plot[3]), fill=pal["time"] + (34,))
        record["vbands"].append(w)
    for lv in levels:
        y = geom.y(lv["price"])
        col = pal[lv["colour"]] + (240,)
        (_dashed(draw, (lv["x0"], y), (lv["x1"], y), col, width, size * .6) if lv["dash"]
         else draw.line((lv["x0"], y, lv["x1"], y), fill=col, width=width))
        record["levels"].append({"kind": lv["kind"], "price": lv["price"], "y": y, "x0": lv["x0"], "x1": lv["x1"],
                                 "text": lv["text"]})
    # pivot candles the labels must not cover
    wl = wave_labels(_one_label_per_pivot(wave_structures(engine, geom)), geom)
    pivots = [geom.candle_box(x["t"], x["price"]) for x in wl]
    record["pivot_boxes"] = pivots
    max_labels = _policy_value(policy, "max_chart_labels", 20)
    bounds = (2, 2, canvas.width - 2, base.height - 2)
    taken: list = []
    texts = []          # (box, text, colour, leader-from, anchor)
    gap = max(4, round(size * .35))
    for x in sorted(wl, key=lambda r: r["priority"]):
        if len(texts) >= max_labels:
            break
        ax = geom.x(x["t"])
        bar = geom.bars.get(x["t"])
        ay = geom.y(bar["high"] if x["side"] > 0 else bar["low"]) if bar else geom.y(x["price"])
        box, moved = _place(draw, font, x["text"], (ax, ay), x["side"], taken, pivots, bounds, gap)
        if box is None:
            continue
        taken.append(box)
        texts.append((box, x["text"], pal[x["role"]], font, (ax, ay) if moved else None, "wave"))
    # level / box / band texts at the line's left end (right of the last bar); BOS and zones at their own left end
    def put(text, x, y, colour, kind):
        if len(texts) >= max_labels:
            return
        l, t, r, b = draw.textbbox((0, 0), text, font=small)
        w, h = r - l, b - t
        for k in range(0, 10):
            for sgn in ((0,) if k == 0 else (-1, 1)):
                yy = y - h / 2 + sgn * k * (h * .6)
                box = (x - 2, yy - 2, x + w + 2, yy + h + 2)
                if box[2] > bounds[2]:
                    box = (bounds[2] - w - 4, box[1], bounds[2], box[3])
                if box[1] < bounds[1] or box[3] > bounds[3]:
                    continue
                if any(_overlap(box, o) for o in taken) or any(_overlap(box, o, 0) for o in pivots):
                    continue
                taken.append(box)
                texts.append((box, text, colour, small, None, kind))
                return
    for lv in levels:
        put(lv["text"], lv["x0"], geom.y(lv["price"]), pal[lv["colour"]], lv["kind"])
    for b in record["boxes"]:
        col = pal["target" if b["kind"] == "target_zone" else ("demand" if b["text"].startswith("Demand") else "supply")]
        if b["kind"] == "target_zone":
            put(b["text"], max(right0, b["x0"] - draw.textlength(b["text"], font=small) - 6), b["y0"] - size * .8, col,
                b["kind"])
        else:                                   # above the zone box (outside its fill)
            put(b["text"], max(b["x0"] + 4, right0), b["y0"] - size * .8, col, b["kind"])
    for w in record["vbands"]:
        put(w["text"], w["x0"] + 2, geom.plot[3] - size, pal["time"], "time_window")
    out = Image.alpha_composite(canvas.convert("RGBA"), ink)
    drawn = out.convert("RGB")                  # candles, boxes and lines: a label on any of them gets a backing
    draw = ImageDraw.Draw(out)
    alpha = round(255 * _policy_value(policy, "label_backing_alpha", .85))
    for box, text, colour, fnt, leader, kind in texts:
        backed = _busy(drawn, box, bg)
        if backed:                 # X4.6: tight backing in the chart's own background colour, no border
            layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
            ImageDraw.Draw(layer).rectangle(box, fill=bg + (alpha,))
            out = Image.alpha_composite(out, layer)
            draw = ImageDraw.Draw(out)
        if leader:
            cx = min(max(leader[0], box[0]), box[2])
            cy = box[3] if box[3] <= leader[1] else box[1]
            draw.line((cx, cy, leader[0], leader[1]), fill=colour + (200,), width=1)
        draw.text((box[0] + 2, box[1] + 2), text, font=fnt, fill=colour)
        tb = draw.textbbox((box[0] + 2, box[1] + 2), text, font=fnt)
        under = _modes(drawn, box)
        record["labels"].append({"text": text, "kind": kind, "box": box, "text_box": tb, "colour": colour,
                                 "leader": bool(leader), "backing": backed,
                                 "under": {"fill": under[0] if under[1] > .6 else None,
                                           "ring": under[3] if under[4] > .7 else None}})
    # the panel BELOW the chart
    y = base.height + line_h // 2
    for text, role in rows:
        x0 = max(8, geom.plot[0])
        while len(text) > 8 and draw.textlength(text, font=small) > out.width - x0 - 8:
            text = text[:-2].rstrip() + "…"
        draw.text((x0, y), text, font=small, fill=pal.get(role, pal["text"]))
        y += line_h
    record["panel"] = {"box": (0, base.height, out.width, out.height), "lines": [t for t, _ in rows]}
    record["size"] = out.size
    out.convert("RGB").save(Path(destination))
    from PIL import Image as _I
    with _I.open(destination) as saved:
        record["violations"] = layout_check(record, saved.convert("RGB"), policy=policy)
    return record


# --------------------------------------------------------------------------------------------------------------------
# layout check (T5 / K-X6)
# --------------------------------------------------------------------------------------------------------------------

def _close(a, b, tol=40) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2]) <= tol


def layout_check(record: dict, image=None, policy=None) -> list[str]:
    """Violations of the X4 layout rules on a render record (and the drawn image when given): label count, overlaps,
    labels over pivot candles, HH/HL/LH/LL labels, level count, levels / time windows left of the last bar, panel
    position and size, and the label-box pixel check (no white / non-background filled box, no border)."""
    out = []
    labels = record.get("labels") or []
    max_labels = _policy_value(policy, "max_chart_labels", 20)
    if len(labels) > max_labels:
        out.append(f"labels {len(labels)} > {max_labels}")
    for i, a in enumerate(labels):
        if set(str(a["text"]).replace("?", " ").split()) & STRUCTURE_TOKENS:
            out.append(f"structure label on chart: {a['text']}")
        for b in labels[i + 1:]:
            if _overlap(a["box"], b["box"], 0):
                out.append(f"labels overlap: {a['text']} / {b['text']}")
        for pb in record.get("pivot_boxes") or []:
            if _overlap(a["box"], pb, 0):
                out.append(f"label covers a pivot candle: {a['text']}")
                break
        if a["box"][3] > record.get("chart_bottom", 1e9):
            out.append(f"label below the chart (in the panel): {a['text']}")
    kinds = [lv["kind"] for lv in record.get("levels") or []] + [b["kind"] for b in record.get("boxes") or []]
    n = sum(2 if k == "target_zone" else 1 for k in kinds if k in LEVEL_KINDS)
    cap = _policy_value(policy, "max_chart_levels", 6)
    if n > cap:
        out.append(f"horizontal levels {n} > {cap}")
    if sum(1 for k in kinds if k == "retracement") > len(RETRACE_RATIOS):
        out.append("more than three retracement levels")
    if sum(1 for k in kinds if k == "zone") > 2:
        out.append("more than two zones")
    if sum(1 for k in kinds if k == "bos") > 1:
        out.append("more than one BOS / CHoCH line")
    last_x = record.get("last_x")
    for lv in (record.get("levels") or []) + (record.get("boxes") or []):
        if lv["kind"] in RIGHT_ONLY and last_x is not None and lv["x0"] < last_x:
            out.append(f"{lv['kind']} starts left of the last bar")
    for w in record.get("vbands") or []:
        if last_x is not None and w["x0"] < last_x:
            out.append("time window left of the last bar")
    panel = record.get("panel") or {}
    if panel:
        if panel["box"][1] < record.get("chart_bottom", 0) or panel["box"][1] < record["plot"][3]:
            out.append("panel over the price pane")
        if len(panel.get("lines") or []) > _policy_value(policy, "max_panel_lines", 7):
            out.append("panel longer than 7 lines")
    if image is not None:
        out += label_pixel_check(record, image)
    return out


def _modes(rgb, box, exclude=None):
    """(fill mode, its share, near-white share, ring mode, its share): the most common colour inside the box without
    pixels close to `exclude` (the text colour), and on the 1-px ring two pixels outside the box (16-level buckets)."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    inside: dict = {}
    for y in range(max(0, y0), min(rgb.height, y1 + 1)):
        for x in range(max(0, x0), min(rgb.width, x1 + 1)):
            p = rgb.getpixel((x, y))[:3]
            if exclude is not None and _close(p, exclude, 120):
                continue
            k = (p[0] // 16, p[1] // 16, p[2] // 16)
            inside[k] = inside.get(k, 0) + 1
    ring: dict = {}
    pts = [(x, y) for x in range(x0 - 2, x1 + 3) for y in (y0 - 2, y1 + 2)]
    pts += [(x, y) for y in range(y0 - 1, y1 + 2) for x in (x0 - 2, x1 + 2)]
    for x, y in pts:
        if 0 <= x < rgb.width and 0 <= y < rgb.height:
            p = rgb.getpixel((x, y))[:3]
            k = (p[0] // 16, p[1] // 16, p[2] // 16)
            ring[k] = ring.get(k, 0) + 1

    def mode(d):
        if not d:
            return None, 0.0
        k, c = max(d.items(), key=lambda kv: kv[1])
        return (k[0] * 16 + 8, k[1] * 16 + 8, k[2] * 16 + 8), c / sum(d.values())
    fill, share = mode(inside)
    white = sum(v for k, v in inside.items() if min(k) >= 14) / max(1, sum(inside.values()))
    ring_mode, ring_share = mode(ring)
    return fill, share, white, ring_mode, ring_share


def _border_colour(rgb, box, allowed, offsets=(1, 2, 3)):
    """A border 1-3 px outside the box (each side at its own offset, as float boxes round either way): the colour that
    covers > 70% of every one of the four sides and is none of `allowed`, else None."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    sides = {"top": lambda o: [(x, y0 - o) for x in range(x0, x1 + 1)], "bottom": lambda o: [(x, y1 + o) for x in range(x0, x1 + 1)],
             "left": lambda o: [(x0 - o, y) for y in range(y0, y1 + 1)], "right": lambda o: [(x1 + o, y) for y in range(y0, y1 + 1)]}
    found = []
    for pts_of in sides.values():
        best = None
        for o in offsets:
            pts = [p for p in pts_of(o) if 0 <= p[0] < rgb.width and 0 <= p[1] < rgb.height]
            if not pts:
                continue
            counts: dict = {}
            for p in pts:
                c = rgb.getpixel(p)[:3]
                k = (c[0] // 16, c[1] // 16, c[2] // 16)
                counts[k] = counts.get(k, 0) + 1
            k, n = max(counts.items(), key=lambda kv: kv[1])
            col = (k[0] * 16 + 8, k[1] * 16 + 8, k[2] * 16 + 8)
            if n / len(pts) > .7 and not any(_close(col, a, 60) for a in allowed):
                best = col
                break
        if best is None:
            return None
        found.append(best)
    return found[0] if all(_close(f, found[0], 40) for f in found) else None


def label_pixel_check(record: dict, image) -> list[str]:
    """X4.6 pixel check on the drawn image: inside each label box the most common non-text colour must be the chart's
    background (a backing) or what was under the label before it was drawn (chart content), never a solid other colour
    (white box); the 1-px ring around the box must not be one solid colour that neither the background nor the chart
    under it had (border). lab["under"] = the fill / ring colours recorded before the labels were drawn."""
    bg = tuple(record.get("background") or (0, 0, 0))
    out = []
    rgb = image.convert("RGB")
    for lab in record.get("labels") or []:
        fill, share, white, ring, ring_share = _modes(rgb, lab["box"], tuple(lab["colour"]))
        under = lab.get("under") or {}
        allowed = [bg] + [tuple(c) for c in (under.get("fill"), under.get("ring")) if c]
        if fill and share > .6 and not any(_close(fill, a, 60) for a in allowed):
            out.append(f"label box filled with a non-background colour {fill}: {lab['text']}")
        if record.get("theme") == "dark" and white > .15:
            out.append(f"white label box: {lab['text']}")
        hit = _border_colour(rgb, lab["box"], allowed) if not (ring and ring_share > .7
                                                              and not any(_close(ring, a, 60) for a in allowed)) else ring
        if hit:
            out.append(f"bordered label box ({hit}): {lab['text']}")
    return out


# --------------------------------------------------------------------------------------------------------------------
# a plotted OHLC series (no screenshot)
# --------------------------------------------------------------------------------------------------------------------

def plot_series(bars: list[dict], destination, *, theme: str = "dark", width: int = 1600, height: int = 900,
                right_space: float = .22) -> dict:
    """Plot closed OHLC bars as candles on a plain canvas and return the chart geometry for render_one_chart."""
    from PIL import Image, ImageDraw
    bg = (19, 23, 34) if theme == "dark" else (255, 255, 255)
    up, down = ((38, 166, 154), (239, 83, 80))
    img = Image.new("RGB", (width, height), bg)
    d = ImageDraw.Draw(img)
    left, top, right, bottom = 20, 30, width - 90, height - 40
    lo, hi = min(b["low"] for b in bars), max(b["high"] for b in bars)
    pad = (hi - lo) * .08 or 1.0
    lo, hi = lo - pad, hi + pad
    usable = (right - left) * (1 - right_space)
    pitch = usable / max(1, len(bars))

    def y(p):
        return bottom - (p - lo) / (hi - lo) * (bottom - top)

    axis = [[lo + (hi - lo) * k / 4, y(lo + (hi - lo) * k / 4)] for k in range(5)]
    grid = (42, 46, 57) if theme == "dark" else (235, 236, 240)
    for p, yy in axis:
        d.line((left, yy, right, yy), fill=grid)
        d.text((right + 6, yy - 7), _px(p), fill=(160, 165, 175) if theme == "dark" else (90, 90, 90))
    ta = []
    for i, b in enumerate(bars):
        x = left + pitch * (i + .5)
        col = up if b["close"] >= b["open"] else down
        d.line((x, y(b["high"]), x, y(b["low"])), fill=col, width=1)
        y0, y1 = sorted((y(b["open"]), y(b["close"])))
        hw = max(1, pitch * .35)
        d.rectangle((x - hw, y0, x + hw, max(y1, y0 + 1)), fill=col)
        ta.append((b["t"], round(x, 2)))
    img.save(destination)
    return {"plot": [left, top, right, bottom], "time_axis": ta, "price_axis": axis, "scale": "linear",
            "bars": [{"t": b["t"], "high": b["high"], "low": b["low"]} for b in bars], "last_t": bars[-1]["t"],
            "pitch": pitch}


def render_series(bars: list[dict], destination, engine: dict, extras: dict | None = None, *, theme: str = "dark",
                  width: int = 1600, height: int = 900, policy=None) -> dict:
    """The one chart from an OHLC series: plot the candles, then draw the analysis on them (same layout rules)."""
    from pathlib import Path
    tmp = Path(destination).with_name(Path(destination).stem + "_plot.png")
    chart = plot_series(bars, tmp, theme=theme, width=width, height=height)
    try:
        return render_one_chart(tmp, destination, engine, chart, extras, policy)
    finally:
        tmp.unlink(missing_ok=True)


# --------------------------------------------------------------------------------------------------------------------
# X4.5 Marathi report (tables only)
# --------------------------------------------------------------------------------------------------------------------

def _table(head: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join("—" if c is None or c == "" else str(c) for c in r) + " |" for r in rows]
    return out


def _struct_rows(s: dict | None) -> list[list]:
    if not s:
        return [["—", "—", "—", "—", "—"]]
    labs = " · ".join(f'{x["label"]} {_px(float(x["price"]))}' for x in s.get("labels") or [] if x.get("price") is not None)
    return [[str(s.get("pattern") or "—").replace("_", " "), _dir_word(s.get("direction"), mr=True) or "—", s.get("degree", "—"), labs,
             "पूर्ण" if s.get("complete", True) else "चालू (forming)"]]


def _dir_word(d, mr: bool = False) -> str:
    """A count direction (+1 / -1) as a word: up / down (Marathi in the report)."""
    try:
        v = float(d)
    except (TypeError, ValueError):
        return ""
    return ("वर" if v > 0 else "खाली") if mr else ("up" if v > 0 else "down")


def marathi_report(engine: dict, extras: dict | None = None) -> str:
    """X4.5: the Marathi report, tables only, in the order's sequence: last price; readings and agreement; largest
    structure; current structure; pattern matrix (top rows and rejected forms); primary / alternate with weight %, the
    deciding level, AMBIGUOUS when so; forming-leg sub-count; time PR / TR; channels; zones; plans (WAIT unless the A1
    conditions hold); what the data does not show."""
    from ew_overlay import _shares, last_correction
    extras = extras or {}
    engine = engine or {}
    td = engine.get("top_down") or {}
    full = engine.get("full") or {}
    last = extras.get("last_price") if extras.get("last_price") is not None else engine.get("last_close")
    title = " · ".join(str(x) for x in (extras.get("instrument"), extras.get("timeframe")) if x)
    L = [f"# {title or 'Chart'} · AMW A1 विश्लेषण", ""]
    L += ["## 1. शेवटचा भाव"] + _table(["बाब", "मूल्य"], [["शेवटचा भाव", _px(float(last)) if last is not None else None],
                                                   ["भावाचा स्रोत", extras.get("last_price_source") or "शेवटची बंद candle"]])
    pooled = full.get("pooled") or []
    L += ["", "## 2. Readings आणि सहमती"] + _table(
        ["Pattern", "Anchors", "Weight %", "Readings"],
        [[str(x.get("pattern")).replace("_", " "), " · ".join(_px(float(a)) for a in x.get("anchors") or []) or None,
          x.get("weight"), ", ".join(str(r) for r in x.get("readings") or [])]
         for x in pooled[:4]] or [["—", "—", "—", "—"]])
    L += _table(["सहमती", "स्थिती"], [[full.get("agreement"), full.get("status")]])
    L += ["", "## 3. सर्वात मोठी रचना (largest structure)"] + _table(
        ["Pattern", "दिशा", "Degree", "Labels", "स्थिती"], _struct_rows(td.get("largest")))
    L += _table(["Origin तपासला?"], [["होय" if td.get("origin_verified") else ("नाही (UNVERIFIED)" if td else "—")]])
    if td and td.get("largest") and not td.get("origin_verified"):
        # K-X3 / prompt 6 N5: the start of the largest move may lie off the chart's left edge - ask for the wider view.
        L += _table(["पुढे काय"], [["रचनेची सुरुवात चार्टच्या डाव्या कडेला कापली गेली असू शकते: कृपया मोठा (wider) चार्ट पाठवा"]])
    L += ["", "## 4. सध्याची रचना (current structure)"] + _table(
        ["Pattern", "दिशा", "Degree", "Labels", "स्थिती"], _struct_rows(td.get("following")))
    m = full.get("matrix") or {}
    rows = [[str(r.get("form")).replace("_", " "), r.get("result"), r.get("weight"), r.get("character"),
             ", ".join(r.get("failed_ids") or [])] for r in (m.get("rows") or [])[:6]]
    rej = [[str(r.get("pattern") if isinstance(r, dict) else r).replace("_", " "), "FAIL", None, None,
            ", ".join((r.get("failed_ids") or r.get("ids") or []) if isinstance(r, dict) else [])]
           for r in td.get("rejected") or []][:4]
    rej += [[str(r["pattern"]).replace("_", " "), "FAIL", None, None, ", ".join(r.get("failed_ids") or r.get("failed") or [])]
            for r in engine.get("rejected_counts") or []][:max(0, 4 - len(rej))]
    L += ["", "## 5. Pattern matrix (वरच्या ओळी आणि नाकारलेले प्रकार)"] + _table(
        ["Form", "निकाल", "Weight", "Character", "नाकारण्याचे rule"], (rows + rej) or [["—"] * 5])
    d = engine.get("discrimination") or {}
    if d.get("primary"):
        p, a = d["primary"], d.get("alternate") or {}
        dl = d.get("deciding_level") or {}
        status = d.get("status") or "PRIMARY"
        prow = [["Primary", str(p.get("pattern")).replace("_", " "), p.get("position"), p.get("weight")]]
        if a.get("pattern"):
            prow.append(["Alternate", str(a.get("pattern")).replace("_", " "), a.get("position"), a.get("weight")])
        deciding = [[_px(float(dl["price"])) if dl.get("price") is not None else None, dl.get("feature"), dl.get("selects")]]
        why = d.get("why") or []
    else:
        pc, ac = engine.get("primary"), engine.get("alternate")
        sh = _shares(pc, ac)
        prow = []
        if pc:
            prow.append(["Primary", str(pc.get("pattern")).replace("_", " "), None, sh[0] if sh else None])
        if ac:
            prow.append(["Alternate", str(ac.get("pattern")).replace("_", " "), None, sh[1] if sh else None])
        status = "AMBIGUOUS" if sh and abs(sh[0] - sh[1]) < .1 else ("PRIMARY" if pc else "—")
        dec = engine.get("deciding") if isinstance(engine.get("deciding"), dict) else {}
        deciding = [[_px(float(dec["level"])) if isinstance(dec.get("level"), (int, float)) else None,
                     dec.get("feature"), dec.get("selects")]]
        why = []
    L += ["", f"## 6. Primary / alternate — स्थिती: **{status}**"] + _table(
        ["भूमिका", "Pattern", "Position", "Weight %"], prow or [["—"] * 4])
    L += _table(["Deciding level", "Feature", "निवडतो"], deciding)
    if why:
        if all(isinstance(w, dict) for w in why):
            L += _table(["Guide", "Primary", "Alternate"],
                        [[str(w.get("guide")).replace("_", " "), w.get("primary"), w.get("alternate")] for w in why[:8]])
        else:
            L += _table(["का (why)"], [[w] for w in why[:5]])
    sub = td.get("forming")
    if sub:
        L += ["", "## 7. चालू leg चा sub-count"] + _table(["Pattern", "दिशा", "Degree", "Labels", "स्थिती"], _struct_rows(sub))
    else:
        sc = engine.get("sub_count") or (engine.get("live") or {}).get("sub_count") or {}
        L += ["", "## 7. चालू leg चा sub-count"] + _table(
            ["Label", "भाव"], [[lab, _px(float(pr))] for _, pr, lab in sc.get("labels") or []] or [["—", "—"]])
    got = last_correction(engine.get("primary"))
    tl = full.get("time_live") or {}
    trows = []
    if got and got[1].get("tr") is not None:
        rep = got[1]
        trows.append(["शेवटची correction", f'{rep["pr"]:.2f}', f'{rep["tr"]:.2f}',
                      f'{rep.get("bars_correction")} / {rep.get("bars_wave")}', rep.get("character")])
    if tl.get("bars_elapsed") is not None:
        trows.append([f'चालू wave {tl.get("position")}', tl.get("pr"), tl.get("tr"), tl.get("bars_elapsed"),
                      tl.get("character")])
    L += ["", "## 8. वेळ (PR / TR)"] + _table(["Wave", "PR", "TR", "Bars", "Character"], trows or [["—"] * 5])
    ch = [[c.get("name"), _px(float(c["value_last"])) if c.get("value_last") is not None else None,
           _px(float(c["next_value"])) if c.get("next_value") is not None else None]
          for c in engine.get("channels") or [] if not c.get("alternate") and not c.get("prior")]
    L += ["", "## 9. Channels"] + _table(["Line", "शेवटच्या bar वर", "पुढच्या bar वर"], ch or [["—"] * 3])
    zs = nearest_zones(extras.get("zones"), last)
    L += ["", "## 10. Zones (भावाच्या वर / खाली सर्वात जवळचे वैध)"] + _table(
        ["बाजू", "Zone", "स्थिती"],
        [[_side_name(z.get("side")), f'{_px(z["low"])}-{_px(z["high"])}', z.get("state")] for z in zs] or [["—"] * 3])
    st = extras.get("status") or {}
    word = st.get("status", "WAIT")
    if word != "SETUP_CONFIRMED":
        word = "WAIT"
    sides = st.get("sides") or {"Buy": st.get("pending") or [], "Sell": st.get("pending") or []}
    L += ["", "## 11. Plans (A1 अटी पूर्ण होईपर्यंत WAIT)"] + _table(
        ["बाजू", "स्थिती", "बाकी अटी"],
        [[side, word if not gates else "WAIT", ", ".join(gates) if gates else "सर्व A1 अटी पूर्ण"]
         for side, gates in sides.items()])
    missing = [["Candle च्या वेळा", "screenshot वरून वाचल्या नाहीत; chart एक सलग क्रम म्हणून वाचला"]]
    if extras.get("pixel_tolerance") is not None:
        missing.append(["भाव", f'pixel readings (सुमारे ±{_px(float(extras["pixel_tolerance"]))})'])
    if not extras.get("rsi_pane"):
        missing.append(["RSI divergence", "RSI pane chart वर नाही"])
    if td and not td.get("origin_verified"):
        missing.append(["सुरुवात (origin)", "chart च्या कडेला: UNVERIFIED"])
    if not td:
        missing.append(["Top-down degrees", "engine ने largest structure दिला नाही"])
    if status == "AMBIGUOUS":
        missing.append(["Count निवड", "दोन counts जवळपास समान; deciding level ओलांडल्यावरच निवड"])
    L += ["", "## 12. Data काय दाखवत नाही"] + _table(["बाब", "कारण"], missing)
    return "\n".join(L) + "\n"
