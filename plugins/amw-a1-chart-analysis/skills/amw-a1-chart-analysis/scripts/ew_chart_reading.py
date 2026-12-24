"""Owner G0 round 1 (5 Dec): the ONE chart reading per timeframe, built from the prompt 12 X2 top-down reading.

What the chart draws and the summary line say come only from here (never from another timeframe's reading):

R1 Degrees, largest first (prompt 12 X2): the largest completed structure of the whole visible series is labelled first
   (degree 0); what follows it (the current count, degree 0) continues it; the forming leg's sub-count (degree 1) is
   labelled only inside its parent - the current count's last, still-forming leg. No smaller-degree label stands without
   its parent: after a COMPLETE current count the new leg's parent has no label yet, so no degree-1 label is drawn.
R2 Primary = the highest-weight reading of the current position (ew_topdown._wkey, prompt 6 N4 weights); within
   Policy.alternate_margin weight points of the next one -> AMBIGUOUS with the deciding level (X3.2).
R3 Consistency check on every answer, else AMBIGUOUS (reasons listed):
   inval_side      - the invalidation level is on the same side of the last price as a next level;
   trend_mismatch  - the trend word differs from the side the invalidation implies, or the current wave contradicts its
                     role (a C / 3 / 5 / Y moving toward its own invalidation, a 2 / 4 / B / X moving away from it).
                     The trend word is derived from the current wave and its invalidation: a wave moving away from the
                     invalidation carries the trend; one moving toward it is a correction and the trend is the other way;
   target_passed   - a next level lies behind the extreme the current wave has already reached;
   no_invalidation - the reading has no invalidation level.
R4 Flat guide (prompt 6 H4): a flat's B % of A is reported (the weight cut is in ew_likelihood.raw_weight).
R5 Complete or extending: when the LAST wave of the current count (C, 5, Y, Z, E) has gone beyond the end of the previous
   wave in its direction, it can be complete or still extending - both readings are kept: AMBIGUOUS with reason
   complete_or_extending and the deciding level = the wave's extreme so far (beyond it: extending).
R6 Combination legs (owner G0 round 2, "Default yes"): in a W-X-Y(-X-Z) count, a Y that has not gone beyond W's end (or a
   Z beyond Y's) in the count's direction is not a clear combination - AMBIGUOUS with reason y_not_beyond_w (weight and
   count unchanged; nothing is discarded).
R7 Owner G0 round 4 fix 1 - Q1 trend from the larger structure, never from the current wave: a motive working count
   gives its own direction; a corrective one (zigzag family, flat, triangle, double / triple three) gives the direction
   of the trend it corrects (the opposite), or "range" when the larger structure is also corrective. The count's own
   expected next move (`trend` below) still drives the invalidation, the next levels and the R3 checks.
R8 Owner G0 round 4 fix 2: the largest structure is resolved first (ew_topdown.legs_clean ranks a count whose legs all
   hold their inner counts first within the same span). When it still has a leg without its inner count, it is not
   drawn and not used as the larger structure: `unresolved` names the form and each such leg with why, and the count that
   follows it is the working count with its own verification.
R9 Owner G0 round 4 fix 3: a pattern is drawn with every leg label or not at all (labels are kept / dropped per pattern).
R10 Owner G0 round 5 fix 1 - the trade side: when Q1 is opposite to the current wave of a corrective count, the panel's
   invalidation is the Q1-side plan's - the correction's end (beyond it the correction is extending) - on the other
   side of price from the plan's next levels; the count's own invalidation stays as `count_invalidation` (Details). The
   R3 checks run on these panel values (failure -> AMBIGUOUS with the reason).
R11 Owner G0 round 5 fix 2: the move from the correction's end is counted (ew_topdown.after_count: M3 rules,
   subdivisions, guides, weights), top-down - the first timeframe whose readings give a judged count of 3+ legs, else
   the bare legs - and stated as `new_move` (the forming wave, each leg's PR / TR). "Complete or extending" stays with
   its deciding level.
R12 Owner G0 round 5 fix 3: next levels for the Q1-side plan (plan_levels): the new move's book projections, the whole
   correction's retracements, previous structure extremes; "none" / "passed" says why there is none.
R13 Owner G0 round 6 fixes 1, 3: the new-move count passes every rule of the main count (M3 rules incl. R-D3 diagonal
   lengths, leg subdivisions first); a new trend starts with an impulse or a leading diagonal - any other form of the
   new move (a corrective one, an ending diagonal) is counter-trend evidence (AMBIGUOUS "new_move_corrective", deciding level = the correction's end); fewer than three
   legs: "new_move_unreadable" (stated, Q1 kept).
R14 Owner G0 round 6 fix 2: the new move's pivots are drawn on every chart that holds them whole (move_points).
R15 Owner G0 round 7 F1: W-X-Y(-X-Z) only when W and Y (Z) each subdivide into a corrective three (ew_rules
   "components_subdivide"); a degree-1 pattern only as its parent wave's own form, never on another degree-0 pivot
   (nests).
R16 Owner G0 round 7 F2: every timeframe's count is re-read against the smallest timeframe's closed bars after its own
   last closed bar; a correction is complete at its extreme once price is beyond the previous wave's end (inside a
   count) or a close is beyond the correction's start (a whole correction); the next wave runs, Invalid = its start.
R17 Owner G0 round 7 F3: after a completed correction against Q1, or with price in the area, the plan: area, the
   commitment candle's condition, Next, Invalid (plan_of).
R18 Owner G0 round 7 F4: Q1 = the larger EW structure AND the higher timeframe's price structure; differ -> AMBIGUOUS
   with both and the deciding level (combined_q1); owner Q112 answer: the plan stays on the EW side with that note.
R19 AMW-PARITY (owner decisions PAR-D2 / D3 / D4, Policy.prompt_plan): Q1 is always a direction when a count exists
   (ew_plan.decided_q1: a correction inside a correction takes the trend the larger one corrects - never "range");
   the plan of record is ew_plan.plan - area from independent measurements, FRESH + STRONG zones, one REZ, the
   weakening correction, the commitment candle on the trigger timeframe, READY / WAIT / NO_TRADE - attached to every
   chart of the one count as `plan` (its Q4 words in `commitment`). readings() is the ONE function whose structured
   output holds the whole read (count, areas, plan, READY / WAIT, invalidation and deciding levels).
Next levels (Q6, the next leg): for a forming wave that carries the trend, its own book projections (ew_engine.count_levels
on the anchors before it) not yet reached; for a forming correction (2, 4, B, X), the projections of the leg after it with
the correction's extreme as its provisional end; nearest first, at most two; after a complete count, Policy.prior_retracements of the whole count
not yet reached by the reaction. Closed bars only; no clock logic; analysis only (never a setup, an order or a rule).
"""
from __future__ import annotations

LAST_LEG = {"C", "5", "Y", "Z", "E"}
MOTIVE_ROLE = {"1", "3", "5", "A", "C", "W", "Y", "Z"}      # a wave that carries its count's direction
CORRECTIVE_ROLE = {"2", "4", "B", "X"}                      # a wave that corrects inside its count
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v"}
MAX_LABELS = 12


def minor(label: str) -> str:
    """Degree-1 notation: (a) (b) (c), (i)..(v), (w) (x) (y)."""
    return f"({ROMAN.get(label, label.lower())})"


def _f(r, k):
    return float(r[k] if isinstance(r, dict) else getattr(r, k))


def _t(r):
    return int(r["t"] if isinstance(r, dict) else r.t)


def _labels(count: dict | None, degree: int, *, forming: bool) -> list[dict]:
    from ew_readings import _label_set
    if not count:
        return []
    names = _label_set(count["pattern"])
    out = []
    for k, a in enumerate(count["anchors"]):
        if k == 0:
            continue                                    # the origin is the end of the wave before (labelled there)
        name = names[k] if k < len(names) else str(k)
        text = name if degree == 0 else minor(name)
        if forming and k == len(count["anchors"]) - 1:
            text += "?"
        out.append({"t": int(a[0]), "price": float(a[1]), "label": text, "degree": degree})
    return out


def leg_problems(count: dict | None, *, forming: bool) -> list[tuple[str, int]]:
    """Owner G0 round 2b fix 3 (prompt 12 root cause 6): every drawn leg must hold its required inner count (5 or 3, the
    form's book subdivision, ew_topdown.SUBDIVISION) on the same or a smaller reading. ("unchecked", k): leg k+1 was
    never resolved into waves (a straight line over an unread range, or a single swing); ("subdivision", k): it reads
    the wrong number of waves. A forming last leg is still building its inner count and is not judged."""
    from ew_topdown import SUBDIVISION
    if not count:
        return []
    name = count["pattern"]
    form = SUBDIVISION.get("impulse" if name in ("extended_1", "extended_3", "extended_5", "truncated") else name)
    subs = count.get("subdivisions") if isinstance(count.get("subdivisions"), list) else []
    legs = len(count["anchors"]) - 1 - (1 if forming else 0)
    out = []
    for k in range(max(0, legs)):
        got = subs[k] if k < len(subs) else None
        waves = got.get("waves") if isinstance(got, dict) else None
        if waves not in (3, 5):
            out.append(("unchecked", k))
        elif form and k < len(form) and waves not in form[k]:
            out.append(("subdivision", k))
    return out


