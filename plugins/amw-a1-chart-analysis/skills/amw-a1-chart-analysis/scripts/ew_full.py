"""Prompt 6: the full engine's report - readings, matrices, weights, scenarios, live state, plans, verification, tables.

`analyze(bars, data)` runs the readings and the cross-check (ew_readings), then SELF-VERIFICATION of the leader before
anything else is built on it (K1 / K2):
  * every ratio recomputed from the stored pivots (each leg > 0; each leg / the leg before it; the B / A the count's
    guides carry must equal the one recomputed from its anchors);
  * anchors against the candles: each anchor price is the high or low of the bar at its time (the wick check);
  * every closed bar after the last anchor scanned for a crossed invalidation, confirmation and projection (a crossed
    projection is STALE);
  * every rule re-run on the final labels (the same status as the ranking's);
  * the origin check (N5) and the notation check (one label per anchor; one symbol set per degree, no label used at
    two degrees: the count, its forming wave-4 tail and the forming leg's sub-count).
A failed check (FAIL / CROSSED) relabels: the next pooled count that passes every check becomes the primary and the
relabel is logged; with none, the count stays and is downgraded to UNVERIFIED (K2). An UNVERIFIED origin downgrades
only (the count may be right; the view is too narrow). The verification table is part of the output.

On the verified primary:
  * H1 / H2 / H5: a READING MATRIX for every span that can be a correction - each corrective leg (2, 4, B, X, Y, Z) of
    each of the top Policy.matrix_contexts pooled counts (every rule-passing higher-degree context shown) and the
    forming correction after the primary's last anchor - at most Policy.matrix_max_spans spans;
  * R1 / R2: both characters of the forming correction (else of the primary's latest corrective leg) with the prior
    lower-degree fourth wave, and the price events after the corrected wave (a void re-ranks; ew_live.scenario_events);
  * I1-I3 / J2 (live state): the last price (last closed bar, or in screenshot mode the header / last-price label -
    when it lies outside the visible bars this is said, it is used for the target state and every plan stays WAIT),
    the correction state with its target zone of a wave 4 forming as a zigzag (ew_live.correction_state), the primary's
    projections ACTIVE / STALE with the next one ahead of the price, the forming motive leg's sub-count from the lower
    degree (ew_live.forming_leg) and the plans at two degrees (ew_live.plans);
  * N4: with Policy.calibration_store set, the guide weights are the store's (only resolutions known at the cutoff),
    the leader / alternate are recorded once the closed bars resolve them, and the hit-rate report is shown.
`analyze_group(instruments)` (S1 / S2) analyses related instruments in one run and compares each Policy.instrument_groups
group side by side. `marathi_tables(report)` renders it as Marathi tables (no long prose), with what the data does not
show.
"""
from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace

from ew_live import compare, correction_state, forming_leg, plans, scenario_events, scenarios
from ew_matrix import CHARACTER, span_readings
from ew_pivots import after_anchor, multi_degree
from ew_readings import origin_check, reading_policies
from ew_readings import run as run_readings
from ew_rules import validate_count
from ew_types import FAIL, Pivot, Policy

CORRECTIVE_LEGS = {"impulse": (1, 3), "extended_1": (1, 3), "extended_3": (1, 3), "extended_5": (1, 3),
                   "truncated": (1, 3), "leading": (1, 3), "ending": (1, 3), "zigzag": (1,), "flat": (1,),
                   "double_zigzag": (1,), "double_three": (1,), "triple_zigzag": (1, 3), "triple_three": (1, 3)}
POSITION = {("impulse", 1): "2", ("impulse", 3): "4", ("zigzag", 1): "ZZ_B", ("flat", 1): "FLAT_B",
            ("double_zigzag", 1): "X_DZ", ("double_three", 1): "X_DT"}
# H2: every corrective leg of a context and the position it holds there (2, 4, B, X, Y, Z; ew_compose.LEG_ROLES).
ALL_CORRECTIVE_LEGS = {**CORRECTIVE_LEGS, "double_zigzag": (1, 2), "double_three": (1, 2),
                       "triple_zigzag": (1, 2, 3, 4), "triple_three": (1, 2, 3, 4)}
ALL_POSITIONS = {**POSITION, ("double_zigzag", 2): "W_ZZ", ("double_three", 2): "Y_DT",
                 ("triple_zigzag", 1): "X_DZ", ("triple_zigzag", 2): "W_ZZ", ("triple_zigzag", 3): "X_DZ",
                 ("triple_zigzag", 4): "W_ZZ", ("triple_three", 1): "X_DT", ("triple_three", 2): "W_DT",
                 ("triple_three", 3): "X_DT", ("triple_three", 4): "Z_DT"}
POSITION_LABEL = {"2": "2", "4": "4", "ZZ_B": "B", "FLAT_B": "B", "X_DZ": "X", "X_DT": "X", "Y_DT": "Y", "Z_DT": "Z"}
MOTIVE = ("impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending")
# K1 notation: the symbol set of each degree (the count, the forming wave-4 tail one degree lower, the forming leg's
# sub-count one degree lower again).
DEGREE_SYMBOLS = {"motive": ["1", "2", "3", "4", "5"], "three": ["A", "B", "C"], "triangle": ["A", "B", "C", "D", "E"],
                  "combination": ["W", "X", "Y", "X", "Z"], "sub": ["(i)", "(ii)", "(iii)", "(iv)", "(v)"]}


def _rows(bars) -> list:
    return [b if isinstance(b, SimpleNamespace) else SimpleNamespace(**b) for b in bars]


def _base(pattern: str) -> str:
    return "impulse" if pattern in MOTIVE else pattern


def _family(pattern: str) -> str:
    if pattern in MOTIVE:
        return "motive"
    if "triangle" in pattern:
        return "triangle"
    if pattern.startswith(("double_", "triple_")):
        return "combination"
    return "three"


def _last_dir(count: dict) -> int:
    a = count["anchors"]
    return 1 if a[-1][1] > a[-2][1] else -1


# ---- K1 / K2 -------------------------------------------------------------------------------------------------------

