"""Prompt 9: additions from "Elliott Wave Principle" (Frost & Prechter) on top of the Gorman & Kennedy base.

Source: trade-data research/books/notes/notes_EWP_FrostPrechter.md (IDs EWP-...). Paraphrased one-line descriptions only.
Precedence (prompt 9): the Gorman & Kennedy rules stay the base - an all-zigzag leading diagonal stays valid (D-R6), a
triangle is never wave 2 (T-R1) and never X of a double / triple three (C-R3).

RULES (ew_rules, discard with ID): E1 EWP-M2, E2 EWP-M3, E3 EWP-M4 (points AND percent, SPLIT kept and weight-reduced),
E4 EWP-C0 (a five never a complete correction), E5 EWP-K2 (at most one zigzag in a double / triple three).
E6 (orthodox ends) and the guides F1-F14 live here. A guide only weights (PASS raises, WARN lowers), never discards or
triggers; every unquantified threshold is a named Policy parameter (references/OPEN_QUESTIONS.md Q51-Q58).
Closed bars only; bar counts only (no day / date / clock logic); no R:R / sizing / order / exit rules.

A guide entry: {"status": PASS | WARN | INSUFFICIENT_DATA, "id": EWP id, "item": F-item, "num": the numbers shown in the
"why" column}. Its key in count["guides"] starts with the F-item and the EWP id, so the why text carries both.
"""
from __future__ import annotations

from typing import Sequence

import ew_fib as fib
from ew_types import FAIL, INSUFFICIENT, PASS, PENDING, WARN, Policy

SOURCE = "EWP notes"
MOTIVE = {"impulse", "extended_1", "extended_3", "extended_5", "truncated"}
DIAGONAL = {"leading", "ending"}
# E4 (EWP-C0): positions that only a corrective (three-wave) structure may fill. A five there is never the complete
# correction (it is its A, or wave 1 of a new trend). A, C, 1, 3, 5 stay open to fives.
CORRECTIVE_POSITIONS = {"2", "4", "B", "D", "E", "X", "W", "Y", "Z", "CORRECTION", "ZZ_B", "FLAT_A", "FLAT_B", "X_DZ",
                        "X_DT", "W_ZZ", "W_DT", "Y_DT", "Z_DT", "FINAL_Y", "FINAL_Z", "TRI_E"}
CORRECTIVE_FORMS = ("zigzag", "flat", "triangle", "double_", "triple_", "combination")
# The guide keys (item + EWP id); ew_likelihood shows each with its "num" in the why column (OUT-1).
KEYS = {
    "F2": "F2 EWP-M8", "F2b": "F2 EWP-M10", "F3pos": "F3 EWP-Z3/F4", "F3flat": "F3 EWP-F2/F3", "F3tri": "F3 EWP-T2",
    "F3ext": "F3 EWP-F4", "F4": "F4 EWP-D8", "F5": "F5 alternation in corrections", "F6": "F6 depth",
    "F7": "F7 EWP-K3/K4", "F8": "F8 time equality", "F9": "F9 wave count", "F10": "F10 w4 vs w2",
    "F11": "F11 EWP-T5", "F13": "F13 A decides the form", "F14": "F14 commodity",
}


def _g(status: str, item: str, ewp_id: str | None = None, num: str | None = None, **detail) -> dict:
    out = {"status": status, "item": item, "source": SOURCE, **detail}
    if ewp_id:
        out["id"] = ewp_id
    if num:
        out["num"] = num
    return out


def _lens(p: Sequence[float]) -> list[float]:
    return [abs(b - a) for a, b in zip(p, p[1:])]


def _about(a: float, b: float, band: float) -> bool:
    ref = max(abs(a), abs(b))
    return ref > 0 and abs(a - b) <= band * ref


def _r(x: float | None, k: int = 3) -> float | None:
    return None if x is None else round(float(x), k)


def is_motive(pattern) -> bool:
    return str(pattern) in MOTIVE or str(pattern) in DIAGONAL


def is_corrective(pattern) -> bool:
    return str(pattern or "").startswith(CORRECTIVE_FORMS)


def leg_forms(count: dict) -> dict[int, dict]:
    """The count's read lower-degree legs: {leg number: {"waves", "pattern", "anchors"}} (unread legs omitted). The leg
    number is the entry's position in the list when the list has one entry per leg (a single leg read on its own carries
    "leg": 1 from its one-leg probe), else the entry's own "leg". A composed leg's run (count["composition"]) wins."""
    subs = count.get("subdivisions")
    out = {}
    if isinstance(subs, list):
        per_leg = len(subs) == len(count.get("anchors") or []) - 1
        for k, entry in enumerate(subs):
            if isinstance(entry, dict) and (per_leg or entry.get("leg")):
                out[k + 1 if per_leg else int(entry["leg"])] = entry
    for entry in count.get("composition") or []:
        if isinstance(entry, dict) and entry.get("leg"):
            out[int(entry["leg"])] = {**out.get(int(entry["leg"]), {}), **entry}
    return out


def complexity(entry: dict | None) -> int | None:
    """How many legs a read leg subdivides into, counting nested composed legs (a zigzag whose b is a flat: 3 + 2)."""
    if not entry or not entry.get("anchors"):
        return None
    return len(entry["anchors"]) - 1 + sum((complexity(c) or 1) - 1 for c in entry.get("composition") or [])


# ---- E3 (EWP-M4): wave 3 never the shortest, in points AND in percent -----------------------------------------------

def percent_lengths(prices: Sequence[float]) -> list[float] | None:
    """Each leg as a fraction of its own start price (None when a start price is not positive)."""
    if any(float(v) <= 0 for v in prices[:-1]):
        return None
    return [abs(b - a) / a for a, b in zip(prices, prices[1:])]


def shortest_outcome(points: str | None, percent: str | None) -> str | None:
    """E3: both PASS = PASS, both FAIL = FAIL, one of each = SPLIT (kept, flagged, weight x Policy.split_penalty)."""
    if points is None or percent is None:
        return points if percent is None else percent
    if points == percent:
        return points
    return "SPLIT"


# ---- E4 (EWP-C0): a correction never ends with a five ---------------------------------------------------------------