def typical_range(rows: list) -> float:
    """The instrument's typical bar range on this timeframe: the median high - low of the bars read."""
    r = sorted(_f(x, "high") - _f(x, "low") for x in rows)
    return r[len(r) // 2] if r else 0.0


def action_area(trend: int | None, last: float, leg: tuple[float, float] | None, swings: list, policy) -> dict | None:
    """Owner G0 round 4 fix 5 (round 2b fix 4; order 16 item 12): the action area on the Q1 trend side only - below the
    last price in an up trend, above it in a down trend, not beyond the start of the latest leg in the trend direction -
    from at least two independent measurements: (1) the nearest book retracement level of that leg
    (Policy.prior_retracements) and (2) the nearest prior swing level (a key high / low). The band's edges are the lowest
    and the highest member; no agreement tolerance, no minimum width. None in a range, or when a measurement is missing
    there (no area is shown)."""
    if not trend or leg is None:
        return None
    s, e = leg
    lo_side, hi_side = (s, last) if trend > 0 else (last, s)
    if not lo_side < hi_side:
        return None

    def inside(x):
        return lo_side < x < hi_side
    fibs = [x for x in (e - (e - s) * float(r) for r in policy.prior_retracements) if inside(x)]
    lv = [float(w.price) for w in swings if inside(float(w.price))]
    if not fibs or not lv:
        return None
    members = [min(fibs, key=lambda x: abs(x - last)), min(lv, key=lambda x: abs(x - last))]
    low, high = min(members), max(members)
    if not high > low:
        return None
    return {"side": "demand" if trend > 0 else "supply", "low": round(low, 2), "high": round(high, 2),
            "measures": ["retracement", "swing"]}


EXTREME_EPS = 0.006                                        # price equality at the paise (as ew_selfreview.EPS)


def off_extreme(count: dict | None, rows: list) -> int | None:
    """ENG-COUNT R2 (owner 22 Dec; prompt v2.9 section 9 / N6, the orthodox end): the index k of the first anchor that
    is NOT on the most extreme bar of its leg, else None. Anchor k ends the leg from anchor k-1; it must hold the
    highest high (a peak) / lowest low (a trough) of every bar after anchor k-1 up to anchor k+1 - a more extreme bar
    there means the leg ended at that bar and the rest belongs to the next wave(s), so this label set is not a count of
    those bars. The last anchor of a still-forming count is checked up to the last closed bar (the forming wave's
    extreme so far); the last anchor of a complete count is left to its following count (a later wave of a larger
    degree may pass it). `rows`: this timeframe's closed bars ({t, high, low} or objects)."""
    if not count or len(count.get("anchors") or []) < 2 or not rows:
        return None
    a = [(int(x[0]), float(x[1])) for x in count["anchors"]]
    forming = not count.get("complete")
    for k in range(1, len(a)):
        if k == len(a) - 1 and not forming:
            break
        peak = a[k][1] > a[k - 1][1]
        hi = a[k + 1][0] if k + 1 < len(a) else None
        for r in rows:
            t = _t(r)
            if t <= a[k - 1][0] or (hi is not None and t > hi):
                continue
            if (peak and _f(r, "high") > a[k][1] + EXTREME_EPS) or (not peak and _f(r, "low") < a[k][1] - EXTREME_EPS):
                return k
    return None


def orthodox_only(td: dict, rows: list) -> dict:
    """ENG-COUNT R2: the ranked pool and the following count without the counts whose labels are off their leg's
    extreme (off_extreme) - such a count is not drawn, weighed or used for Q1 / area / plan; the next of the engine's
    own ranked list is. Returns `td` changed in place, with `_off_extreme` naming what was left out ({pattern, anchors,
    k}); an off largest structure is named there too but kept as the frame of reference."""
    gone = []
    pool = []
    for c in td.get("_pool") or []:
        k = off_extreme(c, rows) if c else None
        if k is None:
            pool.append(c)
        else:
            gone.append({"pattern": c.get("pattern"), "anchors": [(int(x[0]), float(x[1])) for x in c["anchors"]], "k": k})
    td["_pool"] = pool
    c = td.get("_following")
    k = off_extreme(c, rows) if c else None
    if k is not None:
        gone.append({"pattern": c.get("pattern"), "anchors": [(int(x[0]), float(x[1])) for x in c["anchors"]], "k": k})
        td["_following"] = None
    # the largest structure stays the frame of reference (its swings, the context, the price structure); it is drawn
    # only when no orthodox count is left (current_of), where the self-review R2 moves an off label to its extreme
    c = td.get("_largest")
    k = off_extreme(c, rows) if c else None
    if k is not None:
        gone.append({"pattern": c.get("pattern"), "anchors": [(int(x[0]), float(x[1])) for x in c["anchors"]], "k": k})
    td["_off_extreme"] = gone
    return td


# ENG-COUNT R3: the prompt's rule ids (v2.9 section 4) for the rule keys of ew_rules (motive and diagonal)
PROMPT_RULE = {"motive": {"wave_2_origin": "R-I1", "wave_3_not_shortest": "R-I2", "wave_3_not_shortest_pct": "R-I2",
                          "wave_4_territory": "R-I3", "wave_3_progress": "R-I4", "wave_4_vs_wave_3": "R-I5",
                          "subdivisions": "R-I6", "subdivision_forms": "R-I6", "wave_5_progress": "R-I7"},
               "diagonal": {"subdivisions": "R-D1", "wave_position": "R-D1", "diagonal_lengths": "R-D3",
                            "diagonal_geometry": "R-D3", "wave_2_origin": "R-D4 (R-I1)",
                            "wave_3_not_shortest": "R-D4 (R-I2)", "wave_3_not_shortest_pct": "R-D4 (R-I2)",
                            "wave_3_progress": "R-D4 (R-I4)", "wave_4_vs_wave_3": "R-D4 (R-I5)"}}
FORM_WORDS = {"leading": "leading diagonal", "ending": "ending diagonal", "impulse": "impulse",
              "extended_1": "impulse", "extended_3": "impulse", "extended_5": "impulse", "truncated": "impulse"}


def count_check(count: dict | None, policy) -> dict | None:
    """ENG-COUNT R1 / R3 (owner 22 Dec): the rule check of the count that is DRAWN, in the prompt's rule ids - the
    forming last wave judged as ew_selfreview.rule_failures does (a rule broken now and still broken once the wave goes
    further is broken). For a motive count: {form, kind (contracting / expanding for a diagonal), overlap (wave 4 in
    wave-1 territory), result ("kept" / "rejected"), failed [ids], unverified [ids], text} - e.g. "leading diagonal,
    expanding: kept (R-D2 overlap allowed; R-D3 3 > 1, 4 > 2; R-D1 legs not verified)". None for a corrective count
    (no overlap question) or a count with too few anchors. Information only: the count, Q1, area and plan are not
    changed here (a rule FAIL is removed by the self-review R1 before this is read)."""
    from ew_rules import DIAGONAL, FAIL, INSUFFICIENT, MOTIVE, PENDING, validate_count
    if not count or count.get("pattern") not in MOTIVE | DIAGONAL or len(count.get("anchors") or []) < 3:
        return None
    pattern = count["pattern"]
    a = [(int(x[0]), float(x[1])) for x in count["anchors"]]
    d = 1 if a[1][1] > a[0][1] else -1
    complete = bool(count.get("complete"))
    keep = {"subdivisions": count.get("subdivisions"), "position": count.get("position")}

    def judged(points):
        c = {"pattern": pattern, "direction": d, "anchors": [(t, p, t) for t, p in points], **keep}
        return validate_count(c, policy, complete=complete)["rules"]
    now = judged(a)
    if not complete and len(a) >= 2:
        leg = 1 if a[-1][1] > a[-2][1] else -1
        span = max(p for _, p in a) - min(p for _, p in a)
        later = judged(a[:-1] + [(a[-1][0], a[-1][1] + leg * span)])
        failed_keys = [k for k, v in now.items() if v == FAIL and later.get(k) == FAIL]
    else:
        failed_keys = [k for k, v in now.items() if v == FAIL]
    family = "diagonal" if pattern in DIAGONAL else "motive"
    ids = PROMPT_RULE[family]
    failed = list(dict.fromkeys(ids[k] for k in failed_keys if k in ids))
    unverified = list(dict.fromkeys(ids[k] for k, v in now.items() if k in ids and v in (INSUFFICIENT, PENDING)
                                    and k in ("subdivisions", "subdivision_forms", "wave_position")))
    p = [d * (v - a[0][1]) for _, v in a]
    L = [abs(y - x) for x, y in zip(p, p[1:])]
    overlap = len(p) >= 5 and p[4] <= p[1]
    kind = None
    if family == "diagonal" and len(L) >= 3:
        if L[2] < L[0] and (len(L) < 4 or L[3] < L[1]):
            kind = "contracting"
        elif L[2] > L[0] and (len(L) < 4 or L[3] > L[1]):
            kind = "expanding"
    result = "rejected" if failed else "kept"
    parts = []
    if family == "diagonal":
        if overlap:
            parts.append("R-D2 overlap allowed")
        if kind == "contracting":
            parts.append("R-D3 3 < 1" + (", 4 < 2" if len(L) >= 4 else ""))
        elif kind == "expanding":
            parts.append("R-D3 3 > 1" + (", 4 > 2" if len(L) >= 4 else ""))
    elif overlap:
        parts.append("R-I3 wave 4 in wave-1 territory")
    parts += [f"{x} broken" for x in failed if not (x == "R-I3" and overlap)]
    parts += [f"{x} legs not verified" for x in unverified]
    name = FORM_WORDS.get(pattern, pattern) + (f", {kind}" if kind else "")
    text = f"{name}: {result}" + (f" ({'; '.join(parts)})" if parts else "")
    return {"form": FORM_WORDS.get(pattern, pattern), "kind": kind, "overlap": overlap, "result": result,
            "failed": failed, "unverified": unverified, "text": text}


REASON_WORDS = {"leg_unchecked": "a leg's inner waves could not be read", "leg_subdivision": "a leg reads the wrong number of waves",
                "largest_unresolved": "the largest structure has a leg that could not be read",
                "origin_not_visible": "the count's start is not on the chart", "margin": "two counts weigh about the same",
                "trend_disagree": "the wave count and the price structure differ"}


def count_line(r: dict, check: dict | None, removed: list[str], tf: str | None = None) -> str:
    """ENG-COUNT R1 / R4: the one plain "Count:" line of a timeframe's reading - the drawn count's check (R3) and, when
    the reading is UNVERIFIED or has no count, why; `removed`: the counts the rules took out ("<form> <rule>")."""
    if not r.get("labels") and not check:
        why = "; ".join(removed) if removed else "no count could be verified on these bars"
        return f"Count: UNVERIFIED - {why}"
    head = f"Count: {check['text']}" if check else "Count: " + form_words((r.get("wave") or {}).get("pattern"))
    if r.get("status") == "UNVERIFIED":
        why = [REASON_WORDS[x] for x in r.get("reasons") or [] if x in REASON_WORDS and x not in ("margin", "trend_disagree")]
        if why and not (check and check.get("unverified")):
            head += " - UNVERIFIED: " + "; ".join(dict.fromkeys(why))
        elif check and check.get("unverified"):
            head += " - UNVERIFIED"
    if removed:
        head += " · removed: " + "; ".join(removed)
    sub = r.get("sub_count")
    if sub:
        head += f" · forming wave: {form_words(sub.get('pattern')) if sub.get('pattern') else 'legs'} " \
                f"{' '.join(x.split(' ', 1)[0] for x in sub.get('legs') or [])}" + \
                ("" if sub.get("timeframe") in (None, tf) else f" (from {sub['timeframe']})") + \
                (f", alternate {form_words(sub['alternate'])}" if sub.get("alternate") else "")
    elif r.get("sub_note"):
        head += f" · forming wave: UNVERIFIED - {r['sub_note']}"
    return head


def clean_first(pool: list) -> list:
    """Owner G0 round 2b fix 3: a count may be drawn only when its legs hold their inner counts - the counts that pass
    come first (the highest weight among them is the primary, owner G0 round 1); the rest keep their order after them."""
    ok = [c for c in pool if c and not leg_problems(c, forming=not c.get("complete"))]
    return ok + [c for c in pool if not any(c is x for x in ok)]


def _b_pct(count: dict | None) -> float | None:
    if not count or "flat" not in str(count.get("pattern")) or len(count.get("anchors") or []) < 3:
        return None
    p = [float(a[1]) for a in count["anchors"]]
    return round(100.0 * abs(p[2] - p[1]) / abs(p[1] - p[0]), 1) if p[1] != p[0] else None


def _extreme_at(rows: list, after_t: int, d: int) -> tuple[float, int] | None:
    """(price, bar time) of the most extreme high (d > 0) / low after `after_t`; ties keep the earliest bar."""
    seg = [r for r in rows if _t(r) > after_t]
    if not seg:
        return None
    key = "high" if d > 0 else "low"
    best = max(seg, key=lambda r: (d * _f(r, key), -_t(r)))
    return _f(best, key), _t(best)


def _extreme(rows: list, after_t: int, d: int) -> float | None:
    got = _extreme_at(rows, after_t, d)
    return None if got is None else got[0]


def _ahead(levels: list[float], start: float, extreme: float, d: int) -> tuple[list[float], list[float]]:
    """(levels not yet reached beyond the extreme, nearest first; levels already passed)."""
    lv = sorted({round(x, 2) for x in levels if d * (x - start) > 0}, key=lambda x: d * x)
    return [x for x in lv if d * (x - extreme) > 0], [x for x in lv if d * (x - extreme) <= 0]


def checks(trend: int | None, inval: float | None, nxt: list[float], last: float, extreme: float | None) -> list[str]:
    """R3: the reasons the answer is not consistent (empty = consistent)."""
    out = []
    if inval is None:
        out.append("no_invalidation")
    else:
        if any((inval - last) * (x - last) >= 0 for x in nxt):
            out.append("inval_side")
        if trend is not None and (1 if inval < last else -1) != trend:
            out.append("trend_mismatch")
    if trend is not None and extreme is not None and any(trend * (x - extreme) <= 0 for x in nxt):
        out.append("target_passed")
    return out


def _combination(names, p: list[float]) -> list[str]:
    """R6: a Y (Z) that has not gone beyond W's (Y's) end in the count's direction."""
    if len(p) < 4 or "W" not in names[:2]:
        return []
    d = 1 if p[1] > p[0] else -1
    for i in range(3, len(p), 2):
        if i < len(names) and names[i] in ("Y", "Z") and d * (p[i] - p[i - 2]) <= 0:
            return ["y_not_beyond_w"]
    return []


def _family(pattern: str | None) -> str:
    from ew_patterns import CORRECTIVE
    name = str(pattern or "")
    return "corrective" if name in CORRECTIVE or any(k in name for k in ("flat", "triangle", "zigzag", "three")) else "motive"


def _direction(count: dict | None) -> int:
    a = (count or {}).get("anchors") or []
    return 0 if len(a) < 2 else (1 if float(a[1][1]) > float(a[0][1]) else -1)


def q1_trend(working: dict | None, larger: dict | None) -> int:
    """R7: 1 up, -1 down, 0 range - from the working count and its (resolved) larger structure."""
    d = _direction(working)
    if not d:
        return 0
    if _family((working or {}).get("pattern")) == "motive":
        return d
    if larger is not None and _family(larger.get("pattern")) == "corrective":
        return 0
    return -d


def unresolved_legs(count: dict | None) -> list[str]:
    """R8: each leg of `count` without its book inner count, in plain words ("Leg B: 5 waves, needs 3")."""
    from ew_readings import _label_set
    from ew_topdown import SUBDIVISION
    if not count:
        return []
    names = _label_set(count["pattern"])
    name = count["pattern"]
    form = SUBDIVISION.get("impulse" if name in ("extended_1", "extended_3", "extended_5", "truncated") else name)
    subs = count.get("subdivisions") if isinstance(count.get("subdivisions"), list) else []
    out = []
    for kind, k in leg_problems(count, forming=not count.get("complete")):
        leg = names[k + 1] if k + 1 < len(names) else str(k + 1)
        if kind == "unchecked":
            out.append(f"Leg {leg}: inner waves not readable as 3 or 5")
        else:
            got = subs[k].get("waves") if k < len(subs) and isinstance(subs[k], dict) else None
            need = " or ".join(str(x) for x in form[k]) if form and k < len(form) else "3 or 5"
            out.append(f"Leg {leg}: {got} waves, needs {need}")
    return out


def trend_leg(q1: int, anchors: list, rows: list) -> tuple[float, float] | None:
    """The latest leg in the Q1 trend direction ((start, end) prices): when the working count's newest leg runs against
    the trend, the move from its end since then (once price has moved with the trend), else the newest leg of the count
    that runs with the trend, to its extreme so far."""
    if not q1 or len(anchors) < 2:
        return None
    t1, p0, p1 = int(anchors[-1][0]), float(anchors[-2][1]), float(anchors[-1][1])
    if q1 * (p1 - p0) < 0:
        after = _extreme_at(rows, t1, q1)
        if after is not None and q1 * (after[0] - p1) > 0:
            return (p1, after[0])
    for k in range(len(anchors) - 1, 0, -1):
        s, e = float(anchors[k - 1][1]), float(anchors[k][1])
        if q1 * (e - s) > 0:
            far = _extreme_at(rows, int(anchors[k - 1][0]), q1) if k == len(anchors) - 1 else None
            return (s, far[0] if far is not None and q1 * (far[0] - e) > 0 else e)
    return None


def correction_end(count: dict, anchors: list, rows: list, q1: int) -> tuple[int, float] | None:
    """R10 (owner G0 round 5 fix 1): when Q1 is opposite to the current wave of a corrective count, the end of that
    correction so far - (bar time, price) of the current wave's extreme - where the Q1-side plan starts; else None."""
    if not q1 or len(anchors) < 2 or _family(count.get("pattern")) != "corrective":
        return None
    wdir = 1 if float(anchors[-1][1]) > float(anchors[-2][1]) else -1
    if wdir != -q1:
        return None
    got = _extreme_at(rows, int(anchors[-2][0]), wdir)
    end = (int(anchors[-1][0]), float(anchors[-1][1]))
    return (int(got[1]), float(got[0])) if got is not None and wdir * (got[0] - end[1]) >= 0 else end


def _bar_index(rows: list, t: int) -> int:
    return next((i for i, r in enumerate(rows) if _t(r) >= t), len(rows) - 1)


def new_move(after: dict | None, rows: list, q1: int) -> dict | None:
    """R11 (owner G0 round 5 fix 2): the count of the move after a correction's end - the forming wave ("4", "B", ...)
    with each leg's price ratio (PR) and time ratio in bars (TR): a leg with the move against its first leg, a leg
    against the move against the leg it corrects. The last leg runs to its extreme
    so far; once price has gone beyond the end of the leg before it the other way, the next leg is forming (as R5 /
    the forming count in build). None without a leg."""
    from ew_readings import _label_set
    if not after or len(after.get("anchors") or []) < 2:
        return None
    a = [(int(x[0]), float(x[1])) for x in after["anchors"]]
    pattern = after.get("pattern")
    names = _label_set(pattern) if pattern else ["0", "1", "2", "3", "4", "5"]
    ld = 1 if a[-1][1] > a[-2][1] else -1
    beyond = _extreme_at(rows, a[-1][0], ld)
    if beyond is not None and ld * (beyond[0] - a[-1][1]) > 0:
        a[-1] = (beyond[1], beyond[0])                      # the last leg has gone further: its extreme so far
    else:
        nxt = _extreme_at(rows, a[-1][0], -ld)
        if nxt is not None and len(a) < len(names) and -ld * (nxt[0] - a[-2][1]) > 0:
            a.append((nxt[1], nxt[0]))                      # beyond the leg before it: the next leg is forming
    label = names[len(a) - 1] if len(a) - 1 < len(names) else str(len(a) - 1)
    if not pattern:
        label = {"1": "1 (or A)", "2": "2 (or B)"}.get(label, label)
    legs = []
    for k in range(1, len(a)):
        txt = f"{names[k] if k < len(names) else k} at {a[k][1]:.2f}"
        if k >= 2:
            # a leg with the move is measured against its first leg (3 / 5 / C vs 1 / A), a leg against it against the
            # leg it corrects (2 / 4 / B)
            j = 1 if k % 2 == 1 else k - 1
            prev, cur = abs(a[j][1] - a[j - 1][1]), abs(a[k][1] - a[k - 1][1])
            tp = max(1, _bar_index(rows, a[j][0]) - _bar_index(rows, a[j - 1][0]))
            tc = max(1, _bar_index(rows, a[k][0]) - _bar_index(rows, a[k - 1][0]))
            if prev > 0:
                txt += f" (PR {cur / prev:.2f} of {names[j] if j < len(names) else j}, TR {tc / tp:.2f})"
        legs.append(txt)
    return {"direction": "up" if q1 > 0 else "down", "wave": label, "pattern": pattern, "state": "forming",
            "legs": legs, "_anchors": a, "_names": list(names)}


def plan_levels(move: dict | None, count_anchors: list, end: tuple[int, float], reached: float, q1: int, swings: list,
                policy) -> tuple[list[float], str | None]:
    """R12 (owner G0 round 5 fix 3): the Q1-side plan's next levels - the new move's book projections (its forming wave
    with the trend: that wave's own; a correction inside it: the leg after it, from the correction's extreme), the
    whole correction's Policy.prior_retracements and the previous structure extremes (the correction's own anchors and
    the key swings) - beyond the extreme reached since the correction's end, nearest first, at most two. With none:
    the reason ("passed": all already reached; "none": nothing applies)."""
    from ew_engine import count_levels
    levels: list[float] = []
    if move and move.get("pattern"):
        a = move["_anchors"]
        ld = 1 if a[-1][1] > a[-2][1] else -1
        base = {"pattern": move["pattern"], "direction": q1, "anchors": [(t, p, t) for t, p in (a[:-1] if ld == q1 else a)]}
        levels += [float(lv["price"]) for lv in count_levels(base) if lv.get("price") is not None]
    start = float(count_anchors[0][1]) if count_anchors else None
    if start is not None and q1 * (start - end[1]) > 0:
        levels += [end[1] + (start - end[1]) * float(r) for r in policy.prior_retracements]
    levels += [float(x[1]) for x in count_anchors[:-1]]
    levels += [float(s.price) for s in swings if (s.kind == "HIGH") == (q1 > 0)]
    cand = sorted({round(x, 2) for x in levels if q1 * (x - end[1]) > 0}, key=lambda x: q1 * x)
    ahead = [x for x in cand if q1 * (x - reached) > 0]
    return ahead[:2], (None if ahead else ("passed" if cand else "none"))


def current_of(td: dict) -> dict | None:
    """The count build() draws as the current one: the first of the ranked pool unless that is the largest structure,
    else the count that follows the largest (when it is in the pool), else the largest itself."""
    largest = td.get("_largest")
    pool = td.get("_pool") or []
    current = pool[0] if pool and pool[0] is not largest else (td.get("_following") or largest)
    if current is not largest and not any(c is current for c in pool):
        current = largest
    return current


def count_key(count: dict | None) -> tuple | None:
    """A count's identity for the self-review (AMW-SELFREVIEW R1): its pattern and its anchors (time, price)."""
    if not count:
        return None
    return (str(count.get("pattern")), tuple((int(a[0]), round(float(a[1]), 4)) for a in count.get("anchors") or []))


def build(td: dict, rows: list, policy, *, disc: dict | None = None, own_last: int | None = None,
          decide: bool = False) -> dict:
    """The chart reading of one timeframe from ew_topdown.analyze's output (with its private keys). `rows` may run past
    this timeframe's own last closed bar (`own_last`) with the smallest timeframe's closed bars (round 7 F2): a label
    there is drawn on this chart's last closed bar (the wave so far, provisional). `decide` (AMW-PARITY PAR-D2,
    readings() with Policy.prompt_plan): Q1 is always a direction when a count exists (ew_plan.decided_q1), never
    "range"."""
    from ew_engine import count_levels
    empty = {"status": "NONE", "trend": None, "larger": None, "wave": None, "labels": [], "invalidation": None,
             "next": [], "deciding_level": None, "alternate": None, "reasons": [], "key_highs": [], "key_lows": [],
             "context": None}
    largest = td.get("_largest")
    if not largest or not rows:
        return empty
    current = current_of(td)
    last = _f(rows[-1], "close")
    a = current["anchors"]
    p = [float(x[1]) for x in a]
    complete = bool(current.get("complete")) or current is largest
    from ew_readings import _label_set
    names = _label_set(current["pattern"])
    leg_dir = 1 if p[-1] > p[-2] else -1
    reasons: list[str] = []
    deciding = None
    beyond = _extreme_at(rows, int(a[-1][0]), leg_dir)
    if complete and beyond is not None and leg_dir * (beyond[0] - p[-1]) > 0:
        # Price has gone beyond the end of the "completed" count in its last wave's direction: that wave was not
        # complete there - it is extending (R5). The last wave is read as forming from its start.
        complete = False
        a = list(a[:-1]) + [(beyond[1], beyond[0], beyond[1])]
        p = [float(x[1]) for x in a]
        current = dict(current, anchors=a)
    if not complete and _family(current["pattern"]) == "corrective" and len(a) >= 4 and \
            (names[len(a) - 1] if len(a) - 1 < len(names) else "") in LAST_LEG:
        # Owner G0 round 7 F2: a close beyond the START of a correction whose last leg is forming - the correction
        # ended at that leg's extreme (the move against it is running): the count is complete there.
        cd = 1 if p[1] > p[0] else -1
        ext = _extreme_at(rows, int(a[-2][0]), leg_dir)
        if ext is not None and any(cd * (_f(r, "close") - p[0]) < 0 for r in rows if _t(r) > ext[1]):
            complete = True
            a = list(a[:-1]) + [(ext[1], ext[0], ext[1])]
            p = [float(x[1]) for x in a]
            current = dict(current, anchors=a)
    relabeled = False
    if complete:
        trend = -leg_dir                                    # the reaction to the completed count
        inval = p[-1]                                       # beyond the end: the count's last wave was not complete
        extreme = _extreme(rows, int(a[-1][0]), trend)
        extreme = p[-1] if extreme is None else (min(extreme, p[-1]) if trend < 0 else max(extreme, p[-1]))
        span = p[-1] - p[0]
        levels = [p[-1] - span * float(r) for r in policy.prior_retracements]
        nxt, _passed = _ahead(levels, p[-1], extreme, trend)
        wave = {"label": names[len(a) - 1] if len(a) - 1 < len(names) else str(len(a) - 1), "state": "complete"}
    else:
        for rnd in range(2):
            label = names[len(a) - 1] if len(a) - 1 < len(names) else str(len(a) - 1)
            wave = {"label": label, "state": "forming"}
            inval = (current.get("invalidation") or {}).get("price")
            inval = None if inval is None else float(inval)
            if relabeled:
                # Owner G0 round 7 F2 / F3: the correction is complete at its extreme and the next wave runs from it -
                # beyond that start the running wave's label (and the count) fails: it is the Invalid level.
                inval = p[-2]
            if inval is None:
                # A count whose last wave is extending past its end: beyond the start of that wave the count fails.
                inval = p[-2]
            extreme_t = _extreme_at(rows, int(a[-2][0]), leg_dir)
            extreme = p[-1] if extreme_t is None else (max(extreme_t[0], p[-1]) if leg_dir > 0 else min(extreme_t[0], p[-1]))
            # A wave moving TOWARD the count's invalidation is a correction inside the count (2, 4, B, X): the count expects
            # the next leg the other way - the trend word is that direction and the next levels are the NEXT leg's book
            # projections (the current wave's extreme taken as its provisional end). A wave moving away from it carries the
            # trend: its own projections not yet reached.
            toward = leg_dir * (inval - p[-2]) > 0
            if toward:
                role_bad = label in MOTIVE_ROLE
                trend = -leg_dir
                ext_t = extreme_t[1] if extreme_t else int(a[-1][0])
                provisional = list(a[:-1]) + [(ext_t, extreme, ext_t)]
                after = _extreme_at(rows, ext_t, trend)
                if rnd == 0 and after is not None and trend * (after[0] - p[-2]) > 0 and len(a) < len(names):
                    # The correction is over: price has gone beyond the previous wave's end in the trend direction - the
                    # next wave of the count is forming (its start = the correction's extreme).
                    a = provisional + [(after[1], after[0], after[1])]
                    p = [float(x[1]) for x in a]
                    current = dict(current, anchors=a)
                    leg_dir = trend
                    relabeled = True
                    continue
                levels = [float(lv["price"]) for lv in count_levels(dict(current, anchors=provisional))
                          if lv.get("price") is not None]
                reached = extreme if after is None else (min(after[0], extreme) if trend < 0 else max(after[0], extreme))
                nxt, _passed = _ahead(levels, extreme, reached, trend)
                extreme = reached
            else:
                role_bad = label in CORRECTIVE_ROLE
                trend = leg_dir
                levels = [float(lv["price"]) for lv in count_levels(dict(current, anchors=a[:-1]))
                          if lv.get("price") is not None]
                nxt, _passed = _ahead(levels, p[-2], extreme, trend)
                # R5: the last wave beyond the previous wave's end in its direction -> complete or extending.
                if label in LAST_LEG and len(p) >= 4 and trend * (extreme - p[-3]) > 0:
                    wave["state"] = "complete_or_extending"
                    reasons.append("complete_or_extending")
                    deciding = round(extreme, 2)
            break
        if role_bad and "triangle" not in current["pattern"]:
            reasons.append("trend_mismatch")
    nxt = nxt[:2]
    # owner G0 round 2b fix 5: no next level is always said with its reason - every book projection of this count is
    # already passed ("passed"), or the count gives none ("none")
    next_note = None if nxt else ("passed" if levels else "none")
    wave.update(pattern=current["pattern"], b_pct=_b_pct(current))
    own_checks = checks(trend, inval, nxt, last, extreme)
    reasons = list(dict.fromkeys(own_checks + reasons + _combination(names, p)))
    alternate = None
    # owner G0 round 2b fix 5: the alternate differs from the count DRAWN (`current`, which need not be the weighed
    # primary): when the weighed alternate is the drawn form, the other live count is the weighed primary; when both
    # name the drawn form there is one reading, not two
    alt = (disc or {}).get("alternate") or {}
    if alt.get("pattern") == current["pattern"]:
        prim = (disc or {}).get("primary") or {}
        alt = prim if prim.get("pattern") != current["pattern"] else {}
    if disc and disc.get("status") == "AMBIGUOUS" and alt.get("pattern"):
        reasons.insert(0, "margin")
        alternate = {"pattern": alt.get("pattern"), "b_pct": None}
        if alt.get("anchors") and "flat" in str(alt.get("pattern")) and len(alt["anchors"]) >= 3:
            q = alt["anchors"]
            alternate["b_pct"] = round(100.0 * abs(q[2] - q[1]) / abs(q[1] - q[0]), 1) if q[1] != q[0] else None
        lvl = (disc.get("deciding_level") or {}).get("price")
        if lvl is not None and deciding is None:
            deciding = round(float(lvl), 2)
    # AMW-DIAG fix 2 (X3.2): an open-ended largest structure - "complete" and "last wave still forming" both weighed;
    # the reading that is not drawn is the alternate (with the deciding level) when they are within the margin
    lr = td.get("largest_reading") or {}
    forming_leads = (lr.get("primary") or {}).get("branch") == "forming"
    if lr.get("status") == "AMBIGUOUS" and (lr.get("primary") or {}).get("branch"):
        reasons.append("complete_or_forming")
        other = lr["alternate"] if forming_leads or current is largest else None
        if alternate is None and other is not None:
            alternate = {"pattern": other["pattern"], "b_pct": None, "branch": other.get("branch")}
        lvl = (lr.get("deciding_level") or {}).get("price")
        if lvl is not None and (deciding is None or current is largest or forming_leads):
            deciding = round(float(lvl), 2)
    # AMW-DIAG follow-up (order fix 4): when the largest structure is drawn, its alternate is the best-weighted reading
    # of the same span from the OTHER pattern family (motive vs corrective), when the list holds one and the alternate
    # so far is missing or of the drawn family
    same_span = current is largest or (current["pattern"] == largest["pattern"] and
                                       current["anchors"][0][0] == largest["anchors"][0][0] and
                                       len(current["anchors"]) == len(largest["anchors"]))
    if same_span and (alternate is None or _family(alternate["pattern"]) == _family(current["pattern"])):
        span = [r for r in td.get("reading_list") or [] if r.get("role") == "largest complete, other form"
                and _family(r["pattern"]) != _family(current["pattern"])]
        if span:
            best = max(span, key=lambda r: r["weight"])
            alternate = {"pattern": best["pattern"], "b_pct": None, "branch": "complete"}
    # R8: an unresolved largest structure (a leg without its inner count) is not drawn and not the larger structure;
    # the count that follows it is the working count
    unresolved = unresolved_legs(largest) if current is not largest else []
    resolved = largest if not unresolved and not forming_leads else None   # fix 2: the forming reading replaces it
    q1 = q1_trend(current, resolved if current is not largest else None)
    if decide and not q1:
        from ew_plan import decided_q1
        q1 = decided_q1(current, resolved if current is not largest else None)
    # R1: degree 0 = the largest structure, then the current count; degree 1 only inside the forming parent leg.
    # R9: each pattern keeps all its leg labels or is left out whole (the larger one first when over MAX_LABELS).
    groups = [_labels(current, 0, forming=not complete)]
    if resolved is not None and current is not largest:
        groups.insert(0, _labels(largest, 0, forming=False))
    for k, g in enumerate(groups):
        for x in g:
            x["g"] = k
    while sum(len(g) for g in groups) > MAX_LABELS and len(groups) > 1:
        groups.pop(0)
    labels = [x for g in groups for x in g][:MAX_LABELS]
    forming = td.get("_forming")
    if forming is not None and not complete and int(forming["anchors"][0][0]) == int(a[-2][0]):
        inner = _labels(forming, 1, forming=True)
        if not nests(inner, {"label": names[len(a) - 1] if len(a) - 1 < len(names) else None,
                             "pattern": current["pattern"]}, [x for x in labels if x["degree"] == 0]):
            inner = []                                        # F1: the forming wave's own form only, no degree mix
        if len(labels) + len(inner) <= MAX_LABELS:
            labels += [dict(x, g=len(groups)) for x in inner]
    if own_last is not None:
        for x in labels:
            if int(x["t"]) > int(own_last):
                x["t_live"], x["t"] = int(x["t"]), int(own_last)
    labels.sort(key=lambda x: (x["t"], x["degree"]))
    swings = td.get("_key_swings") or []
    highs = [{"t": int(s.t), "price": float(s.price)} for s in swings if s.kind == "HIGH"][-2:]
    lows = [{"t": int(s.t), "price": float(s.price)} for s in swings if s.kind == "LOW"][-2:]
    ctx = td.get("context") or {}
    nest = td.get("nested_in_context") or {}
    context = None
    if ctx.get("timeframe"):
        big = ctx.get("following") or ctx.get("largest") or {}
        context = {"timeframe": ctx["timeframe"], "pattern": (nest.get("pattern") if nest.get("nested") else big.get("pattern")),
                   "leg": nest.get("label") if nest.get("nested") else None}
    lg = (td.get("largest") or {}) if not unresolved else {}
    area = action_area(q1, last, trend_leg(q1, a, rows), swings, policy)
    # owner G0 round 2b fix 2 (prompt 6 N5): a count whose origin is not a confirmed swing extreme of the larger structure
    # (e.g. at / next to the first bars shown) starts UNVERIFIED - the panel says "origin not visible"
    unverified = (td.get("origin") or {}).get("status") == "UNVERIFIED"
    if unverified:
        reasons = ["origin_not_visible"] + [x for x in reasons if x != "origin_not_visible"]
    # owner G0 round 2b fix 3: a drawn leg without its required inner count (5 or 3) - never a plain PRIMARY
    legs = leg_problems(current, forming=not complete) if current is not largest else leg_problems(largest, forming=False)
    if unresolved:
        reasons.append("largest_unresolved")
    kinds = {k for k, _ in legs}
    if "unchecked" in kinds:
        unverified = True
        reasons.append("leg_unchecked")
    if "subdivision" in kinds:
        reasons.append("leg_subdivision")
    calm = {"largest_unresolved"}                         # a note in Details, not a doubt about the working count
    return {"status": "UNVERIFIED" if unverified else ("AMBIGUOUS" if set(reasons) - calm else "PRIMARY"),
            "trend": "up" if q1 > 0 else "down" if q1 < 0 else (None if decide else "range"),
            "larger": {"pattern": lg.get("pattern"), "direction": "up" if (lg.get("direction") or 0) > 0 else "down"} if lg else None,
            "unresolved": {"pattern": largest["pattern"], "direction": "up" if _direction(largest) > 0 else "down",
                           "legs": unresolved} if unresolved else None,
            "wave": wave, "labels": labels, "invalidation": None if inval is None else round(inval, 2),
            "count_invalidation": None, "new_move": None,
            "next": nxt, "deciding_level": deciding, "alternate": alternate, "reasons": reasons,
            "key_highs": highs, "key_lows": lows, "context": context, "weight": current.get("weight"), "next_note": next_note, "area": area,
            # AMW-DIAG fix 4: the one reading list (weights) and the largest structure's X3.2 view, as the engine has them
            "reading_list": td.get("reading_list") or [], "largest_reading": td.get("largest_reading"),
            "_anchors": [(int(x[0]), float(x[1])) for x in a], "_count_checks": own_checks,
            "_end": correction_end(current, a, rows, q1),
            # owner G0 round 7 F3: a correction against Q1 has completed - the count's next wave (or the reaction to the
            # completed correction) runs in the Q1 direction
            "_done": bool(q1) and (relabeled or complete) and trend == q1}


def _step(rows: list) -> int:
    ts = sorted(_t(r) for r in rows)
    from itertools import pairwise
    gaps = sorted(b - a for a, b in pairwise(ts) if b > a)
    return gaps[len(gaps) // 2] if gaps else 0


SHARED = ("status", "trend", "larger", "unresolved", "wave", "invalidation", "count_invalidation", "new_move", "next",
          "next_note", "deciding_level", "alternate", "reasons", "weight", "q1", "q1_note", "_done")       # the action area is measured on each timeframe's own bars
MINOR_SETS = (["a", "b", "c"], ["i", "ii", "iii", "iv", "v"], ["w", "x", "y", "x", "z"], ["a", "b", "c", "d", "e"])


def _leg_window(top: dict, span: int) -> tuple[int, int] | None:
    """(start, end] of the top count's forming wave on a smaller chart: from the label before it to the close of the bar
    of its own label (a bar's `t` is its close time, as ATP sends it). None after a complete count (R1: its next leg
    has no parent label yet, so no degree-1 label stands)."""
    zero = sorted((x for x in top.get("labels") or [] if x["degree"] == 0), key=lambda x: x["t"])
    if (top.get("wave") or {}).get("state") == "complete" or len(zero) < 2:
        return None
    return int(zero[-2]["t"]), int(zero[-1]["t"])


def _whole(texts: list[str]) -> bool:
    """R9: the texts are every leg label of one pattern so far, in order (a forming last one ends with "?")."""
    core = [t.rstrip("?").strip("()") for t in texts]
    return bool(core) and any(core == m[:len(core)] for m in MINOR_SETS) and all(not t.endswith("?") for t in texts[:-1])


def nests(inner: list[dict], wave: dict | None, zero: list[dict]) -> bool:
    """Owner G0 round 7 F1: a degree-1 pattern stands only as its parent wave's own subdivision - its family is the
    parent wave's book inner count (ew_topdown.SUBDIVISION: a 5-wave leg holds (i)-(v), a 3-wave leg holds
    (a)-(b)-(c) / (w)-(x)-(y) / (a)-(e)) - and none of its labels sits on a degree-0 pivot other than the parent wave's
    own end (a correction label on the end of a motive wave, e.g. "3" with "(y)", mixes degrees). `inner`: the
    degree-1 labels; `wave`: the parent (forming) wave {"label", "pattern"}; `zero`: the degree-0 labels."""
    from ew_readings import _label_set
    from ew_topdown import SUBDIVISION
    if not inner:
        return True
    name = str((wave or {}).get("pattern") or "")
    form = SUBDIVISION.get("impulse" if name in ("extended_1", "extended_3", "extended_5", "truncated") else name)
    names = _label_set(name) if name else []
    label = str((wave or {}).get("label") or "")
    k = names.index(label) if label in names else -1          # an unnamed parent form: its inner count is not judged
    want = form[k - 1] if form and 0 < k <= len(form) else (3, 5)
    core = [x["label"].rstrip("?").strip("()") for x in inner]
    waves = 5 if core and core[0] == "i" else 3
    if waves not in want:
        return False
    ends = sorted(zero, key=lambda x: x["t"])
    other = {round(float(x["price"]), 6) for x in ends[:-1]}
    last_end = round(float(ends[-1]["price"]), 6) if ends else None
    for j, x in enumerate(inner):
        p = round(float(x["price"]), 6)
        if p in other and p != last_end:
            return False
        if p == last_end and j != len(inner) - 1:
            return False
    return True


def _mapped(inner: list[dict], src_span: int, rows: list) -> list[dict] | None:
    """A larger timeframe's degree-1 labels on this chart: each at the bar inside the larger bar (t - span, t] (`t` is
    the close time) whose high / low IS that price (one count per degree, round 2b fix 1). None when any one has no
    such bar here."""
    out = []
    for x in inner:
        t, price = int(x["t"]), float(x["price"])
        hit = [r for r in rows if t - max(1, src_span) < _t(r) <= t and price in (_f(r, "high"), _f(r, "low"))]
        if not hit:
            return None
        out.append(dict(x, t=_t(hit[0])))
    return out


def one_count(top: dict, top_tf: str, own: dict, first_t: int, span: int = 0, *, shared: tuple | None = None,
              rows: list | None = None) -> dict:
    """Owner G0 round 2b fix 1 - one instrument, one count per degree: a smaller timeframe shows the HIGHEST timeframe's
    count (its degree-0 labels, trend word, wave, invalidation, next levels, status and reasons) and adds only its own
    subdivision of the top count's forming wave as degree 1. Round 4 fix 3: that subdivision is one of the smaller
    chart's own patterns lying wholly inside the wave, drawn with every leg label (else none); nothing after the wave's
    end. Its own key highs / lows stay. Labels before the smaller chart's first bar are not on that chart."""
    window = _leg_window(top, span)
    zero = [dict(x) for x in top.get("labels") or [] if x["degree"] == 0 and int(x["t"]) >= first_t]
    if rows:
        # round 7 F2: a label made after the larger chart's last closed bar goes to this chart's bar that holds it (its
        # close at or after it), else to this chart's last closed bar (the wave so far)
        for x in zero:
            if x.get("t_live") is not None:
                x["t"] = next((_t(r) for r in rows if _t(r) >= int(x["t_live"])), _t(rows[-1]))
    inner: list[dict] = []
    if window is not None:
        start, end = window
        groups: dict = {}
        for x in own.get("labels") or []:
            if x["degree"] == 0:
                groups.setdefault(x.get("g", 0), []).append(x)
        best = []
        for g in groups.values():
            if not all(start < int(x["t"]) <= end for x in g):
                continue                                      # a pattern partly outside the wave is not its subdivision
            texts = [minor(x["label"].rstrip("?")) + ("?" if x["label"].endswith("?") else "") for x in g]
            if _whole(texts) and len(g) > len(best):
                best = [{"t": int(x["t"]), "price": float(x["price"]), "label": t, "degree": 1} for x, t in zip(g, texts)]
        if shared and rows is not None:
            got = _mapped(shared[0], shared[1], rows)       # the degree-1 count already shown on a larger chart
            best = got if got is not None else best
        inner = best if len(zero) + len(best) <= MAX_LABELS else []
        if not nests(inner, top.get("wave"), [x for x in top.get("labels") or [] if x["degree"] == 0]):
            inner = []                                        # F1: no degree mix on one pivot, the parent's own form only
    labels = sorted(zero[-MAX_LABELS:] + inner, key=lambda x: (x["t"], x["degree"]))
    out = {k: top.get(k) for k in SHARED}
    out.update(labels=labels, key_highs=own.get("key_highs") or [], key_lows=own.get("key_lows") or [],
               context={"timeframe": top_tf, "pattern": (top.get("wave") or {}).get("pattern")
                        or (top.get("larger") or {}).get("pattern"), "leg": (top.get("wave") or {}).get("label")})
    return out


def _end_on(rows: list, end: tuple[int, float], span: int, q1: int) -> int | None:
    """The bar of a smaller chart inside the larger bar (t - span, t] (t = close time) whose low (Q1 up) / high IS the
    correction's end price; else that window's extreme bar; None when the window has no bar here."""
    key = "low" if q1 > 0 else "high"
    win = [r for r in rows if end[0] - max(1, span) < _t(r) <= end[0]]
    if not win:
        return None
    hit = [r for r in win if _f(r, key) == end[1]]
    return _t(hit[0] if hit else (min if q1 > 0 else max)(win, key=lambda r: _f(r, key)))


def starts_trend(pattern: str | None) -> bool:
    """R13: the forms a new trend's wave 1 can take - an impulse (extended / truncated included) or a leading diagonal."""
    name = str(pattern or "")
    return name == "impulse" or name.startswith(("extended_", "leading")) or name == "truncated"


def move_points(anchors: list, used_rows: list, rows: list, labels: list) -> list[dict]:
    """R14 (owner G0 round 6 fix 2): the new move's pivots on this chart - `anchors` [(t, price)] read on `used_rows`
    (start first), each later pivot labelled with `labels` (current degree, plain: 1 2 3 4 / a b c). A pivot goes to
    the bar of this chart that holds it: the bar it closes in on a larger chart, the bar whose high / low IS its price
    on a smaller one. The pattern is drawn whole or not at all: [] when a pivot is not on this chart or two pivots
    share one bar."""
    if len(anchors) < 2 or not rows:
        return []
    span, own = _step(used_rows), _step(rows)
    out, seen = [], set()
    for k in range(1, len(anchors)):
        t, p = int(anchors[k][0]), float(anchors[k][1])
        peak = p > float(anchors[k - 1][1])
        if own >= span:
            bar = next((r for r in rows if _t(r) - own < t <= _t(r)), None)
            at = None if bar is None else _t(bar)
        else:
            at = _end_on(rows, (t, p), span, -1 if peak else 1)
        if at is None or at in seen or k >= len(labels):
            return []
        seen.add(at)
        # the owner's notation for the new move: 1 2 3 4 5 / a b c (w x y) - lower case, apart from the main count's
        out.append({"t": at, "price": round(p, 2), "label": str(labels[k]).lower()})
    return out


def trade_side(top: dict, top_tf: str, order: list, rows_of: dict, swings_of: dict, policy, q1: int,
               live_of: dict | None = None) -> None:
    """R10-R12 (owner G0 round 5 fixes 1-3) on the one count of the instrument: when Q1 is opposite to the current
    corrective wave, the panel shows the Q1-side plan - invalidation = the correction's end (beyond it the correction is
    extending), the count's own invalidation kept as `count_invalidation` (Details), the new move from that end counted
    top-down (the first timeframe whose readings give a judged count of 3+ legs, else the bare legs on the first that
    has any), the plan's next levels, and the R3 consistency check run on these panel values."""
    from types import SimpleNamespace

    import ew_topdown as TD
    end = top["_end"]
    span = _step(rows_of[top_tf])
    move, used, bare = None, None, None
    for tf in order[order.index(top_tf):]:
        rows = rows_of.get(tf) or []
        t = end[0] if tf == top_tf else _end_on(rows, end, span, q1)
        if t is None or len(rows) < 3:
            continue
        try:
            after = TD.after_count(rows, policy, t, q1)
        except Exception:  # noqa: BLE001 - that timeframe gives no count of the new move
            continue
        got = new_move(after, [SimpleNamespace(**r) for r in (live_of or {}).get(tf, rows)], q1)
        if got is None:
            continue
        if after.get("pattern"):
            move, used = got, tf
            break
        bare = bare or (got, tf)
    if move is None and bare is not None:
        move, used = bare
    rows = [SimpleNamespace(**r) for r in (live_of or {}).get(top_tf, rows_of[top_tf])]
    last = _f(rows[-1], "close")
    far = _extreme_at(rows, end[0], q1)
    reached = end[1] if far is None or q1 * (far[0] - end[1]) <= 0 else far[0]
    nxt, note = plan_levels(move, top.get("_anchors") or [], end, max(reached, last) if q1 > 0 else min(reached, last),
                            q1, swings_of.get(top_tf) or [], policy)
    kept = [r for r in top.get("reasons") or [] if r not in (top.get("_count_checks") or [])]
    # R13 (owner G0 round 6 fix 3): a new trend starts with wave 1 = impulse or leading diagonal; any other new move
    # after the completed correction (corrective, ending diagonal) is counter-trend evidence (Q1 AMBIGUOUS, both directions, the deciding level =
    # the correction's end); a move with fewer than three legs is not yet readable (stated, Q1 kept)
    own = []
    if move is not None:
        own = ["new_move_unreadable"] if not move.get("pattern") else (
            [] if starts_trend(move["pattern"]) else ["new_move_corrective"])
    reasons = list(dict.fromkeys(checks(q1, end[1], nxt, last, reached) + own + kept))
    top.update(count_invalidation=top.get("invalidation"), invalidation=round(end[1], 2), next=nxt, next_note=note,
               new_move=None if move is None else dict({k: v for k, v in move.items() if not k.startswith("_")},
                                                         timeframe=used),
               _move=None if move is None or not move.get("pattern") else (move["_anchors"], used, move["_names"]),
               reasons=reasons)
    if "new_move_corrective" in reasons:
        top["deciding_level"] = round(end[1], 2)
    if top.get("status") != "UNVERIFIED":
        top["status"] = "AMBIGUOUS" if set(reasons) - {"largest_unresolved", "new_move_unreadable"} else "PRIMARY"


def price_structure(swings: list, rows: list | None = None) -> tuple[int | None, dict]:
    """Owner G0 round 7 F4 (b): the trend by price structure on the higher timeframe - its last two swing highs and last
    two swing lows: higher highs and higher lows = up (1), lower highs and lower lows = down (-1), else range (0); None
    with fewer than two of either. Price already beyond the latest high (low) on the closed bars after it is a new high
    (low) so far. Also the latest high / low (the levels the structure turns on)."""
    highs = [(int(s.t), float(s.price)) for s in sorted((s for s in swings if s.kind == "HIGH"), key=lambda s: s.t)]
    lows = [(int(s.t), float(s.price)) for s in sorted((s for s in swings if s.kind == "LOW"), key=lambda s: s.t)]
    for pts, d in ((highs, 1), (lows, -1)):
        if pts and rows:
            got = _extreme_at(rows, pts[-1][0], d)
            if got is not None and d * (got[0] - pts[-1][1]) > 0:
                pts.append((got[1], got[0]))
    highs, lows = [p for _, p in highs[-2:]], [p for _, p in lows[-2:]]
    info = {"high": highs[-1] if highs else None, "low": lows[-1] if lows else None}
    if len(highs) < 2 or len(lows) < 2:
        return None, info
    hh, hl = highs[1] > highs[0], lows[1] > lows[0]
    lh, ll = highs[1] < highs[0], lows[1] < lows[0]
    return (1 if hh and hl else -1 if lh and ll else 0), info


WORD = {1: "up", -1: "down", 0: "range", None: "not readable"}


def combined_q1(ew: int, swings: list, rows: list | None = None) -> tuple[int | None, dict]:
    """Owner G0 round 7 F4 (provisional default, OPEN_QUESTIONS Q112): Q1 from BOTH (a) the larger EW structure (`ew`,
    R7) and (b) the price structure on the higher timeframe. Agree -> that direction (1 / -1 / 0 = range); differ ->
    None (AMBIGUOUS) with both stated and the deciding level: with an EW direction, the latest swing beyond which the
    price structure turns that way (the latest high for up, low for down); with an EW range, the latest swing beyond
    which the price structure's direction fails (the latest low for up, high for down). Structure not readable (fewer
    than two highs / lows) -> the EW direction, stated."""
    st, info = price_structure(swings, rows)
    out = {"ew": WORD[ew], "structure": WORD[st], "deciding": None}
    if st is None or st == ew:
        out["result"] = WORD[ew]
        return ew, out
    side = ew if ew else -st
    lvl = info["high"] if side > 0 else info["low"]
    out.update(result="ambiguous", deciding=None if lvl is None else round(lvl, 2))
    return None, out


def commitment(q1: int, area: dict | None, rows: list) -> dict | None:
    """Owner G0 round 7 F3 (the owner's method: trend -> area -> correction losing momentum -> commitment candle): the
    commitment condition in structure words - a candle closing back in the trend direction from the area - and
    whether the newest closed bar is one (it touched the area and closed in the trend direction)."""
    if not q1 or not area or not rows:
        return None
    word = "up" if q1 > 0 else "down"
    b = rows[-1]
    touched = _f(b, "low") <= area["high"] and _f(b, "high") >= area["low"]
    seen = touched and q1 * (_f(b, "close") - _f(b, "open")) > 0
    return {"condition": f"a candle closing back {word} from the area", "seen": seen,
            "text": (f"commitment candle closed {word} from the area" if seen else
                     f"commitment: a candle closing back {word} from the area")}


def plan_of(r: dict, q1: int, rows: list) -> dict | None:
    """Owner G0 round 7 F3: after a completed correction against Q1 (the count's `_done`), or with the last price inside
    the action area, the plan the reading and the chart show: the area (price range), the commitment candle's condition,
    Next (the count's next structure levels) and Invalid (the level that kills the count). Analysis only: no order, no
    lots, no stop or target - those come only from the user's own settings."""
    area = r.get("area")
    if not q1 or not rows:
        return None
    last = _f(rows[-1], "close")
    inside = bool(area) and area["low"] <= last <= area["high"]
    if not (r.get("_done") or inside):
        return None
    c = commitment(q1, area, rows)
    return {"side": "up" if q1 > 0 else "down", "area": area, "commitment": c, "next": list(r.get("next") or []),
            "invalid": r.get("invalidation"), "why": "correction complete" if r.get("_done") else "price in the area"}


def drawn_counts(td: dict, disc: dict | None, reading: dict) -> dict | None:
    """REV-DRAW (owner 16 Dec, REV-Q1): the counts build() draws for this reading - the current count, and the
    alternate's count when the reading names an alternate of that pattern (as build() picks it, owner G0 round 2b fix 5).
    None when the reading draws no count."""
    current = current_of(td) if (td.get("_pool") or td.get("_largest")) else None
    if not current or not current.get("anchors") or not reading.get("labels"):
        return None
    alt = (disc or {}).get("alternate") or {}
    if alt.get("pattern") == current.get("pattern"):
        prim = (disc or {}).get("primary") or {}
        alt = prim if prim.get("pattern") != current.get("pattern") else {}
    named = (reading.get("alternate") or {}).get("pattern")
    return {"primary": current, "alternate": alt if alt.get("anchors") and named and alt.get("pattern") == named else None}


def as_drawn(count: dict, reading: dict) -> dict:
    """REV-DRAW: the count with its wave points where the reviewed reading draws them - each degree-0 label (in time
    order) on the anchor after the count's origin. A reading whose degree-0 labels do not pair one to one with the
    count's waves keeps the count as it is (its form is the same; only a fix moved a point)."""
    lab = sorted((x for x in reading.get("labels") or [] if x.get("degree") == 0), key=lambda x: int(x["t"]))
    a = list(count.get("anchors") or [])
    if len(a) < 2 or len(lab) != len(a) - 1:
        return count
    return dict(count, anchors=[a[0]] + [(int(x["t"]), float(x["price"]), *tuple(o)[2:]) for x, o in zip(lab, a[1:])])


def readings(frames: dict, data: dict | None = None, cutoff: int | None = None, *, counts: dict | None = None) -> dict:
    """The chart reading of every timeframe in `frames` ({timeframe: closed bars}), larger timeframe first: each one's
    top-down structure is the next smaller one's context (prompt 12 X2.5; owner G0 round 1 D2: the daily count is the
    context of 1 hour / 15 min / 5 min). Only bars closed at `cutoff` are read. A timeframe that fails is left out.
    AMW-SELFREVIEW: the final read is always self-reviewed - review -> fix -> re-review (ew_selfreview.reviewed) - and
    carries `review` and its one-line `note` on every timeframe."""
    import ew_selfreview as SR
    drops: dict = {}

    def rebuild(drop: dict) -> tuple[dict, dict]:
        for tf, keys in (drop or {}).items():
            drops.setdefault(tf, set()).update(keys)
        return _read(frames, data, cutoff, drop=drops)
    out, ctx = _read(frames, data, cutoff)
    final: dict = {}
    read = SR.reviewed(out, ctx, rebuild=rebuild, keep=final)
    classic_lines(read, final.get("ctx") or ctx)
    # AMW-CHECK: C2, plan B, horizon, notes, clusters and the checklist on the reviewed read
    import ew_check
    ew_check.apply(read, final.get("ctx") or ctx)
    for r in read.values():
        if isinstance(r, dict):
            r["trade_map"] = trade_map(r)
    if counts is not None:
        # REV-DRAW (owner 16 Dec, REV-Q1): the counts the REVIEWED read draws, per timeframe ({"primary", "alternate"}),
        # so the count-based drawings (Fibonacci, channels, triangle thrust, the alternate) are built from them
        for tf, c in ((final.get("ctx") or ctx).get("drawn") or {}).items():
            if c and tf in read:
                counts[tf] = {k: as_drawn(v, read[tf]) if v is not None and k == "primary" else v for k, v in c.items()}
    try:                                                      # AMW-MAP E1 + E2: after the review and REV-DRAW's pairing
        map_layers(read, final.get("ctx") or ctx)
    except Exception:  # noqa: BLE001, S110 - the reading stays without the extra layers
        pass
    try:                                                      # ENG-COUNT R5 + R4: degree placement, forming sub-count
        degree_place(read, final.get("ctx") or ctx)
        forming_subcounts(read, final.get("ctx") or ctx)
    except Exception:  # noqa: BLE001, S110 - the reading stays without the sub-count
        pass
    try:                                                      # ENG-COUNT R1 / R3 / R4: the "Count:" line per timeframe
        count_notes(read, final.get("ctx") or ctx)
    except Exception:  # noqa: BLE001, S110 - the reading stays without its count line
        pass
    if (data or {}).get("grade", True):                       # TG-GRADE (order 14): stages A-E on the reviewed read
        import ew_grade
        ew_grade.apply(read, final.get("ctx") or ctx, data)
    return read


def _bars_between(rows: list, t0: int, t1: int) -> int:
    return sum(1 for r in rows if t0 < _t(r) <= t1)


def degree_place(read: dict, ctx: dict) -> None:
    """ENG-COUNT R5 (owner 22 Dec; prompt v2.9 section 10): the daily chart keeps only its own (degree-0) labels - the
    lower degrees are drawn on 1h / 15m / 5m; on any other chart an inner group (kind "inner", one `g` per leg) stays
    only when each of its waves spans at least Policy.inner_min_bars bars there, else it is left to the lower charts
    (whole, never in part)."""
    policy, rows_of = ctx["policy"], ctx.get("rows_of") or {}
    least = int(policy.inner_min_bars)
    for tf, r in read.items():
        if not isinstance(r, dict) or not r.get("labels"):
            continue
        labels = list(r["labels"])
        if tf == policy.daily_timeframe:
            r["labels"] = [x for x in labels if x.get("degree", 0) == 0]
            continue
        rows = rows_of.get(tf) or []
        drop = set()
        for g in dict.fromkeys(x.get("g") for x in labels if x.get("kind") == "inner"):
            grp = sorted((x for x in labels if x.get("kind") == "inner" and x.get("g") == g), key=lambda x: int(x["t"]))
            before = [x for x in labels if x.get("degree", 0) == 0 and int(x["t"]) < int(grp[0]["t"])]
            t_prev = int(max(before, key=lambda x: int(x["t"]))["t"]) if before else None
            ts = ([t_prev] if t_prev is not None else []) + [int(x["t"]) for x in grp]
            if t_prev is None or any(_bars_between(rows, a, b) < least for a, b in zip(ts, ts[1:])):
                drop.add(g)
        if drop:
            r["labels"] = [x for x in labels if not (x.get("kind") == "inner" and x.get("g") in drop)]


def forming_start(r: dict) -> tuple[int, float, int] | None:
    """ENG-COUNT R4: where the forming parent wave starts on this chart and its direction - (t, price, d). The new move
    (move_points, R11) first: its last point is the forming leg's extreme so far, the point before it (else the count's
    last label) its start; else the count's last labels - a "?" / forming last wave starts at the label before it, a
    complete last wave is followed by a move against it from its end. None without two points."""
    zero = sorted((x for x in r.get("labels") or [] if x.get("degree", 0) == 0 and x.get("kind") is None),
                  key=lambda x: int(x.get("t_live") or x["t"]))
    mp = [(int(x["t"]), float(x["price"])) for x in r.get("move_points") or []]
    if mp:
        base = mp[:-1] or [(int(z["t"]), float(z["price"])) for z in zero[-1:]]
        if not base:
            return None
        s = base[-1]
        return s[0], s[1], 1 if mp[-1][1] > s[1] else -1
    if len(zero) < 2:
        return None
    a, b = zero[-2], zero[-1]
    up = float(b["price"]) > float(a["price"])
    if str(b["label"]).endswith("?") or (r.get("wave") or {}).get("state") in ("forming", "complete_or_extending"):
        return int(a["t"]), float(a["price"]), 1 if up else -1
    return int(b["t"]), float(b["price"]), -1 if up else 1


def own_start(rows: list, r: dict, t0: int, p: float, d: int) -> tuple[int, float]:
    """TG-READ (owner 24 Dec, TG-Q2): the forming wave's start on THIS chart's own bars. A start mapped from a larger
    chart sits on a bar of this chart; when that bar does not hold the start's price (another data source, a session's
    official high / low), the start is this chart's own extreme - the highest high (a falling forming wave) / the lowest
    low (a rising one) between the move's point before the start and its last point. Unchanged when the bar holds the
    price, or when the move has no point before the start (nothing bounds the search)."""
    key = "high" if d < 0 else "low"
    here = next((x for x in rows if _t(x) == t0), None)
    if here is not None and _f(here, key) == p:
        return t0, p
    mp = [int(x["t"]) for x in r.get("move_points") or []]
    if len(mp) < 3:
        return t0, p
    win = [x for x in rows if mp[-3] < _t(x) <= mp[-1]]
    if not win:
        return t0, p
    best = (max if d < 0 else min)(win, key=lambda x: _f(x, key))
    return _t(best), _f(best, key)


def forming_subcounts(read: dict, ctx: dict) -> None:
    """ENG-COUNT R4 (owner 22 Dec; prompt v2.9 0c / section 3 step 2): the forming parent wave counted at the next
    lower degree on the smaller charts - 1h and the plan timeframe (15m) each on their OWN bars (ew_topdown.after_count
    from the wave's start, its legs named as R11 names them, degree 1, the last one "?"), the trigger timeframe (5m)
    with the plan timeframe's sub-count mapped in (its own work there is the commitment candle only). Each chart gets
    `sub_count` {pattern, wave, direction, invalidation, legs, timeframe} or `sub_note` (why none could be counted).
    The parent count, Q1, area and plan do not change here."""
    from types import SimpleNamespace

    import ew_topdown as TD
    policy, rows_of, live_of = ctx["policy"], ctx.get("rows_of") or {}, ctx.get("live_of") or {}
    order = [tf for tf in (ctx.get("order") or []) if isinstance(read.get(tf), dict)]
    if len(order) < 2:
        return
    budget = int(policy.chart_label_budget)
    made: dict = {}
    for tf in order[1:]:
        r, rows = read[tf], rows_of.get(tf) or []
        src = policy.plan_timeframe if tf == policy.trigger_timeframe and policy.plan_timeframe in made else tf
        if src != tf:
            got = _mapped(made[src]["labels"], _step(rows_of[src]), rows) if made[src]["labels"] else None
            if got:
                r["labels"] = sorted(list(r.get("labels") or []) + _fit(r.get("labels") or [], got, budget),
                                     key=lambda x: (int(x["t"]), x.get("degree", 0)))
            r["sub_count"] = dict(made[src]["sub"], timeframe=src) if made[src].get("sub") else None
            if not got:
                r["sub_note"] = made[src].get("note") or "the forming wave's sub-count has no bars on this chart"
            continue
        start = forming_start(r)
        if start is None or len(rows) < 3:
            r["sub_count"], r["sub_note"] = None, "no forming wave to count on this chart"
            made[tf] = {"labels": [], "sub": None, "note": r["sub_note"]}
            continue
        t, p, d = start
        t0 = t if any(_t(x) == t for x in rows) else _end_on(rows, (t, p), _step(rows), d)
        if t0 is not None:                             # TG-READ (TG-Q2): the start is this chart's own extreme
            t0, p = own_start(rows, r, t0, p, d)
        mv, sub = None, None
        if t0 is not None:
            try:
                sub = TD.after_count(rows, policy, t0, d)
                mv = new_move(sub, [SimpleNamespace(**x) for x in live_of.get(tf) or rows], d)
            except Exception:  # noqa: BLE001 - no sub-count on this chart
                mv = None
        if not mv or len(mv["_anchors"]) < 3:
            note = ("the forming wave's start is not on this chart" if t0 is None else
                    "the forming wave has fewer than two legs on this chart")
            r["sub_count"], r["sub_note"] = None, note
            made[tf] = {"labels": [], "sub": None, "note": note}
            continue
        names, last = mv["_names"], int(rows[-1]["t"] if isinstance(rows[-1], dict) else rows[-1].t)
        labels = []
        for k, (tt, pp) in enumerate(mv["_anchors"][1:], start=1):
            name = minor(names[k] if k < len(names) else str(k))
            x = {"t": min(int(tt), last), "price": float(pp), "degree": 1, "kind": "inner", "g": 300,
                 "label": name + ("?" if k == len(mv["_anchors"]) - 1 else "")}
            if int(tt) > last:
                x["t_live"] = int(tt)
            labels.append(x)
        inv = ((sub or {}).get("invalidation") or {}).get("price") if isinstance((sub or {}).get("invalidation"), dict) \
            else None
        import re
        alt = (sub or {}).get("_alternate") or {}
        info = {"pattern": mv.get("pattern"), "wave": minor(mv["wave"].split(" ")[0]) if mv.get("wave") else None,
                "direction": "up" if d > 0 else "down", "invalidation": float(inv) if inv is not None else float(p),
                "legs": [re.sub(r"of (\w+),", lambda m: f"of {minor(m.group(1))},",
                                minor(x.split(" ", 1)[0]) + " " + x.split(" ", 1)[1]) for x in mv["legs"]],
                "alternate": alt.get("pattern"), "timeframe": tf, "start": {"t": int(t0), "price": float(p)}}
        r["sub_count"] = info
        r["labels"] = sorted(list(r.get("labels") or []) + _fit(r.get("labels") or [], labels, budget),
                             key=lambda x: (int(x["t"]), x.get("degree", 0)))
        made[tf] = {"labels": labels, "sub": info}


def removed_words(off: list, findings: list, tf: str, origin: int | None = None) -> list[str]:
    """ENG-COUNT R1: the counts the rules took out on `tf`, in plain words - a label set off its leg's extreme (R2,
    orthodox_only) and a count the self-review R1 dropped for a broken rule (its ids as the review names them)."""
    from ew_readings import _label_set
    from ew_rules import DIAGONAL
    out, first = [], []
    failed = [g for g in off or [] if g.get("failed")]
    if failed:                                                # R1: the label sets nearest the current position
        start = origin if origin is not None else None
        near = [g for g in failed if start is not None and g["anchors"][0][0] == start] or failed
        last = max(g["anchors"][-1][0] for g in near)
        keep = [g for g in near if g["anchors"][-1][0] == last]
        off = [g for g in off if not g.get("failed")] + keep
    for g in off or []:
        if g.get("failed"):                                   # R1 / R3: a motive / diagonal label set a rule removed
            fam = "diagonal" if g["pattern"] in DIAGONAL else "motive"
            ids = list(dict.fromkeys(PROMPT_RULE[fam][k] for k in g.get("rules") or [] if k in PROMPT_RULE[fam]))
            first.append(f"{form_words(g['pattern'])} ({', '.join(ids) or 'a rule'} broken)")
            continue
        names = _label_set(g["pattern"]) if g.get("pattern") else []
        lab = names[g["k"]] if g["k"] < len(names) else str(g["k"])
        out.append(f"{form_words(g['pattern'])} with {lab} not on its leg's extreme (R2)")
    for f in findings or []:
        if f.get("id") == "R1" and str(f.get("item") or "") == f"count {tf}":
            wrong = str(f.get("wrong") or "")
            form = wrong.split(" ", 1)[0]
            rules = wrong.rsplit(" fails ", 1)[-1] if " fails " in wrong else ""
            first.append(f"{form_words(form)} ({rules})" if rules else form_words(form))
    return list(dict.fromkeys(first + out))[:3]


def form_words(pattern) -> str:
    """A count form in plain words ("leading diagonal", "double three")."""
    return FORM_WORDS.get(pattern, str(pattern or "count").replace("_", " "))


def count_notes(read: dict, ctx: dict) -> None:
    """ENG-COUNT: each timeframe's `count_check` (the drawn count's rule check, R3) and `count_note` (its one "Count:"
    line, R1 / R4). Information only - nothing drawn or planned changes here."""
    drawn, policy = ctx.get("drawn") or {}, ctx["policy"]
    for tf, r in read.items():
        if not isinstance(r, dict):
            continue
        prim = (drawn.get(tf) or {}).get("primary") if isinstance(drawn.get(tf), dict) else None
        check = count_check(as_drawn(prim, r) if prim else None, policy)
        top = tf == ((ctx.get("order") or [None])[0])         # the count is the top timeframe's (one_count)
        removed = removed_words((ctx.get("off_of") or {}).get(tf), (r.get("review") or {}).get("findings"), tf,
                                int(prim["anchors"][0][0]) if prim and prim.get("anchors") else None) if top else []
        r["count_check"] = check
        r["count_note"] = count_line(r, check, removed, tf)


NEXT_WAVE = {"1": "2", "2": "3", "3": "4", "4": "5", "A": "B", "B": "C", "W": "X", "X": "Y"}
TRIANGLE_NEXT = {"A": "B", "B": "C", "C": "D", "D": "E"}
MAP_TEXT = 120                                              # the contract's longest trade-map text


def _px(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"


def trade_map(r: dict) -> list[dict]:
    """AMW-MAP (owner 16 Dec, MAP-Q3 default): the reading's way to a signal in the owner's method order - trend, the
    wave now and the one it leads to, the side, the area, the weakening correction, the commitment candle and READY /
    WAIT - each step {step, ok (True / False / None = information), text}, from the reading and its plan only (no new
    rule; structure words only, no order words)."""
    pl = r.get("plan") or {}
    side = pl.get("side") or r.get("trend")
    out = [{"step": "Trend", "ok": None,
            "text": f"Trend {side} (larger structure)" if side in ("up", "down") else "Trend not read"}]
    w = r.get("wave") or {}
    label = str(w.get("label") or "").rstrip("?")
    if label:
        tri = "triangle" in str(w.get("pattern") or "")
        nxt = (TRIANGLE_NEXT if tri else NEXT_WAVE).get(label)
        state = w.get("state")
        move = r.get("new_move") or {}
        if move.get("wave"):
            text = f"Wave {label} complete: new move {move.get('direction') or ''}, wave {move['wave']} forming".replace("  ", " ")
        elif state == "complete_or_extending":
            dec = r.get("deciding_level")
            text = f"Wave {label} complete or extending" + (f" (decides {_px(float(dec))})" if dec is not None else "")
        elif state == "complete" or nxt is None:
            text = f"Wave {label} {'complete' if state == 'complete' else 'forming'}: then a new move against it"
        else:
            text = f"Wave {label} {state or 'forming'}: then wave {nxt}"
        out.append({"step": "Wave", "ok": None, "text": text})
    if not pl:
        out.append({"step": "Decision", "ok": False, "text": "No plan: no trend side read"})
        return out
    word = pl.get("side")
    out.append({"step": "Side", "ok": None, "text": "Buyer side, with the up trend" if word == "up"
                else "Seller side, with the down trend"})
    band = pl.get("rez") or pl.get("area")
    if band and band.get("low") is not None and band.get("high") is not None:
        out.append({"step": "Area", "ok": bool(pl.get("in_area")),
                    "text": f"Area {_px(float(band['low']))}-{_px(float(band['high']))}: "
                            + ("price reached it" if pl.get("in_area") else "price has not reached it")})
    else:
        out.append({"step": "Area", "ok": False, "text": "No area: the measurements do not agree"})
    weak = pl.get("weakening") or {}
    gone = [t for k, t in (("pattern", "correction pattern not near completion"), ("divergence", "no RSI divergence"),
                           ("slower", "correction not slower")) if weak.get(k) is False]
    out.append({"step": "Weakening", "ok": not gone,
                "text": "Correction losing momentum" if not gone else "Momentum: " + "; ".join(gone)})
    seen = bool((pl.get("commitment") or {}).get("seen"))
    out.append({"step": "Commitment", "ok": seen,
                "text": f"Commitment candle closed {word} out of the area" if seen
                else f"Waiting for a candle closing {word} out of the area"})
    q = pl.get("q4") or {}
    out.append({"step": "Decision", "ok": q.get("status") == "READY", "text": str(q.get("text") or "WAIT")})
    for x in out:
        if len(x["text"]) > MAP_TEXT:
            x["text"] = x["text"][:MAP_TEXT - 3].rstrip(" ;,") + "..."
    return out


def inner_labels(count: dict | None, reading: dict) -> list[dict]:
    """AMW-MAP E1 (owner 16 Dec, MAP-Q1 default): each completed leg of the CURRENT count drawn with its own inner count
    (the leg's read subdivision: ew_topdown.leg_reading - its pattern and anchors) at degree 1, kind "inner", one group
    `g` per leg. A leg is drawn whole or not at all (R9) and only when its subdivision starts and ends exactly on the
    count's anchors; the still-forming last leg keeps its own sub-count (R1). The leg's end label is written beside
    the degree-0 label on that bar ("W (c)")."""
    from ew_readings import _label_set
    if not count or not isinstance(count.get("subdivisions"), list):
        return []
    a = [(int(x[0]), float(x[1])) for x in count["anchors"]]
    subs = count["subdivisions"]
    zero = {int(x["t"]): x for x in reading.get("labels") or [] if x.get("degree") == 0 and x.get("kind") is None}
    out = []
    for k in range(len(a) - 1):
        if k == len(a) - 2 and not count.get("complete"):
            continue                                          # the forming leg: its own sub-count (R1)
        sub = subs[k] if k < len(subs) else None
        if not isinstance(sub, dict) or not sub.get("pattern") or len(sub.get("anchors") or []) < 3:
            continue
        sa = [(int(x[0]), float(x[1])) for x in sub["anchors"]]
        names = _label_set(sub["pattern"])
        if sa[0] != a[k] or sa[-1] != a[k + 1] or len(names) < len(sa) or sa[-1][0] not in zero:
            continue
        leg = [{"t": t, "price": p, "label": minor(names[j]), "degree": 1, "kind": "inner", "g": 100 + k}
               for j, (t, p) in enumerate(sa) if j > 0]
        leg[-1]["beside"] = zero[sa[-1][0]]["label"]
        out += leg
    return out


def provisional_labels(r: dict, tf: str, ctx: dict) -> list[dict]:
    """AMW-MAP E2 (owner 16 Dec, MAP-Q2 default): when the last wave is "complete or extending" (R5), the move from its
    extreme counted on this timeframe's own bars (ew_topdown.after_count, as R11 counts the move after a completed
    correction) and labelled with "?" at degree 0, kind "provisional". The count, its status, the deciding level, Next
    and Invalid do not change. None when R11 already counts that move (new_move / move_points) or fewer than two legs."""
    from types import SimpleNamespace

    import ew_topdown as TD

    if (r.get("wave") or {}).get("state") != "complete_or_extending" or r.get("new_move") or r.get("move_points"):
        return []
    zero = sorted((x for x in r.get("labels") or [] if x.get("degree") == 0 and x.get("kind") is None),
                  key=lambda x: int(x.get("t_live") or x["t"]))
    rows, live = (ctx.get("rows_of") or {}).get(tf) or [], (ctx.get("live_of") or {}).get(tf) or []
    if len(zero) < 2 or len(rows) < 3:
        return []
    end = zero[-1]
    d = -1 if float(end["price"]) > float(zero[-2]["price"]) else 1      # the new move runs against the last wave
    t0 = _end_on(rows, (int(end.get("t_live") or end["t"]), float(end["price"])), _step(rows), d)
    if t0 is None:
        return []
    try:
        mv = new_move(TD.after_count(rows, ctx["policy"], t0, d), [SimpleNamespace(**x) for x in live or rows], d)
    except Exception:  # noqa: BLE001 - no provisional count this read
        return []
    if not mv or len(mv["_anchors"]) < 2:
        return []
    names, last = mv["_names"], int(rows[-1]["t"])
    out = []
    for k, (t, p) in enumerate(mv["_anchors"][1:], start=1):
        x = {"t": min(int(t), last), "price": float(p), "label": f"{names[k] if k < len(names) else k}?", "degree": 0,
             "kind": "provisional", "g": 200}
        if int(t) > last:
            x["t_live"] = int(t)
        out.append(x)
    return out


def _fit(labels: list[dict], extra: list[dict], budget: int) -> list[dict]:
    """The extra layers within the chart's label budget: inner legs dropped whole, the earliest first."""
    extra = list(extra)
    while extra and len(labels) + len(extra) > budget:
        g = min(x["g"] for x in extra if x.get("kind") == "inner") if any(x.get("kind") == "inner" for x in extra) \
            else None
        extra = [x for x in extra if x.get("g") != g] if g is not None else extra[:max(0, budget - len(labels))]
    return extra


def map_layers(read: dict, ctx: dict) -> None:
    """AMW-MAP E1 + E2 on the REVIEWED read (after the self-review, the plan and REV-DRAW's pairing, so neither changes
    them): the inner waves of the one count and its provisional count after a "?" last wave, on the timeframe whose
    count it is, mapped to each smaller chart of that count like its degree-1 labels (a leg / group that has no bar here
    is left out whole)."""
    drawn, rows_of, order = ctx.get("drawn") or {}, ctx.get("rows_of") or {}, ctx.get("order") or []
    budget = int(ctx["policy"].chart_label_budget)
    made: dict = {}                                           # id(count) -> (source timeframe, its extra labels)
    for tf in order:
        r = read.get(tf)
        prim = ((drawn.get(tf) or {}).get("primary")) if isinstance(drawn.get(tf), dict) else None
        if not isinstance(r, dict) or not prim:
            continue
        if id(prim) not in made:
            made[id(prim)] = (tf, inner_labels(prim, r) + provisional_labels(r, tf, ctx))
            extra = made[id(prim)][1]
        else:
            src, labels = made[id(prim)]
            zero_t = {x["label"]: int(x["t"]) for x in r.get("labels") or [] if x.get("degree") == 0}
            extra = []
            for g in dict.fromkeys(x["g"] for x in labels):
                got = _mapped([x for x in labels if x["g"] == g], _step(rows_of[src]), rows_of.get(tf) or [])
                if got is None:
                    continue
                for x in got:
                    if x.get("beside") in zero_t:
                        x["t"] = zero_t[x["beside"]]          # the leg's end stays beside its degree-0 label here
                extra += got
        if extra:
            r["labels"] = sorted(list(r.get("labels") or []) + _fit(r.get("labels") or [], extra, budget),
                                 key=lambda x: (int(x["t"]), x["degree"]))


def classic_lines(read: dict, ctx: dict) -> None:
    """AMW-MAP (owner 16 Dec; prompt v2.9 8f / 8c): each timeframe's classic support / resistance levels and trend lines
    (ew_classic) from its OWN closed bars and swing pivots, inside the relevance range around the price now. They are
    not part of the count (never reviewed or changed by it). A timeframe that fails gets none."""
    from ew_classic import classic
    from ew_plan import relevance
    policy, rows_of, live_of = ctx["policy"], ctx["rows_of"], ctx.get("live_of") or {}
    daily = rows_of.get(policy.daily_timeframe) or []
    for tf, r in read.items():
        rows = rows_of.get(tf)
        if not isinstance(r, dict) or not rows:
            continue
        # this timeframe's price structure at its working degree (the swings its working count is read on), else its
        # key swings
        swings = (ctx.get("work_of") or {}).get(tf) or (ctx.get("swings_of") or {}).get(tf) or []
        last = float((live_of.get(tf) or rows)[-1]["close"])
        try:
            r.update(classic(swings, rows, relevance(daily, last, policy), policy, last=last))
        except Exception:  # noqa: BLE001 - no classic lines this read; the reading stays
            r.update(sr_levels=[], trend_lines=[])


def _read(frames: dict, data: dict | None = None, cutoff: int | None = None, *,
          drop: dict | None = None) -> tuple[dict, dict]:
    """readings() before its self-review: (the read, its context for the review - each timeframe's own closed bars, key
    swings, the policy and the count each timeframe draws). `drop` ({timeframe: {count_key}}): counts the self-review
    removed (AMW-SELFREVIEW R1) - left out of that timeframe's ranked pool, so the next one of the engine's own ranked
    list is drawn."""
    import ew_topdown as TD
    from ew_counts import _row
    from ew_types import Policy
    policy = Policy.from_data(data or {})
    rows_of = {tf: [_row(b) for b in bars if cutoff is None or _row(b)["t"] <= cutoff] for tf, bars in frames.items()}
    order = sorted((tf for tf in rows_of if len(rows_of[tf]) >= 3), key=lambda tf: (-_step(rows_of[tf]), str(tf)))
    from types import SimpleNamespace
    # Owner G0 round 7 F2: the count is re-read on every CLOSED bar - a larger timeframe whose newest bar has not closed
    # yet is checked against the smallest timeframe's closed bars after its own last bar (where price is now): its
    # forming wave's state, extremes and the last price come from these; its structure is read on its own bars only.
    finest = order[-1] if order else None
    live_of = {tf: rows_of[tf] + ([r for r in rows_of[finest] if r["t"] > rows_of[tf][-1]["t"]] if tf != finest else [])
               for tf in order}
    out, context, swings_of, work_of, key_of = {}, None, {}, {}, {}
    drawn: dict = {}
    own_of: dict = {}                                         # AMW-CHECK C18: each timeframe's OWN current count
    off_of: dict = {}                                         # ENG-COUNT R2: the counts left out (labels off extreme)
    ctx = {"rows_of": rows_of, "live_of": live_of, "swings_of": swings_of, "policy": policy, "key_of": key_of,
           "order": order, "drawn": drawn, "work_of": work_of, "own_of": own_of, "off_of": off_of}
    for tf in order:
        rows = rows_of[tf]
        try:
            td = TD.analyze(rows, policy, context=context)
            off_of[tf] = orthodox_only(td, rows).get("_off_extreme") or []   # ENG-COUNT R2: labels on true extremes
            off_of[tf] = off_of[tf] + [dict(g, failed=True) for g in td.get("_failed_forming") or []]
            td["_pool"] = clean_first(td.get("_pool") or [])
            gone = (drop or {}).get(tf) or set()
            if gone:
                td["_pool"] = [c for c in td["_pool"] if count_key(c) not in gone]
                if count_key(td.get("_following")) in gone:
                    td["_following"] = None
                if count_key(td.get("_largest")) in gone:
                    td["_largest"] = None                 # no structure left on this timeframe: the next one draws
            key_of[tf] = count_key(current_of(td)) if td.get("_largest") else None
            # owner G0 round 2b fix 3: the primary and the alternate are weighed among the counts whose legs pass when any
            # does (discrimination re-orders by weight, so the clean-first order alone would be lost there)
            clean = [c for c in td["_pool"] if c and not leg_problems(c, forming=not c.get("complete"))]
            disc = TD.discrimination(clean or td["_pool"], float(rows[-1]["close"]), policy)
            out[tf] = build(td, [SimpleNamespace(**r) for r in live_of[tf]], policy, disc=disc, own_last=int(rows[-1]["t"]),
                            decide=policy.prompt_plan)
            swings_of[tf] = td.get("_key_swings") or []
            work_of[tf] = td.get("_work_swings") or swings_of[tf]
            drawn[tf] = drawn_counts(td, disc, out[tf])
            own_of[tf] = current_of(td) if td.get("_largest") else None
            if td.get("largest"):
                context = {"timeframe": tf, "largest": td["largest"], "following": td.get("following"),
                           "bar_span": _step(rows)}
        except Exception:  # noqa: BLE001, S112 - that timeframe has no reading; the others still have theirs
            continue
    # owner G0 round 2b fix 1: the highest timeframe with a count is the one count of the instrument
    top_tf = next((tf for tf in order if tf in out and out[tf].get("labels")), None)
    if top_tf is not None:
        top = out[top_tf]
        ew = {"up": 1, "down": -1}.get(top.get("trend"), 0)
        q1, info = combined_q1(ew, work_of.get(top_tf) or [], [SimpleNamespace(**r) for r in live_of[top_tf]])
        top["q1"] = info
        if q1 is None:
            # F4: the larger EW structure and the price structure differ - Q1 AMBIGUOUS, both stated, the deciding level.
            # Owner 9 Dec (Q112 answered): the plan is still shown on the EW side - he judges the difference himself
            # (either source can be the wrong one); with an EW range there is no EW side, so no area / plan.
            q1 = ew
            if not ew:
                top.update(trend=None, area=None, _end=None, _done=False)
            top["reasons"] = list(dict.fromkeys(list(top.get("reasons") or []) + ["trend_disagree"]))
            if top.get("status") != "UNVERIFIED":
                top["status"] = "AMBIGUOUS"
            if top.get("deciding_level") is None:
                top["deciding_level"] = info["deciding"]
            lvl = "" if info["deciding"] is None else f", decides {info['deciding']:.2f}"
            top["q1_note"] = f"Trend: EW {info['ew']}, price structure {info['structure']}{lvl}"
        if top.get("_end") is not None:
            trade_side(top, top_tf, order, rows_of, swings_of, policy, q1, live_of)
        shared = None
        for tf in order:
            if tf != top_tf and tf in out and order.index(tf) > order.index(top_tf):
                rows = rows_of[tf]
                one = one_count(top, top_tf, out[tf], int(rows[0]["t"]), _step(rows_of[top_tf]), shared=shared, rows=rows)
                inner = [x for x in one["labels"] if x["degree"] == 1]
                if inner and shared is None:
                    shared = (inner, _step(rows))
                # round 4 fix 5: the ONE count's trend side, measured on this timeframe's own bars and swings
                live = live_of[tf]
                leg = trend_leg(q1, top.get("_anchors") or [], [SimpleNamespace(**r) for r in live])
                one["area"] = action_area(q1, float(live[-1]["close"]), leg, swings_of.get(tf) or [], policy)
                out[tf] = one
                drawn[tf] = drawn.get(top_tf)                  # REV-DRAW: the ONE count drawn on this timeframe
        if top.get("_move"):                                   # R14: the new move drawn on every chart that holds it
            a, used, names = top["_move"]
            for tf in order:
                if tf in out and order.index(tf) >= order.index(top_tf):
                    out[tf]["move_points"] = move_points(a, rows_of[used], rows_of[tf], names)
        if policy.prompt_plan:
            # AMW-PARITY (PAR-D3 / D4): the analyst's plan - worked on the plan timeframe, the commitment candle on the
            # trigger timeframe; each timeframe's own area from its own bars, swings and zones (never merged)
            import ew_plan
            labels_of = {tf: out[tf].get("labels") or [] for tf in order if tf in out}
            zp = (data or {}).get("zone_policy") or {}
            try:
                pl, areas = ew_plan.plan(top, q1, rows_of=rows_of, live_of=live_of, swings_of=swings_of,
                                         labels_of=labels_of, policy=policy,
                                         zone_policy=zp if isinstance(zp, dict) else {}, top_tf=top_tf,
                                         order=[tf for tf in order if tf in out])
            except Exception:  # noqa: BLE001 - no plan this read; the count readings stay (never a lost read)
                pl, areas = None, {}
            if pl and top.get("q1_note"):
                pl["q1_note"] = top["q1_note"]
            for tf in order:
                if tf in out and order.index(tf) >= order.index(top_tf):
                    out[tf]["area"] = areas.get(tf)
                    out[tf]["plan"] = pl
                    out[tf]["commitment"] = ((pl or {}).get("q4") or {}).get("text")
            return out, ctx
        for tf in order:                                       # F3: the plan on every chart of the one count
            if tf in out and order.index(tf) >= order.index(top_tf):
                plan = plan_of(out[tf], q1, [SimpleNamespace(**r) for r in live_of[tf]])
                if plan and out[tf].get("q1_note"):
                    plan["q1_note"] = out[tf]["q1_note"]          # Q112: the difference travels with the plan
                out[tf]["plan"] = plan
                out[tf]["commitment"] = ((plan or {}).get("commitment") or {}).get("text")
    return out, ctx
