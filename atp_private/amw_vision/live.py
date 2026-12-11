"""Vision live: the plan's own numbers for ATP's watcher (code, no analysis). Pure: reads the model's FULL / REVISE answer
as given and returns its areas and levels; missing or non-numeric fields are left out, never estimated."""
from __future__ import annotations

import math


def _f(v) -> float | None:
    """A finite float from a number, a numeric string, or a {"price": ...} object; else None."""
    if isinstance(v, dict):
        v = v.get("price")
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        v = v.replace(",", "").strip()
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def plan_levels(obj) -> dict:
    """{"areas": [{"plan", "side", "low", "high"}], "invalidation": q.plan_invalidation.price | None,
    "deciding": q.deciding.price | None, "projections": [{"plan", "price"}] (the FIRST projection of each plan),
    "plan_inval": [{"plan", "price"}], "levels": sorted unique floats of all of the above}."""
    q = obj.get("q") if isinstance(obj, dict) else None
    q = q if isinstance(q, dict) else {}
    plans = q.get("plans") if isinstance(q.get("plans"), list) else []
    areas, projections, plan_inval = [], [], []
    for i, p in enumerate(plans):
        if not isinstance(p, dict):
            continue
        a = p.get("area") if isinstance(p.get("area"), dict) else {}
        lo, hi = _f(a.get("low")), _f(a.get("high"))
        if lo is not None and hi is not None:
            areas.append({"plan": i, "side": str(p.get("side") or ""), "low": min(lo, hi), "high": max(lo, hi)})
        projs = p.get("projections")
        first = _f(projs[0]) if isinstance(projs, list) and projs else None
        if first is not None:
            projections.append({"plan": i, "price": first})
        inv = _f(p.get("invalidation"))
        if inv is not None:
            plan_inval.append({"plan": i, "price": inv})
    invalidation, deciding = _f(q.get("plan_invalidation")), _f(q.get("deciding"))
    levels = [x for a in areas for x in (a["low"], a["high"])] + [x["price"] for x in projections + plan_inval]
    levels += [x for x in (invalidation, deciding) if x is not None]
    return {"areas": areas, "invalidation": invalidation, "deciding": deciding, "projections": projections,
            "plan_inval": plan_inval, "levels": sorted(set(levels)), "trigger": trigger_of(obj)}


def trigger_of(obj) -> dict | None:
    """Owner 10 Dec ("Ho", prompt v2.6): the WAIT's own trigger, decision.trigger_level = {"price", "close": "above" |
    "below"} - the closed 5m bar the read waits for; None when the answer is not a WAIT or gives no usable level."""
    d = obj.get("decision") if isinstance(obj, dict) else None
    if not isinstance(d, dict) or d.get("action") != "WAIT":
        return None
    t = d.get("trigger_level")
    if not isinstance(t, dict):
        return None
    price, close = _f(t.get("price")), str(t.get("close") or "").strip().lower()
    if price is None or close not in ("above", "below"):
        return None
    return {"price": price, "close": close}


LAYER_KEYS = {"labels": ("bar", "at", "text", "degree", "price"),
              "lines": ("from_bar", "from_at", "to_bar", "to_at", "p0", "p1", "kind", "text", "extend_to_bar",
                        "value_at_last_bar", "close_beyond_means", "family", "touches", "valid"),   # v2.9 (8f)
              "zones": ("side", "kind", "proximal", "distal", "low", "high", "from_bar", "role", "text"),
              "levels": ("kind", "price", "text", "touches")}


def layer_of(shown: dict, elements: dict) -> dict:
    """The read's drawing for ATP's chart layer (display only): per timeframe the bar start times with high / low of the
    OHLC table the read used ("bars": [[iso, high, low], ...], bar n = row n) and the elements drawn on the Telegram chart
    (after the relevance range), with only the fields a chart needs. Nothing is computed beyond what was drawn."""
    out: dict = {}
    for tf, frame in shown.items():
        el = elements.get(tf) or {}
        item: dict = {"bars": [[b["t"].isoformat(), b["high"], b["low"]] for b in frame.bars]}
        for key, fields in LAYER_KEYS.items():
            item[key] = [{k: x[k] for k in fields if k in x} for x in el.get(key) or [] if isinstance(x, dict)]
        eo = _f(el.get("expected_open"))
        item["expected_open"] = eo
        out[tf] = item
    return out


FULL_NEEDED = "full read needed"


def full_needed(obj) -> str | None:
    """Addendum 7: a LOCAL (or CHECK) answer that asks for a FULL read: the first decision / status text holding "FULL read
    needed" (any case), else None."""
    if not isinstance(obj, dict):
        return None
    d = obj.get("decision") if isinstance(obj.get("decision"), dict) else {}
    for v in (*d.values(), obj.get("status"), obj.get("cannot_read")):
        if isinstance(v, str) and FULL_NEEDED in v.lower():
            return v.strip()
    return None
