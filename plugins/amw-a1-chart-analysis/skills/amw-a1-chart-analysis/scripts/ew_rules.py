"""M3 RULE validator for the Elliott-wave engine (Visual Guide to Elliott Wave Trading, App. A).

A RULE violation rejects a count (FAIL); missing evidence is INSUFFICIENT_DATA, never PASS. Guidelines that
the book words as "usually / almost always" are reported in `guides` only (PASS/WARN), never as rules.
Prices are directionalized by d = direction of the first leg; p[i] = d * (P[i] - P0).
Every count gets an automatic invalidation (scope WAVE_RULE) unless the user supplied one (scope USER),
plus live limits while a wave is still forming.
"""
from __future__ import annotations

from math import isfinite

from ew_types import EQUAL_AT_LIMIT, FAIL, INSUFFICIENT, PASS, PENDING, SPLIT, WARN, B_BANDS, Policy, worst

MOTIVE = {"impulse", "extended_1", "extended_3", "extended_5", "truncated"}
DIAGONAL = {"leading", "ending"}
TRIANGLE = {"triangle", "triangle_running"}
COMPOSITE = {"double_zigzag", "triple_zigzag", "double_three", "triple_three"}
CORRECTIVE_3 = {"zigzag", "flat"}
PATTERNS = MOTIVE | DIAGONAL | TRIANGLE | COMPOSITE | CORRECTIVE_3
# Prompt 4, A1: where a stand-alone triangle may stand. Never wave 2, never A or B of a flat, never X of a double /
# triple three, never W of a combination; B of a zigzag, wave 4, X of a double / triple zigzag and the last component
# of a combination (or the E leg of a triangle) may be one. Generic "B" / "X" stay allowed for analyst input.
TRIANGLE_POSITIONS = {"4", "B", "X", "FINAL_Y", "FINAL_Z", "ZZ_B", "X_DZ", "Y_DT", "Z_DT", "TRI_E"}
TRIANGLE_FAMILIES = {"triangle", "contracting_triangle", "expanding_triangle", "barrier_triangle", "running_triangle"}
CORRECTIVE_FAMILIES = {"zigzag", "flat", "regular_flat", "expanded_flat", "running_flat",
                       "double_zigzag", "triple_zigzag", "double_three", "triple_three"} | TRIANGLE_FAMILIES


# Prompt 6 N1 / H3: the book rule IDs (trade-data notes_VisualGuideEW_IMPLEMENTATION.md, sections 2-3) per engine
# rule key; a FAIL is reported with its ID. Keys without a book ID keep their own name.
# Prompt 9 (Frost & Prechter, trade-data notes_EWP_FrostPrechter.md): EWP-M2 wave 4 never retraces all of wave 3,
# EWP-M3 wave 3 beyond the end of wave 1, EWP-M4 wave 3 not the shortest in percent, EWP-C0 a five is never a complete
# correction, EWP-K2 at most one zigzag in a double / triple three.
_EWP_MOTIVE = {"wave_3_progress": "EWP-M3", "wave_4_vs_wave_3": "EWP-M2", "wave_3_not_shortest_pct": "EWP-M4",
               "correction_not_a_five": "EWP-C0"}
RULE_IDS_MOTIVE = {"wave_2_origin": "I-R1", "wave_3_not_shortest": "I-R2", "wave_4_territory": "I-R3", "subdivisions": "I-R4",
                   "subdivision_forms": "I-R4", **_EWP_MOTIVE}
RULE_IDS_DIAGONAL = {"wave_2_origin": "D-R1", "wave_3_not_shortest": "D-R1", "diagonal_lengths": "D-R3",
                     "diagonal_geometry": "D-R3", "wave_position": "D-R4/D-R6", "subdivisions": "D-R5/D-R6", **_EWP_MOTIVE}
