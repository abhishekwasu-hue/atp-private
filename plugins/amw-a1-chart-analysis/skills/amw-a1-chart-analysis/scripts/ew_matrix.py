"""Prompt 6 H1 / H2 / H5 / R1: the READING MATRIX of one span that can be a correction.

For the alternating pivots swings[i..j] read as ONE correction in `position` (2, 4, B, X, ...), every book form is tried
on every valid partition of the span's legs into its legs (parts of 1, 3 or 5 legs; a part longer than one leg must
itself read, one degree lower, in the form its role allows - ew_compose, up to Policy.max_compose_depth):
  zigzag, flat, double / triple zigzag, double / triple three (3 or 5 components), triangle (5 legs).
Every row is judged by M3 (ew_rules) and kept - FAIL rows too, with the book rule IDs that failed - so the report can
say which form fails which rule and which passes instead (N1). Rows that pass every rule get a likelihood weight %
(ew_likelihood) over the span. Each row also states its character (R1): SHARP (zigzag family) or SIDEWAYS (flat,
triangle, combination), its depth (retracement of the prior motive wave when given), its invalidation and confirmation.
Closed pivots only; nothing here looks past swings[j].
"""
from __future__ import annotations

from typing import Sequence

from ew_compose import CORR, FORMS, LEG_ROLES, MOT, Composer, _odd_parts
from ew_counts import score_guides
from ew_likelihood import assign
from ew_rules import rule_id, validate_count
from ew_types import EQUAL_AT_LIMIT, FAIL, INSUFFICIENT, PASS, WARN, Pivot, Policy, direction, new_count

FORM_LEGS = {"zigzag": 3, "flat": 3, "double_zigzag": 3, "double_three": 3,
             "triangle": 5, "triple_zigzag": 5, "triple_three": 5}
CHARACTER = {"zigzag": "SHARP", "double_zigzag": "SHARP", "triple_zigzag": "SHARP",
             "flat": "SIDEWAYS", "triangle": "SIDEWAYS", "double_three": "SIDEWAYS", "triple_three": "SIDEWAYS"}
# The leg rule each form's subdivision check is reported under when a composed leg cannot be read in its role.
LEG_RULE = {"zigzag": "Z-R1", "flat": "F-R1", "triangle": "T-legs", "double_zigzag": "ZZ-R1", "triple_zigzag": "ZZ-R1",
            "double_three": "C-R1", "triple_three": "C-R1"}


def _row_base(name: str, position: str, parts: tuple, anchors: list) -> dict:
    return {"form": name, "position": position, "parts": parts, "legs": [a[1] for a in anchors],
            "anchors": anchors, "character": CHARACTER[name]}


def judge_row(comp: Composer, i: int, parts: tuple, name: str, position: str, depth: int) -> dict:
    """One matrix row: `name` over consecutive parts from swings[i], in `position`."""
    idx = [i]
    for p in parts:
        idx.append(idx[-1] + p)
    anchors = [comp.anchor(x) for x in idx]
    row = _row_base(name, position, parts, anchors)
    try:
        d = direction(anchors[0][1], anchors[1][1])
    except ValueError:
        return {**row, "status": FAIL, "failed_ids": ["flat leg"], "at_limit": []}
    roles = LEG_ROLES[name]
    subs: list = []
    leg_fails: list[str] = []
    for k, p in enumerate(parts):
        if p == 1:
            subs.append(None)
            continue
        role, pos = roles[k]
        sub = comp.reading(idx[k], idx[k + 1], role, pos, depth)
        if sub is None:                                   # the leg cannot be read in its role: the leg rule fails
            want = "five (motive)" if role == MOT else "three (corrective)"
            leg_fails.append(f"{LEG_RULE[name]} (leg {k + 1}: {p} legs, not {want})")
        subs.append(sub)
    count = new_count(name, d, anchors, degree="middle")
    count["position"] = position
    count["subdivisions"] = [({"leg": k + 1, "family": s["family"], "waves": 5 if s["family"] == MOT else 3,
                               "pattern": s["pattern"], "status": s["status"], "anchors": s["anchors"]} if s else "UNVERIFIED")
                             for k, s in enumerate(subs)]
    forms = [s["pattern"] if s else None for s in subs]
    children = subs if all(subs) and name.startswith(("double_", "triple_")) else None
    judged = validate_count(count, comp.policy, complete=True, forms=forms, children=children)
    allowed = FORMS.get(position, {}).get(FORM_LEGS[name])
    failed = list(judged.get("failed_ids") or []) + leg_fails
    if allowed is not None and name not in allowed and name != "triangle":
        failed.append(f"position {position}")            # the form is never this wave (A1); a triangle reports T-R1
    status = FAIL if failed else judged["status"]
    guides = dict(judged.get("guides", {}))
    for k, sub in enumerate(subs):                        # a composed leg's own guides are this reading's evidence too
        for g, v in ((sub or {}).get("guides") or {}).items():
            guides[f"leg{k + 1}.{g}"] = v
        if sub and sub.get("anchors"):
            # Prompt 6 H4 / K-F: the composed leg's book guides (M4, ew_guides.score: B size, C vs A, ...) on its own
            # anchors, so e.g. a W flat's expanded-flat B guide is read and shown. Shown only, not weighted: weighting
            # them moves prompt 7's KT1 reading (OPEN_QUESTIONS Q44).
            from ew_guides import score as book_score
            try:
                book, _ = book_score({"pattern": sub["pattern"], "subtype": sub.get("subtype"), "anchors": sub["anchors"],
                                      "direction": 1 if sub["anchors"][1][1] > sub["anchors"][0][1] else -1},
                                     None, comp.policy)
            except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
                book = {}
            sub["book_guides"] = book
    # Prompt 9 F3 / F5 / F13 (ew_ewp.row_guides): the form's frequency in this position, A vs B alternation, A's count.
    from ew_ewp import row_guides
    guides.update(row_guides(name, position, judged.get("subtype"), forms, subs))
    score, detail = score_guides(guides)
    return {**row, "status": status, "failed_ids": failed, "at_limit": judged.get("at_limit", []),
            "split": judged.get("split", []),
            "rules": judged["rules"], "guides": guides, "subtype": judged.get("subtype"),
            "score": score, "score_detail": detail, "composition": [s for s in subs if s],
            "invalidation": judged.get("invalidation"), "pattern": name}