def labels_after_motive(moves: Sequence[int]) -> dict:
    """The legs after a completed motive move, each given as its wave count (5 or 3), all against the motive trend except
    the alternating B legs. A five first is A (or wave 1 of a new trend) and never the complete correction; a following
    three is B; a five after A-B is C (zigzag complete). A three first may already be the whole correction (POSSIBLE)."""
    moves = [int(m) for m in moves]
    if not moves:
        return {"labels": [], "correction_complete": "NO", "id": "EWP-C0"}
    if moves[0] == 5:
        labels = ["A or 1"] + ["B", "C"][:len(moves) - 1]
        if len(moves) >= 2 and moves[1] != 3:
            return {"labels": labels, "correction_complete": "NO", "id": "EWP-C0",
                    "reason": "a five after a five is not B: the first five is wave 1 of a new trend"}
        done = len(moves) >= 3 and moves[2] == 5
        if done:
            labels[0] = "A"
        return {"labels": labels, "correction_complete": "YES" if done else "NO", "id": "EWP-C0",
                "reason": "zigzag A-B-C complete" if done else "a five against the trend is A (or 1), never the whole "
                                                               "correction"}
    return {"labels": ["A or the whole correction"] + ["B", "C"][:len(moves) - 1], "correction_complete": "POSSIBLE",
            "id": "EWP-C0", "reason": "a three may be the complete correction (corrective form)"}


def phase_overlap(count: dict, larger: dict, k: int, policy: Policy | None = None) -> dict:
    """F14: does the five (leg k of the larger count) end beyond the end of the larger count's previous leg in the same
    direction (a new high / low)? "Bull and bear phases may overlap (a complete five need not make a new high)" for
    Policy.instrument_class "commodity". Context only: the order gives it no weight, and no rule demands a new
    extreme, so nothing is discarded or re-weighted by it."""
    a = larger["anchors"]
    if k < 3:
        return {"new_extreme": None, "note": "no previous same-direction leg in the larger reading"}
    d = 1 if count["anchors"][-1][1] > count["anchors"][0][1] else -1
    prev = float(a[k - 2][1])
    new = d * (float(count["anchors"][-1][1]) - prev) > 0
    out = {"new_extreme": new, "previous_end": prev}
    if not new:
        commodity = policy is not None and policy.instrument_class == "commodity"
        out["note"] = ("F14 commodity: bull and bear phases may overlap - a complete five need not make a new extreme"
                       if commodity else "no new extreme beyond the previous same-direction leg (the larger reading "
                                         "decides)")
    return out


def five_position(count: dict | None, larger: Sequence[dict] | None, policy: Policy | None = None) -> dict | None:
    """E4: a five-wave count may state the larger trend only after its position in the next larger reading is checked
    (prompt 6 G2). Returns None for a count that is not a complete five. F14: the placement also says whether the
    five made a new extreme beyond the larger count's previous same-direction leg (phase_overlap)."""
    if not count or not is_motive(count.get("pattern")) or len(count.get("anchors") or []) != 6:
        return None
    got = _five_position(count, larger)
    if got.get("_larger") is not None:
        got["phase"] = phase_overlap(count, got["_larger"], got["_k"], policy)
    return {k: v for k, v in got.items() if not k.startswith("_")}


def _five_position(count: dict, larger: Sequence[dict] | None) -> dict:
    a0, a1 = count["anchors"][0][0], count["anchors"][-1][0]
    for c in larger or []:
        if c.get("status") == FAIL:
            continue
        times = [x[0] for x in c["anchors"]]
        for k, (t0, t1) in enumerate(zip(times, times[1:]), start=1):
            if t0 != a0 or t1 != a1:
                continue
            return {**_placed(c, k, len(times)), "_larger": c, "_k": k}
    return {"id": "EWP-C0", "role": "A or 1 (not placed in the larger reading)", "trend_call": "NOT_UNTIL_NESTED",
            "correction_complete": "NO"}


def _placed(c: dict, k: int, n_times: int) -> dict:
    """E4: the five as leg k of the larger count c (n_times anchors)."""
    last = k == n_times - 1
    if is_corrective(c["pattern"]):
        if last:
            return {"id": "EWP-C0", "role": f"last leg of a larger {c['pattern']}", "trend_call":
                    "LARGER_READING_DECIDES", "correction_complete": "YES (larger degree)",
                    "note": "the five ends a larger correction: no new trend from it alone"}
        return {"id": "EWP-C0", "role": f"leg {k} of a larger {c['pattern']}", "trend_call": "LARGER_READING_DECIDES",
                "correction_complete": "NO"}
    if last:
        return {"id": "EWP-C0", "role": f"wave {k} (last) of a larger {c['pattern']}",
                "trend_call": "LARGER_READING_DECIDES", "correction_complete": "NO",
                "note": "a five can be the last leg of a larger structure"}
    return {"id": "EWP-C0", "role": f"wave {k} of a larger {c['pattern']}", "trend_call": "ALLOWED",
            "correction_complete": "NO"}


def after_motive(swings: Sequence, policy: Policy, newest: int | None = None) -> dict | None:
    """E4 / K-E4 in the engine: the moves after a complete motive move, read on one reading's swings with the book's
    rules (ew_compose.Composer, the same judge as the counts): a complete impulse, then a five against it (impulse /
    leading diagonal, the "A" position) and then a three (any corrective form, the B-of-a-zigzag position) that ends
    at one of the `newest` newest swings (default Policy.after_motive_newest). The five is "A or 1" (never a complete
    correction) and the three is "B" (labels_after_motive, EWP-C0). The shortest such legs are taken (the lowest
    degree that reads), searched from the newest swing back. None when no such sequence reads. Closed swings only."""
    from ew_compose import CORR, MOT, Composer
    sw = list(swings)
    n = len(sw)
    if n < 14:
        return None
    newest = int(policy.after_motive_newest if newest is None else newest)
    comp = Composer(sw, policy)
    depth = max(1, int(policy.max_compose_depth))
    cap = int(policy.compose_max_legs)
    for k in range(n - 1, max(n - 1 - newest, 12), -1):
        for j in range(k - 3, 9, -2):
            if k - j > cap:
                break
            three = comp.reading(j, k, CORR, "ZZ_B", depth)
            if three is None:
                continue
            for i in range(j - 5, 4, -2):
                if j - i > cap:
                    break
                five = comp.reading(i, j, MOT, "A", depth)
                if five is None:
                    continue
                for h in range(i - 5, -1, -2):
                    if i - h > cap:
                        break
                    motive = comp.reading(h, i, MOT, "3", depth)
                    if motive is None:
                        continue
                    lab = labels_after_motive([5, 3])
                    px = lambda r: [float(a[1]) for a in r["anchors"]]          # noqa: E731
                    return {"id": "EWP-C0", "motive": {"pattern": motive["pattern"], "prices": px(motive),
                                                       "t": (sw[h].t, sw[i].t)},
                            "five": {"pattern": five["pattern"], "prices": px(five), "t": (sw[i].t, sw[j].t),
                                     "label": lab["labels"][0]},
                            "three": {"pattern": three["pattern"], "prices": px(three), "t": (sw[j].t, sw[k].t),
                                      "label": lab["labels"][1]},
                            "correction_complete": lab["correction_complete"], "reason": lab["reason"]}
    return None


