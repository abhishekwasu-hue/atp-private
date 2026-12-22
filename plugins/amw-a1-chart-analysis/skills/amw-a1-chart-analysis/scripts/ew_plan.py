"""AMW-PARITY (owner decisions PAR-D2 / PAR-D3 / PAR-D4): the trade plan of the chart reading, built the way the AMW A1
analyst reads it - one decision per instrument, never "range"; the plan worked on the plan timeframe (default 15 min),
the trigger on the trigger timeframe (default 5 min); larger timeframes are context.

Steps (each in the engine's own words; every number is a Policy setting, none is a price):

P1 Relevance range: last price +/- the larger of (the average high - low of the last `relevance_bars` closed daily bars x
   `relevance_multiplier`) and (`relevance_pct` % of the last price). Without daily bars the percentage alone decides.
P2 Zones (the owner's demand / supply method, market.zone_candidates on each timeframe's OWN bars, never merged):
   - only FRESH zones are active (no bar has come back into the zone since it was confirmed); tested, sprung and violated
     zones are left out;
   - only STRONG zones: the base is the origin of a completed move (a swing beyond the leg-out on the zone's side formed
     after it), and a base built inside the correction that is still running against the trend is not a zone (its
     leg-out is only a pause inside that correction);
   - drawn: inside the relevance range, at most the nearest one above and the nearest one below the last price, per
     zone timeframe (default 15 min and 1 hour), each with its role (overlaps the area / stands before the next level).
P3 Area on the trend side only (where the counter-trend correction is expected to end): from at least two independent
   kinds of measurement - the retracement of the corrected leg, a prior swing, the correction's own projection (the
   count's book levels for the wave now forming against the trend), the previous fourth wave of lesser degree inside the
   corrected leg, the correction's channel value at the last bar, a fresh strong zone - every candidate between the
   corrected leg's start and the last price. The area is where they AGREE: at least two kinds within
   `cluster_tolerance` x the corrected leg of each other (the engine's existing cluster band); the most kinds, then the
   nearest to price, then the tightest; edges = that cluster's lowest and highest member, listed in `basis`. No
   agreement -> no area (the plan waits with "no area" named); never a wide band from far-apart measurements.
P4 Refined entry zone (REZ): inside the area and up to the rule level, the fresh strong zones of the trend side on the
   REZ timeframes (default 5 and 15 min); ranked by (1) the zone holding the start of the leg now corrected, (2) the
   number of area members inside it, (3) the strength of its leg-out; ONE is kept, else none (the whole area is used).
P5 Weakening momentum of the correction into the area (each part only where it can be measured): the correction pattern
   at its last leg or complete; RSI divergence at the correction's extreme when the user's RSI period is set; fewer
   points per bar than the corrected leg (ratio below `correction_slower_ratio`).
P6 Commitment candle on the trigger timeframe: the newest closed bar closes in the trend direction with a body of at
   least `commitment_body_share` of its range, out of the REZ (else the area) on the trend side, after the correction
   reached that band.
P7 Q4: READY only when every step above holds on the newest closed trigger bar; else WAIT, naming each missing step.
   A close beyond the rule level after the corrected leg ends the plan (NO_TRADE).
Closed bars only; no look-ahead; no clock or session logic; analysis only - never an order, lots, a stop or a target
(those come only from the user's own settings).
"""
from __future__ import annotations

from types import SimpleNamespace

LAST_LETTERS = {"c", "e", "y", "z", "v", "5", "C", "E", "Y", "Z"}       # the last leg of a correction / of a five


def _f(r, k):
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _t(r):
    return int(r["t"] if isinstance(r, dict) else r.t)


def _ns(rows):
    return [r if not isinstance(r, dict) else SimpleNamespace(**r) for r in rows]


# --- P1 ---------------------------------------------------------------------------------------------------------------

def relevance(daily: list | None, last: float, policy) -> dict:
    """{"low", "high", "half", "by"}: the relevance range around the last price (P1)."""
    bars = list(daily or [])[-int(policy.relevance_bars):]
    adr = sum(_f(b, "high") - _f(b, "low") for b in bars) / len(bars) if bars else None
    a = adr * float(policy.relevance_multiplier) if adr is not None else 0.0
    p = abs(last) * float(policy.relevance_pct) / 100.0
    half = max(a, p)
    return {"low": round(last - half, 2), "high": round(last + half, 2), "half": round(half, 2),
            "by": "range" if a >= p else "percent"}


