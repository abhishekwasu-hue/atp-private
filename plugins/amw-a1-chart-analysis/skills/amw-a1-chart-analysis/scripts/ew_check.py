"""AMW-CHECK (owner order 17 Dec, decisions CHK-Q1..Q3): the engine checklist items built on the REVIEWED read (after the
self-review and the classic lines, before the trade map), each in the engine's own words:

C2  cannot read (prompt v2.9 section 9): when the bars do not show enough to decide the larger degree - no complete
    structure on the highest timeframe given, or the count's origin not visible (prompt 6 N5, reason
    "origin_not_visible") - every reading says so in `cannot_read` and the plan's Q4 is WAIT with that step named.
C18 plan B (7B and the book setup table): a counter-trend plan ONLY through the book setups the engine already detects
    (ew_setups, S1-S14 as in the table: S4 / S10 are not in it), on each timeframe's OWN current count with the
    smaller timeframes' own counts as its lower degree. Side = the direction of the daily-degree correction (against
    Q1); trigger = a closed bar beyond the setup level (READY once one closed, else WAIT); invalidation = the setup's
    stop level; projections = the setup's own levels, never beyond the plan-A area (no plan-A area -> WAIT, nothing
    bounds them); it ends (None) once price has reached the plan-A area (so a setup whose trigger lies at or beyond
    that area is no plan B: it could fire only after plan B ended). Its own line `plan_b`, never merged into
    plan A, never a plan_ready signal (display only).
C21 horizon (section 7 with the section 6 T-6 windows, ew_time.windows): on the plan timeframe, the next time window
    (.382 / .618 / 1.0 / 1.618 of the corrected leg's bars from its end, each +/- the ew_time band) that has not passed,
    in bars from the newest bar - when the running correction is expected to end and the first projection to come
    into reach. horizon_fit: FITS when the whole window lies inside the owner's `horizon_bars`, BEYOND otherwise,
    UNKNOWN without the setting or a window. Information only; never a filter.
C24 (8f) notes on each support / resistance level (`note`, None when nothing applies) and trend line: role reversal as
    the source states it, seen on a retest - a level now above price whose earlier swing lows turned there, broken by a
    close below it (beyond the S/R tolerance), then retested from below by a swing high at it: "was support" (and the
    mirror: "was resistance"); confluence - a level / a line's value at the last bar within the S/R tolerance of the
    plan area or the REZ: "with the area" / "with the REZ". Labels only; no new trading rule.
C20 (8, Q6) projections as clusters of independent measurements on the plan's side: wave multiples (the drawn count's
    book levels, ew_engine.count_report), channel values (its Elliott channel targets and the plan timeframe's classic
    lines at the last bar), the previous fourth wave (the read's 4 / iv labels) and the retracements of the prior move
    (the running correction, Policy.prior_retracements). A cluster = at least two kinds within the plan's agreement band
    (Policy.cluster_tolerance x the corrected leg, as the area); nearest first; only beyond the extreme already reached
    since the correction (a passed level is never a projection); at most as many as the drawn next levels (2).
    `plan["projections"]`; the drawn `next` levels are unchanged.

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


# --- C18 --------------------------------------------------------------------------------------------------------------

BOOK_SETUPS = ("S1", "S2", "S3", "S5", "S6", "S7", "S8", "S9", "S11", "S12", "S13", "S14")   # the prompt's table
STATE_OF = {"TRIGGERED": "READY", "ARMED": "WAIT"}


def setups_of(tf: str, ctx: dict) -> list[dict]:
    """The book setups of this timeframe's own current count (ew_setups), its smaller timeframes' own counts as the
    lower degree, read on this timeframe's closed bars with a closed-bar trigger."""
    from types import SimpleNamespace

    import ew_setups as st
    from ew_engine import cluster_band, count_levels, price_clusters
    from ew_types import Policy
    count = (ctx.get("own_of") or {}).get(tf)
    rows = (ctx.get("live_of") or {}).get(tf) or (ctx.get("rows_of") or {}).get(tf) or []
    if not count or not rows:
        return []
    order = list(ctx.get("order") or [])
    smaller = [c for t in order[order.index(tf) + 1:] if tf in order
               for c in [(ctx.get("own_of") or {}).get(t)] if c]
    policy = ctx["policy"]
    pol = Policy(**{**policy.as_dict(), "break_semantics": "CLOSED_BAR", "cluster_tolerance": cluster_band(count, policy)})
    levels = count_levels(count)
    return st.setups(count, pol, bars=[SimpleNamespace(**r) for r in rows], lower_count=smaller or None,
                     targets=levels, clusters=price_clusters(levels, count, policy))