# ---- E6: orthodox ends --------------------------------------------------------------------------------------------

def orthodox_pivots(count: dict) -> list[dict]:
    """E6: every anchor with its price and its orthodox role. A pattern's orthodox ends are its first and last anchors
    (the end of a truncated 5, the start of A of an expanded flat, the end of Y of a combination); an interior anchor
    beyond them in price (the wave-3 end above a truncated 5, an expanded flat's B beyond A's start, a W end beyond Y's
    end) is a price extreme that is NOT orthodox and is never a measuring point for the next structure. While the last
    leg is still forming (count["complete"] is False) only an anchor beyond the start is judged."""
    anchors = count.get("anchors") or []
    if len(anchors) < 2:
        return []
    p = [float(a[1]) for a in anchors]
    # A count whose last leg is still forming has no orthodox end yet: only the start side is judged then.
    done = count.get("complete") is not False
    d = 1 if p[-1] >= p[0] else -1
    out = []
    for k, a in enumerate(anchors):
        end = k in (0, len(anchors) - 1)
        extreme = (p[k] == max(p) or p[k] == min(p))
        before_start = (p[k] - p[0]) * d < 0                           # beyond the start, against the net direction
        after_end = done and (p[k] - p[-1]) * d > 0                     # beyond the (orthodox) end
        beyond = not end and extreme and (before_start or after_end)
        out.append({"t": a[0], "price": p[k], "role": "start" if k == 0 else "end" if k == len(anchors) - 1 else
                    f"P{k}", "orthodox": end or not beyond, "price_extreme": extreme,
                    "non_orthodox_extreme": beyond})
    return out


def orthodox_end(count: dict) -> tuple[int, float] | None:
    """(t, price) of the count's orthodox end (its last anchor)."""
    a = count.get("anchors") or []
    return (a[-1][0], float(a[-1][1])) if a else None


def depth_from_orthodox(motive_start: float, orthodox_top: float, correction_end: float) -> float:
    """E6 / K-E6: the correction's depth as a fraction of the motive, measured from the motive's orthodox end."""
    return abs(orthodox_top - correction_end) / abs(orthodox_top - motive_start)


def measure_point(count: dict, d: int, complete: bool = True) -> tuple[int, float] | None:
    """E6: the (t, price) a measurement of this structure ends at (its depth, retracement, time span, velocity). Once
    the structure is complete: its orthodox end (orthodox_end) - never a non-orthodox price extreme (a combination's W
    end beyond Y's end, a triangle's A end, a running flat's A end). While its last leg is still forming there is no
    orthodox end yet (orthodox_pivots judges only the start side then): the extreme so far in its direction d."""
    if complete:
        return orthodox_end(count)
    a = count.get("anchors") or []
    if not a:
        return None
    k = max(range(len(a)), key=lambda i: (d * float(a[i][1]), -i))
    return (a[k][0], float(a[k][1]))


def signed_depth(prior: tuple[float, float], end: float) -> float:
    """E6: depth_from_orthodox of a correction ending at `end` against the corrected wave prior = (start, orthodox
    end); negative when the correction ended beyond the corrected wave's end (it did not retrace it)."""
    dep = depth_from_orthodox(prior[0], prior[1], end)
    return dep if (prior[1] - prior[0]) * (prior[1] - end) >= 0 else -dep


# ---- F1 (EWP-M9): relabel a failing impulse as 1-2, i-ii -----------------------------------------------------------

RELABEL_FAILS = {"wave_4_territory", "wave_3_not_shortest", "wave_3_not_shortest_pct"}


def relabel_1_2_i_ii(prices: Sequence[float]) -> dict:
    """F1: P0..P4 read as 1, 2, i, ii (an extended 3 in the making). Rules: 2 not beyond the start of 1 (I-R1), ii not
    beyond the start of i (I-R1 at the lower degree), i beyond the end of 1 is not required (wave 3 forming)."""
    p = [float(x) for x in prices[:5]]
    if len(p) < 5:
        return {"status": INSUFFICIENT, "labels": []}
    d = 1 if p[1] > p[0] else -1
    rules = {"wave_2_origin": PASS if d * (p[2] - p[0]) > 0 else FAIL,
             "i_direction": PASS if d * (p[3] - p[2]) > 0 else FAIL,
             "ii_origin": PASS if d * (p[4] - p[2]) > 0 else FAIL}
    return {"labels": ["1", "2", "i", "ii"], "rules": rules, "id": "EWP-M9", "item": "F1",
            "status": FAIL if FAIL in rules.values() else PASS}


def relabel_candidates(pool: list[dict], judge) -> list[dict]:
    """F1: for every impulse count that fails only on wave 4 overlapping wave 1 and / or wave 3 being the shortest, add
    the "1-2, i-ii" alternate: waves 1 and 2 complete, wave 3 forming from P2 with its own i (P3) and ii (P4). The new
    count is judged by `judge` (anchors P0-P2, wave 3 forming) and carries the lower-degree i / ii labels."""
    out, seen = [], set()
    for c in pool:
        if c.get("pattern") not in MOTIVE or c.get("status") != FAIL or len(c.get("anchors") or []) < 5:
            continue
        failed = {k for k, v in (c.get("rules") or {}).items() if v == FAIL}
        if not failed or not failed <= RELABEL_FAILS:
            continue
        rel = relabel_1_2_i_ii([a[1] for a in c["anchors"][:5]])
        if rel["status"] != PASS:
            continue
        key = tuple(a[0] for a in c["anchors"][:5])
        if key in seen:
            continue
        seen.add(key)
        base = {k: v for k, v in c.items() if k in ("direction", "degree", "position")}
        cand = {"pattern": "impulse", "subtype": None, **base, "anchors": [tuple(a) for a in c["anchors"][:3]],
                "rules": {}, "status": PENDING, "guides": {}, "score": 0.0, "invalidation": None,
                "confirmation": None, "live_limits": [], "subdivisions": "UNVERIFIED", "projections": [],
                "warnings": []}
        judged = judge(cand, False)
        if judged.get("status") == FAIL:
            continue
        judged["ewp_relabel"] = {"id": "EWP-M9", "item": "F1", "labels": rel["labels"],
                                 "inner": [tuple(a) for a in c["anchors"][2:5]], "from_failed": sorted(failed),
                                 "rules": rel["rules"]}
        judged["explained_t"] = c["anchors"][4][0]
        out.append(judged)
    return out


# ---- guides --------------------------------------------------------------------------------------------------------