RULE_IDS = {"zigzag": {"subdivisions": "Z-R1", "B_retracement": "Z-R2"},
            "flat": {"subdivisions": "F-R1", "A_B_not_triangles": "F-R2"},
            "triangle": {"wave_position": "T-R1", "triangle_boundaries": "T-R2"},
            "double_zigzag": {"component_count": "ZZ-R1", "components_subdivide": "ZZ-R1", "X_not_beyond_W_start": "ZZ-R2",
                              "X_never_triangle": "C-R3"},
            "double_three": {"component_count": "C-R1", "components_subdivide": "C-R1", "triangle_placement": "C-R2", "one_triangle_at_most": "C-R2",
                             "X_never_triangle": "C-R3", "one_zigzag_at_most": "EWP-K2"}}
RULE_IDS["triple_zigzag"], RULE_IDS["triple_three"] = RULE_IDS["double_zigzag"], RULE_IDS["double_three"]
# Order 1 M3 (last line): every correction achieves some net retracement of the wave it corrects.
for _pattern in ("zigzag", "flat", "triangle", "double_zigzag", "double_three"):
    RULE_IDS[_pattern]["correction_net_retracement"] = "M3-NET"
RULE_IDS["triangle_running"] = RULE_IDS["triangle"]


def rule_id(pattern: str, key: str) -> str:
    """The book ID of one engine rule key for this pattern (the key itself when the book gives none)."""
    table = RULE_IDS_MOTIVE if pattern in MOTIVE else RULE_IDS_DIAGONAL if pattern in DIAGONAL else RULE_IDS.get(pattern, {})
    return table.get(key, key)


def expected_anchors(pattern: str) -> int:
    if pattern in CORRECTIVE_3:
        return 4
    if pattern in COMPOSITE:
        return 6 if pattern.startswith("triple") else 4
    return 6


def _form(child) -> str:
    if isinstance(child, dict):
        return str(child.get("pattern"))
    return str(getattr(child, "pattern", child))


