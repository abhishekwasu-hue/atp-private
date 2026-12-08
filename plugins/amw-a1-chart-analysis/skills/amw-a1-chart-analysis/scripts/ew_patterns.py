"""M2: Elliott-wave candidate generation (no rule judgement here; M3 judges through the injected `validate`).

Windows of consecutive alternating middle-degree pivots are turned into counts (ew_types.new_count):
  4 anchors: zigzag, flat, double_zigzag (W-X-Y), double_three (W-X-Y)
  6 anchors: impulse, extended_1, extended_3, extended_5, truncated, leading, ending, triangle,
             triple_zigzag (W-X-Y-X-Z), triple_three (W-X-Y-X-Z)
For each size, the last `policy.candidate_windows` windows ending at the newest pivots are used (screenshot mode,
Policy.whole_series: every window end, bounded by Policy.max_candidates by price extent - prompt 12 X2.1). The direction
comes from the window itself (d = direction of its first leg), so up and down structures are both produced.
Every anchor is a confirmed pivot with known <= cutoff (C1).

Subdivision evidence (spec section 12.1): each leg is re-read on the lower degree; the leg's own end points plus
the lower pivots strictly inside its time span must form exactly one 4- or 6-anchor window, which is generated
here and judged by `validate`. The best non-FAIL pattern is reported; anything unresolved is UNVERIFIED.
"""
from __future__ import annotations

from typing import Callable, Sequence

from ew_types import FAIL, HIGH, INSUFFICIENT, LOW, PASS, PENDING, Pivot, Policy, direction, new_count
from ew_pivots import alternate

UNVERIFIED = "UNVERIFIED"
PATTERNS_BY_SIZE: dict[int, tuple[str, ...]] = {
    4: ("zigzag", "flat", "double_zigzag", "double_three"),
    6: ("impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending", "triangle",
        "triple_zigzag", "triple_three"),
}
# In-progress windows (v0.9.1): waves 1-4 of a motive wave or A-D of a triangle, so that wave-5 / E levels,
# live limits and the setups that need them exist while the last wave forms. Only the newest window uses them.
IN_PROGRESS: dict[int, tuple[str, ...]] = {5: ("impulse", "leading", "ending", "triangle")}
MOTIVE = frozenset({"impulse", "extended_1", "extended_3", "extended_5", "truncated", "leading", "ending"})
CORRECTIVE = frozenset({"zigzag", "flat", "triangle", "double_zigzag", "triple_zigzag", "double_three",
                        "triple_three"})
_STATUS_RANK = {PASS: 3, PENDING: 2, INSUFFICIENT: 1}

Validate = Callable[[dict], dict]


def _usable(points: Sequence[Pivot], cutoff: int | None) -> list[Pivot]:
    """Confirmed pivots (t <= known, known <= cutoff), alternated, in time order."""
    ok = [p for p in points if p.t <= p.known and (cutoff is None or p.known <= cutoff)]
    return alternate(sorted(ok, key=lambda p: (p.t, p.idx)))


def _counts_for_window(window: Sequence[Pivot]) -> list[dict]:
    """Unjudged counts for one window of alternating pivots (d from the first leg)."""
    d = direction(window[0].price, window[1].price)
    anchors = [(p.t, p.price, p.known) for p in window]
    degree = window[-1].degree
    names = PATTERNS_BY_SIZE.get(len(window)) or IN_PROGRESS[len(window)]
    return [new_count(pattern, d, anchors, degree=degree) for pattern in names]