def plan_b(tf: str, plan: dict | None, ctx: dict, *, found: list | None = None) -> dict | None:
    """C18: {setup, side, state READY | WAIT, trigger, invalidation, projections, missing} or None (no plan A side, no
    book setup on the correction's side, or plan B ended: price reached the plan-A area)."""
    q1 = {"up": 1, "down": -1}.get((plan or {}).get("side"), 0)
    if not q1 or plan.get("in_area"):
        return None
    side = -q1
    word = "LONG" if side > 0 else "SHORT"
    cands = [x for x in (setups_of(tf, ctx) if found is None else found)
             if x.get("id") in BOOK_SETUPS and x.get("side") == word and x.get("state") in STATE_OF
             and x.get("plan", "PRIMARY") == "PRIMARY"]
    area = plan.get("area")
    if area:
        # a trigger at or beyond the plan-A area fires only after price reached that area - where plan B has ended
        near = area["low"] if side > 0 else area["high"]
        cands = [x for x in cands if x.get("trigger_level") is None or side * (float(x["trigger_level"]) - near) < 0]
    if not cands:
        return None
    rows = (ctx.get("live_of") or {}).get(tf) or (ctx.get("rows_of") or {}).get(tf) or []
    last = float(rows[-1]["close"]) if rows else None

    def key(x):
        trig = x.get("trigger_level")
        gap = abs(float(trig) - last) if trig is not None and last is not None else float("inf")
        return (0 if x["state"] == "TRIGGERED" else 1, gap)
    best = min(cands, key=key)
    trig = best.get("trigger_level")
    missing = []
    projections: list[float] = []
    if not area:
        missing.append("no plan-A area to hold the projections")
    else:
        far = area["low"] if side < 0 else area["high"]       # never beyond the plan-A area
        ref = trig if trig is not None else last
        projections = sorted({round(float(p), 2) for p in best.get("targets") or []
                              if side * (far - float(p)) >= 0 and (ref is None or side * (float(p) - ref) > 0)},
                             key=lambda p: side * p)
    if best["state"] != "TRIGGERED":
        missing.append("no closed bar beyond the setup level yet")
    return {"setup": best["id"], "side": "up" if side > 0 else "down", "state": "WAIT" if missing else "READY",
            "trigger": None if trig is None else round(float(trig), 2),
            "invalidation": None if best.get("invalidation_level") is None else round(float(best["invalidation_level"]), 2),
            "projections": projections, "missing": missing}


def apply_plan_b(read: dict, ctx: dict) -> None:
    """C18 on every timeframe reading of the plan (each from its own count)."""
    plan = _plan(read)
    for tf, r in read.items():
        if isinstance(r, dict):
            try:
                r["plan_b"] = plan_b(tf, plan, ctx) if r.get("plan") else None
            except Exception:  # noqa: BLE001 - no plan B on this timeframe; the read stays
                r["plan_b"] = None


# --- C21 --------------------------------------------------------------------------------------------------------------

T6_RATIOS = (.382, .618, 1.0, 1.618)                         # prompt v2.9 T-6