def _ratio_check(count: dict) -> dict:
    anchors = count["anchors"]
    legs = [abs(b[1] - a[1]) for a, b in zip(anchors, anchors[1:])]
    if not legs or not all(x > 0 for x in legs):
        return {"check": "ratios recomputed", "result": "FAIL", "detail": "a leg of zero length"}
    ratios = [round(b / a, 3) for a, b in zip(legs, legs[1:])]
    bad = []
    if len(legs) > 1:
        b_a = legs[1] / legs[0]
        stored = [("b_retracement", count.get("b_retracement"))]
        for name, key in (("b_band", "retracement"), ("flat_b_min", "retracement"), ("flat_b_size", "b_of_a")):
            g = (count.get("guides") or {}).get(name)
            if isinstance(g, dict):
                stored.append((name, g.get(key)))
        bad = [n for n, v in stored if isinstance(v, (int, float)) and abs(float(v) - b_a) > 1e-6 * max(1.0, b_a)]
    detail = ("B/A " + str(round(legs[1] / legs[0], 3)) + " · ") if len(legs) > 1 else ""
    detail += "legs " + " / ".join(str(r) for r in ratios) if ratios else "one leg"
    return {"check": "ratios recomputed", "result": "FAIL" if bad else "PASS",
            "detail": detail + (f" · stored ratio differs: {', '.join(bad)}" if bad else "")}


def _labels_of(count: dict, sub: dict | None) -> dict:
    """The label text used at each degree: the count's own, its forming wave-4 tail, the forming leg's sub-count."""
    fam = _family(count["pattern"])
    n = len(count["anchors"]) - 1
    out = {"count": DEGREE_SYMBOLS[fam][:n]}
    tail = count.get("forming_tail") or {}
    if tail.get("labels"):
        out["wave-4 tail"] = list(tail["labels"])
    if sub and sub.get("labels"):
        out["sub-count"] = [lab for _, _, lab in sub["labels"]]
    return out


def verify(count: dict | None, bars, policy: Policy, origin: dict, *, sub: dict | None = None) -> list[dict]:
    """K1: the verification table (check, result, detail)."""
    if not count:
        return [{"check": "count", "result": "NONE", "detail": "no count passes the rules"}]
    rows = _rows(bars)
    by_t = {r.t: r for r in rows}
    anchors = count["anchors"]
    out = [_ratio_check(count)]
    bad = []
    for k, (t, price, _known) in enumerate(anchors):
        bar = by_t.get(t)
        if bar is None or not (abs(float(bar.high) - price) < 1e-6 or abs(float(bar.low) - price) < 1e-6):
            bad.append(k)
    out.append({"check": "anchors on candle wicks", "result": "PASS" if not bad else "FAIL",
                "detail": "all anchors" if not bad else f"anchor(s) {bad} not at a high / low"})
    inv = (count.get("invalidation") or {}).get("price")
    conf = (count.get("confirmation") or {}).get("price")
    after = [r for r in rows if r.t > anchors[-1][0]]
    d = _last_dir(count)                                                  # the last leg's direction
    crossed = []
    if inv is not None and any((float(r.close) - inv) * -d > 0 for r in after):
        crossed.append("invalidation")
    if conf is not None and any((float(r.close) - conf) * d > 0 for r in after):
        crossed.append("confirmation")
    stale = [p["name"] for p in projection_states(count, [float(r.close) for r in after]) if p["state"] == "STALE"]
    if stale:
        crossed.append("projections STALE: " + ", ".join(stale[:4]))
    out.append({"check": "bars after the last anchor", "result": "CROSSED" if "invalidation" in crossed else "PASS",
                "detail": ", ".join(crossed) or f"{len(after)} bars, nothing crossed"})
    again = validate_count(count, policy, complete=bool(count.get("complete")))
    same = (again["status"] == FAIL) == (count.get("status") == FAIL)
    out.append({"check": "rules re-run on the final labels", "result": "PASS" if same else "FAIL",
                "detail": again["status"]})
    out.append({"check": "origin", "result": "PASS" if origin.get("status") == "VERIFIED" else "UNVERIFIED",
                "detail": origin.get("ask") or f"{origin.get('bars_from_edge')} bars from the first visible bar"})
    times = [a[0] for a in anchors]
    labels = _labels_of(count, sub)
    seen: dict = {}
    reused = []
    for degree, labs in labels.items():
        for lab in set(labs):
            if lab in seen and seen[lab] != degree:
                reused.append(f"{lab} ({seen[lab]} / {degree})")
            seen.setdefault(lab, degree)
    ok = len(set(times)) == len(times) and not reused
    out.append({"check": "notation", "result": "PASS" if ok else "FAIL",
                "detail": ("one label per anchor; " if len(set(times)) == len(times) else "an anchor labelled twice; ")
                + " | ".join(f"{k}: {' '.join(v)}" for k, v in labels.items())
                + (f"; reused at two degrees: {', '.join(reused)}" if reused else "")})
    return out


def _failed(table: list[dict]) -> list[str]:
    return [r["check"] for r in table if r["result"] in ("FAIL", "CROSSED")]


def _verified(table: list[dict]) -> bool:
    return all(r["result"] == "PASS" for r in table)


# ---- I2: projections ACTIVE / STALE ----------------------------------------------------------------------------------

def projection_states(count: dict | None, closes_after: list[float], last: float | None = None) -> list[dict]:
    """I2: the count's M5 projections for its next leg (ew_engine.count_levels): STALE once a close after the last
    anchor (or `last`) has reached it, coming from the last anchor's side, else ACTIVE."""
    if not count or len(count.get("anchors") or []) < 2:
        return []
    from ew_engine import count_levels
    out = []
    ref = float(count["anchors"][-1][1])
    prices = list(closes_after) + ([last] if last is not None else [])
    for lv in count_levels(count):
        price = lv.get("price")
        if price is None or price == ref:
            continue
        d = 1 if price > ref else -1                  # the price travels from the last anchor towards the level
        crossed = any((x - price) * d >= 0 for x in prices)
        out.append({"name": lv["name"], "price": float(price), "state": "STALE" if crossed else "ACTIVE"})
    return out