def candidates(pivots_middle: Sequence[Pivot], policy: Policy, *, validate: Validate | None = None,
               lower_pivots: Sequence[Pivot] | None = None, cutoff: int | None = None) -> list[dict]:
    """Candidate counts from the last `policy.candidate_windows` windows (sizes 4 and 6) of the middle degree.

    validate: injected M3 callable(count) -> count; applied to each candidate when given.
    lower_pivots: lower-degree pivots for subdivision evidence (set before validate, so M3 can read it).
    cutoff: close time; pivots confirmed after it are not used.
    Returns counts newest window first, in PATTERNS_BY_SIZE order within a window; 4-anchor windows before
    6-anchor windows for the same end pivot.
    """
    swings = _usable(pivots_middle, cutoff)
    n_windows = max(0, int(policy.candidate_windows))
    backs = list(range(n_windows))
    if getattr(policy, "whole_series", False):
        # Prompt 12 X2.1 (screenshot mode): every window end of the whole series. The work is bounded by
        # Policy.max_candidates counts: the windows are then taken by price extent (largest first), never by recency.
        backs = list(range(len(swings)))
        per_end = sum(len(v) for v in PATTERNS_BY_SIZE.values())
        if len(backs) * per_end > int(policy.max_candidates):
            def extent(back):
                seg = [p.price for p in swings[max(0, len(swings) - back - 6):len(swings) - back]]
                return -(max(seg) - min(seg)) if seg else 0.0
            keep = max(1, int(policy.max_candidates) // per_end)
            backs = sorted([0] + sorted(backs[1:], key=lambda b: (extent(b), b))[:keep - 1])
    out: list[dict] = []
    for back in backs:
        end = len(swings) - back
        sizes = sorted(set(PATTERNS_BY_SIZE) | (set(IN_PROGRESS) if back == 0 else set()))
        for size in sizes:
            if end - size < 0:
                continue
            try:
                window_counts = _counts_for_window(swings[end - size:end])
            except ValueError:
                continue                        # a flat leg (equal prices) has no direction
            for count in window_counts:
                if lower_pivots is not None:
                    subdivision_evidence(count, lower_pivots, validate, cutoff=cutoff)
                out.append(validate(count) if validate else count)
    return out


def _anchor_pivot(anchor: tuple, kind: str, degree: str) -> Pivot:
    t, price, known = anchor
    return Pivot(idx=-1, t=t, known=known, price=float(price), kind=kind, degree=degree)


def _rank(count: dict) -> tuple[int, float]:
    return _STATUS_RANK.get(count.get("status"), 0), float(count.get("score") or 0.0)


def _leg_evidence(start: tuple, end: tuple, inner: list[Pivot], validate: Validate) -> dict | str:
    """Best non-FAIL lower-degree pattern spanning exactly start -> end, or UNVERIFIED."""
    try:
        d = direction(start[1], end[1])
    except ValueError:
        return UNVERIFIED
    first = _anchor_pivot(start, LOW if d > 0 else HIGH, "lower")
    last = _anchor_pivot(end, HIGH if d > 0 else LOW, "lower")
    seq = alternate([first, *inner, last])
    if len(seq) not in PATTERNS_BY_SIZE or seq[0] is not first or seq[-1] is not last:
        return UNVERIFIED
    try:
        raw = _counts_for_window(seq)
    except ValueError:
        return UNVERIFIED                       # a flat lower leg has no direction
    judged = [validate(c) for c in raw]
    alive = [c for c in judged if c.get("status") != FAIL and c.get("status") in _STATUS_RANK]
    if not alive:
        return UNVERIFIED
    best = max(_rank(c) for c in alive)
    top = [c for c in alive if _rank(c) == best]
    families = {"MOTIVE" if c["pattern"] in MOTIVE else "CORRECTIVE" for c in top}
    if len(families) != 1:
        return UNVERIFIED                       # a 5 and a 3 reading tie: not resolved
    pick = top[0]
    family = families.pop()
    return {"family": family, "waves": 5 if family == "MOTIVE" else 3, "pattern": pick["pattern"],
            "status": pick["status"], "score": pick.get("score", 0.0), "anchors": list(pick["anchors"])}


def subdivision_evidence(count: dict, lower_pivots: Sequence[Pivot] | None, validate: Validate | None, *,
                         cutoff: int | None = None) -> dict:
    """Set count["subdivisions"] to one entry per leg (dict or UNVERIFIED), or to UNVERIFIED when no leg resolves.

    For leg k (anchors k -> k+1) the lower pivots strictly inside its time span (and confirmed by the cutoff)
    are combined with the leg's own end points; only a sequence of exactly 4 or 6 alternating anchors that
    keeps both end points is generated and judged. Without lower pivots or a validator nothing can be judged.
    Returns the same count (mutated in place).
    """
    anchors = count["anchors"]
    if not lower_pivots or validate is None or len(anchors) < 2:
        count["subdivisions"] = UNVERIFIED
        return count
    lower = [p for p in lower_pivots if p.t <= p.known and (cutoff is None or p.known <= cutoff)]
    legs: list[dict | str] = []
    for k in range(len(anchors) - 1):
        start, end = anchors[k], anchors[k + 1]
        inner = sorted((p for p in lower if start[0] < p.t < end[0]), key=lambda p: (p.t, p.idx))
        entry = _leg_evidence(start, end, inner, validate)
        if isinstance(entry, dict):
            entry = {"leg": k + 1, **entry}
        legs.append(entry)
    count["subdivisions"] = legs if any(isinstance(e, dict) for e in legs) else UNVERIFIED
    count["evidence_read"] = True                          # owner G0 round 7 F1: the legs were read (ew_rules)
    return count
