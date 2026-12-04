"""M3 RULE validator for the Elliott-wave engine (Visual Guide to Elliott Wave Trading, App. A).

A RULE violation rejects a count (FAIL); missing evidence is INSUFFICIENT_DATA, never PASS. Guidelines that
the book words as "usually / almost always" are reported in `guides` only (PASS/WARN), never as rules.
Prices are directionalized by d = direction of the first leg; p[i] = d * (P[i] - P0).
Every count gets an automatic invalidation (scope WAVE_RULE) unless the user supplied one (scope USER),
plus live limits while a wave is still forming.
"""
from __future__ import annotations

from math import isfinite

from ew_types import EQUAL_AT_LIMIT, FAIL, INSUFFICIENT, PASS, PENDING, WARN, B_BANDS, Policy, worst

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
RULE_IDS_MOTIVE = {"wave_2_origin": "I-R1", "wave_3_not_shortest": "I-R2", "wave_4_territory": "I-R3", "subdivisions": "I-R4"}
RULE_IDS_DIAGONAL = {"wave_2_origin": "D-R1", "wave_3_not_shortest": "D-R1", "diagonal_lengths": "D-R3",
                     "diagonal_geometry": "D-R3", "wave_position": "D-R4/D-R6", "subdivisions": "D-R5/D-R6"}
RULE_IDS = {"zigzag": {"subdivisions": "Z-R1", "B_retracement": "Z-R2"},
            "flat": {"subdivisions": "F-R1", "A_B_not_triangles": "F-R2"},
            "triangle": {"wave_position": "T-R1", "triangle_boundaries": "T-R2"},
            "double_zigzag": {"component_count": "ZZ-R1", "X_not_beyond_W_start": "ZZ-R2", "X_never_triangle": "C-R3"},
            "double_three": {"component_count": "C-R1", "triangle_placement": "C-R2", "one_triangle_at_most": "C-R2",
                             "X_never_triangle": "C-R3"}}
RULE_IDS["triple_zigzag"], RULE_IDS["triple_three"] = RULE_IDS["double_zigzag"], RULE_IDS["double_three"]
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
             forms=None, children=None, policy: Policy | None = None, invalidation=None) -> dict:
    """Validate one hypothesis. Returns {rules, guides, status, subtype, b_retracement, invalidation, live_limits}.

    prices: P0..Pn in time order; times: their bar indices or timestamps (for chronology and line geometry).
    subdivisions: verified lower-degree leg sizes e.g. (5,3,5,3,5); forms: subwave pattern names per leg;
    children: validated component counts for combinations (objects with .pattern/.status or dicts).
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
        _motive(pattern, p, L, n, times, complete, position, subdivisions, policy, check, guide, out, level)
    if invalidation is not None:
        out["invalidation"] = {"price": float(invalidation), "scope": "USER", "reason": "supplied"}
    out["status"] = worst(rules.values())
    out["at_limit"] = [rule_id(pattern, k) for k, v in rules.items() if v == EQUAL_AT_LIMIT]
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


def _motive(pattern, p, L, n, times, complete, position, subdivisions, policy, check, guide, out, level):
    diagonal = pattern in DIAGONAL
    if diagonal:
        allowed = {"1", "A", "ZIGZAG_A"} if pattern == "leading" else {"5", "C"}
        check("wave_position", None if position is None else str(position).upper() in allowed)
        wanted = {(3, 3, 3, 3, 3), (5, 3, 5, 3, 5)} if pattern == "leading" else {(3, 3, 3, 3, 3)}
    else:
        wanted = {(5, 3, 5, 3, 5)}
    check("subdivisions", None if subdivisions is None else tuple(subdivisions) in wanted)
    if n >= 3:
        check("wave_2_origin", p[2] > 0, margin=p[2])                      # I-R1
        out["invalidation"] = {"price": level(0.0), "scope": "WAVE_RULE",
                               "reason": "wave 2 never beyond the start of wave 1"}
    if n >= 4:
        check("wave_3_progress", p[3] > p[1])                              # wave 3 passes the end of wave 1
    if n >= 5:
        if diagonal:
            guide("wave_4_overlaps_wave_1", p[4] <= p[1])                  # D-R2: "almost always" (guide)
        else:
            check("wave_4_territory", p[4] > p[1], margin=p[4] - p[1])     # I-R3
            out["invalidation"] = {"price": level(p[1]), "scope": "WAVE_RULE",
                                   "reason": "wave 4 never enters wave-1 territory"}
    # I-R2 wave 3 never the shortest (strict), evaluated whenever P5 exists (review H2, L4).
    if n >= 5:
        w1, w3 = L[0], L[2]
        if n == 6:
            w5 = L[4]
            if complete:
                check("wave_3_not_shortest", w3 > min(w1, w5))
            elif w3 > w1:
                check("wave_3_not_shortest", True)
            elif w5 > w3 or w5 == w3:
                check("wave_3_not_shortest", False)                        # w3 <= w1 and w3 <= w5: already shortest
        if w3 <= w1 and not (n == 6 and complete):
            out["live_limits"].append({"price": level(p[4] + w3),
                                       "reason": "wave 3 < wave 1: wave 5 may not exceed wave 3 (VG p.32)"})
    if diagonal and n >= 4:
        # Prompt 4, A4: checked as soon as the wave exists. Contracting needs len(w3) < len(w1) and len(w4) < len(w2)
        # (and len(w5) < len(w3)); expanding needs len(w3) > len(w1). Neither possible -> FAIL.
        contracting_ok = L[2] < L[0] and (n < 5 or L[3] < L[1]) and (n < 6 or L[4] < L[2])
        expanding_ok = L[2] > L[0]
        # Prompt 6 N2: the band applies to the length limits too (margin in price; within it EQUAL-AT-LIMIT).
        c_margin = min([L[0] - L[2]] + ([L[1] - L[3]] if n >= 5 else []) + ([L[2] - L[4]] if n >= 6 else []))
        check("diagonal_lengths", contracting_ok or expanding_ok,
              margin=max(c_margin, L[2] - L[0]) if policy.rule_tolerance > 0 else None)          # (Q43)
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
                   position=count.get("position"), forms=forms, children=children, policy=policy,
                   invalidation=invalidation)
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
    return count
