"""AMW-CHECK (owner order 17 Dec, decisions CHK-Q1..Q3): the engine checklist items built on the REVIEWED read (after the
self-review and the classic lines, before the trade map), each in the engine's own words:

C2  cannot read (prompt v2.9 section 9): when the bars do not show enough to decide the larger degree - no complete
    structure on the highest timeframe given, or the count's origin not visible (prompt 6 N5, reason
    "origin_not_visible") - every reading says so in `cannot_read` and the plan's Q4 is WAIT with that step named.

Closed bars only; no clock or session logic; analysis only - never an order, lots, a stop or a target (those come only
from the user's own settings). Every number is a Policy setting.
"""
from __future__ import annotations


def _top(read: dict, ctx: dict) -> str | None:
    from ew_selfreview import top_of
    return top_of(read, ctx.get("rows_of") or {})


def _plan(read: dict) -> dict | None:
    return next((r["plan"] for r in read.values() if isinstance(r, dict) and r.get("plan")), None)


# --- C2 ---------------------------------------------------------------------------------------------------------------

def cannot_read(read: dict, ctx: dict) -> str | None:
    """C2: why the larger degree cannot be decided from these bars, or None when it can."""
    order = [tf for tf in ctx.get("order") or [] if tf in read]
    top = _top(read, ctx)
    if not order:
        return None
    if top is None:
        return "no complete structure on any timeframe"
    if top != order[0]:
        return f"no complete structure on the {order[0]} bars"
    if "origin_not_visible" in (read[top].get("reasons") or []):
        return "the count's origin is not visible on the bars"
    return None


def apply_cannot_read(read: dict, ctx: dict) -> str | None:
    """C2 on the read: `cannot_read` ("cannot read: <reason>" or None) on every reading; with a reason the plan waits
    with that step named."""
    from ew_selfreview import _sync_plan
    why = cannot_read(read, ctx)
    text = None if why is None else f"cannot read: {why}"
    for r in read.values():
        if isinstance(r, dict):
            r["cannot_read"] = text
    plan = _plan(read)
    q = dict((plan or {}).get("q4") or {})
    if text and q and q.get("status") != "NO_TRADE":
        step = f"larger degree not decided: {why}"            # added after the plan's own missing steps
        missing = [x for x in q.get("missing") or [] if x != step] + [step]
        q.update(status="WAIT", missing=missing, text="WAIT: " + "; ".join(missing))
        plan["q4"] = q
        plan["commitment"] = dict(plan.get("commitment") or {}, text=q["text"])
        _sync_plan(read, plan)
    return text


def apply(read: dict, ctx: dict) -> None:
    """Every AMW-CHECK item on the reviewed read (in place). A step that fails leaves the read as it was."""
    for step in (apply_cannot_read,):
        try:
            step(read, ctx)
        except Exception:  # noqa: BLE001, S112 - the read stays without this item
            continue
