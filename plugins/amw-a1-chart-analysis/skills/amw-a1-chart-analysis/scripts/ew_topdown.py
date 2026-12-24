"""Prompt 12 X2 / X3: top-down degree reading over the whole visible chart, NEST-1, discrimination (report only).

X2.1 Readings by price-swing size as well as bar width: each Policy.swing_fractions level (a fraction of the visible
     price range) and each Policy.swing_atr_multiples level (x the mean true range of the visible bars) is run with every
     prompt 6 G1 bar width (Policy.reading_thresholds): the width's confirmed pivots (ew_pivots, with the range's
     extremes) are filtered to swings of at least that size. Readings with the same swings are one reading.
     Candidates come from the WHOLE series of each reading (every start / end), bounded by Policy.max_candidates judged
     counts in a fixed order (largest reading first, then larger price span first), never by recency.
X2.2 Top-down order. Step 1 (largest): the largest completed structure - the rule-passing count, read from the largest
     reading down, that starts at the visible range's extreme (highest high / lowest low; else the largest span),
     preferably ends at the other extreme, and ends before the reading's newest swing (ranking: _key_largest,
     OPEN_QUESTIONS Q90; legs read on the smaller readings, leg_reading). Step 2 (following): what starts at its end (complete or forming).
     Step 3 (forming): the newest leg's sub-count on the next smaller readings (nested inside the larger count).
X2.3 NEST-1 (book: every wave is part of a larger wave and divides into smaller ones - VG App. A fractal principle;
     EWP: degree is set by position relative to the encompassing wave): a pattern may not straddle the end (or start)
     of a completed larger-degree wave - one anchor strictly inside that wave and one beyond its end - unless the whole
     larger wave lies inside ONE leg of the pattern (then the pattern is of larger degree). E.g. a flat whose A and B
     are waves 4 and 5 of a finished impulse is rejected with ID NEST-1. Rejected counts are listed, never used.
X2.4 A five (the largest structure) states no trend until its position in the larger reading / higher timeframe is
     checked (prompt 9 E4): without a larger context it is "A or 1" (trend NOT_UNTIL_NESTED).
X2.5 With a higher-timeframe context (ew_engine.run_timeframes) the larger timeframe's structure is reported as
     `context` and the smaller timeframe's largest structure must lie inside one of its legs (`nested_in_context`).
X3.1 Deterministic: every loop runs over sorted data, ties break by time and price; no set / dict order or randomness.
X3.2 Discrimination: the top two counts at the current position; within Policy.alternate_margin weight points ->
     AMBIGUOUS with both counts, the deciding feature and the DECIDING LEVEL (ew_decide.deciding), never a 50 / 50
     primary.
X3.3 Every applicable guide of prompts 6-9 (ew_guides.score incl. time, channel, EWP guides) is listed per count with a
     "why" column; the discrimination's why table compares the two counts guide by guide.
Closed bars only; no clock logic; nothing here ranks the main engine's counts or touches setups / orders.
"""
from __future__ import annotations

from types import SimpleNamespace

from ew_types import FAIL, HIGH, INSUFFICIENT, LOW, PASS, PENDING, WARN, Pivot, Policy, direction, new_count

STATUS = {PASS: 0, INSUFFICIENT: 1, PENDING: 2}
NEST_ID = "NEST-1"


# ---- X2.1 readings ----------------------------------------------------------------------------------------------

def mean_true_range(rows: list) -> float:
    """Mean true range of the visible bars (high - low, widened by a gap to the previous close)."""
    out, prev = [], None
    for r in rows:
        hi, lo = float(r.high), float(r.low)
        if prev is not None:
            hi, lo = max(hi, prev), min(lo, prev)
        out.append(hi - lo)
        prev = float(r.close)
    return sum(out) / len(out) if out else 0.0


def swing_filter(points: list[Pivot], threshold: float) -> list[Pivot]:
    """Alternating swings whose every leg is at least `threshold` in price: a smaller opposite swing is skipped and a
    later same-side extreme replaces the earlier one (a tie keeps the later pivot, as M1)."""
    out: list[Pivot] = []
    for p in points:
        if not out:
            out.append(p)
        elif p.kind == out[-1].kind:
            if p.side * (p.price - out[-1].price) >= 0:
                out[-1] = p
        elif abs(p.price - out[-1].price) >= threshold:
            out.append(p)
    return out


def _provisional(swings: list[Pivot], rows: list, threshold: float) -> list[Pivot]:
    """The newest extreme after the last swing (opposite kind), not yet confirmed by a width window: added as a
    provisional swing known at the last closed bar when its move from the last swing reaches the threshold."""
    if not swings:
        return swings
    last = swings[-1]
    # A later bar beyond the last swing in its own direction: the swing still runs - its newest extreme (provisional).
    own = [(float(r.high) if last.kind == HIGH else float(r.low), i) for i, r in enumerate(rows) if r.t > last.t]
    if own:
        ext = max(v for v, _ in own) if last.kind == HIGH else min(v for v, _ in own)
        if last.side * (ext - last.price) > 0:
            i = max(k for v, k in own if v == ext)
            swings = swings[:-1] + [Pivot(idx=i, t=rows[i].t, known=rows[-1].t, price=ext, kind=last.kind,
                                          degree="provisional")]
            last = swings[-1]
    tail = [(i, r) for i, r in enumerate(rows) if r.t > last.t]
    if not tail:
        return swings
    want = LOW if last.kind == HIGH else HIGH
    vals = [(float(r.low) if want == LOW else float(r.high), i) for i, r in tail]
    target = min(v for v, _ in vals) if want == LOW else max(v for v, _ in vals)
    i = max(k for v, k in vals if v == target)
    if abs(target - last.price) < threshold:
        return swings
    return swings + [Pivot(idx=i, t=rows[i].t, known=rows[-1].t, price=target, kind=want, degree="provisional")]