# --- P2 ---------------------------------------------------------------------------------------------------------------

def zones(rows: list, zone_policy: dict | None, span: str = "wick") -> list[dict]:
    """Every zone of this timeframe's own closed bars with its state. The base and the departure come from the engine's
    zone detection (market.zone_candidates); owner ZONE-1C: the zone itself spans ONE candle - the origin candle of the
    move, the last base candle before the departure - its high to low (`span` "wick") or its open to close ("body");
    several base candles are never merged into one zone. Its confirmation (a later close not touching it, when the
    policy asks for that) and its state (market.zone_state) are worked out against those one-candle edges."""
    from market import Zone, zone_candidates, zone_state
    if span not in ("wick", "body"):
        raise ValueError("zone span must be wick or body")
    if zone_policy is None:
        from ohlc_pipeline import ZONE_POLICY
        zone_policy = ZONE_POLICY
    pol = {k: v for k, v in zone_policy.items() if k not in ("spring_window_bars", "spring_reactivates")}
    bars = _ns(rows)
    at = {int(b.t): k for k, b in enumerate(bars)}
    out = []
    try:
        found = list(zone_candidates(bars, **pol))
    except (ValueError, TypeError):
        return []
    for z in found:
        k = at.get(int(z.base[-1])) if z.base else None
        if k is None or k + 1 >= len(bars):
            continue
        o = bars[k]
        lo, hi = (float(o.low), float(o.high)) if span == "wick" else \
            (float(min(o.open, o.close)), float(max(o.open, o.close)))
        if not lo < hi:
            continue                                         # a candle without a body has no body span
        confirmed = int(bars[k + 1].t)                        # the departure candle
        if pol.get("validity_close"):
            valid = next((b for b in bars[k + 2:] if b.low > hi or b.high < lo), None)
            if valid is None:
                continue
            confirmed = int(valid.t)
        one = Zone(z.side, lo, hi, int(o.t), confirmed, z.pattern, z.plotting, z.leg_in, (int(o.t),), z.departure)
        st = zone_state(one, bars, zone_policy.get("spring_window_bars"), zone_policy.get("spring_reactivates", False))
        out.append({"side": one.side, "low": lo, "high": hi, "proximal": float(one.proximal),
                    "distal": float(one.distal), "formed": int(one.formed), "confirmed": int(one.confirmed),
                    "base": [int(o.t)], "pattern": one.pattern, "departure": one.departure,
                    "state": st["state"]})
    return out


def strong(z: dict, swings: list, running: dict | None) -> bool:
    """P2: the base is the origin of a completed move (a swing on the zone's side beyond its leg-out formed after it),
    and the base is not inside the correction still running against the trend (`running`: {"side", "start_t"} - the
    zone side that correction would hold, and where it started)."""
    if running and z["side"] == running["side"] and min(z["base"] or [z["formed"]]) > int(running["start_t"]):
        return False
    kind = "HIGH" if z["side"] > 0 else "LOW"
    return any(s.kind == kind and int(s.t) > z["confirmed"] and z["side"] * (float(s.price) - z["proximal"]) > 0
               for s in swings)


def active(all_zones: list, swings: list, running: dict | None) -> list[dict]:
    """FRESH and STRONG zones only."""
    return [z for z in all_zones if z["state"] == "FRESH" and strong(z, swings, running)]


def nearest_two(found: list, last: float, rng: dict | None) -> list[dict]:
    """At most the nearest zone above and the nearest below the last price, inside the relevance range."""
    def inside(z):
        return rng is None or (z["high"] >= rng["low"] and z["low"] <= rng["high"])
    above = [z for z in found if z["low"] > last and inside(z)]
    below = [z for z in found if z["high"] < last and inside(z)]
    out = []
    if below:
        out.append(dict(max(below, key=lambda z: z["high"])))
    if above:
        out.append(dict(min(above, key=lambda z: z["low"])))
    return out


# --- P3 ---------------------------------------------------------------------------------------------------------------