# ---- H1 / H2: matrices -----------------------------------------------------------------------------------------------

def _reading_policy(policy: Policy, width: int, merge: bool = True) -> Policy:
    return next(p for w, m, p in reading_policies(policy) if w == width and m == merge)


def _width_of(entry: dict) -> int | None:
    names = entry.get("readings") or []
    return int(names[0].split()[0][1:]) if names else None


def _prior_lower_fourth(count: dict, k: int) -> float | None:
    """R1 / I2: the end of wave (iv) inside the motive leg the correction at anchor k retraces (the prior fourth wave
    of one lesser degree), when that leg's own five subwaves were read; else None (never assumed)."""
    from ew_counts import lower_evidence
    subs = (lower_evidence(count).get("subwaves") or {}).get(k)
    return float(subs[4][1]) if subs and len(subs) >= 5 else None


def _prior_lower_second(count: dict, k: int) -> float | None:
    """Prompt 9 F6: the end of wave (ii) inside the motive leg the correction at anchor k retraces (the second-wave area
    of lesser degree), when that leg's own five subwaves were read; else None (never assumed)."""
    from ew_counts import lower_evidence
    subs = (lower_evidence(count).get("subwaves") or {}).get(k)
    return float(subs[2][1]) if subs and len(subs) >= 3 else None


def time_context(count: dict, k: int, rows, policy: Policy) -> dict | None:
    """Prompt 7 H4: what a matrix row needs for T4-T6 - the previous same-direction correction of the context motive
    count (wave 2 when the span is wave 4) and the complete impulse's first and last bar index."""
    import ew_time as T
    if count["pattern"] not in MOTIVE and _base(count["pattern"]) not in ("leading", "ending"):
        return None
    a = count["anchors"]
    bar_of = {r.t: n for n, r in enumerate(rows)}
    x = [bar_of.get(t) for t, *_ in a]
    out: dict = {}
    if k == 3 and len(a) >= 3 and None not in x[:3]:
        w2 = T.retracements(a[0][1], a[1][1], a[2][1], x[0], x[1], x[2])
        out["prev"] = {"character": T.character(w2["pr"], w2["tr"], policy), "bars": w2["bars_correction"],
                       "points": abs(a[2][1] - a[1][1])}
    if len(a) == 6 and x[0] is not None and x[5] is not None:
        out["impulse_idx"] = (x[0], x[5])
    return out or None


def _span(swings: list, t0, t1, position: str, policy: Policy, rows, prior, prior_t,
          context: dict | None = None, forming: bool = False) -> dict | None:
    idx = {p.t: n for n, p in enumerate(swings)}
    if t0 not in idx or t1 not in idx or idx[t1] - idx[t0] < 3:
        return None
    bar_of = {r.t: n for n, r in enumerate(rows)}
    prior_idx = tuple(bar_of.get(t) for t in prior_t) if prior_t else None
    prior_idx = prior_idx if prior_idx and None not in prior_idx else None
    m = span_readings(swings, idx[t0], idx[t1], position, policy, prior=prior, prior_idx=prior_idx, context=context,
                      forming=forming)
    m["position"], m["span_prices"] = position, (swings[idx[t0]].price, swings[idx[t1]].price)
    m["position_label"] = POSITION_LABEL.get(position, position)
    m["span_t"] = (t0, t1)
    return m


def _forming_swings(count: dict, swings: list, rows, pol: Policy, cutoff) -> list:
    """The reading's swings up to the newest extreme after the count's last swing (ew_pivots.after_anchor's provisional
    newest extreme, known at the last closed bar), so a forming correction's span reaches the last closed bar."""
    if not swings:
        return swings
    last = swings[-1]
    extra = [p for p in after_anchor(rows, last.t, pol, cutoff=cutoff, anchor_kind=last.kind) if p.t > last.t]
    out = list(swings)
    for p in extra:
        if p.kind != out[-1].kind:
            out.append(Pivot(idx=p.idx, t=p.t, known=p.known, price=p.price, kind=p.kind, degree="middle"))
        elif p.side * (p.price - out[-1].price) > 0:
            out[-1] = Pivot(idx=p.idx, t=p.t, known=p.known, price=p.price, kind=p.kind, degree="middle")
    return out


def forming_correction(count: dict) -> tuple[int, str] | None:
    """The forming correction after the count's last anchor: (anchor index it starts at, position) when the leg that
    starts there is a corrective leg of the count (e.g. wave 4 after 0-1-2-3, incl. a forming wave-4 tail)."""
    from ew_compose import CORR, LEG_ROLES
    if count.get("complete"):
        return None
    base = _base(count["pattern"])
    roles = LEG_ROLES.get(base)
    s = len(count["anchors"]) - 1
    if not roles or s >= len(roles) or roles[s][0] != CORR:
        return None
    return s, ALL_POSITIONS.get((base, s), roles[s][1])