def evaluate(pattern: str, prices, *, times=None, complete: bool = False, subdivisions=None, position=None,
             forms=None, children=None, policy: Policy | None = None, invalidation=None, components_read=None,
             partial_subdivisions=None) -> dict:
    """Validate one hypothesis. Returns {rules, guides, status, subtype, b_retracement, invalidation, live_limits}.

    prices: P0..Pn in time order; times: their bar indices or timestamps (for chronology and line geometry).
    subdivisions: verified lower-degree leg sizes e.g. (5,3,5,3,5); forms: subwave pattern names per leg;
    children: validated component counts for combinations (objects with .pattern/.status or dicts).
    components_read: per-leg lower-degree evidence (dict / "UNVERIFIED") once the legs were read on the smaller readings
    (owner G0 round 7 F1); None while not read yet.
    partial_subdivisions: ENG-COUNT (owner 22 Dec) - the legs read so far when not every leg resolved (3 / 5, None for a
    leg not read); a motive / diagonal whose read legs already fit no allowed subdivision FAILs it (R-I6 / R-D1).
    """
    policy = policy or Policy()
    if pattern not in PATTERNS:
        raise ValueError(f"Unknown pattern: {pattern}")
    prices = [float(v) for v in prices]
    n = len(prices)
    expected = expected_anchors(pattern)
    if not all(isfinite(v) for v in prices) or n > expected:
        raise ValueError("Invalid wave anchors")
    rules: dict = {"completion": PASS if complete else PENDING}
    guides: dict = {}
    limits: list = []
    out = {"rules": rules, "guides": guides, "subtype": None, "b_retracement": None, "forming_reading": None,
           "invalidation": None, "confirmation": None, "live_limits": limits, "pattern": pattern}

    def check(name, condition, margin=None):
        """margin: how far the rule level is cleared, in price (> 0 met, <= 0 at or beyond it); a miss within
        Policy.rule_tolerance is EQUAL-AT-LIMIT (prompt 6 N2), beyond it FAIL."""
        if condition is None:
            rules[name] = INSUFFICIENT
        elif condition:
            rules[name] = PASS
        else:
            rules[name] = EQUAL_AT_LIMIT if margin is not None and -float(margin) <= policy.rule_tolerance + 1e-9 else FAIL

    def guide(name, condition, pending=False):
        guides[name] = (INSUFFICIENT if condition is None else PASS if condition else
                        "NOT_YET" if pending else WARN)

    if n < expected:
        # Fewer anchors than the pattern needs: FAIL once complete, otherwise the structure is still forming.
        rules["anchor_count"] = FAIL if complete else PENDING
    if times is not None:
        check("chronology", len(times) == n and all(a < b for a, b in zip(times, times[1:])))
    if n < 2:
        out["status"] = worst(rules.values())
        return out
    d = 1 if prices[1] > prices[0] else -1
    p = [d * (v - prices[0]) for v in prices]
    L = [abs(p[i + 1] - p[i]) for i in range(n - 1)]                     # leg lengths
    check("alternating_legs", all((-1) ** i * (b - a) > 0 for i, (a, b) in enumerate(zip(p, p[1:]))))
    level = lambda q: prices[0] + d * q                                    # back to a price

    def auto(price, reason):
        if out["invalidation"] is None and price is not None:
            out["invalidation"] = {"price": price, "scope": "WAVE_RULE", "reason": reason}

    if pattern in COMPOSITE:
        _composite(pattern, p, n, expected, children, check)
        if components_read is not None:
            # Owner G0 round 7 F1: a W-X-Y (W-X-Y-X-Z) only when W, Y (and Z) EACH subdivide into a corrective three on
            # the smaller reading; a component that is a single leg, or reads as a five, makes it no double / triple
            # three (three single legs are an A-B-C). A forming last component is still building its inner count.
            last = n - 2 if not complete else n - 1
            comps = [k for k in range(0, n - 1, 2) if k < last]
            ev = list(components_read) + ["UNVERIFIED"] * n
            check("components_subdivide", all(isinstance(ev[k], dict) and ev[k].get("waves") == 3 for k in comps))
        # Prompt 4, A1.5 (book: X is "usually a zigzag"): a guide only. The X legs' forms come from the composed children
        # or the composed-leg forms; an X that is a single (unread) leg is not evidence either way.
        xs = [_form(c) for c in children[1::2]] if children is not None else \
            [f for f in (forms or [])[1::2] if f is not None]
        guide("X_usually_zigzag", None if not xs else all(str(f) == "zigzag" for f in xs))
        if pattern.endswith("zigzag"):
            auto(prices[0], "X must not go beyond the start of W (VG p.73)")
    elif pattern in CORRECTIVE_3:
        _three(pattern, p, L, n, complete, subdivisions, forms, policy, check, guide, out)
        if n == 4 and not complete:
            # Prompt 4, A4: C forming is a motive wave, so its wave 2 never goes beyond C's start (the end of B);
            # a close beyond the end of A confirms C (expanded flat: the A end itself; zigzag: C beyond A, Z-G1).
            kind = out.get("subtype") or pattern
            auto(prices[2], "C forming: price beyond the end of B invalidates the C label (C is motive)")
            if "running" not in str(kind):
                out["confirmation"] = {"price": prices[1], "reason": "a close beyond the end of A confirms C"}
        if pattern == "zigzag":
            auto(prices[0], "Zigzag B never beyond the start of A (VG p.267)")
    elif pattern in TRIANGLE:
        _triangle(p, L, n, times, position, subdivisions, policy, check, guide, out, level)
    else:
        _motive(pattern, p, L, n, times, complete, position, subdivisions, policy, check, guide, out, level, prices,
                forms=forms, partial=partial_subdivisions)
    if pattern not in MOTIVE and pattern not in DIAGONAL and complete and n == expected:
        # Order 1 M3: "every correction must achieve some net retracement of the wave it corrects". The correction runs
        # in the direction of its first leg (d), against the wave it corrects, so its end must lie beyond its start in
        # that direction (net of the whole correction, not B vs A). Checked once the correction is complete.
        check("correction_net_retracement", p[-1] > 0, margin=p[-1])
    if invalidation is not None:
        out["invalidation"] = {"price": float(invalidation), "scope": "USER", "reason": "supplied"}
    out["status"] = worst(rules.values())
    out["at_limit"] = [rule_id(pattern, k) for k, v in rules.items() if v == EQUAL_AT_LIMIT]
    out["split"] = sorted({rule_id(pattern, k) for k, v in rules.items() if v == SPLIT})
    out["failed_ids"] = [rule_id(pattern, k) for k, v in rules.items() if v == FAIL]
    return out