def extension_expect(p: Sequence[float], pattern: str, extended: int | None, policy: Policy) -> dict:
    """F2 (EWP-M7 / M8): waves 1 and 3 about equal (Policy.equal_band) -> wave 5 extended expected; wave 3 extended ->
    wave 5 about wave 1 (else .618 x wave 1, within Policy.fib_fit_tolerance of wave 1)."""
    if len(p) < 4:
        return _g(INSUFFICIENT, "F2", "EWP-M8", reason="needs waves 1 and 3")
    L = _lens(p)
    w1, w3 = L[0], L[2]
    if _about(w1, w3, policy.equal_band):
        num = f"w3/w1 {w3 / w1:.2f}"
        if pattern == "extended_5" or extended == 5:
            return _g(PASS, "F2", "EWP-M8", num, expect="wave 5 extended")
        if pattern in ("extended_1", "extended_3") or extended in (1, 3):
            return _g(WARN, "F2", "EWP-M8", num, expect="wave 5 extended")
        return _g(INSUFFICIENT, "F2", "EWP-M8", num, expect="wave 5 extended")
    if (pattern == "extended_3" or extended == 3) and len(p) >= 6:
        w5, tol = L[4], policy.fib_fit_tolerance
        if tol is None:
            return _g(INSUFFICIENT, "F2", "EWP-M8", reason="fib_fit_tolerance unset")
        err = min(abs(w5 - w1), abs(w5 - .618 * w1)) / w1
        return _g(PASS if err <= tol else WARN, "F2", "EWP-M8", f"w5/w1 {w5 / w1:.2f}", expect="w5 = w1 or .618 w1")
    return _g(INSUFFICIENT, "F2", "EWP-M8", reason="no stated expectation")


def wave5_after_extended_3(p: Sequence[float], d: int) -> list[dict]:
    """F2 / K-E8: wave 3 extended -> wave 5 = 1.0 and .618 x wave 1 from the end of 4 (ew_fib.wave5_levels)."""
    return fib.wave5_levels(p, d, extended=3)[-2:] if len(p) >= 5 else []


def third_of_third(subwaves: dict, extended: int | None) -> dict:
    """F2 (EWP-M10): the third of an extended third usually extends - wave 3's own subwave 3 is its longest motive subwave."""
    sub = [float(a[1]) for a in (subwaves or {}).get(3, [])]
    if extended != 3 or len(sub) < 6:
        return _g(INSUFFICIENT, "F2", "EWP-M10", reason="needs an extended wave 3 with its subwaves")
    L = _lens(sub)
    ok = L[2] >= max(L[0], L[4])
    return _g(PASS if ok else WARN, "F2", "EWP-M10", f"iii/max(i,v) {L[2] / max(L[0], L[4]):.2f}")


def position_form(pattern: str, subtype: str | None, legs: dict, extended: int | None) -> dict:
    """F3 (EWP-Z3 / F4 / F2 / F3 / T2) as guides on a motive count's read wave-2 / wave-4 forms."""
    out = {}
    f2 = str((legs.get(2) or {}).get("pattern") or "")
    f4 = str((legs.get(4) or {}).get("pattern") or "")
    if f2 or f4:
        good = (f2 == "" or "zigzag" in f2) and (f4 == "" or "flat" in f4 or "triangle" in f4)
        bad = "flat" in f2 or "zigzag" in f4
        out[KEYS["F3pos"]] = _g(WARN if bad else PASS if good else INSUFFICIENT, "F3", "EWP-Z3/F4",
                                f"w2 {f2 or '-'}, w4 {f4 or '-'}")
    if extended in (1, 3, 5):
        near = {2: (1, 3), 4: (3, 5)}
        flats = [k for k, f in ((2, f2), (4, f4)) if "flat" in f]
        if flats:
            ok = any(extended in near[k] for k in flats)
            out[KEYS["F3ext"]] = _g(PASS if ok else WARN, "F3", "EWP-F4", f"flat in {flats}, extended {extended}")
    return out


def correction_prior(pattern: str, subtype: str | None, position: str | None) -> dict:
    """F3 on a correction's own form: in wave 2 a zigzag is more likely than a flat, in wave 4 a flat / triangle more
    than a zigzag (EWP-Z3 / F4); an expanded flat more frequent than a regular one (EWP-F2); a running flat very rare
    (EWP-F3: WARN, and ew_counts.rank never makes it the primary while another count passes); a running triangle
    common (EWP-T2)."""
    out = {}
    name, sub = str(pattern or ""), str(subtype or "")
    pos = str(position or "")
    if pos in ("2", "4") and is_corrective(name):
        zz = name.endswith("zigzag")
        sideways = "flat" in name or "triangle" in name
        ok = zz if pos == "2" else sideways
        bad = sideways if pos == "2" else zz
        if ok or bad:
            out[KEYS["F3pos"]] = _g(PASS if ok else WARN, "F3", "EWP-Z3/F4", f"wave {pos} {name}")
    if name == "flat" or "flat" in sub:
        if "running" in sub:
            out[KEYS["F3flat"]] = _g(WARN, "F3", "EWP-F3", "running flat (very rare)", never_primary=True)
        elif "expanded" in sub:
            out[KEYS["F3flat"]] = _g(PASS, "F3", "EWP-F2", "expanded flat (more frequent)")
        elif "regular" in sub:
            out[KEYS["F3flat"]] = _g(WARN, "F3", "EWP-F2", "regular flat (less frequent than expanded)")
    if "triangle" in name and "running" in sub:
        out[KEYS["F3tri"]] = _g(PASS, "F3", "EWP-T2", "running triangle (common)")
    return out


def diagonal_vs_series(p: Sequence[float], x: Sequence[int | None], policy: Policy) -> dict:
    """F4 (EWP-D8): a leading diagonal's fifth subwave slower than its third (points per bar, ratio <=
    Policy.slowdown_ratio) -> the diagonal; speed increasing -> a series of 1-2s."""
    if len(p) < 6 or len(x) < 6 or any(v is None for v in x[2:6]) or x[3] <= x[2] or x[5] <= x[4]:
        return _g(INSUFFICIENT, "F4", "EWP-D8", reason="needs waves 3 and 5 with bar positions")
    v3 = abs(p[3] - p[2]) / (x[3] - x[2])
    v5 = abs(p[5] - p[4]) / (x[5] - x[4])
    ratio = v5 / v3 if v3 else None
    if ratio is None:
        return _g(INSUFFICIENT, "F4", "EWP-D8", reason="wave 3 has no speed")
    slow = ratio <= policy.slowdown_ratio
    return _g(PASS if slow else WARN, "F4", "EWP-D8", f"v5/v3 {ratio:.2f}",
              favours="leading diagonal" if slow else "series of 1-2s", ratio=_r(ratio))