def matrices(pooled: list[dict], rows, policy: Policy, cutoff) -> list[dict]:
    """H1 / H2: one reading matrix per corrective span of each context count (top Policy.matrix_contexts pooled) and
    per forming correction; at most Policy.matrix_max_spans spans in all (the leader's first)."""
    out, cache = [], {}
    for rank, entry in enumerate(pooled[:policy.matrix_contexts]):
        c = entry["count"]
        width = _width_of(entry)
        if not width:
            continue
        if width not in cache:
            pol = _reading_policy(policy, width)
            cache[width] = (pol, multi_degree(rows, pol, cutoff=cutoff)["middle"])
        pol, swings = cache[width]
        base, a = _base(c["pattern"]), c["anchors"]
        jobs = [(k, ALL_POSITIONS.get((base, k)), False) for k in ALL_CORRECTIVE_LEGS.get(c["pattern"], ())
                if k + 1 < len(a)]
        got = forming_correction(c)
        if got:
            jobs.append((got[0], got[1], True))
        for k, position, forming in jobs:
            if position is None or len(out) >= policy.matrix_max_spans:
                continue
            prior = (a[k - 1][1], a[k][1]) if k >= 1 else None
            prior_t = (a[k - 1][0], a[k][0]) if k >= 1 else None
            tc = time_context(c, k, rows, policy)
            ii = _prior_lower_second(c, k) if position == "2" and k >= 1 else None
            if ii is not None:                                   # F6: wave 1's own wave (ii), for wave-2 zigzag rows
                tc = {**(tc or {}), "lesser_second": ii}
            if forming:
                sw = _forming_swings(c, swings, rows, pol, cutoff)
                m = _span(sw, a[k][0], sw[-1].t, position, policy, rows, prior, prior_t, tc, forming=True) if sw else None
            else:
                m = _span(swings, a[k][0], a[k + 1][0], position, policy, rows, prior, prior_t, tc)
            if m is None:
                continue
            m.update(context={"rank": rank + 1, "pattern": c["pattern"], "anchors": [x[1] for x in a],
                              "weight": entry.get("weight")}, leg=k, forming=forming,
                     prior=prior, prior_lower_fourth=_prior_lower_fourth(c, k) if k >= 1 else None)
            rl = {"2": a[0][1], "4": a[1][1] if len(a) > 1 else None, "ZZ_B": a[0][1]}.get(position)
            m["levels"]["rule_level"] = rl
            out.append(m)
    return out


# ---- I1-I3, J2: live state -------------------------------------------------------------------------------------------

def last_price(rows, data: dict) -> dict:
    """I1: the last closed bar's close, or in screenshot mode the header close / last-price label
    (data["ew_screenshot"]["last_price"]); off-screen when the caller says so or the label lies outside the last
    visible bar's range by more than the price tolerance."""
    close = float(rows[-1].close) if rows else None
    shot = data.get("ew_screenshot") or {}
    label = shot.get("last_price")
    if label is None:
        off = bool(shot.get("off_screen"))
        return {"price": close, "source": "last closed bar", "off_screen": off,
                "note": "the latest bars are off-screen - plans WAIT until those bars are read" if off else None}
    tol = float(shot.get("price_tolerance") or 0.0)
    off = shot.get("off_screen")
    if off is None and rows:
        off = not (float(rows[-1].low) - tol <= float(label) <= float(rows[-1].high) + tol)
    return {"price": float(label), "source": "screenshot last-price label", "off_screen": bool(off),
            "note": "the last price lies outside the visible bars - plans WAIT until those bars are read" if off else None}


def live_state(count: dict | None, rows, policy: Policy, data: dict, cutoff, width: int | None) -> dict | None:
    """I1-I3, J2 for the verified primary."""
    if not count or not rows:
        return None
    lp = last_price(rows, data)
    last = lp["price"]
    a = count["anchors"]
    out = {"last": last, "last_source": lp["source"], "off_screen": lp["off_screen"], "note": lp.get("note"),
           "count": {"pattern": count["pattern"], "anchors": [x[1] for x in a]}, "state": None, "zone": None,
           "projections": [], "next_projection": None, "sub_count": None, "plans": [], "from_t": a[-1][0],
           "zone_from_t": None}
    closes = [float(r.close) for r in rows if r.t > a[-1][0]]
    proj = projection_states(count, closes, last)
    out["projections"] = proj
    d_next = -_last_dir(count) if count.get("forming_tail") else _last_dir(count)
    ahead = sorted((p for p in proj if p["state"] == "ACTIVE"), key=lambda p: abs(p["price"] - last))
    out["next_projection"] = ahead[0] if ahead else None
    pol = _reading_policy(policy, width) if width else policy
    tail = count.get("forming_tail") or {}
    leg_start = None                                   # (t, price, direction) of the forming motive leg
    if tail and len(tail.get("prices") or []) == 3 and len(tail.get("times") or []) == 3 and len(a) >= 4:
        # I2: wave 4 forming as a zigzag after 0-1-2-3: A and B read, C forming.
        sub3 = count.get("subdivisions")
        w2 = sub3[1] if isinstance(sub3, list) and len(sub3) > 1 and isinstance(sub3[1], dict) else None
        st = correction_state([x[1] for x in a[:4]], tail["prices"][1], tail["prices"][2], last, policy,
                              prior_lower_fourth=_prior_lower_fourth(count, 3),
                              wave2_character=CHARACTER.get(w2.get("pattern")) if w2 else None,
                              channel_target=_channel_target(rows, (a[3][0], a[3][1]), tail, policy))
        out["state"], out["zone"], out["zone_from_t"] = st, st["zone"], tail["times"][2]
        leg_start = (tail["times"][2], tail["prices"][2], -_last_dir(count))
    else:
        from ew_compose import LEG_ROLES, MOT
        roles = LEG_ROLES.get(_base(count["pattern"]))
        k = len(a) - 2                                     # the last leg, still forming when the count is not complete
        if not count.get("complete") and roles and k < len(roles) and roles[k][0] == MOT:
            leg_start = (a[-2][0], a[-2][1], _last_dir(count))
    if leg_start:
        kind = "HIGH" if leg_start[2] < 0 else "LOW"
        swings = after_anchor(rows, leg_start[0], pol, cutoff=cutoff, anchor_kind=kind)    # the reading's lower degree
        w = int(min(int(x) for x in pol.degree_widths.values()))
        prov = swings[-1].t if swings and swings[-1].idx + w > len(rows) - 1 else None    # no full window after it
        out["sub_count"] = forming_leg(leg_start[0], leg_start[1], leg_start[2], swings, last, policy,
                                       provisional_t=prov)
    out["plans"] = plans(out["state"], out["sub_count"],
                         wait_reason="latest bars off-screen" if lp["off_screen"] else None)
    out["direction_next"] = d_next
    return out


