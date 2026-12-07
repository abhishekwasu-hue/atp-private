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
            "plan_inval": plan_inval, "levels": sorted(set(levels))}