def leg_times(q1: int, leg: tuple[float, float] | None, anchors: list, rows: list) -> dict | None:
    """The corrected leg with times: start (anchor or bar holding its price) and end (the extreme bar after the start)."""
    if not q1 or leg is None or not rows:
        return None
    s, e = float(leg[0]), float(leg[1])
    st = next((int(a[0]) for a in reversed(anchors) if float(a[1]) == s), None)
    if st is None:
        key = "low" if q1 > 0 else "high"
        hit = [r for r in rows if _f(r, key) == s]
        st = _t(hit[-1]) if hit else _t(rows[0])
    key = "high" if q1 > 0 else "low"
    after = [r for r in rows if _t(r) >= st]
    hit = [r for r in after if _f(r, key) == e]
    et = _t(hit[0]) if hit else (_t(max(after, key=lambda r: q1 * _f(r, key))) if after else st)
    return {"start": s, "end": e, "start_t": st, "end_t": et}


def correction(q1: int, leg: dict | None, rows: list) -> dict | None:
    """The move against Q1 since the corrected leg's end: its extreme so far (price, time) and its bars."""
    if leg is None:
        return None
    seg = [r for r in rows if _t(r) > leg["end_t"]]
    if not seg:
        return None
    key = "low" if q1 > 0 else "high"
    ext = min(seg, key=lambda r: q1 * _f(r, key))
    if q1 * (_f(ext, key) - leg["end"]) >= 0:
        return None
    return {"extreme": _f(ext, key), "extreme_t": _t(ext), "bars": sum(1 for r in seg if _t(r) <= _t(ext))}


def _core(label: str) -> str:
    return str(label).rstrip("?").strip("()").strip()


def members(q1: int, last: float, leg: dict | None, *, swings: list, policy, projections=(), labels=(),
            channel: float | None = None, zone_list=()) -> list[dict]:
    """P3: every candidate member of each kind strictly between the corrected leg's start and its end (the whole
    correction's path). READY-Q1 (owner 17 Dec, C12): members price has already passed stay, so the area does not vanish
    while price is inside it; area_of keeps an area only when it is not wholly on the wrong side of the last price."""
    if not q1 or leg is None:
        return []
    s, e = leg["start"], leg["end"]
    lo_side, hi_side = (s, e) if q1 > 0 else (e, s)
    if not lo_side < hi_side:
        return []

    def inside(x):
        return x is not None and lo_side < float(x) < hi_side
    pools = {
        "retracement": [e - (e - s) * float(r) for r in policy.prior_retracements],
        "swing": [float(w.price) for w in swings],
        "projection": [float(x) for x in projections],
        "fourth_wave": [float(x["price"]) for x in labels if _core(x.get("label", "")) in ("4", "iv")
                        and leg["start_t"] < int(x["t"]) <= leg["end_t"]],
        "channel": [] if channel is None else [float(channel)],
        "zone": [z["proximal"] for z in zone_list if z["side"] == q1],
    }
    out = []
    for kind, xs in pools.items():
        for x in sorted({round(float(x), 2) for x in xs if inside(x)}):
            out.append({"kind": kind, "price": x})
    return out


ELLIOTT_MEASURES = ("retracement", "projection", "fourth_wave", "channel")   # prompt v2.9 section 8 (Q3)


def area_of(q1: int, candidates: list[dict], tolerance: float | None = None, last: float | None = None) -> dict | None:
    """P3 (prompt v2.9 section 8, owner AREA-Q1): the area is built from at least two independent measurements, its
    edges the lowest and the highest member - no agreement tolerance. The group: the tightest pair of two different
    kinds (ties: the pair nearest the last price), plus every other kind with a member inside that pair (one member
    per kind). None when fewer than two kinds were found. `tolerance` is no longer used (kept for callers).
    ENG-COUNT area (owner 22 Dec, "count and area may be fixed"): the area is where the correction is expected to END,
    so each pair holds at least one Elliott measurement of that correction (ELLIOTT_MEASURES: the retracement of the
    corrected wave, a previous fourth wave, a C / Y projection, the channel) - two chart prices alone (a swing and a
    zone) far along the correction's path are not an area."""
    items = sorted(candidates or [], key=lambda m: m["price"])
    best = None
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if a["kind"] == b["kind"] or not {a["kind"], b["kind"]} & set(ELLIOTT_MEASURES):
                continue
            lo, hi = a["price"], b["price"]
            if last is not None and q1 * (last - (lo if q1 > 0 else hi)) < 0:
                continue                                # READY-Q1: wholly on the wrong side of price (passed through)
            near = 0.0 if last is None else (0.0 if lo <= last <= hi else min(abs(last - lo), abs(last - hi)))
            key = (hi - lo, near)
            if best is None or key < best[0]:
                best = (key, a, b)
    if best is None:
        return None
    _, a, b = best
    lo, hi = a["price"], b["price"]
    chosen = {a["kind"]: a, b["kind"]: b}
    for m in items:
        if lo <= m["price"] <= hi and m["kind"] not in chosen:
            chosen[m["kind"]] = m
    mem = sorted(chosen.values(), key=lambda m: m["price"])
    return {"side": "demand" if q1 > 0 else "supply", "low": round(lo, 2), "high": round(hi, 2),
            "width": round(hi - lo, 2), "tolerance": None,
            "measures": [m["kind"] for m in mem], "basis": mem}