def corrective_alternation(form_a: str | None, form_b: str | None, legs_a: int | None = None,
                           legs_b: int | None = None) -> dict:
    """F5: within a correction, A a flat -> B a zigzag more likely, and vice versa; A a simple zigzag -> B a more complex
    zigzag (a double / triple zigzag, or a zigzag that subdivides into more legs than A: `legs_a` / `legs_b`)."""
    a, b = str(form_a or ""), str(form_b or "")
    if not a or not b:
        return _g(INSUFFICIENT, "F5", None, reason="A or B form not read")
    fa, fb = ("flat" in a), ("flat" in b)
    za, zb = a.endswith("zigzag"), b.endswith("zigzag")
    if fa and zb or za and fb:
        return _g(PASS, "F5", None, f"A {a}, B {b}")
    if a == "zigzag" and zb:
        if b.startswith(("double_", "triple_")):
            return _g(PASS, "F5", None, f"A {a}, B {b} (more complex)")
        if legs_a is None or legs_b is None:
            return _g(INSUFFICIENT, "F5", None, f"A {a}, B {b}", reason="complexity not read")
        return _g(PASS if legs_b > legs_a else WARN, "F5", None, f"A zigzag {legs_a} legs, B zigzag {legs_b} legs")
    if fa and fb:
        return _g(WARN, "F5", None, f"A {a}, B {b}")
    return _g(INSUFFICIENT, "F5", None, f"A {a}, B {b}")


def a_decides_form(pattern: str, a_waves: int | None) -> dict:
    """F13: a five-wave A -> zigzag more likely; a three-wave A -> flat or triangle more likely."""
    if a_waves not in (3, 5):
        return _g(INSUFFICIENT, "F13", None, reason="A's wave count not read")
    zz = str(pattern).endswith("zigzag")
    side = "flat" in str(pattern) or "triangle" in str(pattern)
    if not zz and not side:
        return _g(INSUFFICIENT, "F13", None, reason="not a zigzag / flat / triangle")
    ok = zz if a_waves == 5 else side
    return _g(PASS if ok else WARN, "F13", None, f"A in {a_waves}")


def depth_targets(impulse: Sequence[float], extended: int | None) -> list[dict]:
    """F6: depth targets of the correction after a complete impulse P0..P5. Wave 1 extended -> the end of wave 2 (EWP
    depth refinement); after any extension the prior fourth-wave area (a flat / triangle may stop just short of it)."""
    p = [float(v) for v in impulse]
    if len(p) < 6:
        return []
    out = [{"name": "prior fourth-wave area", "low": min(p[3], p[4]), "high": max(p[3], p[4]), "price": p[4]}]
    if extended == 1:
        out.insert(0, {"name": "end of wave 2 (wave 1 extended)", "low": p[2], "high": p[2], "price": p[2]})
    return out


def depth_refinement(pattern: str, corr_end: float, impulse: Sequence[float] | None, extended: int | None,
                     position: str | None, policy: Policy) -> dict:
    """F6 as a guide on a correction after a complete impulse: wave 1 extended -> ends near the end of wave 2 (within
    Policy.fib_fit_tolerance x the impulse); a flat / triangle after an extension -> stops at or just short of the prior
    fourth-wave area (not beyond it); a second-wave zigzag -> reaches the second-wave area of the lesser degree."""
    if not impulse or len(impulse) < 6 or policy.fib_fit_tolerance is None:
        return _g(INSUFFICIENT, "F6", None, reason="no complete prior impulse")
    p = [float(v) for v in impulse]
    d = 1 if p[5] > p[0] else -1
    size = abs(p[5] - p[0])
    tol = policy.fib_fit_tolerance * size
    name = str(pattern)
    if extended == 1:
        ok = abs(corr_end - p[2]) <= tol
        return _g(PASS if ok else WARN, "F6", None, f"end {corr_end:g} vs wave-2 end {p[2]:g}", target=p[2])
    if extended in (3, 5) and ("flat" in name or "triangle" in name):
        far = min(p[3], p[4]) if d > 0 else max(p[3], p[4])      # the far edge of the prior fourth-wave area
        ok = d * (corr_end - far) >= -tol
        return _g(PASS if ok else WARN, "F6", None, f"end {corr_end:g} vs fourth area edge {far:g}", target=far)
    if str(position) == "2" and name.endswith("zigzag"):
        # The third refinement is judged where the wave-2 zigzag and the wave it corrects are both known: on the
        # reading-matrix rows of a wave-2 span (lesser_second_wave via ew_matrix, with wave 1's own wave (ii)).
        return _g(INSUFFICIENT, "F6", None, reason="judged on the wave-2 matrix rows (lesser_second_wave)")
    return _g(INSUFFICIENT, "F6", None, reason="no refinement applies")


def lesser_second_wave(form: str, corr_end: float, corrected: tuple[float, float], ii_end: float | None,
                       policy: Policy) -> dict:
    """F6 (third refinement): a zigzag that is a second wave may reach the second-wave area of lesser degree - the end
    of wave (ii) inside the wave it corrects (`ii_end`, read from that wave's own five subwaves). PASS when the zigzag's
    end reaches that area (short of it by at most Policy.fib_fit_tolerance x the corrected wave, or beyond it), WARN
    when it stops short. Other forms / no (ii) read: INSUFFICIENT (not weighed)."""
    if ii_end is None or not str(form).endswith("zigzag") or policy.fib_fit_tolerance is None \
            or corrected[0] == corrected[1]:
        return _g(INSUFFICIENT, "F6", None, reason="not a wave-2 zigzag with the lesser wave (ii) read")
    d = 1 if corrected[1] > corrected[0] else -1
    tol = policy.fib_fit_tolerance * abs(corrected[1] - corrected[0])
    ok = d * (ii_end - corr_end) >= -tol
    return _g(PASS if ok else WARN, "F6", None, f"end {corr_end:g} vs lesser wave-2 end {ii_end:g}", target=ii_end)


def dz_vs_combination(pattern: str, p: Sequence[float], prior: tuple[float, float] | None, policy: Policy) -> dict:
    """F7 (EWP-K3 / K4, prompt 7 T2): the first simple pattern W shallow in price (W / prior < Policy.shallow_pr) -> a
    double zigzag (price not yet enough); W already an adequate correction and Y continues sideways (Y's end not beyond
    W's end by more than Policy.combination_sideways x W) -> a combination (time extends)."""
    name = str(pattern)
    if not name.startswith(("double_", "triple_")) or len(p) < 4 or not prior or prior[0] == prior[1]:
        return _g(INSUFFICIENT, "F7", "EWP-K3/K4", reason="needs W, X, Y and the corrected wave")
    w = abs(p[1] - p[0])
    pr = w / abs(prior[1] - prior[0])
    d = 1 if p[1] > p[0] else -1
    sideways = d * (p[3] - p[1]) <= policy.combination_sideways * w
    want = "double_zigzag" if pr < policy.shallow_pr else "combination" if sideways else None
    if want is None:
        return _g(INSUFFICIENT, "F7", "EWP-K3/K4", f"W/prior {pr:.2f}")
    ok = name.endswith("zigzag") if want == "double_zigzag" else name.endswith("three")
    return _g(PASS if ok else WARN, "F7", "EWP-K3/K4", f"W/prior {pr:.2f}, favours {want}")