def _channel_target(rows, start: tuple, tail: dict, policy: Policy) -> float | None:
    """Prompt 8 CH-OUT / CH5: the C target of a zigzag whose A and B are read (wave 4 forming as a zigzag): the end-A
    parallel's value at the last closed bar, from the book's zigzag channel (ew_lines); None when an anchor is not on
    the bars."""
    import ew_lines as bl
    bar_of = {r.t: n for n, r in enumerate(rows)}
    ts = [start[0], tail["times"][1], tail["times"][2]]
    if any(t not in bar_of for t in ts):
        return None
    pts = [(bar_of[t], p) for t, p in zip(ts, (start[1], tail["prices"][1], tail["prices"][2]))]
    bars = [{"t": r.t, "high": float(r.high), "low": float(r.low), "close": float(r.close)} for r in rows]
    d = 1 if pts[1][1] > pts[0][1] else -1
    rep = bl.book_lines("zigzag", d, pts, bars, policy)
    return next((t["price"] for t in rep["targets"] if t["name"] == "C channel target"), None)


# ---- N4: calibration -------------------------------------------------------------------------------------------------

def resolve(count: dict | None, rows) -> tuple[bool, int] | None:
    """Has the market resolved this count on the closed bars after its last anchor? (confirmed, bar t) by whichever of
    its confirmation / invalidation a close crossed first; None while neither is crossed."""
    if not count or len(count.get("anchors") or []) < 2:
        return None
    inv = (count.get("invalidation") or {}).get("price")
    conf = (count.get("confirmation") or {}).get("price")
    d = _last_dir(count)
    for r in rows:
        if r.t <= count["anchors"][-1][0]:
            continue
        c = float(r.close)
        if inv is not None and (c - inv) * -d > 0:
            return False, r.t
        if conf is not None and (c - conf) * d > 0:
            return True, r.t
    return None


# ---- the report ------------------------------------------------------------------------------------------------------

def analyze(bars, data: dict | None = None, *, cutoff: int | None = None) -> dict:
    data = data or {}
    policy = Policy.from_data(data)
    rows = _rows(bars)
    rows = [r for r in rows if cutoff is None or r.t <= cutoff]
    upto = rows[-1].t if rows else None
    store = None
    if policy.calibration_store:                                   # N4: the store's guide weights (known at the cutoff)
        from ew_likelihood import Calibration
        store = Calibration(policy.calibration_store)
        policy = replace(policy, guide_weights=store.weights(policy, upto=upto))
    lp = last_price(rows, data)
    rd = run_readings(rows, policy, cutoff=cutoff, last_price=float(rows[-1].close) if rows else None)
    leader = rd["primary"]
    # Prompt 9 F12 (targets as a monitor): a target of the leader gapped through -> the next level; exceeded by more
    # than Policy.target_overshoot x its base -> the cross-check is rerun with the leader falsified once and re-ranked.
    monitor = None
    if leader:
        from ew_engine import count_levels
        from ew_ewp import target_monitor
        t_end = leader["anchors"][-1][0]
        monitor = target_monitor(count_levels(leader, policy, ewp=True), float(leader["anchors"][-1][1]),
                                 [vars(r) for r in rows if r.t > t_end], policy)
        if monitor["state"] == "RECHECK" and rd["pooled"]:
            lead = rd["pooled"][0]
            lead["falsified"].append("EWP-F12 target exceeded")
            lead["penalty"] *= policy.falsified_factor
            lead["raw"] *= policy.falsified_factor
            total = sum(e["raw"] for e in rd["pooled"]) or 1.0
            for e in rd["pooled"]:
                e["weight"] = round(100.0 * e["raw"] / total, 1)
            rd["pooled"].sort(key=lambda e: (-round(e["raw"], 6), -max(e["widths"]), e["count"]["anchors"][0][0]))
            rd["passes"].append({"pass": len(rd["passes"]) + 1, "leader": rd["pooled"][0]["count"]["pattern"],
                                 "leader_weight": rd["pooled"][0]["weight"], "changed": ["EWP-F12 target exceeded"]})
            rd["primary"] = leader = rd["pooled"][0]["count"]
            rd["alternate"] = rd["pooled"][1]["count"] if len(rd["pooled"]) > 1 else None
    # K1 / K2 first: the count everything else is built on must pass every check, else the next one that does.
    table = verify(leader, rows, policy, rd["origin"])
    relabel = None
    if leader and _failed(table):
        for entry in rd["pooled"][1:]:
            c = entry["count"]
            t = verify(c, rows, policy, origin_check(c, [vars(r) for r in rows], policy))
            if not _failed(t):
                relabel = {"from": leader["pattern"], "from_anchors": [x[1] for x in leader["anchors"]],
                           "to": c["pattern"], "to_anchors": [x[1] for x in c["anchors"]],
                           "failed_checks": _failed(table)}
                leader, table = c, t
                break
    entry = next((e for e in rd["pooled"] if e["count"] is leader), None)
    width = _width_of(entry) if entry else None
    pooled = ([entry] + [e for e in rd["pooled"] if e is not entry]) if entry else rd["pooled"]
    spans = matrices(pooled, rows, policy, cutoff) if leader else []
    # The leader's latest completed corrective leg (the matrix the report always showed) and its forming correction.
    lead_spans = [m for m in spans if m["context"]["rank"] == 1]
    done = [m for m in lead_spans if not m["forming"] and m["leg"] in CORRECTIVE_LEGS.get(leader["pattern"], ())]
    matrix = max(done, key=lambda m: m["leg"]) if done else None
    forming = next((m for m in lead_spans if m["forming"]), None)
    scen, events, live_t = None, [], None
    basis = forming if forming and forming["position"] in ("2", "4") else \
        matrix if matrix and matrix["position"] in ("2", "4") else None
    if basis and basis.get("prior"):
        import ew_time as T
        prior, k = basis["prior"], basis["leg"]
        a = leader["anchors"]
        bar_of = {r.t: n for n, r in enumerate(rows)}
        if a[k - 1][0] in bar_of and a[k][0] in bar_of:                # T10: the correction so far, to the last bar
            live_t = T.forming(prior[0], prior[1], float(rows[-1].close), bar_of[a[k - 1][0]], bar_of[a[k][0]],
                               len(rows) - 1, policy)
        basis["time_live"] = live_t
        scen = scenarios(prior[0], prior[1], {"passing": basis["readings"]}, prior_lower_fourth=basis["prior_lower_fourth"],
                         time=live_t, policy=policy)
        got = scenario_events(scen, prior[0], prior[1], [(r.t, float(r.close)) for r in rows if r.t > a[k][0]])
        scen, events = got["scenarios"], got["events"]
        for s in scen:
            s["for"] = f"{'forming ' if basis['forming'] else ''}wave {basis['position']}"
    live = live_state(leader, rows, policy, data, cutoff, width)
    if leader:
        table = verify(leader, rows, policy, origin_check(leader, [vars(r) for r in rows], policy) if relabel
                       else rd["origin"], sub=(live or {}).get("sub_count"))
    status = "VERIFIED" if leader and _verified(table) else "UNVERIFIED"
    calibration = None
    if store is not None:
        for c in (leader, rd["alternate"]):
            got = resolve(c, rows)
            if got is not None:
                store.record({**c, "position": c.get("position") or "top"}, got[0], resolved_t=got[1])
        calibration = store.report(policy, upto=upto)
    return {"readings": rd, "matrix": matrix, "matrices": spans, "forming_matrix": forming, "scenarios": scen,
            "scenario_events": events, "live": live, "verification": table, "relabel": relabel, "status": status,
            "primary": leader, "alternate": rd["alternate"], "last": lp["price"], "calibration": calibration,
            "target_monitor": monitor, "five_position": rd.get("five_position") or {},
            "after_motive": rd.get("after_motive"),
            "time_live": None if not live_t else {**live_t, "position": basis["position"],
                                                  "forming": bool(basis.get("forming")), "last_bar": len(rows) - 1}}


