"""Owner addenda 2-3 (vision live fix 1, prompt v2.1): the relevance range and the items ATP's watcher checks for a break.

Mechanical only. The relevance range = last price +/- the LARGER of (the average daily range (high - low) of the last N closed
daily bars x the owner's multiplier) and (the owner's percentage of the last price). Demand / supply zones and lines the
model returns outside it are dropped (logged); the plan area, labels and levels are never touched. The watch items are the
drawn zones' distal lines and the drawn lines' values, as the model gave them - nothing is found or estimated here."""
from __future__ import annotations

from .frames import TF_MINUTES, Frame

ADR_BARS = 10
DEFAULT_MULTIPLIER = 1.0
DEFAULT_PCT = 1.5                       # provisional owner default (addendum 3); his setting decides
ZONE_KINDS = ("demand", "supply")


def _f(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        return float(str(v).replace(",", "")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return None


def setting(settings: dict | None, key: str, default: float) -> float:
    """The owner's positive number, else the default."""
    v = _f((settings or {}).get(key))
    return v if v is not None and v > 0 else default


def band(frames: dict[str, Frame], last: float | None, *, multiplier: float = DEFAULT_MULTIPLIER,
         pct: float = DEFAULT_PCT, n: int = ADR_BARS, implied_open: float | None = None) -> dict | None:
    """{"low", "high", "half", "adr", "by": "range" | "percent"} or None without a last price. Without daily bars the
    percentage alone decides. Addendum 4: with an implied open (GIFT Nifty) the range is the union of the two bands."""
    if last is None:
        return None
    d = frames.get("1d")
    bars = list(d.bars[:-1] if d is not None and d.live else (d.bars if d is not None else []))[-n:]
    adr = sum(b["high"] - b["low"] for b in bars) / len(bars) if bars else None
    a = adr * multiplier if adr is not None else 0.0
    p = abs(last) * pct / 100.0
    half = max(a, p)
    lo, hi = last - half, last + half
    if implied_open is not None:
        lo, hi = min(lo, implied_open - half), max(hi, implied_open + half)
    return {"low": lo, "high": hi, "half": round(half, 2), "adr": None if adr is None else round(adr, 2),
            "by": "range" if a >= p else "percent", "implied_open": implied_open}


def zone_kind(z: dict) -> str | None:
    k = str(z.get("kind") or "").lower()
    return k if k in ZONE_KINDS else None


def zone_edges(z: dict) -> tuple[float | None, float | None]:
    """(proximal, distal) of a demand / supply zone: as given, else from low / high by its kind (demand: distal = low)."""
    prox, dist = _f(z.get("proximal")), _f(z.get("distal"))
    if prox is not None and dist is not None:
        return prox, dist
    lo, hi = _f(z.get("low")), _f(z.get("high"))
    if lo is None or hi is None:
        return None, None
    lo, hi = min(lo, hi), max(lo, hi)
    return (hi, lo) if zone_kind(z) == "demand" else (lo, hi)


def line_value(ln: dict, bar: float) -> float:
    """The line's price at a bar number of its own chart (its two pivots extended)."""
    if ln["to_bar"] == ln["from_bar"]:
        return float(ln["p1"])
    slope = (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
    return float(ln["p0"] + slope * (bar - ln["from_bar"]))


def keep(elements: dict[str, dict], frames: dict[str, Frame], rng: dict | None, log: list[str]) -> dict[str, dict]:
    """The elements with every demand / supply zone and every line outside the range left out (each logged)."""
    if rng is None:
        return elements
    lo, hi = rng["low"], rng["high"]
    out = {}
    for tf, el in elements.items():
        zones, lines = [], []
        for z in el["zones"]:
            zl, zh = _f(z.get("low")), _f(z.get("high"))
            if zone_kind(z) and zl is not None and zh is not None and (max(zl, zh) < lo or min(zl, zh) > hi):
                log.append(f"{tf} {zone_kind(z)} zone {min(zl, zh):g}-{max(zl, zh):g} outside the relevance range "
                           f"{lo:.0f}-{hi:.0f}, dropped")
                continue
            zones.append(z)
        last_bar = len(frames[tf].bars) - 1
        for ln in el["lines"]:
            v = line_value(ln, last_bar)
            if not lo <= v <= hi:
                log.append(f"{tf} line {ln.get('kind')!r} at {v:.0f} on the last bar is outside the relevance range "
                           f"{lo:.0f}-{hi:.0f}, dropped")
                continue
            lines.append(ln)
        out[tf] = {**el, "zones": zones, "lines": lines}
    return out


def watch_items(elements: dict[str, dict], frames: dict[str, Frame]) -> dict:
    """{"zones": [{tf, kind, proximal, distal}], "lines": [{tf, tf_minutes, kind, text, value_last, slope, last_t}]} - the
    drawn demand / supply zones (one per kind and distal) and the drawn lines, for the watcher's break check."""
    zones, lines, seen = [], [], set()
    for tf, el in elements.items():
        f = frames[tf]
        for z in el["zones"]:
            k = zone_kind(z)
            prox, dist = zone_edges(z)
            if k is None or dist is None or (k, dist) in seen:
                continue
            seen.add((k, dist))
            zones.append({"tf": tf, "kind": k, "proximal": prox, "distal": dist})
        if not f.bars:
            continue
        last_bar = len(f.bars) - 1
        for ln in el["lines"]:
            slope = 0.0 if ln["to_bar"] == ln["from_bar"] else (ln["p1"] - ln["p0"]) / (ln["to_bar"] - ln["from_bar"])
            lines.append({"tf": tf, "tf_minutes": TF_MINUTES[tf], "kind": str(ln.get("kind") or "line"),
                          "text": ln.get("close_beyond_means"), "value_last": round(line_value(ln, last_bar), 2),
                          "slope": slope, "last_t": f.bars[-1]["t"].isoformat()})
    return {"zones": zones, "lines": lines}


__all__ = [
    "ADR_BARS",
    "DEFAULT_MULTIPLIER",
    "DEFAULT_PCT",
    "band",
    "keep",
    "line_value",
    "setting",
    "watch_items",
    "zone_edges",
    "zone_kind",
]