def horizon(plan: dict | None, ctx: dict) -> dict | None:
    """C21: {"timeframe", "window": {"ratio", "from", "to"} (bars from the newest bar) | None, "horizon_bars",
    "fit": FITS | BEYOND | UNKNOWN} for the plan, None without a plan."""
    from ew_time import windows
    if not plan:
        return None
    policy, tf = ctx["policy"], plan.get("timeframe")
    rows = (ctx.get("live_of") or {}).get(tf) or (ctx.get("rows_of") or {}).get(tf) or []
    at = {int(r["t"]): k for k, r in enumerate(rows)}
    leg = plan.get("leg") or {}
    i0, i1 = at.get(int(leg.get("start_t", -1))), at.get(int(leg.get("end_t", -1)))
    window = None
    if rows and i0 is not None and i1 is not None and i1 > i0:
        now = len(rows) - 1
        ahead = next((w for w in windows(i1, i1 - i0, policy, T6_RATIOS) if w["high"] >= now), None)
        if ahead is not None:
            window = {"ratio": ahead["ratio"], "from": round(max(0.0, ahead["low"] - now), 1),
                      "to": round(ahead["high"] - now, 1)}
    hb = policy.horizon_bars
    fit = "UNKNOWN" if hb is None or window is None else ("FITS" if window["to"] <= int(hb) else "BEYOND")
    return {"timeframe": tf, "window": window, "horizon_bars": hb, "fit": fit}


def apply_horizon(read: dict, ctx: dict) -> None:
    """C21 on the plan (shared by every timeframe) and on each plan B."""
    plan = _plan(read)
    if not plan:
        return
    plan["horizon"] = horizon(plan, ctx)
    for r in read.values():
        if isinstance(r, dict) and r.get("plan_b"):
            r["plan_b"]["horizon"] = plan["horizon"]


# --- C24 --------------------------------------------------------------------------------------------------------------

def role_reversal(price: float, kind: str, swings: list, rows: list, tol: float) -> str | None:
    """8f role reversal of one level on its timeframe's confirmed swings and closed bars: "was support" for a
    resistance (swing lows at it, a close below it, then a swing high at it), "was resistance" for a support (mirror)."""
    from ew_types import HIGH, LOW
    was, now, d = (LOW, HIGH, -1) if kind == "resistance" else (HIGH, LOW, 1)
    at = sorted((s for s in swings if abs(float(s.price) - price) <= tol), key=lambda s: int(s.t))
    before = [s for s in at if s.kind == was]
    if not before:
        return None
    first = int(before[0].t)
    broke = next((int(r["t"]) for r in rows if int(r["t"]) > first and d * (float(r["close"]) - price) > tol), None)
    if broke is None:
        return None
    if any(s.kind == now and int(s.t) > broke for s in at):
        return "was support" if kind == "resistance" else "was resistance"
    return None


def confluence(price: float, plan: dict | None, tol: float) -> list[str]:
    """8f: the area / REZ a price lies within the S/R tolerance of."""
    out = []
    for key, word in (("area", "with the area"), ("rez", "with the REZ")):
        band = (plan or {}).get(key)
        if band and band.get("low") is not None and float(band["low"]) - tol <= price <= float(band["high"]) + tol:
            out.append(word)
    return out


def apply_notes(read: dict, ctx: dict) -> None:
    """C24 on every timeframe's classic levels and lines (its own swings and closed bars)."""
    policy, rows_of, live_of = ctx["policy"], ctx.get("rows_of") or {}, ctx.get("live_of") or {}
    plan = _plan(read)
    for tf, r in read.items():
        rows = rows_of.get(tf) or []
        if not isinstance(r, dict) or not rows:
            continue
        last = float((live_of.get(tf) or rows)[-1]["close"])
        tol = abs(last) * float(policy.sr_tolerance_pct) / 100.0
        seen = int(rows[-1]["t"])
        swings = [s for s in ((ctx.get("work_of") or {}).get(tf) or (ctx.get("swings_of") or {}).get(tf) or [])
                  if int(getattr(s, "known", s.t)) <= seen]
        for lv in r.get("sr_levels") or []:
            words = [role_reversal(float(lv["price"]), lv["kind"], swings, rows, tol)] + \
                confluence(float(lv["price"]), plan, tol)
            lv["note"] = "; ".join(w for w in words if w) or None
        for ln in r.get("trend_lines") or []:
            ln["note"] = "; ".join(confluence(float(ln["value_last"]), plan, tol)) or None


# --- C20 --------------------------------------------------------------------------------------------------------------

MAX_NEXT = 2                                                   # the drawn next levels (ew_chart_reading.build)