def time_equality(p: Sequence[float], x: Sequence[int | None], extended: int | None, policy: Policy) -> dict:
    """F8: the two non-extended motive waves tend to equal duration in bars (within Policy.equal_band, or .618)."""
    if len(p) < 6 or extended not in (1, 3, 5) or len(x) < 6 or any(v is None for v in x):
        return _g(INSUFFICIENT, "F8", None, reason="needs a complete impulse with one extended wave and bar positions")
    bars = {1: x[1] - x[0], 3: x[3] - x[2], 5: x[5] - x[4]}
    a, b = [bars[k] for k in (1, 3, 5) if k != extended]
    if min(a, b) <= 0:
        return _g(INSUFFICIENT, "F8", None, reason="zero-bar wave")
    ratio = min(a, b) / max(a, b)
    ok = ratio >= 1 - policy.equal_band or abs(ratio - .618) <= policy.equal_band
    return _g(PASS if ok else WARN, "F8", None, f"bars {a} / {b}", ratio=_r(ratio))


def triangle_apex(points: Sequence[tuple[int, float]], policy: Policy) -> dict | None:
    """F8: the bar where a contracting triangle's A-C and B-D lines meet, as a time window (prompt 7 T1 band). points =
    (bar, price) for the start of A and the ends of A..D (or E)."""
    if len(points) < 5:
        return None
    (xa, ya), (xb, yb), (xc, yc), (xd, yd) = points[1], points[2], points[3], points[4]
    if xc == xa or xd == xb:
        return None
    s1, s2 = (yc - ya) / (xc - xa), (yd - yb) / (xd - xb)
    if s1 == s2:
        return None
    xm = (yb - s2 * xb - ya + s1 * xa) / (s1 - s2)
    if xm <= xd:
        return None                                       # the lines diverge (expanding) or meet in the past
    import ew_time as T
    half = T.band(xm - points[0][0], policy)
    return {"bar": round(xm, 1), "half": half, "item": "F8", "kind": "apex time window"}


def leg_overlaps(prices: Sequence[float]) -> int:
    """F9: how many legs share price range with the leg three before them (leg k vs leg k-3; e.g. wave 4 vs wave 1)."""
    L = list(zip(prices, prices[1:]))
    n = 0
    for k in range(3, len(L)):
        a, b = sorted(L[k]), sorted(L[k - 3])
        if a[0] < b[1] and b[0] < a[1]:
            n += 1
    return n


def wave_count_evidence(n_legs: int, overlaps: int, policy: Policy) -> str | None:
    """F9: 9 / 13 / 17 legs with few overlaps (<= Policy.few_overlaps) = MOTIVE evidence; 7 / 11 / 15 legs with many
    (more than few_overlaps) = CORRECTIVE evidence; anything else = None."""
    if n_legs in (9, 13, 17) and overlaps <= policy.few_overlaps:
        return "MOTIVE"
    if n_legs in (7, 11, 15) and overlaps > policy.few_overlaps:
        return "CORRECTIVE"
    return None


def finer_prices(count: dict) -> list[float] | None:
    """The count's pivots at the finest read degree (each composed / read leg replaced by its own anchors)."""
    anchors = count.get("anchors") or []
    if len(anchors) < 2:
        return None
    legs = leg_forms(count)
    comp = {int(c.get("leg") or 0): c for c in count.get("composition") or [] if isinstance(c, dict)}
    out = [float(anchors[0][1])]
    for k in range(1, len(anchors)):
        sub = comp.get(k) or legs.get(k)
        run = [float(a[1]) for a in (sub or {}).get("anchors") or []]
        if len(run) >= 3 and run[0] == out[-1] and run[-1] == float(anchors[k][1]):
            out += run[1:]
        else:
            out.append(float(anchors[k][1]))
    return out


def wave_count_guide(count: dict, fam: str, policy: Policy) -> dict:
    """F9 as a guide (diagonals excepted)."""
    if fam == "diagonal":
        return _g(INSUFFICIENT, "F9", None, reason="diagonals are hybrids")
    p = finer_prices(count)
    if not p:
        return _g(INSUFFICIENT, "F9", None, reason="no legs")
    n, ov = len(p) - 1, leg_overlaps(p)
    ev = wave_count_evidence(n, ov, policy)
    if ev is None:
        return _g(INSUFFICIENT, "F9", None, f"{n} legs, {ov} overlaps")
    motive = fam == "impulse"
    ok = motive if ev == "MOTIVE" else not motive
    return _g(PASS if ok else WARN, "F9", None, f"{n} legs, {ov} overlaps -> {ev.lower()}")


def w4_vs_w2(p: Sequence[float], policy: Policy) -> dict:
    """F10: wave 4 vs wave 2 in price range: equal or a Fibonacci ratio (.618 / 1.618) within fib_fit_tolerance."""
    if len(p) < 5 or policy.fib_fit_tolerance is None:
        return _g(INSUFFICIENT, "F10", None, reason="needs waves 2 and 4")
    L = _lens(p)
    r = L[3] / L[1] if L[1] else None
    if r is None:
        return _g(INSUFFICIENT, "F10", None, reason="zero wave 2")
    ok = any(abs(r - k) <= policy.fib_fit_tolerance * max(1.0, k) for k in (1.0, .618, 1.618, .382, 2.618))
    return _g(PASS if ok else WARN, "F10", None, f"w4/w2 {r:.2f}")


def golden_division(p0: float, p3: float, p4: float, d: int, extended5: bool | None, p4_extreme: float | None = None) -> list[dict]:
    """F10 / K-E11: wave 4 divides the impulse at the golden section; the later part is .382 of the total when wave 5 is
    not extended, .618 when it is; the dividing point is wave 4's start, end or extreme (2-3 clustered targets).
    later = r x total  ->  P5 = (anchor - r x P0) / (1 - r) in the motive direction."""
    r = .618 if extended5 else .382
    out = []
    pts = [("4's start", p3), ("4's end", p4)] + ([("4's extreme", p4_extreme)] if p4_extreme not in (None, p4) else [])
    for name, a in pts:
        total = abs(a - p0) / (1 - r)
        out.append(fib.level(f"golden division at {name} (later {r})", "DIVIDER", r, p0 + d * total,
                             "P0 + d*|anchor-P0|/(1-r)", [("P0", p0), (name, a)], total, SOURCE,
                             condition="wave 5 extended" if extended5 else "wave 5 not extended"))
    return out


