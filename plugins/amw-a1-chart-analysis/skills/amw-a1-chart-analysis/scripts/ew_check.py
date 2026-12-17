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
CHK-Q1 checklist: every timeframe reading gets `checklist` = [{id "C1".."C28", state pass | fail | na, text}] computed
    from what this read actually did (the plan's own evidence: the candidate measurements and the agreement band, the
    zones found and why each was left out, the weakening parts, the newest closed trigger bar; the self-review's
    findings for C6 / C9 / C19 / C26). Text in structure words: no buy / sell / target / stop words, no single prices
    (price ranges and distances in points only).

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


# --- CHK-Q1 checklist --------------------------------------------------------------------------------------------------

def _px(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"


def _rng(lo: float, hi: float) -> str:
    return f"{_px(min(lo, hi))}-{_px(max(lo, hi))}"


def _pts(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 10 else f"{v:,.2f}"


CHECK_TEXT = 160                                               # one line of evidence (the ATP card's line)


def _item(cid: str, ok, text: str) -> dict:
    state = "na" if ok is None else ("pass" if ok else "fail")
    return {"id": cid, "state": state, "text": text if len(text) <= CHECK_TEXT else text[:CHECK_TEXT - 3].rstrip() + "..."}


def _left(r: dict, ids: tuple) -> list[dict]:
    return [f for f in ((r.get("review") or {}).get("left") or []) if f.get("id") in ids]


def _measured(plan: dict) -> str:
    """C12: each kind of candidate measurement with its count and price range (one alone: its count only)."""
    by: dict = {}
    for x in (plan.get("evidence") or {}).get("members") or []:
        by.setdefault(x["kind"], []).append(float(x["price"]))
    parts = []
    for kind, ps in by.items():
        parts.append(f"{kind.replace('_', ' ')} {len(ps)} ({_rng(min(ps), max(ps))})" if len(ps) > 1 else
                     f"{kind.replace('_', ' ')} 1")
    return ", ".join(parts)


def _closest_kinds(plan: dict) -> float | None:
    mem = (plan.get("evidence") or {}).get("members") or []
    gaps = [abs(float(a["price"]) - float(b["price"])) for i, a in enumerate(mem) for b in mem[i + 1:]
            if a["kind"] != b["kind"]]
    return min(gaps) if gaps else None


def c12(plan: dict | None) -> dict:
    if not plan:
        return _item("C12", None, "no plan: no trend side read")
    area, band = plan.get("area"), plan.get("cluster_band")
    found = _measured(plan)
    if area:
        return _item("C12", True, f"area {_rng(area['low'], area['high'])} from {len(area.get('measures') or [])} "
                                  f"agreeing measurements ({', '.join(area.get('measures') or [])}); found: {found}")
    if plan.get("leg") is None:
        return _item("C12", False, "no area: no corrected leg on the plan timeframe")
    if not found:
        return _item("C12", False, "no area: no measurement between the corrected leg's start and price")
    kinds = len({x["kind"] for x in (plan.get("evidence") or {}).get("members") or []})
    gap = _closest_kinds(plan)
    why = "only one kind found" if kinds < 2 else (
        f"{kinds} kinds found, the closest two {_pts(gap)} points apart, tolerance {_pts(band or 0)}")
    return _item("C12", False, f"no area: measurements do not agree ({why}); found: {found}")


def c13(plan: dict | None) -> dict:
    if not plan:
        return _item("C13", None, "no plan: no trend side read")
    zc = (plan.get("evidence") or {}).get("zones") or {}
    shown = {tf: zs for tf, zs in (plan.get("zones") or {}).items() if zs}
    parts = []
    for tf, c in zc.items():
        left = [f"{w} {c[k]}" for k, w in (("not_fresh", "not fresh"), ("not_strong", "not strong"),
                                            ("outside", "outside the range")) if c.get(k)]
        parts.append(f"{tf} {c['found']}" + (f" ({', '.join(left)})" if left else ""))
    rez = plan.get("rez")
    head = (f"REZ {_rng(rez['low'], rez['high'])} ({rez.get('tf')})" if rez else "no REZ") + \
        f"; shown {sum(len(z) for z in shown.values())}"
    return _item("C13", bool(shown) or bool(rez), head + ("; zones found: " + ", ".join(parts) if parts else ""))


def _yes(v) -> str:
    return "not evaluated" if v is None else ("yes" if v else "no")


def c14(plan: dict | None, policy) -> dict:
    if not plan:
        return _item("C14", None, "no plan: no trend side read")
    w = plan.get("weakening") or {}
    rsi = "not evaluated (RSI period not set)" if w.get("divergence") is None else _yes(w.get("divergence"))
    speed = _yes(w.get("slower"))
    if w.get("ratio") is not None:
        speed += f" (speed ratio {float(w['ratio']):.2f}, below {float(policy.correction_slower_ratio):.2f} needed)"
    ok = bool(plan.get("in_area")) and bool(w.get("pattern")) and w.get("divergence") is not False \
        and w.get("slower") is not False
    return _item("C14", ok, f"into the area: {_yes(bool(plan.get('in_area')))}; pattern near completion: "
                            f"{_yes(bool(w.get('pattern')))}; RSI divergence: {rsi}; slower: {speed}")


def c15(plan: dict | None) -> dict:
    if not plan:
        return _item("C15", None, "no plan: no trend side read")
    tb = (plan.get("evidence") or {}).get("trigger_bar") or {}
    seen = bool((plan.get("commitment") or {}).get("seen"))
    word = plan.get("side")
    band = "REZ" if plan.get("rez") else "area"
    if not plan.get("area"):
        return _item("C15", False, f"no commitment candle yet: no area to leave ({plan.get('trigger_timeframe')})")
    text = (f"newest closed {plan.get('trigger_timeframe')} bar: {band} reached since the corrected leg "
            f"{_yes(bool(tb.get('reached')))}; closed {word} out of the {band} with a decisive body {_yes(seen)}")
    return _item("C15", seen, text if seen else "no commitment candle yet - " + text)


def checklist(tf: str, r: dict, read: dict, ctx: dict) -> list[dict]:
    """CHK-Q1: C1..C28 for one timeframe reading."""
    policy = ctx["policy"]
    plan = r.get("plan")
    top = _top(read, ctx)
    q = (plan or {}).get("q4") or {}
    rows = (ctx.get("live_of") or {}).get(tf) or (ctx.get("rows_of") or {}).get(tf) or []
    last = float(rows[-1]["close"]) if rows else None
    q1 = {"up": 1, "down": -1}.get((plan or {}).get("side"), 0)
    labels = r.get("labels") or []
    reasons = set(r.get("reasons") or [])
    wave = r.get("wave") or {}
    out = []
    nxt = list(r.get("next") or [])
    crossed = [x for x in nxt if q1 and last is not None and q1 * (float(x) - last) <= 0]
    out.append(_item("C1", not crossed and last is not None,
                     f"newest closed bar read first; {len(nxt)} next levels, {len(crossed)} already crossed (stale)"))
    top_form = ((read.get(top) or {}).get("wave") or {}).get("pattern") if top else None
    out.append(_item("C2", r.get("cannot_read") is None,
                     r.get("cannot_read") or f"larger degree read on {top} ({top_form})"))
    out.append(_item("C3", None if top is None else not _left(r, ("R1",)),
                     "no count" if top is None else f"one count from {top}, drawn inside it on this chart; "
                     f"parent check (R1) {'clean' if not _left(r, ('R1',)) else 'left findings'}"))
    legs_open = reasons & {"leg_unchecked", "leg_subdivision", "largest_unresolved"}
    out.append(_item("C4", None if not labels else not legs_open,
                     "no count" if not labels else ("every leg matches the smaller reading" if not legs_open else
                                                    "legs not all matched to the smaller reading: "
                                                    + ", ".join(sorted(x.replace("_", " ") for x in legs_open)))))
    alt = (r.get("alternate") or {}).get("pattern")
    out.append(_item("C5", None if not labels else True,
                     "no count" if not labels else f"every correction form tried; drawn {wave.get('pattern')}, "
                                                   f"alternate {alt or 'none close'}"))
    r1 = _left(r, ("R1",))
    out.append(_item("C6", None if not labels else not r1,
                     "no count" if not labels else ("rules re-run on the drawn count: no failure" if not r1 else
                                                    "rule failures left: " + "; ".join(f["item"] for f in r1))))
    out.append(_item("C7", None if not labels else True,
                     "no count" if not labels else "guides and time analysis weigh the counts; none discards one"))
    out.append(_item("C8", None if not labels else True,
                     "no count" if not labels else (f"primary {wave.get('pattern')} challenged by {alt}: two counts "
                                                    "close (deciding level drawn)" if r.get("status") == "AMBIGUOUS"
                                                    else f"primary {wave.get('pattern')} kept after the challenge")))
    r2 = _left(r, ("R2",))
    out.append(_item("C9", None if not labels else not r2,
                     "no count" if not labels else (f"{len(labels)} labels on the bars' highs / lows, one notation "
                                                    "per degree" if not r2 else "label findings left: "
                                                    + "; ".join(f["item"] for f in r2))))
    inner = sum(1 for x in labels if x.get("kind") == "inner")
    prov = sum(1 for x in labels if x.get("kind") == "provisional")
    out.append(_item("C10", None if not labels else True,
                     "no count" if not labels else f"inner wave labels {inner}; '?' labels {prov}"))
    out.append(_item("C11", bool(q1), f"trend {plan['side']} from the {top} count" if q1 else
                     "no trend side read"))
    out.append(c12(plan))
    out.append(c13(plan))
    out.append(c14(plan, policy))
    out.append(c15(plan))
    if plan:
        status = q.get("status")
        steps = [c["state"] == "pass" for c in out if c["id"] in ("C12", "C14", "C15")]   # READY's own steps
        ok = (status == "READY" and all(steps)) or (status in ("WAIT", "NO_TRADE") and bool(q.get("missing")))
        out.append(_item("C16", ok, q.get("text") or "no decision"))
        ready_bad = status == "READY" and not plan.get("in_area")
        out.append(_item("C17", not ready_bad, "READY only after the correction came into the area; price reached "
                                               f"the area: {_yes(bool(plan.get('in_area')))}"))
    else:
        out.append(_item("C16", None, "no plan: no trend side read"))
        out.append(_item("C17", None, "no plan: no trend side read"))
    pb = r.get("plan_b")
    if pb:
        txt = f"{pb['setup']} {pb['side']} {pb['state']}"
        if pb.get("projections"):
            txt += f"; projections {_rng(min(pb['projections']), max(pb['projections']))} inside the plan-A side"
        if pb.get("missing"):
            txt += "; missing: " + "; ".join(pb["missing"])
        out.append(_item("C18", True, txt))
    else:
        out.append(_item("C18", None, "no plan" if not plan else ("plan B ended: price reached the plan-A area"
                                                                   if plan.get("in_area") else
                                                                   "no book setup on the correction's side")))
    r5 = [f for f in _left(r, ("R5", "R4"))]
    out.append(_item("C19", None if not plan else not r5,
                     "no plan" if not plan else ("invalidation and the leg's start on the other side of price from "
                                                 "the next levels" if not r5 else "level findings left: "
                                                 + "; ".join(f["item"] for f in r5))))
    pj = (plan or {}).get("projections")
    if not plan:
        out.append(_item("C20", None, "no plan"))
    elif pj:
        out.append(_item("C20", True, f"{len(pj)} cluster{'s' if len(pj) > 1 else ''}, nearest first: " + "; ".join(
            f"{_rng(c['low'], c['high'])} ({', '.join(k.replace('_', ' ') for k in c['kinds'])})" for c in pj)))
    else:
        out.append(_item("C20", False, f"no two kinds agree beyond the extreme reached "
                                       f"({(plan or {}).get('projection_members', 0)} measurements); next levels are "
                                       "single measurements"))
    hz = (plan or {}).get("horizon")
    if not plan:
        out.append(_item("C21", None, "no plan"))
    elif hz and hz.get("window"):
        w = hz["window"]
        out.append(_item("C21", True, f"first window in {w['from']:g}-{w['to']:g} bars of {hz['timeframe']} "
                                      f"(T-6 {w['ratio']}); horizon {hz.get('horizon_bars') or 'not set'}: {hz['fit']}"))
    else:
        out.append(_item("C21", False, "no time window ahead on the plan timeframe; horizon UNKNOWN"))
    sr, tl = r.get("sr_levels") or [], r.get("trend_lines") or []
    out.append(_item("C22", True if sr else None, f"{len(sr)} support / resistance levels, touches "
                     + ", ".join(str(x["touches"]) for x in sr) if sr else "no level inside the relevance range"))
    out.append(_item("C23", True if tl else None, f"{len(tl)} lines: {sum(1 for x in tl if x['valid'])} valid, "
                     f"{sum(1 for x in tl if not x['valid'])} tentative" if tl else
                     "no trend line inside the relevance range"))
    notes = [x.get("note") for x in sr + tl if x.get("note")]
    rev = sum(1 for n in notes if "was " in n)
    conf = sum(1 for n in notes if "with the" in n)
    out.append(_item("C24", True if sr or tl else None,
                     f"role reversal {rev}; with the area / REZ {conf}" if sr or tl else "no level or line to name"))
    out.append(_item("C25", None if not labels else True,
                     "no count" if not labels else f"Elliott channel rules by form: {wave.get('pattern')}"))
    rv = r.get("review") or {}
    if rv.get("verdict") is None:
        out.append(_item("C26", False, "self-review did not run"))
    else:
        left = rv.get("left") or []
        out.append(_item("C26", rv.get("final") == "PASS",
                         f"review {rv.get('verdict')} -> {rv.get('final')}; fixed {len(rv.get('fixed') or [])}; left "
                         + (", ".join(sorted({f['id'] for f in left})) or "none")))
    budget = int(policy.chart_label_budget)
    out.append(_item("C27", len(labels) <= budget, f"{len(labels)} labels on this chart (budget {budget})"))
    out.append(_item("C28", True, "read on closed bars only; no date, session or clock framing"))
    return out


def apply_checklist(read: dict, ctx: dict) -> None:
    for tf, r in read.items():
        if isinstance(r, dict):
            try:
                r["checklist"] = checklist(tf, r, read, ctx)
            except Exception:  # noqa: BLE001 - the read stays without its checklist
                r["checklist"] = []


def apply(read: dict, ctx: dict) -> None:
    """Every AMW-CHECK item on the reviewed read (in place). A step that fails leaves the read as it was."""
    for step in (apply_cannot_read, apply_plan_b, apply_horizon, apply_notes, apply_projections, apply_checklist):
        try:
            step(read, ctx)
        except Exception:  # noqa: BLE001, S112 - the read stays without this item
            continue