def group_rows(reports: dict) -> list[dict]:
    """S1: one comparison row per instrument from its report: the forming correction (else the latest corrective
    leg) of its primary - position, pattern (the matrix's top reading), depth, character, weight, invalidation."""
    out = []
    for name, rep in reports.items():
        m = rep.get("forming_matrix") or rep.get("matrix")
        top = (m or {}).get("primary") or {}
        p = rep.get("primary") or {}
        out.append({"instrument": name, "position": (m or {}).get("position_label"),
                    "pattern": top.get("form") or p.get("pattern"), "depth": top.get("depth"),
                    "character": top.get("character"), "weight": top.get("weight"),
                    "invalidation": ((m or {}).get("levels") or {}).get("rule_level")
                    or (p.get("invalidation") or {}).get("price"), "direction": p.get("direction")})
    return out


def analyze_group(instruments: dict, policy: Policy | None = None) -> dict:
    """S1 / S2: `instruments` = {name: (bars, data)} analysed in one run; each Policy.instrument_groups group (of the
    names present) gets a side-by-side comparison (ew_live.compare: different character is normal, never a reject;
    direction context only unless Policy.compare_direction_scored)."""
    policy = policy or Policy()
    reports = {name: analyze(bars, data) for name, (bars, data) in instruments.items()}
    comparisons = {}
    for group, names in (policy.instrument_groups or {}).items():
        present = {n: reports[n] for n in names if n in reports}
        if len(present) >= 2:
            comparisons[group] = compare(group_rows(present), policy=policy)
    return {"reports": reports, "comparisons": comparisons}


def _px(x) -> str:
    return "-" if x is None else f"{float(x):,.0f}"


def comparison_section(comparison: dict, group: str | None = None) -> list[str]:
    """S1 / L1: the side-by-side Comparison section of related instruments (ew_live.compare)."""
    out = ["", f"## Comparison (संबंधित instruments{': ' + group if group else ''})",
           "| Instrument | Position | Pattern | Depth | स्वभाव | वजन % | रद्द पातळी |", "|---|---|---|---|---|---|---|"]
    for r in comparison["table"]:
        out.append(f"| {r['instrument']} | {r['position'] or '-'} | {r['pattern'] or '-'} | {r['depth'] or '-'} | "
                   f"{r['character'] or '-'} | {r['weight'] or '-'} | {_px(r['invalidation'])} |")
    out.append(f"\nस्वभाव: {comparison['characters']} · दिशा: {comparison['direction'] or '-'} (फक्त संदर्भ"
               f"{'' if not comparison['direction_scored'] else ', score वर परिणाम चालू'})")
    return out


def wider_section(view: dict) -> list[str]:
    """K-J / L1: the wider view (earlier bars added): both origins and the relabel log of the narrow view's count."""
    n, w = view["narrow"], view["wide"]
    out = ["", "## Wider view (आधीचे bars जोडून)", "| दृश्य | Origin | Primary |", "|---|---|---|"]
    for name, v in (("दिसणारे bars", n), ("आधीच्या bars सह", w)):
        p = v["primary"]
        out.append(f"| {name} | {v['origin'].get('status')} | "
                   f"{p['pattern'] + ' ' + ' · '.join(_px(a[1]) for a in p['anchors']) if p else '-'} |")
    out.append(f"\nOrigin बदलला: {'हो' if view['origin_moved'] else 'नाही'}")
    if view["relabel"]:
        out += ["", "| भाव | आधी | आता |", "|---|---|---|"]
        out += [f"| {_px(r['price'])} | {r['was']} | {r['now']} |" for r in view["relabel"]]
    return out