def _composite(pattern, p, n, expected, children, check):
    if n >= 3 and pattern.endswith("zigzag"):
        check("X_not_beyond_W_start", p[2] > 0, margin=p[2])              # VG p.73 (rule)
    if children is None:
        check("component_evidence", None)
        return
    components, connectors = children[::2], children[1::2]
    check("component_count", len(children) == expected - 1)
    check("connector_families", all(_form(c) in CORRECTIVE_FAMILIES for c in connectors))
    check("X_never_triangle", not any(_form(c) in TRIANGLE_FAMILIES for c in connectors))
    if pattern.endswith("zigzag"):
        check("all_components_zigzags", all(_form(c) == "zigzag" for c in components))
        check("directional_progress", all(y > x for x, y in zip(p[1::2], p[3::2])))
    else:
        check("component_families", all(_form(c) in CORRECTIVE_FAMILIES for c in components))
        # Book (double zigzags): when every component is a zigzag the structure is a double / triple zigzag,
        # where X may not go beyond the start of W; a combination label for it is rejected.
        check("not_all_zigzags", not all(_form(c) == "zigzag" for c in components))
        # Prompt 9 E5 (EWP-K2): never more than one zigzag in a double / triple three (two zigzags joined by an X are
        # a double zigzag and are tested as one).
        check("one_zigzag_at_most", sum(_form(c) == "zigzag" for c in components) <= 1)
        check("triangle_placement", all(_form(c) not in TRIANGLE_FAMILIES for c in components[:-1]))
        check("one_triangle_at_most", sum(_form(c) in TRIANGLE_FAMILIES for c in components) <= 1)
    for i, child in enumerate(children):
        status = getattr(child, "status", None) or (child.get("status") if isinstance(child, dict) else None)
        if status is not None:
            check(f"component_{i + 1}", None if str(getattr(status, "value", status)) in (PENDING, INSUFFICIENT)
                  else str(getattr(status, "value", status)) == PASS)


def _three(pattern, p, L, n, complete, subdivisions, forms, policy, check, guide, out):
    wanted = {(5, 3, 5)} if pattern == "zigzag" else {(3, 3, 5)}
    check("subdivisions", None if subdivisions is None else tuple(subdivisions) in wanted)
    b = (p[1] - p[2]) / p[1] if n > 2 and p[1] else None
    out["b_retracement"] = b
    if b is not None:
        check("net_retracement", b > 0)                                    # every correction retraces (rule)
        if pattern == "zigzag":
            check("B_retracement", b <= 1, margin=(1 - b) * L[0])          # Z-R2: B never beyond the start of A
        else:
            guide("flat_B_at_least_flat_min", b >= policy.flat_min)        # "usually" -> guide
    if forms is not None and len(forms) >= 2:
        if pattern == "flat":
            check("A_B_not_triangles", not any(str(f) in TRIANGLE_FAMILIES or str(f).endswith("triangle")
                                               for f in forms[:2]))
        if pattern == "flat":
            # F-R2 (book: A and B "rarely flats") -> guides; an unread leg is not evidence either way (prompt 6 N3).
            guide("flat_A_not_flat", None if forms[0] is None else "flat" not in str(forms[0]))
            guide("flat_B_not_flat", None if forms[1] is None else "flat" not in str(forms[1]))
        if pattern == "zigzag" and b is not None:
            band = B_BANDS.get(_b_form(forms[1]))
            guide("B_band_for_form", None if band is None else band[0] <= b <= band[1])
    if pattern == "zigzag" and n == 4:
        guide("C_beyond_A_end", p[3] > p[1], pending=not complete)
    if pattern == "flat" and n == 4 and b is not None:
        name = "flat_family_subtype_provisional"
        tol = policy.equal_tolerance
        if rules_ok(out, "subdivisions") and complete and guides_ok(out, "flat_B_at_least_flat_min"):
            if b > 1 + tol:
                name = "expanded_flat" if p[3] > p[1] * (1 + tol) else "running_flat" if p[3] < p[1] else name
            elif p[3] >= p[1] * (1 - tol):
                name = "regular_flat"
            check("subtype_geometry", name != "flat_family_subtype_provisional")
        elif not complete and n == 4 and b > 1 + tol:
            # Prompt 4, A4: B beyond the start of A with C forming reads as an expanded flat (the common case; a running
            # flat only if C stops short of A's end). The subtype stays provisional until C completes; a close beyond
            # the end of A confirms the expanded reading.
            out["forming_reading"] = "expanded_flat"
        out["subtype"] = name