def _finest(rows: list, policy: Policy) -> list[Pivot]:
    """The smallest bar width's pivots with no swing-size filter: the last subdivision evidence level."""
    from ew_pivots import alternate, pivots, with_extremes
    w = max(1, min(int(x) for x in policy.reading_thresholds) // 2)
    return with_extremes(alternate(pivots(rows, w, "lower", merge_equal=policy.merge_equal_extremes)), rows, "lower")


def readings(rows: list, policy: Policy) -> list[dict]:
    """X2.1: one reading per (swing size, bar width), largest swing size first, then the larger width; duplicates
    (the same swings) are merged into the first (`same_as` lists the merged names)."""
    from ew_pivots import alternate, pivots, with_extremes
    if len(rows) < 3:
        return []
    span = max(float(r.high) for r in rows) - min(float(r.low) for r in rows)
    atr = mean_true_range(rows)
    sizes = [(f"{100 * f:g}% of range", float(f) * span, float(f), None) for f in policy.swing_fractions]
    sizes += [(f"{m:g} x ATR", float(m) * atr, (float(m) * atr / span) if span else 0.0, float(m))
              for m in policy.swing_atr_multiples]
    widths = sorted({int(w) for w in policy.reading_thresholds}, reverse=True)
    base = {}
    for w in widths:
        if len(rows) > 2 * w:
            base[w] = with_extremes(alternate(pivots(rows, w, "middle", merge_equal=policy.merge_equal_extremes)),
                                    rows, "middle")
    out, seen = [], {}
    for name, th, frac, mult in sorted(sizes, key=lambda s: (-s[1], s[0])):
        if th <= 0:
            continue
        for w in widths:
            if w not in base:
                continue
            sw = _provisional(swing_filter(base[w], th), rows, th)
            key = tuple((p.t, p.kind) for p in sw)
            label = f"{name} / w{w}"
            if key in seen:
                seen[key]["same_as"].append(label)
                continue
            rd = {"name": label, "swing_fraction": round(frac, 4), "bar_width": w, "pivots": len(sw),
                  "threshold": round(th, 6), "atr_multiple": mult, "same_as": [], "_swings": sw}
            seen[key] = rd
            out.append(rd)
    return out


# ---- judging (the main engine's M3 + guides) ---------------------------------------------------------------------

class Judge:
    """M3 rules, lower-degree subdivision evidence (the next smaller reading) and the prompt 6-9 guides, counted
    against Policy.max_candidates."""

    def __init__(self, rows: list, policy: Policy):
        from ew_counts import _row
        self.rows = rows
        self.bar_rows = [_row(r) for r in rows]
        self.policy = policy
        self.calls = 0
        self.total = 0
        self.leg_memo: dict = {}
        self.failed_forming: list[dict] = []      # ENG-COUNT R1 / R3: motive / diagonal label sets a rule removed

    def _note_fail(self, count: dict, judged: dict) -> None:
        """ENG-COUNT: keep the latest-ending motive / diagonal label sets that a rule removed (their FAIL rule keys), so
        the panel can name which rule removed which count; at most Policy.nest_rejected_max per form."""
        if judged.get("status") != FAIL or count.get("pattern") not in MOTIVE_FORMS or len(count["anchors"]) < 4:
            return
        a = [(int(x[0]), float(x[1])) for x in count["anchors"]]
        rec = {"pattern": count["pattern"], "anchors": a,
               "rules": [k for k, v in (judged.get("rules") or {}).items() if v == FAIL]}
        self.failed_forming.append(rec)
        self.failed_forming.sort(key=lambda r: (-r["anchors"][-1][0], r["anchors"][0][0], -len(r["anchors"])))
        del self.failed_forming[int(self.policy.nest_rejected_max) * len(MOTIVE_FORMS):]

    def next_step(self) -> None:
        """Owner G0 round 1: each top-down step (largest, following, forming) gets its own Policy.max_candidates budget -
        a long series must never leave the current position unread because the largest structure used it all."""
        self.total += self.calls
        self.calls = 0

    @property
    def spent(self) -> bool:
        return self.calls >= int(self.policy.max_candidates)

    def __call__(self, count: dict, lower: tuple | None, complete: bool) -> dict:
        """lower: (reading index, [pivot lists of the smaller readings, next smaller first]) or None."""
        from ew_compose import composition_forms
        from ew_counts import composed_leg_guides, guide_scores, lower_evidence, score_guides
        from ew_patterns import subdivision_evidence
        from ew_rules import validate_count
        self.calls += 1
        forms, children = composition_forms(count)
        quick = validate_count(count, self.policy, complete=complete, forms=forms, children=children)
        if quick["status"] == FAIL:
            self._note_fail(count, quick)
            return quick
        own = count.get("subdivisions")
        own = own if isinstance(own, list) else ["UNVERIFIED"] * (len(count["anchors"]) - 1)
        merged = []
        for k in range(len(count["anchors"]) - 1):
            if isinstance(own[k], dict):
                merged.append(own[k])
                continue
            level, lists = lower if lower else (None, ())
            leg = (count["anchors"][k], count["anchors"][k + 1], level)
            if leg not in self.leg_memo:
                # The leg's subdivision on the smaller readings: of the readings that resolve it, the one that shows
                # the most sub-waves (a five read where all five waves are visible is not overruled by a coarser
                # reading that dropped one swing and reads three); a tie keeps the smaller reading.
                self.leg_memo[leg] = "UNVERIFIED"
                for pts in lists:
                    got = leg_reading(leg[0], leg[1], pts, self.policy)
                    if isinstance(got, dict) and (not isinstance(self.leg_memo[leg], dict)
                                                  or len(got["anchors"]) >= len(self.leg_memo[leg]["anchors"])):
                        self.leg_memo[leg] = got
            entry = self.leg_memo[leg]
            merged.append(dict(entry, leg=k + 1) if isinstance(entry, dict) else "UNVERIFIED")
        count = dict(count, subdivisions=merged, evidence_read=True)        # owner G0 round 7 F1: the legs were read
        judged = validate_count(count, self.policy, complete=complete, forms=forms, children=children)
        self._note_fail(count, judged)
        judged["complete"] = complete
        if judged["status"] == FAIL:
            return judged
        book, _ = guide_scores(judged, self.bar_rows, self.policy, lower_evidence(judged))
        judged["guides"] = {**judged["guides"], **book, **composed_leg_guides(judged)}
        judged["guides"].update(g2_guides(judged))                       # AMW-DIAG fix 3 (G-2 at every position)
        judged["score"], judged["score_detail"] = score_guides(judged["guides"])
        return judged


# ---- AMW-DIAG fix 3: method G-2 / EWP-F3 at every position -------------------------------------------------------

def _running_geometry(anchors: list) -> bool:
    """A flat's running shape from its four anchors: B beyond the start of A and C short of A's end (the subtype name
    is set by M3 only once every leg is read; the shape is read here so a provisional flat counts too)."""
    if len(anchors) != 4:
        return False
    p = [float(a[1]) for a in anchors]
    d = 1 if p[1] > p[0] else -1
    return d * (p[2] - p[0]) < 0 and d * (p[3] - p[1]) < 0


def running_flats(count: dict | None) -> list[str]:
    """Where a running flat stands in the count: "self" or "leg<k>" (any depth, the outer leg number) - X, B, 2, 4
    or any other position (method G-2: a running flat is very rare, never primary while another count passes). Only
    a flat whose C is done is read by its shape (prompt 4 A4: with C forming, B beyond A's start reads as expanded)."""
    if not count:
        return []
    out = []
    done = bool(count.get("complete"))
    if "flat" in str(count.get("pattern")) and ("running" in str(count.get("subtype") or "")
                                               or (done and _running_geometry(count.get("anchors") or []))):
        out.append("self")
    legs_n = len(count.get("anchors") or []) - 1

    def walk(legs, top, last_open):
        for leg in legs or []:
            k = top or leg.get("leg")
            is_open = leg.get("forming") or (last_open and leg.get("leg") == (legs_n if top is None else leg.get("leg")))
            if "flat" in str(leg.get("pattern")) and ("running" in str(leg.get("subtype") or "")
                                                     or (not is_open and _running_geometry(leg.get("anchors") or []))):
                out.append(f"leg{k}")
            walk(leg.get("composition"), k, False)
    walk(count.get("composition"), None, not done)
    return sorted(set(out))


def g2_guides(count: dict) -> dict:
    """The EWP-F3 guide (WARN, never primary) on every running flat inside the count, keyed per leg so it weighs as
    the F3 guide itself (ew_likelihood._w)."""
    from ew_ewp import KEYS, _g
    out = {}
    for where in running_flats(count):
        if where == "self" and (count.get("guides") or {}).get(KEYS["F3flat"]):
            continue                                       # M4 already set it on the count's own form
        key = KEYS["F3flat"] if where == "self" else f"{where}.{KEYS['F3flat']}"
        out[key] = _g(WARN, "F3", "EWP-F3", "running flat (very rare)", never_primary=True, position=where)
    return out


def never_primary(c: dict) -> bool:
    return bool(running_flats(c))


def leg_reading(start: tuple, end: tuple, pts: list[Pivot], policy: Policy) -> dict | str:
    """One leg's subdivision on a smaller reading: the leg's end points plus that reading's pivots strictly inside it
    must form exactly 4 or 6 alternating anchors (as ew_patterns._leg_evidence); the best non-FAIL reading by rule
    status, then the simpler form (OPEN_QUESTIONS Q16: one correction before a double before a triple - so a 5-leg
    run whose only 3-wave readings are triples reads as a five). A five / three tie left after that is UNVERIFIED."""
    from ew_patterns import CORRECTIVE, MOTIVE, UNVERIFIED, _counts_for_window, _anchor_pivot
    from ew_pivots import alternate
    from ew_rules import validate_count
    try:
        d = direction(start[1], end[1])
    except ValueError:
        return UNVERIFIED
    first = _anchor_pivot(start, LOW if d > 0 else HIGH, "lower")
    last = _anchor_pivot(end, HIGH if d > 0 else LOW, "lower")
    inner = [p for p in pts if start[0] < p.t < end[0]]
    seq = alternate([first, *inner, last])
    if len(seq) not in (4, 6) or seq[0] is not first or seq[-1] is not last:
        return UNVERIFIED
    try:
        raw = _counts_for_window(seq)
    except ValueError:
        return UNVERIFIED
    alive = [c for c in (validate_count(c, policy, complete=True) for c in raw) if c.get("status") in STATUS]
    if not alive:
        return UNVERIFIED
    best = min((STATUS[c["status"]], _complexity(c["pattern"])) for c in alive)
    top = [c for c in alive if (STATUS[c["status"]], _complexity(c["pattern"])) == best]
    families = sorted({"MOTIVE" if c["pattern"] in MOTIVE else "CORRECTIVE" for c in top})
    if len(families) != 1:
        return UNVERIFIED
    pick = top[0]
    family = families[0]
    assert pick["pattern"] in MOTIVE | CORRECTIVE
    return {"family": family, "waves": 5 if family == "MOTIVE" else 3, "pattern": pick["pattern"],
            "status": pick["status"], "score": pick.get("score", 0.0), "anchors": list(pick["anchors"])}


def _plain(swings: list[Pivot], s: int, e: int) -> list[dict]:
    from ew_patterns import IN_PROGRESS, PATTERNS_BY_SIZE
    window = swings[s:e + 1]
    names = PATTERNS_BY_SIZE.get(len(window)) or IN_PROGRESS.get(len(window)) or ()
    try:
        d = direction(window[0].price, window[1].price)
    except (ValueError, IndexError):
        return []
    anchors = [(p.t, p.price, p.known) for p in window]
    return [new_count(n, d, anchors, degree="middle") for n in names]


def span_counts(swings: list[Pivot], s: int, e: int, policy: Policy, judge: Judge, lower, comp, *,
                forming: bool) -> list[dict]:
    """Every count over swings[s..e] (e - s legs): consecutive windows (3 / 5 legs; 4 legs = forming impulse /
    triangle) and composed ones (a leg = a run of 3 or 5 legs, ew_compose), judged; FAILs included (for NEST-1 the
    caller needs the passing ones only)."""
    from ew_compose import COMPOSED_BY_LEGS, _odd_parts, forming_parts
    legs = e - s
    out = []
    if legs in (3, 5) or (forming and legs == 4):
        for c in _plain(swings, s, e):
            if judge.spent:
                return out
            out.append(judge(c, lower, not forming))
    if int(policy.max_compose_depth) <= 0 or legs > int(policy.compose_max_legs):
        return _with_g10(out, swings, s, e, policy, judge, lower, forming)
    for k in (3, 5) + ((4,) if forming else ()):
        # AMW-DIAG fix 1: a forming count's last leg may itself be a forming five (waves 1-4 done, 5 running)
        splits = _odd_parts(legs, k, legs) + (forming_parts(legs, k, int(policy.compose_max_legs))
                                              if forming and k in (3, 5) else [])
        for parts in splits:
            if not any(p > 1 for p in parts):
                continue
            for name in COMPOSED_BY_LEGS[k]:
                if judge.spent:
                    return out
                got = comp._judge_parts(s, parts, name, int(policy.max_compose_depth), run_forming=False, nested=False,
                                        judge=lambda c: judge(c, lower, not forming), last_forming=forming)
                if got is not None:
                    out.append(got)
    return _with_g10(out, swings, s, e, policy, judge, lower, forming)


# ---- AMW-DIAG fix 1: method G-10 (a failed impulse count always adds its alternates) --------------------------------

IMPULSE_FAILS = ("wave_4_territory", "wave_3_not_shortest")          # I-R3 / I-R2: the failed impulse of G-10


def _failed_impulse(c: dict) -> bool:
    return c.get("pattern") == "impulse" and c.get("status") == FAIL and \
        any((c.get("rules") or {}).get(r) == FAIL for r in IMPULSE_FAILS)


def _with_g10(out: list[dict], swings: list[Pivot], s: int, e: int, policy: Policy, judge: "Judge", lower,
              forming: bool) -> list[dict]:
    """G-10: where an impulse on a span FAILs I-R3 (wave 4 in wave 1's territory) or I-R2 (wave 3 the shortest), the
    span's diagonal readings (D-R1..D-R5, leading and ending on the same anchors) are always judged and, on a forming
    span, so is "1-2, i-ii, extended 3 in the making" (the failed count's waves 3 and 4 read as i and ii of a wave 3
    that is still forming). Rules decide each (never a reject here)."""
    failed = [c for c in out if _failed_impulse(c)]
    if not failed:
        return out
    have = {_ckey(c) for c in out}
    for f in failed:
        for name in ("leading", "ending"):
            c = new_count(name, f["direction"], list(f["anchors"]), degree="middle")
            if isinstance(f.get("subdivisions"), list):
                c["subdivisions"] = [x if isinstance(x, dict) and x.get("composed") else "UNVERIFIED"
                                     for x in f["subdivisions"]]
            if f.get("composition"):
                c["composition"] = f["composition"]
            if _ckey(c) in have or judge.spent:
                continue
            have.add(_ckey(c))
            out.append(judge(c, lower, not forming))
        x3 = _extended_third(f, policy, judge, lower) if forming else None
        if x3 is not None and _ckey(x3) not in have:
            have.add(_ckey(x3))
            out.append(x3)
    return out


def _extended_third(f: dict, policy: Policy, judge: "Judge", lower) -> dict | None:
    """G-10 "1-2, i-ii, extended 3 in the making": waves 1 and 2 of the failed count stay; its waves 3 and 4 are i and
    ii of wave 3, which is still forming (a three-anchor impulse, wave 3 open). The inner i-ii must hold their own
    rule (ii not beyond the start of i, I-R1); else None."""
    a = list(f["anchors"])
    if len(a) < 5 or judge.spent:
        return None
    d = int(f["direction"])
    if d * (float(a[4][1]) - float(a[2][1])) <= 0:          # ii beyond the start of i (I-R1 one degree down)
        return None
    c = new_count("impulse", d, a[:3], degree="middle")
    subs = f.get("subdivisions") if isinstance(f.get("subdivisions"), list) else []
    c["subdivisions"] = [subs[k] if k < len(subs) and isinstance(subs[k], dict) and subs[k].get("composed")
                         else "UNVERIFIED" for k in range(2)]
    got = judge(c, lower, False)
    if not _ok(got):
        return None
    got["composition"] = list(got.get("composition") or []) + [
        {"leg": 3, "pattern": "impulse", "subtype": None, "status": PENDING, "family": "MOTIVE",
         "anchors": [a[2], a[3], a[4]], "labels": [(a[3][0], a[3][1], "i"), (a[4][0], a[4][1], "ii")], "warns": [],
         "composition": [], "forming": True}]
    got["g10"] = "extended 3 in the making (G-10)"
    return got


def _times(count: dict) -> list:
    return [a[0] for a in count["anchors"]]


def _span(count: dict) -> float:
    p = [float(a[1]) for a in count["anchors"]]
    return max(p) - min(p)


def _complexity(pattern: str) -> int:
    return 2 if str(pattern).startswith("triple_") else 1 if str(pattern).startswith("double_") else 0


MOTIVE_FORMS = {"impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending"}


def _ok(c: dict) -> bool:
    return c.get("status") in STATUS


# ---- X2.3 NEST-1 ---------------------------------------------------------------------------------------------------

def nest1(count: dict, structures: list[dict]) -> str | None:
    """The NEST-1 reason when the count straddles the end (or start) of a completed larger-degree wave, else None.
    structures: [{"times": [T0..Tn], "labels": [...], "pattern"}] of completed larger counts (their waves complete)."""
    a = _times(count)
    for st in structures:
        B = st["times"]
        t0, tn = B[0], B[-1]
        if a == B:
            continue
        one_leg = any(a[i] <= t0 and a[i + 1] >= tn for i in range(len(a) - 1))
        inside = [t for t in a if t0 < t < tn]
        if not one_leg and inside and any(t > tn for t in a):
            return f"anchors inside the completed {st['pattern']} and beyond its end (degree mixing)"
        if not one_leg and inside and any(t < t0 for t in a):
            return f"anchors before the start of the completed {st['pattern']} and inside it (degree mixing)"
        if a[0] <= t0 and a[-1] >= tn:
            continue                                     # covers the whole structure: same or larger degree
        for i in range(1, len(B)):
            lo, hi = B[i - 1], B[i]
            if any(lo < t < hi for t in a) and (any(t > hi for t in a) or any(t < lo for t in a)):
                return f"anchors straddle the end of wave {st['labels'][i]} of the completed {st['pattern']}"
    return None


# ---- report shapes -------------------------------------------------------------------------------------------------

def _why(detail: dict) -> str:
    bits = []
    for k in sorted(detail):
        if k in ("status",):
            continue
        v = detail[k]
        if isinstance(v, float):
            bits.append(f"{k}={v:.3g}")
        elif isinstance(v, (int, str, bool)) and len(str(v)) <= 60:
            bits.append(f"{k}={v}")
    return f"{detail.get('status')}" + (": " + ", ".join(bits) if bits else "")


def guide_rows(count: dict) -> list[dict]:
    """X3.3: every guide on the count (M3 strings and M4 / prompt 6-9 dicts) with score +1 met / -1 deviation /
    0 not evaluated and its why."""
    rows = []
    for gid in sorted(count.get("guides") or {}):
        v = count["guides"][gid]
        detail = v if isinstance(v, dict) else {"status": v}
        st = detail.get("status")
        rows.append({"id": gid, "status": st, "score": 1 if st == PASS else -1 if st == WARN else 0,
                     "why": _why(detail)[:160]})
    return rows


def struct(count: dict | None, degree: int, rows: list, *, reading: str | None = None) -> dict | None:
    if not count:
        return None
    from ew_readings import _label_set
    from ew_rules import rule_id
    index = {r.t: i for i, r in enumerate(rows)}
    names = _label_set(count["pattern"])
    labels = [{"label": names[k] if k < len(names) else str(k), "index": index.get(a[0]), "price": float(a[1]),
               "degree": degree, "t": a[0]} for k, a in enumerate(count["anchors"])]
    sub = []
    for leg in count.get("composition") or []:
        for t, price, lab in leg.get("labels") or []:
            sub.append({"label": lab, "index": index.get(t), "price": float(price), "degree": degree + 1, "t": t})
    return {"pattern": count["pattern"], "subtype": count.get("subtype"), "direction": count.get("direction"),
            "degree": degree, "labels": labels, "sub_labels": sorted(sub, key=lambda x: (x["t"], x["price"])),
            "rules": [{"id": rule_id(count["pattern"], k), "key": k, "status": v}
                      for k, v in sorted((count.get("rules") or {}).items())],
            "guides": guide_rows(count), "score": count.get("score"), "status": count.get("status"),
            # Step 3 / G2: each leg's subdivision read on the smaller readings (5 / 3 waves, or None = unverified).
            "legs": [{"leg": k + 1, "waves": s.get("waves"), "pattern": s.get("pattern")} if isinstance(s, dict) else
                     {"leg": k + 1, "waves": None, "pattern": None}
                     for k, s in enumerate(count.get("subdivisions") if isinstance(count.get("subdivisions"), list)
                                           else [None] * (len(count["anchors"]) - 1))],
            "complete": bool(count.get("complete")), "reading": reading,
            "invalidation": (count.get("invalidation") or {}).get("price"),
            "confirmation": (count.get("confirmation") or {}).get("price")}


def _missing(c: dict) -> int:
    """Rules still missing evidence. AMW-DIAG fix 1: a diagonal's position rule (D-R4 / D-R6: leading as 1 / A, ending
    as 5 / C) cannot be read from the count itself - its place in the larger count decides it - so it is not counted
    against the diagonal when counts are ranked (it stays INSUFFICIENT_DATA in the rules)."""
    diag = c.get("pattern") in ("leading", "ending")
    return sum(v == INSUFFICIENT for k, v in (c.get("rules") or {}).items() if not (diag and k == "wave_position"))


def _verified(c: dict) -> int:
    subs = c.get("subdivisions")
    return sum(isinstance(x, dict) for x in subs) if isinstance(subs, list) else 0


# Book subdivision of each form, leg by leg (VG App. A: impulse 5-3-5-3-5, I-R; zigzag 5-3-5, Z-R1; flat 3-3-5, F-R1;
# triangle and combinations 3-3-3(-3-3), T-R / C-R; ending diagonal 3-3-3-3-3, D-R5; leading diagonal 5-3-5-3-5 or
# 3-3-3-3-3, EWP). A rule in the book; here it is used for ranking when only SOME legs are read on the smaller readings
# (the M3 rule itself needs every leg and stays INSUFFICIENT_DATA until then).
SUBDIVISION = {"impulse": ((5,), (3,), (5,), (3,), (5,)), "zigzag": ((5,), (3,), (5,)), "flat": ((3,), (3,), (5,)),
               "triangle": ((3,),) * 5, "ending": ((3,),) * 5, "leading": ((5, 3), (3,), (5, 3), (3,), (5, 3)),
               "double_zigzag": ((3,),) * 3, "double_three": ((3,),) * 3, "triple_zigzag": ((3,),) * 5,
               "triple_three": ((3,),) * 5}


def _subdivision_fit(c: dict) -> tuple[int, int]:
    """(legs read against the form's book subdivision, legs read in agreement)."""
    name = c["pattern"]
    form = SUBDIVISION.get("impulse" if name in ("extended_1", "extended_3", "extended_5", "truncated") else name)
    subs = c.get("subdivisions")
    if not form or not isinstance(subs, list):
        return 0, 0
    bad = good = 0
    for want, got in zip(form, subs):
        if isinstance(got, dict) and got.get("waves") in (3, 5):
            if got["waves"] in want:
                good += 1
            else:
                bad += 1
    return bad, good


def legs_clean(c: dict) -> bool:
    """Owner G0 round 4 fix 2: every leg of a completed count holds its book inner count (SUBDIVISION) on the smaller
    readings - the largest structure is resolved only then."""
    name = c["pattern"]
    form = SUBDIVISION.get("impulse" if name in ("extended_1", "extended_3", "extended_5", "truncated") else name)
    subs = c.get("subdivisions") if isinstance(c.get("subdivisions"), list) else []
    for k in range(len(c["anchors"]) - 1):
        waves = subs[k].get("waves") if k < len(subs) and isinstance(subs[k], dict) else None
        if waves not in (3, 5) or (form and k < len(form) and waves not in form[k]):
            return False
    return True


def _key_largest(c: dict, extremes: set, range_span: float, policy: Policy) -> tuple:
    """From a range extreme; ending at the OTHER range extreme (X2.2: the move between the visible extremes is the
    largest completed move - a count that runs past the far extreme into the reaction mixes the move with what follows
    it); larger span; rule status (PASS first, fewer rules missing evidence); the simpler form (OPEN_QUESTIONS Q16)
    after fewer legs whose read subdivision contradicts the form; more legs that agree; the guide likelihood (prompt 6
    N4 weights); more anchors; guide score; earlier start."""
    from ew_likelihood import raw_weight
    a0 = (c["anchors"][0][0], float(c["anchors"][0][1]))
    a1 = (c["anchors"][-1][0], float(c["anchors"][-1][1]))
    bad, good = _subdivision_fit(c)
    return (0 if a0 in extremes else 1, 0 if a0 in extremes and a1 in extremes and a1 != a0 else 1,
            -round(_span(c) / range_span, 3) if range_span else 0,
            STATUS.get(c["status"], 9), _missing(c), bad, _complexity(c["pattern"]), -good,
            -round(raw_weight(c, policy)[0], 6), -len(c["anchors"]), -float(c.get("score") or 0), c["anchors"][0][0],
            c["pattern"])


def _key_current(c: dict) -> tuple:
    bad, good = _subdivision_fit(c)
    return (STATUS.get(c["status"], 9), _missing(c), bad, _complexity(c["pattern"]), -good,
            -float(c.get("weight_raw", c.get("score")) or 0), -float(c.get("score") or 0), -len(c["anchors"]),
            c["anchors"][0][0], c["pattern"])


PLAIN = {"zigzag", "flat", "impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending"}


def _context_candidates(context: dict | None, rows: list, policy: Policy, judge: "Judge", lower) -> list[dict]:
    """Owner G0 round 1 (higher-TF context): the higher timeframe's completed largest structure, placed on this
    timeframe's own bars (each anchor = the bar of this timeframe, inside the higher bar, whose high / low IS that price),
    judged here by this timeframe's rules and guides. Only plain forms; never when an anchor is not on this chart."""
    if not context or not rows:
        return []
    st = context.get("largest") or {}
    if st.get("pattern") not in PLAIN or not st.get("complete", True):
        return []
    span = float(context.get("bar_span") or 0)
    anchors = []
    for lb in st.get("labels") or []:
        t, price = lb.get("t"), float(lb["price"])
        if t is None:
            return []
        hit = [r for r in rows if t - span < r.t <= t and price in (float(r.high), float(r.low))]
        if not hit:
            return []
        anchors.append((hit[0].t, price, hit[0].t))
    if len(anchors) < 4:
        return []
    try:
        d = direction(anchors[0][1], anchors[1][1])
    except ValueError:
        return []
    got = judge(new_count(st["pattern"], d, anchors, degree="middle"), lower, True)
    return [got] if _ok(got) else []


def _same_as_context(c: dict, context: dict | None) -> bool:
    """True when the count has the form and the anchor prices of the higher timeframe's largest / following structure."""
    if not context:
        return False
    mine = [round(float(a[1]), 2) for a in c["anchors"]]
    for role in ("largest", "following"):
        st = context.get(role) or {}
        theirs = [round(float(lb["price"]), 2) for lb in st.get("labels") or []]
        if theirs == mine and st.get("pattern") == c["pattern"]:
            return True
    return False


def _wkey(c: dict) -> tuple:
    """Owner G0 round 1: the primary count is the highest-WEIGHT reading (prompt 6 N4 weight); never a lower-weight one.
    Ties keep the book order of _key_current."""
    return (-float(c.get("weight") or 0),) + _key_current(c)


def _order(cands: list[dict]) -> list[dict]:
    """By weight (_wkey); AMW-DIAG fix 3 (G-2 / EWP-F3, as ew_counts.rank): a count holding a running flat is never
    first while a count without one is alive - it stays listed as an alternate."""
    live = sorted(cands, key=_wkey)
    if live and never_primary(live[0]):
        other = next((c for c in live[1:] if not never_primary(c) and _ok(c)), None)
        if other is not None:
            live.remove(other)
            live.insert(0, other)
    return live


def _best(cands: list[dict]) -> dict:
    return _order(cands)[0]


def _ckey(c: dict) -> tuple:
    return (c["pattern"], tuple((a[0], round(float(a[1]), 6)) for a in c["anchors"]))


# ---- AMW-DIAG fix 2 (X3.2): a largest structure that may still be forming -------------------------------------------

def _open_end(largest: dict | None, rows: list) -> dict | None:
    """The largest structure's end is the visible extreme in its last wave's direction (nothing beyond it) and only a
    smaller-degree reaction follows (smaller than that last wave, OPEN_QUESTIONS AMW-DIAG Q3): "complete" and "last
    wave still forming" are both possible (X3.2 AMBIGUOUS). None otherwise."""
    if not largest or len(largest.get("anchors") or []) < 2 or not rows:
        return None
    a = largest["anchors"]
    p_end, t_end, p_prev = float(a[-1][1]), a[-1][0], float(a[-2][1])
    d = 1 if p_end > p_prev else -1
    extreme = max(float(r.high) for r in rows) if d > 0 else min(float(r.low) for r in rows)
    if d * (extreme - p_end) > 0:
        return None
    after = [r for r in rows if r.t > t_end]
    if not after:
        return None
    react = min(float(r.low) for r in after) if d > 0 else max(float(r.high) for r in after)
    reaction, last_leg = d * (p_end - react), abs(p_end - p_prev)
    if reaction <= 0 or reaction >= last_leg:
        return None
    return {"end": p_end, "end_t": t_end, "direction": d, "reaction_extreme": react, "reaction": round(reaction, 6),
            "last_leg": round(last_leg, 6)}


def _tail_ok(sw: list[Pivot], e: int, rows: list) -> bool:
    """swings[e] can be the start of a wave still forming now: no closed bar after it has gone beyond it against the
    wave's direction (the wave's own inner swings follow it)."""
    if e >= len(sw) - 1:
        return True
    w = 1 if sw[e + 1].price > sw[e].price else -1
    p, t = float(sw[e].price), sw[e].t
    return not any((float(r.low) < p) if w > 0 else (float(r.high) > p) for r in rows if r.t > t)


def _forming_shape_ok(c: dict, e: int, n: int) -> bool:
    """A count over swings[..e] with e before the newest swing is a forming count only when its last wave starts at
    e (waves 1-4 / A-D done) - at the top (5 anchors) or inside its last leg (a forming five, waves 1-4 done)."""
    if e >= n - 1 or c.get("g10"):
        return True                                       # G-10 "extended 3": wave 3 runs from its ii end on
    if len(c["anchors"]) == 5 and c["pattern"] in ("impulse", "leading", "ending", "triangle"):
        return True
    subs = c.get("subdivisions") if isinstance(c.get("subdivisions"), list) else []
    last = subs[-1] if subs else None
    return isinstance(last, dict) and len(last.get("anchors") or []) == 5 and \
        last.get("pattern") in ("impulse", "leading", "ending")


def _r_i3_fails(c: dict) -> bool:
    """The motive shape of the count's anchors breaks I-R3 (wave 4 in wave 1's territory) or I-R2 (wave 3 the
    shortest of 1, 3, 5) - the G-10 trigger, read on the anchors whatever the form named."""
    p = [float(a[1]) for a in c["anchors"]]
    if len(p) < 5:
        return False
    d = 1 if p[1] > p[0] else -1
    if d * (p[4] - p[1]) <= 0:
        return True
    if len(p) >= 6:
        w = [abs(p[k + 1] - p[k]) for k in (0, 2, 4)]
        return w[1] < w[0] and w[1] < w[2]
    return False


def _forming_branch(largest: dict, rds: list, k_l: int, rows: list, policy: Policy, judge: "Judge", lower_of: dict,
                    comps: dict) -> list[dict]:
    """The "last wave still forming" readings of an open-ended largest structure (_open_end), on the largest's own
    reading (its degree; the next smaller one only when that gives none): (1) the counts from the largest's start whose
    last wave is still forming now; (2) G-10: the forming diagonals (and "1-2, i-ii, extended 3") from a swing inside
    the largest that run past its end where the motive shape breaks I-R3 / I-R2. Rules decide each; the best count of
    each form is kept. Budget: Policy.max_candidates (one step)."""
    s0_t, end_t = largest["anchors"][0][0], largest["anchors"][-1][0]
    for k in range(k_l, len(rds)):
        sw = rds[k]["_swings"]
        n = len(sw)
        found, seen = [], set()

        def add(cands, e):
            for c in cands:
                if _ok(c) and _forming_shape_ok(c, e, n) and _ckey(c) not in seen:
                    seen.add(_ckey(c))
                    c["complete"] = False
                    c["_reading"] = rds[k]["name"]
                    c["branch"] = "forming"
                    found.append(c)
        ends = []
        for e in range(n - 1, 0, -1):
            if sw[e].t <= end_t or not _tail_ok(sw, e, rows):
                break
            ends.append(e)
        start = [i for i, p in enumerate(sw) if p.t == s0_t]
        for e in ends:
            if start and e - start[0] >= 3 and not judge.spent:
                add(span_counts(sw, start[0], e, policy, judge, lower_of[k], comps[k], forming=True), e)
        for e in ends:
            for s in range(e - 4, -1, -1):
                if judge.spent or e - s > int(policy.compose_max_legs):
                    break
                if not s0_t < sw[s].t < end_t:
                    continue
                got = span_counts(sw, s, e, policy, judge, lower_of[k], comps[k], forming=True)
                add([c for c in got if (c["pattern"] in ("leading", "ending") and _r_i3_fails(c)) or c.get("g10")], e)
        if found:
            best: dict = {}
            for c in found:                 # the best count of each form per start and end (_key_current): a count
                key = (c["pattern"], c["anchors"][0][0], c["anchors"][-1][0])   # ending elsewhere is another reading
                if key not in best or _key_current(c) < _key_current(best[key]):
                    best[key] = c
            return list(best.values())
    return []


def _branch_order(cands: list[dict]) -> list[dict]:
    """The "last wave forming" readings as the chart reading weighs a pool: the counts whose legs hold their inner
    counts first (owner G0 round 2b fix 3, ew_chart_reading.clean_first), each part by weight with G-2 (_order)."""
    from ew_chart_reading import leg_problems
    clean = [c for c in cands if not leg_problems(c, forming=True)]
    return _order(clean) + _order([c for c in cands if not any(c is x for x in clean)])


def pair_view(complete: dict, forming: dict, last: float, policy: Policy, open_end: dict) -> dict:
    """X3.2 for an open-ended largest structure: "complete" vs "last wave still forming" (weights 0-100 between the
    two). PRIMARY when one leads by more than Policy.alternate_margin, else AMBIGUOUS - never a 50 / 50 primary. The
    levels that separate them (both pending by construction): a close beyond the largest's end (its last wave was not
    complete: the forming reading), a close beyond the reaction's extreme (the reaction goes on: the complete one);
    the forming reading's own rule levels (invalidation, live limits such as a contracting diagonal's wave-5 limit) are
    listed. The deciding level is the nearer of the first two. The two may share a form name (they differ by anchors)."""
    from ew_decide import feature
    first, second = sorted([complete, forming], key=lambda c: (-float(c.get("weight") or 0), c is forming))
    if never_primary(first) and not never_primary(second):
        first, second = second, first                   # G-2 / EWP-F3

    def view(c):
        return {"pattern": c["pattern"], "branch": "complete" if c is complete else "forming",
                "weight": float(c.get("weight") or 0), "anchors": [float(a[1]) for a in c["anchors"]],
                "invalidation": (c.get("invalidation") or {}).get("price"), "g10": c.get("g10")}
    d = int(open_end["direction"])

    def side(price):
        return "above" if price > last else "below"
    levels = [{"price": float(open_end["end"]), "break": "close " + ("above" if d > 0 else "below"),
               "selects_branch": "forming", "basis": "beyond the end of the largest structure's last wave"},
              {"price": float(open_end["reaction_extreme"]), "break": "close " + ("below" if d > 0 else "above"),
               "selects_branch": "complete", "basis": "beyond the extreme of the reaction after it"}]
    inv = (forming.get("invalidation") or {}).get("price")
    if inv is not None:
        levels.append({"price": float(inv), "break": "close " + side(float(inv)), "selects_branch": "complete",
                       "basis": "forming reading's invalidation (" + str((forming.get("invalidation") or {})
                                                                         .get("reason")) + ")"})
    for lim in forming.get("live_limits") or []:
        levels.append({"price": float(lim["price"]), "break": "close " + side(float(lim["price"])),
                       "selects_branch": None, "basis": "forming reading's limit (" + str(lim.get("reason")) + ")"})
    out = {"status": "PRIMARY", "primary": view(first), "alternate": view(second), "deciding_level": None,
           "levels": levels, "feature": feature(first["pattern"], second["pattern"]),
           "margin": policy.alternate_margin}
    if abs(float(first.get("weight") or 0) - float(second.get("weight") or 0)) <= policy.alternate_margin:
        out["status"] = "AMBIGUOUS"
        out["deciding_level"] = min(levels[:2], key=lambda lv: abs(lv["price"] - last))
    return out


def reading_view(c: dict, role: str) -> dict:
    """AMW-DIAG fix 4: one row of the shared reading list (engine report, chart reading, screenshot output)."""
    return {"role": role, "pattern": c.get("pattern"), "weight": float(c.get("weight") or 0),
            "complete": bool(c.get("complete")), "anchors": [round(float(a[1]), 6) for a in c.get("anchors") or []],
            "invalidation": (c.get("invalidation") or {}).get("price"), "status": c.get("status"),
            "running_flat": running_flats(c), "g10": c.get("g10"),
            "limits": [{"price": float(x["price"]), "reason": x.get("reason")} for x in c.get("live_limits") or []]}


# ---- X2.2 top-down -----------------------------------------------------------------------------------------------

def analyze(bars, policy: Policy | None = None, *, context: dict | None = None) -> dict:
    """The top-down reading: readings, largest / following / forming structures, NEST-1 rejects, origin, the five's
    position and (with a higher-timeframe `context`) the nesting into it. Also returns `_pool`: the counts at the
    current position (for discrimination)."""
    from ew_compose import Composer
    from ew_readings import origin_check
    policy = policy or Policy()
    rows = [SimpleNamespace(**b) if isinstance(b, dict) else b for b in bars]
    empty = {"readings": [], "largest": None, "following": None, "forming": None, "rejected": [], "context": None,
             "origin_verified": False, "events": [], "five_position": None, "_pool": [], "candidates_judged": 0}
    rds = readings(rows, policy)
    if not rds:
        return empty
    hi = max(float(r.high) for r in rows)
    lo = min(float(r.low) for r in rows)
    range_span = hi - lo
    judge = Judge(rows, policy)
    comps = {k: Composer(rd["_swings"], policy) for k, rd in enumerate(rds)}
    finest = _finest(rows, policy)
    lower_of = {k: (k, [rd["_swings"] for rd in rds[k + 1:]] + [finest]) for k in range(len(rds))}
    rejected: dict = {}
    events: list[dict] = []

    # Step 1: the largest completed structure: every reading is searched (largest span first, from the range's
    # extremes first) and the best count by _key_largest is taken; a tie keeps the larger reading.
    largest, k_l = None, None
    seen_largest: list = []                              # AMW-DIAG fix 4: every count judged for the largest span
    ctx_cands = _context_candidates(context, rows, policy, judge, lower_of[0])
    for strict in (True, False):
        best = None
        for c in ctx_cands:
            a0, a1 = (c["anchors"][0][0], float(c["anchors"][0][1])), (c["anchors"][-1][0], float(c["anchors"][-1][1]))
            ext = {a for a in (a0, a1) if a[1] in (hi, lo)}
            if strict and a0 not in ext:
                continue
            key = _key_largest(c, ext, range_span, policy)
            # owner G0 round 4 fix 2: among the same span, a count whose legs all hold their inner counts first
            key = key[:3] + (0 if legs_clean(c) else 1, 0, 1 if never_primary(c) else 0) + key[3:] + (0,)
            if best is None or key < best[0]:
                best = (key, c, 0)
        for k, rd in enumerate(rds):
            sw = rd["_swings"]
            n = len(sw)
            if n < 4:
                continue
            extremes = {(p.t, p.price) for p in sw if p.price in (hi, lo)}
            starts = [s for s in range(n) if not strict or (sw[s].t, sw[s].price) in extremes]

            def width(se, sw=sw):
                seg = [p.price for p in sw[se[0]:se[1] + 1]]
                return round((max(seg) - min(seg)) / range_span, 3) if range_span else 0.0
            spans = sorted(((s, e) for s in starts for e in range(s + 3, n - 1)),
                           key=lambda se: (-width(se), sw[se[0]].t, se[1]))
            found = []
            for s, e in spans:
                # The ranking puts the larger span first: once a structure is found, a smaller span cannot win.
                if judge.spent or (found and width((s, e)) < max(round(_span(c) / range_span, 3) for c in found)):
                    break
                found += [c for c in span_counts(sw, s, e, policy, judge, lower_of[k], comps[k], forming=False)
                          if _ok(c)]
            seen_largest += [(c, k) for c in found]
            for c in found:
                # Owner G0 round 1 (higher-TF context, X2.5): among the same span, the count that IS the higher
                # timeframe's structure (same form, same anchor prices) is read first - the larger timeframe sets the
                # degree; a smaller timeframe never renames the same move.
                key = _key_largest(c, extremes, range_span, policy)
                key = key[:3] + (0 if legs_clean(c) else 1, 0 if _same_as_context(c, context) else 1,
                                 1 if never_primary(c) else 0) + key[3:] + (k,)
                if best is None or key < best[0]:
                    best = (key, c, k)
        if best is not None:
            largest, k_l = best[1], best[2]
            largest["complete"] = True
            break

    structures = []
    if largest is not None:
        from ew_readings import _label_set
        structures.append({"times": _times(largest), "labels": _label_set(largest["pattern"]),
                           "pattern": largest["pattern"], "anchors": [float(a[1]) for a in largest["anchors"]]})

    def reject(c: dict, why: str, reading: str):
        key = _ckey(c)
        if key not in rejected:
            rejected[key] = {"pattern": c["pattern"], "rule_id": NEST_ID, "anchors": [float(a[1]) for a in c["anchors"]],
                             "times": _times(c), "reason": why, "reading": reading, "span": _span(c)}

    def nested_ok(cands: list[dict], reading: str) -> list[dict]:
        out = []
        for c in cands:
            why = nest1(c, structures) if structures else None
            if why:
                reject(c, why, reading)
            else:
                out.append(c)
        return out

    # Step 2: what follows the largest structure (same reading first, then the smaller ones).
    judge.next_step()
    following, k_f, pool = None, None, []
    if largest is not None:
        end_t = largest["anchors"][-1][0]
        for k in range(k_l, len(rds)):
            sw = rds[k]["_swings"]
            idx = [i for i, p in enumerate(sw) if p.t == end_t]
            if not idx:
                continue
            s, n = idx[0], len(sw)
            cands = []
            for e in range(n - 1, s + 2, -1):
                if judge.spent:
                    break
                cands += [c for c in span_counts(sw, s, e, policy, judge, lower_of[k], comps[k], forming=e == n - 1)
                          if _ok(c)]
            cands = nested_ok(cands, rds[k]["name"])
            if cands:
                newest = max(c["anchors"][-1][0] for c in cands)
                pool = [c for c in cands if c["anchors"][-1][0] == newest]
                _weigh(pool, policy)
                following = _best(pool)
                k_f = k
                break

    # NEST-1 scan of the plain windows of the readings at and below the largest one.
    if largest is not None:
        for k in range(k_l, len(rds)):
            sw = rds[k]["_swings"]
            for size in (4, 5, 6):
                for s in range(0, len(sw) - size + 1):
                    if judge.spent:
                        break
                    e = s + size - 1
                    # AMW-DIAG fix 1: a 4-leg window (waves 1-4, the last wave forming) only where that wave can
                    # still be running now - so a forming diagonal killed by NEST-1 is listed, never silently missing
                    if size == 5 and not _tail_ok(sw, e, rows):
                        continue
                    window_t = [p.t for p in sw[s:e + 1]]
                    probe = {"anchors": [(t, 0.0, t) for t in window_t]}
                    if not nest1(probe, structures):
                        continue
                    for c in _plain(sw, s, e):
                        if _ckey(c) in rejected:
                            continue
                        got = judge(c, lower_of[k], size != 5 and e < len(sw) - 1)
                        if _ok(got):
                            reject(got, nest1(got, structures), rds[k]["name"])

    # Step 3: the forming leg's sub-count, nested in the deepest structure on the next smaller readings.
    judge.next_step()
    forming = None
    base = following or largest
    if base is not None:
        start_t = base["anchors"][-2][0] if following is not None and not following.get("complete") \
            else base["anchors"][-1][0]
        if following is not None:
            from ew_readings import _label_set
            ft = _times(following)
            done = ft if following.get("complete") else ft[:-1]
            if len(done) >= 2:
                structures.append({"times": done, "labels": _label_set(following["pattern"]),
                                   "pattern": following["pattern"], "anchors": []})
        k0 = (k_f if k_f is not None else k_l) + 1
        for k in range(k0, len(rds)):
            sw = rds[k]["_swings"]
            idx = [i for i, p in enumerate(sw) if p.t == start_t]
            if not idx:
                continue
            s, n = idx[0], len(sw)
            if n - 1 - s < 3:
                continue
            cands = [c for c in span_counts(sw, s, n - 1, policy, judge, lower_of[k], comps[k], forming=True) if _ok(c)]
            cands = nested_ok(cands, rds[k]["name"])
            if cands:
                _weigh(cands, policy)
                forming = _best(cands)
                forming["_reading"] = rds[k]["name"]
                break

    if not pool and largest is not None:
        pool = [largest]
        _weigh(pool, policy)
    last = float(rows[-1].close)

    # AMW-DIAG fix 2 (X3.2) with fix 1 (G-10): an open-ended largest structure is "complete" OR "last wave still
    # forming" - both readings weighed together (the complete one with what follows it), never a silent choice.
    open_end = _open_end(largest, rows)
    branch: list = []
    largest_reading = None
    if open_end:
        judge.next_step()
        branch = _forming_branch(largest, rds, k_l, rows, policy, judge, lower_of, comps)
        from ew_counts import breached
        branch = [c for c in branch if not breached(c, last)]
        for c in branch:
            rejected.pop(_ckey(c), None)                 # alive in the forming reading: not a NEST-1 reject there
    # the other forms read on the largest structure's own span (same reading, same end points): its alternates
    alts: dict = {}
    if largest is not None:
        for c, k in seen_largest:
            if k == k_l and c is not largest and c["pattern"] != largest["pattern"] and _times(c)[0] == _times(largest)[0] \
                    and _times(c)[-1] == _times(largest)[-1] and (c["pattern"] not in alts
                                                               or _key_current(c) < _key_current(alts[c["pattern"]])):
                c["complete"] = True
                alts[c["pattern"]] = c
    alts_l = list(alts.values())
    if largest is not None and (branch or alts_l):
        lpool = [largest] + alts_l + branch
        _weigh(lpool, policy)                            # the shared list's weights (every reading of the structure)
        if branch:
            # X3.2: the two readings that decide - the largest as complete, the best "last wave forming" one - weighed
            # as a pair (copies: the list keeps its own weights), the deciding level from their levels
            bf = _branch_order(branch)[0]
            pair = [dict(largest), dict(bf)]
            _weigh(pair, policy)
            largest_reading = pair_view(pair[0], pair[1], last, policy, open_end)
            if largest_reading["primary"]["branch"] == "forming":
                pool = _branch_order(branch)             # the forming reading leads: it is the working count
        else:
            largest_reading = discrimination(lpool, last, policy, position="largest")
    reading_list = ([reading_view(largest, "largest complete")] if largest is not None else []) + \
        [reading_view(c, "largest complete, other form") for c in _order(alts_l)] + \
        [reading_view(c, "largest, last wave forming") for c in _branch_order(branch)] + \
        [reading_view(c, "current") for c in _order(pool) if c is not largest and c not in branch]
    if branch and pool and pool[0] in branch:
        _weigh(pool, policy)                             # the working pool's own shares (the list keeps the above)
    for c in list(pool):
        from ew_counts import breached
        if breached(c, last):
            events.append({"event": "invalidation crossed", "pattern": c["pattern"],
                           "price": (c.get("invalidation") or {}).get("price"), "last": last})
            pool.remove(c)
    for r in sorted(rejected.values(), key=lambda r: (r["times"][0], r["pattern"])):
        events.append({"event": "nesting failure", "rule_id": NEST_ID, "pattern": r["pattern"], "price": r["anchors"]})

    origin = origin_check(largest, [vars(r) for r in rows], policy) if largest else {"status": "NONE"}
    out = {"readings": [{k: v for k, v in rd.items() if not k.startswith("_")} for rd in rds],
           "largest": struct(largest, 0, rows, reading=rds[k_l]["name"] if largest else None),
           "following": struct(following, 0, rows, reading=rds[k_f]["name"] if following else None),
           "forming": struct(forming, 1, rows, reading=(forming or {}).get("_reading")),
           "rejected": sorted(rejected.values(), key=lambda r: (-r["span"], r["times"][0], r["pattern"]))
                       [:int(policy.nest_rejected_max)],
           "context": None, "origin_verified": origin.get("status") == "VERIFIED", "origin": origin,
           "events": events, "candidates_judged": judge.total + judge.calls, "budget_spent": judge.spent,
           "open_end": open_end, "largest_reading": largest_reading, "reading_list": reading_list,
           "_branch": _branch_order(branch) if branch else [],
           "_pool": _order(pool), "_largest": largest, "_following": following, "_forming": forming,
           "_failed_forming": list(judge.failed_forming),
           "_key_swings": list(rds[k_l]["_swings"]) if largest is not None else [],
           # owner G0 round 7 F4: the swings of the reading the working count (the following one, else the largest) is
           # read on - the price structure of this timeframe at the working count's degree
           "_work_swings": list(rds[k_f if k_f is not None else k_l]["_swings"]) if largest is not None else []}
    out["five_position"] = five_position(largest, context, rows)
    if context:
        out["context"] = {"timeframe": context.get("timeframe"), "largest": context.get("largest"),
                          "following": context.get("following")}
        out["nested_in_context"] = nested_in(largest, context)
    return out


def after_count(bars, policy: Policy, start_t: int, d: int, allowed=None) -> dict | None:
    """Owner G0 round 5 fix 2: the count of the move that starts at `start_t` (the end of a completed correction) in
    direction `d`, on this series' own readings: of the readings where that point is a swing and the first leg after it
    runs in `d`, the coarsest swing size first (its degree) and, within one size, the bar width that reaches the latest
    swing (the current position) first; the first with 3+ legs is judged like the
    forming leg (M3 rules, subdivisions, guides, weights; the best weight wins). With fewer legs on every such reading,
    the bare legs (`pattern` None). None when no reading has a leg after the point. TG-GRADE (order 14, B5): `allowed`
    (a predicate on the pattern name) keeps only the forms the position allows (a correction leg: corrective forms)."""
    from ew_compose import Composer
    rows = [SimpleNamespace(**b) if isinstance(b, dict) else b for b in bars]
    rds = readings(rows, policy)
    if not rds:
        return None
    judge = Judge(rows, policy)
    finest = _finest(rows, policy)
    order, size_rank = [], {}
    for k, rd in enumerate(rds):
        size_rank.setdefault(str(rd["name"]).split(" / ")[0], k)
        sw = rd["_swings"]
        idx = [i for i, p in enumerate(sw) if int(p.t) == int(start_t)]
        if not idx or idx[0] >= len(sw) - 1 or d * (float(sw[idx[0] + 1].price) - float(sw[idx[0]].price)) <= 0:
            continue
        order.append((size_rank[str(rd["name"]).split(" / ")[0]], -int(sw[-1].t), k, idx[0]))
    short = None
    for _, _, k, s in sorted(order):
        sw = rds[k]["_swings"]
        n = len(sw)
        if n - 1 - s < 3:
            short = short or {"pattern": None, "anchors": [(p.t, float(p.price), p.t) for p in sw[s:]],
                              "direction": d, "_reading": rds[k]["name"]}
            continue
        lower = (k, [rd["_swings"] for rd in rds[k + 1:]] + [finest])
        cands = [c for c in span_counts(sw, s, n - 1, policy, judge, lower, Composer(sw, policy), forming=True) if _ok(c)
                 and (allowed is None or allowed(c.get("pattern")))]
        if cands:
            _weigh(cands, policy)
            # owner G0 round 6 fix 1: every rule of the main count - the counts whose legs hold their inner counts are
            # weighed first, as the main count's primary (ew_chart_reading.readings)
            from ew_chart_reading import leg_problems
            clean = [c for c in cands if not leg_problems(c, forming=True)]
            ranked = _order(clean) + _order([c for c in cands if not any(c is x for x in clean)])
            best = ranked[0]
            best["_reading"] = rds[k]["name"]
            # ENG-COUNT R4: the next count of another form on the same reading - the sub-count's alternate
            best["_alternate"] = next(({"pattern": c["pattern"], "anchors": [(int(a[0]), float(a[1])) for a in c["anchors"]]}
                                       for c in ranked[1:] if c["pattern"] != best["pattern"]), None)
            return best
    return short


def _weigh(pool: list[dict], policy: Policy) -> None:
    from ew_likelihood import assign
    assign(pool, policy, group=lambda c: 0)


# ---- X2.4 / X2.5 ----------------------------------------------------------------------------------------------------

def _leg_of(count: dict, ctx_struct: dict | None, tol: float) -> int | None:
    """The leg k (1-based) of the context structure whose time span holds the count (within `tol` time units)."""
    if not ctx_struct or not count:
        return None
    a0, a1 = count["anchors"][0][0], count["anchors"][-1][0]
    ts = [lb["t"] for lb in ctx_struct["labels"]]
    for k in range(len(ts) - 1):
        if ts[k] - tol <= a0 and a1 <= ts[k + 1] + tol:
            return k + 1
    return None


def nested_in(count: dict | None, context: dict) -> dict:
    """X2.5: which leg of the higher timeframe's largest / following structure holds the smaller timeframe's largest
    structure (within one higher-timeframe bar)."""
    tol = float(context.get("bar_span") or 0)
    for role in ("largest", "following"):
        k = _leg_of(count, context.get(role), tol)
        if k is not None:
            st = context[role]
            return {"nested": True, "in": role, "leg": k, "label": st["labels"][k]["label"], "pattern": st["pattern"]}
    return {"nested": False, "in": None, "leg": None,
            "note": "the smaller timeframe's largest structure does not lie inside one leg of the larger timeframe's"}


def five_position(count: dict | None, context: dict | None, rows: list) -> dict | None:
    """X2.4 (prompt 9 E4): the largest structure, when it is a complete five, states the larger trend only once its
    position in the higher timeframe is known: wave 1 / 3 of a larger motive -> trend ALLOWED; the last leg of a larger
    structure or a leg of a correction -> the larger reading decides; not placed -> "A or 1", NOT_UNTIL_NESTED."""
    from ew_ewp import is_corrective, is_motive
    if not count or not is_motive(count.get("pattern")) or len(count.get("anchors") or []) != 6:
        return None
    if not context:
        return {"id": "EWP-C0", "checked": False, "role": "A or 1 (no larger reading / higher timeframe on screen)",
                "trend_call": "NOT_UNTIL_NESTED"}
    tol = float(context.get("bar_span") or 0)
    for role in ("largest", "following"):
        st = context.get(role)
        k = _leg_of(count, st, tol)
        if k is None:
            continue
        legs = len(st["labels"]) - 1
        last = k == legs
        if is_corrective(st["pattern"]) or last:
            call = "LARGER_READING_DECIDES"
        else:
            call = "ALLOWED"
        return {"id": "EWP-C0", "checked": True, "role": f"leg {st['labels'][k]['label']} of the higher timeframe's "
                f"{st['pattern']}" + (" (its last leg)" if last else ""), "trend_call": call,
                "context_timeframe": context.get("timeframe")}
    return {"id": "EWP-C0", "checked": True, "role": "A or 1 (not inside one leg of the higher timeframe's count)",
            "trend_call": "NOT_UNTIL_NESTED", "context_timeframe": context.get("timeframe")}


# ---- X3.2 discrimination --------------------------------------------------------------------------------------------

def discrimination(pool: list[dict], last: float | None, policy: Policy, *, position: str | None = None) -> dict | None:
    """X3.2: PRIMARY when one count leads by more than Policy.alternate_margin weight points (or stands alone);
    AMBIGUOUS otherwise, with both counts, the deciding feature and the deciding level."""
    from ew_decide import deciding, feature
    live = [c for c in pool if c and _ok(c)]
    if not live:
        return None
    live = _order(live)                              # owner G0 round 1: the highest weight is the primary (G-2 aside)
    first = live[0]
    # owner G0 round 2b fix 5: the alternate is a DIFFERENT pattern ("triple_three or triple_three" is one reading, not two)
    second = next((c for c in live[1:] if _ckey(c) != _ckey(first) and c["pattern"] != first["pattern"]), None)

    def view(c):
        return {"pattern": c["pattern"], "position": c.get("position") or position,
                "weight": float(c.get("weight") or 0), "anchors": [float(a[1]) for a in c["anchors"]],
                "invalidation": (c.get("invalidation") or {}).get("price")}
    out = {"status": "PRIMARY", "primary": view(first), "alternate": view(second) if second else None,
           "deciding_level": None, "feature": None, "why": [], "margin": policy.alternate_margin}
    if second is None:
        return out
    gp, ga = first.get("guides") or {}, second.get("guides") or {}

    def st(v):
        return (v.get("status") if isinstance(v, dict) else v) if v is not None else None
    out["why"] = [{"guide": g, "primary": st(gp.get(g)), "alternate": st(ga.get(g))} for g in sorted(set(gp) | set(ga))]
    out["feature"] = feature(first["pattern"], second["pattern"])
    if abs(float(first.get("weight") or 0) - float(second.get("weight") or 0)) <= policy.alternate_margin:
        out["status"] = "AMBIGUOUS"
        view_ = deciding(first, second, last, policy)
        lvl = (view_ or {}).get("deciding_level")
        if lvl:
            out["deciding_level"] = {"price": lvl["price"], "feature": out["feature"], "selects": lvl["selects_pattern"],
                                     "selects_role": lvl["selects"], "break": lvl["break"], "basis": lvl["basis"]}
        else:
            out["deciding_level_note"] = "no pending invalidation / confirmation level separates the two counts"
    return out