def correction_matrix(swings: Sequence[Pivot], i: int, j: int, position: str, policy: Policy | None = None, *,
                      prior: tuple[float, float] | None = None, forms: Sequence[str] | None = None,
                      prior_idx: tuple[int, int] | None = None, context: dict | None = None,
                      forming: bool = False) -> dict:
    """Every form x partition of swings[i..j] as one correction in `position` (forming: swings[j] is the provisional
    newest extreme - the correction is still forming, so it has no orthodox end yet, prompt 9 E6).

    prior: (start, end) prices of the motive wave this correction retraces (depth); forms: restrict the forms tried.
    Returns {"rows": [...], "passing": [...] (weight-ranked), "rejected": n, "primary", "alternate"}."""
    policy = policy or Policy()
    comp = Composer(swings, policy)
    legs = j - i
    rows = []
    for name in forms or FORM_LEGS:
        k = FORM_LEGS[name]
        if legs < k:
            continue
        for parts in _odd_parts(legs, k, legs):
            if any(p > 1 for p in parts) and policy.max_compose_depth < 1:
                continue
            rows.append(judge_row(comp, i, parts, name, position, policy.max_compose_depth))
    idx_of = {sw.t: sw.idx for sw in swings}
    for r in rows:
        _time_row(r, prior, prior_idx, idx_of, policy, context, forming)
        _lesser_second_row(r, position, prior, context, policy)
    passing = [r for r in rows if r["status"] != FAIL]
    assign(passing, policy)
    for r in rows:
        r["result"] = "FAIL" if r["status"] == FAIL else EQUAL_AT_LIMIT if r.get("at_limit") else \
            "SPLIT" if r.get("split") else r["status"]
        r["depth"] = _depth(r, prior, forming)
        r["confirmation"] = row_confirmation(r["legs"])           # H5: per row
        if r["result"] == "FAIL":
            r["weight"], r["why_text"] = 0.0, "FAIL: " + ", ".join(r.get("failed_ids") or [])
    passing.sort(key=lambda r: (-r["weight"], -r.get("score", 0.0), sum(p > 1 for p in r["parts"]) * -1))
    return {"rows": rows, "passing": passing, "rejected": len(rows) - len(passing),
            "primary": passing[0] if passing else None, "alternate": passing[1] if len(passing) > 1 else None}