def rules_ok(out, name):
    return out["rules"].get(name) == PASS


def guides_ok(out, name):
    return out["guides"].get(name) == PASS


def _b_form(name) -> str | None:
    name = str(name)
    if name.startswith("running") and name.endswith("triangle"):
        return "running_triangle"
    if name.endswith("triangle"):
        return "triangle"
    if "flat" in name:
        return "flat"
    if name in ("double_three", "triple_three"):
        return "combination"
    return "zigzag" if name.endswith("zigzag") else None


def _triangle(p, L, n, times, position, subdivisions, policy, check, guide, out, level):
    check("wave_position", None if position is None else str(position).upper() in TRIANGLE_POSITIONS)
    check("subdivisions", None if subdivisions is None else tuple(subdivisions) == (3, 3, 3, 3, 3))
    tol = (L[0] if L else 0) * policy.equal_tolerance
    # Live checks with however many anchors exist (review M6). Contracting/barrier: C not beyond A end,
    # D not beyond B end, E not beyond C end; expanding: each leg beyond the previous start.
    contracting = [] if n < 4 else [p[3] <= p[1] + tol] + ([p[4] >= p[2] - tol] if n >= 5 else []) + \
        ([p[5] <= p[3] + tol] if n >= 6 else [])
    expanding = [] if n < 4 else [p[3] > p[1] + tol] + ([p[4] < p[2] - tol] if n >= 5 else []) + \
        ([p[5] > p[3] + tol] if n >= 6 else [])
    kind = None
    if contracting and all(contracting):
        kind = "contracting"
        if n >= 5 and abs(p[4] - p[2]) <= tol:
            kind = "barrier"                                               # B-D line flat (VG p.270)
    elif expanding and all(expanding):
        kind = "expanding"
    if n >= 4:
        # Prompt 6 N2: how far each type's C / D / E limits are cleared, in price (> 0 inside); a miss within
        # Policy.rule_tolerance is EQUAL-AT-LIMIT (kept, flagged) and reads as the nearer type.
        c_margin = min([(p[1] + tol) - p[3]] + ([p[4] - (p[2] - tol)] if n >= 5 else []) +
                       ([(p[3] + tol) - p[5]] if n >= 6 else []))
        e_margin = min([p[3] - (p[1] + tol)] + ([(p[2] - tol) - p[4]] if n >= 5 else []) +
                       ([p[5] - (p[3] + tol)] if n >= 6 else []))
        # The limits already include equal_tolerance, so the band applies only once a rule_tolerance is set (Q43).
        check("triangle_boundaries", kind is not None,
              margin=max(c_margin, e_margin) if policy.rule_tolerance > 0 else None)
        if kind is None and out["rules"].get("triangle_boundaries") == EQUAL_AT_LIMIT:
            kind = "contracting" if c_margin >= e_margin else "expanding"
    running = n >= 3 and p[2] < 0                                         # B beyond the start of A
    if kind == "contracting" and running:
        kind = "running"
    out["subtype"] = (kind + "_triangle") if kind else None
    if n >= 3:
        out["invalidation"] = {"price": level(p[1]), "scope": "WAVE_RULE",
                               "reason": "price beyond A's end: triangle invalid (VG p.270)"}
    if n >= 5 and kind in ("contracting", "barrier", "running"):
        out["live_limits"].append({"price": level(p[3]), "reason": "price beyond C's end: the E label is invalid"})