def cluster_band(leg: dict | None, policy) -> float | None:
    """The agreement band in points: Policy.cluster_tolerance x the corrected leg (None when either is missing)."""
    if leg is None or policy.cluster_tolerance is None:
        return None
    return float(policy.cluster_tolerance) * abs(leg["end"] - leg["start"])


def correction_measures(top: dict, q1: int, rows_top: list) -> tuple[list[float], float | None]:
    """The correction's own projections (the count's book levels for the wave forming against Q1) and its channel
    value at the newest bar (a zigzag's base line through its start and B, parallel through A's end)."""
    from ew_channels import value_at, zigzag_channel
    from ew_engine import count_levels
    from ew_readings import _label_set
    from ew_types import new_count
    a = top.get("_anchors") or []
    wave = top.get("wave") or {}
    pattern = wave.get("pattern")
    if not q1 or len(a) < 3 or not pattern or wave.get("state") == "complete":
        return [], None
    if q1 * (a[-1][1] - a[-2][1]) >= 0:
        return [], None                                   # the forming wave runs with Q1: no correction measured here
    d = 1 if a[1][1] > a[0][1] else -1
    try:
        lv = count_levels(new_count(pattern, d, [(t, p, t) for t, p in a[:-1]]))
    except Exception:  # noqa: BLE001 - no book level for this form
        lv = []
    proj = [float(x["price"]) for x in lv if x.get("price") is not None]
    chan = None
    names = _label_set(pattern)
    if "zigzag" in pattern and len(a) >= 4 and names[len(a) - 1] in ("C", "Y") and rows_top:
        idx = {_t(r): i for i, r in enumerate(rows_top)}
        k = len(a) - 4
        pts = [(idx.get(int(a[k + j][0])), float(a[k + j][1])) for j in range(3)]
        if all(x is not None for x, _ in pts) and len({x for x, _ in pts}) == 3:
            ch = zigzag_channel(pts[0], pts[1], pts[2], -q1)
            chan = value_at(ch["parallel"], len(rows_top) - 1)
    return proj, chan


# --- P4 ---------------------------------------------------------------------------------------------------------------

def refined(area: dict | None, q1: int, rule: float | None, leg: dict | None, by_tf: dict) -> dict | None:
    """P4: ONE refined entry zone inside the area (up to the rule level), or None."""
    if not area or not q1:
        return None
    lo, hi = area["low"], area["high"]
    if rule is not None:
        lo, hi = (min(lo, rule), hi) if q1 > 0 else (lo, max(hi, rule))
    basis = [m["price"] for m in area.get("basis") or []]
    cands = []
    for tf, zs in by_tf.items():
        for z in zs:
            if z["side"] != q1 or z["low"] < lo or z["high"] > hi:
                continue
            origin = bool(leg) and z["low"] <= leg["start"] <= z["high"]
            conf = sum(1 for p in basis if z["low"] <= p <= z["high"])
            cands.append(((origin, conf, float(z["departure"] or 0.0)), dict(z, tf=tf, origin=origin, confluence=conf)))
    if not cands:
        return None
    return max(cands, key=lambda c: c[0])[1]


# --- P5 ---------------------------------------------------------------------------------------------------------------