def _time_row(row: dict, prior, prior_idx, idx_of: dict, policy: Policy, context: dict | None = None,
              forming: bool = False) -> None:
    """Prompt 7 T1-T7 on one matrix row: PR and TR of the correction against the wave it corrects, its character, the
    form-vs-character guide (T3), and - H4 - the numbers of T4 (alternation with the previous same-direction
    correction), T5 (overbalance against it), T6 (time divider inside a complete context impulse), T7 (degree breaks
    between the row's own legs) and T9 (velocity against the corrected wave). Guides only: they change the row's weight,
    never its rule result."""
    import ew_time as T
    if not prior or not prior_idx or row.get("status") == FAIL:
        return
    from ew_ewp import measure_point
    d = 1 if prior[1] > prior[0] else -1
    # Prompt 9 E6: measured to the correction's orthodox end (its extreme so far while it is still forming).
    _, extreme = measure_point({"anchors": row["anchors"]}, -d, complete=not forming)
    end_idx = idx_of.get(row["anchors"][-1][0])
    rt = T.retracements(prior[0], prior[1], extreme, prior_idx[0], prior_idx[1], end_idx)
    ch = T.character(rt["pr"], rt["tr"], policy)
    leg_idx = [idx_of.get(a[0]) for a in row["anchors"]]
    breaks = T.degree_breaks(row["legs"], leg_idx, policy)
    row["time"] = {**rt, "character": ch, "windows": T.windows(prior_idx[1], rt["bars_wave"], policy),
                   "velocity": T.velocity_ratio(abs(extreme - prior[1]), rt["bars_correction"], abs(prior[1] - prior[0]),
                                                rt["bars_wave"]),
                   "degree_breaks": breaks}
    guides = dict(row.get("guides") or {})
    guides["time_depth"] = T.depth_guide(rt["pr"], rt["tr"], policy)
    guides["time_form"] = T.form_guide(row["form"], ch)
    if None not in leg_idx:
        guides["time_degree"] = {"status": WARN if breaks else PASS, "breaks": len(breaks), "source": "prompt 7 T7"}
    prev = (context or {}).get("prev")
    if prev and rt["bars_correction"] is not None:
        alt = T.alternation_guide(prev.get("character"), ch, prev.get("bars"), rt["bars_correction"])
        ob = T.overbalance(prev.get("bars"), prev.get("points"), rt["bars_correction"], abs(extreme - prior[1]))
        row["time"]["alternation"], row["time"]["overbalance"] = alt, ob
        guides["time_alternation"] = alt
        if ob["status"] != INSUFFICIENT:
            guides["time_overbalance"] = {"status": ob["status"], "time_ratio": ob["time_ratio"],
                                          "price_ratio": ob["price_ratio"], "source": "prompt 7 T5"}
    imp = (context or {}).get("impulse_idx")
    if imp and end_idx is not None:
        div = T.divider_guide(imp[0], end_idx, imp[1], policy)
        row["time"]["divider"] = div
        guides["time_divider"] = div
    row["guides"] = guides
    row["score"], row["score_detail"] = score_guides(guides)


def _lesser_second_row(row: dict, position: str, prior, context: dict | None, policy: Policy) -> None:
    """Prompt 9 F6 (third refinement): a zigzag that is a second wave may reach the second-wave area of lesser degree -
    the end of wave (ii) inside the wave it corrects (context["lesser_second"], read from that wave's own five
    subwaves, never assumed). Guide only (ew_ewp.lesser_second_wave), re-scored before the weights are assigned."""
    ii = (context or {}).get("lesser_second")
    if ii is None or str(position) != "2" or row.get("status") == FAIL or not prior:
        return
    from ew_ewp import KEYS, lesser_second_wave
    got = lesser_second_wave(row["form"], float(row["anchors"][-1][1]), prior, ii, policy)
    if got["status"] == INSUFFICIENT:
        return
    guides = dict(row.get("guides") or {})
    guides[KEYS["F6"]] = got
    row["guides"] = guides
    row["score"], row["score_detail"] = score_guides(guides)


def row_confirmation(legs: list[float]) -> dict | None:
    """H5: one row's confirmation that the correction is complete: a close beyond its last counter-leg end (B, D or the
    last X / Y end) and beyond its farthest counter-leg end - the same levels as the span's primary (_levels)."""
    if len(legs) < 4:
        return None
    d = 1 if legs[1] > legs[0] else -1                    # the correction's direction
    counter = [p for k, p in enumerate(legs) if k % 2 == 0 and 0 < k < len(legs) - 1]
    far = min(counter) if d > 0 else max(counter)
    return {"beyond": [x for x in dict.fromkeys([counter[-1], far])], "direction": -d,
            "reason": "a close beyond the last counter-leg end confirms the correction is complete"}


def _depth(row: dict, prior: tuple[float, float] | None, forming: bool = False) -> float | None:
    """How deep the correction retraced the prior motive wave, measured from the wave's orthodox end to the
    correction's orthodox end (prompt 9 E6, ew_ewp.measure_point / depth_from_orthodox; the extreme so far while the
    correction is still forming)."""
    if not prior or prior[1] == prior[0]:
        return None
    from ew_ewp import measure_point, signed_depth
    d = 1 if prior[1] > prior[0] else -1
    _, end = measure_point({"anchors": row["anchors"]}, -d, complete=not forming)
    return round(signed_depth(prior, end), 3)