def _shortest(L, n, complete):
    """I-R2 logic on one set of leg lengths: PASS / FAIL, or None while it cannot be decided yet."""
    w1, w3 = L[0], L[2]
    if n == 6:
        w5 = L[4]
        if complete:
            return PASS if w3 > min(w1, w5) else FAIL
        if w3 > w1:
            return PASS
        if w5 >= w3:
            return FAIL                                                # w3 <= w1 and w3 <= w5: already shortest
    return None


_LEG_FORMS_ALLOWED = {0: {"impulse", "leading", "diagonal"}, 1: {"corrective"}, 2: {"impulse"}, 3: {"corrective"},
                      4: {"impulse", "ending", "diagonal"}}


def _leg_family(form) -> str | None:
    """A leg's read form -> impulse | leading | ending | diagonal | corrective (None = unread / unknown name)."""
    if form is None:
        return None
    name = str(form)
    if name in MOTIVE:
        return "impulse"
    if name.startswith("leading"):
        return "leading"
    if name.startswith("ending"):
        return "ending"
    if "diagonal" in name:
        return "diagonal"
    if name in CORRECTIVE_FAMILIES or name in TRIANGLE or name.endswith(("zigzag", "flat", "three", "triangle")):
        return "corrective"
    return None


def subdivision_forms(forms) -> bool | None:
    """I-R4 on the legs' read forms (order 1 M3): waves 1 and 5 motive (impulse or diagonal; a leading diagonal only as
    wave 1, an ending diagonal only as wave 5), wave 3 an impulse (never a diagonal), waves 2 and 4 corrective.
    None when no leg form was read (an unread leg is not evidence either way)."""
    read = [(i, _leg_family(f)) for i, f in enumerate(list(forms or [])[:5])]
    read = [(i, k) for i, k in read if k is not None]
    return None if not read else all(k in _LEG_FORMS_ALLOWED[i] for i, k in read)