def marathi_tables(rep: dict, comparison: dict | None = None) -> str:
    """L1: Marathi tables only."""
    rd = rep["readings"]
    out = ["## Readings (वाचने)", "| वाचन | Primary | दिशा | nesting |", "|---|---|---|---|"]
    for r in rd["readings"]:
        p = r["primary"]
        out.append(f"| w{r['width']}{'' if r['merge_equal'] else ' (unmerged)'} | {p['pattern'] if p else '-'} | "
                   f"{'वर' if p and p.get('direction', 0) > 0 else 'खाली' if p else '-'} | {r.get('nesting') or '-'} |")
    out.append(f"\nएकमत: **{ {'AGREED': 'सर्व वाचने सहमत', 'AMBIGUOUS': 'वाचने वेगळी (AMBIGUOUS)'}.get(rd['agreement'], rd['agreement']) }**")
    if rd.get("not_nested"):
        out.append(f"\nमोठ्या वाचनात एक leg म्हणून न बसणारे (स्वीकारले नाहीत): {len(rd['not_nested'])}")
    out += ["", "## Primary / alternates (वजन %)", "| क्रम | Pattern | वजन % | वाचने | कारण |", "|---|---|---|---|---|"]
    for n, e in enumerate(rd["pooled"][:4], 1):
        c = e["count"]
        out.append(f"| {n} | {c['pattern']} {' · '.join(_px(a[1]) for a in c['anchors'])} | {e['weight']} | "
                   f"{len(e['readings'])} | {c.get('why_text', '-')} |")
    if rep.get("relabel"):
        r = rep["relabel"]
        out.append(f"\nRelabel: {r['from']} → {r['to']} (अपयशी तपासणी: {', '.join(r['failed_checks'])})")
    for role, f in (rep.get("five_position") or {}).items():
        out.append(f"\nEWP-C0 ({role}): five = {f['role']} · trend call {f['trend_call']} · correction complete "
                   f"{f['correction_complete']}")
        if (f.get("phase") or {}).get("note"):
            out.append(f"- {f['phase']['note']}")
    am = rep.get("after_motive")
    if am:
        out.append(f"\nEWP-C0 (motive नंतर): {am['motive']['pattern']} {_px(am['motive']['prices'][0])} → "
                   f"{_px(am['motive']['prices'][-1])}; five {_px(am['five']['prices'][0])} → "
                   f"{_px(am['five']['prices'][-1])} = **{am['five']['label']}**; three "
                   f"{_px(am['three']['prices'][0])} → {_px(am['three']['prices'][-1])} = **{am['three']['label']}** · "
                   f"correction complete {am['correction_complete']}")
    mon = rep.get("target_monitor") or {}
    if mon.get("state") in ("GAPPED", "RECHECK"):
        nxt = mon.get("next") or {}
        out.append(f"\nF12 targets: {mon['state']}" + (f" · पुढचे {nxt.get('name')} {_px(nxt.get('price'))}" if nxt else ""))
    m = rep.get("matrix")
    if m:
        out += ["", f"## Reading matrix (correction, position {m['position']})",
                "| Form | Legs | निकाल | वजन % | Character | PR | TR | वेळ-स्वभाव | कारण |",
                "|---|---|---|---|---|---|---|---|---|"]
        for r in m["readings"][:6]:
            t = r.get("time") or {}
            out.append(f"| {r['form']} | {r['parts']} | {r['result']} | {r['weight']} | {r['character']} | "
                       f"{t.get('pr', r['depth'])} | {t.get('tr', '-')} | {t.get('character', '-')} | "
                       f"{r.get('why_text', '-')} |")
        rejected = [r for r in m["rows"] if r["result"] == "FAIL"]
        ids = sorted({i.split(' ')[0] for r in rejected for i in r["failed_ids"]})
        out.append(f"\nनाकारलेली रूपे: {len(rejected)} (नियम: {', '.join(ids) or '-'})")
        lv = m.get("levels") or {}
        out.append(f"\nनियम पातळी {_px(lv.get('rule_level'))} · पूर्ण-correction रद्द {_px(lv.get('void_beyond'))} पलीकडे · "
                   f"पुष्टी {', '.join(_px(x) for x in lv.get('confirm_beyond', []))} पलीकडे")
    if rep.get("matrices"):
        out += ["", "## सर्व correction spans (matrix)", "| Context | Position | Span | Top form | वजन % | नाकारलेली |",
                "|---|---|---|---|---|---|"]
        for s in rep["matrices"]:
            top = s.get("primary") or {}
            out.append(f"| {s['context']['rank']}. {s['context']['pattern']} | {s['position_label']}"
                       f"{' (forming)' if s['forming'] else ''} | {_px(s['span_prices'][0])}-{_px(s['span_prices'][1])} | "
                       f"{top.get('form', '-')} | {top.get('weight', '-')} | "
                       f"{sum(1 for r in s['rows'] if r['result'] == 'FAIL')} |")
    if rep.get("scenarios"):
        out += ["", f"## Scenarios (दोन्ही स्वभाव, {rep['scenarios'][0].get('for', '')})",
                "| स्वभाव | वजन % | पुष्टी | रद्द | स्थिती | वेळ windows (bar) |", "|---|---|---|---|---|---|"]
        for s in rep["scenarios"]:
            tw = ", ".join(f"{w['ratio']:g}: {w['bar']:g}±{w['half']:g}" for w in (s.get("time_windows") or [])[:3]) or "-"
            out.append(f"| {s['character']} | {s['weight']} | {s['confirms']} | {s['void']} | {s.get('state', 'OPEN')} | {tw} |")
        for e in rep.get("scenario_events") or []:
            out.append(f"- घटना: {e['scenario']} {e['event']} ({_px(e['level'])}, close {_px(e['close'])})")
    if comparison:
        out += comparison_section(comparison)
    lv = rep.get("live")
    if lv:
        out += ["", "## Live state (सद्य स्थिती)", "| बाब | मूल्य |", "|---|---|",
                f"| शेवटचा भाव | {_px(lv['last'])} ({lv['last_source']}) |"]
        if lv.get("off_screen"):
            out.append("| सूचना | शेवटचा भाव दिसणाऱ्या bars बाहेर - ते bars वाचेपर्यंत सर्व plans WAIT |")
        z = lv.get("zone") or {}
        if z.get("low") is not None:
            out.append(f"| Target zone | {_px(z['low'])}-{_px(z['high'])} ({', '.join(z.get('members', []))}) |")
        st = lv.get("state") or {}
        for w in st.get("wave5") or []:
            out.append(f"| Wave 5: {w['name']} | {_px(w['low'])}-{_px(w['high'])}{' · ' + w['tag'] if w.get('tag') else ''} |")
        stale = [p["name"] for p in lv.get("projections") or [] if p["state"] == "STALE"]
        if stale:
            out.append(f"| STALE projections | {', '.join(stale[:6])} |")
        if lv.get("next_projection"):
            out.append(f"| पुढचे projection | {lv['next_projection']['name']} {_px(lv['next_projection']['price'])} |")
        sub = lv.get("sub_count")
        if sub:
            out.append(f"| Sub-count | {' '.join(f'{lab} {_px(p)}' for _, p, lab in sub['labels'])} · नियम {sub['rules']}"
                       f"{' (' + ', '.join(sub['failed_ids']) + ')' if sub.get('failed_ids') else ''} |")
            out.append(f"| Sub-wave 4 zone | {_px(sub['sub4_zone']['low'])}-{_px(sub['sub4_zone']['high'])} · नियम पातळी "
                       f"{_px(sub['rule_level'])} · sub-wave 5 {_px(sub['sub5_projection']['low'])}-"
                       f"{_px(sub['sub5_projection']['high'])} |")
        if lv.get("plans"):
            out += ["", "## Plans (दोन degrees, फक्त analysis)", "| Degree | Plan | स्थिती | Zone | Invalidation | Structure |",
                    "|---|---|---|---|---|---|"]
            for p in lv["plans"]:
                out.append(f"| {p['degree']} | {p['plan']} | {p['state']} | {_px(p['zone']['low'])}-{_px(p['zone']['high'])} | "
                           f"{_px(p['invalidation'])} | {p['structure']} |")
    out += time_table(rep)
    out += ["", "## Verification (स्व-तपासणी)", "| तपासणी | निकाल | तपशील |", "|---|---|---|"]
    for r in rep["verification"]:
        out.append(f"| {r['check']} | {r['result']} | {r['detail']} |")
    if rep.get("calibration"):
        out += ["", "## Calibration (मोजलेला hit-rate)", "| Pattern | Position | Cases | Hit-rate |", "|---|---|---|---|"]
        for r in rep["calibration"]:
            out.append(f"| {r['pattern']} | {r['position']} | {r['cases']} | {r['hit_rate'] if r['hit_rate'] is not None else '-'} |")
    out += ["", f"स्थिती: **{rep['status']}** · शेवटचा भाव {_px(rep.get('last'))}",
            "", "**डेटा काय दाखवत नाही:** लहान degree चे आतील swings न दिसल्यास ते UNVERIFIED; उद्याची दिशा नाही; "
            "SL / lots / exits तुमच्या settings मधून."]
    return "\n".join(out)