def wave4_extreme(count: dict, d: int) -> float | None:
    """F10: wave 4's extreme dividing point - the farthest price against the trend d inside wave 4's own read
    subdivision (e.g. a wave-4 triangle's A end, a running flat's A end, a combination's W end). None when wave 4's
    subdivision was not read (never assumed); golden_division skips it when it equals wave 4's end."""
    run = [float(a[1]) for a in (leg_forms(count).get(4) or {}).get("anchors") or []]
    return min(run, key=lambda v: d * v) if len(run) >= 3 else None


def wave1_extended_division(p0: float, p2: float, d: int) -> list[dict]:
    """F10: wave 1 extended -> wave 2 divides the impulse at the golden section (0->2 = .618 of the total)."""
    total = abs(p2 - p0) / .618
    return [fib.level("golden division at wave 2 (wave 1 extended)", "DIVIDER", .618, p0 + d * total,
                      "P0 + d*|P2-P0|/.618", [("P0", p0), ("P2", p2)], total, SOURCE, condition="wave 1 extended")]


def sharp_retracements(start: float, end: float, d: int, role: str) -> list[dict]:
    """F10: a sharp correction (wave 2, B of a larger zigzag, X of a multiple zigzag) tends to .5 / .618 of the wave it
    corrects; d = that wave's direction."""
    size = abs(end - start)
    return [fib.level(f"{role} = {r} of the prior wave", "RETRACEMENT", r, end - d * r * size, "end - d*r*len",
                      [("S", start), ("E", end)], size, SOURCE) for r in (.5, .618)]


def combination_y(w0: float, w1: float, x: float, d: int) -> list[dict]:
    """F10: in a combination Y = W or .618 W (net travel), from the end of X."""
    w = abs(w1 - w0)
    return [fib.level(f"Y = {r} x W", "MULTIPLE", r, x + d * r * w, "X + d*r*len(W)", [("W0", w0), ("W1", w1), ("X", x)],
                      w, SOURCE) for r in (1.0, .618)]


def thrust_a_leg(a_start: float, a_end: float, e_end: float) -> dict:
    """F11 / K-E12: after a triangle the thrust target = the width of its widest part (its a-leg) from the end of e, in
    the direction opposite to e."""
    width = abs(a_end - a_start)
    d_next = 1 if a_start > a_end else -1                 # the thrust leaves the triangle the way A came from
    lv = fib.level("triangle thrust = a-leg width", "THRUST", None, e_end + d_next * width, "E + d_next*|a-leg|",
                   [("A0", a_start), ("A1", a_end), ("E", e_end)], width, SOURCE, condition="triangle")
    lv["width"] = width
    return lv


def prolonged_fifth(pattern: str, p: Sequence[float], legs: dict, policy: Policy | None = None) -> dict:
    """F11: after a wave-4 triangle, a fifth that passes the a-leg thrust target signals a prolonged fifth (an extended
    5 more likely): PASS when the label agrees with the price (passed = extended 5, short = not extended). F14: for
    Policy.instrument_class "commodity" a wave-4 triangle points to an extended fifth INSTEAD of a short thrust, so a
    short thrust is a WARN there (PASS only for an extended fifth that passed the thrust)."""
    tri = legs.get(4) or {}
    run = [float(a[1]) for a in tri.get("anchors") or []]
    if "triangle" not in str(tri.get("pattern") or "") or len(run) < 6 or len(p) < 6:
        return _g(INSUFFICIENT, "F11", "EWP-T5", reason="no read wave-4 triangle")
    target = thrust_a_leg(run[0], run[1], run[-1])["price"]
    d = 1 if p[5] > p[4] else -1
    passed = d * (p[5] - target) > 0
    ext = pattern == "extended_5"
    if policy is not None and policy.instrument_class == "commodity":
        return _g(PASS if passed and ext else WARN, "F11", "EWP-T5", f"w5 end {p[5]:g} vs thrust {target:g}, "
                  "commodity: extended fifth expected", prolonged=passed, commodity=True)
    return _g(PASS if passed == ext else WARN, "F11", "EWP-T5", f"w5 end {p[5]:g} vs thrust {target:g}",
              prolonged=passed)


def commodity_wave5(p0: float, p3: float, p4: float, d: int) -> list[dict]:
    """F14 / K-E13: commodity wave-5 targets: L = wave-1 start to wave-3 end; wave 5 ends at (end of 3 or end of 4) +
    .618 L (also 1.618 L)."""
    L = abs(p3 - p0)
    out = []
    for r in (.618, 1.618):
        for name, a in (("end of 3", p3), ("end of 4", p4)):
            out.append(fib.level(f"commodity w5 = {name} + {r} L", "MULTIPLE", r, a + d * r * L, "anchor + d*r*L",
                                 [("P0", p0), ("P3", p3), (name, a)], L, SOURCE, condition="commodity"))
    return out


def commodity_guide(pattern: str, extended: int | None, legs: dict, policy: Policy) -> dict | None:
    """F14: for Policy.instrument_class "commodity" an extended fifth is weighted higher, and a wave-4 triangle points to
    an extended fifth instead of a short thrust. None for an index."""
    if policy.instrument_class != "commodity":
        return None
    ext5 = pattern == "extended_5" or extended == 5
    tri4 = "triangle" in str((legs.get(4) or {}).get("pattern") or "")
    return _g(PASS if ext5 else WARN, "F14", None, f"commodity{', wave-4 triangle' if tri4 else ''}: "
              f"{'extended 5' if ext5 else 'no extended 5'}")