def _motive(pattern, p, L, n, times, complete, position, subdivisions, policy, check, guide, out, level, raw=None,
            forms=None, partial=None):
    diagonal = pattern in DIAGONAL
    # Prompt 9 E4 (EWP-C0): a five-wave structure is never a complete correction; in a corrective position it is the
    # correction's A or wave 1 of a new trend, so that label is rejected.
    if position is not None and str(position).upper() in _corrective_positions():
        check("correction_not_a_five", False)
    if diagonal:
        allowed = {"1", "A", "ZIGZAG_A"} if pattern == "leading" else {"5", "C"}
        check("wave_position", None if position is None else str(position).upper() in allowed)
        wanted = {(3, 3, 3, 3, 3), (5, 3, 5, 3, 5)} if pattern == "leading" else {(3, 3, 3, 3, 3)}
    else:
        wanted = {(5, 3, 5, 3, 5)}
    if subdivisions is None and partial and _partial_misfit(partial, wanted, n, complete):
        check("subdivisions", False)                                       # ENG-COUNT: the read legs fit no form
    else:
        check("subdivisions", None if subdivisions is None else _legs_fit(subdivisions, wanted, complete))
    leg_forms = None if diagonal else subdivision_forms(forms)
    if leg_forms is not None:
        check("subdivision_forms", leg_forms)                              # I-R4 by family, not only 5/3 counts
    if n >= 3:
        check("wave_2_origin", p[2] > 0, margin=p[2])                      # I-R1
        out["invalidation"] = {"price": level(0.0), "scope": "WAVE_RULE",
                               "reason": "wave 2 never beyond the start of wave 1"}
    if n >= 4:
        check("wave_3_progress", p[3] > p[1], margin=p[3] - p[1])         # E2 EWP-M3: wave 3 beyond the end of wave 1
    if n >= 5:
        if diagonal:
            guide("wave_4_overlaps_wave_1", p[4] <= p[1])                  # D-R2: "almost always" (guide)
        else:
            check("wave_4_territory", p[4] > p[1], margin=p[4] - p[1])     # I-R3
            out["invalidation"] = {"price": level(p[1]), "scope": "WAVE_RULE",
                                   "reason": "wave 4 never enters wave-1 territory"}
        # E1 EWP-M2 (impulse and diagonal): wave 4 never retraces more than all of wave 3 (beyond wave 3's start).
        check("wave_4_vs_wave_3", p[4] > p[2], margin=p[4] - p[2])
    # I-R2 wave 3 never the shortest (strict), evaluated whenever P5 exists (review H2, L4).
    # E3 EWP-M4: also in percent of each wave's start price; both PASS = PASS, both FAIL = FAIL, one of each = SPLIT
    # (kept, flagged, weight x Policy.split_penalty). Percent is not computable with a non-positive start price.
    if n >= 5:
        w1, w3 = L[0], L[2]
        pts = _shortest(L, n, complete)
        pct_l = None
        if raw is not None and n == 6 and all(float(v) > 0 for v in raw[:5]):
            pct_l = [abs(b - a) / a for a, b in zip(raw, raw[1:])]
        pct = _shortest(pct_l, n, complete) if pct_l else None
        if pts is not None:
            out["rules"]["wave_3_not_shortest"] = SPLIT if pts == FAIL and pct == PASS else pts
        if pct is not None:
            out["rules"]["wave_3_not_shortest_pct"] = SPLIT if pct == FAIL and pts == PASS else pct
        if pct_l:
            out["wave_3_percent"] = {"w1": pct_l[0], "w3": pct_l[2], "w5": pct_l[4], "points": pts, "percent": pct}
        if w3 <= w1 and not (n == 6 and complete):
            out["live_limits"].append({"price": level(p[4] + w3),
                                       "reason": "wave 3 < wave 1: wave 5 may not exceed wave 3 (VG p.32)"})
    if diagonal and n >= 4:
        # Prompt 4, A4: checked as soon as the wave exists. Contracting needs len(w3) < len(w1) and len(w4) < len(w2)
        # (and len(w5) < len(w3)); expanding needs len(w3) > len(w1) and len(w4) > len(w2) (and len(w5) > len(w3))
        # (owner G0 round 6, R-D3: mixed = not a diagonal). Neither possible -> FAIL.
        contracting_ok = L[2] < L[0] and (n < 5 or L[3] < L[1]) and (n < 6 or L[4] < L[2])
        expanding_ok = L[2] > L[0] and (n < 5 or L[3] > L[1]) and (n < 6 or L[4] > L[2])
        # Prompt 6 N2: the band applies to the length limits too (margin in price; within it EQUAL-AT-LIMIT).
        c_margin = min([L[0] - L[2]] + ([L[1] - L[3]] if n >= 5 else []) + ([L[2] - L[4]] if n >= 6 else []))
        e_margin = min([L[2] - L[0]] + ([L[3] - L[1]] if n >= 5 else []) + ([L[4] - L[2]] if n >= 6 else []))
        check("diagonal_lengths", contracting_ok or expanding_ok,
              margin=max(c_margin, e_margin) if policy.rule_tolerance > 0 else None)          # (Q43)
    if n == 6:
        lengths = (L[0], L[2], L[4])
        if diagonal:
            check("wave_5_progress", p[5] > p[3])
            if times is None:
                check("diagonal_geometry", None)
            else:
                t = list(times)
                s13 = (p[3] - p[1]) / (t[3] - t[1])
                s24 = (p[4] - p[2]) / (t[4] - t[2])
                gap = lambda x: (p[1] + s13 * (x - t[1])) - (p[2] + s24 * (x - t[2]))
                converge = gap(t[5]) < gap(t[1])
                contracting = L[2] < L[0] and L[4] < L[2] and L[3] < L[1] and converge      # D-R3 incl. len4 < len2
                expanding = L[2] > L[0] and L[4] > L[2] and L[3] > L[1] and not converge    # rare, flagged
                check("diagonal_geometry", contracting or expanding)
                if contracting or expanding:
                    out["subtype"] = pattern + ("_contracting" if contracting else "_expanding")
                    if expanding:
                        out["guides"]["expanding_diagonal_rare"] = WARN
                if contracting and not complete:
                    out["live_limits"].append({"price": level(p[4] + L[2]),
                                               "reason": "contracting diagonal: wave 5 = wave 3 length invalidates"})
        else:
            check("wave_5_progress", p[5] <= p[3] if pattern == "truncated" else p[5] > p[3])
            if pattern.startswith("extended_"):
                k = int(pattern[-1]) // 2
                others = [v for i, v in enumerate(lengths) if i != k]
                check("extension_threshold", lengths[k] >= policy.extension_ratio_fallback * max(others))
                out["guides"]["extension_basis"] = "FALLBACK"