def time_table(rep: dict) -> list[str]:
    """Prompt 7 L1 / T5-T10: the time analysis in Marathi tables (bar counts only, no dates): the primary's corrections
    with PR and TR side by side, velocity and the APPROXIMATE flag, the forming correction live, the alternate time
    projections, degree breaks with their relabel attempt and the book's bar-count projections."""
    t = (rep.get("primary") or {}).get("time") or {}
    live = rep.get("time_live")
    if not t and not live:
        return []
    out = ["", "## वेळ विश्लेषण (bars, फक्त guide)", "| Correction | PR | TR | Bars (correction / wave) | स्वभाव | वेग ratio |",
           "|---|---|---|---|---|---|"]
    for key, name in (("wave2", "wave 2"), ("wave4", "wave 4"), ("B", "B"), ("correction", "संपूर्ण correction")):
        r = t.get(key)
        if not r or r.get("pr") is None:
            continue
        v = (r.get("velocity") or {}).get("ratio")
        out.append(f"| {name}{' (APPROXIMATE)' if r.get('approximate') else ''} | {r['pr']:.2f} | "
                   f"{'-' if r.get('tr') is None else format(r['tr'], '.2f')} | {r.get('bars_correction')} / "
                   f"{r.get('bars_wave')} | {r.get('character') or '-'} | {'-' if v is None else v} |")
    if live:
        nw = live.get("next_window") or {}
        ahead = f"{nw['ratio']:g} → bar {nw['bar']:g} ±{nw['half']:g} ({nw['bar'] - live['last_bar']:+g} bars)" if nw else "-"
        out += ["", "| चालू correction (live) | मूल्य |", "|---|---|",
                f"| Position | wave {live['position']}{' (forming)' if live.get('forming') else ''} |",
                f"| Bars elapsed | {live.get('bars_elapsed')} |",
                f"| PR / TR | {live.get('pr')} / {live.get('tr')} |",
                f"| स्वभाव | {live.get('character') or '-'} |",
                f"| पुढचा time window | {ahead} |"]
        if live.get("scenario_note"):
            out.append(f"| Scenario | {live['scenario_note']} |")
    atp = t.get("atp") or []
    if atp:
        out += ["", "| ATP: leg vs leg | bars ratio | किंमत ratio | windows (bar) | overbalanced |", "|---|---|---|---|---|"]
        for r in atp:
            ws = ", ".join(f"{w['ratio']:g}: {w['bar']:g}" for w in r.get("windows") or []) or "-"
            ob = "-" if "overbalanced" not in r else ("हो" if r["overbalanced"] else "नाही")
            out.append(f"| {r['leg']} vs {r['previous']} | {r['time_ratio']} | {r['price_ratio']} | {ws} | {ob} |")
    for br, rl in zip(t.get("degree_breaks") or [], t.get("degree_relabel") or [{}] * len(t.get("degree_breaks") or [])):
        out.append(f"\nDegree break: legs {br['legs'][0]}-{br['legs'][1]} ({br['bars'][0]} / {br['bars'][1]} bars) → "
                   f"{rl.get('note', '-')}")
    if t.get("wave5_projection"):
        out.append("\nWave 5 bar-count (पुस्तक 4.8, माहितीसाठी): " + ", ".join(
            f"{w['ratio']:g} → bar {w['bar']:g}" for w in t["wave5_projection"]))
    if t.get("apex"):
        ap = t["apex"]
        out.append(f"\nTriangle apex (F8, time window): bar {ap['bar']:g} ±{ap['half']:g}")
    if t.get("diagonal_reversal"):
        dr = t["diagonal_reversal"]
        out.append(f"\nEnding diagonal नंतर reversal (पुस्तक): bar {dr['bar_low']:g}-{dr['bar_high']:g}")
    return out