def label_test(swings: Sequence[Pivot], i: int, j: int, form: str, position: str, policy: Policy | None = None,
               parts: tuple | None = None) -> dict:
    """N1: labels supplied with the input are a hypothesis - judge that form (on single-leg parts unless `parts`) and
    return its result, the rule IDs that fail and the best structure that passes instead."""
    policy = policy or Policy()
    comp = Composer(swings, policy)
    parts = parts or tuple([1] * FORM_LEGS[form])
    tested = judge_row(comp, i, parts, form, position, policy.max_compose_depth)
    if sum(parts) != j - i:
        tested = {**tested, "status": FAIL, "failed_ids": [*tested.get("failed_ids", []), "span"]}
    best = correction_matrix(swings, i, j, position, policy)["primary"]
    return {"hypothesis": form, "result": "FAIL" if tested["status"] == FAIL else tested["status"],
            "failed_ids": tested.get("failed_ids", []), "instead": best}


PASS_LIKE = (PASS, EQUAL_AT_LIMIT)
__all__ = ["correction_matrix", "label_test", "judge_row", "CHARACTER", "FORM_LEGS", "CORR", "MOT", "rule_id"]


def span_readings(swings: Sequence[Pivot], i: int, j: int, position: str, policy: Policy | None = None, *,
                  prior: tuple[float, float] | None = None, prior_idx: tuple[int, int] | None = None,
                  context: dict | None = None, forming: bool = False) -> dict:
    """forming: swings[j] is the provisional newest extreme (the span's correction is still forming; prompt 9 E6).
    context (prompt 7 H4, optional): {"prev": the previous same-direction correction of the context count (wave 2
    when this span is wave 4) as {"character", "bars", "points"}, "impulse_idx": (bar index of wave 1's start, of
    wave 5's end) when the context impulse is complete} - adds T4-T6 to every row.
    The correction starting at swings[i] may end at any later pivot of its own direction; the pivots after its end
    are then the forming next motive wave (i, ii, ...), judged by the impulse rules (an EQUAL-AT-LIMIT there lowers the
    reading's weight). Every (end, form, partition) reading that passes is weighted over the whole span.
    Returns {"readings": [...] weight-ranked, "rows": all matrix rows, "primary", "alternate", "levels"}."""
    from ew_rules import evaluate
    policy = policy or Policy()
    readings, rows = [], []
    for end in range(i + 3, j + 1, 2):
        m = correction_matrix(swings, i, end, position, policy, prior=prior, prior_idx=prior_idx, context=context,
                              forming=forming and end == j)
        rows.extend(m["rows"])
        tail = [s.price for s in swings[end:j + 1]]
        forming = evaluate("impulse", tail, complete=False, policy=policy) if len(tail) >= 2 else None
        if forming is not None and forming["status"] == FAIL:
            continue                                     # the remainder cannot start the next motive wave
        for r in m["passing"]:
            reading = dict(r, end=end, forming=None)
            if forming is not None:
                reading["forming"] = {"labels": ["i", "ii", "iii", "iv", "v"][:len(tail) - 1], "prices": tail,
                                      "status": forming["status"], "at_limit": forming.get("at_limit", [])}
                reading["at_limit"] = list(r.get("at_limit", [])) + [f"next wave {x}" for x in forming.get("at_limit", [])]
            readings.append(reading)
    for r in readings:
        r["span"] = (i, j)
    assign(readings, policy, group=lambda r: r["span"])          # one share over the whole span, every end
    for r in readings:
        r["anchors_span"] = (swings[i].t, swings[j].t)
    readings.sort(key=lambda r: (-r["weight"], -r.get("score", 0.0)))
    primary = readings[0] if readings else None
    return {"readings": readings, "rows": rows, "primary": primary,
            "alternate": next((r for r in readings[1:] if r["end"] != (primary or {}).get("end")), None)
            or (readings[1] if len(readings) > 1 else None),
            "levels": _levels(swings, i, primary, prior)}


def _levels(swings: Sequence[Pivot], i: int, primary: dict | None, prior: tuple[float, float] | None) -> dict:
    """The primary's levels: the rule level of the larger wave (the prior motive's start: wave 2 never beyond it),
    'correction complete' void beyond its extreme, and the confirmation beyond its last counter-leg end and its
    counter extreme."""
    if not primary:
        return {}
    legs = primary["legs"]
    d = 1 if legs[1] > legs[0] else -1                    # the correction's direction
    extreme = min(legs) if d < 0 else max(legs)
    end = primary.get("end", i + len(legs) - 1)
    counter = [p for k, p in enumerate(s.price for s in swings[i:end + 1]) if k % 2 == 0 and k > 0]   # B / X ends
    last = counter[-1] if counter else None
    far = (min(counter) if d > 0 else max(counter)) if counter else None
    return {"rule_level": prior[0] if prior else None, "void_beyond": extreme,
            "confirm_beyond": [x for x in dict.fromkeys([last, far]) if x is not None]}


def structures_rule(n_structures: int) -> list[str]:
    """C-R1 / ZZ-R1: a combination has at most three structures (W-X-Y-X-Z); more is not a combination."""
    return ["C-R1"] if n_structures > 3 else []