def divergence(rows: list, q1: int, start_t: int, period: int | None, width: int) -> dict | None:
    """Regular divergence at the correction's extreme (closed bars of the RSI timeframe after `start_t`): the
    correction's newest extreme goes beyond an earlier swing of the correction while RSI does not. None when the RSI
    period is not set (not evaluated); {"seen": bool} otherwise."""
    from technical import rsi_samples
    if not period:
        return None
    bars = _ns(rows)
    rsi = {s["t"]: s["rsi"] for s in rsi_samples(bars, int(period))}
    seg = [b for b in bars if b.t > start_t]
    key = "low" if q1 > 0 else "high"
    if len(seg) < 3:
        return {"seen": False}
    k = min(range(len(seg)), key=lambda i: q1 * getattr(seg[i], key))
    if k == len(seg) - 1:
        return {"seen": False}                              # the extreme is the newest bar: not yet a swing
    w = max(1, int(width))
    def swing(i):                     # beyond the w bars before it, not passed by the w bars after it
        x = q1 * getattr(seg[i], key)
        return all(x < q1 * getattr(seg[j], key) for j in range(max(0, i - w), i)) and \
            all(x <= q1 * getattr(seg[j], key) for j in range(i + 1, min(len(seg), i + w + 1)))
    piv = [i for i in range(w, k) if swing(i)]
    piv = [i for i in piv if i + w < k]                     # a swing before the extreme, confirmed by w bars after it
    ext = seg[k]
    for i in reversed(piv):
        p = seg[i]
        if q1 * (getattr(ext, key) - getattr(p, key)) < 0 and ext.t in rsi and p.t in rsi \
                and q1 * (rsi[ext.t] - rsi[p.t]) > 0:
            return {"seen": True, "kind": "bullish" if q1 > 0 else "bearish"}
    return {"seen": False}


def weakening(top: dict, q1: int, leg: dict | None, corr: dict | None, policy, *, rsi: dict | None,
              plan_labels=()) -> dict:
    """P5: {"pattern": bool, "divergence": bool | None, "slower": bool | None, "ratio"}."""
    from ew_time import velocity_ratio
    wave = top.get("wave") or {}
    label = _core(wave.get("label") or "")
    against = len(top.get("_anchors") or []) >= 2 and q1 * (top["_anchors"][-1][1] - top["_anchors"][-2][1]) < 0
    inner = [x for x in list(top.get("labels") or []) + list(plan_labels) if x.get("degree") == 1]
    inner_last = _core(sorted(inner, key=lambda x: x["t"])[-1]["label"]) if inner else ""
    pattern = bool(top.get("_done")) or (against and wave.get("state") != "complete" and (
        label in LAST_LETTERS or inner_last in LAST_LETTERS))
    ratio = slower = None
    if leg and corr:
        bars_leg = max(1, corr.get("leg_bars") or 1)
        v = velocity_ratio(abs(leg["end"] - corr["extreme"]), corr["bars"], abs(leg["end"] - leg["start"]), bars_leg)
        ratio = v.get("ratio")
        slower = None if ratio is None else ratio < float(policy.correction_slower_ratio)
    return {"pattern": pattern, "divergence": None if rsi is None else bool(rsi.get("seen")), "slower": slower,
            "ratio": ratio}


# --- P6 / P7 ----------------------------------------------------------------------------------------------------------

def commitment(q1: int, band: dict | None, rows: list, since_t: int | None, policy) -> dict:
    """P6 on the trigger timeframe's closed bars (the band reached after `since_t`, the corrected leg's end):
    {"reached": bool, "seen": bool, "t": newest bar time, "earlier_t": time of an earlier commitment candle in this
    visit or None}. READY-Q1 (owner 17 Dec, C15 "a decisive closed candle leaving the area"): the candle itself is in
    the band (its low at / under the band's top for a long, its high at / over the band's bottom for a short) and
    closes out of it in the trend direction; once per visit - a visit is the run of consecutive bars in the band, and
    a later candle of the same run after a commitment candle is not a new one."""
    if not band or not rows:
        return {"reached": False, "seen": False, "t": None, "earlier_t": None}
    lo, hi = band["low"], band["high"]
    after = [r for r in rows if since_t is None or _t(r) > since_t]

    def touches(r):
        return (_f(r, "low") <= hi) if q1 > 0 else (_f(r, "high") >= lo)

    def leaves(r):
        rng = _f(r, "high") - _f(r, "low")
        body = q1 * (_f(r, "close") - _f(r, "open"))
        out_of = _f(r, "close") > hi if q1 > 0 else _f(r, "close") < lo
        return touches(r) and out_of and body > 0 and rng > 0 and body >= float(policy.commitment_body_share) * rng

    reached = any(touches(r) for r in after)
    b = rows[-1]
    seen = reached and bool(after) and after[-1] is b and leaves(b)
    earlier = None
    if seen:
        for r in reversed(after[:-1]):                 # the same visit: back while each bar is still in the band
            if not touches(r):
                break
            if leaves(r):
                earlier = _t(r)
                break
    return {"reached": reached, "seen": bool(seen and earlier is None), "t": _t(b), "earlier_t": earlier}