def _corrective_positions():
    from ew_ewp import CORRECTIVE_POSITIONS
    return CORRECTIVE_POSITIONS


def _legs_fit(subdivisions, wanted, complete: bool) -> bool:
    """The read legs hold the form's subdivision (I-R4 / D-R5 / T-R): every leg when the count is complete; while it is
    forming (AMW-DIAG fix 1) the legs done so far - its last wave has not been drawn yet, so it is not a missing leg."""
    got = tuple(subdivisions)
    if complete or len(got) >= 5:
        return got in wanted
    return any(got == w[:len(got)] for w in wanted)


def _partial_misfit(partial, wanted, n: int, complete: bool) -> bool:
    """ENG-COUNT (owner 22 Dec; prompt v2.9 R-I6 / R-D1): True when the legs read so far already fit none of the
    allowed subdivisions (an unread leg fits any). The still-forming last leg of an incomplete count is not judged
    (as _legs_fit). False when no leg was read - that is INSUFFICIENT_DATA, never a failure."""
    legs = list(partial)[:max(0, n - 1)]
    if not complete and legs:
        legs = legs[:-1]
    known = [(i, w) for i, w in enumerate(legs) if w in (3, 5)]
    if not known:
        return False
    return not any(all(i < len(form) and form[i] == w for i, w in known) for form in wanted)


def _partial_tuple(evidence):
    """Per-leg M2 evidence -> (5, None, 3, ...): each read leg's waves, None for a leg not read; None when no leg was
    read or the evidence is not a per-leg list."""
    if not isinstance(evidence, (list, tuple)) or not evidence:
        return None
    waves = tuple((leg.get("waves") if isinstance(leg, dict) and leg.get("waves") in (3, 5) else None) for leg in evidence)
    return waves if any(w is not None for w in waves) else None


def _subdivision_tuple(evidence):
    """Per-leg M2 evidence -> (5,3,5,...) when every leg resolved, else None (INSUFFICIENT_DATA, never PASS)."""
    if not isinstance(evidence, (list, tuple)) or not evidence:
        return None
    waves = [leg.get("waves") if isinstance(leg, dict) else None for leg in evidence]
    return tuple(waves) if all(w in (3, 5) for w in waves) else None


def validate_count(count: dict, policy: Policy | None = None, *, complete: bool = False, forms=None,
                   children=None, invalidation=None) -> dict:
    """M3 for an M2 count dict (ew_types.new_count): fills rules, guides, status, subtype, invalidation,
    live_limits. A count is `complete` only when the caller says so (a later confirmed pivot exists)."""
    anchors = count["anchors"]
    out = evaluate(count["pattern"], [a[1] for a in anchors], times=[a[0] for a in anchors],
                   complete=complete, subdivisions=_subdivision_tuple(count.get("subdivisions")),
                   partial_subdivisions=_partial_tuple(count.get("subdivisions")),
                   position=count.get("position"), forms=forms, children=children, policy=policy,
                   invalidation=invalidation,
                   components_read=(list(count["subdivisions"]) if isinstance(count.get("subdivisions"), (list, tuple))
                                    else []) if count.get("evidence_read") else None)
    count = dict(count)
    count["rules"] = out["rules"]
    count["guides"] = {**count.get("guides", {}), **out["guides"]}
    count["status"] = out["status"]
    count["subtype"] = out["subtype"]
    count["b_retracement"] = out["b_retracement"]
    count["invalidation"] = out["invalidation"]
    count["confirmation"] = out["confirmation"]
    count["forming_reading"] = out["forming_reading"]
    count["live_limits"] = out["live_limits"]
    count["at_limit"] = out.get("at_limit", [])
    count["failed_ids"] = out.get("failed_ids", [])
    count["split"] = out.get("split", [])
    if "wave_3_percent" in out:
        count["wave_3_percent"] = out["wave_3_percent"]
    return count