def count_guides(count: dict, fam: str, p: Sequence[float], x: Sequence[int | None], d: int, extended: int | None,
                 lower: dict, policy: Policy) -> dict:
    """The F-guides of one count (ew_guides.score adds them)."""
    g: dict = {}
    pattern = str(count.get("pattern"))
    subtype = count.get("subtype")
    legs = leg_forms(count)
    subs = (lower or {}).get("subwaves") or {}
    if fam == "impulse":
        g[KEYS["F2"]] = extension_expect(p, pattern, extended, policy)
        g[KEYS["F2b"]] = third_of_third(subs, extended)
        g.update(position_form(pattern, subtype, legs, extended))
        g[KEYS["F8"]] = time_equality(p, x, extended, policy)
        g[KEYS["F10"]] = w4_vs_w2(p, policy)
        g[KEYS["F11"]] = prolonged_fifth(pattern, p, legs, policy)
        com = commodity_guide(pattern, extended, legs, policy)
        if com:
            g[KEYS["F14"]] = com
    elif fam == "diagonal" and pattern == "leading":
        g[KEYS["F4"]] = diagonal_vs_series(p, x, policy)
    if is_corrective(pattern) or fam in ("zigzag", "flat", "triangle", "combination", "double_zigzag", "triple_zigzag"):
        g.update(correction_prior(pattern, subtype, count.get("position")))
        a_waves = (legs.get(1) or {}).get("waves")
        if fam in ("zigzag", "flat", "triangle"):
            g[KEYS["F13"]] = a_decides_form(pattern, a_waves)
        if fam == "flat":
            g[KEYS["F5"]] = corrective_alternation((legs.get(1) or {}).get("pattern"), (legs.get(2) or {}).get("pattern"),
                                                   complexity(legs.get(1)), complexity(legs.get(2)))
        prior = (lower or {}).get("prior_motive")
        if prior:
            g[KEYS["F7"]] = dz_vs_combination(pattern, p, prior[0], policy)
        imp = (lower or {}).get("prior_impulse")
        if imp and len(p) >= 2:
            g[KEYS["F6"]] = depth_refinement(pattern, p[-1], imp.get("prices"), imp.get("extended"),
                                             count.get("position"), policy)
    g[KEYS["F9"]] = wave_count_guide(count, fam, policy)
    return {k: v for k, v in g.items() if v}


def row_guides(name: str, position: str, subtype: str | None, forms: Sequence[str | None], subs: Sequence[dict | None]) \
        -> dict:
    """The F-guides of one reading-matrix row (a correction in `position`): F3 position / form, F5 A vs B, F13."""
    g = dict(correction_prior(name, subtype, position))
    a = subs[0] if subs else None
    if name in ("zigzag", "flat") or name.startswith("triangle"):
        waves = None if not a else (5 if a.get("family") == "MOTIVE" else 3)
        g[KEYS["F13"]] = a_decides_form(name, waves)
    if name == "flat" and len(forms) >= 2:
        g[KEYS["F5"]] = corrective_alternation(forms[0], forms[1], complexity((subs or [None, None])[0]),
                                               complexity((subs or [None, None])[1]))
    return g


# ---- F10 / F11 / F14 levels for the I2 clusters --------------------------------------------------------------------

def extra_levels(count: dict | None, policy: Policy | None = None) -> list[dict]:
    """Independent anchors from EWP that join the M5 / I2 clusters (each tagged with its F-item)."""
    if not count or len(count.get("anchors") or []) < 3:
        return []
    policy = policy or Policy()
    p = [float(a[1]) for a in count["anchors"]]
    d, n, pattern = count["direction"], len(p), str(count["pattern"])
    out: list[dict] = []
    if pattern in MOTIVE:
        if n == 3:
            out += sharp_retracements(p[0], p[1], d, "wave 2")
        if n == 5:
            ext5 = True if pattern == "extended_5" else False if pattern in ("extended_1", "extended_3") else None
            x4 = wave4_extreme(count, d)                 # F10: the dividing point also at wave 4's extreme
            if ext5 is None:
                out += golden_division(p[0], p[3], p[4], d, False, x4) + golden_division(p[0], p[3], p[4], d, True, x4)
            else:
                out += golden_division(p[0], p[3], p[4], d, ext5, x4)
            if pattern == "extended_1":
                out += wave1_extended_division(p[0], p[2], d)
            if policy.instrument_class == "commodity":
                out += commodity_wave5(p[0], p[3], p[4], d)
    elif pattern == "zigzag" and n == 3:
        out += sharp_retracements(p[0], p[1], d, "B")
    elif pattern.startswith("double_zigzag") and n == 3:
        out += sharp_retracements(p[0], p[1], d, "X")
    elif pattern == "double_three" and n == 3:
        out += combination_y(p[0], p[1], p[2], d)
    elif pattern.startswith("triangle") and n == 6:
        out.append(thrust_a_leg(p[0], p[1], p[5]))
    for lv in out:
        lv["count"] = pattern
        lv["item"] = "F14" if lv.get("condition") == "commodity" else "F11" if lv["role"] == "THRUST" else "F10"
    return out


# ---- F12: targets as a monitor ---------------------------------------------------------------------------------------

def target_monitor(levels: Sequence[dict], ref: float, bars_after: Sequence[dict], policy: Policy) -> dict:
    """F12: the count's targets ahead of its last anchor `ref`, watched on the closed bars after it. A target the price
    gapped through (a bar opened beyond it while the previous close was short of it) -> the next calculated level is the
    target; a target exceeded by more than Policy.target_overshoot x its base (the leg the ratio multiplies) ->
    RECHECK: rerun the cross-check and re-rank (the count may be wrong)."""
    ahead = [lv for lv in levels if lv.get("price") is not None and lv["price"] != ref]
    if not ahead or not bars_after:
        return {"state": "NO_TARGET" if not ahead else "WAITING", "item": "F12", "gapped": [], "next": None}
    d = 1 if sum(1 if lv["price"] > ref else -1 for lv in ahead) >= 0 else -1
    ahead = sorted([lv for lv in ahead if d * (lv["price"] - ref) > 0], key=lambda lv: d * (lv["price"] - ref))
    if not ahead:
        return {"state": "NO_TARGET", "item": "F12", "gapped": [], "next": None}
    gapped, reached = [], []
    prev_close = ref
    for b in bars_after:
        o, c = float(b["open"]), float(b["close"])
        far = float(b["high"]) if d > 0 else float(b["low"])
        for lv in ahead:
            t = lv["price"]
            if lv["name"] in reached:
                continue
            if d * (o - t) > 0 and d * (t - prev_close) > 0:
                gapped.append(lv["name"])
                reached.append(lv["name"])
            elif d * (far - t) >= 0:
                reached.append(lv["name"])
        prev_close = c
    last = float(bars_after[-1]["close"])
    beyond = [lv for lv in ahead if lv["name"] in reached]
    over = None
    if beyond:
        top = beyond[-1]
        base = float(top.get("base") or 0.0)
        excess = d * (last - top["price"])
        if base > 0 and excess > policy.target_overshoot * base:
            over = {"target": top["name"], "price": top["price"], "excess": _r(excess, 2), "limit": _r(policy.target_overshoot * base, 2)}
    nxt = next((lv for lv in ahead if lv["name"] not in reached), None)
    state = "RECHECK" if over else "GAPPED" if gapped else "REACHED" if beyond else "WAITING"
    return {"state": state, "item": "F12", "gapped": gapped, "overshoot": over,
            "next": None if nxt is None else {"name": nxt["name"], "price": nxt["price"]}}