def q4(q1: int, in_area: bool, weak: dict, commit: dict, voided: bool, has_area: bool = True) -> dict:
    """P7: READY / WAIT (each missing step named; "no area" when no measurements agree) / NO_TRADE, in structure
    words."""
    word = "up" if q1 > 0 else "down"
    if voided:
        return {"status": "NO_TRADE", "missing": ["rule level crossed"],
                "text": "NO TRADE: a close beyond the rule level ended this plan"}
    missing = []
    if not has_area:
        missing.append("no area")
    elif not in_area:
        missing.append("price has not reached the area")
    if not weak["pattern"]:
        missing.append("correction pattern not near completion")
    if weak["divergence"] is False:
        missing.append("no RSI divergence")
    if weak["slower"] is False:
        missing.append("correction not slower than the leg it corrects")
    if commit.get("earlier_t") is not None:
        missing.append("the commitment candle of this visit already closed")
    elif not commit["seen"]:
        missing.append(f"no commitment candle closing {word} out of the area yet")
    if missing:
        return {"status": "WAIT", "missing": missing, "text": "WAIT: " + "; ".join(missing)}
    return {"status": "READY", "missing": [], "text": f"READY: commitment candle closed {word} out of the area"}


def plan(top: dict, q1: int, *, rows_of: dict, live_of: dict, swings_of: dict, labels_of: dict, policy,
         zone_policy: dict | None = None, top_tf: str, order: list) -> tuple[dict | None, dict]:
    """The instrument's plan (P1-P7) and each timeframe's own area ({tf: area}); (None, {}) without a Q1 side. Without
    an agreeing area the plan still exists, as WAIT with "no area" named."""
    if not q1 or top_tf not in rows_of:
        return None, {}
    zp = zone_policy or {}
    later = order[order.index(top_tf):]
    plan_tf = policy.plan_timeframe if policy.plan_timeframe in later else (later[1] if len(later) > 1 else top_tf)
    trig_tf = policy.trigger_timeframe if policy.trigger_timeframe in later else later[-1]
    anchors = top.get("_anchors") or []
    from ew_chart_reading import trend_leg
    proj, chan = correction_measures(top, q1, _ns(rows_of[top_tf]))
    daily = rows_of.get(policy.daily_timeframe) or []
    rows_plan = _ns(live_of[plan_tf])
    last = _f(rows_plan[-1], "close")
    rng = relevance(daily, last, policy)
    zone_rows, areas, legs = {}, {}, {}
    zone_count, found_of = {}, {}                       # AMW-CHECK: what each timeframe found (the checklist evidence)
    for tf in later:
        live = _ns(live_of[tf])
        leg = leg_times(q1, trend_leg(q1, anchors, live), anchors, live)
        corr = correction(q1, leg, live)
        running = None if top.get("_done") or leg is None else {"side": q1, "start_t": leg["end_t"]}
        every = zones(rows_of[tf], zp.get(tf), policy.zone_span)
        zs = active(every, swings_of.get(tf) or [], running)
        zone_rows[tf] = zs
        fresh = sum(1 for z in every if z["state"] == "FRESH")
        zone_count[tf] = {"found": len(every), "not_fresh": len(every) - fresh, "not_strong": fresh - len(zs),
                          "outside": sum(1 for z in zs if not (z["high"] >= rng["low"] and z["low"] <= rng["high"]))}
        basis = members(q1, _f(live[-1], "close"), leg, swings=swings_of.get(tf) or [], policy=policy,
                        projections=proj, labels=list(top.get("labels") or []) + list(labels_of.get(tf) or []),
                        channel=chan, zone_list=zs)
        areas[tf] = area_of(q1, basis, cluster_band(leg, policy), _f(live[-1], "close"))
        found_of[tf] = basis
        if areas[tf] is not None and leg is not None:
            areas[tf]["leg"] = {k: leg[k] for k in ("start", "end", "start_t", "end_t")}
        if leg is not None and corr is not None:
            corr["leg_bars"] = sum(1 for r in live if leg["start_t"] < _t(r) <= leg["end_t"])
        legs[tf] = (leg, corr)
    leg, corr = legs[plan_tf]
    area = areas.get(plan_tf)
    rule = top.get("invalidation")
    shown = {tf: nearest_two(zone_rows[tf], last, rng) for tf in policy.zone_timeframes if tf in zone_rows}
    if area:
        for zs in shown.values():
            for z in zs:
                over = z["high"] >= area["low"] and z["low"] <= area["high"]
                nxt = list(top.get("next") or [])
                before = bool(nxt) and min(last, nxt[0]) < (z["low"] + z["high"]) / 2 < max(last, nxt[0])
                z["role"] = "confluence" if over else ("obstacle" if before else None)
    rez = refined(area, q1, rule, leg, {tf: zone_rows[tf] for tf in policy.rez_timeframes if tf in zone_rows})
    trig_rows = live_of[trig_tf]
    leg_t = legs.get(trig_tf, (None, None))[0]
    rsi_tf = policy.plan_rsi_timeframe if policy.plan_rsi_timeframe in live_of else plan_tf
    rleg = legs.get(rsi_tf, (None, None))[0]
    rsi = divergence(live_of[rsi_tf], q1, rleg["end_t"], policy.plan_rsi_period, policy.divergence_width) \
        if rleg is not None else (None if not policy.plan_rsi_period else {"seen": False})
    weak = weakening(top, q1, leg, corr, policy, rsi=rsi, plan_labels=labels_of.get(plan_tf) or [])
    band = rez or area
    commit = commitment(q1, band, trig_rows, leg_t["end_t"] if leg_t else None, policy)
    in_area = bool(area) and leg is not None and any(
        (_f(r, "low") <= area["high"]) if q1 > 0 else (_f(r, "high") >= area["low"])
        for r in rows_plan if _t(r) > leg["end_t"])
    voided = rule is not None and leg is not None and any(
        q1 * (_f(r, "close") - float(rule)) < 0 for r in rows_plan if _t(r) > leg["end_t"])
    decision = q4(q1, in_area, weak, commit, voided, has_area=bool(area))
    word = "up" if q1 > 0 else "down"
    out = {"side": word, "timeframe": plan_tf, "trigger_timeframe": trig_tf, "area": area, "rez": rez,
           "zones": shown, "relevance": rng, "weakening": weak, "in_area": in_area,
           "commitment": {"condition": f"a candle closing back {word} from the area", "seen": commit["seen"],
                          "text": decision["text"]},
           "q4": decision, "trigger_t": commit["t"], "since_t": None if leg is None else leg["end_t"], "next": list(top.get("next") or []),
           "invalid": rule, "plan_invalidation": None if leg is None else round(leg["start"], 2),
           "leg": None if leg is None else {k: (round(leg[k], 2) if k in ("start", "end") else leg[k])
                                            for k in ("start", "end", "start_t", "end_t")},
           "cluster_band": None if cluster_band(leg, policy) is None else round(cluster_band(leg, policy), 2),
           "evidence": {"members": found_of.get(plan_tf) or [], "zones": zone_count,
                        "trigger_bar": {"t": commit["t"], "reached": commit["reached"], "seen": commit["seen"]}},
           "why": "no area" if not area else ("correction complete" if top.get("_done")
                                              else ("price in the area" if in_area else "area ahead"))}
    return out, areas


def decided_q1(working: dict | None, larger: dict | None) -> int:
    """PAR-D2: Q1 is always decided when a count exists - a motive working count gives its own direction; a corrective
    one gives the direction of the trend it corrects (the opposite); when the larger structure is corrective too, the
    trend that larger correction corrects (the opposite of the larger structure's direction). 0 only without any count
    direction (not readable)."""
    from ew_chart_reading import _direction, _family
    d = _direction(working)
    dl = _direction(larger) if larger is not None else 0
    if d and _family((working or {}).get("pattern")) == "motive":
        return d
    if larger is not None and dl and _family(larger.get("pattern")) == "corrective":
        return -dl
    if d:
        return -d
    if larger is not None and dl:
        return dl
    return 0