def clusters(q1: int, members: list[dict], ref: float, tol: float | None, keep: int = MAX_NEXT) -> list[dict]:
    """C20: clusters of at least two kinds within `tol` of each other, beyond `ref` on the q1 side, nearest first."""
    if not q1 or tol is None or tol <= 0:
        return []
    items = sorted((m for m in members if q1 * (m["price"] - ref) > 0), key=lambda m: q1 * (m["price"] - ref))
    out: list[dict] = []
    while items and len(out) < keep:
        found = None
        for k, first in enumerate(items):
            window = [m for m in items[k:] if q1 * (m["price"] - first["price"]) <= tol]
            centre = sum(m["price"] for m in window) / len(window)
            chosen: dict = {}
            for m in window:
                if m["kind"] not in chosen or abs(m["price"] - centre) < abs(chosen[m["kind"]]["price"] - centre):
                    chosen[m["kind"]] = m
            if len(chosen) >= 2:
                found = (window, sorted(chosen.values(), key=lambda m: m["price"]))
                break
        if found is None:
            break
        window, mem = found
        out.append({"low": mem[0]["price"], "high": mem[-1]["price"], "kinds": [m["kind"] for m in mem],
                    "members": mem})
        items = [m for m in items if q1 * (m["price"] - window[-1]["price"]) > 0]
    return out


def projection_members(read: dict, ctx: dict, plan: dict) -> tuple[list[dict], float | None]:
    """C20: every measurement on the plan's side and the extreme reached since the correction (the reference)."""
    from ew_engine import count_report
    q1 = {"up": 1, "down": -1}.get(plan.get("side"), 0)
    policy, top = ctx["policy"], _top(read, ctx)
    rows = (ctx.get("live_of") or {}).get(plan.get("timeframe")) or []
    if not q1 or not rows or top is None:
        return [], None
    since = plan.get("since_t")
    after = [r for r in rows if since is None or int(r["t"]) > int(since)]
    back, ahead = ("low", "high") if q1 > 0 else ("high", "low")
    last = float(rows[-1]["close"])
    ref, corr = last, None
    if after:
        k = min(range(len(after)), key=lambda i: q1 * float(after[i][back]))
        corr = float(after[k][back])
        ref = max([last] + [float(r[ahead]) for r in after[k:]], key=lambda x: q1 * x)
    pool: list[tuple[str, float]] = []
    prim = ((ctx.get("drawn") or {}).get(top) or {}).get("primary")
    if prim:
        rep = count_report(prim, None, (ctx.get("rows_of") or {}).get(top) or [], policy)
        for lv in rep.get("levels") or []:
            if lv.get("price") is not None and lv.get("role") != "BAR_COUNT":
                pool.append(("channel" if lv.get("source") == "channel" else "wave", float(lv["price"])))
    for ln in (read.get(plan.get("timeframe")) or {}).get("trend_lines") or []:
        pool.append(("channel", float(ln["value_last"])))
    for x in (read.get(top) or {}).get("labels") or []:
        if str(x.get("label", "")).rstrip("?").strip("()").strip() in ("4", "iv"):
            pool.append(("fourth_wave", float(x["price"])))
    leg = plan.get("leg") or {}
    if corr is not None and leg.get("end") is not None and q1 * (float(leg["end"]) - corr) > 0:
        pool += [("retracement", corr + (float(leg["end"]) - corr) * float(r)) for r in policy.prior_retracements]
    seen, out = set(), []
    for kind, p in pool:
        if (kind, round(p, 2)) not in seen:
            seen.add((kind, round(p, 2)))
            out.append({"kind": kind, "price": round(p, 2)})
    return out, ref


def apply_projections(read: dict, ctx: dict) -> None:
    """C20 on the plan."""
    plan = _plan(read)
    if not plan:
        return
    members, ref = projection_members(read, ctx, plan)
    q1 = {"up": 1, "down": -1}.get(plan.get("side"), 0)
    plan["projections"] = [] if ref is None else clusters(q1, members, ref, plan.get("cluster_band"))
    plan["projection_members"] = len(members)


def apply(read: dict, ctx: dict) -> None:
    """Every AMW-CHECK item on the reviewed read (in place). A step that fails leaves the read as it was."""
    for step in (apply_cannot_read, apply_plan_b, apply_horizon, apply_notes, apply_projections):
        try:
            step(read, ctx)
        except Exception:  # noqa: BLE001, S112 - the read stays without this item
            continue
